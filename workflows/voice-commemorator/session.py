from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class Speaker(Enum):
    USER = "user"
    SIX = "six"


@dataclass
class Turn:
    speaker: Speaker
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def formatted_time(self) -> str:
        return self.timestamp.strftime("%H:%M:%S")

    def display_name(self) -> str:
        return "You" if self.speaker == Speaker.USER else "Six"


_WRAP_PHRASES = frozenset({
    "wrap it up",
    "wrap up",
    "that's a wrap",
    "thats a wrap",
    "let's wrap",
    "lets wrap",
    "time to wrap",
    "wrap this up",
})


class ConversationSession:
    """
    Append-only transcript of the conversation.
    Thread-safe for reads (turns property returns a copy).
    """

    def __init__(self, session_id: str | None = None):
        self._session_id = session_id or str(uuid.uuid4())[:8]
        self._turns: list[Turn] = []
        self._start_time = datetime.now(timezone.utc)

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def start_time(self) -> datetime:
        return self._start_time

    @property
    def turns(self) -> list[Turn]:
        return list(self._turns)

    def append_user_turn(self, text: str) -> Turn:
        turn = Turn(speaker=Speaker.USER, text=text)
        self._turns.append(turn)
        return turn

    def append_assistant_turn(self, text: str) -> Turn:
        turn = Turn(speaker=Speaker.SIX, text=text)
        self._turns.append(turn)
        return turn

    def to_plain_text(self) -> str:
        lines = []
        for turn in self._turns:
            lines.append(f"[{turn.formatted_time()}] {turn.display_name()}: {turn.text}")
        return "\n".join(lines)

    def contains_wrap_phrase(self) -> bool:
        """Check the last 3 user turns for a wrap-up trigger phrase."""
        user_turns = [t for t in self._turns if t.speaker == Speaker.USER]
        recent = user_turns[-3:]
        for turn in recent:
            normalized = turn.text.lower().strip()
            for phrase in _WRAP_PHRASES:
                if phrase in normalized:
                    return True
        return False

    def word_count(self) -> int:
        return sum(len(t.text.split()) for t in self._turns)

    def turn_count(self) -> int:
        return len(self._turns)
