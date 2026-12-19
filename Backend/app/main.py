import asyncio, logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.config import get_settings

# The Ollama Python client's module-level `chat` helper creates its default
# client at import time, so seed the standard host before importing routers.
_bootstrap_settings = get_settings()
os.environ["OLLAMA_HOST"] = _bootstrap_settings.ollama_host

from app.db import Database
from app.events import hub
from app.routers import classify, control, packing, telemetry
from app.services.auto_runner import AutoRunner
from app.services.camera import CameraService
from app.services.classifier import Classifier
from app.services.esp_client import EspClient
from app.services.packing import PackingRunner

logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
log=logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings=get_settings(); settings.database_path.parent.mkdir(parents=True,exist_ok=True)
    client=httpx.AsyncClient(); db=Database(settings.database_path); await db.initialize()
    app.state.settings=settings; app.state.http=client; app.state.db=db; app.state.events=hub
    app.state.esp=EspClient(client,settings.esp32_c5_base_url,settings.esp_timeout_ms)
    app.state.camera=CameraService(settings); app.state.classifier=Classifier(settings)
    app.state.classify_lock=asyncio.Lock(); app.state.auto=AutoRunner(app.state.esp); app.state.packing=PackingRunner(app); app.state.bin_full=False; app.state.error_count=0; app.state.last_classification=None; app.state.empty_skipped=0; app.state.latest_classification={"sku":None,"category":None,"condition":None,"decision":None,"latency_s":None,"timestamp":None,"empty_skipped":False,"last_error":None}
    if settings.vision_mode.lower()=="ollama" and settings.warmup_ollama_on_startup:
        try: await app.state.classifier.warmup(); log.info("[WARN] Ollama warm-up completed")
        except Exception as exc: log.warning("[WARN] Ollama warm-up unavailable: %s",exc)
    try: yield
    finally:
        await app.state.packing.stop(); await app.state.auto.stop("shutdown"); await client.aclose()

app=FastAPI(title="conveyor-backend",version="1.0.0",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=get_settings().cors_origin_list,allow_credentials=get_settings().cors_origin_list != ["*"],allow_methods=["*"],allow_headers=["*"])
app.mount("/static",StaticFiles(directory=Path(__file__).parent / "static"),name="static")
app.include_router(classify.router); app.include_router(control.router); app.include_router(telemetry.router); app.include_router(packing.router)
