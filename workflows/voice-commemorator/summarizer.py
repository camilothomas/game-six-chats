from __future__ import annotations

import logging

from clients.chat_client import ChatClient
from config.settings import Settings

from session import ConversationSession

logger = logging.getLogger(__name__)

_NARRATIVE_SYSTEM = """\
You are a literary observer of conversations. Your role is to write a concise, \
vivid narrative summary of a conversation you witnessed — not as a participant, \
but as someone who watched and listened closely.

Capture: the emotional arc, the main themes or ideas explored, the tone between \
the speakers, and one or two moments that felt genuinely alive or surprising. \
Write 3-5 sentences. Be specific, not generic. Avoid filler phrases like \
"the conversation explored" — just show what happened.\
"""

_IMAGE_PROMPT_SYSTEM = """\
You are an art director translating emotional and intellectual content into \
visual language. Given a narrative summary of a conversation, write a single \
rich paragraph that could be given to an AI image generator to create a \
painting or illustration that commemorates the conversation.

Be specific about:
- Visual composition and artistic style (e.g., painterly, photographic, abstract, graphic novel)
- Color palette that reflects the emotional tone
- Symbolic or metaphorical imagery drawn from the conversation's themes
- Lighting, atmosphere, and mood
- One or two concrete visual details that anchor the image

Do NOT include text, speech bubbles, or people talking. The image should feel \
like a visual poem about the ideas — not a literal depiction of two people chatting.\
"""


class Summarizer:
    """
    Two-stage chain: conversation transcript → narrative → image gen prompt.
    """

    def __init__(self, chat_client: ChatClient, settings: Settings):
        self._client = chat_client
        self._settings = settings

    async def summarize_conversation(self, transcript: str) -> str:
        """Stage 1: Plain-language narrative of the conversation's arc."""
        logger.info("Summarizing conversation transcript...")
        narrative = await self._client.complete(
            messages=[
                {"role": "system", "content": _NARRATIVE_SYSTEM},
                {"role": "user", "content": f"Here is the conversation transcript:\n\n{transcript}"},
            ],
            temperature=0.6,
            max_tokens=300,
        )
        logger.debug("Narrative: %s", narrative)
        return narrative.strip()

    async def build_image_prompt(self, narrative: str) -> str:
        """Stage 2: Rich image generation prompt from the narrative."""
        logger.info("Building image generation prompt...")
        image_prompt = await self._client.complete(
            messages=[
                {"role": "system", "content": _IMAGE_PROMPT_SYSTEM},
                {"role": "user", "content": f"Create an image generation prompt for:\n\n{narrative}"},
            ],
            temperature=0.8,
            max_tokens=400,
        )
        logger.debug("Image prompt: %s", image_prompt)
        return image_prompt.strip()

    async def run(self, session: ConversationSession) -> tuple[str, str]:
        """
        Orchestrate both stages. Returns (narrative, image_prompt).
        """
        transcript = session.to_plain_text()
        if not transcript.strip():
            return ("No conversation recorded.", "A blank canvas in muted tones.")

        narrative = await self.summarize_conversation(transcript)
        image_prompt = await self.build_image_prompt(narrative)
        return narrative, image_prompt
