"""In-process WebSocket connection registry for chat "new message" nudges.

The socket carries only a tiny event ({"type":"message","thread_id":...}); the client then re-reads the thread
over the normal authenticated REST API, so authorization stays in one place and no message text goes over the socket.

Scope: this hub is per-process. With several workers/instances a nudge only reaches sockets on the process that
handled the POST; the client's slow polling fallback covers the rest. Cross-process fan-out would need Redis pub/sub."""
from __future__ import annotations

import asyncio
import logging
import threading
import uuid

logger = logging.getLogger(__name__)

MAX_CONNECTIONS_PER_USER = 5


class ConnectionHub:
    def __init__(self):
        self._conns: dict[uuid.UUID, set] = {}
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def register(self, user_id: uuid.UUID, ws) -> bool:
        with self._lock:
            conns = self._conns.setdefault(user_id, set())
            if len(conns) >= MAX_CONNECTIONS_PER_USER:
                return False
            conns.add(ws)
            return True

    def unregister(self, user_id: uuid.UUID, ws) -> None:
        with self._lock:
            conns = self._conns.get(user_id)
            if conns:
                conns.discard(ws)
                if not conns:
                    del self._conns[user_id]

    def connection_count(self) -> int:
        with self._lock:
            return sum(len(c) for c in self._conns.values())

    async def _send(self, user_id: uuid.UUID, payload: dict) -> None:
        with self._lock:
            targets = list(self._conns.get(user_id, ()))
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:  # noqa: BLE001 - dead socket; its handler loop will clean up
                self.unregister(user_id, ws)

    def notify(self, user_id: uuid.UUID, payload: dict) -> None:
        """Thread-safe; callable from sync request handlers. No-op when the user has no open socket."""
        loop = self._loop
        if loop is None or not loop.is_running():
            return
        with self._lock:
            if user_id not in self._conns:
                return
        try:
            asyncio.run_coroutine_threadsafe(self._send(user_id, payload), loop)
        except Exception:  # noqa: BLE001
            logger.warning("ws_notify_failed")


hub = ConnectionHub()
