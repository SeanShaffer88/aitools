# Local Ollama readiness check

Run `python -I ollama_ready.py` before starting a local AI job. The default checks
`qwen2.5-coder:7b` at `127.0.0.1:11434`. To select a different local model, give
its exact name and tag with `--model`. Use `--port` for another loopback port.

Read the JSON status or use the exit code: 0 means the model is listed, 1
means stop the job, and 2 means the arguments are invalid. This tool does not
start Ollama, pull models, send prompts, follow redirects, or call another
provider. A listed model is not proof of successful generation or a network
security boundary. The check assumes a trusted local service.

Run `python -I test_ollama_ready.py` for the synthetic tests. They cover a
matching record, missing and remote models, invalid responses, a closed port,
and a redirect that must not be followed.

For a read-only terminal smoke check on Windows, run
`python -I aider_smoke.py --aider PATH-TO-AIDER.EXE`. Use Aider 0.86.2 and the
local model named above. The command first checks the local service and stops
before Aider starts if the check fails. If the check passes, it asks one fixed
question about a file in a new temporary folder. It checks the answer and the
file hash. It does not inspect your project.

The smoke process uses a restricted environment and a proxy setting that
refuses normal external HTTP requests. This is not a firewall. Use the
project's own checks for private code. Do not treat this test as an audit
of Aider or Ollama network behavior.
