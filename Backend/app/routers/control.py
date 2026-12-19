import asyncio, logging
from typing import Any
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from app.events import hub

router=APIRouter(); log=logging.getLogger(__name__)

@router.get("/health")
async def health(request: Request):
    s=request.app.state.settings; reachable=False
    if s.vision_mode.lower()=="ollama":
        try:
            r=await request.app.state.http.get(f"{s.ollama_host.rstrip('/')}/api/tags",timeout=1); reachable=r.is_success
        except Exception: pass
    return {"status":"ok","vision_mode":s.vision_mode,"ollama_reachable":reachable,"config":{"esp32_c5_base_url":s.esp32_c5_base_url,"esp32_cam_url":s.camera_url,"ollama_host":s.ollama_host,"ollama_model":s.ollama_model,"classify_deadline_ms":s.classify_deadline_ms}}

async def forward(request: Request, direction: str, duration: int, source: str="api"):
    app=request.app; action="CON_FOR" if direction=="forward" else "CON_REV"
    try:
        response=await app.state.esp.conveyor(direction,duration); payload=response.json()
        status=response.status_code; err=None if response.is_success else payload.get("reason","controller_rejected")
    except Exception as exc:
        status=504 if isinstance(exc,asyncio.TimeoutError) else 502; payload={"status":"error","reason":"controller_timeout" if status==504 else "controller_unreachable"}; err=payload["reason"]
    await app.state.db.execute("INSERT INTO commands(action,duration_ms,source,http_status,response_json,error) VALUES(?,?,?,?,?,?)",(action,duration,source,status,__import__('json').dumps(payload),err))
    await hub.publish("command",{"action":action,"duration_ms":duration,"source":source,"http_status":status,"response":payload})
    if status>=400: return JSONResponse(status_code=status,content=payload)
    return payload

@router.get("/api/status")
async def api_status(request: Request):
    app=request.app; controller=None; reachable=False
    try:
        controller=await app.state.esp.status(); reachable=True
        current=bool(controller.get("bin_full")); previous=app.state.bin_full
        if current and not previous:
            await app.state.db.execute("INSERT INTO alerts(type,ultrasonic_cm,message) VALUES(?,?,?)",("bin_full",controller.get("ultrasonic_cm"),"Bin full detected"))
            log.warning("[WARN] BIN_FULL"); await hub.publish("bin_full",controller)
        app.state.bin_full=current; await hub.publish("controller_status",controller)
    except Exception as exc: log.warning("[ESP] status unavailable: %s",exc)
    # Firmware counters advance only after the complete servo/clear/neutral
    # cycle. Classification records also include failed or unresolved objects,
    # so they must not be presented as successful bin deliveries.
    counts = controller or {}
    return {"controller":controller,"controller_reachable":reachable,"auto_mode":{"active":app.state.auto.active,"reason":app.state.auto.reason},"last_classification":app.state.last_classification,"latest_classification":app.state.latest_classification,"empty_skipped":app.state.empty_skipped,"accept_count":counts.get("accept_count"),"reject_count":counts.get("reject_count"),"error_count":app.state.error_count}

