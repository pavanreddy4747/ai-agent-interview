# Linux Hardware Q&A Assistant

CLI chatbot that answers questions about the laptop it runs on. The LLM calls typed tools; it never sees a shell.

## Run
    ollama pull qwen2.5:7b && python cli.py     # fully local, nothing leaves the machine
    python cli.py --offline                      # keyword router, no model
    python -m pytest tests

## Design
CLI -> LLM (tool calling) -> allow-listed tools -> `subprocess(shell=False, timeout=5)` -> parsers -> JSON envelope -> LLM answer

- **Safety:** tools are a fixed dict of argv lists with no arguments. Unknown names are refused. Read-only commands only.
- **Permissions:** the assistant runs unprivileged. `dmidecode` runs via `sudo -n` with an exact-match rule, e.g. `/etc/sudoers.d/hw-assistant`:
  `youruser ALL=(root) NOPASSWD: /usr/sbin/dmidecode -t 16, /usr/sbin/dmidecode -t 17`
  Without it, the tool returns `permission_denied` and the assistant says what it could not read.
- **Accuracy:** every result is `{status, source, data, hint}`. The prompt forbids guessing when status is not `ok`. RAM upgrade math (free slots, headroom) is computed in code. A post-check flags numbers not found in tool output.
- **Follow-ups:** full history is kept, plus a 30 s tool cache, so "and the GPU?" resolves from context.
- **Portability:** missing tools return `not_installed`. Disk and CPU parsing uses JSON output where available. Good next steps: `/proc` and `/sys` fallbacks, ARM and VM fixtures.
- **Privacy:** local model by default. Serial numbers, asset tags and UUIDs are stripped before parsing. If a cloud model is added, make it opt-in.

## Known limits
Firmware-reported max RAM can be wrong. Parsers are tested on fixtures, not yet across many real machines.
