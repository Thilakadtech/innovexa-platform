"""Company AI credentials: each company admin can store their own API key per provider.

Keys are encrypted at rest with Fernet (AES-128-CBC + HMAC). The encryption key comes from the
SECRET_KEY environment variable, or is generated once into backend/.secret_key (git-ignored) so a
local install works without setup. Keys are never returned to the browser: only "set" and the
last four characters. Providers read the current company's key through a context variable, falling
back to the server's environment key, then to the offline rubric."""
from __future__ import annotations

import base64
import contextvars
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from sqlmodel import Session, select

from .models import AppSetting

KEY_FILE = Path(__file__).resolve().parents[1] / ".secret_key"
PREFIX = "ai_cred:"
_creds: contextvars.ContextVar[dict] = contextvars.ContextVar("company_ai_creds", default={})


def _fernet():
    from cryptography.fernet import Fernet
    raw = os.getenv("SECRET_KEY")
    if not raw:
        if not KEY_FILE.exists():
            KEY_FILE.write_text(Fernet.generate_key().decode())
            try:
                os.chmod(KEY_FILE, 0o600)
            except OSError:
                pass
        raw = KEY_FILE.read_text().strip()
    key = base64.urlsafe_b64encode(hashlib.sha256(raw.encode()).digest())  # any secret string -> a Fernet key
    return Fernet(key)


def _row(session: Session, provider: str) -> Optional[AppSetting]:
    return session.exec(select(AppSetting).where(AppSetting.key == PREFIX + provider)).first()


def save_credential(session: Session, provider: str, api_key: Optional[str], base_url: Optional[str]) -> None:
    row = _row(session, provider) or AppSetting(key=PREFIX + provider)
    old = load_credentials(session).get(provider, {})
    data = {"key": _fernet().encrypt(api_key.encode()).decode() if api_key else old.get("_enc"),
            "hint": api_key[-4:] if api_key else old.get("hint"), "base_url": base_url or None}
    row.value = json.dumps(data)
    session.add(row)


def delete_credential(session: Session, provider: str) -> None:
    row = _row(session, provider)
    if row:
        session.delete(row)


def load_credentials(session: Session) -> dict[str, dict]:
    """{provider: {"api_key", "hint", "base_url", "_enc"}} for the session's company. Undecryptable keys
    (e.g. SECRET_KEY changed) are treated as missing."""
    out: dict[str, dict] = {}
    for row in session.exec(select(AppSetting).where(AppSetting.key.startswith(PREFIX))).all():
        try:
            d = json.loads(row.value or "{}")
        except ValueError:
            continue
        key = None
        if d.get("key"):
            try:
                key = _fernet().decrypt(d["key"].encode()).decode()
            except Exception:  # noqa: BLE001 - wrong secret: unusable, ask the admin to re-enter
                key = None
        out[row.key[len(PREFIX):]] = {"api_key": key, "hint": d.get("hint"), "base_url": d.get("base_url"),
                                      "_enc": d.get("key")}
    return out


@contextmanager
def company_credentials(session: Session):
    """Make this company's keys visible to the providers for the duration of the block."""
    token = _creds.set(load_credentials(session))
    try:
        yield
    finally:
        _creds.reset(token)


def current(provider: str) -> dict:
    return _creds.get().get(provider) or {}
