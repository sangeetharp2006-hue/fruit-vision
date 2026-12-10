from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from services.auth_service import make_user_dependencies


def create_audit_router(database_service) -> APIRouter:
    router = APIRouter(prefix="/api/audit-logs", tags=["audit-logs"])
    _, require_current_user = make_user_dependencies(database_service)

    @router.get("")
    def list_audit_logs(
        search: Optional[str] = Query(default=None),
        user_filter: Optional[str] = Query(default=None, alias="user"),
        module: Optional[str] = Query(default=None),
        action: Optional[str] = Query(default=None),
        status: Optional[str] = Query(default=None),
        date_from: Optional[str] = Query(default=None),
        date_to: Optional[str] = Query(default=None),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
        current_user=Depends(require_current_user),
    ):
        return database_service.query_audit_logs(
            viewer_user_id=current_user["id"],
            viewer_role=current_user.get("role", "operator"),
            search=search,
            user_filter=user_filter,
            module_filter=module,
            action_filter=action,
            status_filter=status,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )

    @router.get("/{log_id}")
    def get_audit_log_detail(log_id: str, current_user=Depends(require_current_user)):
        entry = database_service.get_audit_log_by_id(
            log_id=log_id,
            viewer_user_id=current_user["id"],
            viewer_role=current_user.get("role", "operator"),
        )
        if not entry:
            raise HTTPException(status_code=404, detail="Audit log entry not found.")
        return {"log": entry}

    return router
