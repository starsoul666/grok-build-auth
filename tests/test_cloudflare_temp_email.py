import unittest
import importlib.util
import sys
import types
from pathlib import Path


def load_module():
    sys.modules.setdefault("requests", types.SimpleNamespace())
    path = Path(__file__).resolve().parents[1] / "xconsole_client" / "cloudflare_temp_email.py"
    spec = importlib.util.spec_from_file_location("cloudflare_temp_email", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self):
        self.posts = []
        self.gets = []
        self.post_queue = []
        self.get_queue = []

    def post(self, url, **kwargs):
        self.posts.append((url, kwargs))
        return self.post_queue.pop(0)

    def get(self, url, **kwargs):
        self.gets.append((url, kwargs))
        return self.get_queue.pop(0)


class CloudflareTempEmailInboxTests(unittest.TestCase):
    def test_create_uses_admin_auth_and_stores_address_jwt(self):
        CloudflareTempEmailInbox = load_module().CloudflareTempEmailInbox

        session = FakeSession()
        session.post_queue.append(
            FakeResponse(payload={"address": "xai123@example.com", "jwt": "addr.jwt"})
        )
        inbox = CloudflareTempEmailInbox(
            base_url="https://mail.example.com/",
            admin_auth="admin-secret",
            domains="example.com",
            prefix="xai",
            request_session=session,
        )

        address = inbox.create()

        self.assertEqual(address, "xai123@example.com")
        self.assertEqual(inbox.jwt, "addr.jwt")
        url, kwargs = session.posts[0]
        self.assertEqual(url, "https://mail.example.com/admin/new_address")
        self.assertEqual(kwargs["headers"]["x-admin-auth"], "admin-secret")
        self.assertEqual(kwargs["json"]["enablePrefix"], True)
        self.assertEqual(kwargs["json"]["domain"], "example.com")
        self.assertTrue(kwargs["json"]["name"].startswith("xai"))

    def test_wait_for_code_reads_parsed_mails_with_address_jwt(self):
        CloudflareTempEmailInbox = load_module().CloudflareTempEmailInbox

        session = FakeSession()
        session.get_queue.append(
            FakeResponse(
                payload={
                    "results": [
                        {
                            "id": 42,
                            "to": "xai123@example.com",
                            "subject": "Your xAI code",
                            "text": "Use ABC-DEF to verify your account",
                        }
                    ]
                }
            )
        )
        inbox = CloudflareTempEmailInbox(
            base_url="https://mail.example.com",
            admin_auth="admin-secret",
            request_session=session,
        )
        inbox.address = "xai123@example.com"
        inbox.jwt = "addr.jwt"
        inbox._created = True

        code = inbox.wait_for_code(timeout=1)

        self.assertEqual(code, "ABC-DEF")
        url, kwargs = session.gets[0]
        self.assertEqual(url, "https://mail.example.com/api/parsed_mails")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer addr.jwt")

    def test_wait_for_code_falls_back_to_raw_list_and_detail(self):
        CloudflareTempEmailInbox = load_module().CloudflareTempEmailInbox

        session = FakeSession()
        session.get_queue.extend(
            [
                FakeResponse(status_code=404, payload={}),
                FakeResponse(payload={"messages": [{"id": 7, "to": "xai123@example.com"}]}),
                FakeResponse(status_code=404, payload={}),
                FakeResponse(payload={"data": {"html": "<p>Verification code: XAI0X1</p>"}}),
            ]
        )
        inbox = CloudflareTempEmailInbox(
            base_url="https://mail.example.com",
            admin_auth="admin-secret",
            request_session=session,
        )
        inbox.address = "xai123@example.com"
        inbox.jwt = "addr.jwt"
        inbox._created = True

        code = inbox.wait_for_code(timeout=1)

        self.assertEqual(code, "XAI0X1")
        self.assertEqual(session.gets[0][0], "https://mail.example.com/api/parsed_mails")
        self.assertEqual(session.gets[1][0], "https://mail.example.com/api/mails")
        self.assertEqual(session.gets[2][0], "https://mail.example.com/api/parsed_mail/7")
        self.assertEqual(session.gets[3][0], "https://mail.example.com/api/mail/7")


if __name__ == "__main__":
    unittest.main()
