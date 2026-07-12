# Repository Guidelines

## Project Structure & Module Organization

This is a Python 3.9+ protocol research client. `run.py` is the main registration, SSO, OAuth, and export entry point. Reusable protocol code lives in `xconsole_client/`; keep transport, OAuth, SSO, fingerprinting, and model changes in their corresponding modules rather than expanding the CLI entry point. `alias_mail/` contains the optional Cloudflare-backed mailbox helper. Root-level `xai_*.py` files are focused utilities for OAuth login, auth export, and quota probing. Runtime output directories such as `sso_output/`, `oauth_output/`, `accounts_output/`, and `cliproxyapi_auth/` are local-only and ignored by Git.

## Build, Test, and Development Commands

Create an isolated environment before development:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Run `python run.py -n 1 --no-oauth` for a limited registration/SSO flow, or `python run.py -n 1 --oauth-debug` when tracing OAuth behavior. Use `python -m compileall run.py xconsole_client alias_mail` as a fast syntax check. The repository currently has no packaged build step or committed automated test suite.

## Coding Style & Naming Conventions

Follow existing Python conventions: four-space indentation, `snake_case` for functions and variables, `PascalCase` for classes, and uppercase names for constants. Add type hints to new public functions and concise docstrings where behavior is not obvious. Keep network protocol stages explicit, preserve response/error context, and avoid broad exception handling unless implementing a documented fallback. No formatter or linter is configured, so keep imports grouped and changes consistent with nearby code.

## Testing Guidelines

For protocol changes, validate the narrowest affected flow and document the exact command, sanitized response state, and expected outcome. Never include live tokens, cookies, email addresses, or captcha credentials in fixtures or logs. If adding tests, place them under `tests/`, use names such as `test_oauth_protocol.py`, and prefer mocked HTTP responses over live third-party calls.

## Commit & Pull Request Guidelines

History is small but uses concise, imperative subjects, including Conventional Commit prefixes such as `docs:`. Keep commits focused. Pull requests should explain the affected protocol stage, include reproduction and verification steps, link relevant issues, and attach sanitized request/response comparisons when adapting upstream API changes. Review `NOTICE` and `SECURITY.md`; report credential exposure privately rather than in a public issue.
