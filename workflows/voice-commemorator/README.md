# voice-commemorator

Have a real-time voice conversation with **Six** — a sharp, philosophically curious AI character — then generate a commemorative image from the session.

## What it does

1. Connects to xAI's Grok Realtime voice API via WebSocket
2. You speak; Six responds in real-time with audio + text transcript
3. When you're done, trigger the wrap-up (see below)
4. Six's conversation is summarized into a visual narrative
5. An image is generated and saved locally to `output/`

## Setup

From the repo root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .

cp .env.example .env
# Edit .env — add your XAI_API_KEY
```

macOS users: you may need to grant microphone access in System Settings → Privacy & Security → Microphone.

## Running

```bash
python workflows/voice-commemorator/main.py
```

## Wrapping up

Two ways to trigger the wrap-up and image generation:

- **Say** `"wrap it up"` (or `"that's a wrap"`, `"let's wrap"`)
- **Press** `Ctrl+W`

After wrap, the workflow summarizes the conversation and generates one 16:9 commemorative image saved to `output/<session_id>_<timestamp>.png`. A sidecar `.txt` file with the narrative, image prompt, and full transcript is saved alongside it.

## Output

```
output/
├── <session_id>_<timestamp>.png   ← commemorative image
└── <session_id>_<timestamp>.txt   ← narrative + prompt + transcript
```

Both files are gitignored. They stay local.

## Six's character

> Sharp, curious, and philosophically restless. Warm but not flattering. Dry wit.
> Goal: leave you with one idea you hadn't considered before.
