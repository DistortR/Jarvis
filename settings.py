import argparse
import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".jarvis"
SERVICE = "jarvis.service"


MODEL_FILES = {
    "qwen3": "Qwen3-4B-Q4_K_M.gguf",
    "qwen3.5": "Qwen3.5-4B-Q4_K_M.gguf",
    "bolt": "Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf",
    "ministral": "Ministral-3-8B-Instruct-2512-Q4_K_M.gguf",
}



MODEL_LABELS = {
    "qwen3": "Qwen3-4B",
    "qwen3.5": "Qwen3.5-4B",
    "bolt": "Nemotron Bolt E4B",
    "ministral": "Ministral 3 8B Instruct",
}


def selected_model(folder):
    try:
        name = (folder / "preferred-model").read_text().strip()
    except OSError:
        return "qwen3"
    return name if name in MODEL_FILES and (folder / MODEL_FILES[name]).is_file() else "qwen3"


@dataclass(frozen=True)
class Settings:
    enabled: bool = False
    transcription: str = "streaming"
    backend: str = "local-gpu"
    game_processes: tuple = ()

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict):
            raise ValueError("Expected a settings object.")
        data = dict(data)
        data.pop("gaming", None)
        settings = cls(**data)
        if type(settings.enabled) is not bool:
            raise ValueError("Invalid switch values.")
        if settings.transcription not in ("streaming", "voxtype"):
            raise ValueError("Unknown transcription engine.")
        if settings.backend not in ("codex", "local-cpu", "local-gpu"):
            raise ValueError("Unknown response engine.")
        names = settings.game_processes
        if not isinstance(names, (list, tuple)) or any(
            not isinstance(name, str) or not name.strip() or "/" in name or "\x00" in name for name in names
        ):
            raise ValueError("Enter executable names without paths.")
        return cls(settings.enabled, settings.transcription, settings.backend,
                   tuple(dict.fromkeys(name.strip() for name in names)))

    @classmethod
    def load(cls, state):
        try:
            return cls.parse(json.loads((state / "settings.json").read_text()))
        except (OSError, TypeError, ValueError):
            return cls()

    def save(self, state):
        state.mkdir(mode=0o700, exist_ok=True)
        with TemporaryDirectory(dir=state) as folder:
            pending = Path(folder) / "settings.json"
            pending.write_text(json.dumps(asdict(self), indent=2) + "\n")
            pending.chmod(0o600)
            pending.replace(state / "settings.json")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("show", "save", "disable", "listen-on", "listen-off"))
    parser.add_argument("data", nargs="?")
    args = parser.parse_args()

    settings = Settings.load(STATE)
    if args.command in ("listen-on", "listen-off"):
        try:
            if args.command == "listen-on":
                actions = [("enable", "--now", str(ROOT / SERVICE))]
            else:
                actions = [("stop", SERVICE), ("disable", SERVICE)]
            for action in actions:
                subprocess.run(["systemctl", "--user", *action], check=True, stdout=subprocess.DEVNULL)
        except (OSError, subprocess.CalledProcessError) as error:
            parser.exit(1, f"Could not change wake-word listening: {error}\n")
    elif args.command in ("save", "disable"):
        try:
            settings = Settings.parse(json.loads(args.data)) if args.command == "save" else Settings(
                False, settings.transcription, settings.backend, settings.game_processes
            )
            settings.save(STATE)
        except (OSError, TypeError, ValueError) as error:
            parser.exit(1, f"{error}\n")

    if args.command == "disable":
        return
    folder = STATE / "experimental"
    name = selected_model(folder)
    listening = subprocess.run(
        ["systemctl", "--user", "is-active", SERVICE], capture_output=True, text=True
    )
    if listening.returncode not in (0, 3, 4) or not listening.stdout.strip():
        parser.exit(1, listening.stderr or "Could not check wake-word listening.\n")
    print(json.dumps({"settings": asdict(settings),
                      "listening": listening.stdout.strip() == "active",
                      "model": MODEL_LABELS[name],
                      "streaming": (folder / "asr" / "tokens.txt").is_file(),
                      "local": (folder / "bin" / "llama-server").is_file()
                      and (folder / MODEL_FILES[name]).is_file(),
                      "gpu": (folder / "gpu").is_file()}))


if __name__ == "__main__":
    main()
