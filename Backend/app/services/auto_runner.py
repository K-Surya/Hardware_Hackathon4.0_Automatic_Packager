import asyncio, logging
from typing import Any
from app.events import hub
from app.services.esp_client import EspClient

log = logging.getLogger(__name__)

class AutoRunner:
    def __init__(self, esp: EspClient): self.esp=esp; self.task: asyncio.Task[None] | None=None; self.active=False; self.reason: str | None=None
    async def start(self, db: Any, *, step_duration_ms: int, poll_interval_ms: int, pause_on_bin_full: bool, max_consecutive_errors: int) -> bool:
        if self.active: return False
        self.active=True; self.reason=None
        self.task=asyncio.create_task(self._run(db,step_duration_ms,poll_interval_ms,pause_on_bin_full,max_consecutive_errors))
        await hub.publish("auto_state",{"active":True,"reason":None}); return True
    async def stop(self, reason: str="operator_stop") -> None:
        task=self.task; self.active=False; self.reason=reason
        if task and task is not asyncio.current_task():
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass
        self.task=None
        await hub.publish("auto_state",{"active":False,"reason":reason})
    async def _run(self, db: Any, duration: int, interval: int, pause_full: bool, max_errors: int) -> None:
        errors=0
        try:
            while self.active:
                try:
                    status=await self.esp.status(); errors=0
                    if status.get("bin_full"):
                        if pause_full:
                            await db.execute("INSERT INTO alerts(type,ultrasonic_cm,message) VALUES(?,?,?)",("bin_full",status.get("ultrasonic_cm"),"Auto-feed paused: bin full"))
                            await self.stop("bin_full"); return
                    elif status.get("state")=="IDLE" and status.get("stby") is True:
                        response=await self.esp.conveyor("forward",duration)
                        await db.execute("INSERT INTO commands(action,duration_ms,source,http_status,response_json,error) VALUES(?,?,?,?,?,?)",("CON_FOR",duration,"auto",response.status_code,response.text if response else None,None if response.is_success else "controller_rejected"))
                        if response.status_code >= 400: errors += 1
                    await asyncio.sleep(interval/1000)
                except asyncio.CancelledError: raise
                except Exception as exc:
                    errors += 1; log.warning("[AUTO] controller poll failed: %s",exc)
                    if errors >= max_errors: await self.stop("controller_unreachable"); return
                    await asyncio.sleep(interval/1000)
        except asyncio.CancelledError: pass

