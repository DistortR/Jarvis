import argparse
import json
import os
import re
import signal
import subprocess
import sys
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from uuid import uuid4

from agent import CodexAgent
from live_audio import LiveTranscript
from local_agent import LocalAgent, LocalHandoff, LocalStopped, LocalUnavailable
from recording import record_transcript
from settings import Settings
from wake import WakeDetector, wake_loop

ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".jarvis"
VOICE = STATE / "voices" / "en_GB-jarvis-high.onnx"


def speech_text(text):
    text = re.sub(r"```[^\n]*\n.*?```", " ", text, flags=re.S)
    text = re.sub(r"!?\[([^\]\n]+)\]\((?:[^()\n]|\([^()\n]*\))*\)", r"\1", text)
    text = re.sub(r"\(\s*<?(?:https?://|www\.)[^\s<>]+?>?\s*\)", "", text, flags=re.I)
    text = re.sub(r"<?(?:[a-z][a-z0-9+.-]*://|www\.)[^\s<>]+>?",
                  lambda match: match[0][-1] if match[0][-1] in ".,!?;" else "", text, flags=re.I)
    text = re.sub(r"^\s*(?:#{1,6}\s+|>\s*|[-+*]\s+)", "", text, flags=re.M)
    text = re.sub(r"[_*`~]", "", text)
    return re.sub(r"\s+([.,!?;])", r"\1", " ".join(text.split()))


@cache
def piper_voice():
    from piper import PiperVoice

    return PiperVoice.load(VOICE)


def speak(text, muted=lambda: False):
    text = speech_text(text)
    if not text or muted():
        return
    with TemporaryDirectory(dir=STATE) as directory:
        audio = Path(directory) / "reply.wav"
        with wave.open(str(audio), "wb") as wav:
            piper_voice().synthesize_wav(text, wav)
        if muted():
            return
        boosted = Path(directory) / "reply-louder.wav"
        subprocess.run(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(audio),
             "-af", "volume=3dB,alimiter=limit=0.97:level=0:latency=1", str(boosted)],
            check=True, timeout=30,
        )
        if muted():
            return
        with subprocess.Popen(["pw-play", str(boosted)]) as player:
            try:
                for _ in range(1200):
                    if muted():
                        return
                    try:
                        status = player.wait(timeout=0.1)
                    except subprocess.TimeoutExpired:
                        continue
                    if status:
                        raise subprocess.CalledProcessError(status, player.args)
                    return
                raise subprocess.TimeoutExpired(player.args, 120)
            finally:
                if player.poll() is None:
                    player.kill()


@contextmanager
def overlay(initial="Idle", service_controls=False, single_turn=False):
    if not os.environ.get("WAYLAND_DISPLAY"):
        yield (lambda phase: None), None, (lambda reply: None)
        return
    with TemporaryDirectory(dir=STATE) as directory:
        status = Path(directory) / "phase"
        approval = Path(directory) / "approval"
        decision = Path(directory) / "decision"
        reply = Path(directory) / "reply"
        approval.write_text("{}")
        decision.touch()
        reply.touch()

        def update(phase):
            status.write_text(phase)

        update(initial)
        try:
            panel = subprocess.Popen(
                ["qs", "-p", str(ROOT / "overlay.qml")],
                env={**os.environ, "JARVIS_PHASE_FILE": str(status),
                     "JARVIS_SERVICE_CONTROLS": "1" if service_controls else "0",
                     "JARVIS_FOLLOW_UP_SETTING": str(STATE / "follow-up-mic"),
                     "JARVIS_PID": str(os.getpid()),
                     "JARVIS_SETTINGS_QML": str(ROOT / "settings.qml")
                     if (STATE / "experimental").is_dir() else "",
                     "JARVIS_SINGLE_TURN": "1" if single_turn else "0"},
            )
        except OSError as error:
            print(f"Jarvis overlay: {error}", file=sys.stderr, flush=True)
            yield update, None, (lambda reply: None)
        else:
            def confirm(title, details, accept_label):
                token = uuid4().hex
                approval.write_text(json.dumps(
                    {"token": token, "title": title, "details": details, "acceptLabel": accept_label}
                ))
                try:
                    deadline = monotonic() + 60
                    while monotonic() < deadline and panel.poll() is None:
                        response = decision.read_text().strip()
                        if response == f"{token} accept":
                            return True
                        if response == f"{token} decline":
                            return False
                        sleep(0.05)
                    return False
                finally:
                    approval.write_text("{}")

            with panel:
                try:
                    yield update, confirm, reply.write_text
                    if single_turn and reply.stat().st_size:
                        update("Idle")
                        panel.wait()
                finally:
                    if panel.poll() is None:
                        panel.kill()


def answer(transcript, agent, update, muted, confirm=None, show_reply=lambda reply: None):
    if not transcript.strip():
        return

    def say(text, stopped):
        if not stopped() and speech_text(text):
            update("Speaking")
            speak(text, stopped)

    update("Thinking")
    with ThreadPoolExecutor(max_workers=1) as voice:
        updates = []
        final_audio = None
        finished = False

        def announce(text):
            updates.append(text)
            show_reply("\n\n".join(updates))

            def speak_progress():
                try:
                    say(text, lambda: finished or muted())
                except (OSError, subprocess.SubprocessError) as error:
                    print(f"Jarvis progress audio: {error}", file=sys.stderr, flush=True)
                finally:
                    if not finished:
                        update("Silenced" if muted() else "Thinking")

            voice.submit(speak_progress)

        def finish(reply):
            nonlocal finished, final_audio
            finished = True
            show_reply(reply)
            final_audio = voice.submit(say, reply, muted)

        agent.reply(transcript, on_progress=announce, on_final=finish)
        if final_audio is not None:
            final_audio.result()


def respond(transcript, codex, local, update, muted, confirm, show_reply):
    if not local.desired_backend():
        answer(transcript, codex, update, muted, confirm, show_reply)
        return
    update("Thinking")
    completed = ""
    pending = ""
    cancelled = False
    speeches = []

    def stopped():
        return cancelled or muted() or local.cancelled.is_set()

    def say(sentence):
        if not stopped():
            update("Speaking")
            speak(sentence, stopped)

    with ThreadPoolExecutor(max_workers=1) as voice:
        def receive(delta):
            nonlocal completed, pending
            completed += delta
            pending += delta
            show_reply(completed)
            sentences = re.split(r"(?<=[.!?])\s+", pending)
            *ready, pending = sentences
            for sentence in ready:
                speeches.append(voice.submit(say, sentence))

        try:
            local.reply(transcript, receive, confirm)
            if pending.strip():
                speeches.append(voice.submit(say, pending))
            for speech in speeches:
                speech.result()
            return
        except LocalHandoff as handoff:
            transcript = handoff.request
        except LocalUnavailable as error:
            print(f"Jarvis local model: {error} Using Codex.", flush=True)
        except LocalStopped as error:
            show_reply(str(error))
            update("Idle")
            return
        finally:
            cancelled = True

    answer(transcript, codex, update, muted, confirm, show_reply)


class TurnInterrupted(Exception):
    pass


def main():
    parser = argparse.ArgumentParser(description="Ask Jarvis by text or microphone and hear the reply.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("prompt", nargs="?", help="Text to send to Codex")
    mode.add_argument("--listen", action="store_true", help="Record one hands-free request")
    mode.add_argument("--wake", action="store_true", help="Wait for Jarvis and handle spoken requests")
    args = parser.parse_args()
    if args.prompt is not None and not args.prompt.strip():
        parser.error("the prompt must contain text")
    if not VOICE.is_file():
        parser.error("the Piper voice is missing. See README.md for setup.")
    STATE.mkdir(mode=0o700, exist_ok=True)
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    agent = CodexAgent(STATE / f"codex-session-markdown-{boot}")
    local = LocalAgent(STATE)

    phase = "idle"
    manual_requested = stopped = muted = False
    follow_up_requested = False
    follow_up_setting = STATE / "follow-up-mic"

    def follow_up_enabled():
        return follow_up_setting.read_text().strip() != "off"

    def toggle_recording(signum, frame):
        nonlocal manual_requested, follow_up_requested, stopped, muted
        if phase in ("idle", "follow-up"):
            manual_requested = True
            follow_up_requested = False
            stopped = phase == "follow-up"
        elif phase == "recording":
            stopped = True
        else:
            muted = True

    def record_turn(follow_up=False, automatic=False):
        nonlocal phase, manual_requested, follow_up_requested, stopped, muted
        if follow_up and manual_requested:
            return False
        manual = manual_requested
        manual_requested = stopped = muted = False
        follow_up_requested = False
        captured_at = None

        def transcribing():
            nonlocal phase, captured_at
            captured_at = monotonic()
            phase = "reply"
            update("Transcribing")

        def capture_stopped():
            return stopped or (automatic and not follow_up_enabled())

        options = {}
        try:
            phase = "follow-up" if follow_up else "recording"
            if not follow_up:
                show_reply("")
            listening = "Listening for follow-up" if follow_up else "Listening"
            settings = Settings.load(STATE)
            if settings.enabled and settings.transcription == "streaming":
                update("Preparing microphone")
                options["on_listening"] = lambda: update(listening)


                options["live_factory"] = lambda: LiveTranscript(
                    STATE / "experimental" / "asr", lambda _text: local.prepare()
                )
            else:
                update(listening)
            transcript = record_transcript(
                STATE, manual, capture_stopped, transcribing, follow_up=follow_up, **options
            )
            if transcript:
                if captured_at is not None:
                    print(f"Jarvis transcription after capture: {monotonic() - captured_at:.3f}s", flush=True)
                respond(transcript, agent, local, update, lambda: muted, confirm, show_reply)
                return True
            if not follow_up:
                print("No speech detected.", flush=True)
        except TurnInterrupted:
            print("Jarvis interrupted.", flush=True)
        finally:
            local.clear_preview()
            phase = "idle"

    def interrupt_turn(signum, frame):
        nonlocal phase, muted
        if phase in ("recording", "follow-up", "reply"):
            phase = "interrupting"
            muted = True
            raise TurnInterrupted

    def request_follow_up(signum, frame):
        nonlocal follow_up_requested
        if phase == "idle" and not manual_requested:
            follow_up_requested = True

    try:
        service_controls = args.wake and os.environ.get("JARVIS_DESKTOP_STATUS") == "1"
        if args.wake:
            follow_up_setting.touch(exist_ok=True)
            signal.signal(signal.SIGUSR1, toggle_recording)
            signal.signal(signal.SIGUSR2, interrupt_turn)
            signal.signal(signal.SIGURG, request_follow_up)
        with local, overlay(service_controls=service_controls, single_turn=not args.wake) as (update, confirm, show_reply):
            if args.wake:
                wake_loop(WakeDetector(STATE / "wake-models"),
                          lambda: record_turn(follow_up=follow_up_requested),
                          lambda: manual_requested or follow_up_requested,
                          lambda: follow_up_enabled() and record_turn(follow_up=True, automatic=True),
                          on_idle=lambda: update("Idle"))
            elif args.listen:
                record_turn()
            else:
                respond(args.prompt, agent, local, update, lambda: False, confirm, show_reply)
    except KeyboardInterrupt:
        return
    except (ImportError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Jarvis: {error}\n")


if __name__ == "__main__":
    main()
