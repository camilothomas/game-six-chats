from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import httpx

from clients.image_client import ImageClient
from config.settings import Settings

from session import ConversationSession

logger = logging.getLogger(__name__)

_MODERATION_FALLBACK = (
    "An abstract painting commemorating a conversation. Soft geometric shapes, "
    "warm muted tones, impressionistic style. No text, no people."
)


class Commemorator:
    """
    Generates a commemorative image from an image prompt and saves it locally
    alongside a metadata sidecar file.
    """

    def __init__(self, image_client: ImageClient, settings: Settings):
        self._image_client = image_client
        self._settings = settings

    async def generate_and_save(
        self,
        session: ConversationSession,
        image_prompt: str,
        narrative: str,
    ) -> Path:
        """
        1. Generate image via xAI image gen API
        2. Download and save to output/<session_id>_<timestamp>.png
        3. Write sidecar .txt with session metadata
        4. Return the image path
        """
        image_path, metadata_path = self._make_output_paths(session)

        logger.info("Generating commemorative image...")
        urls = await self._generate_with_fallback(image_prompt)

        if not urls:
            logger.warning("Image generation returned no results — saving session without image")
            self._write_sidecar(metadata_path, session=session, narrative=narrative, image_prompt=image_prompt)
            return metadata_path

        await self._image_client.download_and_save(urls[0], image_path)
        logger.info("Image saved to %s", image_path)

        self._write_sidecar(
            metadata_path,
            session=session,
            narrative=narrative,
            image_prompt=image_prompt,
        )

        return image_path

    async def _generate_with_fallback(self, prompt: str) -> list[str]:
        """Try the given prompt; on content moderation rejection retry with a safe fallback."""
        for attempt, p in enumerate([prompt, _MODERATION_FALLBACK], start=1):
            try:
                return await self._image_client.generate(p, aspect_ratio="16:9", resolution="1k", n=1)
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 400 and "moderation" in e.response.text.lower():
                    logger.warning("Prompt rejected by content moderation (attempt %d), %s",
                                   attempt, "retrying with fallback" if attempt == 1 else "giving up")
                else:
                    raise
        return []

    def _make_output_paths(self, session: ConversationSession) -> tuple[Path, Path]:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        stem = f"{session.session_id}_{ts}"
        base = self._settings.output_dir
        return base / f"{stem}.png", base / f"{stem}.txt"

    def _write_sidecar(
        self,
        path: Path,
        session: ConversationSession,
        narrative: str,
        image_prompt: str,
    ) -> None:
        lines = [
            f"session_id: {session.session_id}",
            f"started: {session.start_time.isoformat()}",
            f"turns: {session.turn_count()}",
            f"words: {session.word_count()}",
            "",
            "--- narrative ---",
            narrative,
            "",
            "--- image prompt ---",
            image_prompt,
            "",
            "--- transcript ---",
            session.to_plain_text(),
        ]
        path.write_text("\n".join(lines), encoding="utf-8")
        logger.debug("Sidecar written to %s", path)
