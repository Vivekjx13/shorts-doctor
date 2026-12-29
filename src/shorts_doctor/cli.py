"""shorts-doctor: audit a vertical short-form video before you publish it.

Checks the things that quietly hurt Shorts/Reels/TikToks after upload:
resolution and aspect ratio, frame rate, duration, audio loudness and
true peak, dead air at the start, and caption timing/readability.

Standard library only. Uses ffprobe/ffmpeg when they are available.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

PASS, WARN, FAIL, INFO = "PASS", "WARN", "FAIL", "INFO"

# Publish targets for vertical short-form platforms.
TARGET_WIDTH, TARGET_HEIGHT = 1080, 1920
MIN_WIDTH, MIN_HEIGHT = 720, 1280
TARGET_LUFS = -14.0
LUFS_TOLERANCE = 2.0
MAX_TRUE_PEAK_DBTP = -1.0
MAX_LEADING_SILENCE_S = 0.5
MAX_CAPTION_CHARS_PER_LINE = 42
MAX_CAPTION_CPS = 21.0  # characters per second a viewer can comfortably read
MAX_CAPTION_GAP_S = 1.5


@dataclass
class Check:
    name: str
    status: str
    message: str


@dataclass
class Caption:
    start: float
    end: float
    text: str


@dataclass
class Report:
    file: str
    checks: list[Check] = field(default_factory=list)

    def add(self, name: str, status: str, message: str) -> None:
        self.checks.append(Check(name, status, message))

    @property
    def score(self) -> int:
        score = 100
        for check in self.checks:
            if check.status == FAIL:
                score -= 20
            elif check.status == WARN:
                score -= 7
        return max(0, score)

    def to_dict(self) -> dict:
        return {
            "file": self.file,
            "score": self.score,
            "checks": [
                {"name": c.name, "status": c.status, "message": c.message}
                for c in self.checks
            ],
        }

    def render(self) -> str:
        icons = {PASS: "OK  ", WARN: "WARN", FAIL: "FAIL", INFO: "INFO"}
        lines = [f"shorts-doctor report: {self.file}", ""]
        for check in self.checks:
            lines.append(f"[{icons[check.status]}] {check.name}: {check.message}")
        lines += ["", f"Score: {self.score}/100"]
        return "\n".join(lines)


# --------------------------------------------------------------------------
# Captions
# --------------------------------------------------------------------------

_TS_RE = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{3})")


def _timestamp_to_seconds(value: str) -> float:
    match = _TS_RE.search(value)
    if not match:
        raise ValueError(f"bad SRT timestamp: {value!r}")
    hours, minutes, seconds, millis = (int(part) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds + millis / 1000


def parse_srt(text: str) -> list[Caption]:
    """Parse SubRip (.srt) caption text into Caption objects."""
    captions: list[Caption] = []
    blocks = re.split(r"\n\s*\n", text.strip())
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        timing = next((line for line in lines if "-->" in line), None)
        if timing is None:
            continue
        start_raw, end_raw = timing.split("-->", 1)
        body = [line for line in lines if "-->" not in line and not line.isdigit()]
        captions.append(
            Caption(
                start=_timestamp_to_seconds(start_raw),
                end=_timestamp_to_seconds(end_raw),
                text=" ".join(body),
            )
        )
    return captions


def caption_checks(captions: list[Caption], duration: float | None) -> list[Check]:
    checks: list[Check] = []
    if not captions:
        return [Check("captions", FAIL, "no captions found in the .srt file")]

    overlaps = [
        i for i in range(1, len(captions)) if captions[i].start < captions[i - 1].end
    ]
    if overlaps:
        checks.append(
            Check("caption-overlap", FAIL,
                  f"{len(overlaps)} caption(s) overlap the previous caption")
        )
    else:
        checks.append(Check("caption-overlap", PASS, "no overlapping captions"))

    gaps = [
        captions[i].start - captions[i - 1].end for i in range(1, len(captions))
    ]
    long_gaps = [gap for gap in gaps if gap > MAX_CAPTION_GAP_S]
    if long_gaps:
        checks.append(
            Check("caption-gaps", WARN,
                  f"{len(long_gaps)} gap(s) longer than {MAX_CAPTION_GAP_S}s "
                  "with no caption on screen")
        )
    else:
        checks.append(Check("caption-gaps", PASS, "caption gaps are short"))

    too_long = [c for c in captions if len(c.text) > MAX_CAPTION_CHARS_PER_LINE * 2]
    if too_long:
        checks.append(
            Check("caption-length", WARN,
                  f"{len(too_long)} caption(s) longer than two "
                  f"{MAX_CAPTION_CHARS_PER_LINE}-character lines")
        )
    else:
        checks.append(Check("caption-length", PASS, "caption lines are readable"))

    fast = [
        c for c in captions
        if c.end > c.start and len(c.text) / (c.end - c.start) > MAX_CAPTION_CPS
    ]
    if fast:
        checks.append(
            Check("caption-speed", WARN,
                  f"{len(fast)} caption(s) flash by faster than "
                  f"{MAX_CAPTION_CPS:.0f} characters/second")
        )
    else:
        checks.append(Check("caption-speed", PASS, "captions stay up long enough"))

    if duration is not None:
        late = [c for c in captions if c.end > duration + 0.05]
        if late:
            checks.append(
                Check("caption-range", FAIL,
                      f"{len(late)} caption(s) end after the video ends "
                      f"({duration:.2f}s)")
            )
        else:
            checks.append(
                Check("caption-range", PASS, "all captions fit inside the video")
            )
    return checks


# --------------------------------------------------------------------------
# Video / audio probing
# --------------------------------------------------------------------------

def parse_fps(rate: str | None) -> float | None:
    if not rate:
        return None
    if "/" in rate:
        numerator, denominator = rate.split("/", 1)
        denominator_f = float(denominator)
        return float(numerator) / denominator_f if denominator_f else None
    return float(rate)


def probe_video(path: Path) -> dict:
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe not found - install ffmpeg first")
    result = subprocess.run(
        [
            "ffprobe", "-v", "quiet", "-print_format", "json",
            "-show_streams", "-show_format", str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)


def video_checks(probe: dict) -> tuple[list[Check], float | None]:
    checks: list[Check] = []
    streams = probe.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration_raw = probe.get("format", {}).get("duration")
    duration = float(duration_raw) if duration_raw else None

    if video is None:
        return [Check("video-stream", FAIL, "no video stream found")], duration

    width, height = int(video.get("width", 0)), int(video.get("height", 0))
    if (width, height) == (TARGET_WIDTH, TARGET_HEIGHT):
        checks.append(Check("resolution", PASS, f"{width}x{height} (full HD vertical)"))
    elif width >= MIN_WIDTH and height >= MIN_HEIGHT and height > width:
        checks.append(
            Check("resolution", WARN,
                  f"{width}x{height} - publish at {TARGET_WIDTH}x{TARGET_HEIGHT} "
                  "for the sharpest result")
        )
    else:
        checks.append(
            Check("resolution", FAIL,
                  f"{width}x{height} - vertical shorts need at least "
                  f"{MIN_WIDTH}x{MIN_HEIGHT}")
        )

    if width and abs((height / width) - (16 / 9)) < 0.02:
        checks.append(Check("aspect-ratio", PASS, "9:16 vertical"))
    else:
        checks.append(
            Check("aspect-ratio", FAIL,
                  f"{width}x{height} is not 9:16 - platforms will crop or pad it")
        )

    fps = parse_fps(video.get("avg_frame_rate") or video.get("r_frame_rate"))
    if fps is None:
        checks.append(Check("frame-rate", INFO, "frame rate not reported"))
    elif 24 <= fps <= 60:
        checks.append(Check("frame-rate", PASS, f"{fps:.0f} fps"))
    else:
        checks.append(
            Check("frame-rate", WARN, f"{fps:.1f} fps - 30 or 60 fps is safest")
        )

    if duration is None:
        checks.append(Check("duration", INFO, "duration not reported"))
    elif duration <= 60:
        checks.append(Check("duration", PASS, f"{duration:.1f}s"))
    elif duration <= 180:
        checks.append(
            Check("duration", WARN,
                  f"{duration:.1f}s - over 60s may lose Shorts/Reels placement "
                  "on some platforms")
        )
    else:
        checks.append(
            Check("duration", FAIL, f"{duration:.1f}s - too long for short-form")
        )

    if audio is None:
        checks.append(
            Check("audio-stream", FAIL, "no audio stream - voice/music is missing")
        )
    else:
        channels = audio.get("channels", "?")
        sample_rate = audio.get("sample_rate", "?")
        checks.append(
            Check("audio-stream", PASS,
                  f"{audio.get('codec_name', 'audio')}, {channels} channel(s), "
                  f"{sample_rate} Hz")
        )
    return checks, duration


def loudness_checks(path: Path) -> list[Check]:
    if shutil.which("ffmpeg") is None:
        return [Check("loudness", INFO, "ffmpeg not found, loudness not measured")]
    result = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-i", str(path), "-vn",
            "-af", "loudnorm=print_format=json", "-f", "null", "-",
        ],
        capture_output=True, text=True,
    )
    match = re.search(r"\{\s*\"input_i\".*?\}", result.stderr, re.DOTALL)
    if not match:
        return [Check("loudness", INFO, "loudness could not be measured")]
    data = json.loads(match.group(0))
    integrated = float(data["input_i"])
    true_peak = float(data["input_tp"])

    checks: list[Check] = []
    if abs(integrated - TARGET_LUFS) <= LUFS_TOLERANCE:
        checks.append(
            Check("loudness", PASS,
                  f"{integrated:.1f} LUFS (target {TARGET_LUFS:.0f} LUFS)")
        )
    elif integrated < TARGET_LUFS - LUFS_TOLERANCE:
        checks.append(
            Check("loudness", WARN,
                  f"{integrated:.1f} LUFS - too quiet on a phone speaker; "
                  f"aim for {TARGET_LUFS:.0f} LUFS")
        )
    else:
        checks.append(
            Check("loudness", WARN,
                  f"{integrated:.1f} LUFS - louder than the "
                  f"{TARGET_LUFS:.0f} LUFS platform target, it will be turned down")
        )

    if true_peak <= MAX_TRUE_PEAK_DBTP:
        checks.append(
            Check("true-peak", PASS, f"{true_peak:.1f} dBTP (no clipping risk)")
        )
    else:
        checks.append(
            Check("true-peak", FAIL,
                  f"{true_peak:.1f} dBTP - peaks above {MAX_TRUE_PEAK_DBTP:.0f} dBTP "
                  "can distort after platform encoding")
        )
    return checks


def leading_silence_check(path: Path) -> Check:
    if shutil.which("ffmpeg") is None:
        return Check("hook-silence", INFO, "ffmpeg not found, hook not checked")
    result = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-i", str(path), "-vn",
            "-af", "silencedetect=noise=-45dB:d=0.4", "-f", "null", "-",
        ],
        capture_output=True, text=True,
    )
    starts = re.findall(r"silence_start:\s*([\d.]+)", result.stderr)
    ends = re.findall(r"silence_end:\s*([\d.]+)", result.stderr)
    if starts and ends and float(starts[0]) < 0.05:
        silence = float(ends[0])
        if silence > MAX_LEADING_SILENCE_S:
            return Check(
                "hook-silence", WARN,
                f"{silence:.1f}s of silence before the first sound - "
                "viewers swipe away during dead air",
            )
    return Check("hook-silence", PASS, "sound starts right away")


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def run_check(video: Path, captions_path: Path | None) -> Report:
    report = Report(file=str(video))
    probe = probe_video(video)
    checks, duration = video_checks(probe)
    report.checks.extend(checks)

    has_audio = any(
        s.get("codec_type") == "audio" for s in probe.get("streams", [])
    )
    if has_audio:
        report.checks.extend(loudness_checks(video))
        report.checks.append(leading_silence_check(video))

    if captions_path is not None:
        captions = parse_srt(captions_path.read_text(encoding="utf-8-sig"))
        report.checks.extend(caption_checks(captions, duration))
    else:
        report.add(
            "captions", INFO,
            "no .srt given - pass --captions to check caption timing",
        )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="shorts-doctor",
        description="Audit a vertical short-form video before publishing.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    check = subparsers.add_parser("check", help="check one video file")
    check.add_argument("video", type=Path, help="video file (mp4, mov, webm...)")
    check.add_argument("--captions", type=Path, help="optional .srt caption file")
    check.add_argument("--json", action="store_true", help="print JSON instead")
    check.add_argument(
        "--strict", action="store_true", help="exit non-zero on warnings too"
    )
    args = parser.parse_args(argv)

    if not args.video.is_file():
        print(f"error: video not found: {args.video}", file=sys.stderr)
        return 2
    if args.captions is not None and not args.captions.is_file():
        print(f"error: captions not found: {args.captions}", file=sys.stderr)
        return 2

    try:
        report = run_check(args.video, args.captions)
    except (RuntimeError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    print(json.dumps(report.to_dict(), indent=2) if args.json else report.render())
    failed = any(c.status == FAIL for c in report.checks)
    warned = any(c.status == WARN for c in report.checks)
    return 1 if failed or (args.strict and warned) else 0


if __name__ == "__main__":
    raise SystemExit(main())
