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
_models: contextvars.ContextVar[dict] = contextvars.ContextVar("company_ai_models", default={})
MODELS_KEY = "ai_models"  # admin-managed model entries (Groq, Grok, DeepSeek, ...) per company or platform-wide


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


def _cred_rows(session: Session, tenant_id: Optional[str]):
    stmt = select(AppSetting).where(AppSetting.key.startswith(PREFIX))
    if tenant_id:  # another tenant's rows (only ever the platform catalog)
        stmt = stmt.where(AppSetting.tenant_id == tenant_id).execution_options(skip_tenant=True)
    return session.exec(stmt).all()


def load_credentials(session: Session, tenant_id: Optional[str] = None) -> dict[str, dict]:
    """{provider: {"api_key", "hint", "base_url", "_enc"}} for the session's company. Undecryptable keys
    (e.g. SECRET_KEY changed) are treated as missing."""
    out: dict[str, dict] = {}
    for row in _cred_rows(session, tenant_id):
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


# ------------------------------------------------------------------ model entries

def _models_row(session: Session, tenant_id: Optional[str] = None) -> Optional[AppSetting]:
    stmt = select(AppSetting).where(AppSetting.key == MODELS_KEY)
    if tenant_id:
        stmt = stmt.where(AppSetting.tenant_id == tenant_id).execution_options(skip_tenant=True)
    return session.exec(stmt).first()


def list_models(session: Session, tenant_id: Optional[str] = None) -> list[dict]:
    """Model entries without keys: [{id, label, kind, base_url, model}]."""
    row = _models_row(session, tenant_id)
    try:
        v = json.loads(row.value) if row and row.value else []
    except ValueError:
        v = []
    return v if isinstance(v, list) else []


def save_models(session: Session, entries: list[dict]) -> None:
    row = _models_row(session) or AppSetting(key=MODELS_KEY)
    row.value = json.dumps(entries)
    session.add(row)


def _platform_id() -> str:
    from .config import PLATFORM_TENANT_ID
    return PLATFORM_TENANT_ID


def load_models(session: Session) -> dict[str, dict]:
    """Every model entry this company may use, with decrypted keys: its own, then the platform's shared ones."""
    from .tenancy import current_tenant
    out: dict[str, dict] = {}
    me = current_tenant(session)
    scopes = [(None, "company")]
    if me != _platform_id():
        scopes.append((_platform_id(), "platform"))
    for tid, scope in scopes:
        creds = load_credentials(session, tid)
        for e in list_models(session, tid):
            c = creds.get(e["id"]) or {}
            out.setdefault(e["id"], {**e, "api_key": c.get("api_key"), "hint": c.get("hint"),
                                     "scope": "company" if (scope == "company" or me == _platform_id()) else "platform"})
    return out


@contextmanager
def company_credentials(session: Session):
    """Make this company's keys and model entries visible to the providers for the duration of the block."""
    token = _creds.set(load_credentials(session))
    mtoken = _models.set(load_models(session))
    try:
        yield
    finally:
        _models.reset(mtoken)
        _creds.reset(token)


def current_models() -> dict[str, dict]:
    return _models.get()


def current(provider: str) -> dict:
    return _creds.get().get(provider) or {}
