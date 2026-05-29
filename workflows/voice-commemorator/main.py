from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.text import Text

# Repo root and workflow dir on path so this runs directly as a script
_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parents[1]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(_HERE))

from clients.chat_client import ChatClient
from clients.image_client import ImageClient
from clients.voice_ws_client import VoiceWebSocketClient
from config.settings import load_settings
from personas.six import build_session_config
from utils.audio import MicStream, SpeakerStream

from commemorator import Commemorator
from session import ConversationSession
from summarizer import Summarizer
from wrap_detector import WrapDetector

console = Console()


def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # Quiet noisy libraries
    logging.getLogger("websockets").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)


def _register_event_handlers(
    client: VoiceWebSocketClient,
    session: ConversationSession,
    wrap_detector: WrapDetector,
    speaker_queue: asyncio.Queue,
    live: Live,
) -> None:
    text_buffer: list[str] = []

    def _refresh_display() -> None:
        lines = []
        for turn in session.turns[-12:]:  # show last 12 turns
            color = "cyan" if turn.speaker.value == "six" else "white"
            lines.append(f"[{turn.formatted_time()}] [{color}]{turn.display_name()}[/]: {turn.text}")
        if lines:
            live.update(Panel("\n".join(lines), title="[bold]Conversation with Six[/]", border_style="dim"))

    async def on_session_created(event: dict) -> None:
        console.print("[dim]Session established. Speak when ready. Say 'wrap it up' or press Ctrl+W to finish.[/dim]")

    async def on_audio_delta(event: dict) -> None:
        from utils.audio import base64_to_pcm16
        b64 = event.get("delta", "")
        if b64:
            await speaker_queue.put(base64_to_pcm16(b64))

    async def on_text_delta(event: dict) -> None:
        delta = event.get("delta", "")
        if delta:
            text_buffer.append(delta)

    async def on_text_done(event: dict) -> None:
        full_text = "".join(text_buffer)
        text_buffer.clear()
        if full_text.strip():
            session.append_assistant_turn(full_text.strip())
            _refresh_display()
            wrap_detector.check_transcript()

    async def on_item_created(event: dict) -> None:
        item = event.get("item", {})
        if item.get("role") == "user":
            content = item.get("content", [])
            transcript = ""
            for block in content:
                if block.get("type") in ("input_text", "input_audio"):
                    transcript = block.get("transcript") or block.get("text") or ""
                    break
            if transcript.strip():
                session.append_user_turn(transcript.strip())
                _refresh_display()

    async def on_transcription_done(event: dict) -> None:
        transcript = event.get("transcript", "")
        if transcript.strip():
            session.append_user_turn(transcript.strip())
            _refresh_display()
            wrap_detector.check_transcript()

    async def on_speech_started(event: dict) -> None:
        console.print("[dim]listening...[/dim]", end="\r")

    async def on_speech_stopped(event: dict) -> None:
        console.print("[dim]processing...[/dim]", end="\r")
        await client.request_response()

    async def on_response_done(event: dict) -> None:
        # Pull Six's transcript from the completed response object
        # (fires when audio-only responses complete, where text.done never fires)
        output = event.get("response", {}).get("output", [])
        for item in output:
            if item.get("role") == "assistant":
                for block in item.get("content", []):
                    text = block.get("transcript") or block.get("text") or ""
                    if text.strip() and not any(t.text == text.strip() for t in session.turns):
                        session.append_assistant_turn(text.strip())
                        _refresh_display()
                        wrap_detector.check_transcript()

    async def on_error(event: dict) -> None:
        err = event.get("error", {})
        console.print(f"[red]API error:[/red] {err.get('message', 'unknown')}")

    async def on_any_event(event: dict) -> None:
        logging.getLogger(__name__).debug("EVENT: %s", event.get("type"))

    client.on("session.created", on_session_created)
    client.on("response.output_audio.delta", on_audio_delta)
    client.on("response.output_audio_transcript.delta", on_text_delta)   # Six's live transcript
    client.on("response.output_audio_transcript.done", on_text_done)     # Six's final transcript
    client.on("conversation.item.input_audio_transcription.completed", on_transcription_done)  # user final
    client.on("input_audio_buffer.speech_started", on_speech_started)
    client.on("input_audio_buffer.speech_stopped", on_speech_stopped)
    client.on("response.done", on_response_done)
    client.on("error", on_error)


async def run_session(force_wrap: asyncio.Event | None = None) -> None:
    settings = load_settings()
    _configure_logging(settings.log_level)

    session = ConversationSession()
    loop = asyncio.get_event_loop()

    wrap_detector = WrapDetector(session, loop)
    wrap_detector.start_keyboard_listener()

    chat_client = ChatClient(settings)
    image_client = ImageClient(settings)
    summarizer = Summarizer(chat_client, settings)
    commemorator = Commemorator(image_client, settings)

    session_config = build_session_config(settings)
    ws_client = VoiceWebSocketClient(settings, session_config)

    speaker_queue: asyncio.Queue = asyncio.Queue()
    mic_queue: asyncio.Queue = asyncio.Queue()

    console.print(Panel(
        "[bold]Voice Commemorator[/bold]\n\n"
        "You're about to speak with [cyan]Six[/cyan].\n"
        "When you're done, say [italic]'wrap it up'[/italic] or press [bold]Ctrl+W[/bold].\n"
        "Six will summarize your conversation and generate a commemorative image.",
        border_style="cyan",
    ))

    with Live(console=console, refresh_per_second=4) as live:
        _register_event_handlers(ws_client, session, wrap_detector, speaker_queue, live)

        await ws_client.connect()

        async def mic_capture_task():
            async with MicStream(mic_queue, loop) as _mic:
                while True:
                    chunk = await mic_queue.get()
                    await ws_client.send_audio(chunk)

        async def speaker_output_task():
            async with SpeakerStream() as speaker:
                while True:
                    chunk = await speaker_queue.get()
                    await speaker.enqueue(chunk)

        async def wrap_monitor_task():
            if force_wrap:
                tasks = [
                    asyncio.create_task(wrap_detector.triggered.wait()),
                    asyncio.create_task(force_wrap.wait()),
                ]
                _, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for t in pending:
                    t.cancel()
                    try:
                        await t
                    except asyncio.CancelledError:
                        pass
            else:
                await wrap_detector.triggered.wait()

        mic_task = asyncio.create_task(mic_capture_task(), name="mic_capture")
        speaker_task = asyncio.create_task(speaker_output_task(), name="speaker_output")
        wrap_task = asyncio.create_task(wrap_monitor_task(), name="wrap_monitor")

        done, pending = await asyncio.wait(
            {mic_task, speaker_task, wrap_task},
            return_when=asyncio.FIRST_COMPLETED,
        )

        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)

    wrap_detector.stop()
    await ws_client.close()

    # Wrap-up pipeline
    if session.turn_count() == 0:
        console.print("[yellow]No conversation recorded — nothing to commemorate.[/yellow]")
        return

    console.print("\n[bold cyan]Wrapping up...[/bold cyan]")

    with console.status("[cyan]Summarizing conversation...[/cyan]"):
        narrative, image_prompt = await summarizer.run(session)

    with console.status("[cyan]Generating commemorative image...[/cyan]"):
        image_path = await commemorator.generate_and_save(session, image_prompt, narrative)

    console.print(Panel(
        f"[bold]Conversation commemorated[/bold]\n\n"
        f"[dim]Summary:[/dim]\n{narrative}\n\n"
        f"[dim]Image saved to:[/dim] {image_path}",
        border_style="green",
        title="[green]Done[/green]",
    ))


def main() -> None:
    force_wrap = asyncio.Event()

    async def _run():
        await run_session(force_wrap=force_wrap)

    loop = asyncio.new_event_loop()

    def _on_sigint():
        console.print("\n[yellow]Ctrl+C — wrapping up...[/yellow]")
        loop.call_soon_threadsafe(force_wrap.set)

    import signal
    loop.add_signal_handler(signal.SIGINT, _on_sigint)

    try:
        loop.run_until_complete(_run())
    finally:
        loop.close()


if __name__ == "__main__":
    main()
