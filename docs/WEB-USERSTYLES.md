# Web and userstyles

## Web starters and APIs

`templates/web/` includes static HTML/CSS/JS, Vite + TypeScript + Tailwind,
Express + TypeScript API, and FastAPI starters. Scaffold with
`tools/web/new-web-starter.(ps1|sh)`. Express and FastAPI have Dockerfiles;
`templates/web/docker/docker-compose.yml` includes both APIs, Postgres, and
Redis on `linux/amd64`. Copy the stack with `tools/web/new-docker-compose.*`.

Run `tools/web/html-lint.sh`, `serve-dir.sh`, or `minify-html.py` for the small
static-web utilities. API images run as non-root and expose health checks.

## Stylus UserCSS

`templates/userstyle/` contains dark-minimal and compact-dashboard examples.
`tools/userstyles/userstyle-validate.(ps1|sh)` checks metadata and brace
balance; older `validate-userstyle.sh` remains available. See the manifest for
current flags and `docs/SECURITY.md` before adding external resources.
