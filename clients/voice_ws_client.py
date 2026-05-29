from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from typing import Awaitable, Callable

import websockets
from websockets.exceptions import ConnectionClosedOK, ConnectionClosedError

from config.settings import Settings
from utils.audio import pcm16_to_base64

logger = logging.getLogger(__name__)

EventHandler = Callable[[dict], Awaitable[None]]


class VoiceWebSocketClient:
    """
    Manages the persistent WebSocket connection to the xAI Realtime voice API.

    Responsibilities:
    - Authenticate via Authorization header on connect
    - Send session.update with persona config immediately after connect
    - Run concurrent _send_loop and _recv_loop
    - Dispatch received events to registered handlers by event type
    - Stream mic audio via send_audio()
    - Handle graceful shutdown
    """

    def __init__(self, settings: Settings, session_config: dict):
        self._url = f"{settings.xai_realtime_url}?model={settings.voice_model}"
        self._api_key = settings.xai_api_key
        self._session_config = session_config
        self._ws = None
        self._send_queue: asyncio.Queue[str] = asyncio.Queue()
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)
        self._send_task: asyncio.Task | None = None
        self._recv_task: asyncio.Task | None = None
        self._closed = False

    def on(self, event_type: str, handler: EventHandler) -> None:
        """Register a handler for a specific event type. Multiple handlers allowed."""
        self._handlers[event_type].append(handler)

    async def connect(self) -> None:
        """Open WebSocket, authenticate, send session.update, start loops."""
        self._ws = await websockets.connect(
            self._url,
            additional_headers={"Authorization": f"Bearer {self._api_key}"},
            ping_interval=20,
            ping_timeout=10,
        )
        logger.info("WebSocket connected to %s", self._url)

        # Send the session config (persona, audio format, VAD settings)
        await self._ws.send(json.dumps(self._session_config))

        self._send_task = asyncio.create_task(self._send_loop(), name="ws_send")
        self._recv_task = asyncio.create_task(self._recv_loop(), name="ws_recv")

    async def send_audio(self, pcm_bytes: bytes) -> None:
        """Encode PCM16 as base64 and enqueue as input_audio_buffer.append."""
        msg = json.dumps({
            "type": "input_audio_buffer.append",
            "audio": pcm16_to_base64(pcm_bytes),
        })
        await self._send_queue.put(msg)

    async def commit_audio(self) -> None:
        """Force-commit the audio buffer (normally handled by server VAD)."""
        await self._send_queue.put(json.dumps({"type": "input_audio_buffer.commit"}))

    async def request_response(self) -> None:
        """Explicitly ask the server to generate a response now."""
        await self._send_queue.put(json.dumps({"type": "response.create"}))

    async def send_text(self, text: str) -> None:
        """Inject a text turn and trigger a response."""
        item_msg = json.dumps({
            "type": "conversation.item.create",
            "item": {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": text}],
            },
        })
        response_msg = json.dumps({"type": "response.create"})
        await self._send_queue.put(item_msg)
        await self._send_queue.put(response_msg)

    async def close(self) -> None:
        """Graceful teardown: drain send queue, close WebSocket, cancel tasks."""
        self._closed = True
        # Drain pending sends
        while not self._send_queue.empty():
            try:
                self._send_queue.get_nowait()
            except asyncio.QueueEmpty:
                break

        for task in (self._send_task, self._recv_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass

        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

        logger.info("WebSocket closed")

    async def _send_loop(self) -> None:
        """Drain the send queue and write frames to the WebSocket."""
        try:
            while not self._closed:
                msg = await self._send_queue.get()
                if self._ws:
                    await self._ws.send(msg)
        except (ConnectionClosedOK, ConnectionClosedError):
            logger.debug("Send loop: connection closed")
        except asyncio.CancelledError:
            pass

    async def _recv_loop(self) -> None:
        """Read frames from WebSocket, parse JSON, dispatch to handlers."""
        try:
            async for raw in self._ws:
                if self._closed:
                    break
                try:
                    event = json.loads(raw)
                except json.JSONDecodeError:
                    logger.warning("Received non-JSON frame: %s", raw[:100])
                    continue

                event_type = event.get("type", "unknown")
                logger.debug("EVENT: %s", event_type)

                handlers = self._handlers.get(event_type, [])
                for handler in handlers:
                    try:
                        await handler(event)
                    except Exception as e:
                        logger.error("Handler error for %s: %s", event_type, e)

        except (ConnectionClosedOK, ConnectionClosedError):
            logger.debug("Recv loop: connection closed")
        except asyncio.CancelledError:
            pass
