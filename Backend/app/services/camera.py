import asyncio
import io
import logging
import time
import uuid

from PIL import Image

from app.config import Settings
from app.services.vision import CaptureError, capture_jpeg

log = logging.getLogger(__name__)


class CameraError(Exception):
    pass


class CameraService:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def capture(self) -> tuple[bytes, str | None, float]:
        started = time.monotonic()
        try:
            original = await asyncio.to_thread(capture_jpeg, self.settings.camera_url)
            image = await asyncio.to_thread(Image.open, io.BytesIO(original))
            image = await asyncio.to_thread(self._resize, image)
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=self.settings.image_jpeg_quality)
            processed = buffer.getvalue()
            snapshot = None
            if self.settings.save_snapshots:
                self.settings.snapshot_dir.mkdir(parents=True, exist_ok=True)
                snapshot = f"{uuid.uuid4().hex}.jpg"
                await asyncio.to_thread((self.settings.snapshot_dir / snapshot).write_bytes, original)
            if self.settings.save_last_capture:
                self.settings.last_capture_path.parent.mkdir(parents=True, exist_ok=True)
                await asyncio.to_thread(self.settings.last_capture_path.write_bytes, original)
            log.info("[CAM] captured JPEG from %s", self.settings.camera_url)
            return processed, snapshot, (time.monotonic() - started) * 1000
        except (CaptureError, OSError, ValueError) as exc:
            raise CameraError(str(exc) or "camera_capture_failed") from exc

    def _resize(self, image: Image.Image) -> Image.Image:
        image = image.convert("RGB")
        image.thumbnail((self.settings.image_max_dim, self.settings.image_max_dim))
        return image
