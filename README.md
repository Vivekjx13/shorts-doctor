# shorts-doctor

**Audit a vertical short-form video before you publish it.**

Shorts, Reels and TikToks fail quietly: the export is 720p instead of
1080×1920, the voice is too quiet for a phone speaker, peaks clip after the
platform re-encodes, half a second of silence eats the hook, or captions
overlap and flash by unread. You only find out after upload.

`shorts-doctor` checks the actual file and tells you exactly what to fix,
in one command, with a 0–100 score.

```text
$ shorts-doctor check episode.mp4 --captions examples/captions.srt
shorts-doctor report: episode.mp4

[OK  ] resolution: 1080x1920 (full HD vertical)
[OK  ] aspect-ratio: 9:16 vertical
[OK  ] frame-rate: 30 fps
[OK  ] duration: 6.0s
[OK  ] audio-stream: aac, 1 channel(s), 44100 Hz
[OK  ] loudness: -13.8 LUFS (target -14 LUFS)
[OK  ] true-peak: -9.2 dBTP (no clipping risk)
[OK  ] hook-silence: sound starts right away
[OK  ] caption-overlap: no overlapping captions
[OK  ] caption-gaps: caption gaps are short
[OK  ] caption-length: caption lines are readable
[OK  ] caption-speed: captions stay up long enough
[OK  ] caption-range: all captions fit inside the video

Score: 100/100
```

## What it checks

| Check | Why it matters |
| --- | --- |
| Resolution | 1080×1920 stays sharp; below 720×1280 looks soft full-screen |
| Aspect ratio | Anything but 9:16 gets cropped or padded by the platform |
| Frame rate | 30/60 fps is safest; odd rates judder after re-encoding |
| Duration | Over 60s can lose Shorts/Reels placement on some platforms |
| Audio stream | Catches silent exports before your viewers do |
| Loudness (LUFS) | Platforms normalise around −14 LUFS; quiet voiceovers die on phone speakers |
| True peak | Peaks above −1 dBTP can distort after platform encoding |
| Hook silence | Dead air before the first sound is where viewers swipe away |
| Caption overlap / gaps | Overlapping or missing captions break word-by-word storytelling |
| Caption length / speed | Lines viewers cannot finish reading might as well not exist |
| Caption range | Captions must end before the video does |

## Install

Requirements: Python 3.10+ and `ffmpeg`/`ffprobe` on your PATH.

```bash
git clone https://github.com/Vivekjx13/shorts-doctor.git
cd shorts-doctor
pip install .
```

## Usage

```bash
# Video only
shorts-doctor check episode.mp4

# Video + captions
shorts-doctor check episode.mp4 --captions episode.srt

# Machine-readable report (for scripts and CI)
shorts-doctor check episode.mp4 --json

# Fail the command on warnings too
shorts-doctor check episode.mp4 --strict
```

Exit code is `0` when nothing fails, `1` on a failed check (or a warning
with `--strict`), and `2` for usage errors — so it drops straight into an
export pipeline or a GitHub Actions job that renders your episodes.

## Why this exists

This tool grew out of a real production workflow: vertical animated story
episodes rendered with code, where every episode must land at 1080×1920,
−14 LUFS, −1 dBTP, with captions synced to the exact spoken word and no
dead air in the hook. Checking that by eye and ear for every export does
not scale — so the checks became a tool any creator can run.

## Roadmap

- WebVTT (`.vtt`) caption support
- Batch mode for a folder of exports
- Platform presets (Shorts / Reels / TikTok limits)
- Safe-area and caption safe-zone guides
- Bitrate and codec warnings

## Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
Every check must measure something real in the file and tell the creator
how to fix it.

## License

MIT — see [LICENSE](LICENSE).
