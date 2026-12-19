import asyncio, json
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse

router=APIRouter()

@router.get("/api/classifications")
async def classifications(request: Request,limit:int=Query(50,ge=1,le=500),decision:str|None=None):
    sql="SELECT * FROM classifications"; params:tuple=()
    if decision: sql+=" WHERE decision=?"; params=(decision.upper(),)
    return await request.app.state.db.fetchall(sql+" ORDER BY id DESC LIMIT ?",params+(limit,))
@router.get("/api/commands")
async def commands(request:Request,limit:int=Query(50,ge=1,le=500)):
    return await request.app.state.db.fetchall("SELECT * FROM commands ORDER BY id DESC LIMIT ?",(limit,))
@router.get("/api/stats")
async def stats(request:Request):
    db=request.app.state.db
    rows=await db.fetchall("SELECT decision,COUNT(*) count FROM classifications GROUP BY decision")
    categories=await db.fetchall("SELECT category,COUNT(*) count FROM classifications WHERE category IS NOT NULL GROUP BY category")
    components=await db.fetchall("SELECT component,COUNT(*) count FROM classifications WHERE component IS NOT NULL GROUP BY component")
    latency=await db.fetchone("SELECT AVG(latency_ms) average, (SELECT latency_ms FROM classifications WHERE latency_ms IS NOT NULL ORDER BY latency_ms LIMIT 1 OFFSET MAX((SELECT COUNT(*) FROM classifications WHERE latency_ms IS NOT NULL)*95/100-1,0)) p95 FROM classifications") or {}
    errors=await db.fetchone("SELECT COUNT(*) count FROM classifications WHERE error IS NOT NULL") or {}
    bins=await db.fetchone("SELECT COUNT(*) count FROM alerts WHERE type='bin_full'") or {}
    return {"by_decision":{r["decision"]:r["count"] for r in rows},"by_category":{r["category"]:r["count"] for r in categories},"by_component":{r["component"]:r["count"] for r in components},"average_latency_ms":latency.get("average"),"p95_latency_ms":latency.get("p95"),"error_count":errors["count"],"bin_full_event_count":bins["count"]}
@router.get("/api/snapshots/{filename}")
async def snapshot(filename:str,request:Request):
    base=request.app.state.settings.snapshot_dir.resolve(); target=(base/filename).resolve()
    if target.parent!=base or target.suffix.lower() not in (".jpg",".jpeg"): raise HTTPException(400,detail="invalid_filename")
    if not target.is_file(): raise HTTPException(404,detail="snapshot_not_found")
    return FileResponse(target,media_type="image/jpeg")
@router.get("/api/events/stream")
async def stream(request:Request):
    queue=request.app.state.events.subscribe()
    async def generate():
        try:
            while True:
                if await request.is_disconnected(): break
                try: item=await asyncio.wait_for(queue.get(),timeout=15)
                except asyncio.TimeoutError: yield ": keep-alive\n\n"; continue
                yield f"event: {item['event']}\ndata: {json.dumps(item['data'],separators=(',',':'))}\n\n"
        finally: request.app.state.events.unsubscribe(queue)
    return StreamingResponse(generate(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
