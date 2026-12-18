import sys
from functools import lru_cache


@lru_cache(maxsize=1)
def recognizer(folder):
    packages = str(folder.parent / "python")
    if packages not in sys.path:
        sys.path.append(packages)
    import sherpa_onnx

    files = {part: str(next(folder.glob(f"{part}-*.onnx"))) for part in ("encoder", "decoder", "joiner")}
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(folder / "tokens.txt"), **files, num_threads=2, sample_rate=16000,
        provider="cpu", decoding_method="modified_beam_search", max_active_paths=4, enable_endpoint_detection=False,
    )


class LiveTranscript:
    def __init__(self, folder, on_partial):
        self.recognizer = recognizer(folder)
        self.stream = self.recognizer.create_stream()
        self.on_partial = on_partial
        self.partial = ""

    def decode(self):
        while self.recognizer.is_ready(self.stream):
            self.recognizer.decode_stream(self.stream)
        return self.recognizer.get_result(self.stream).strip()

    def feed(self, pcm):
        import numpy as np

        self.stream.accept_waveform(16000, np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768)
        partial = self.decode()
        if partial and partial != self.partial:
            self.partial = partial
            self.on_partial(partial)

    def finish(self):
        # Flush the recognizer's lookahead without waiting for more microphone audio.
        self.stream.accept_waveform(16000, [0.0] * 16000)
        self.stream.input_finished()
        return self.decode()
