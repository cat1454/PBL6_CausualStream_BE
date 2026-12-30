"""Keep a bounded set of recent live frames for action evidence."""

import asyncio
import base64
import json
import logging
import os
import shutil
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.session import SessionModel
from app.models.video_analysis import ActionEventModel, EvidenceImageModel
from app.schemas.streaming import DetectedPerson
from app.services.analysis_windows import evidence_windows
from app.services.edge_actions import edge_image_allowed
from app.services.video_media import write_webp

logger = logging.getLogger(__name__)
MAX_FRAMES = 180
MAX_FRAME_BASE64 = 300_000
MAX_AGE_SECONDS = 45


@dataclass
class Candidate:
    session_id: str
    timestamp_ms: int
    received_at: float
    jpeg_b64: str
    people: list[DetectedPerson]


_candidates: deque[Candidate] = deque(maxlen=MAX_FRAMES)


async def remember_frame(
    session_id: str, timestamp_ms: int, image_b64: str, people: list[DetectedPerson],
    *, edge_settings: Settings | None = None,
):
    if len(image_b64) <= MAX_FRAME_BASE64:
        _candidates.append(Candidate(session_id, timestamp_ms, monotonic(), image_b64, people[:50]))
        if edge_settings and people:
            await asyncio.to_thread(
                _retain_edge_frame, edge_settings, session_id, timestamp_ms, image_b64, people[:50]
            )


def _retain_edge_frame(
    settings: Settings, session_id: str, timestamp_ms: int,
    image_b64: str, people: list[DetectedPerson],
) -> None:
    folder = _live_frame_dir(settings, session_id)
    jpeg = folder / f"{timestamp_ms // 1000:010d}.jpg"
    if jpeg.exists():
        return
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    metadata = {"timestamp_ms": timestamp_ms, "people": [
        {"track_id": person.track_id, "generation": person.generation,
         "bbox": person.bbox, "bbox_timestamp_ms": person.bbox_timestamp_ms}
        for person in people
    ]}
    try:
        _write_private(jpeg, base64.b64decode(image_b64, validate=True))
        _write_private(jpeg.with_suffix(".json"), json.dumps(metadata).encode())
    except (OSError, ValueError):
        jpeg.unlink(missing_ok=True)
        jpeg.with_suffix(".json").unlink(missing_ok=True)
        logger.warning("Could not retain temporary live frame for %s", session_id, exc_info=True)


def _live_frame_dir(settings: Settings, session_id: str) -> Path:
    return Path(settings.video_storage_dir) / "live-frames" / session_id


def _write_private(path: Path, content: bytes) -> None:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
        handle.write(content)


def clear_live_frames(settings: Settings, session_id: str) -> None:
    shutil.rmtree(_live_frame_dir(settings, session_id), ignore_errors=True)


def _candidate_rank(timestamp: int, middle: int, ticks: list[int] | None):
    if ticks is None:
        return (0, abs(timestamp - middle))
    distance = min((abs(timestamp - tick) for tick in ticks), default=501)
    if distance > 500:
        return None
    return (distance, abs(timestamp - middle))


def _best_frame(settings, session_id, action, start, end, use_disk):
    middle = (start + end) // 2
    ticks = None if action.recognition_ms is None else [
        tick for tick in action.recognition_ms if start <= tick < end
    ]
    best = None
    rank = None
    cutoff = monotonic() - MAX_AGE_SECONDS
    for frame in list(_candidates):
        if frame.session_id != session_id or frame.received_at < cutoff or not start <= frame.timestamp_ms < end:
            continue
        score = _candidate_rank(frame.timestamp_ms, middle, ticks)
        if score is None or (rank is not None and score >= rank):
            continue
        box = None
        if action.track_id:
            box = next((person.bbox for person in frame.people
                        if person.track_id == action.track_id
                        and action.track_generation in (None, person.generation)
                        and person.bbox_timestamp_ms == frame.timestamp_ms), None)
            if box is None:
                continue
        try:
            best = frame.timestamp_ms, base64.b64decode(frame.jpeg_b64, validate=True), box
            rank = score
        except ValueError:
            continue

    if use_disk:
        folder = _live_frame_dir(settings, session_id)
        for bucket in range(start // 1000, (end - 1) // 1000 + 1):
            jpeg = folder / f"{bucket:010d}.jpg"
            try:
                metadata = json.loads(jpeg.with_suffix(".json").read_text())
                timestamp = metadata["timestamp_ms"]
                if not start <= timestamp < end:
                    continue
                score = _candidate_rank(timestamp, middle, ticks)
                if score is None or (rank is not None and score >= rank):
                    continue
                for person in metadata["people"]:
                    if (person["track_id"] == action.track_id
                        and action.track_generation in (None, person["generation"])
                        and person["bbox_timestamp_ms"] == timestamp):
                        best = timestamp, jpeg.read_bytes(), tuple(person["bbox"])
                        rank = score
                        break
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return best


async def save_live_image(db: Session, settings: Settings, session_id: str, event_id: str) -> None:
    action = db.scalar(select(ActionEventModel).where(
        ActionEventModel.session_id == session_id,
        ActionEventModel.event_key == event_id,
    ))
    if action is None:
        return
    session = db.get(SessionModel, session_id)
    is_edge = session is not None and session.model_id == "causal_edge_live"
    if is_edge and (not edge_image_allowed(action.action_label, session.target_actions) or not action.track_id):
        return
    saved = set(db.scalars(select(EvidenceImageModel.slot).where(
        EvidenceImageModel.action_event_id == action.id,
    )))
    for slot, start, end in evidence_windows(action):
        if slot in saved:
            continue
        candidate = await asyncio.to_thread(_best_frame, settings, session_id, action, start, end, is_edge)
        if candidate is None:
            continue
        timestamp, jpeg_bytes, box = candidate
        key = f"{session_id}/{action.id}-{slot}.webp"
        try:
            size = await write_webp(settings, key, jpeg_bytes, box)
        except Exception:
            logger.warning("Could not write live evidence for event %s", event_id, exc_info=True)
            continue
        db.merge(EvidenceImageModel(
            id=str(uuid5(NAMESPACE_URL, key)), action_event_id=action.id, slot=slot,
            object_key=key, frame_timestamp_ms=timestamp, size_bytes=size,
        ))
    db.commit()
