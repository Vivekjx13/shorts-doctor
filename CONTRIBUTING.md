# Contributing to shorts-doctor

Thanks for helping creators publish better short-form video.

## Development setup

```bash
git clone https://github.com/Vivekjx13/shorts-doctor.git
cd shorts-doctor
python3 -m unittest discover -s tests -v
```

No third-party Python dependencies. You need `ffmpeg`/`ffprobe` on your PATH
to run the checker against real videos; the unit tests do not need them.

## Making a change

1. Open an issue first for anything bigger than a bug fix, so we can agree on
   the check or behaviour before you build it.
2. Keep checks honest: a check must measure something real in the file, and
   its message must tell the creator how to fix the problem.
3. Add or update a unit test for every behaviour change.
4. Run the full test suite before opening a pull request.

## Good first contributions

- New checks (safe-area guides, caption safe zones, bitrate warnings)
- Support for WebVTT (`.vtt`) captions next to `.srt`
- Batch mode: check a whole folder of exports at once
- Platform presets (Shorts vs Reels vs TikTok limits)
