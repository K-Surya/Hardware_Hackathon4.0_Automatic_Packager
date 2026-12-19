import asyncio
import logging
import time
from typing import Any

from app.events import hub

log = logging.getLogger(__name__)


class PackingRunner:
    """Prefetch visual decisions, queue them, then advance the controller."""

    def __init__(self, app: Any):
        self.app = app
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(
            maxsize=app.state.settings.classify_buffer_size
        )
        self.task: asyncio.Task[None] | None = None
        self.last_error: str | None = None
        self.last_image_at: float | None = None
        self.last_image: bytes | None = None
        self.last_command: dict[str, Any] | None = None
        self.in_motion = False

    @property
    def active(self) -> bool:
        return self.task is not None and not self.task.done()

    async def start(self) -> bool:
        if self.active:
            return False
        self.last_error = None
        self.task = asyncio.create_task(self._run(), name="packing-prefetch-loop")
        await hub.publish("packing", {"active": True})
        return True

    async def stop(self) -> None:
        task = self.task
        preserve_in_flight_result = self.in_motion
        self.task = None
        if task and task is not asyncio.current_task():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        # Preserve the decision needed by a move the controller already
        # accepted; the IR interrupt may still arrive after the UI stops.
        while not preserve_in_flight_result and not self.queue.empty():
            try:
                self.queue.get_nowait()
                self.queue.task_done()
            except asyncio.QueueEmpty:
                break
        await hub.publish("packing", {"active": False})

    def status(self) -> dict[str, Any]:
        return {
            "active": self.active,
            "buffered_results": self.queue.qsize(),
            "buffer_capacity": self.queue.maxsize,
            "last_error": self.last_error,
            "last_image_at": self.last_image_at,
            "last_command": self.last_command,
            "in_motion": self.in_motion,
        }

    async def take_decision(self) -> dict[str, Any] | None:
        try:
            item = self.queue.get_nowait()
        except asyncio.QueueEmpty:
            return None
        self.queue.task_done()
        await hub.publish("classification_served", {"decision": item["decision"]})
        return item

    async def _run(self) -> None:
        try:
            while True:
                # Keep one result ready for the next IR edge. The bounded
                # queue permits prefetching; a consumed result lets the next
                # cycle capture and classify the next item.
                if self.queue.empty():
                    record = await self._prefetch()
                    if record is None:
                        await asyncio.sleep(0.5)
                        continue
                    await self.queue.put(record)
                    if record.get("sku") == "empty_belt":
                        self.queue.get_nowait()
                        self.queue.task_done()
                        await hub.publish("packing_empty_frame", {"empty_skipped": True})
                        await asyncio.sleep(0.2)
                        continue
                    await hub.publish("classification_buffered", {
                        "decision": record["decision"],
                        "buffered_results": self.queue.qsize(),
                        "category": record.get("category"),
                    })

                # Keep the item positioned for the IR sensor. When a controller
                # is present this starts a timed forward move; with no device,
                # the UI remains useful for checking the camera/model buffer.
                try:
                    response = await self.app.state.esp.conveyor(
                        "forward", self.app.state.settings.packing_move_duration_ms
                    )
                    self.last_command = {"http_status": response.status_code, "body": response.text}
                    await hub.publish("command", {
                        "action": "CON_FOR",
                        "source": "packing_loop",
                        "http_status": response.status_code,
                    })
                    if response.is_success:
                        self.in_motion = True
                        try:
                            await self._wait_for_idle_or_classification()
                        finally:
                            self.in_motion = False
                    elif response.status_code == 409:
                        status = await self.app.state.esp.status()
                        if status.get("state") != "IDLE":
                            await self._wait_until_idle()
                        else:
                            # IDLE + 409 can mean the firmware's unresolved
                            # object interlock. Keep this result buffered and
                            # retry slowly after manual clearance/recovery.
                            self.last_error = "controller_rejected_command"
                            await asyncio.sleep(1.0)
                    else:
                        self.last_error = f"controller_http_{response.status_code}"
                        await asyncio.sleep(1.0)
                except Exception as exc:
                    self.last_error = f"controller_unreachable: {exc}"
                    log.info("[PACKING] controller unavailable: %s", exc)
                    await asyncio.sleep(0.8)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("[PACKING] loop stopped after unexpected error")
            self.last_error = "packing_loop_failed"
        finally:
            await hub.publish("packing", {"active": False, "error": self.last_error})

    async def _prefetch(self) -> dict[str, Any] | None:
        from app.routers.classify import process
        from fastapi import HTTPException

        try:
            image = None
            if self.app.state.settings.vision_mode.lower() != "mock":
                image, _, _ = await self.app.state.camera.capture()
                self.last_image = image
            self.last_image_at = time.time()
            await hub.publish("camera_capture", {"captured_at": self.last_image_at})
            return await asyncio.wait_for(
                process(self.app, "packing_prefetch", "camera", image),
                timeout=self.app.state.settings.classify_deadline_ms / 1000,
            )
        except HTTPException as exc:
            self.last_error = str(exc.detail)
        except Exception as exc:
            self.last_error = str(exc) or "prefetch_failed"
        await hub.publish("packing_error", {"error": self.last_error})
        return None

    async def _wait_for_idle_or_classification(self) -> None:
        interval = self.app.state.settings.packing_idle_poll_ms / 1000
        while self.active:
            await asyncio.sleep(interval)
            # A consumed item means IR detection has requested a decision. Let
            # the controller finish sorting before capturing the next object.
            if self.queue.empty():
                try:
                    status = await self.app.state.esp.status()
                except Exception:
                    continue
                if status.get("state") == "IDLE":
                    return
                continue
            try:
                status = await self.app.state.esp.status()
            except Exception:
                continue
            if status.get("state") == "IDLE":
                # The timed move ended without an IR classification; discard
                # its stale result before taking a new picture.
                stale = await self.take_decision()
                if stale:
                    await hub.publish("classification_expired", {"decision": stale["decision"]})
                return

    async def _wait_until_idle(self) -> None:
        interval = self.app.state.settings.packing_idle_poll_ms / 1000
        while self.active:
            await asyncio.sleep(interval)
            try:
                status = await self.app.state.esp.status()
            except Exception:
                continue
            if status.get("state") == "IDLE" and status.get("stby") is True:
                return
