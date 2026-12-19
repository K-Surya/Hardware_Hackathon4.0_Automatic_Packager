from typing import Any
import httpx

class EspClient:
    def __init__(self, client: httpx.AsyncClient, base_url: str, timeout_ms: int):
        self.client, self.base_url, self.timeout = client, base_url.rstrip("/"), timeout_ms / 1000
    async def status(self) -> dict[str, Any]:
        response = await self.client.get(f"{self.base_url}/status", timeout=self.timeout)
        response.raise_for_status(); return response.json()
    async def conveyor(self, direction: str, duration_ms: int) -> httpx.Response:
        endpoint = "con_for" if direction == "forward" else "con_rev"
        return await self.client.post(f"{self.base_url}/{endpoint}", params={"t": duration_ms}, timeout=self.timeout)
