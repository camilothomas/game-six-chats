# game-six-chats

Real-time voice conversation workflows with xAI's Grok APIs. Each workflow in `workflows/` is a self-contained mini flow. Shared API clients, audio utilities, and personas live at the top level.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .

cp .env.example .env
# Edit .env and add your XAI_API_KEY
```

## Workflows

- [**voice-commemorator**](workflows/voice-commemorator/README.md) — Have a real-time voice conversation with Six, then generate a commemorative image from the session.

## Security

- `.env` is gitignored — never commit credentials
- `output/` is gitignored — generated images and session metadata stay local
- Audio files (`*.wav`, `*.mp3`, etc.) are gitignored
