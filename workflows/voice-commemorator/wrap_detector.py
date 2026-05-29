from __future__ import annotations

import asyncio
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class WrapDetector:
    """
    Signals session wrap via an asyncio.Event.

    Two trigger mechanisms:
    1. Transcript scan — call check_transcript() after each response.text.done event.
       If the session contains a wrap phrase, the event is set.
    2. Keyboard listener — pynput GlobalHotKeys watches for Ctrl+W in a daemon thread.
       Fires via loop.call_soon_threadsafe so it's safe across threads.
    """

    def __init__(self, session, loop: Optional[asyncio.AbstractEventLoop] = None):
        self._session = session
        self._loop = loop or asyncio.get_event_loop()
        self._event = asyncio.Event()
        self._keyboard_listener = None

    @property
    def triggered(self) -> asyncio.Event:
        return self._event

    def start_keyboard_listener(self) -> None:
        """Start pynput GlobalHotKeys in a daemon thread."""
        try:
            from pynput import keyboard

            def on_wrap():
                logger.info("Wrap triggered by keyboard shortcut")
                self._loop.call_soon_threadsafe(self._event.set)

            self._keyboard_listener = keyboard.GlobalHotKeys({
                "<ctrl>+w": on_wrap,
            })
            self._keyboard_listener.daemon = True
            self._keyboard_listener.start()
            logger.debug("Keyboard listener started (Ctrl+W to wrap)")
        except Exception as e:
            logger.warning("Could not start keyboard listener: %s", e)

    def check_transcript(self) -> None:
        """
        Check if the session contains a wrap phrase.
        Call this after each response.text.done event.
        """
        if self._session.contains_wrap_phrase():
            logger.info("Wrap triggered by transcript phrase")
            self._event.set()

    def stop(self) -> None:
        """Stop the keyboard listener thread."""
        if self._keyboard_listener:
            try:
                self._keyboard_listener.stop()
            except Exception:
                pass
            self._keyboard_listener = None
