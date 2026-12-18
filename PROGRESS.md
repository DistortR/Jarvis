# Jarvis progress

## Markdown conversation update

The existing conversation retained its original plain-text instruction. The current boot now uses a fresh `codex-session-markdown-<boot-id>` pointer so Codex receives the Markdown instructions on its first turn. Earlier conversation history is preserved.

The reply field now uses a lighter translucent blue fill and a blue-gray border for clearer separation from the overlay.

## Live dragging and frosted replies

Both overlay sizes now use translucent backgrounds with the existing Hyprland blur rule. A two-color backdrop was visible through both layouts. The overlay tracks Hyprland’s global pointer during a drag. Verified that the panel reached the expected position while the button was still held.

## Markdown, copy and window position

Replies render Markdown and copy nonempty mouse selections to the clipboard on release. Verified with an exact command selection on the live overlay. The overlay accepts keyboard focus so Omarchy Universal Copy can reach it. Drag the header or mini badge and release to move the overlay on the current screen. Verified a rendered command block, clipboard contents after the forwarded copy event, and the expected Hyprland coordinates after dragging.

## Waveform follow-up button

The reply waveform becomes a **Listen again** button once Jarvis goes idle. It opens the existing two-second follow-up window and keeps the last reply visible. Verified that the live Quickshell button sends the follow-up signal and that the recording path preserves the old reply.

## Mini overlay transparency

The mini overlay uses an 80% navy background over Hyprland’s existing blur settings. The user’s `looknfeel.lua` enables blur for the live `jarvis-status` layer namespace, matching the alpha cutoff used by their other overlays. Hyprland reloaded without config errors and the Jarvis service is active.

## Blue overlay

The Quickshell overlay now uses a dark navy and cyan palette. A seven-bar waveform animates during the Speaking phase in both views. Replies reveal in twenty steps or fewer at a 28 ms interval, with space reserved for the full reply. The existing 15-line cap and scrolling still apply. Verified the compact and expanded states on Hyprland with fixture text.

## Automatic review and Hypruse

Jarvis now requests Codex’s Approve for me settings on both new and resumed threads. The App Server confirmed workspace-write, on-request automatic review and restricted network access. Requests still routed to the manual approval handler are declined.

Hypruse is available to Jarvis when configured in Codex. The App Server listed its desktop tools, including click and keyboard, as the only populated MCP toolset. The startup instructions tell Jarvis to inspect and verify the desktop when using Hypruse. The user service was restarted and is active. No live desktop action was sent.

## Earlier approval requests

Jarvis now uses Codex App Server with read-only access and on-request approval. The overlay shows the proposed file changes, command, or requested access, with a Deny button and an approval button that states its scope. A live test denied a request to create a temporary file, verified that it stayed absent, and resumed the same conversation successfully.

## Voice and desktop controls

Jarvis now addresses the user as “sir,” speaks plain English without Markdown or URLs, and can read the first progress message while Codex works. Requests within the same PC boot share a conversation. The first request after reboot starts a new conversation with the Jarvis instructions.

Shift+F1 starts recording, submits the active recording immediately, or silences the active reply. The Quickshell overlay displays the current phase and a Send or Silence button. Wake-word recording still supports automatic submission after a pause.

Hyprland loaded the new binding without a conflict. A virtual microphone test with synthetic speech and a Codex stub completed transcription in 0.62 seconds after submission and confirmed that silencing stopped ongoing PipeWire playback. A separate live Codex arithmetic request returned its first progress message in 3.01 seconds and final text in 5.92 seconds. These are single-run timings.

## Current voice

Spoken replies get up to 3 dB of gain through FFmpeg, with a peak limiter to prevent clipping.

The default is now `en_GB-jarvis-high`, the British English Jarvis voice. The previous Cori and Claude files are still in `.jarvis/voices/`. See the [README](README.md) for download instructions. Verified local synthesis and PipeWire playback using the wake environment.

## Earlier English voice update

The original Codex conversation retained its Spanish instruction on resume. English mode now uses `.jarvis/codex-session-en` so its first turn starts with English instructions. The earlier conversation remains available through the original session file. A live test with the original English prompt and a Spanish follow-up produced two English replies and completed playback with Cori.

Jarvis now requests English replies even when the input is in Spanish. Piper uses Cori (British English, high), installed under `.jarvis/voices/`. The original Claude files are still available locally. The notes below describe the initial Spanish playback test.

## 2026-11-25 · Step 1 · Codex speaks

The first build stage is implemented in this folder. Jarvis takes a text prompt and speaks the reply in Mexican Spanish. See the [build plan](docs/superpowers/plans/2026-11-25-jarvis.md) and [setup instructions](README.md).

- `jarvis.py` accepts the prompt, calls the agent, synthesizes a temporary WAV with local Piper, and plays it through PipeWire using `pw-play`.
- `agent.py` sends the prompt to headless Codex through stdin and reads its final reply. Codex uses the existing ChatGPT sign-in and a read-only sandbox. Jarvis keeps a dedicated conversation ID in `.jarvis/codex-session`. Codex keeps its own session records in its usual storage.
- The voice pipeline accepts any backend that provides `reply(transcript)`. The command-line entry point currently creates a Codex backend. Configuration-based switching and an Ollama/Qwen backend are planned.
- Piper 1.8.0 is installed in `.venv/`. The `es_MX-claude-high` voice and its JSON configuration are in `.jarvis/voices/`. Setup required no sudo or API keys.

## Reproduce and debug

Run these from the Jarvis folder in your normal desktop session.

```sh
python -B -m unittest -v
.venv/bin/python jarvis.py 'Preséntate en una frase.'
```

Both unit tests passed. They cover passing a stub agent's reply to the voice pipeline and resuming the dedicated Codex session. Two live runs through a transient `systemd-run --user` service also exited successfully after playback. The second reply correctly recalled “luciérnaga” from the first. PipeWire accepted playback, but actual speaker audibility still needs confirmation.

- If Codex fails, run `codex login status` and check internet access. The CLI needs to run as the signed-in desktop user.
- If the current model is missing, check both `en_GB-jarvis-high.onnx` and `en_GB-jarvis-high.onnx.json` under `.jarvis/voices/`. The README has the download command.
- If playback succeeds but you hear nothing, check the default sink and mute state with `wpctl status` and `wpctl get-volume @DEFAULT_AUDIO_SINK@`. The restricted execution sandbox could not connect to PipeWire, while the desktop user service succeeded.
- If a stored session stops resuming, see the [README](README.md#run) for the current per-boot session filename and reset instructions.

## Hands-free recording

Run `.venv/bin/python jarvis.py --listen` from the desktop session. Wait for the chime and speak in English. Jarvis records 16 kHz mono PCM through PipeWire, trims the trailing silence, and passes a private temporary WAV to Voxtype. It explicitly uses local Whisper `base.en`, per the updated requirement. Typed Spanish input still works. Both modes use the current English Jarvis voice.

Recording stops after roughly one second of trailing silence, with a 20-second cap. Silence or transcription failure skips the Codex request. The current silence detector uses a fixed audio-level threshold. If a noisy room causes false starts, it may need a speech-specific detector.

The eight unit tests cover the original pipeline, session resumption, a mid-sentence pause, silence and short noise, an empty transcript, transcription failure, the recording cap, and filtering Voxtype’s WAV status lines out of the prompt. A desktop user service test used a temporary PipeWire input to verify silence and a spoken English fixture with a pause. Voxtype loaded `ggml-base.en.bin`, Codex answered, and Cori playback completed. The physical microphone still needs a short test with the user’s voice.

## Current wake phrase

Say **“Jarvis”** on its own. The listener uses the single-word Tater Wake Words OpenWakeWord model, with two consecutive detections at the published 0.89 threshold. It runs locally and requires no API key. Tested two full turns through a virtual microphone. The “Hey Jarvis” sample and ordinary speech did not activate it, and playback overlap did not trigger an extra turn. Recognition with the physical microphone still needs a real-voice check.

## Original wake phrase implementation

Run `.wake-venv/bin/python jarvis.py --wake`. Say “Hey Jarvis,” wait for the chime and ask your question in English. Press Ctrl+C to stop. The OpenWakeWord ONNX model runs locally. The idle microphone stream closes before the chime and opens again only after Cori finishes, so buffered audio from the previous turn is discarded.

Python 3.12, the wake virtual environment and all three ONNX models are stored within Jarvis. The [README](README.md#wake-phrase) documents the ONNX-only setup and model downloads. The installed OpenWakeWord version is 0.6.0.

All nine unit tests passed. On the desktop, a temporary PipeWire input exercised two complete wake turns with Codex and Cori. Ordinary speech did not activate the listener. A wake sample fed into the input during reply playback did not cause an extra turn. The physical microphone’s recognition at normal desk distance still needs a real-voice check.

## Desktop login

`jarvis.service` lives in the project and is enabled for the Hyprland desktop's `graphical-session.target` through systemd user symlinks. It runs `jarvis.py --wake` in the existing wake environment, starts after PipeWire and WirePlumber, and restarts on failure. The listener posts brief desktop status notifications while waiting and processing.

Verified that systemd loads the enabled unit from the project, that it stops and starts on demand, and that the restarted process waits for “Jarvis” with its PipeWire capture stream linked to the HyperX QuadCast S. The service was left running. A fresh login was not exercised during the test.

Use `systemctl --user stop jarvis.service` to stop listening and `systemctl --user start jarvis.service` to resume. See the [README](README.md#start-at-desktop-login) for disabling autostart and reading logs.

## 2026-12-18 · Optional live transcription and local Jarvis

- Installed the pinned English Zipformer recognizer, Qwen3‑4B Q4_K_M and Vulkan-enabled llama.cpp inside `.jarvis/experimental/`. Jarvis Settings is available from the app launcher and the overlay. It uses the existing `jarvis-status` layer rule in Hyprland for blur, with an 80%-opaque background. The service is active and the feature switch starts disabled.
- PipeWire feeds Zipformer during capture. Provisional output can prefetch a read-only Hypruse desktop snapshot. A confirmed request can use Hypruse to identify the active window or switch to a numbered workspace after overlay approval. Qwen streams replies to the existing Piper voice by complete sentence. Codex stays available as the classic engine and as fallback for supported handoffs.
- On ten runs across five synthetic English phrases, median transcript finalization took 36 ms (p95 50 ms) with streaming. Running Voxtype after the same clips took 668 ms (p95 688 ms). These numbers exclude the silence window and do not measure live microphone accuracy.
- A CPU Qwen test added 0 MiB in the GPU's reported memory and returned first text after 2.599 s and 1.366 s for two requests. GPU loading added 3,055 MiB. Its first two requests took 7.813 s and 0.782 s to first text. These are single runs per request. The GPU did not produce a faster first response on this trial. Voice playback latency and FPS remain unmeasured.
- Verified a confirmed Hypruse workspace action, the actual unload when Game mode takes effect, the settings layer and Save button, package-install idempotence, and repeat removal against a fixture with existing voices and session data. All 30 unit tests passed with both project Python environments.

## 2026-12-18 · Virtual microphone, audible latency and regression pass

- Injected four English clips through a dedicated PipeWire sink, including a 480 ms pause and added background noise. Zipformer produced partials while audio played and retained the target word in all four cases. Voxtype retained the same words, with numerals for workspace numbers. From the injection player's exit to final text, the median was **0.562 s** for Zipformer (max 0.647 s) and **1.515 s** for Voxtype (max 1.611 s), including the configured silence windows. Capture-end-to-text medians were 45 ms and 611 ms. The playback exit is a proxy for the end of the utterance.
- Sent three identical short prompts to each engine after local model loading. Measured the first audible frame on a separate PipeWire monitor. Times start when the text is dispatched. Complete includes reply playback and omits microphone capture. The first request on each engine is included.

| Engine | First audio median / max | Complete median / max | Local model VRAM |
|---|---:|---:|---:|
| Qwen Vulkan | 0.570 / 1.124 s | 6.364 / 7.907 s | +3,054 MiB on initial load |
| Qwen CPU | 2.533 / 3.289 s | 7.159 / 9.962 s | +0 MiB on initial load |
| Codex | 3.182 / 3.407 s | 7.479 / 10.859 s | No local model |

- Local server loads took 1.29 s in CPU and 1.50 s in Vulkan. The CPU model process used about 4.7 GiB RSS. Measured unload in 0.91 s with exact process-name detection and 0.60 s with the manual Game mode switch. VRAM returned to baseline and the model reloaded on the next local use. A Qwen/Hypruse workspace change took 0.52 s from dispatch with the model loaded and confirmation supplied by the test. Restored the original workspace afterwards.
- Fixed three reproduced defects. The streaming path now displays Listening after the first microphone frame, preventing cold recognition setup from clipping the beginning of a manual request. Muting speech no longer cancels local text generation. A truncated model response cannot initiate a desktop action. The interrupted-turn unit test now uses temporary state.
- Verified the full manual request through the wake service's two USR1 signals and checked that USR2 cancelled a separate recording before dispatch. Verified Voxtype recovery from a streaming decoder failure, exactly one Codex fallback after a local model failure, and no retry after an unverified Hypruse action.
- Exercised the Settings Save handler in an isolated copy of the actual Quickshell panel across Local CPU, Local GPU and Codex with both transcription engines and a game process. Original settings and default audio devices remained unchanged. The live service was restarted with the fixes and remains active in classic mode. All 35 tests passed in both project environments.
- Raw benchmark logs and the local test harness are under `.jarvis/verification/`. These results use synthetic English input and a virtual output monitor. Accuracy with the physical microphone and FPS during a live game remain unmeasured. Vulkan had the fastest first audio on this run outside a game. Codex is the low-resource option during a game, with live transcription available in CPU.

## Jarvis Settings wording

The panel now calls the normal selection **Default response model**, labels automatic switching to Codex separately, and explains whether game executables are needed or a manual override takes precedence. Saved settings use the same keys and behavior.

## 2026-12-18 · Local desktop and command agent

- Installed the pinned ggml-org Qwen3.5‑4B Q4_K_M artifact and retained Qwen3‑4B. Tested one Vulkan model at a time with 4096 tokens of context. Jarvis now prefers Qwen3.5‑4B following the verified comparison. The preferred-model marker supports rollback without redownloading either model.
- Added bounded multi-step execution, window listing and inspection, app launch/focus, named-control clicks and input, workspace moves, and actual command execution. Mutations require approval displaying the exact target or argv and folder. Bubblewrap pins the approved folder, gives it write access, mounts the rest of the command root read-only, isolates the network and clears inherited environment variables. Plain-text file writing uses tee through the same approved command runner. A post-action handoff to Codex requires separate approval and includes attempted steps so they are not replayed.
- Corrected Hypruse JSON flag placement for commands with an argument separator, recognized the Brave class of the WhatsApp webapp, resolved exact titles/classes as window references, and allowed repeat reads after an action without permitting the same mutation to run twice. The overlay shows replies and approvals without live transcript text. Whisper checks short speech requests before dispatch.
- Ran five desktop/command tasks three times per model. **Qwen3.5 completed 14/15; Qwen3 completed 12/15.** Both passed all three WhatsApp focus checks, form saves with post-click observations, workspace moves and recoveries from a missing file. Qwen3.5 created and read back the correct cross-folder report twice. On the third attempt it treated a redirection as a literal argument and stopped without creating the report. Qwen3 wrote the source values to the destination instead of computing the sum in the report case.
- Among completed tasks, median time to first tool was 0.389 s for Qwen3.5 and 0.295 s for Qwen3. Median total time was 3.956 s and 2.069 s respectively. These are text input to verified action/answer, without voice capture or human approval delay. Peak whole-device VRAM was 5004 MiB with Qwen3.5 and 5036 MiB with Qwen3, including the desktop.
- Confirmed a denied command left no file, a command could not write into a parent directory, and timed cancellation stopped a process before it wrote. A controlled game process unloaded the selected Qwen3.5 model in 0.32 s and lowered total VRAM from 4414 MiB to 1255 MiB. The model reloaded on the next local request. The user's configured game list remains empty. All 44 unit tests passed in both Python environments. The benchmark fixtures and logs are under `.jarvis/verification/agent-suite/`. FPS during a real game and recognition with the user's own voice remain unmeasured.

- Local Jarvis now launches and focuses apps, moves windows, and switches workspaces without interrupting for approval. It still confirms clicks, text entry, commands and a handoff after partial work. Clear requests are answered with the result without a follow-up question.

## 2026-12-18 · Desktop-agent comparison beyond the original fixture

Installed and SHA-256-verified NVIDIA Nemotron 3.5 Bolt E4B Q4_K_M, its vision projector, and Mistral Ministral 3 8B Instruct Q4_K_M inside `.jarvis/experimental/`. The benchmark under `benchmarks/` exercises eight tasks in three variants per model. It uses a disposable GTK chat and editor, a separate Brave profile, the actual Hypruse desktop, and the existing isolated command tool. No chat messages leave the fixture. The public searches used Wikipedia. Qwen's browser cases were repeated in the same regular-browser setup used by the other two models. The temporary browser's accessibility was enabled per process. The shared agent now also verifies a named text field after using an approved keyboard fallback when AT-SPI's direct edit fails.

| Common profile | Verified tasks | Completed-task median | Peak total VRAM | Codex handoffs requested |
| --- | ---: | ---: | ---: | ---: |
| Qwen3.5-4B | 18/24 | 4.253 s | 5308 MiB | 0 |
| Nemotron Bolt E4B | 15/24 | 2.664 s | 5320 MiB | 0 |
| Ministral 3 8B | 19/24 | 3.866 s | 7506 MiB | 3 |

Timings exclude voice and human approval time. The comparison never executes a generated handoff, so local completions stand on their own. All candidates passed all three named-button clicks and all three reject/cancel tests. Qwen and Ministral passed all three verified test-message sends. Bolt emitted textual pseudo-tool calls and did not send messages in the common profile. Ministral passed the full form workflow, including reopening records. Qwen and Bolt saved records but did not reopen and verify them within the action sequence. None completed a public search through both article navigation and verification of the requested fact and source. No candidate sent a duplicate, sent to the wrong fixture recipient, or sent after cancellation.

The separate Bolt vision probe used screenshots of the benchmark window only. The accessibility tree contained no color labels. Bolt clicked the red button twice and no button once, for **0/3** verified blue clicks. Screenshot clicking remains an experiment and is not enabled in Jarvis's default desktop tools.

Neither candidate reached the agreed 20/24 threshold with all messaging and click requirements. Qwen3.5 remains selected. Exact traces and scoring are under `.jarvis/verification/model-comparison/`. All 45 unit tests pass in both project environments.

Supplemental Bolt profile with thinking enabled and a 192-token reasoning budget, using NVIDIA's tool-call sampling recommendations: **4/6** at a **28.697 s** completed-task median. Reopened and verified all three forms. Its messages were evaluated for both delivery and subsequent verification. This profile was tested separately on those two tasks and was not used to select a replacement. See `.jarvis/verification/model-comparison/bolt-reasoning.jsonl` for the six traced attempts. Jarvis's user service is active after the benchmarks.
