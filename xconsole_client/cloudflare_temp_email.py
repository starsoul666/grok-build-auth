# -*- coding: utf-8 -*-
"""Cloudflare temporary email backend using x-admin-auth address creation."""
from __future__ import annotations

import random
import re
import string
import threading
import time
from typing import Optional

import requests


_DOMAIN_LOCK = threading.Lock()
_DOMAIN_INDEX = 0

_CODE_PATTERNS = (
    re.compile(r"(?<![A-Z0-9])([A-Z0-9]{3}-[A-Z0-9]{3})(?![A-Z0-9])", re.I),
    re.compile(r"(?<![A-Z0-9])([A-Z0-9]{6})(?![A-Z0-9])", re.I),
    re.compile(r"(?i)(?:code|otp|验证码|verification|verify)\s*[:：]?\s*([A-Z0-9]{3}-[A-Z0-9]{3})"),
    re.compile(r"(?i)(?:code|otp|验证码|verification|verify)\s*[:：]?\s*([A-Z0-9]{6})"),
    re.compile(r"(?i)(?:verification\s+code|your\s+code|confirmation\s+code)[:\s]+(\d{4,8})"),
    re.compile(r"(?i)验证码[:：\s]*(\d{4,8})"),
)


def _split_domains(raw: str | list[str] | tuple[str, ...] | None) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    return [x.strip() for x in re.split(r"[,，\s]+", str(raw)) if x.strip()]


def _random_name(prefix: str) -> str:
    suffix = (
        "".join(random.choices(string.ascii_lowercase, k=5))
        + "".join(random.choices(string.digits, k=random.randint(1, 3)))
        + "".join(random.choices(string.ascii_lowercase, k=random.randint(1, 3)))
    )
    return f"{prefix}{suffix}" if prefix else suffix


def _extract_code(text: str) -> Optional[str]:
    if not text:
        return None
    for pat in _CODE_PATTERNS:
        m = pat.search(text)
        if not m:
            continue
        raw = m.group(1) if m.groups() else m.group(0)
        # x.ai codes are normally alphanumeric; keep numeric keyword fallbacks
        # for compatibility with older target flows documented by the API guide.
        return raw.upper()
    return None


def _json_or_none(resp):
    try:
        return resp.json()
    except Exception:
        return None


def _pick_list_payload(data) -> list[dict]:
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if not isinstance(data, dict):
        return []
    for key in ("results", "hydra:member", "data", "messages"):
        value = data.get(key)
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]
    nested = data.get("data")
    if isinstance(nested, dict) and isinstance(nested.get("messages"), list):
        return [x for x in nested["messages"] if isinstance(x, dict)]
    return []


def _mail_id(item: dict):
    for key in ("id", "mail_id", "message_id", "uuid"):
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def _address_matches(item: dict, address: str) -> bool:
    want = address.lower()
    recipients = []
    to_value = item.get("to")
    if isinstance(to_value, list):
        for recipient in to_value:
            if isinstance(recipient, dict):
                recipients.append(str(recipient.get("address") or recipient.get("email") or "").lower())
            else:
                recipients.append(str(recipient).lower())
    elif to_value:
        recipients.append(str(to_value).lower())
    for key in ("address", "recipient", "recipient_address"):
        if item.get(key):
            recipients.append(str(item.get(key)).lower())
    return not recipients or any(want in recipient for recipient in recipients)


def _strip_html(value: str) -> str:
    return re.sub(r"<[^>]+>", " ", value)


def _flatten_mail_text(item: dict, detail: dict) -> str:
    parts = [str(item.get("subject") or detail.get("subject") or "")]
    for src in (item, detail):
        for key in ("text", "raw", "source", "content", "intro", "body", "snippet"):
            value = src.get(key)
            if isinstance(value, str) and value.strip():
                parts.append(value)
        html = src.get("html")
        if isinstance(html, str):
            parts.append(_strip_html(html))
        elif isinstance(html, list):
            parts.extend(_strip_html(x) for x in html if isinstance(x, str))
    return "\n".join(parts)


class CloudflareTempEmailInbox:
    """Mailbox provider for Cloudflare Worker temp-mail deployments.

    Admin auth is used only for address creation. The returned address JWT is
    then used as ``Authorization: Bearer`` for all inbox reads.
    """

    def __init__(
        self,
        *,
        base_url: str,
        admin_auth: str,
        domains: str | list[str] | tuple[str, ...] | None = None,
        prefix: str = "xai",
        site_password: str = "",
        timeout: float = 120.0,
        interval: float = 3.0,
        debug: bool = False,
        request_session=None,
    ) -> None:
        self.base_url = str(base_url or "").rstrip("/")
        self.admin_auth = str(admin_auth or "")
        self.domains = _split_domains(domains)
        self.prefix = prefix
        self.site_password = str(site_password or "")
        self.timeout = timeout
        self.interval = interval
        self.debug = debug
        self.session = request_session or requests
        self.address = ""
        self.jwt = ""
        self._created = False

    def _base_headers(self) -> dict:
        headers = {}
        if self.site_password:
            headers["x-custom-auth"] = self.site_password
        return headers

    def _admin_headers(self) -> dict:
        headers = self._base_headers()
        headers["Content-Type"] = "application/json"
        headers["x-admin-auth"] = self.admin_auth
        return headers

    def _address_headers(self) -> dict:
        headers = self._base_headers()
        headers["Authorization"] = f"Bearer {self.jwt}"
        return headers

    def _next_domain(self) -> str:
        global _DOMAIN_INDEX
        if not self.domains:
            return ""
        with _DOMAIN_LOCK:
            domain = self.domains[_DOMAIN_INDEX % len(self.domains)]
            _DOMAIN_INDEX += 1
        return domain

    def create(self) -> str:
        if self._created:
            raise RuntimeError("Cloudflare temp email inbox already created")
        if not self.base_url:
            raise RuntimeError("CF_TEMP_MAIL_API_BASE 环境变量未设置")
        if not self.admin_auth:
            raise RuntimeError("CF_TEMP_MAIL_ADMIN_AUTH 环境变量未设置")

        payload = {"enablePrefix": True, "name": _random_name(self.prefix)}
        domain = self._next_domain()
        if domain:
            payload["domain"] = domain

        resp = self.session.post(
            f"{self.base_url}/admin/new_address",
            headers=self._admin_headers(),
            json=payload,
            timeout=20,
        )
        if resp.status_code >= 400:
            raise RuntimeError(
                f"Cloudflare temp email create failed: HTTP {resp.status_code} {resp.text[:300]}"
            )
        data = _json_or_none(resp)
        if not isinstance(data, dict):
            raise RuntimeError("Cloudflare temp email create failed: non-JSON response")
        self.address = str(data.get("address") or "").strip()
        self.jwt = str(data.get("jwt") or "").strip()
        if not self.address or not self.jwt:
            raise RuntimeError("Cloudflare temp email create failed: response missing address/jwt")
        self._created = True
        if self.debug:
            print(f"  [CloudflareTempEmail] inbox created: {self.address}")
        return self.address

    def _get_mail_list(self) -> list[dict]:
        for path in ("/api/parsed_mails", "/api/mails"):
            resp = self.session.get(
                f"{self.base_url}{path}",
                headers=self._address_headers(),
                params={"limit": 20, "offset": 0},
                timeout=20,
            )
            if resp.status_code == 404:
                continue
            resp.raise_for_status()
            items = _pick_list_payload(_json_or_none(resp))
            if items:
                return items
        return []

    def _get_detail(self, mail_id) -> dict:
        for path in (f"/api/parsed_mail/{mail_id}", f"/api/mail/{mail_id}", f"/api/mails/{mail_id}"):
            resp = self.session.get(
                f"{self.base_url}{path}",
                headers=self._address_headers(),
                timeout=20,
            )
            if resp.status_code in (404, 405):
                continue
            resp.raise_for_status()
            data = _json_or_none(resp)
            if isinstance(data, dict):
                nested = data.get("data")
                return nested if isinstance(nested, dict) else data
        return {}

    def wait_for_code(self, timeout: Optional[float] = None) -> str:
        if not self._created:
            raise RuntimeError("Call create() first")
        deadline = time.time() + (timeout or self.timeout)
        seen_attempts: dict[object, int] = {}

        while True:
            for item in self._get_mail_list():
                if not _address_matches(item, self.address):
                    continue
                mid = _mail_id(item)
                key = mid if mid is not None else repr(item)
                attempt = seen_attempts.get(key, 0)
                if attempt >= 5:
                    continue
                seen_attempts[key] = attempt + 1

                code = _extract_code(_flatten_mail_text(item, {}))
                if not code:
                    detail = self._get_detail(mid) if mid is not None else {}
                    code = _extract_code(_flatten_mail_text(item, detail))
                if code:
                    if self.debug:
                        print(f"  [CloudflareTempEmail] code found: {code}")
                    return code

            if time.time() >= deadline:
                raise TimeoutError(
                    f"Cloudflare temp email: no x.ai code for {self.address} within "
                    f"{timeout or self.timeout:.0f}s ({len(seen_attempts)} messages seen)"
                )
            if self.debug:
                print(f"  [CloudflareTempEmail] polling... ({len(seen_attempts)} messages seen)")
            time.sleep(self.interval)
