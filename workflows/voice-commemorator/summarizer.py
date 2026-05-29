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
You are a creative director who turns conversations into compelling visual prompts \
for AI image generators.

Read the conversation transcript carefully. Identify the most visually interesting \
subject matter — this could be a specific person described, a technology, a place, \
an animal, an era, an object, or an abstract concept made concrete.

Then write ONE focused image generation prompt that:
- Leads with the most compelling concrete subject (e.g. "A weathered 1960s IBM \
mainframe the size of a room, glowing magnetic tape reels..." not "an abstract \
representation of technology")
- Specifies artistic style (photorealistic, oil painting, risograph print, \
ink illustration, etc.)
- Includes lighting and color palette
- Adds 2-3 specific details that ground the image in the conversation's content
- Ends with atmosphere/mood

If the conversation described a real or imagined person, make them the subject. \
If it covered a historical era, a machine, a place, or a scene — put that at center. \
Extract the most concrete interesting thing and build the image around it.

Return only the prompt. No preamble, no explanation.\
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

    async def build_image_prompt(self, narrative: str, transcript: str) -> str:
        """Stage 2: Rich image generation prompt from transcript + narrative."""
        logger.info("Building image generation prompt...")
        image_prompt = await self._client.complete(
            messages=[
                {"role": "system", "content": _IMAGE_PROMPT_SYSTEM},
                {"role": "user", "content": (
                    f"Conversation transcript:\n\n{transcript}\n\n"
                    f"Narrative summary:\n\n{narrative}"
                )},
            ],
            temperature=0.9,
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
        image_prompt = await self.build_image_prompt(narrative, transcript)
        return narrative, image_prompt
