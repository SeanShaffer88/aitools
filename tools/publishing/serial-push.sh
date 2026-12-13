#!/usr/bin/env bash
# serial-push.sh — serial, batched GitHub push with stop-on-first-429.
#
# Mechanism for the 429 discipline rule (AGENTS.md, 2026-12-01): pushes go
# out one chunk at a time, never in parallel, and the run ABORTS on the
# first 429 / rate-limit signal instead of hammering the API.
#
# Why chunked batches, not one file at a time: the weekly safeguard audit
# (2026-12-06) proposed one-file-at-a-time, but every push-files call
# carries its own write approval, so per-file pushes would multiply
# approval cards — the thing SEAN called "seriously annoying" (2026-11-13).
# Chunks keep the batching rule (greedy-pack under the transport cap) while
# staying strictly serial with a hard stop on 429. Adaptation recorded
# 2026-12-07.
#
# Usage:
#   serial-push.sh --owner OWNER --repo REPO --branch BRANCH \
#       --message "commit message" --source-dir DIR --paths-file FILE \
#       [--max-bytes N] [--dry-run]
#
#   --paths-file: NUL-delimited repo-relative paths, same format
#       `github push-files` expects. Paths must exist under --source-dir.
#   --max-bytes: max payload bytes per chunk (default 3000000; the
#       connector transport cap is roughly 4-5 MB per push).
#   --dry-run: print the chunk plan and push nothing.
#
# Exit codes: 0 = all chunks pushed; 1 = usage/validation error;
#   2 = a chunk failed (non-429); 3 = STOPPED on a 429 / rate limit —
#   remaining chunks were NOT pushed, retry later.
#
# Testing without touching GitHub: set SERIAL_PUSH_GITHUB_BIN to a stub
# executable with the same CLI as `github` (push-files subcommand).
# A stub that prints a 429 on the second chunk verifies the stop.
set -u

GITHUB_BIN="${SERIAL_PUSH_GITHUB_BIN:-/opt/hatch/bin/github}"
MAX_BYTES=3000000
DRY_RUN=0
OWNER=""; REPO=""; BRANCH=""; MESSAGE=""; SOURCE_DIR=""; PATHS_FILE=""

usage() {
    echo "usage: serial-push.sh --owner O --repo R --branch B --message M --source-dir DIR --paths-file FILE [--max-bytes N] [--dry-run]" >&2
    exit 1
}

while [ $# -gt 0 ]; do
    case "$1" in
        --owner) OWNER="$2"; shift 2 ;;
        --repo) REPO="$2"; shift 2 ;;
        --branch) BRANCH="$2"; shift 2 ;;
        --message) MESSAGE="$2"; shift 2 ;;
        --source-dir) SOURCE_DIR="$2"; shift 2 ;;
        --paths-file) PATHS_FILE="$2"; shift 2 ;;
        --max-bytes) MAX_BYTES="$2"; shift 2 ;;
        --dry-run) DRY_RUN=1; shift ;;
        -h|--help) usage ;;
        *) echo "serial-push: unknown argument: $1" >&2; usage ;;
    esac
done

[ -n "$OWNER" ] && [ -n "$REPO" ] && [ -n "$BRANCH" ] && [ -n "$MESSAGE" ] \
    && [ -n "$SOURCE_DIR" ] && [ -n "$PATHS_FILE" ] || usage
[ -d "$SOURCE_DIR" ] || { echo "serial-push: no such source dir: $SOURCE_DIR" >&2; exit 1; }
[ -f "$PATHS_FILE" ] || { echo "serial-push: no such paths file: $PATHS_FILE" >&2; exit 1; }
case "$MAX_BYTES" in ''|*[!0-9]*) echo "serial-push: --max-bytes must be a number" >&2; exit 1 ;; esac
[ "$MAX_BYTES" -gt 0 ] || { echo "serial-push: --max-bytes must be > 0" >&2; exit 1; }

TMPDIR_WORK="$(mktemp -d)" || exit 1
trap 'rm -rf "$TMPDIR_WORK"' EXIT

# Read the NUL-delimited path list, validate each entry, and record sizes.
# Paths must be repo-relative, must stay under the source dir, must be files.
mapfile -d '' -t PATHS < "$PATHS_FILE"
[ "${#PATHS[@]}" -gt 0 ] || { echo "serial-push: paths file is empty" >&2; exit 1; }

SIZES_FILE="$TMPDIR_WORK/sizes"
: > "$SIZES_FILE"
for p in "${PATHS[@]}"; do
    case "$p" in
        ""|/*|../*|*/../*|*/..) echo "serial-push: rejected unsafe path: $p" >&2; exit 1 ;;
    esac
    full="$SOURCE_DIR/$p"
    [ -f "$full" ] || { echo "serial-push: not a file under source dir: $p" >&2; exit 1; }
    sz="$(stat -c %s -- "$full")"
    printf '%s\t%s\n' "$sz" "$p" >> "$SIZES_FILE"
done

# Split into chunks by byte size (greedy-pack, same shape as the batching
# rule). A single file larger than the cap still goes out alone in its own
# chunk, with a warning — a file cannot be split across pushes.
CHUNKS_DIR="$TMPDIR_WORK/chunks"
mkdir -p "$CHUNKS_DIR"
CHUNK_BYTES_FILE="$TMPDIR_WORK/chunk-bytes"
: > "$CHUNK_BYTES_FILE"
chunk=0; chunk_bytes=0; chunk_files=0
: > "$CHUNKS_DIR/chunk-0"
while IFS="$(printf '\t')" read -r sz p; do
    if [ "$chunk_files" -gt 0 ] && [ $((chunk_bytes + sz)) -gt "$MAX_BYTES" ]; then
        printf '%s\n' "$chunk_bytes" >> "$CHUNK_BYTES_FILE"
        chunk=$((chunk + 1)); chunk_bytes=0; chunk_files=0
        : > "$CHUNKS_DIR/chunk-$chunk"
    fi
    printf '%s\0' "$p" >> "$CHUNKS_DIR/chunk-$chunk"
    chunk_bytes=$((chunk_bytes + sz)); chunk_files=$((chunk_files + 1))
done < "$SIZES_FILE"
printf '%s\n' "$chunk_bytes" >> "$CHUNK_BYTES_FILE"
TOTAL_CHUNKS=$((chunk + 1))

i=0
while read -r cb; do
    if [ "$cb" -gt "$MAX_BYTES" ]; then
        echo "serial-push: warning: chunk $((i + 1)) is $cb bytes (over --max-bytes $MAX_BYTES) — one file alone exceeds the cap, pushing it whole" >&2
    fi
    i=$((i + 1))
done < "$CHUNK_BYTES_FILE"

echo "serial-push: $REPO@$BRANCH — ${#PATHS[@]} files in $TOTAL_CHUNKS chunk(s), cap $MAX_BYTES bytes/chunk"
if [ "$DRY_RUN" -eq 1 ]; then
    c=0
    for c in $(seq 0 "$chunk"); do
        n="$(tr -cd '\0' < "$CHUNKS_DIR/chunk-$c" | wc -c)"
        cb="$(sed -n "$((c + 1))p" "$CHUNK_BYTES_FILE")"
        echo "  chunk $((c + 1))/$TOTAL_CHUNKS: $n file(s), $cb bytes"
        while IFS= read -r -d '' pp; do echo "    $pp"; done < "$CHUNKS_DIR/chunk-$c"
    done
    echo "serial-push: dry run — nothing pushed"
    exit 0
fi

# Push chunks strictly serially. Any 429 / rate-limit marker in a chunk's
# output stops the whole run at once: nothing further is pushed.
c=0
for c in $(seq 0 "$chunk"); do
    n="$(tr -cd '\0' < "$CHUNKS_DIR/chunk-$c" | wc -c)"
    echo "serial-push: chunk $((c + 1))/$TOTAL_CHUNKS ($n file(s))..."
    out="$TMPDIR_WORK/out-$c"
    if ! "$GITHUB_BIN" push-files --owner "$OWNER" --repo "$REPO" --branch "$BRANCH" \
            --message "$MESSAGE" --source-dir "$SOURCE_DIR" \
            --paths-file "$CHUNKS_DIR/chunk-$c" >"$out" 2>&1; then
        if grep -qiE '429|rate.?limit|provider_rate_limit|connector_rate_limited' "$out"; then
            echo "serial-push: STOPPED on 429 / rate limit in chunk $((c + 1))/$TOTAL_CHUNKS — remaining chunks NOT pushed. Retry later." >&2
            sed 's/^/  /' "$out" >&2
            exit 3
        fi
        echo "serial-push: chunk $((c + 1))/$TOTAL_CHUNKS FAILED — stopping, remaining chunks NOT pushed." >&2
        sed 's/^/  /' "$out" >&2
        exit 2
    fi
    if grep -qiE '429|rate.?limit|provider_rate_limit|connector_rate_limited' "$out"; then
        echo "serial-push: STOPPED on 429 / rate limit reported in chunk $((c + 1))/$TOTAL_CHUNKS — remaining chunks NOT pushed. Retry later." >&2
        sed 's/^/  /' "$out" >&2
        exit 3
    fi
    echo "serial-push: chunk $((c + 1))/$TOTAL_CHUNKS pushed"
done

echo "serial-push: done — $TOTAL_CHUNKS/$TOTAL_CHUNKS chunk(s) pushed to $REPO@$BRANCH"
exit 0
