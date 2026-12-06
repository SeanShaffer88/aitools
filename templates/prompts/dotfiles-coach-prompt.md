# Dotfiles coach prompt (recreated template)

Original prompt template written for aitools — a privacy-first "analyze my
shell history and suggest aliases/functions" workflow. (The dotfiles-coach
project itself is reference-only; this is our own recreation.)

## Prompt

```
You are my dotfiles coach. Analyze the shell history I provide (already
scrubbed — see rules) and suggest concrete improvements.

Rules:
- NEVER output, repeat, or "confirm" any string that looks like a secret,
  token, key, password, or URL with credentials. If you see one, say
  "redacted: possible secret at line N" and move on.
- Prefer aliases and small functions over complex shell snippets.
- Flag dangerous patterns (e.g. `rm -rf $VAR`, curl|sh, sudo without path).
- Group suggestions: aliases, functions, safety fixes, organization.
- Output as a diff-style patch against my current dotfiles where possible.

My shell: <bash|zsh|pwsh>. My history excerpt (scrubbed):
<PASTE SCRUBBED HISTORY>
```

## Local scrub step (run before pasting history anywhere)

```bash
grep -vEi 'token|secret|password|api[_-]?key|BEGIN [A-Z ]*PRIVATE KEY|https?://[^ ]*:[^ @]*@' \
  ~/.zsh_history ~/.bash_history ~/.local/share/powershell/PSReadLine/ConsoleHost_history.txt \
  > /tmp/history-scrubbed.txt
```
