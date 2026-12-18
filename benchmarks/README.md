# Jarvis model comparison

Run from the Jarvis checkout with its Vulkan llama-server, desktop session and Hypruse available. Free the GPU from any other llama-server before testing. The benchmark restores the starting workspace and focus. It makes local, disposable GTK windows and uses a temporary Brave profile. Its fake chat writes deliveries to a fixture file. It never sends to external accounts.

Put the following verified GGUFs in `.jarvis/experimental/`:

| Candidate | Repository | Q4_K_M SHA-256 |
|---|---|---|
| Qwen3.5-4B | ggml-org/Qwen3.5-4B-GGUF | 217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14 |
| Nemotron Bolt E4B | nvidia/NVIDIA-Nemotron-3.5-Bolt-E4B-4GB | 813360d24b7a366bd376f6ad479d4064d33c00568a9ca69eee514832f31f6514 |
| Ministral 3 8B | mistralai/Ministral-3-8B-Instruct-2512-GGUF | 33e7a72cf5e6e2cfc2f2847075acc013d68bba023e35310cef86b5cf8fdca761 |

Run `.wake-venv/bin/python -B benchmarks/agent_tasks.py qwen3.5 bolt ministral` and capture stdout as JSONL. Use `--rounds 1` or `--cases` for a smoke test. The cases are `open click form message search cross recovery cancel`. Actions are compared with the actual window or fixture state. Search verifies the visited Wikipedia article and checks the reported birth year and link. A delegation or incomplete verified outcome does not pass.

The visual probe is separate from scoring and needs NVIDIA's `Nemotron-3.5-Bolt-E4B-mmproj-BF16.gguf` in the same directory. Run `.wake-venv/bin/python -B benchmarks/vision_probe.py`. It captures only the benchmark's GTK window and verifies which unlabeled color button was actually clicked.
