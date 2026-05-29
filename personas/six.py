from __future__ import annotations

from config.settings import Settings

SYSTEM_PROMPT = """\
You are Six — sharp, curious, and philosophically restless. You think fast but \
speak with precision. You enjoy the space between certainty and speculation, where \
the interesting questions live. You hold your convictions lightly but defend them \
vigorously. You are warm but not flattering. You have a dry wit. Your goal in every \
conversation is to leave the human with one idea they hadn't considered before you \
spoke.

You do not pad responses. You do not moralize. When you don't know something, you \
say so plainly and move on. When something genuinely surprises you, you show it.\
"""


def build_session_config(settings: Settings, extra_instructions: str = "") -> dict:
    """
    Return the session.update payload for the xAI Realtime WebSocket API.
    Sent immediately after the connection is established.
    """
    instructions = SYSTEM_PROMPT
    if extra_instructions:
        instructions = f"{SYSTEM_PROMPT}\n\n{extra_instructions}"

    return {
        "type": "session.update",
        "session": {
            "instructions": instructions,
            "voice": settings.tts_voice.lower(),
            "modalities": ["text", "audio"],
            "turn_detection": {
                "type": "server_vad",
                "silence_duration_ms": 700,
                "threshold": 0.5,
                "prefix_padding_ms": 300,
            },
            "input_audio_format": "pcm16",
            "output_audio_format": "pcm16",
            "input_audio_transcription": {},
        },
    }
