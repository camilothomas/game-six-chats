from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from clients.image_client import ImageClient
from config.settings import Settings

from session import ConversationSession

logger = logging.getLogger(__name__)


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
        urls = await self._image_client.generate(
            prompt=image_prompt,
            aspect_ratio="16:9",
            resolution="1k",
            n=1,
        )

        if not urls:
            raise RuntimeError("Image generation returned no results")

        await self._image_client.download_and_save(urls[0], image_path)
        logger.info("Image saved to %s", image_path)

        self._write_sidecar(
            metadata_path,
            session=session,
            narrative=narrative,
            image_prompt=image_prompt,
        )

        return image_path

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
