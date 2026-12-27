import random
import struct

import pytest

from jarvis import speech_text
from recording import FRAME_SAMPLES, capture_utterance
from settings import STATE
from wake import WAKE_FRAME_BYTES, WAKE_MODEL, WakeDetector


def noise(samples, level):
    rng = random.Random(0)
    return struct.pack(f"<{samples}h", *(rng.randint(-level, level) for _ in range(samples)))


@pytest.mark.parametrize("level", [100, 5000], ids=["quiet", "loud"])
def test_wake_frame(benchmark, level):
    # Runs 12.5 times per second for as long as Jarvis is listening.
    models = STATE / "wake-models"
    if not (models / f"{WAKE_MODEL}.onnx").is_file():
        pytest.skip("Wake models are not installed.")
    detector = WakeDetector(models)
    frame = noise(WAKE_FRAME_BYTES // 2, level)
    assert not benchmark(detector.detect, frame)


def test_capture_utterance(benchmark):
    quiet, loud = noise(FRAME_SAMPLES, 50), noise(FRAME_SAMPLES, 5000)
    frames = [quiet] * 10 + [loud] * 100 + [quiet] * 34
    assert benchmark(lambda: capture_utterance(iter(frames))) == quiet * 5 + loud * 100


def test_speech_text(benchmark):
    reply = "## Result\n- **Done**: see [the docs](https://example.com/a) .\n```py\nprint(1)\n```\n" * 20
    assert benchmark(speech_text, reply) == " ".join(["Result Done: see the docs."] * 20)
