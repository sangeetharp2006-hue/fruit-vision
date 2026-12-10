from __future__ import annotations

import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response

from services.auth_service import make_user_dependencies


def create_history_router(database_service) -> APIRouter:
    router = APIRouter(prefix="/api/history", tags=["history"])
    get_optional_user, _ = make_user_dependencies(database_service)

    def _scoped_user_id(current_user) -> Optional[str]:
        if not current_user:
            return None
        if str(current_user.get("role", "operator")).lower() == "admin":
            return None
        return current_user["id"]

    def _audit(action: str, description: str, status: str = "Success", user=None, record_id: Optional[str] = None) -> None:
        database_service.create_audit_log(
            action=action,
            module="Reports",
            description=description,
            status=status,
            user_id=user["id"] if user else None,
            username=user["username"] if user else "system",
            user_role=user.get("role", "operator") if user else "system",
            record_id=record_id,
        )

    @router.get("/sessions")
    def list_sessions(
        limit: int = Query(default=50, ge=1, le=200),
        input_source: Optional[str] = Query(default=None),
        current_user=Depends(get_optional_user),
    ):
        sessions = database_service.list_sessions(
            limit=limit,
            input_source=input_source,
            user_id=_scoped_user_id(current_user),
        )
        return {"sessions": sessions}

    @router.get("/sessions/{session_id}")
    def get_session(session_id: str):
        detail = database_service.get_session_detail(session_id)
        if not detail:
            raise HTTPException(status_code=404, detail="Session not found.")
        return detail

    @router.get("/sessions/{session_id}/download")
    def download_session_report(
        session_id: str,
        format: str = Query(default="csv", pattern="^(csv|json)$"),
        current_user=Depends(get_optional_user),
    ):
        if format == "json":
            detail = database_service.get_session_detail(session_id)
            if not detail:
                raise HTTPException(status_code=404, detail="Session not found.")
            _audit(
                "REPORT_DOWNLOADED",
                f"Downloaded session {session_id[:8]} report as JSON.",
                user=current_user,
                record_id=session_id,
            )
            return Response(
                content=json.dumps(detail, indent=2),
                media_type="application/json",
                headers={
                    "Content-Disposition": f'attachment; filename="fruitvision_session_{session_id[:8]}.json"'
                },
            )
        csv_text = database_service.export_session_csv(session_id)
        if csv_text is None:
            raise HTTPException(status_code=404, detail="Session not found.")
        _audit(
            "REPORT_DOWNLOADED",
            f"Downloaded session {session_id[:8]} report as CSV.",
            user=current_user,
            record_id=session_id,
        )
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="fruitvision_session_{session_id[:8]}.csv"'
            },
        )

    @router.get("/reports")
    def get_aggregated_reports(
        period: str = Query(default="daily", pattern="^(daily|weekly|monthly|yearly|session)$"),
        input_source: Optional[str] = Query(default=None),
        date_from: Optional[str] = Query(default=None),
        date_to: Optional[str] = Query(default=None),
        search: Optional[str] = Query(default=None),
        record_audit: bool = Query(default=False),
        current_user=Depends(get_optional_user),
    ):
        report = database_service.get_reports(
            period=period,
            input_source=input_source,
            user_id=_scoped_user_id(current_user),
            date_from=date_from,
            date_to=date_to,
            search=search,
        )
        if record_audit:
            _audit(
                "REPORT_GENERATED",
                f"Generated {period} report (source={input_source or 'all'}, rows={len(report.get('rows', []))}).",
                user=current_user,
            )
        return report

    @router.get("/reports/download")
    def download_aggregated_report(
        period: str = Query(default="daily", pattern="^(daily|weekly|monthly|yearly|session)$"),
        format: str = Query(default="csv", pattern="^(csv|json|pdf)$"),
        input_source: Optional[str] = Query(default=None),
        date_from: Optional[str] = Query(default=None),
        date_to: Optional[str] = Query(default=None),
        search: Optional[str] = Query(default=None),
        current_user=Depends(get_optional_user),
    ):
        uid = _scoped_user_id(current_user)
        filename = f"fruitvision_{period}_report.{format}"
        _audit(
            "REPORT_DOWNLOADED",
            f"Downloaded {period} report as {format.upper()} (source={input_source or 'all'}).",
            user=current_user,
        )
        if format == "json":
            report = database_service.get_reports(
                period=period,
                input_source=input_source,
                user_id=uid,
                date_from=date_from,
                date_to=date_to,
                search=search,
            )
            return Response(
                content=json.dumps(report, indent=2),
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )
        if format == "pdf":
            pdf_bytes = database_service.export_reports_pdf(
                period=period,
                input_source=input_source,
                user_id=uid,
                date_from=date_from,
                date_to=date_to,
                search=search,
            )
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )
        csv_text = database_service.export_reports_csv(
            period=period,
            input_source=input_source,
            user_id=uid,
            date_from=date_from,
            date_to=date_to,
            search=search,
        )
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.delete("/sessions/{session_id}")
    def delete_session(session_id: str, current_user=Depends(get_optional_user)):
        deleted = database_service.delete_session(session_id)
        if not deleted:
            _audit(
                "DATA_DELETED",
                f"Failed to delete session {session_id[:8]}: not found.",
                status="Failed",
                user=current_user,
                record_id=session_id,
            )
            raise HTTPException(status_code=404, detail="Session not found.")
        _audit(
            "DATA_DELETED",
            f"Deleted processing session {session_id[:8]} and associated media.",
            status="Success",
            user=current_user,
            record_id=session_id,
        )
        return {"deleted": True, "session_id": session_id}

    return router
