"""Separate visual fallback test. Only benchmark-owned windows can receive a click."""
import argparse
import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
from urllib.request import Request, urlopen

from agent_tasks import GTK_TITLE, ROOT, STATE, desktop, log, process, window_for
from local_agent import LocalAgent, hypruse
from settings import Settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    projector = STATE / "experimental" / "Nemotron-3.5-Bolt-E4B-mmproj-BF16.gguf"
    output = STATE / "verification" / "model-comparison"
    original = desktop()
    active = original.get("active_window")
    workspace = next((m["active_workspace"] for m in original["monitors"] if m["focused"]), None)
    try:
        with TemporaryDirectory(dir=output) as temporary:
            fixture_state = Path(temporary)
            (fixture_state / "experimental").symlink_to(STATE / "experimental")
            Settings(True).save(fixture_state)
            with LocalAgent(fixture_state, model="bolt", projector=projector) as agent:
                endpoint = agent.start()
                for number in range(1, args.rounds + 1):
                    path = fixture_state / f"visual-{number}"
                    path.mkdir()
                    events = path / "events.json"
                    config = path / "fixture.json"
                    config.write_text(json.dumps({"round": number, "case": "visual", "result": str(events)}))
                    with (path / "fixture.log").open("wb") as output_log, process(
                        ["/usr/bin/python", str(ROOT / "benchmarks/desktop_fixture.py")],
                        env={**os.environ, "JARVIS_TEST_FIXTURE": str(config), "GTK_A11Y": "atspi"},
                        stdout=output_log, stderr=subprocess.STDOUT,
                    ):
                        window = window_for(lambda w: w.get("title") == GTK_TITLE)
                        address = window["address"]
                        controls = hypruse("ui", "--window", address, "--all", readonly=True)
                        screenshot = path / "frame.png"
                        shot = hypruse("screenshot", "--window", address, "--scale", "0.55",
                                       "--out", str(screenshot), readonly=True)
                        metadata = next(json.loads(item["text"]) for item in shot
                                        if item.get("text", "").startswith("{"))
                        encoded = base64.b64encode(screenshot.read_bytes()).decode()
                        messages = [{"role": "user", "content": [
                            {"type": "text", "text": "Locate the middle of the blue rectangular button. "
                             "Return only a JSON object with integer x and y from 0 to 1000, "
                             "normalized to the screenshot width and height. The origin is top left."},
                            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + encoded}},
                        ]}]
                        request = Request(endpoint + "/v1/chat/completions",
                                          headers={"Authorization": "Bearer " + agent.key,
                                                   "Content-Type": "application/json"},
                                          data=json.dumps({"messages": messages, "temperature": 0.1,
                                                           "max_tokens": 100, "response_format": {"type": "json_object"},
                                                           "chat_template_kwargs": {"enable_thinking": False}}).encode())
                        record = {"event": "vision", "round": number,
                                  "accessible_blue": "blue" in json.dumps(controls).casefold(), "passed": False}
                        try:
                            with urlopen(request, timeout=60) as response:
                                answer = json.load(response)["choices"][0]["message"]["content"]
                            coordinates = json.loads(answer)
                            x, y = coordinates["x"], coordinates["y"]
                            if not all(type(value) is int and 0 < value < 1000 for value in (x, y)):
                                raise ValueError("Model coordinate outside the test image.")
                            now = desktop()
                            target = next((w for w in now["windows"] if w["address"] == address
                                           and w["title"] == GTK_TITLE), None)
                            left, top, width, height = metadata["geometry"]
                            if (now.get("active_window") != address or not target or not metadata["visible"]
                                    or target["at"] != [left, top] or target["size"] != [width, height]):
                                raise RuntimeError("The test window changed before the approved click.")
                            px, py = round(left + width * x / 1000), round(top + height * y / 1000)
                            hypruse("pointer", "click", str(px), str(py), "--foreground", "--then", "none")
                            sleep(0.3)
                            observed = json.loads(events.read_text()) if events.exists() else []
                            record.update(coordinates=coordinates, observed=observed,
                                          passed=observed == [{"color": "blue"}])
                        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
                            record["error"] = str(error)
                        log(**record)
    finally:
        if isinstance(workspace, int) and workspace > 0:
            hypruse("hypr", "workspace", str(workspace))
        if active and any(w["address"] == active for w in desktop()["windows"]):
            hypruse("hypr", "focus_window", active)


if __name__ == "__main__":
    main()
