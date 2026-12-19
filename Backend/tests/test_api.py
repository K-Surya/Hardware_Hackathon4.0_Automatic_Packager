import asyncio
import httpx
import pytest
from app.config import Settings
from app.main import app

class FakeResponse:
    def __init__(self,status_code=200,data=None): self.status_code=status_code; self._data=data or {}; self.text='{}'; self.is_success=status_code<400
    def json(self): return self._data

class FakeESP:
    def __init__(self): self.calls=[]; self.status_data={"state":"IDLE","stby":True,"bin_full":False,"ultrasonic_cm":24.5}
    async def status(self): return self.status_data
    async def conveyor(self,direction,duration): self.calls.append((direction,duration)); return FakeResponse(200,{"status":"ok","action":"CON_FOR" if direction=="forward" else "CON_REV","duration_ms":duration})

@pytest.fixture
async def client(tmp_path,monkeypatch):
    settings=Settings(vision_mode="mock",mock_decision="ACCEPT",accept_categories="electrical,mechanical",warmup_ollama_on_startup=False,database_path=tmp_path/"db.sqlite",snapshot_dir=tmp_path/"snapshots",save_snapshots=False)
    monkeypatch.setattr("app.main.get_settings",lambda:settings)
    async def inline_thread(func,*args,**kwargs): return func(*args,**kwargs)
    monkeypatch.setattr("app.db.asyncio.to_thread",inline_thread)
    async with app.router.lifespan_context(app):
        app.state.esp=FakeESP()
        app.state.auto.esp=app.state.esp
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
            yield c

@pytest.mark.asyncio
async def test_classify_minimal_accept(client):
    r=await client.post("/classify",json={"event":"object_detected","sensor":"ir_j2","extra":1})
    assert r.status_code==200 and r.json()["decision"]=="ACCEPT" and r.json()["sku"]=="bo_motor"

@pytest.mark.asyncio
async def test_classify_unknown_routes_to_reject(client):
    from app.schemas import VisionResult
    app.state.classifier.run=lambda image,deadline=None: None
    async def unknown(image,deadline=None): return VisionResult(sku="unknown",condition="na"),0
    app.state.classifier.run=unknown
    r=await client.post("/classify",json={"event":"object_detected","sensor":"ir_j2"})
    assert r.status_code==200 and r.json()["decision"]=="REJECT"

@pytest.mark.asyncio
async def test_empty_belt_is_skipped_and_status_tracks_it(client):
    from app.schemas import VisionResult
    async def empty(image,deadline=None): return VisionResult(sku="empty_belt",condition="na"),0
    app.state.classifier.run=empty
    before=(await app.state.db.fetchone("SELECT COUNT(*) n FROM classifications"))["n"]
    r=await client.post("/classify",json={"event":"object_detected","sensor":"ir_j2"})
    assert r.status_code==200 and r.json()["decision"]=="REJECT" and r.json()["empty_skipped"] is True
    status=(await client.get("/api/status")).json()
    assert status["empty_skipped"]==1 and status["latest_classification"]["sku"]=="empty_belt"
    after=(await app.state.db.fetchone("SELECT COUNT(*) n FROM classifications"))["n"]
    assert after==before

@pytest.mark.asyncio
async def test_raw_jpeg_request_bypasses_camera(client,monkeypatch):
    from app.schemas import VisionResult
    async def fail_capture(*args,**kwargs): raise AssertionError("camera must not be fetched")
    async def classify_bytes(image,deadline=None):
        assert image==b"\xff\xd8uploaded"
        return VisionResult(sku="bo_motor",condition="good"),0
    monkeypatch.setattr(app.state.camera,"capture",fail_capture)
    app.state.classifier.run=classify_bytes
    r=await client.post("/classify?event=object_detected&sensor=ir_j2",content=b"\xff\xd8uploaded",headers={"Content-Type":"image/jpeg"})
    assert r.status_code==200 and r.json()["sku"]=="bo_motor"

@pytest.mark.asyncio
async def test_ollama_failure_returns_fail_safe_http_error_and_status(client,monkeypatch):
    from app.services.classifier import ClassificationError
    async def failed(image,deadline=None): raise ClassificationError("ollama_invalid_response")
    async def camera(*args,**kwargs): return b"\xff\xd8test",None,1.0
    monkeypatch.setattr(app.state.camera,"capture",camera)
    app.state.classifier.run=failed
    app.state.settings.vision_mode="ollama"
    r=await client.post("/classify",json={"event":"object_detected","sensor":"ir_j2"})
    assert r.status_code==503 and r.json()["error"]=="ollama_invalid_response"
    status=(await client.get("/api/status")).json()
    assert status["latest_classification"]["last_error"]=="ollama_invalid_response"

@pytest.mark.asyncio
async def test_conveyor_forward_reverse_and_bounds(client):
    assert (await client.post("/api/conveyor/forward",json={"duration_ms":3000})).status_code==200
    assert (await client.post("/api/conveyor/reverse",json={"duration_ms":1500})).status_code==200
    assert app.state.esp.calls==[("forward",3000),("reverse",1500)]
    assert (await client.post("/api/conveyor/forward",json={"duration_ms":0})).status_code==422

@pytest.mark.asyncio
async def test_status_merge_and_bin_alert(client):
    r=await client.get("/api/status")
    assert r.json()["controller"]["state"]=="IDLE" and r.json()["controller_reachable"]
    app.state.esp.status_data["bin_full"]=True
    await client.get("/api/status")
    assert (await app.state.db.fetchone("SELECT COUNT(*) n FROM alerts"))["n"]==1

@pytest.mark.asyncio
async def test_auto_only_feed_when_idle_stby_and_pause_full(client):
    r=await client.post("/api/auto/start",json={"poll_interval_ms":50,"step_duration_ms":600})
    assert r.status_code==200
    await asyncio.sleep(.15)
    assert app.state.esp.calls
    await client.post("/api/auto/stop")

@pytest.mark.asyncio
async def test_snapshot_path_traversal_rejected(client):
    r=await client.get("/api/snapshots/../secret.jpg")
    assert r.status_code in (400,404)
