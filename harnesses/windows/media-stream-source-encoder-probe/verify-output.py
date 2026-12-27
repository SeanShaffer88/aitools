#!/usr/bin/env python3
"""Check only the named synthetic encoder-probe output and its result JSON."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

CASES = {
    "320x220-10fps": (320, 220, 10, 2),
    "640x360-15fps": (640, 360, 15, 3),
    "640x360-10fps": (640, 360, 10, 3),
    "320x224-10fps": (320, 224, 10, 2),
}
COLORS = ((32, 76, 146), (174, 40, 48), (150, 114, 0), (18, 101, 61))
MAX_CLIP_BYTES = 16 * 1024 * 1024


class ValidationError(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise ValidationError(reason)


def check_case(result):
    dimensions = CASES.get(result.get("Name"))
    require(dimensions is not None, "Unknown synthetic case")
    w, h, fps, seconds = dimensions
    require((result.get("Width"), result.get("Height"), result.get("Fps"),
             result.get("Seconds")) == dimensions, "Case metadata mismatch")
    require(result.get("Input") == "BGRA8" and result.get("Output") == "H264"
            and result.get("Stride") == w * 4 and result.get("Bitrate") == 1_000_000
            and result.get("Audio") is False and type(result.get("HardwareRequested")) is bool,
            "Media type mismatch")
    require(result.get("Expected") == fps * seconds, "Expected frame count mismatch")
    return w, h, fps, seconds


def check_metadata(metadata, w, h, frames, seconds):
    streams = metadata.get("streams", [])
    require(len(streams) == 1, "Expected exactly one silent video stream")
    video = streams[0]
    require(video.get("codec_type") == "video" and video.get("codec_name") == "h264",
            "Expected H.264 video")
    require((video.get("width"), video.get("height")) == (w, h), "Video dimensions mismatch")
    require(int(video.get("nb_read_frames", -1)) == frames, "Decoded frame count mismatch")
    duration = float(metadata["format"]["duration"])
    require(abs(duration - seconds) <= 0.35, "Duration mismatch")
    return duration


def check_pixels(raw, w, h, frames):
    frame_bytes = w * h * 3
    require(len(raw) == frame_bytes * frames, "Decoded raw byte count mismatch")
    points = ((16, 16), (w - 17, 16), (16, h - 17), (w - 17, h - 17))
    deviations = []
    marker = []
    for frame in range(frames):
        base = frame * frame_bytes
        for (x, y), color in zip(points, COLORS):
            for dy in (0, 1):
                for dx in (0, 1):
                    pos = base + ((y + dy) * w + x + dx) * 3
                    deviations.extend(abs(raw[pos + c] - expected) for c, expected in enumerate(color))
        pos = base + ((h // 2) * w + w // 2) * 3
        marker.append(sum(raw[pos:pos + 3]) / 3)
    maximum = max(deviations)
    require(maximum <= 38, "Quadrant orientation or RGB values mismatch")
    bright = sum(value > 180 for value in marker)
    dark = sum(value < 60 for value in marker)
    require(bright > 0 and dark > 0, "Marker must have both brightness states")
    transitions = sum((a > 128) != (b > 128) for a, b in zip(marker, marker[1:]))
    return {"color_channel_checks": len(deviations), "max_color_deviation": maximum,
            "bright_frames": bright, "dark_frames": dark, "marker_transitions": transitions}


def command(args, timeout=30):
    completed = subprocess.run(args, check=False, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    require(completed.returncode == 0, "FFmpeg or ffprobe failed")
    return completed.stdout


def validate(result, case_dir, ffmpeg, ffprobe):
    w, h, fps, seconds = check_case(result)
    frames = fps * seconds
    final = case_dir / "synthetic.mp4"
    partial = case_dir / "synthetic.partial.mp4"
    if result.get("Complete") is False:
        require(not final.exists() and not final.is_symlink(), "Failed probe published a final output")
        require(result.get("Sha256") is None and result.get("NeedsIndependentDecode") is False,
                "Failed probe claims successful output")
        require(result.get("PartialExists") == partial.exists(), "Partial file status mismatch")
        require(not partial.is_symlink(), "Partial file must not be a link")
        return {"case": result["Name"], "hardware_requested": result["HardwareRequested"],
                "outcome": "reported-failure-final-absent", "phase": result.get("Phase"),
                "hresult": result.get("HResult")}
    require(result.get("Complete") is True and result.get("Phase") == "completed"
            and result.get("NeedsIndependentDecode") is True and result.get("Supplied") == frames,
            "Probe did not report a completed sample feed")
    require(final.is_file() and not final.is_symlink() and not partial.exists(), "Unexpected output state")
    require(0 < final.stat().st_size <= MAX_CLIP_BYTES and result.get("Bytes") == final.stat().st_size,
            "Synthetic clip size mismatch or out of bounds")
    with final.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest().upper()
    require(digest == result.get("Sha256"), "Output digest mismatch")
    metadata = json.loads(command([str(ffprobe), "-v", "error", "-protocol_whitelist", "file,pipe",
                                   "-count_frames", "-show_streams", "-show_format", "-of", "json", str(final)]))
    duration = check_metadata(metadata, w, h, frames, seconds)
    raw = command([str(ffmpeg), "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
                   "-i", str(final), "-map", "0:v:0", "-frames:v", str(frames + 1),
                   "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"])
    pixels = check_pixels(raw, w, h, frames)
    return {"case": result["Name"], "hardware_requested": result["HardwareRequested"],
            "outcome": "verified-synthetic", "codec": "h264", "audio_streams": 0,
            "width": w, "height": h, "frames": frames, "duration_seconds": duration,
            "sha256": digest, **pixels}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("result", "case-dir", "ffmpeg", "ffprobe"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    try:
        require(args.result.is_file() and args.result.stat().st_size <= 65536, "Missing or oversized probe JSON")
        require(args.case_dir.is_dir() and not args.case_dir.is_symlink(), "Synthetic directory required")
        require(args.ffmpeg.is_file() and args.ffprobe.is_file(), "Approved local FFmpeg and ffprobe paths required")
        result = json.loads(args.result.read_text(encoding="utf-8-sig"))
        report = validate(result, args.case_dir.resolve(), args.ffmpeg.resolve(), args.ffprobe.resolve())
    except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        # Error details for external processes may contain arbitrary paths. The
        # exception class is enough for OS/timeout errors; validation errors are constants above.
        message = str(error) if isinstance(error, ValidationError) else type(error).__name__
        print(json.dumps({"outcome": "invalid-evidence", "error": message}))
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
