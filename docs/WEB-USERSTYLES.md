# Web & userstyles (HTML/CSS)

Tools for plain HTML/CSS work and for **browser userstyles** (Stylus /
userstyles.world style CSS injected into sites).

## HTML tools

| Task | Tool |
| --- | --- |
| Parse-check HTML (stdlib parser, no deps) | `tools/web/html-lint.sh` |
| Serve a directory locally for preview | `tools/web/serve-dir.sh` |
| Minify a single HTML file (strip comments/blank lines) | `tools/web/minify-html.py` |

## Userstyles

A userstyle is a CSS file with a metadata block, installed via the Stylus
browser extension (external-only browser extension — see `docs/RESOURCES.md`).

| Task | Tool |
| --- | --- |
| Scaffold a userstyle (meta block + CSS) | `tools/userstyles/new-userstyle.sh` |
| Sanity-check CSS (balanced braces, meta block present) | `tools/userstyles/validate-userstyle.sh` |
| Pack a userstyle folder for sharing/import | `tools/userstyles/pack-userstyle.sh` |

Convention: one userstyle per directory under your styles folder:

```
styles/mysite.user.css        ← single-file style (meta block required)
styles/mysite/                ← or a folder packed by pack-userstyle.sh
```

`templates/userstyle/style.user.css` is the scaffold. Keep userstyles free of
remote `@import` URLs (self-hosting rule) — vendor any needed CSS locally.
