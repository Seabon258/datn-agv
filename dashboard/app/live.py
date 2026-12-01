"""WebSocket /ws/live: day trang thai (gioi han live_hz) + su kien moi cho trinh duyet. Moi tin co seq va ts."""
import asyncio
import json
import time

from .config import settings


class LiveHub:
    def __init__(self):
        self.clients = set()
        self.seq = 0
        self.loop = None
        self._last_status = {}

    def attach_loop(self, loop):
        self.loop = loop

    async def register(self, ws):
        self.clients.add(ws)

    def unregister(self, ws):
        self.clients.discard(ws)

    def _msg(self, kind, payload):
        self.seq += 1
        return json.dumps({'seq': self.seq, 'ts': time.time(), 'kind': kind, 'data': payload})

    async def _send_all(self, text):
        dead = []
        for ws in list(self.clients):
            try:
                await asyncio.wait_for(ws.send_text(text), timeout=1.0)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.unregister(ws)

    def publish(self, kind, payload, throttle_key=None):
        """Goi tu bat ky luong nao. throttle_key: gioi han tan so day (status) theo live_hz."""
        if not self.clients or self.loop is None:
            return
        if throttle_key is not None:
            now = time.time()
            if now - self._last_status.get(throttle_key, 0) < 1.0 / max(0.5, settings.live_hz):
                return
            self._last_status[throttle_key] = now
        text = self._msg(kind, payload)
        try:
            asyncio.run_coroutine_threadsafe(self._send_all(text), self.loop)
        except RuntimeError:
            pass


hub = LiveHub()
