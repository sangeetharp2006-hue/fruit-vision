from __future__ import annotations

from pathlib import Path
import sys

import cv2
from fastapi.testclient import TestClient
import numpy as np
import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from main import create_app
from services.boundary_detector import BoundaryConfig, BoundaryDetector
from services.camera_manager import CameraManager, mask_rtsp_url
from services.database import DatabaseService
from services.fruit_counter import FruitCounter
from services.fruit_detector import DetectionBatch
from services.object_tracker import ObjectTracker


def test_rtsp_credential_masking():
    masked = mask_rtsp_url("rtsp://admin:supersecret123@192.168.1.50:554/Streaming/Channels/101")
    assert "admin" not in masked
    assert "supersecret123" not in masked
    assert "192.168.1.50:554" in masked


def test_boundary_crossing_and_exact_once_counting():
    boundary = BoundaryDetector(
        BoundaryConfig(orientation="vertical", position=0.60, direction="left_to_right", counting_mode="boundary_crossing")
    )
    counter = FruitCounter()

    width, height = 1000, 500  # line_x = 600

    # Frame 1: Apple #1 and Orange #2 before boundary (x=200 and x=400)
    tracks_f1 = [
        {"track_id": 1, "category": "apple", "confidence": 0.92, "centroid": (200.0, 250.0)},
        {"track_id": 2, "category": "orange", "confidence": 0.88, "centroid": (400.0, 250.0)},
    ]
    tracks_f1, crossed_f1 = boundary.evaluate_tracks(tracks_f1, width, height, 1)
    counter.register_active_tracks(tracks_f1)
    counter.process_crossings(crossed_f1, 1)
    assert counter.get_summary()["total_detected"] == 2
    assert counter.get_summary()["total_counted"] == 0

    # Frame 2: Orange #2 crosses boundary (400 -> 620), Apple #1 still before boundary (200 -> 500)
    tracks_f2 = [
        {"track_id": 1, "category": "apple", "confidence": 0.91, "centroid": (500.0, 250.0)},
        {"track_id": 2, "category": "orange", "confidence": 0.89, "centroid": (620.0, 250.0)},
    ]
    tracks_f2, crossed_f2 = boundary.evaluate_tracks(tracks_f2, width, height, 2)
    counter.register_active_tracks(tracks_f2)
    events_f2 = counter.process_crossings(crossed_f2, 2)
    assert len(events_f2) == 1
    assert events_f2[0]["track_id"] == 2
    assert counter.get_summary()["total_counted"] == 1
    assert counter.get_summary()["primary_counts"]["orange"] == 1
    assert counter.get_summary()["primary_counts"]["apple"] == 0

    # Frame 3: Orange #2 jitters back & forth; Apple #1 crosses; Mango #3 & Pear #4 ("other") cross
    tracks_f3 = [
        {"track_id": 1, "category": "apple", "confidence": 0.94, "centroid": (650.0, 250.0)},
        {"track_id": 2, "category": "orange", "confidence": 0.89, "centroid": (590.0, 250.0)},
    ]
    tracks_f3, crossed_f3 = boundary.evaluate_tracks(tracks_f3, width, height, 3)
    counter.register_active_tracks(tracks_f3)
    counter.process_crossings(crossed_f3, 3)

    # Frame 4: Orange #2 crosses line again due to jitter - MUST NOT double count
    tracks_f4 = [
        {"track_id": 2, "category": "orange", "confidence": 0.89, "centroid": (630.0, 250.0)},
    ]
    tracks_f4, crossed_f4 = boundary.evaluate_tracks(tracks_f4, width, height, 4)
    counter.process_crossings(crossed_f4, 4)

    summary = counter.get_summary()
    assert summary["total_counted"] == 2
    assert summary["primary_counts"]["apple"] == 1
    assert summary["primary_counts"]["orange"] == 1
    assert summary["detected_counts"]["apple"] == 1
    assert summary["detected_counts"]["orange"] == 1
    apple_row = next(r for r in summary["category_stats"] if r["key"] == "apple")
    assert apple_row["detected"] == 1 and apple_row["counted"] == 1


def test_all_detected_fruits_counted_once():
    boundary = BoundaryDetector(BoundaryConfig(counting_mode="all_detected"))
    counter = FruitCounter()

    # Frame 1: two fruits detected anywhere in frame -> both counted once immediately
    tracks_f1 = [
        {"track_id": 10, "category": "apple", "confidence": 0.85, "centroid": (150.0, 200.0)},
        {"track_id": 11, "category": "orange", "confidence": 0.78, "centroid": (300.0, 210.0)},
    ]
    tracks_f1, crossed_f1 = boundary.evaluate_tracks(tracks_f1, 640, 360, 1)
    counter.register_active_tracks(tracks_f1)
    counter.process_crossings(crossed_f1, 1)

    # Frame 2: same two fruits still visible + one new banana #12 -> total counted must be 3 (no duplicates)
    tracks_f2 = [
        {"track_id": 10, "category": "apple", "confidence": 0.86, "centroid": (165.0, 200.0)},
        {"track_id": 11, "category": "orange", "confidence": 0.79, "centroid": (315.0, 210.0)},
        {"track_id": 12, "category": "banana", "confidence": 0.91, "centroid": (120.0, 100.0)},
    ]
    tracks_f2, crossed_f2 = boundary.evaluate_tracks(tracks_f2, 640, 360, 2)
    counter.register_active_tracks(tracks_f2)
    counter.process_crossings(crossed_f2, 2)

    summary = counter.get_summary()
    assert summary["total_detected"] == 3
    assert summary["total_counted"] == 3
    assert summary["primary_counts"]["apple"] == 1
    assert summary["primary_counts"]["orange"] == 1
    assert summary["primary_counts"]["banana"] == 1


def test_bytetrack_assigns_persistent_ids():
    tracker = ObjectTracker(frame_rate=30)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    assigned_ids_per_frame = []
    for step in range(5):
        x1 = 50.0 + step * 25.0
        det = DetectionBatch(
            boxes_xyxy=np.array([[x1, 150.0, x1 + 80.0, 230.0]], dtype=np.float32),
            confidences=np.array([0.9], dtype=np.float32),
            class_ids=np.array([47], dtype=np.int32),
            labels=["apple"],
            masks_xy=[np.array([[x1, 150], [x1 + 80, 150], [x1 + 80, 230], [x1, 230]], dtype=np.int32)],
        )
        tracked = tracker.update(det, frame)
        assert len(tracked) == 1
        assigned_ids_per_frame.append(tracked[0]["track_id"])

    # ByteTrack must maintain the exact same track ID across consecutive frames
    assert len(set(assigned_ids_per_frame)) == 1
    assert tracked[0]["category"] == "apple"
    assert tracked[0]["mask_polygon"] is not None


def test_database_session_lifecycle(tmp_path):
    db_file = tmp_path / "test_conveyor.db"
    db = DatabaseService(database_url=f"sqlite:///{db_file.as_posix()}")

    sid = db.create_session(
        input_source="video",
        source_label="conveyor_sample.mp4",
        video_filename="conveyor_sample.mp4",
        boundary_position=0.65,
        boundary_orientation="vertical",
        boundary_direction="left_to_right",
    )
    db.record_counting_event(sid, track_id=1, category="apple", confidence=0.91, frame_number=12)
    db.record_counting_event(sid, track_id=2, category="mango", confidence=0.87, frame_number=25)
    db.finalize_session(
        session_id=sid,
        status="completed",
        total_detected=3,
        total_counted=2,
        counts_by_category={"apple": 1, "mango": 1},
        avg_fps=28.5,
        processing_time_sec=4.2,
        frames_processed=120,
        boundary_position=0.65,
        boundary_orientation="vertical",
        boundary_direction="left_to_right",
    )

    sessions = db.list_sessions()
    assert len(sessions) == 1
    assert sessions[0]["total_counted"] == 2

    detail = db.get_session_detail(sid)
    assert detail is not None
    assert detail["fruit_counts"]["apple"] == 1
    assert detail["fruit_counts"]["mango"] == 1
    assert len(detail["counting_events"]) == 2

    # Verify daily, monthly, yearly & session aggregated reports and CSV exports
    for period in ("daily", "monthly", "yearly", "session"):
        rep = db.get_reports(period=period)
        assert rep["period"] == period
        assert rep["totals"]["total_counted"] == 2
        assert len(rep["rows"]) == 1
        csv_text = db.export_reports_csv(period=period)
        assert "apple" in csv_text.lower() or "2" in csv_text

    sess_csv = db.export_session_csv(sid)
    assert sess_csv is not None and "conveyor_sample.mp4" in sess_csv

    assert db.delete_session(sid) is True
    assert db.get_session_detail(sid) is None


def test_camera_lock_and_error_handling():
    cm = CameraManager()
    with pytest.raises(Exception):
        # Invalid RTSP URL should fail cleanly without exposing credentials
        cm.connect(camera_type="rtsp", rtsp_url="ftp://user:secret@192.168.1.10/stream")
    status = cm.get_status()
    assert status["connected"] is False
    assert "secret" not in (status.get("error_message") or "")


def _app(tmp_path):
    db_file = tmp_path / "api_test.db"
    return create_app(load_model_on_startup=False, database_url=f"sqlite:///{db_file.as_posix()}")


def test_api_video_upload_and_endpoints(tmp_path):
    app = _app(tmp_path)
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Create a tiny valid MP4 file using OpenCV
    video_path = tmp_path / "sample_conveyor.mp4"
    writer = cv2.VideoWriter(
        str(video_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        15.0,
        (320, 240),
    )
    for i in range(15):
        frame = np.full((240, 320, 3), 30, dtype=np.uint8)
        cv2.circle(frame, (40 + i * 15, 120), 25, (0, 0, 220), -1)
        writer.write(frame)
    writer.release()

    # Upload valid MP4
    with open(video_path, "rb") as f:
        resp = client.post("/api/videos/upload", files={"file": ("sample_conveyor.mp4", f, "video/mp4")})
    assert resp.status_code == 200
    meta = resp.json()
    assert meta["width"] == 320
    assert meta["height"] == 240
    assert meta["total_frames"] >= 1

    # Preview JPEG endpoint
    prev_resp = client.get(meta["preview_url"])
    assert prev_resp.status_code == 200
    assert prev_resp.headers["content-type"] == "image/jpeg"

    # Reject invalid extension
    bad_resp = client.post("/api/videos/upload", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert bad_resp.status_code == 400

    # Update virtual boundary via REST
    b_resp = client.put(
        "/api/processing/boundary",
        json={"orientation": "horizontal", "position": 0.55, "direction": "top_to_bottom"},
    )
    assert b_resp.status_code == 200
    assert b_resp.json()["boundary"]["position"] == 0.55

    # Dashboard snapshot
    dash_resp = client.get("/api/dashboard/stats")
    assert dash_resp.status_code == 200
    assert dash_resp.json()["boundary"]["orientation"] == "horizontal"

    # Clean up uploaded test file from backend/uploads
    for uploaded in (BACKEND_ROOT / "uploads").glob(f"{meta['video_id']}_*"):
        uploaded.unlink(missing_ok=True)


def test_api_photo_detection(tmp_path):
    app = _app(tmp_path)
    client = TestClient(app)

    # Create a valid JPG image
    img_path = tmp_path / "test_fruit.jpg"
    img = np.full((240, 320, 3), 240, dtype=np.uint8)
    cv2.circle(img, (160, 120), 40, (20, 120, 240), -1)
    cv2.imwrite(str(img_path), img)

    with open(img_path, "rb") as f:
        resp = client.post("/api/processing/photo", files={"file": ("test_fruit.jpg", f, "image/jpeg")})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["frame"]) > 100
    assert body["stats"]["input_source"] == "photo"
    assert body["stats"]["input_source_label"] == "Uploaded Photo"
    assert body["stats"]["status"] == "completed"

    # Reject invalid image extension
    bad_resp = client.post("/api/processing/photo", files={"file": ("doc.pdf", b"123", "application/pdf")})
    assert bad_resp.status_code == 400


def test_auth_register_login_and_user_isolation(tmp_path):
    app = _app(tmp_path)
    client = TestClient(app)

    import uuid
    uid = uuid.uuid4().hex[:8]
    reg_payload = {
        "full_name": "Test Operator",
        "username": f"op_{uid}",
        "email": f"op_{uid}@example.com",
        "password": "secret123",
    }
    reg_resp = client.post("/api/auth/register", json=reg_payload)
    assert reg_resp.status_code == 200
    reg_data = reg_resp.json()
    assert reg_data["user"]["username"] == f"op_{uid}"
    token = reg_data["access_token"]

    # Duplicate email/username rejected
    dup_resp = client.post("/api/auth/register", json=reg_payload)
    assert dup_resp.status_code == 409

    # /api/auth/me requires valid bearer token
    assert client.get("/api/auth/me").status_code == 401
    me_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["email"] == f"op_{uid}@example.com"

    # Login with email or username
    login_resp = client.post(
        "/api/auth/login",
        json={"identifier": f"op_{uid}@example.com", "password": "secret123"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["access_token"]

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"identifier": f"op_{uid}", "password": "wrongpass"},
    )
    assert bad_login.status_code == 401

    # Photo detection authenticated as this user appears in user's daily report
    img_path = tmp_path / "user_fruit.jpg"
    cv2.imwrite(str(img_path), np.full((120, 160, 3), 200, dtype=np.uint8))
    with open(img_path, "rb") as f:
        p_resp = client.post(
            "/api/processing/photo",
            files={"file": ("user_fruit.jpg", f, "image/jpeg")},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert p_resp.status_code == 200

    rep_resp = client.get(
        "/api/history/reports?period=daily",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert rep_resp.status_code == 200
    assert rep_resp.json()["totals"]["sessions_count"] >= 1


def test_audit_logs_rbac_reports_pdf_and_profile(tmp_path):
    app = _app(tmp_path)
    client = TestClient(app)

    import uuid
    tag = uuid.uuid4().hex[:8]

    # 1. Register operator & admin accounts
    op_resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Line Operator",
            "username": f"op_{tag}",
            "email": f"op_{tag}@example.com",
            "password": "op_password1",
            "role": "operator",
        },
    )
    assert op_resp.status_code == 200
    op_token = op_resp.json()["access_token"]
    op_user = op_resp.json()["user"]
    assert op_user["role"] == "operator"

    adm_resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Plant Admin",
            "username": f"adm_{tag}",
            "email": f"adm_{tag}@example.com",
            "password": "adm_password1",
            "role": "admin",
        },
    )
    assert adm_resp.status_code == 200
    adm_token = adm_resp.json()["access_token"]
    adm_user = adm_resp.json()["user"]
    assert adm_user["role"] == "admin"

    op_hdr = {"Authorization": f"Bearer {op_token}"}
    adm_hdr = {"Authorization": f"Bearer {adm_token}"}

    # 2. Failed login attempt creates audit log without storing secret
    fail_resp = client.post(
        "/api/auth/login",
        json={"identifier": f"op_{tag}", "password": "wrong_secret_xyz"},
    )
    assert fail_resp.status_code == 401

    # 3. Profile update & password change by operator
    prof_resp = client.put(
        "/api/auth/profile",
        json={"full_name": "Senior Operator"},
        headers=op_hdr,
    )
    assert prof_resp.status_code == 200
    assert prof_resp.json()["user"]["full_name"] == "Senior Operator"

    pw_resp = client.put(
        "/api/auth/password",
        json={"current_password": "op_password1", "new_password": "op_password2"},
        headers=op_hdr,
    )
    assert pw_resp.status_code == 200

    # 4. Detection settings update & Photo processing + processed photo download
    set_resp = client.put(
        "/api/processing/settings",
        json={"conf_threshold": 0.25, "iou_threshold": 0.50},
        headers=op_hdr,
    )
    assert set_resp.status_code == 200
    assert set_resp.json()["model"]["conf_threshold"] == 0.25

    img_path = tmp_path / "op_apple.jpg"
    cv2.imwrite(str(img_path), np.full((120, 160, 3), 210, dtype=np.uint8))
    with open(img_path, "rb") as f:
        p_resp = client.post(
            "/api/processing/photo",
            files={"file": ("op_apple.jpg", f, "image/jpeg")},
            headers=op_hdr,
        )
    assert p_resp.status_code == 200
    sid = p_resp.json()["stats"]["session_id"]

    dl_photo = client.get(f"/api/processing/photo/{sid}/download", headers=op_hdr)
    assert dl_photo.status_code == 200
    assert dl_photo.headers["content-type"].startswith("image/jpeg")

    # 5. Overview metrics, weekly report, and PDF report export
    ov_resp = client.get("/api/dashboard/overview", headers=op_hdr)
    assert ov_resp.status_code == 200
    assert ov_resp.json()["summary"]["images_processed"] >= 1

    wk_resp = client.get("/api/history/reports?period=weekly&record_audit=true", headers=op_hdr)
    assert wk_resp.status_code == 200
    assert wk_resp.json()["period"] == "weekly"

    pdf_resp = client.get("/api/history/reports/download?period=weekly&format=pdf", headers=op_hdr)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert pdf_resp.content.startswith(b"%PDF")

    # 6. Logout logs event
    out_resp = client.post("/api/auth/logout", headers=op_hdr)
    assert out_resp.status_code == 200

    # 7. RBAC: operator cannot list all users (403) and cannot see admin's audit logs
    assert client.get("/api/auth/users", headers=op_hdr).status_code == 403
    assert client.get("/api/auth/users", headers=adm_hdr).status_code == 200
    assert client.get("/api/audit-logs").status_code == 401

    op_logs = client.get(f"/api/audit-logs?user={adm_user['id']}", headers=op_hdr)
    assert op_logs.status_code == 200
    op_items = op_logs.json()["items"]
    assert len(op_items) >= 5
    assert all(item["user_id"] == op_user["id"] for item in op_items)
    op_actions = {item["action"] for item in op_items}
    assert {
        "ACCOUNT_CREATED",
        "LOGIN_FAILED",
        "PROFILE_UPDATED",
        "PASSWORD_CHANGED",
        "SETTINGS_UPDATED",
        "IMAGE_UPLOADED",
        "PROCESSING_COMPLETED",
        "REPORT_GENERATED",
        "REPORT_DOWNLOADED",
        "USER_LOGOUT",
    }.issubset(op_actions)
    assert all("wrong_secret_xyz" not in item["description"] for item in op_items)

    # Admin can inspect logs across accounts and filter specifically to operator
    adm_logs = client.get(f"/api/audit-logs?user={op_user['id']}", headers=adm_hdr)
    assert adm_logs.status_code == 200
    assert any(item["user_id"] == op_user["id"] for item in adm_logs.json()["items"])

    adm_all = client.get("/api/audit-logs", headers=adm_hdr)
    assert adm_all.status_code == 200
    assert any(item["user_id"] == adm_user["id"] for item in adm_all.json()["items"])

    # Audit logs are immutable via HTTP
    first_log_id = op_items[0]["id"]
    assert client.delete(f"/api/audit-logs/{first_log_id}", headers=op_hdr).status_code == 405

