import asyncio
from typing import Any, Optional


class EventBus:
    def __init__(self):
        self._subscribers: dict[str, list[asyncio.Queue]] = {"elder": [], "caregiver": []}
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    def subscribe(self, role: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._subscribers.setdefault(role, []).append(q)
        return q

    def unsubscribe(self, role: str, q: asyncio.Queue) -> None:
        if q in self._subscribers.get(role, []):
            self._subscribers[role].remove(q)

    def connected_count(self, role: str) -> int:
        return len(self._subscribers.get(role, []))

    def publish(self, roles: list[str], event: str, data: Any) -> None:
        payload = {"event": event, "data": data}
        for role in roles:
            for q in self._subscribers.get(role, []):
                if self.loop is not None:
                    self.loop.call_soon_threadsafe(q.put_nowait, payload)
                else:
                    q.put_nowait(payload)

    def publish_both(self, event: str, data: Any) -> None:
        self.publish(["elder", "caregiver", "family"], event, data)


bus = EventBus()
