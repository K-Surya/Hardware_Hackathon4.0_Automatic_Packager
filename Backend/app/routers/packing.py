from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from app.schemas import AutoStartRequest, ConveyorRequest
from app.routers.control import forward

router = APIRouter()


@router.get("/")
async def dashboard():
    return FileResponse(Path(__file__).parents[1] / "static" / "index.html", media_type="text/html")


@router.get("/api/packing")
async def packing_status(request: Request):
    return request.app.state.packing.status()


@router.get("/api/packing/preview")
async def packing_preview(request: Request):
    image = request.app.state.packing.last_image
    if image is None:
        raise HTTPException(404, detail="no_packing_image_yet")
    return Response(content=image, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.post("/api/packing/start")
async def packing_start(request: Request):
    if not await request.app.state.packing.start():
        raise HTTPException(409, detail="packing_already_active")
    return request.app.state.packing.status()


@router.post("/api/packing/stop")
async def packing_stop(request: Request):
    await request.app.state.packing.stop()
    return request.app.state.packing.status()


@router.post("/api/camera/capture")
async def camera_capture(request: Request):
    try:
        image, _, _ = await request.app.state.camera.capture()
        request.app.state.packing.last_image = image
    except Exception as exc:
        raise HTTPException(502, detail=f"camera_capture_failed: {exc}") from exc
    return Response(content=image, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.post("/api/conveyor/forward")
async def conveyor_forward(body: ConveyorRequest, request: Request):
    return await forward(request, "forward", body.duration_ms)


@router.post("/api/conveyor/reverse")
async def conveyor_reverse(body: ConveyorRequest, request: Request):
    return await forward(request, "reverse", body.duration_ms)


@router.post("/api/auto/start")
async def auto_start(body: AutoStartRequest, request: Request):
    ok = await request.app.state.auto.start(
        request.app.state.db,
        step_duration_ms=body.step_duration_ms,
        poll_interval_ms=body.poll_interval_ms,
        pause_on_bin_full=body.pause_on_bin_full,
        max_consecutive_errors=body.max_consecutive_errors,
    )
    if not ok:
        raise HTTPException(409, detail="auto_mode_already_active")
    return {"active": True}


@router.post("/api/auto/stop")
async def auto_stop(request: Request):
    await request.app.state.auto.stop()
    return {"active": False}
