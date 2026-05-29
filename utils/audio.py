from __future__ import annotations

import asyncio
import base64
from typing import Optional

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 24000
CHANNELS = 1
DTYPE = "int16"
CHUNK_FRAMES = 1024  # ~42ms at 24kHz


class MicStream:
    """
    Async context manager that captures microphone input as PCM16 chunks.
    Feeds raw bytes into an asyncio.Queue for the WebSocket sender to consume.
    Uses sounddevice's callback (runs in SD thread); enqueues via call_soon_threadsafe.
    """

    def __init__(self, queue: asyncio.Queue, loop: Optional[asyncio.AbstractEventLoop] = None):
        self._queue = queue
        self._loop = loop or asyncio.get_event_loop()
        self._stream: Optional[sd.InputStream] = None

    def _callback(self, indata: np.ndarray, frames: int, time, status) -> None:
        if status:
            pass  # ignore overflow/underflow silently in normal operation
        chunk = indata.copy().tobytes()
        self._loop.call_soon_threadsafe(self._queue.put_nowait, chunk)

    async def __aenter__(self) -> "MicStream":
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype=DTYPE,
            blocksize=CHUNK_FRAMES,
            callback=self._callback,
        )
        self._stream.start()
        return self

    async def __aexit__(self, *args) -> None:
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None


class SpeakerStream:
    """
    Async context manager that plays PCM16 audio chunks through the speaker.
    Accepts chunks via enqueue(); a background task drains the queue to sounddevice.
    """

    def __init__(self):
        self._queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._stream: Optional[sd.OutputStream] = None
        self._drain_task: Optional[asyncio.Task] = None

    async def __aenter__(self) -> "SpeakerStream":
        self._stream = sd.OutputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype=DTYPE,
        )
        self._stream.start()
        self._drain_task = asyncio.create_task(self._drain_loop())
        return self

    async def __aexit__(self, *args) -> None:
        if self._drain_task:
            self._drain_task.cancel()
            try:
                await self._drain_task
            except asyncio.CancelledError:
                pass
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    async def enqueue(self, pcm_bytes: bytes) -> None:
        await self._queue.put(pcm_bytes)

    async def drain(self) -> None:
        """Wait until the playback queue is empty."""
        await self._queue.join()

    async def _drain_loop(self) -> None:
        while True:
            chunk = await self._queue.get()
            if self._stream and self._stream.active:
                audio = np.frombuffer(chunk, dtype=DTYPE)
                self._stream.write(audio)
            self._queue.task_done()


def pcm16_to_base64(pcm: bytes) -> str:
    return base64.b64encode(pcm).decode("utf-8")


def base64_to_pcm16(b64: str) -> bytes:
    return base64.b64decode(b64)


if __name__ == "__main__":
    """Quick mic→speaker loopback test. Speak into mic; hear yourself back."""
    import time

    async def loopback():
        queue: asyncio.Queue[bytes] = asyncio.Queue()
        loop = asyncio.get_event_loop()
        async with MicStream(queue, loop) as _mic, SpeakerStream() as speaker:
            print("Loopback active — speak into mic (Ctrl+C to stop)")
            try:
                while True:
                    chunk = await queue.get()
                    await speaker.enqueue(chunk)
            except asyncio.CancelledError:
                pass

    try:
        asyncio.run(loopback())
    except KeyboardInterrupt:
        print("\nLoopback stopped.")
