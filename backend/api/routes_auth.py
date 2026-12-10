from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from services.auth_service import (
    create_access_token,
    hash_password,
    make_admin_dependency,
    make_user_dependencies,
    verify_password,
)


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    username: str = Field(..., min_length=3, max_length=50, pattern="^[a-zA-Z0-9_.-]+$")
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field(default="operator", pattern="^(operator|admin)$")


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    email: Optional[str] = Field(default=None, min_length=5, max_length=120)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


def create_auth_router(database_service) -> APIRouter:
    router = APIRouter(prefix="/api/auth", tags=["auth"])
    get_optional_user, require_current_user = make_user_dependencies(database_service)
    require_admin = make_admin_dependency(database_service)

    @router.post("/register")
    def register(payload: RegisterRequest):
        email_clean = payload.email.strip().lower()
        username_clean = payload.username.strip().lower()
        if "@" not in email_clean or "." not in email_clean.split("@")[-1]:
            raise HTTPException(status_code=400, detail="Please provide a valid email address.")
        try:
            user = database_service.create_user(
                full_name=payload.full_name.strip(),
                username=username_clean,
                email=email_clean,
                password_hash=hash_password(payload.password),
                role=payload.role,
            )
        except ValueError as exc:
            database_service.create_audit_log(
                action="ACCOUNT_CREATED",
                module="Account",
                description=f"Account creation failed for username '{username_clean}': {exc}",
                status="Failed",
                username=username_clean,
                user_role=payload.role,
            )
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        database_service.create_audit_log(
            action="ACCOUNT_CREATED",
            module="Account",
            description=f"New {user['role']} account '{user['username']}' registered.",
            status="Success",
            user_id=user["id"],
            username=user["username"],
            user_role=user["role"],
            record_id=user["id"],
        )
        token = create_access_token(user)
        return {"access_token": token, "token_type": "bearer", "user": user}

    @router.post("/login")
    def login(payload: LoginRequest):
        identifier_clean = payload.identifier.strip().lower()
        user_record = database_service.get_user_by_identifier(identifier_clean)
        if not user_record or not verify_password(payload.password, user_record["password_hash"]):
            database_service.create_audit_log(
                action="LOGIN_FAILED",
                module="Authentication",
                description=f"Failed sign-in attempt for identifier '{identifier_clean}'.",
                status="Failed",
                user_id=user_record["id"] if user_record else None,
                username=user_record["username"] if user_record else identifier_clean,
                user_role=user_record.get("role", "anonymous") if user_record else "anonymous",
                record_id=user_record["id"] if user_record else None,
            )
            raise HTTPException(status_code=401, detail="Invalid username/email or password.")
        public_user = {k: v for k, v in user_record.items() if k != "password_hash"}
        database_service.create_audit_log(
            action="USER_LOGIN",
            module="Authentication",
            description=f"User '{public_user['username']}' signed in successfully.",
            status="Success",
            user_id=public_user["id"],
            username=public_user["username"],
            user_role=public_user.get("role", "operator"),
            record_id=public_user["id"],
        )
        token = create_access_token(public_user)
        return {"access_token": token, "token_type": "bearer", "user": public_user}

    @router.post("/logout")
    def logout(current_user=Depends(get_optional_user)):
        if current_user:
            database_service.create_audit_log(
                action="USER_LOGOUT",
                module="Authentication",
                description=f"User '{current_user['username']}' logged out.",
                status="Success",
                user_id=current_user["id"],
                username=current_user["username"],
                user_role=current_user.get("role", "operator"),
                record_id=current_user["id"],
            )
        return {"status": "logged_out"}

    @router.get("/me")
    def me(current_user=Depends(require_current_user)):
        return {"user": current_user}

    @router.put("/profile")
    def update_profile(payload: ProfileUpdateRequest, current_user=Depends(require_current_user)):
        if payload.email is not None:
            email_clean = payload.email.strip().lower()
            if "@" not in email_clean or "." not in email_clean.split("@")[-1]:
                raise HTTPException(status_code=400, detail="Please provide a valid email address.")
        try:
            updated = database_service.update_user_profile(
                user_id=current_user["id"],
                full_name=payload.full_name,
                email=payload.email,
            )
        except ValueError as exc:
            database_service.create_audit_log(
                action="PROFILE_UPDATED",
                module="Account",
                description=f"Profile update failed for '{current_user['username']}': {exc}",
                status="Failed",
                user_id=current_user["id"],
                username=current_user["username"],
                user_role=current_user.get("role", "operator"),
                record_id=current_user["id"],
            )
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if not updated:
            raise HTTPException(status_code=404, detail="User not found.")

        database_service.create_audit_log(
            action="PROFILE_UPDATED",
            module="Account",
            description=f"Updated profile details for '{updated['username']}'.",
            status="Success",
            user_id=updated["id"],
            username=updated["username"],
            user_role=updated.get("role", "operator"),
            record_id=updated["id"],
        )
        token = create_access_token(updated)
        return {"user": updated, "access_token": token, "token_type": "bearer"}

    @router.put("/password")
    def change_password(payload: PasswordChangeRequest, current_user=Depends(require_current_user)):
        user_record = database_service.get_user_by_identifier(current_user["username"])
        if not user_record or not verify_password(payload.current_password, user_record["password_hash"]):
            database_service.create_audit_log(
                action="PASSWORD_CHANGED",
                module="Account",
                description=f"Password change failed for '{current_user['username']}': incorrect current password.",
                status="Failed",
                user_id=current_user["id"],
                username=current_user["username"],
                user_role=current_user.get("role", "operator"),
                record_id=current_user["id"],
            )
            raise HTTPException(status_code=400, detail="Current password is incorrect.")

        database_service.update_user_password(current_user["id"], hash_password(payload.new_password))
        database_service.create_audit_log(
            action="PASSWORD_CHANGED",
            module="Account",
            description=f"Password updated for '{current_user['username']}'.",
            status="Success",
            user_id=current_user["id"],
            username=current_user["username"],
            user_role=current_user.get("role", "operator"),
            record_id=current_user["id"],
        )
        return {"status": "password_updated"}

    @router.get("/users")
    def list_users(_admin=Depends(require_admin)):
        return {"users": database_service.list_users()}

    return router
