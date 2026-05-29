from __future__ import annotations

import logging
from pathlib import Path

import httpx

from config.settings import Settings

logger = logging.getLogger(__name__)


class ImageClient:
    """
    Async client for xAI's image generation endpoint.
    Uses httpx directly (not the OpenAI SDK) to support xAI-specific params
    like aspect_ratio and resolution.
    """

    def __init__(self, settings: Settings):
        self._base_url = settings.xai_base_url
        self._api_key = settings.xai_api_key
        self._default_model = settings.image_model

    async def generate(
        self,
        prompt: str,
        aspect_ratio: str = "16:9",
        resolution: str = "1k",
        n: int = 1,
    ) -> list[str]:
        """
        Generate images and return a list of URLs.
        aspect_ratio options: "1:1", "16:9", "9:16", "4:3", "3:4"
        resolution options: "1k", "2k"
        """
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self._base_url}/images/generations",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self._default_model,
                    "prompt": prompt,
                    "n": n,
                    "aspect_ratio": aspect_ratio,
                    "resolution": resolution,
                    "response_format": "url",
                },
                timeout=60.0,
            )
            if response.is_error:
                logger.error("Image gen error %s: %s", response.status_code, response.text)
                response.raise_for_status()
            data = response.json()
            return [item["url"] for item in data.get("data", [])]

    async def download_and_save(self, url: str, output_path: Path) -> Path:
        """Fetch image bytes from URL and write to output_path."""
        async with httpx.AsyncClient() as client:
            response = await client.get(url, timeout=30.0)
            response.raise_for_status()
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(response.content)
        return output_path
