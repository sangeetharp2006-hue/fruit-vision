from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException, Query

from services.database import DatabaseService

_AUTH_SECRET = os.getenv("FRUITVISION_AUTH_SECRET", "fruitvision_conveyor_secret_key_change_in_prod")
_TOKEN_TTL_SEC = int(os.getenv("AUTH_TOKEN_TTL_SEC", str(7 * 24 * 3600)))


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(dk.hex(), expected_hex)


def create_access_token(user: Dict[str, Any]) -> str:
    payload = {
        "sub": user["id"],
        "username": user["username"],
        "email": user["email"],
        "full_name": user["full_name"],
        "role": user.get("role", "operator"),
        "exp": int(time.time()) + _TOKEN_TTL_SEC,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_AUTH_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        b64, sig = token.rsplit(".", 1)
        expected_sig = hmac.new(_AUTH_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padded = b64 + "=" * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def make_user_dependencies(database_service: DatabaseService):
    def get_optional_user(
        authorization: Optional[str] = Header(default=None),
        token: Optional[str] = Query(default=None),
    ) -> Optional[Dict[str, Any]]:
        raw_token = None
        if authorization and authorization.lower().startswith("bearer "):
            raw_token = authorization.split(" ", 1)[1].strip()
        elif token:
            raw_token = token.strip()
        if not raw_token:
            return None
        payload = decode_access_token(raw_token)
        if not payload or not payload.get("sub"):
            return None
        return database_service.get_user_by_id(payload["sub"])

    def require_current_user(
        authorization: Optional[str] = Header(default=None),
        token: Optional[str] = Query(default=None),
    ) -> Dict[str, Any]:
        user = get_optional_user(authorization=authorization, token=token)
        if not user:
            raise HTTPException(status_code=401, detail="Authentication required.")
        return user

    return get_optional_user, require_current_user


def make_admin_dependency(database_service: DatabaseService):
    _, require_current_user = make_user_dependencies(database_service)

    def require_admin(current_user: Dict[str, Any] = Depends(require_current_user)) -> Dict[str, Any]:
        if str(current_user.get("role", "operator")).lower() != "admin":
            raise HTTPException(status_code=403, detail="Administrator privileges required.")
        return current_user

    return require_admin
