from __future__ import annotations

from collections import defaultdict
import csv
from datetime import datetime, time as dt_time, timedelta, timezone
import io
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

from fpdf import FPDF
import logging

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    desc,
    or_,
    text,
)
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

from config import DATABASE_URL, PRIMARY_FRUIT_CATEGORIES

logger = logging.getLogger("fruit_conveyor.database")

Base = declarative_base()


def normalize_database_url(database_url: str) -> str:
    """Map Neon/libpq URLs onto the psycopg v3 SQLAlchemy dialect."""
    url = (database_url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _connection_target(database_url: str) -> str:
    try:
        parsed = make_url(database_url)
        host = parsed.host or "local"
        return f"{parsed.drivername} host={host}"
    except Exception:
        return "database"


def _redact_secrets(message: str, database_url: str) -> str:
    redacted = message
    try:
        parsed = make_url(database_url)
        if parsed.password:
            redacted = redacted.replace(str(parsed.password), "***")
    except Exception:
        pass
    return redacted


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(64), primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(160), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="operator")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(String(64), nullable=True, index=True)
    username = Column(String(64), nullable=False, default="system", index=True)
    user_role = Column(String(32), nullable=False, default="system")
    action = Column(String(64), nullable=False, index=True)
    module = Column(String(64), nullable=False, index=True)
    description = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="Success", index=True)
    record_id = Column(String(128), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)


class ProcessingSession(Base):
    __tablename__ = "processing_sessions"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(String(64), nullable=True, index=True)
    input_source = Column(String(32), nullable=False)  # "camera" | "video" | "photo"
    source_label = Column(String(255), nullable=False)
    video_filename = Column(String(255), nullable=True)
    status = Column(String(32), nullable=False, default="running")
    start_time = Column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)
    end_time = Column(DateTime(timezone=True), nullable=True)

    total_detected = Column(Integer, nullable=False, default=0)
    total_counted = Column(Integer, nullable=False, default=0)
    total_categories = Column(Integer, nullable=False, default=0)
    avg_fps = Column(Float, nullable=False, default=0.0)
    processing_time_sec = Column(Float, nullable=False, default=0.0)
    frames_processed = Column(Integer, nullable=False, default=0)

    boundary_position = Column(Float, nullable=False, default=0.6)
    boundary_orientation = Column(String(32), nullable=False, default="vertical")
    boundary_direction = Column(String(32), nullable=False, default="left_to_right")
    processed_media_path = Column(String(512), nullable=True)
    error_message = Column(Text, nullable=True)

    fruit_counts = relationship(
        "SessionFruitCount",
        back_populates="session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    counting_events = relationship(
        "CountingEvent",
        back_populates="session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class SessionFruitCount(Base):
    __tablename__ = "session_fruit_counts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(
        String(64), ForeignKey("processing_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category = Column(String(64), nullable=False)
    count = Column(Integer, nullable=False, default=0)

    __table_args__ = (UniqueConstraint("session_id", "category", name="uq_session_fruit_category"),)

    session = relationship("ProcessingSession", back_populates="fruit_counts")


class CountingEvent(Base):
    __tablename__ = "counting_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(
        String(64), ForeignKey("processing_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    track_id = Column(Integer, nullable=False)
    category = Column(String(64), nullable=False)
    confidence = Column(Float, nullable=False)
    frame_number = Column(Integer, nullable=False, default=0)
    timestamp = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    session = relationship("ProcessingSession", back_populates="counting_events")


class DatabaseService:
    """Manages SQLite persistence for processing sessions, fruit counts, and crossing events."""

    def __init__(self, database_url: str = DATABASE_URL) -> None:
        self.database_url = normalize_database_url(database_url)
        is_sqlite = self.database_url.startswith("sqlite")
        target = _connection_target(self.database_url)
        engine_kwargs: Dict[str, Any] = {"future": True, "pool_pre_ping": True}
        if is_sqlite:
            engine_kwargs["connect_args"] = {"check_same_thread": False}
        else:
            # Neon drops idle connections; recycle and ping before checkout.
            engine_kwargs.update(
                pool_size=5,
                max_overflow=10,
                pool_timeout=30,
                pool_recycle=300,
                connect_args={"connect_timeout": 10},
            )
        logger.info("Opening database connection (%s)", target)
        try:
            self.engine = create_engine(self.database_url, **engine_kwargs)
            self.SessionLocal = sessionmaker(
                bind=self.engine, autoflush=False, autocommit=False, expire_on_commit=False
            )
            Base.metadata.create_all(bind=self.engine)
            if is_sqlite:
                with self.engine.begin() as conn:
                    session_cols = {
                        row[1] for row in conn.exec_driver_sql("PRAGMA table_info(processing_sessions)").fetchall()
                    }
                    if "user_id" not in session_cols:
                        conn.exec_driver_sql("ALTER TABLE processing_sessions ADD COLUMN user_id VARCHAR(64)")
                    if "processed_media_path" not in session_cols:
                        conn.exec_driver_sql(
                            "ALTER TABLE processing_sessions ADD COLUMN processed_media_path VARCHAR(512)"
                        )
                    user_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(users)").fetchall()}
                    if "role" not in user_cols:
                        conn.exec_driver_sql(
                            "ALTER TABLE users ADD COLUMN role VARCHAR(32) NOT NULL DEFAULT 'operator'"
                        )
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:
            detail = _redact_secrets(str(exc), self.database_url)
            logger.error("Database connection failed (%s): %s", target, detail)
            raise RuntimeError(f"Database connection failed ({target})") from None
        logger.info("Database connection established (%s)", target)

    def check_connection(self) -> Dict[str, Any]:
        """Return connectivity for health checks. Never includes credentials or host."""
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return {"connected": True, "dialect": self.engine.dialect.name}
        except Exception as exc:
            logger.error("Database health check failed: %s", type(exc).__name__)
            return {"connected": False, "dialect": self.engine.dialect.name}

    def _get_db(self) -> Session:
        return self.SessionLocal()

    def create_user(
        self,
        full_name: str,
        username: str,
        email: str,
        password_hash: str,
        role: str = "operator",
    ) -> Dict[str, Any]:
        norm_role = "admin" if str(role).strip().lower() == "admin" else "operator"
        with self._get_db() as db:
            if db.query(User).filter(User.username == username).first():
                raise ValueError("Username is already registered.")
            if db.query(User).filter(User.email == email).first():
                raise ValueError("Email is already registered.")
            user = User(
                id=str(uuid.uuid4()),
                full_name=full_name,
                username=username,
                email=email,
                password_hash=password_hash,
                role=norm_role,
                created_at=utc_now(),
            )
            db.add(user)
            db.commit()
            return self._serialize_user(user)

    def update_user_profile(
        self,
        user_id: str,
        full_name: Optional[str] = None,
        email: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._get_db() as db:
            user = db.get(User, user_id)
            if not user:
                return None
            if email is not None:
                clean_email = email.strip().lower()
                conflict = db.query(User).filter(User.email == clean_email, User.id != user_id).first()
                if conflict:
                    raise ValueError("Email is already registered by another account.")
                user.email = clean_email
            if full_name is not None:
                clean_name = full_name.strip()
                if len(clean_name) < 2:
                    raise ValueError("Full name must be at least 2 characters.")
                user.full_name = clean_name
            db.commit()
            return self._serialize_user(user)

    def update_user_password(self, user_id: str, new_password_hash: str) -> bool:
        with self._get_db() as db:
            user = db.get(User, user_id)
            if not user:
                return False
            user.password_hash = new_password_hash
            db.commit()
            return True

    def list_users(self) -> List[Dict[str, Any]]:
        with self._get_db() as db:
            rows = db.query(User).order_by(User.created_at.asc()).all()
            return [self._serialize_user(u) for u in rows]

    def get_user_by_identifier(self, identifier: str) -> Optional[Dict[str, Any]]:
        with self._get_db() as db:
            user = (
                db.query(User)
                .filter((User.email == identifier) | (User.username == identifier))
                .first()
            )
            if not user:
                return None
            data = self._serialize_user(user)
            data["password_hash"] = user.password_hash
            return data

    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self._get_db() as db:
            user = db.get(User, user_id)
            return self._serialize_user(user) if user else None

    @staticmethod
    def _serialize_user(u: User) -> Dict[str, Any]:
        return {
            "id": u.id,
            "full_name": u.full_name,
            "username": u.username,
            "email": u.email,
            "role": u.role or "operator",
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }

    def create_session(
        self,
        input_source: str,
        source_label: str,
        video_filename: Optional[str] = None,
        boundary_position: float = 0.6,
        boundary_orientation: str = "vertical",
        boundary_direction: str = "any",
        session_id: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> str:
        sid = session_id or str(uuid.uuid4())
        with self._get_db() as db:
            record = ProcessingSession(
                id=sid,
                user_id=user_id,
                input_source=input_source,
                source_label=source_label,
                video_filename=video_filename,
                status="running",
                start_time=utc_now(),
                boundary_position=boundary_position,
                boundary_orientation=boundary_orientation,
                boundary_direction=boundary_direction,
            )
            db.add(record)
            db.commit()
        return sid

    def record_counting_event(
        self,
        session_id: str,
        track_id: int,
        category: str,
        confidence: float,
        frame_number: int,
        timestamp: Optional[datetime] = None,
    ) -> None:
        with self._get_db() as db:
            event = CountingEvent(
                session_id=session_id,
                track_id=int(track_id),
                category=category,
                confidence=float(confidence),
                frame_number=int(frame_number),
                timestamp=timestamp or utc_now(),
            )
            db.add(event)
            db.commit()

    def update_session_stats(
        self,
        session_id: str,
        total_detected: int,
        total_counted: int,
        counts_by_category: Dict[str, int],
        avg_fps: float,
        processing_time_sec: float,
        frames_processed: int,
        boundary_position: float,
        boundary_orientation: str,
        boundary_direction: str,
        status: Optional[str] = None,
        error_message: Optional[str] = None,
        processed_media_path: Optional[str] = None,
    ) -> None:
        with self._get_db() as db:
            record = db.get(ProcessingSession, session_id)
            if not record:
                return
            record.total_detected = int(total_detected)
            record.total_counted = int(total_counted)
            record.total_categories = sum(1 for v in counts_by_category.values() if v > 0)
            record.avg_fps = round(float(avg_fps), 2)
            record.processing_time_sec = round(float(processing_time_sec), 2)
            record.frames_processed = int(frames_processed)
            record.boundary_position = float(boundary_position)
            record.boundary_orientation = boundary_orientation
            record.boundary_direction = boundary_direction
            if status:
                record.status = status
            if error_message is not None:
                record.error_message = error_message
            if processed_media_path is not None:
                record.processed_media_path = processed_media_path

            existing = {fc.category: fc for fc in record.fruit_counts}
            for cat, cnt in counts_by_category.items():
                if cat in existing:
                    existing[cat].count = int(cnt)
                else:
                    db.add(SessionFruitCount(session_id=session_id, category=cat, count=int(cnt)))
            db.commit()

    def finalize_session(
        self,
        session_id: str,
        status: str,
        total_detected: int,
        total_counted: int,
        counts_by_category: Dict[str, int],
        avg_fps: float,
        processing_time_sec: float,
        frames_processed: int,
        boundary_position: float,
        boundary_orientation: str,
        boundary_direction: str,
        error_message: Optional[str] = None,
        processed_media_path: Optional[str] = None,
    ) -> None:
        with self._get_db() as db:
            record = db.get(ProcessingSession, session_id)
            if not record:
                return
            record.end_time = utc_now()
            record.status = status
            record.total_detected = int(total_detected)
            record.total_counted = int(total_counted)
            record.total_categories = sum(1 for v in counts_by_category.values() if v > 0)
            record.avg_fps = round(float(avg_fps), 2)
            record.processing_time_sec = round(float(processing_time_sec), 2)
            record.frames_processed = int(frames_processed)
            record.boundary_position = float(boundary_position)
            record.boundary_orientation = boundary_orientation
            record.boundary_direction = boundary_direction
            if error_message is not None:
                record.error_message = error_message
            if processed_media_path is not None:
                record.processed_media_path = processed_media_path

            existing = {fc.category: fc for fc in record.fruit_counts}
            for cat, cnt in counts_by_category.items():
                if cat in existing:
                    existing[cat].count = int(cnt)
                else:
                    db.add(SessionFruitCount(session_id=session_id, category=cat, count=int(cnt)))
            db.commit()

    def list_sessions(
        self,
        limit: int = 50,
        input_source: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        with self._get_db() as db:
            query = db.query(ProcessingSession).order_by(desc(ProcessingSession.start_time))
            if user_id:
                query = query.filter(ProcessingSession.user_id == user_id)
            if input_source in ("camera", "video", "photo"):
                query = query.filter(ProcessingSession.input_source == input_source)
            rows = query.limit(limit).all()
            return [self._serialize_session(r, include_events=False) for r in rows]

    def get_session_detail(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._get_db() as db:
            record = db.get(ProcessingSession, session_id)
            if not record:
                return None
            return self._serialize_session(record, include_events=True)

    def delete_session(self, session_id: str) -> bool:
        with self._get_db() as db:
            record = db.get(ProcessingSession, session_id)
            if not record:
                return False
            media_path = record.processed_media_path
            db.delete(record)
            db.commit()
            if media_path:
                try:
                    p = Path(media_path)
                    if p.exists():
                        p.unlink(missing_ok=True)
                except Exception:
                    pass
            return True

    def get_processed_media_path(self, session_id: str) -> Optional[Path]:
        with self._get_db() as db:
            record = db.get(ProcessingSession, session_id)
            if not record or not record.processed_media_path:
                return None
            p = Path(record.processed_media_path)
            return p if p.exists() else None

    @staticmethod
    def _parse_date_bound(value: Optional[str], end_of_day: bool = False) -> Optional[datetime]:
        if not value:
            return None
        raw = value.strip()
        if not raw:
            return None
        try:
            if len(raw) == 10:
                d = datetime.strptime(raw, "%Y-%m-%d").date()
                t = dt_time(23, 59, 59, 999999) if end_of_day else dt_time(0, 0, 0)
                local_dt = datetime.combine(d, t).astimezone()
                return local_dt.astimezone(timezone.utc)
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            return None

    def get_reports(
        self,
        period: str = "daily",
        input_source: Optional[str] = None,
        limit: int = 500,
        user_id: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Aggregate processing sessions into daily, weekly, monthly, yearly, or session-wise reports."""
        valid_periods = {"daily", "weekly", "monthly", "yearly", "session"}
        norm_period = period if period in valid_periods else "daily"

        start_bound = self._parse_date_bound(date_from, end_of_day=False)
        end_bound = self._parse_date_bound(date_to, end_of_day=True)
        needle = (search or "").strip().lower()

        with self._get_db() as db:
            query = db.query(ProcessingSession).order_by(desc(ProcessingSession.start_time))
            if user_id:
                query = query.filter(ProcessingSession.user_id == user_id)
            if input_source in ("camera", "video", "photo"):
                query = query.filter(ProcessingSession.input_source == input_source)
            if start_bound is not None:
                query = query.filter(ProcessingSession.start_time >= start_bound)
            if end_bound is not None:
                query = query.filter(ProcessingSession.start_time <= end_bound)
            records = query.limit(limit).all()

        if needle:
            filtered: List[ProcessingSession] = []
            for r in records:
                haystack = " ".join(
                    [
                        r.id or "",
                        r.input_source or "",
                        r.source_label or "",
                        r.video_filename or "",
                        r.status or "",
                        " ".join(fc.category for fc in r.fruit_counts if fc.count > 0),
                    ]
                ).lower()
                if needle in haystack:
                    filtered.append(r)
            records = filtered

        if norm_period == "session":
            rows = []
            for r in records:
                counts = {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES}
                other_cnt = 0
                for fc in r.fruit_counts:
                    if fc.category in counts:
                        counts[fc.category] += int(fc.count)
                    else:
                        other_cnt += int(fc.count)
                counts["other"] = other_cnt

                rows.append(
                    {
                        "period_key": r.id,
                        "label": r.video_filename or r.source_label,
                        "session_id": r.id,
                        "input_source": r.input_source,
                        "source_label": r.source_label,
                        "video_filename": r.video_filename,
                        "status": r.status,
                        "start_time": r.start_time.isoformat() if r.start_time else None,
                        "end_time": r.end_time.isoformat() if r.end_time else None,
                        "sessions_count": 1,
                        "total_detected": int(r.total_detected),
                        "total_counted": int(r.total_counted),
                        "avg_fps": round(float(r.avg_fps or 0.0), 2),
                        "processing_time_sec": round(float(r.processing_time_sec or 0.0), 2),
                        "frames_processed": int(r.frames_processed or 0),
                        "has_processed_media": bool(
                            r.processed_media_path and Path(r.processed_media_path).exists()
                        ),
                        "fruit_counts": counts,
                    }
                )
        else:
            buckets: Dict[str, Dict[str, Any]] = {}
            for r in records:
                dt = r.start_time or utc_now()
                if dt.tzinfo is not None:
                    dt_local = dt.astimezone()
                else:
                    dt_local = dt

                if norm_period == "daily":
                    key = dt_local.strftime("%Y-%m-%d")
                    label = dt_local.strftime("%b %d, %Y")
                elif norm_period == "weekly":
                    iso_year, iso_week, _ = dt_local.isocalendar()
                    key = f"{iso_year}-W{iso_week:02d}"
                    monday = dt_local - timedelta(days=dt_local.weekday())
                    sunday = monday + timedelta(days=6)
                    label = f"W{iso_week:02d} ({monday.strftime('%b %d')} - {sunday.strftime('%b %d, %Y')})"
                elif norm_period == "monthly":
                    key = dt_local.strftime("%Y-%m")
                    label = dt_local.strftime("%B %Y")
                else:
                    key = dt_local.strftime("%Y")
                    label = dt_local.strftime("%Y")

                if key not in buckets:
                    buckets[key] = {
                        "period_key": key,
                        "label": label,
                        "sessions_count": 0,
                        "total_detected": 0,
                        "total_counted": 0,
                        "fps_sum": 0.0,
                        "processing_time_sec": 0.0,
                        "frames_processed": 0,
                        "sources": defaultdict(int),
                        "fruit_counts": {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES} | {"other": 0},
                    }

                b = buckets[key]
                b["sessions_count"] += 1
                b["total_detected"] += int(r.total_detected or 0)
                b["total_counted"] += int(r.total_counted or 0)
                b["fps_sum"] += float(r.avg_fps or 0.0)
                b["processing_time_sec"] += float(r.processing_time_sec or 0.0)
                b["frames_processed"] += int(r.frames_processed or 0)
                b["sources"][r.input_source] += 1

                for fc in r.fruit_counts:
                    if fc.category in b["fruit_counts"]:
                        b["fruit_counts"][fc.category] += int(fc.count)
                    else:
                        b["fruit_counts"]["other"] += int(fc.count)

            rows = []
            for key in sorted(buckets.keys(), reverse=True):
                b = buckets[key]
                sc = max(1, b["sessions_count"])
                rows.append(
                    {
                        "period_key": b["period_key"],
                        "label": b["label"],
                        "sessions_count": b["sessions_count"],
                        "total_detected": b["total_detected"],
                        "total_counted": b["total_counted"],
                        "avg_fps": round(b["fps_sum"] / sc, 2),
                        "processing_time_sec": round(b["processing_time_sec"], 2),
                        "frames_processed": b["frames_processed"],
                        "sources": dict(b["sources"]),
                        "fruit_counts": b["fruit_counts"],
                    }
                )

        totals_fruit = {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES} | {"other": 0}
        total_sessions = 0
        total_detected = 0
        total_counted = 0
        total_time = 0.0
        for row in rows:
            total_sessions += row["sessions_count"]
            total_detected += row["total_detected"]
            total_counted += row["total_counted"]
            total_time += row["processing_time_sec"]
            for k in totals_fruit:
                totals_fruit[k] += row["fruit_counts"].get(k, 0)

        return {
            "period": norm_period,
            "input_source": input_source or "all",
            "totals": {
                "sessions_count": total_sessions,
                "total_detected": total_detected,
                "total_counted": total_counted,
                "processing_time_sec": round(total_time, 2),
                "fruit_counts": totals_fruit,
            },
            "rows": rows,
        }

    def export_reports_csv(
        self,
        period: str = "daily",
        input_source: Optional[str] = None,
        user_id: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        search: Optional[str] = None,
    ) -> str:
        """Render aggregated daily/weekly/monthly/yearly/session report as CSV text."""
        report = self.get_reports(
            period=period,
            input_source=input_source,
            user_id=user_id,
            date_from=date_from,
            date_to=date_to,
            search=search,
        )
        buf = io.StringIO()
        writer = csv.writer(buf)

        if report["period"] == "session":
            writer.writerow(
                [
                    "Session ID",
                    "Input Source",
                    "Source / Filename",
                    "Status",
                    "Start Time",
                    "End Time",
                    "Total Detected",
                    "Total Counted",
                    "Apple",
                    "Orange",
                    "Banana",
                    "Mango",
                    "Grapes",
                    "Other",
                    "Avg FPS",
                    "Processing Time (s)",
                ]
            )
            for row in report["rows"]:
                fc = row["fruit_counts"]
                writer.writerow(
                    [
                        row["session_id"],
                        row["input_source"],
                        row["label"],
                        row["status"],
                        row["start_time"] or "",
                        row["end_time"] or "",
                        row["total_detected"],
                        row["total_counted"],
                        fc.get("apple", 0),
                        fc.get("orange", 0),
                        fc.get("banana", 0),
                        fc.get("mango", 0),
                        fc.get("grapes", 0),
                        fc.get("other", 0),
                        row["avg_fps"],
                        row["processing_time_sec"],
                    ]
                )
        else:
            writer.writerow(
                [
                    "Period",
                    "Label",
                    "Sessions",
                    "Total Detected",
                    "Total Counted",
                    "Apple",
                    "Orange",
                    "Banana",
                    "Mango",
                    "Grapes",
                    "Other",
                    "Avg FPS",
                    "Processing Time (s)",
                ]
            )
            for row in report["rows"]:
                fc = row["fruit_counts"]
                writer.writerow(
                    [
                        row["period_key"],
                        row["label"],
                        row["sessions_count"],
                        row["total_detected"],
                        row["total_counted"],
                        fc.get("apple", 0),
                        fc.get("orange", 0),
                        fc.get("banana", 0),
                        fc.get("mango", 0),
                        fc.get("grapes", 0),
                        fc.get("other", 0),
                        row["avg_fps"],
                        row["processing_time_sec"],
                    ]
                )
        return buf.getvalue()

    @staticmethod
    def _pdf_safe(text: Any) -> str:
        return str(text if text is not None else "").encode("latin-1", errors="replace").decode("latin-1")

    def export_reports_pdf(
        self,
        period: str = "daily",
        input_source: Optional[str] = None,
        user_id: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        search: Optional[str] = None,
    ) -> bytes:
        """Render production analytics report as a structured PDF document."""
        report = self.get_reports(
            period=period,
            input_source=input_source,
            user_id=user_id,
            date_from=date_from,
            date_to=date_to,
            search=search,
        )
        pdf = FPDF(orientation="L", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=14)
        pdf.add_page()

        # Header banner
        pdf.set_fill_color(23, 37, 84)
        pdf.rect(10, 10, 277, 18, style="F")
        pdf.set_xy(14, 13)
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_text_color(255, 255, 255)
        pdf.cell(0, 6, "FruitVision Industrial Analytics - Production Report")
        pdf.set_xy(14, 20)
        pdf.set_font("Helvetica", "", 9)
        meta = (
            f"Period: {report['period'].title()}   |   Source: {(report['input_source'] or 'all').title()}"
            f"   |   Range: {date_from or 'All'} to {date_to or 'Now'}"
            f"   |   Generated: {utc_now().strftime('%Y-%m-%d %H:%M UTC')}"
        )
        pdf.cell(0, 5, self._pdf_safe(meta))

        # Summary KPI row
        totals = report.get("totals", {})
        fc_totals = totals.get("fruit_counts", {})
        pdf.set_xy(10, 32)
        pdf.set_text_color(23, 37, 84)
        pdf.set_font("Helvetica", "B", 10)
        kpi_line = (
            f"Total Sessions: {totals.get('sessions_count', 0)}    "
            f"Total Detected: {totals.get('total_detected', 0)}    "
            f"Total Counted: {totals.get('total_counted', 0)}    "
            f"Duration: {totals.get('processing_time_sec', 0)}s    "
            f"Apple: {fc_totals.get('apple', 0)}  "
            f"Orange: {fc_totals.get('orange', 0)}  "
            f"Banana: {fc_totals.get('banana', 0)}  "
            f"Mango: {fc_totals.get('mango', 0)}  "
            f"Grapes: {fc_totals.get('grapes', 0)}"
        )
        pdf.cell(0, 8, self._pdf_safe(kpi_line), ln=1)

        # Table header
        is_session = report["period"] == "session"
        if is_session:
            cols = [
                ("Source / File", 58),
                ("Type", 20),
                ("Status", 24),
                ("Detected", 20),
                ("Counted", 20),
                ("Apple", 18),
                ("Orange", 18),
                ("Banana", 18),
                ("Mango", 18),
                ("Grapes", 18),
                ("FPS", 18),
                ("Dur(s)", 27),
            ]
        else:
            cols = [
                ("Period Label", 68),
                ("Sessions", 22),
                ("Detected", 24),
                ("Counted", 24),
                ("Apple", 20),
                ("Orange", 20),
                ("Banana", 20),
                ("Mango", 20),
                ("Grapes", 20),
                ("Avg FPS", 19),
                ("Dur(s)", 20),
            ]

        def draw_header() -> None:
            pdf.set_fill_color(234, 243, 255)
            pdf.set_text_color(23, 37, 84)
            pdf.set_font("Helvetica", "B", 8.5)
            for title, width in cols:
                pdf.cell(width, 7, title, border=1, fill=True, align="L" if width > 30 else "R")
            pdf.ln()

        draw_header()
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(30, 41, 59)

        rows = report.get("rows", [])
        if not rows:
            pdf.cell(sum(w for _, w in cols), 10, "No processing sessions match the selected filters.", border=1, align="C")
            pdf.ln()
        else:
            for row in rows[:250]:
                if pdf.get_y() > 185:
                    pdf.add_page()
                    draw_header()
                    pdf.set_font("Helvetica", "", 8.5)
                    pdf.set_text_color(30, 41, 59)
                fc = row.get("fruit_counts", {})
                if is_session:
                    vals = [
                        (str(row.get("label") or "")[:32], "L"),
                        (str(row.get("input_source") or "").upper(), "R"),
                        (str(row.get("status") or ""), "R"),
                        (row.get("total_detected", 0), "R"),
                        (row.get("total_counted", 0), "R"),
                        (fc.get("apple", 0), "R"),
                        (fc.get("orange", 0), "R"),
                        (fc.get("banana", 0), "R"),
                        (fc.get("mango", 0), "R"),
                        (fc.get("grapes", 0), "R"),
                        (row.get("avg_fps", 0), "R"),
                        (row.get("processing_time_sec", 0), "R"),
                    ]
                else:
                    vals = [
                        (str(row.get("label") or "")[:38], "L"),
                        (row.get("sessions_count", 0), "R"),
                        (row.get("total_detected", 0), "R"),
                        (row.get("total_counted", 0), "R"),
                        (fc.get("apple", 0), "R"),
                        (fc.get("orange", 0), "R"),
                        (fc.get("banana", 0), "R"),
                        (fc.get("mango", 0), "R"),
                        (fc.get("grapes", 0), "R"),
                        (row.get("avg_fps", 0), "R"),
                        (row.get("processing_time_sec", 0), "R"),
                    ]
                for idx, (val, align) in enumerate(vals):
                    pdf.cell(cols[idx][1], 6.5, self._pdf_safe(val), border=1, align=align)
                pdf.ln()

        raw_out = pdf.output()
        return bytes(raw_out)

    def get_overview_metrics(self, user_id: Optional[str] = None) -> Dict[str, Any]:
        """Return real persisted metrics and analytics for Dashboard Overview."""
        with self._get_db() as db:
            query = db.query(ProcessingSession).order_by(desc(ProcessingSession.start_time))
            if user_id:
                query = query.filter(ProcessingSession.user_id == user_id)
            sessions = query.all()

        total_detected = 0
        total_counted = 0
        videos_processed = 0
        images_processed = 0
        camera_sessions = 0
        fruit_totals = {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES} | {"other": 0}

        for s in sessions:
            total_detected += int(s.total_detected or 0)
            total_counted += int(s.total_counted or 0)
            if s.input_source == "video":
                videos_processed += 1
            elif s.input_source == "photo":
                images_processed += 1
            elif s.input_source == "camera":
                camera_sessions += 1
            for fc in s.fruit_counts:
                if fc.category in fruit_totals:
                    fruit_totals[fc.category] += int(fc.count)
                else:
                    fruit_totals["other"] += int(fc.count)

        daily_report = self.get_reports(period="daily", limit=300, user_id=user_id)
        weekly_report = self.get_reports(period="weekly", limit=300, user_id=user_id)

        recent_activities = [self._serialize_session(s, include_events=False) for s in sessions[:8]]
        recent_reports = daily_report["rows"][:5]

        return {
            "summary": {
                "total_detected": total_detected,
                "total_counted": total_counted,
                "videos_processed": videos_processed,
                "images_processed": images_processed,
                "camera_sessions": camera_sessions,
                "total_sessions": len(sessions),
            },
            "fruit_distribution": fruit_totals,
            "daily_stats": list(reversed(daily_report["rows"][:14])),
            "weekly_stats": list(reversed(weekly_report["rows"][:8])),
            "recent_activities": recent_activities,
            "recent_reports": recent_reports,
        }

    def create_audit_log(
        self,
        action: str,
        module: str,
        description: str,
        status: str = "Success",
        user_id: Optional[str] = None,
        username: Optional[str] = None,
        user_role: Optional[str] = None,
        record_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        norm_status = "Failed" if str(status).strip().lower() in ("failed", "error") else "Success"
        with self._get_db() as db:
            entry = AuditLog(
                id=f"log-{uuid.uuid4().hex[:12]}",
                user_id=user_id,
                username=(username or "system")[:64],
                user_role=(user_role or ("operator" if user_id else "system"))[:32],
                action=str(action)[:64],
                module=str(module)[:64],
                description=str(description)[:1000],
                status=norm_status,
                record_id=str(record_id)[:128] if record_id else None,
                created_at=utc_now(),
            )
            db.add(entry)
            db.commit()
            return self._serialize_audit_log(entry)

    def query_audit_logs(
        self,
        viewer_user_id: Optional[str] = None,
        viewer_role: str = "operator",
        search: Optional[str] = None,
        user_filter: Optional[str] = None,
        module_filter: Optional[str] = None,
        action_filter: Optional[str] = None,
        status_filter: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        is_admin = str(viewer_role).lower() == "admin"
        page = max(1, int(page))
        page_size = min(100, max(1, int(page_size)))
        start_bound = self._parse_date_bound(date_from, end_of_day=False)
        end_bound = self._parse_date_bound(date_to, end_of_day=True)

        with self._get_db() as db:
            base_q = db.query(AuditLog)
            if not is_admin:
                if not viewer_user_id:
                    return {
                        "items": [],
                        "total": 0,
                        "page": page,
                        "page_size": page_size,
                        "total_pages": 1,
                        "available_modules": [],
                        "available_actions": [],
                    }
                base_q = base_q.filter(AuditLog.user_id == viewer_user_id)
            elif user_filter and user_filter.lower() != "all":
                base_q = base_q.filter(
                    or_(AuditLog.user_id == user_filter, AuditLog.username == user_filter)
                )

            available_modules = sorted(
                {row[0] for row in base_q.with_entities(AuditLog.module).distinct().all() if row[0]}
            )
            available_actions = sorted(
                {row[0] for row in base_q.with_entities(AuditLog.action).distinct().all() if row[0]}
            )

            filtered_q = base_q
            if module_filter and module_filter.lower() != "all":
                filtered_q = filtered_q.filter(AuditLog.module == module_filter)
            if action_filter and action_filter.lower() != "all":
                filtered_q = filtered_q.filter(AuditLog.action == action_filter)
            if status_filter and status_filter.lower() != "all":
                filtered_q = filtered_q.filter(AuditLog.status == status_filter)
            if start_bound is not None:
                filtered_q = filtered_q.filter(AuditLog.created_at >= start_bound)
            if end_bound is not None:
                filtered_q = filtered_q.filter(AuditLog.created_at <= end_bound)
            if search and search.strip():
                pattern = f"%{search.strip()}%"
                filtered_q = filtered_q.filter(
                    or_(
                        AuditLog.id.ilike(pattern),
                        AuditLog.username.ilike(pattern),
                        AuditLog.action.ilike(pattern),
                        AuditLog.module.ilike(pattern),
                        AuditLog.description.ilike(pattern),
                        AuditLog.record_id.ilike(pattern),
                    )
                )

            total = filtered_q.count()
            total_pages = max(1, (total + page_size - 1) // page_size)
            offset = (page - 1) * page_size
            rows = (
                filtered_q.order_by(desc(AuditLog.created_at))
                .offset(offset)
                .limit(page_size)
                .all()
            )
            items = [self._serialize_audit_log(r) for r in rows]

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "available_modules": available_modules,
            "available_actions": available_actions,
        }

    def get_audit_log_by_id(
        self,
        log_id: str,
        viewer_user_id: Optional[str] = None,
        viewer_role: str = "operator",
    ) -> Optional[Dict[str, Any]]:
        with self._get_db() as db:
            row = db.get(AuditLog, log_id)
            if not row:
                return None
            if str(viewer_role).lower() != "admin" and row.user_id != viewer_user_id:
                return None
            return self._serialize_audit_log(row)

    @staticmethod
    def _serialize_audit_log(entry: AuditLog) -> Dict[str, Any]:
        return {
            "id": entry.id,
            "user_id": entry.user_id,
            "username": entry.username,
            "user_role": entry.user_role,
            "action": entry.action,
            "module": entry.module,
            "description": entry.description,
            "status": entry.status,
            "record_id": entry.record_id,
            "created_at": entry.created_at.isoformat() if entry.created_at else None,
        }

    def export_session_csv(self, session_id: str) -> Optional[str]:
        """Render a single session's summary, fruit counts, and crossing events as CSV."""
        detail = self.get_session_detail(session_id)
        if not detail:
            return None
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Session Report"])
        writer.writerow(["Session ID", detail["session_id"]])
        writer.writerow(["Input Source", detail["input_source"]])
        writer.writerow(["Source / Filename", detail["video_filename"] or detail["source_label"]])
        writer.writerow(["Status", detail["status"]])
        writer.writerow(["Start Time", detail["start_time"] or ""])
        writer.writerow(["End Time", detail["end_time"] or ""])
        writer.writerow(["Total Detected", detail["total_detected"]])
        writer.writerow(["Total Counted", detail["total_counted"]])
        writer.writerow(["Avg FPS", detail["avg_fps"]])
        writer.writerow(["Processing Time (s)", detail["processing_time_sec"]])
        writer.writerow([])
        writer.writerow(["Fruit Category", "Counted"])
        for cat, cnt in (detail.get("fruit_counts") or {}).items():
            writer.writerow([cat, cnt])
        writer.writerow([])
        writer.writerow(["Event ID", "Track ID", "Fruit Category", "Confidence", "Frame", "Timestamp"])
        for ev in detail.get("counting_events") or []:
            writer.writerow(
                [
                    ev["id"],
                    ev["track_id"],
                    ev["category"],
                    ev["confidence"],
                    ev["frame_number"],
                    ev["timestamp"] or "",
                ]
            )
        return buf.getvalue()

    @staticmethod
    def _pdf_safe(text: Any) -> str:
        return str(text if text is not None else "").encode("latin-1", errors="replace").decode("latin-1")

    def export_reports_pdf(
        self,
        period: str = "daily",
        input_source: Optional[str] = None,
        user_id: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        search: Optional[str] = None,
    ) -> bytes:
        """Render production analytics report as a structured PDF document."""
        report = self.get_reports(
            period=period,
            input_source=input_source,
            user_id=user_id,
            date_from=date_from,
            date_to=date_to,
            search=search,
        )
        pdf = FPDF(orientation="L", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=14)
        pdf.add_page()

        # Header banner
        pdf.set_fill_color(23, 37, 84)
        pdf.rect(10, 10, 277, 18, style="F")
        pdf.set_xy(14, 13)
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_text_color(255, 255, 255)
        pdf.cell(0, 6, "FruitVision Industrial Analytics - Production Report")
        pdf.set_xy(14, 20)
        pdf.set_font("Helvetica", "", 9)
        meta = (
            f"Period: {report['period'].title()}   |   Source: {(report['input_source'] or 'all').title()}"
            f"   |   Range: {date_from or 'All'} to {date_to or 'Now'}"
            f"   |   Generated: {utc_now().strftime('%Y-%m-%d %H:%M UTC')}"
        )
        pdf.cell(0, 5, self._pdf_safe(meta))

        # Summary KPI row
        totals = report.get("totals", {})
        fc_totals = totals.get("fruit_counts", {})
        pdf.set_xy(10, 32)
        pdf.set_text_color(23, 37, 84)
        pdf.set_font("Helvetica", "B", 10)
        kpi_line = (
            f"Total Sessions: {totals.get('sessions_count', 0)}    "
            f"Total Detected: {totals.get('total_detected', 0)}    "
            f"Total Counted: {totals.get('total_counted', 0)}    "
            f"Duration: {totals.get('processing_time_sec', 0)}s    "
            f"Apple: {fc_totals.get('apple', 0)}  "
            f"Orange: {fc_totals.get('orange', 0)}  "
            f"Banana: {fc_totals.get('banana', 0)}  "
            f"Mango: {fc_totals.get('mango', 0)}  "
            f"Grapes: {fc_totals.get('grapes', 0)}"
        )
        pdf.cell(0, 8, self._pdf_safe(kpi_line), ln=1)

        # Table header
        is_session = report["period"] == "session"
        if is_session:
            cols = [
                ("Source / File", 58),
                ("Type", 20),
                ("Status", 24),
                ("Detected", 20),
                ("Counted", 20),
                ("Apple", 18),
                ("Orange", 18),
                ("Banana", 18),
                ("Mango", 18),
                ("Grapes", 18),
                ("FPS", 18),
                ("Dur(s)", 27),
            ]
        else:
            cols = [
                ("Period Label", 68),
                ("Sessions", 22),
                ("Detected", 24),
                ("Counted", 24),
                ("Apple", 20),
                ("Orange", 20),
                ("Banana", 20),
                ("Mango", 20),
                ("Grapes", 20),
                ("Avg FPS", 19),
                ("Dur(s)", 20),
            ]

        def draw_header() -> None:
            pdf.set_fill_color(234, 243, 255)
            pdf.set_text_color(23, 37, 84)
            pdf.set_font("Helvetica", "B", 8.5)
            for title, width in cols:
                pdf.cell(width, 7, title, border=1, fill=True, align="L" if width > 30 else "R")
            pdf.ln()

        draw_header()
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(30, 41, 59)

        rows = report.get("rows", [])
        if not rows:
            pdf.cell(sum(w for _, w in cols), 10, "No processing sessions match the selected filters.", border=1, align="C")
            pdf.ln()
        else:
            for row in rows[:250]:
                if pdf.get_y() > 185:
                    pdf.add_page()
                    draw_header()
                    pdf.set_font("Helvetica", "", 8.5)
                    pdf.set_text_color(30, 41, 59)
                fc = row.get("fruit_counts", {})
                if is_session:
                    vals = [
                        (str(row.get("label") or "")[:32], "L"),
                        (str(row.get("input_source") or "").upper(), "R"),
                        (str(row.get("status") or ""), "R"),
                        (row.get("total_detected", 0), "R"),
                        (row.get("total_counted", 0), "R"),
                        (fc.get("apple", 0), "R"),
                        (fc.get("orange", 0), "R"),
                        (fc.get("banana", 0), "R"),
                        (fc.get("mango", 0), "R"),
                        (fc.get("grapes", 0), "R"),
                        (row.get("avg_fps", 0), "R"),
                        (row.get("processing_time_sec", 0), "R"),
                    ]
                else:
                    vals = [
                        (str(row.get("label") or "")[:38], "L"),
                        (row.get("sessions_count", 0), "R"),
                        (row.get("total_detected", 0), "R"),
                        (row.get("total_counted", 0), "R"),
                        (fc.get("apple", 0), "R"),
                        (fc.get("orange", 0), "R"),
                        (fc.get("banana", 0), "R"),
                        (fc.get("mango", 0), "R"),
                        (fc.get("grapes", 0), "R"),
                        (row.get("avg_fps", 0), "R"),
                        (row.get("processing_time_sec", 0), "R"),
                    ]
                for idx, (val, align) in enumerate(vals):
                    pdf.cell(cols[idx][1], 6.5, self._pdf_safe(val), border=1, align=align)
                pdf.ln()

        raw_out = pdf.output()
        return bytes(raw_out)

    def get_overview_metrics(self, user_id: Optional[str] = None) -> Dict[str, Any]:
        """Return real persisted metrics and analytics for Dashboard Overview."""
        with self._get_db() as db:
            query = db.query(ProcessingSession).order_by(desc(ProcessingSession.start_time))
            if user_id:
                query = query.filter(ProcessingSession.user_id == user_id)
            sessions = query.all()

        total_detected = 0
        total_counted = 0
        videos_processed = 0
        images_processed = 0
        camera_sessions = 0
        fruit_totals = {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES} | {"other": 0}

        for s in sessions:
            total_detected += int(s.total_detected or 0)
            total_counted += int(s.total_counted or 0)
            if s.input_source == "video":
                videos_processed += 1
            elif s.input_source == "photo":
                images_processed += 1
            elif s.input_source == "camera":
                camera_sessions += 1
            for fc in s.fruit_counts:
                if fc.category in fruit_totals:
                    fruit_totals[fc.category] += int(fc.count)
                else:
                    fruit_totals["other"] += int(fc.count)

        daily_report = self.get_reports(period="daily", limit=300, user_id=user_id)
        weekly_report = self.get_reports(period="weekly", limit=300, user_id=user_id)

        recent_activities = [self._serialize_session(s, include_events=False) for s in sessions[:8]]
        recent_reports = daily_report["rows"][:5]

        return {
            "summary": {
                "total_detected": total_detected,
                "total_counted": total_counted,
                "videos_processed": videos_processed,
                "images_processed": images_processed,
                "camera_sessions": camera_sessions,
                "total_sessions": len(sessions),
            },
            "fruit_distribution": fruit_totals,
            "daily_stats": list(reversed(daily_report["rows"][:14])),
            "weekly_stats": list(reversed(weekly_report["rows"][:8])),
            "recent_activities": recent_activities,
            "recent_reports": recent_reports,
        }

    def create_audit_log(
        self,
        action: str,
        module: str,
        description: str,
        status: str = "Success",
        user_id: Optional[str] = None,
        username: Optional[str] = None,
        user_role: Optional[str] = None,
        record_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        norm_status = "Failed" if str(status).strip().lower() in ("failed", "error") else "Success"
        with self._get_db() as db:
            entry = AuditLog(
                id=f"log-{uuid.uuid4().hex[:12]}",
                user_id=user_id,
                username=(username or "system")[:64],
                user_role=(user_role or ("operator" if user_id else "system"))[:32],
                action=str(action)[:64],
                module=str(module)[:64],
                description=str(description)[:1000],
                status=norm_status,
                record_id=str(record_id)[:128] if record_id else None,
                created_at=utc_now(),
            )
            db.add(entry)
            db.commit()
            return self._serialize_audit_log(entry)

    def query_audit_logs(
        self,
        viewer_user_id: Optional[str] = None,
        viewer_role: str = "operator",
        search: Optional[str] = None,
        user_filter: Optional[str] = None,
        module_filter: Optional[str] = None,
        action_filter: Optional[str] = None,
        status_filter: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        is_admin = str(viewer_role).lower() == "admin"
        page = max(1, int(page))
        page_size = min(100, max(1, int(page_size)))
        start_bound = self._parse_date_bound(date_from, end_of_day=False)
        end_bound = self._parse_date_bound(date_to, end_of_day=True)

        with self._get_db() as db:
            base_q = db.query(AuditLog)
            if not is_admin:
                if not viewer_user_id:
                    return {
                        "items": [],
                        "total": 0,
                        "page": page,
                        "page_size": page_size,
                        "total_pages": 1,
                        "available_modules": [],
                        "available_actions": [],
                    }
                base_q = base_q.filter(AuditLog.user_id == viewer_user_id)
            elif user_filter and user_filter.lower() != "all":
                base_q = base_q.filter(
                    or_(AuditLog.user_id == user_filter, AuditLog.username == user_filter)
                )

            available_modules = sorted(
                {row[0] for row in base_q.with_entities(AuditLog.module).distinct().all() if row[0]}
            )
            available_actions = sorted(
                {row[0] for row in base_q.with_entities(AuditLog.action).distinct().all() if row[0]}
            )

            filtered_q = base_q
            if module_filter and module_filter.lower() != "all":
                filtered_q = filtered_q.filter(AuditLog.module == module_filter)
            if action_filter and action_filter.lower() != "all":
                filtered_q = filtered_q.filter(AuditLog.action == action_filter)
            if status_filter and status_filter.lower() != "all":
                filtered_q = filtered_q.filter(AuditLog.status == status_filter)
            if start_bound is not None:
                filtered_q = filtered_q.filter(AuditLog.created_at >= start_bound)
            if end_bound is not None:
                filtered_q = filtered_q.filter(AuditLog.created_at <= end_bound)
            if search and search.strip():
                pattern = f"%{search.strip()}%"
                filtered_q = filtered_q.filter(
                    or_(
                        AuditLog.id.ilike(pattern),
                        AuditLog.username.ilike(pattern),
                        AuditLog.action.ilike(pattern),
                        AuditLog.module.ilike(pattern),
                        AuditLog.description.ilike(pattern),
                        AuditLog.record_id.ilike(pattern),
                    )
                )

            total = filtered_q.count()
            total_pages = max(1, (total + page_size - 1) // page_size)
            offset = (page - 1) * page_size
            rows = (
                filtered_q.order_by(desc(AuditLog.created_at))
                .offset(offset)
                .limit(page_size)
                .all()
            )
            items = [self._serialize_audit_log(r) for r in rows]

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "available_modules": available_modules,
            "available_actions": available_actions,
        }

    def get_audit_log_by_id(
        self,
        log_id: str,
        viewer_user_id: Optional[str] = None,
        viewer_role: str = "operator",
    ) -> Optional[Dict[str, Any]]:
        with self._get_db() as db:
            row = db.get(AuditLog, log_id)
            if not row:
                return None
            if str(viewer_role).lower() != "admin" and row.user_id != viewer_user_id:
                return None
            return self._serialize_audit_log(row)

    @staticmethod
    def _serialize_audit_log(entry: AuditLog) -> Dict[str, Any]:
        return {
            "id": entry.id,
            "user_id": entry.user_id,
            "username": entry.username,
            "user_role": entry.user_role,
            "action": entry.action,
            "module": entry.module,
            "description": entry.description,
            "status": entry.status,
            "record_id": entry.record_id,
            "created_at": entry.created_at.isoformat() if entry.created_at else None,
        }

    def _serialize_session(self, r: ProcessingSession, include_events: bool = False) -> Dict[str, Any]:
        counts = {fc.category: fc.count for fc in r.fruit_counts}
        data: Dict[str, Any] = {
            "session_id": r.id,
            "user_id": r.user_id,
            "input_source": r.input_source,
            "source_label": r.source_label,
            "video_filename": r.video_filename,
            "status": r.status,
            "start_time": r.start_time.isoformat() if r.start_time else None,
            "end_time": r.end_time.isoformat() if r.end_time else None,
            "total_detected": r.total_detected,
            "total_counted": r.total_counted,
            "total_categories": r.total_categories,
            "avg_fps": r.avg_fps,
            "processing_time_sec": r.processing_time_sec,
            "frames_processed": r.frames_processed,
            "boundary_position": r.boundary_position,
            "boundary_orientation": r.boundary_orientation,
            "boundary_direction": r.boundary_direction,
            "has_processed_media": bool(r.processed_media_path and Path(r.processed_media_path).exists()),
            "error_message": r.error_message,
            "fruit_counts": counts,
        }
        if include_events:
            events_sorted = sorted(r.counting_events, key=lambda e: e.id, reverse=True)
            data["counting_events"] = [
                {
                    "id": e.id,
                    "track_id": e.track_id,
                    "category": e.category,
                    "confidence": round(e.confidence, 4),
                    "frame_number": e.frame_number,
                    "timestamp": e.timestamp.isoformat() if e.timestamp else None,
                }
                for e in events_sorted[:200]
            ]
        return data
