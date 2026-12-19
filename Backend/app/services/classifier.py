import asyncio
import io
import threading
import time

from PIL import Image

from app.config import Settings
from app.schemas import VisionResult
from app.services.vision import InferenceError, identify_component
from app.vision_config import CATALOG


class ClassificationError(Exception):
    pass


class ClassificationBusy(ClassificationError):
    pass


def route_result(result: VisionResult, settings: Settings) -> dict:
    sku, condition = result.sku, result.condition
    catalog_item = CATALOG.get(sku)
    category = catalog_item["category"] if catalog_item else ("empty" if sku == "empty_belt" else sku)
    if sku == "empty_belt":
        # The C5 protocol only accepts ACCEPT/REJECT. REJECT keeps an empty
        # observation out of the accepted bin; metadata marks it as a skip.
        decision, cmd, skipped = "REJECT", None, True
    elif sku == "unknown" or condition == "damaged":
        decision, cmd, skipped = "REJECT", "R", False
    else:
        decision = "ACCEPT" if category in settings.accept_category_set else "REJECT"
        cmd, skipped = catalog_item["cmd"], False
    return {
        "sku": sku,
        "category": category,
        "condition": condition,
        "cmd": cmd,
        "decision": decision,
        "empty_skipped": skipped,
    }


class Classifier:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._ollama_lock = threading.Lock()

    def _identify_locked(self, image: bytes) -> dict:
        if not self._ollama_lock.acquire(timeout=self.settings.ollama_lock_timeout_ms / 1000):
            raise ClassificationBusy("classification_busy")
        try:
            return identify_component(image, self.settings.ollama_model)
        finally:
            self._ollama_lock.release()

    async def run(self, image: bytes | None) -> tuple[VisionResult, float]:
        started = time.monotonic()
        if self.settings.vision_mode.lower() == "mock":
            desired = self.settings.mock_decision.upper()
            if desired == "ALTERNATE":
                self._alternate = not getattr(self, "_alternate", False)
                desired = "ACCEPT" if self._alternate else "REJECT"
            if desired == "ACCEPT":
                result = VisionResult(sku="bo_motor", condition="good")
            else:
                result = VisionResult(sku="unknown", condition="na")
            return result, (time.monotonic() - started) * 1000
        if not image:
            raise ClassificationError("image_required")
        try:
            result = await asyncio.to_thread(self._identify_locked, image)
        except InferenceError as exc:
            raise ClassificationError(str(exc)) from exc
        try:
            validated = VisionResult.model_validate(result)
        except Exception as exc:
            raise ClassificationError("ollama_invalid_response") from exc
        return validated, (time.monotonic() - started) * 1000

    def decision(self, result: VisionResult) -> str:
        return route_result(result, self.settings)["decision"]

    async def warmup(self) -> None:
        image = Image.new("RGB", (16, 16), (127, 127, 127))
        buf = io.BytesIO()
        image.save(buf, "JPEG")
        await self.run(buf.getvalue())
