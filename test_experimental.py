import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from local_agent import LocalAgent, LocalStopped, LocalUnavailable, game_running
from recording import FRAME_BYTES, capture_recording
from settings import Settings


class ExperimentalTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.state = Path(self.folder.name)

    def test_defaults_to_classic_when_settings_are_missing_or_invalid(self):
        self.assertFalse(Settings.load(self.state).enabled)
        (self.state / "settings.json").write_text('{"enabled": true, "backend": "invalid"}')
        self.assertFalse(Settings.load(self.state).enabled)
        selected = Settings(True, "streaming", "local-cpu", ("game",))
        selected.save(self.state)
        self.assertEqual(Settings.load(self.state), selected)
        self.assertEqual((self.state / "settings.json").stat().st_mode & 0o777, 0o600)

    def test_streaming_callback_runs_before_capture_completes(self):
        fragments = []
        fragment = b"\x00" * FRAME_BYTES

        def frames():
            yield fragment
            self.assertEqual(fragments, [fragment])
            yield fragment

        self.assertEqual(capture_recording(frames(), True, fragments.append), fragment * 2)
        self.assertEqual(fragments, [fragment, fragment])

    def test_configured_game_selects_codex(self):
        Settings(True, game_processes=("game",)).save(self.state)
        with LocalAgent(self.state) as agent, patch("local_agent.game_running", return_value=True) as running:
            self.assertIsNone(agent.desired_backend())
            running.assert_called_once_with(("game",))

    def test_process_match_is_exact(self):
        proc = self.state / "123"
        proc.mkdir()
        (proc / "comm").write_text("Game.exe\n")
        (proc / "exe").symlink_to("/opt/Game.exe")
        with patch("local_agent.Path", return_value=self.state):
            self.assertTrue(game_running(("Game.exe",)))
            self.assertFalse(game_running(("Game",)))

    def test_workspace_cannot_run_after_cancellation(self):
        call = {"name": "switch_workspace", "arguments": '{"number":3}'}
        with LocalAgent(self.state) as agent, patch("local_agent.hypruse") as desktop:
            with self.assertRaises(LocalStopped):
                agent.run_tool(call, Mock(return_value=True), lambda: True)
            desktop.assert_not_called()

    def test_workspace_checks_result_and_does_not_delegate_unknown_outcome(self):
        call = {"name": "switch_workspace", "arguments": '{"number":3}'}
        confirm = Mock(return_value=True)
        Settings(True).save(self.state)
        with LocalAgent(self.state) as agent, patch("local_agent.hypruse") as desktop:
            desktop.side_effect = [{}, {"monitors": [{"focused": True, "active_workspace": 3}]}]
            self.assertEqual(agent.run_tool(call, confirm, lambda: False), "Workspace 3 is active, sir.")
            self.assertEqual(desktop.call_count, 2)
            confirm.assert_not_called()
            desktop.side_effect = RuntimeError("timeout")
            self.assertIn("could not verify", agent.run_tool(call, confirm, lambda: False))

    def test_unvalidated_desktop_arguments_cannot_execute(self):
        with LocalAgent(self.state) as agent, patch("local_agent.hypruse") as desktop:
            with self.assertRaises(LocalUnavailable):
                agent.run_tool({"name": "switch_workspace", "arguments": '{"number":"3; exit"}'},
                               Mock(return_value=True), lambda: False)
            desktop.assert_not_called()

    def test_active_window_resolves_hypruse_address(self):
        snapshot = {"active_window": "0x123", "windows": [{"address": "0x123", "title": "Settings"}]}
        with LocalAgent(self.state) as agent, patch("local_agent.hypruse", return_value=snapshot):
            self.assertEqual(
                agent.run_tool({"name": "active_window", "arguments": "{}"}, None, lambda: False),
                "The active window is Settings, sir.",
            )

    def test_local_silence_does_not_cancel_generation(self):
        from jarvis import respond

        def reply(_prompt, display, _confirm, should_stop=lambda: False):
            self.assertFalse(should_stop())
            display("Hello, sir.")

        with LocalAgent(self.state) as local, patch.object(local, "reply", side_effect=reply), \
                patch.object(local, "desired_backend", return_value="local-cpu"), patch("jarvis.speak") as speak:
            display = Mock()
            respond("Hello", Mock(), local, Mock(), lambda: True, None, display)
            display.assert_called_once_with("Hello, sir.")
            speak.assert_not_called()

    def test_incomplete_local_stream_cannot_trigger_a_workspace_action(self):
        from contextlib import nullcontext
        import json

        delta = {"choices": [{"delta": {"tool_calls": [{
            "index": 0, "function": {"name": "switch_workspace", "arguments": '{"number":3}'}
        }]}}]}
        truncated = [b"data: " + json.dumps(delta).encode() + b"\n"]
        with LocalAgent(self.state) as local, patch.object(local, "start", return_value="http://localhost"), \
                patch("local_agent.urlopen", return_value=nullcontext(truncated)), \
                patch.object(local, "run_tool") as execute:
            local.key = "fixture"
            with self.assertRaises(LocalStopped):
                local.reply("Switch to workspace 3.", Mock(), Mock(), lambda: False)
            execute.assert_not_called()

    def test_partial_audio_is_recovered_when_live_decoder_fails(self):
        from contextlib import nullcontext
        from subprocess import CompletedProcess
        from recording import record_transcript

        frame = b"\x01\x00" * (FRAME_BYTES // 2)
        recognizer = Mock()
        recognizer.feed.side_effect = RuntimeError("decoder failed")

        def recover(command, **_):
            import wave

            with wave.open(command[-1], "rb") as wav:
                self.assertEqual(wav.readframes(wav.getnframes()), frame * 3)
            return CompletedProcess(command, 0, "recovered text")

        with patch("recording.open_microphone", return_value=nullcontext(Mock())), \
                patch("recording.microphone_frames", return_value=iter([frame] * 3)), \
                patch("recording.subprocess.run", side_effect=recover):
            self.assertEqual(record_transcript(self.state, manual=True, live_factory=lambda: recognizer),
                             "recovered text")
        recognizer.finish.assert_not_called()

    def test_local_failure_hands_request_to_codex_once(self):
        from jarvis import respond

        with LocalAgent(self.state) as local, patch.object(local, "desired_backend", return_value="local-cpu"), \
                patch.object(local, "reply", side_effect=LocalUnavailable("server down")), \
                patch("jarvis.answer") as fallback:
            codex = Mock()
            respond("Hello", codex, local, Mock(), lambda: False, None, Mock())
            fallback.assert_called_once()
            self.assertEqual(fallback.call_args.args[:2], ("Hello", codex))

    def test_streaming_marks_ready_after_first_frame_and_keeps_that_frame(self):
        from contextlib import nullcontext
        from recording import record_transcript

        frame = b"\x01\x00" * (FRAME_BYTES // 2)
        ready = Mock()
        recognizer = Mock()
        recognizer.finish.return_value = "all the audio"

        def frames():
            ready.assert_not_called()
            yield frame
            ready.assert_called_once()

        with patch("recording.open_microphone", return_value=nullcontext(Mock())), \
                patch("recording.microphone_frames", return_value=frames()), \
                patch("recording.subprocess.run", side_effect=FileNotFoundError):
            self.assertEqual(record_transcript(self.state, manual=True, live_factory=lambda: recognizer,
                                               on_listening=ready), "all the audio")
        recognizer.feed.assert_called_once_with(frame)

    def test_short_transcript_checks_whisper_before_dispatch(self):
        from contextlib import nullcontext
        from subprocess import CompletedProcess
        from recording import record_transcript

        recognizer = Mock()
        recognizer.finish.return_value = "OPEN WHAT'S THAT"
        with patch("recording.open_microphone", return_value=nullcontext(Mock())), \
                patch("recording.microphone_frames", return_value=iter([b"\0" * FRAME_BYTES])), \
                patch("recording.subprocess.run", return_value=CompletedProcess([], 0, "Open WhatsApp.")):
            self.assertEqual(record_transcript(self.state, manual=True, live_factory=lambda: recognizer),
                             "Open WhatsApp.")

    def test_tool_result_is_available_to_second_step_without_replaying_actions(self):
        from local_agent import installed_application

        applications = self.state / "applications"
        applications.mkdir()
        (applications / "WhatsApp.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=WhatsApp\nStartupWMClass=whatsapp\n"
        )
        with patch.dict("os.environ", {"XDG_DATA_HOME": str(self.state)}):
            self.assertEqual(installed_application("WhatsApp")[0].name, "WhatsApp.desktop")
            self.assertIsNone(installed_application("WhatsApp; pwd"))
        calls = {0: {"name": "open_app", "arguments": '{"name":"WhatsApp"}'}}
        confirm = Mock(return_value=True)
        with LocalAgent(self.state) as agent, patch.object(agent, "start", return_value="http://localhost"), \
                patch.object(agent, "model_step", side_effect=[([], calls), (["WhatsApp is open."], {})]) as model, \
                patch.object(agent, "run_tool", return_value="WhatsApp is open, sir.") as tool:
            result = agent.reply("Open WhatsApp.", Mock(), confirm)
            self.assertEqual(result, "WhatsApp is open.")
            tool.assert_called_once()
            messages = model.call_args.args[1]
            self.assertEqual(messages[-1]["content"], "WhatsApp is open, sir.")

    def test_following_handoff_does_not_repeat_an_app_launch(self):
        open_app = {"name": "open_app", "arguments": '{"name":"WhatsApp"}'}
        delegate = {"name": "delegate", "arguments": "{}"}
        with LocalAgent(self.state) as agent, patch.object(agent, "start", return_value="http://localhost"), \
                patch.object(agent, "model_step", side_effect=[([], {0: open_app}), ([], {0: delegate})]), \
                patch.object(agent, "run_tool", side_effect=["WhatsApp is open, sir.", LocalUnavailable()]):
            output = Mock()
            agent.reply("Open WhatsApp and continue.", output, Mock(return_value=False))
            self.assertIn("WhatsApp is open", output.call_args.args[0])
            self.assertIn("I stopped", output.call_args.args[0])

    def test_continue_with_codex_carries_completed_steps(self):
        from local_agent import LocalHandoff

        launch = {"name": "open_app", "arguments": '{"name":"WhatsApp"}'}
        delegate = {"name": "delegate", "arguments": "{}"}
        with LocalAgent(self.state) as agent, patch.object(agent, "start", return_value="http://localhost"), \
                patch.object(agent, "model_step", side_effect=[([], {0: launch}), ([], {0: delegate})]), \
                patch.object(agent, "run_tool", return_value="WhatsApp is open, sir.") as tool:
            with self.assertRaises(LocalHandoff) as result:
                agent.reply("Open WhatsApp and continue.", Mock(), Mock(return_value=True))
            tool.assert_called_once()
            self.assertIn("Do not repeat these actions", result.exception.request)

    def test_command_requires_approval_and_rejects_escaped_directory(self):
        from command_tool import run_command

        confirm = Mock(return_value=False)
        with patch("command_tool.Path.home", return_value=self.state), patch("command_tool.subprocess.Popen") as start:
            self.assertIn("declined", run_command(["touch", "sentinel"], str(self.state), confirm, lambda: False))
            with self.assertRaises(ValueError):
                run_command(["pwd"], str(self.state.parent), confirm, lambda: False)
            (self.state / "escape").symlink_to(self.state.parent)
            with self.assertRaises(ValueError):
                run_command(["pwd"], str(self.state / "escape"), confirm, lambda: False)
            start.assert_not_called()
        confirm.assert_called_once()
        self.assertIn('"sentinel"', confirm.call_args.args[1])

    def test_window_action_does_not_run_without_approval(self):
        with LocalAgent(self.state) as agent, patch("local_agent.hypruse") as desktop:
            desktop.return_value = {"windows": [{"address": "0x123", "title": "Fixture"}]}
            self.assertIn("declined", agent.run_tool(
                {"name": "click_control", "arguments": '{"window":"0x123","control":"Save"}'},
                Mock(return_value=False), lambda: False,
            ))
            desktop.assert_called_once_with("desktop", readonly=True)

    def test_browser_web_app_resolves_the_same_app_in_brave(self):
        application = (self.state / "WhatsApp.desktop", "WhatsApp", "chrome-web.whatsapp.com__-Default")
        snapshot = {"active_window": "0x123", "windows": [
            {"address": "0x123", "class": "brave-web.whatsapp.com__-Default"},
        ]}
        Settings(True).save(self.state)
        confirm = Mock(return_value=True)
        with LocalAgent(self.state) as agent, patch("local_agent.installed_application", return_value=application), \
                patch("local_agent.hypruse", return_value=snapshot) as desktop:
            result = agent.run_tool({"name": "open_app", "arguments": '{"name":"WhatsApp"}'},
                                    confirm, lambda: False)
            self.assertEqual(result, "WhatsApp is active, sir.")
            confirm.assert_not_called()
            self.assertTrue(all(call.args == ("desktop",) for call in desktop.call_args_list))

    def test_hypruse_json_flag_stays_before_cli_separator(self):
        from subprocess import CompletedProcess
        from local_agent import hypruse

        result = CompletedProcess([], 0, '{"ok":true,"result":"clicked"}')
        with patch("local_agent.subprocess.run", return_value=result) as run:
            self.assertEqual(hypruse("click_ui", "--window", "0x123", "--", "Save"), "clicked")
            self.assertEqual(run.call_args.args[0], [
                "hypruse", "click_ui", "--window", "0x123", "--json", "--", "Save"
            ])

    def test_reinspection_after_an_action_is_allowed(self):
        read = {0: {"name": "inspect_window", "arguments": '{"window":"Fixture"}'}}
        action = {0: {"name": "click_control", "arguments": '{"window":"Fixture","control":"Save"}'}}
        with LocalAgent(self.state) as agent, patch.object(agent, "start", return_value="http://local"), \
                patch.object(agent, "model_step", side_effect=[
                    ([], read), ([], action), ([], read), (["Verified the saved note."], {})
                ]), patch.object(agent, "run_tool", side_effect=["Before", "Clicked Save", "After"]) as tool:
            result = agent.reply("Save and verify.", Mock(), Mock(return_value=True))
            self.assertEqual(result, "Verified the saved note.")
            self.assertEqual(tool.call_count, 3)

    def test_keyboard_fallback_refuses_a_field_in_an_inactive_window(self):
        controls = [{"name": "Query", "role": "entry", "value": "", "x": 32, "y": 42}]
        with LocalAgent(self.state) as agent, patch("local_agent.hypruse", side_effect=[
            controls, {"active_window": "0x456"},
        ]) as desktop:
            self.assertIn("could not verify", agent.set_field_by_keyboard("0x123", "Query", "sample", lambda: False))
            self.assertEqual([call.args[0] for call in desktop.call_args_list], ["ui", "desktop"])
