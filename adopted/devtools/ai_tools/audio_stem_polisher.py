"""Trim, RMS-normalize, fade, and optionally crossfade-loop local audio stems."""
from __future__ import annotations

import argparse
from array import array
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import wave

from .art_common import MAX_FILES, emit_result, new_output_directory, sha256_file, write_json
from .common import walk_files

AUDIO_SUFFIXES = {".wav", ".ogg", ".mp3", ".flac", ".m4a", ".aac", ".opus"}
MAX_INPUT_BYTES = 128 * 1024 * 1024
MAX_SAMPLES = 8_000_000
MAX_SAMPLE_RATE = 192_000


def decode_pcm(data: bytes, sample_width: int) -> array:
    if sample_width not in (1, 2, 3, 4) or len(data) % sample_width:
        raise ValueError("unsupported or incomplete PCM sample width")
    samples = array("f")
    if sample_width == 1:
        samples.extend((value - 128) / 128.0 for value in data)
    elif sample_width == 2:
        for i in range(0, len(data), 2):
            samples.append(int.from_bytes(data[i:i + 2], "little", signed=True) / 32768.0)
    elif sample_width == 3:
        for i in range(0, len(data), 3):
            raw = int.from_bytes(data[i:i + 3], "little")
            if raw & 0x800000:
                raw -= 0x1000000
            samples.append(raw / 8388608.0)
    else:
        for i in range(0, len(data), 4):
            samples.append(int.from_bytes(data[i:i + 4], "little", signed=True) / 2147483648.0)
    return samples


def read_wave(path: Path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("WAV must be a regular file no larger than 128 MiB")
    with wave.open(str(path), "rb") as source:
        channels, rate, frames = source.getnchannels(), source.getframerate(), source.getnframes()
        width, compression = source.getsampwidth(), source.getcomptype()
        if compression != "NONE":
            raise ValueError("only uncompressed PCM WAV is supported by the built-in processor")
        if not 1 <= channels <= 8 or not 1 <= rate <= MAX_SAMPLE_RATE:
            raise ValueError("WAV channels/sample rate are outside the supported bounds")
        if frames * channels > MAX_SAMPLES:
            raise ValueError("decoded WAV exceeds the 8 million sample limit")
        raw = source.readframes(frames)
    if len(raw) != frames * channels * width:
        raise ValueError("WAV frame data is truncated")
    return decode_pcm(raw, width), channels, rate, frames, width


def measure(samples: array) -> tuple[float, float]:
    if not samples:
        return 0.0, 0.0
    sum_sq = 0.0
    peak = 0.0
    for value in samples:
        absolute = abs(value)
        sum_sq += value * value
        if absolute > peak:
            peak = absolute
    return math.sqrt(sum_sq / len(samples)), peak


def trim_silence(samples: array, channels: int, rate: int, threshold_db: float):
    frames = len(samples) // channels
    threshold = 10 ** (threshold_db / 20.0)
    first = 0
    while first < frames and max(abs(samples[first * channels + c]) for c in range(channels)) < threshold:
        first += 1
    if first == frames:
        raise ValueError("audio contains no frame above the silence threshold")
    last = frames - 1
    while last > first and max(abs(samples[last * channels + c]) for c in range(channels)) < threshold:
        last -= 1
    return array("f", samples[first * channels:(last + 1) * channels]), first, frames - last - 1


def polish(samples: array, channels: int, rate: int, target_rms_dbfs: float,
           peak_limit_dbfs: float, fade_ms: int, loop: bool, loop_crossfade_ms: int):
    rms_before, peak_before = measure(samples)
    if rms_before <= 1e-12 or peak_before <= 1e-12:
        raise ValueError("audio is silent after trimming")
    desired_rms = 10 ** (target_rms_dbfs / 20.0)
    peak_limit = 10 ** (peak_limit_dbfs / 20.0)
    gain_requested = desired_rms / rms_before
    gain = min(gain_requested, peak_limit / peak_before)
    for i in range(len(samples)):
        samples[i] = max(-1.0, min(1.0, samples[i] * gain))
    frames = len(samples) // channels
    fade_frames = min(round(fade_ms * rate / 1000), frames // 2) if fade_ms else 0
    for frame in range(frames):
        factor = 1.0
        if fade_frames:
            if frame < fade_frames:
                factor = min(factor, frame / max(1, fade_frames - 1))
            if frame >= frames - fade_frames:
                factor = min(factor, (frames - 1 - frame) / max(1, fade_frames - 1))
        if factor != 1.0:
            for channel in range(channels):
                i = frame * channels + channel
                samples[i] *= factor
    crossfade_frames = 0
    if loop:
        frames = len(samples) // channels
        crossfade_frames = min(round(loop_crossfade_ms * rate / 1000), max(1, frames // 4))
        if frames < 4 or crossfade_frames < 1:
            raise ValueError("audio is too short for a seamless-loop crossfade")
        middle = array("f", samples[crossfade_frames * channels:(frames - crossfade_frames) * channels])
        for i in range(crossfade_frames):
            t = i / max(1, crossfade_frames - 1)
            tail_start = (frames - crossfade_frames + i) * channels
            head_start = i * channels
            for channel in range(channels):
                middle.append(samples[tail_start + channel] * (1.0 - t) + samples[head_start + channel] * t)
        samples = middle
    rms_after, peak_after = measure(samples)
    return samples, {"inputRmsDbfs": 20 * math.log10(rms_before),
                     "inputPeakDbfs": 20 * math.log10(max(peak_before, 1e-12)),
                     "outputRmsDbfs": 20 * math.log10(max(rms_after, 1e-12)),
                     "outputPeakDbfs": 20 * math.log10(max(peak_after, 1e-12)),
                     "requestedGainDb": 20 * math.log10(max(gain_requested, 1e-12)),
                     "appliedGainDb": 20 * math.log10(max(gain, 1e-12)),
                     "fadeFrames": fade_frames, "loopCrossfadeFrames": crossfade_frames,
                     "outputFrames": len(samples) // channels,
                     "normalization": "unweighted PCM RMS dBFS estimate; not EBU R128 LUFS"}


def write_wave(path: Path, samples: array, channels: int, rate: int, bits: int) -> None:
    width = bits // 8
    raw = bytearray()
    if bits == 16:
        for value in samples:
            number = max(-32768, min(32767, round(max(-1.0, min(1.0, value)) * 32767)))
            raw.extend(int(number).to_bytes(2, "little", signed=True))
    elif bits == 24:
        for value in samples:
            number = max(-8388608, min(8388607, round(max(-1.0, min(1.0, value)) * 8388607)))
            raw.extend((number & 0xFFFFFF).to_bytes(3, "little"))
    else:
        raise ValueError("WAV output must be 16 or 24 bit PCM")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as destination:
        destination.setnchannels(channels)
        destination.setsampwidth(width)
        destination.setframerate(rate)
        destination.writeframes(raw)


def resolve_ffmpeg(value: str) -> str:
    candidate = Path(value)
    if candidate.exists():
        if candidate.is_symlink() or not candidate.is_file():
            raise ValueError("--ffmpeg must point to a regular executable file")
        return str(candidate.resolve())
    found = shutil.which(value)
    if not found:
        raise ValueError("--ffmpeg executable was not found; supply its explicit path")
    return found


def run_ffmpeg(binary: str, arguments: list[str], timeout: int) -> str:
    try:
        completed = subprocess.run([binary, "-nostdin", "-hide_banner", *arguments],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=timeout, shell=False, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"ffmpeg timed out after {timeout} seconds") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or "").strip()[-2000:]
        raise ValueError(f"ffmpeg exited {completed.returncode}: {detail}")
    return completed.stderr or ""


def loudnorm(binary: str, input_path: Path, output_path: Path, target_lufs: float,
             peak_limit_dbfs: float, timeout: int) -> dict | None:
    target_peak = min(peak_limit_dbfs, -0.1)
    filt = f"loudnorm=I={target_lufs}:TP={target_peak}:LRA=11:print_format=json"
    stderr = run_ffmpeg(binary, ["-i", str(input_path), "-af", filt,
                                  "-c:a", "pcm_s24le", "-f", "wav", "-n", str(output_path)], timeout)
    for match in reversed(re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, flags=re.S)):
        try:
            return json.loads(match)
        except json.JSONDecodeError:
            continue
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path, help="folder of WAV stems, or common audio files when --ffmpeg is supplied")
    parser.add_argument("--output-dir", required=True, type=Path, help="new output directory; input files are never overwritten")
    parser.add_argument("--format", choices=("wav", "ogg", "both"), default="wav")
    parser.add_argument("--ffmpeg", help="explicit local ffmpeg executable; needed for OGG, non-WAV input, or LUFS mode")
    parser.add_argument("--target-rms-dbfs", type=float, default=-18.0,
                        help="built-in unweighted PCM RMS target (default -18 dBFS; not LUFS)")
    parser.add_argument("--target-lufs", type=float, help="optional ffmpeg loudnorm target (-36..-6 LUFS)")
    parser.add_argument("--peak-limit-dbfs", type=float, default=-1.0)
    parser.add_argument("--trim-threshold-db", type=float, default=-60.0)
    parser.add_argument("--fade-ms", type=int, default=5)
    parser.add_argument("--loop", action="store_true", help="crossfade the end into the start and emit a loop-ready full clip")
    parser.add_argument("--loop-crossfade-ms", type=int, default=50)
    parser.add_argument("--wav-bits", type=int, choices=(16, 24), default=16)
    parser.add_argument("--timeout", type=int, default=120, help="ffmpeg timeout per invocation, 1..600 seconds")
    parser.add_argument("--max-files", type=int, default=MAX_FILES)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        root = Path(args.input_dir).resolve(strict=True)
        if args.input_dir.is_symlink() or not root.is_dir():
            raise ValueError("input must be a non-symlink directory")
        if not -60 <= args.target_rms_dbfs <= 0 or not -20 <= args.peak_limit_dbfs <= 0:
            raise ValueError("RMS target must be -60..0 dBFS and peak limit -20..0 dBFS")
        if args.target_lufs is not None and not -36 <= args.target_lufs <= -6:
            raise ValueError("--target-lufs must be from -36 to -6")
        if not -96 <= args.trim_threshold_db <= -10:
            raise ValueError("--trim-threshold-db must be from -96 to -10")
        if not 0 <= args.fade_ms <= 5000 or not 1 <= args.loop_crossfade_ms <= 1000:
            raise ValueError("fade/crossfade settings are outside supported bounds")
        if not 1 <= args.timeout <= 600 or not 1 <= args.max_files <= 20_000:
            raise ValueError("timeout or max-files is outside supported bounds")
        if args.target_lufs is not None and not args.ffmpeg:
            raise ValueError("--target-lufs requires an explicit --ffmpeg executable")
        if args.format in {"ogg", "both"} and not args.ffmpeg:
            raise ValueError("--format ogg/both requires an explicit --ffmpeg executable")
        ffmpeg = resolve_ffmpeg(args.ffmpeg) if args.ffmpeg else None
        files = walk_files(root, AUDIO_SUFFIXES, args.max_files)
        if not files:
            raise ValueError("no supported audio files found")
        findings, records = [], []
        with new_output_directory(args.output_dir, [root]) as stage:
            for source in files:
                rel = source.relative_to(root).as_posix()
                try:
                    if source.suffix.lower() != ".wav":
                        if not ffmpeg:
                            raise ValueError("non-WAV input requires an explicit --ffmpeg path")
                        if source.stat().st_size > MAX_INPUT_BYTES:
                            raise ValueError("compressed audio input exceeds the 128 MiB limit")
                        with tempfile.TemporaryDirectory(prefix="devtools-audio-") as temp:
                            decoded_path = Path(temp) / "decoded.wav"
                            run_ffmpeg(ffmpeg, ["-i", str(source), "-c:a", "pcm_s24le", "-f", "wav", "-n", str(decoded_path)], args.timeout)
                            samples, channels, rate, original_frames, original_width = read_wave(decoded_path)
                            records.append(process_one(source, rel, samples, channels, rate, original_frames,
                                original_width, args, ffmpeg, stage, findings, temp_input=decoded_path))
                    else:
                        samples, channels, rate, original_frames, original_width = read_wave(source)
                        records.append(process_one(source, rel, samples, channels, rate, original_frames,
                            original_width, args, ffmpeg, stage, findings))
                except Exception as exc:
                    findings.append({"code": "AudioProcessError", "path": rel, "severity": "error", "message": str(exc)})
            manifest = {"schemaVersion": 1, "tool": "AudioStemPolisher", "settings": {
                "format": args.format, "targetRmsDbfs": args.target_rms_dbfs, "targetLufs": args.target_lufs,
                "peakLimitDbfs": args.peak_limit_dbfs, "trimThresholdDb": args.trim_threshold_db,
                "fadeMs": args.fade_ms, "loop": args.loop, "loopCrossfadeMs": args.loop_crossfade_ms,
                "wavBits": args.wav_bits}, "stems": records,
                "engineNotes": {"godot": "Use the generated WAV/OGG as an AudioStream resource; loop flags/resources remain engine-side.",
                                "unity": "Use the generated clip with importer load type and loop settings reviewed in the project.",
                                "loudness": "Built-in normalization reports unweighted PCM RMS dBFS. EBU R128 LUFS is only measured/applied when --target-lufs uses explicitly selected ffmpeg."}}
            write_json(stage / "audio-manifest.json", manifest)
        return emit_result("AudioStemPolisher", findings, args.text, stemCount=len(records),
                           outputDirectory=str(args.output_dir), settings=manifest["settings"],
                           loudnessNote=manifest["engineNotes"]["loudness"])
    except (OSError, ValueError, TypeError) as exc:
        return emit_result("AudioStemPolisher", [{"code": "SetupError", "path": str(args.input_dir),
            "severity": "error", "message": str(exc)}], args.text)


def process_one(source: Path, rel: str, samples: array, channels: int, rate: int,
                original_frames: int, original_width: int, args, ffmpeg: str | None,
                stage: Path, findings: list, temp_input: Path | None = None) -> dict:
    trimmed, leading, trailing = trim_silence(samples, channels, rate, args.trim_threshold_db)
    polished, audio_stats = polish(trimmed, channels, rate, args.target_rms_dbfs,
                                   args.peak_limit_dbfs, args.fade_ms, args.loop,
                                   args.loop_crossfade_ms)
    temp_root = Path(temp_input).parent if temp_input else None
    local_temp = None
    if temp_root is None:
        local_temp = tempfile.TemporaryDirectory(prefix="devtools-audio-")
        temp_root = Path(local_temp.name)
    try:
        processed_wav = temp_root / "processed.wav"
        write_wave(processed_wav, polished, channels, rate, args.wav_bits)
        normalized_wav = processed_wav
        loudness_report = None
        if args.target_lufs is not None:
            normalized_wav = temp_root / "loudnorm.wav"
            loudness_report = loudnorm(ffmpeg, processed_wav, normalized_wav, args.target_lufs,
                                       args.peak_limit_dbfs, args.timeout)
        outputs = []
        wav_output = None
        if args.format in {"wav", "both"}:
            wav_output = stage / "audio" / (rel + ".polished.wav")
            wav_output.parent.mkdir(parents=True, exist_ok=True)
            if args.target_lufs is not None:
                with wav_output.open("xb") as dest, normalized_wav.open("rb") as src:
                    shutil.copyfileobj(src, dest, 1024 * 1024)
            else:
                write_wave(wav_output, polished, channels, rate, args.wav_bits)
            outputs.append({"path": wav_output.relative_to(stage).as_posix(), "sha256": sha256_file(wav_output), "format": "wav"})
        if args.format in {"ogg", "both"}:
            ogg_output = stage / "audio" / (rel + ".polished.ogg")
            ogg_output.parent.mkdir(parents=True, exist_ok=True)
            run_ffmpeg(ffmpeg, ["-i", str(normalized_wav), "-c:a", "libvorbis", "-q:a", "6", "-n", str(ogg_output)], args.timeout)
            outputs.append({"path": ogg_output.relative_to(stage).as_posix(), "sha256": sha256_file(ogg_output), "format": "ogg"})
        return {"source": rel, "sourceSha256": sha256_file(source), "sourceFrames": original_frames,
                "trimmedLeadingFrames": leading, "trimmedTrailingFrames": trailing,
                "channels": channels, "sampleRate": rate, "sourceSampleWidthBytes": original_width,
                **audio_stats, "loopRangeFrames": [0, audio_stats["outputFrames"]] if args.loop else None,
                "loudnorm": loudness_report, "outputs": outputs}
    finally:
        if local_temp is not None:
            local_temp.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
