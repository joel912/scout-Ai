import asyncio
from collections import defaultdict
from fastapi import WebSocket


class EventHub:
    def __init__(self) -> None:
        self.connections: dict[str, set[WebSocket]] = defaultdict(set)
        self.lock = asyncio.Lock()

    async def connect(self, session_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self.lock:
            self.connections[session_id].add(websocket)

    async def disconnect(self, session_id: str, websocket: WebSocket) -> None:
        async with self.lock:
            self.connections[session_id].discard(websocket)

    async def publish(self, session_id: str, event: dict) -> None:
        async with self.lock:
            targets = list(self.connections[session_id])
        for ws in targets:
            try:
                await ws.send_json(event)
            except Exception:
                await self.disconnect(session_id, ws)


hub = EventHub()
