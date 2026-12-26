"""Owned temporary original-silence fixtures for optional metadata parser diagnostics."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import random
import shutil
import struct
import subprocess
import tempfile
import zlib

KIB = 1024
MIB = KIB * 1024
TITLE = "Fixture title"
ARTIST = "Fixture artist"

@dataclass(frozen=True)
class Fixture:
    path: Path
    container: str
    kind: str
    payload_bytes: int
    expected_title: str | None = TITLE
    expected_artist: str | None = ARTIST


def _encode_silence(directory: Path) -> tuple[bytes, bytes]:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("FFmpeg with libmp3lame and FLAC encoders is required")
    def call(*args: str) -> None:
        subprocess.run([exe, "-nostdin", "-n", "-v", "error", "-protocol_whitelist", "file,pipe", "-f", "lavfi", "-i",
                        "anullsrc=r=44100:cl=stereo", "-t", "0.25", "-fs", str(MIB), *args],
                       check=True, timeout=20, stdout=subprocess.DEVNULL)
    call("-c:a", "libmp3lame", "-id3v2_version", "0", "-write_id3v1", "0", str(directory / "base.mp3"))
    call("-c:a", "flac", "-metadata", f"title={TITLE}", "-metadata", f"artist={ARTIST}",
         str(directory / "base.flac"))
    outputs = []
    for name in ("base.mp3", "base.flac"):
        p = directory / name
        if not p.is_file() or not 0 < p.stat().st_size <= MIB:
            raise RuntimeError("unexpected generated silence output")
        outputs.append(p.read_bytes())
        p.unlink()
    return outputs[0], outputs[1]


def _png(size: int) -> bytes:
    # Fixed deterministic RGB noise, not a downloaded or personal image.
    if size not in (128, 256, 512, 1024, 1150, 1250):
        raise ValueError("unsupported fixture dimensions")
    rng = random.Random(117)
    def chunk(kind: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))
    rows = b"".join(b"\0" + rng.randbytes(size * 3) for _ in range(size))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b""))


def _frame(kind: bytes, body: bytes) -> bytes:
    return kind + struct.pack(">I", len(body)) + b"\0\0" + body


def _syncsafe(n: int) -> bytes:
    if not 0 <= n < 1 << 28:
        raise ValueError("ID3v2 size")
    return bytes((n >> shift) & 127 for shift in (21, 14, 7, 0))


def _flac_blocks(data: bytes) -> tuple[list[tuple[int, bytes]], bytes]:
    if not data.startswith(b"fLaC"):
        raise RuntimeError("expected generated native FLAC")
    pos, blocks = 4, []
    while True:
        if pos + 4 > len(data):
            raise RuntimeError("truncated generated FLAC")
        kind = data[pos]
        n = int.from_bytes(data[pos + 1:pos + 4], "big")
        end = pos + 4 + n
        if end > len(data):
            raise RuntimeError("truncated generated metadata")
        if kind & 127 != 1:
            blocks.append((kind & 127, data[pos + 4:end]))
        pos = end
        if kind & 128:
            break
    if not blocks or blocks[0][0] != 0 or len(blocks[0][1]) != 34:
        raise RuntimeError("invalid generated STREAMINFO")
    return blocks, data[pos:]


def _create(directory: Path, boundary_suite: bool) -> tuple[Fixture, ...]:
    mp3, flac = _encode_silence(directory)
    blocks, audio = _flac_blocks(flac)
    tags = _frame(b"TIT2", b"\0" + TITLE.encode()) + _frame(b"TPE1", b"\0" + ARTIST.encode())
    def make_mp3(payload: bytes) -> bytes:
        return b"ID3\3\0\0" + _syncsafe(len(payload)) + payload + mp3
    def make_flac(items: list[tuple[int, bytes]]) -> bytes:
        return b"fLaC" + b"".join(bytes((kind | (128 if i == len(items) - 1 else 0),))
                + len(body).to_bytes(3, "big") + body for i, (kind, body) in enumerate(items)) + audio
    result: list[Fixture] = []
    def put(container: str, kind: str, size: int, data: bytes, valid: bool = True) -> None:
        path = directory / f"{container}-{kind}-{size}.{container}"
        path.write_bytes(data)
        result.append(Fixture(path, container, kind, size, TITLE if valid else None, ARTIST if valid else None))
    put("mp3", "plain", len(tags), make_mp3(tags))
    put("flac", "plain", 0, make_flac(blocks))
    for dim in ((128, 256, 512, 1024, 1150, 1250) if boundary_suite else (128,)):
        image = _png(dim)
        apic = _frame(b"APIC", b"\0image/png\0\3\0" + image)
        picture = (struct.pack(">II", 3, 9) + b"image/png" + struct.pack(">IIIIII", 0, dim, dim, 24, 0, len(image)) + image)
        put("mp3", "art", len(tags) + len(apic), make_mp3(tags + apic))
        put("flac", "art", len(picture), make_flac(blocks + [(6, picture)]))
    for n in ((128 * KIB, MIB, 4*MIB - 1, 4*MIB, 4*MIB + 1) if boundary_suite else (128*KIB,)):
        put("mp3", "padding", n, make_mp3(tags + bytes(n - len(tags))))
        put("flac", "padding", n, make_flac(blocks + [(1, bytes(n))]))
    put("mp3", "truncated", MIB, b"ID3\3\0\0" + _syncsafe(MIB) + tags, False)
    head = b"fLaC\0\0\0\x22" + blocks[0][1]
    put("flac", "truncated", MIB, head + b"\x86\x10\0\0short", False)
    if boundary_suite:
        n = 4*MIB - 4096
        put("flac", "aggregate-padding", 5*n, make_flac(blocks + [(1, bytes(n))]*5))
        put("mp3", "bad-size", 64*MIB, b"ID3\3\0\0" + _syncsafe(64*MIB) + tags + mp3, False)
        put("flac", "bad-size", (1<<24)-1, head + b"\x86\xff\xff\xffshort", False)
    return tuple(result)


@contextmanager
def generated_fixtures(*, boundary_suite: bool = False):
    """Yield owned paths for an in-process test callback, delete after it returns.

    No caller-supplied media/output path. A hostile concurrent same-user process
    is not a supported fixture threat model. Requires Python 3.10+ and FFmpeg.
    """
    if type(boundary_suite) is not bool:
        raise ValueError("boundary_suite must be bool")
    with tempfile.TemporaryDirectory(prefix="synthetic-tagged-audio-") as temp:
        yield _create(Path(temp), boundary_suite)
