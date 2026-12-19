import asyncio
import base64
import binascii
import logging
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.events import hub
from app.schemas import ClassifyRequest
from app.services.camera import CameraError
from app.services.classifier import ClassificationError, route_result

router = APIRouter()
log = logging.getLogger(__name__)


def _update_latest(app: Any, record: dict[str, Any], error: str | None = None) -> None:
    app.state.latest_classification = {
        "sku": record.get("sku"),
        "category": record.get("category"),
        "condition": record.get("condition"),
        "decision": record.get("decision"),
        "latency_s": record.get("latency_s"),
        "timestamp": record.get("timestamp"),
        "empty_skipped": record.get("empty_skipped", False),
        "last_error": error,
    }


async def process(request: Request, event: str, sensor: str, supplied_image: bytes | None = None) -> dict[str, Any]:
    app = getattr(request, "app", request)
    started = time.perf_counter()
    capture_ms = 0.0
    snapshot = None
    try:
        image = supplied_image
        if image is not None:
            if not image.startswith(b"\xff\xd8"):
                raise CameraError("camera_invalid_jpeg")
        elif app.state.settings.vision_mode.lower() != "mock":
            image, snapshot, capture_ms = await app.state.camera.capture()

        result, inference_ms = await app.state.classifier.run(image)
        routed = route_result(result, app.state.settings)
        latency_ms = (time.perf_counter() - started) * 1000
        timestamp = datetime.now(timezone.utc).isoformat()
        if routed["empty_skipped"]:
            app.state.empty_skipped += 1
        record = {
            **routed,
            "confidence": None,
            "reason": "zero-shot catalog classification",
            "latency_ms": latency_ms,
            "latency_s": latency_ms / 1000,
            "capture_ms": capture_ms,
            "inference_ms": inference_ms,
            "snapshot_file": snapshot,
            "timestamp": timestamp,
        }
        _update_latest(app, record)
        if not routed["empty_skipped"]:
            await app.state.db.execute(
                "INSERT INTO classifications(event,sensor,component,category,condition,sku,cmd,confidence,reason,decision,http_status,latency_ms,capture_ms,inference_ms,snapshot_file,error) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (event, sensor, routed["sku"], routed["category"], routed["condition"], routed["sku"], routed["cmd"], None, record["reason"], routed["decision"], 200, latency_ms, capture_ms, inference_ms, snapshot, None),
            )
        await hub.publish("classification", record)
        if routed["empty_skipped"]:
            log.info("[CLASSIFY] %s sku=empty_belt category=empty condition=na decision=REJECT skipped=true latency_s=%.2f", timestamp, record["latency_s"])
            await hub.publish("empty_skipped", {"empty_skipped": app.state.empty_skipped, "timestamp": timestamp})
        else:
            log.info("[CLASSIFY] %s sku=%s category=%s condition=%s decision=%s latency_s=%.2f", timestamp, routed["sku"], routed["category"], routed["condition"], routed["decision"], record["latency_s"])
        app.state.last_classification = record
        return record
    except (CameraError, ClassificationError, asyncio.TimeoutError) as exc:
        error = str(exc) or "classification_failed"
        latency_ms = (time.perf_counter() - started) * 1000
        app.state.error_count += 1
        latest = dict(getattr(app.state, "latest_classification", {}))
        latest["last_error"] = error
        app.state.latest_classification = latest
        await app.state.db.execute(
            "INSERT INTO classifications(event,sensor,http_status,latency_ms,capture_ms,inference_ms,snapshot_file,error) VALUES(?,?,?,?,?,?,?,?)",
            (event, sensor, 503, latency_ms, capture_ms, 0.0, snapshot, error),
        )
        timestamp = datetime.now(timezone.utc).isoformat()
        log.warning("[CLASSIFY] %s sku=unknown category=unknown condition=na decision=ERROR reason=%s latency_s=%.2f", timestamp, error, latency_ms / 1000)
        await hub.publish("classification", {"decision": None, "error": error, "latency_ms": latency_ms})
        raise HTTPException(status_code=503, detail=error) from exc


async def _request_input(request: Request) -> tuple[str, str, bytes | None]:
    content_type = request.headers.get("content-type", "").lower()
    if content_type.startswith("image/"):
        image = await request.body()
        return request.query_params.get("event", "object_detected"), request.query_params.get("sensor", "ir_j2"), image
    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        event, sensor = str(form.get("event", "manual_test")), str(form.get("sensor", "manual"))
        upload = form.get("image")
        image = await upload.read() if hasattr(upload, "read") else None
        return event, sensor, image
    try:
        payload = await request.json()
        body = ClassifyRequest.model_validate(payload)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(status_code=422, detail="invalid_classify_request") from exc
    image = None
    if body.image_base64:
        try:
            image = base64.b64decode(body.image_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=422, detail="invalid_image_base64") from exc
    return body.event, body.sensor, image


@router.post("/classify")
async def classify(request: Request):
    event, sensor, image = await _request_input(request)
    lock = request.app.state.classify_lock
    if lock.locked():
        return JSONResponse(status_code=409, content={"error": "classification_busy"})
    async with lock:
        packing = request.app.state.packing
        if image is None and (packing.active or not packing.queue.empty()):
            record = await packing.take_decision()
            if record is None:
                return JSONResponse(status_code=503, content={"error": "classification_buffer_empty"})
            log.info("[CLASSIFY] served buffered %s to %s", record["decision"], sensor)
            return {key: record[key] for key in ("decision", "sku", "category", "condition", "cmd", "empty_skipped")}
        try:
            record = await asyncio.wait_for(
                process(request, event, sensor, image),
                timeout=request.app.state.settings.classify_deadline_ms / 1000,
            )
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})
        except asyncio.TimeoutError:
            error = "classification_deadline_exceeded"
            request.app.state.error_count += 1
            request.app.state.latest_classification["last_error"] = error
            await request.app.state.db.execute(
                "INSERT INTO classifications(event,sensor,http_status,error) VALUES(?,?,?,?)",
                (event, sensor, 503, error),
            )
            return JSONResponse(status_code=503, content={"error": error})
    return {key: record[key] for key in ("decision", "sku", "category", "condition", "cmd", "empty_skipped")}


@router.post("/api/classify/test")
async def classify_test(request: Request, image: UploadFile | None = File(default=None)):
    lock = request.app.state.classify_lock
    if lock.locked():
        raise HTTPException(409, detail="classification_busy")
    async with lock:
        data = await image.read() if image else None
        try:
            return await asyncio.wait_for(
                process(request, "manual_test", "manual", data),
                timeout=request.app.state.settings.classify_deadline_ms / 1000,
            )
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})
        except asyncio.TimeoutError:
            request.app.state.error_count += 1
            request.app.state.latest_classification["last_error"] = "classification_deadline_exceeded"
            return JSONResponse(status_code=503, content={"error": "classification_deadline_exceeded"})
