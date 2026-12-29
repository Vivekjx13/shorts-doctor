# Changelog

## 0.1.0 - 2026-12-29

First public release.

- `shorts-doctor check` command with human-readable and JSON reports
- Resolution, 9:16 aspect ratio, frame-rate and duration checks
- Audio stream, integrated loudness (LUFS) and true-peak checks via ffmpeg
- Leading-silence ("dead air before the hook") detection
- `.srt` caption checks: overlap, gaps, line length, reading speed, range
- 0-100 score, `--strict` mode for CI, exit codes for automation
