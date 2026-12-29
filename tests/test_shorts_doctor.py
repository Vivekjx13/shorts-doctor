import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shorts_doctor.cli import (  # noqa: E402
    FAIL,
    PASS,
    WARN,
    Report,
    caption_checks,
    parse_fps,
    parse_srt,
    video_checks,
)

SAMPLE_SRT = """1
00:00:00,000 --> 00:00:02,000
Welcome to the channel.

2
00:00:02,100 --> 00:00:04,000
It checks your video first.
"""


def probe(width=1080, height=1920, fps="30/1", duration="25.0", audio=True):
    streams = [
        {
            "codec_type": "video",
            "width": width,
            "height": height,
            "avg_frame_rate": fps,
        }
    ]
    if audio:
        streams.append(
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "channels": 2,
                "sample_rate": "48000",
            }
        )
    return {"streams": streams, "format": {"duration": duration}}


class ParseSrtTests(unittest.TestCase):
    def test_parses_blocks(self):
        captions = parse_srt(SAMPLE_SRT)
        self.assertEqual(len(captions), 2)
        self.assertEqual(captions[0].start, 0.0)
        self.assertEqual(captions[0].end, 2.0)
        self.assertIn("channel", captions[0].text)
        self.assertAlmostEqual(captions[1].start, 2.1)

    def test_empty_text(self):
        self.assertEqual(parse_srt(""), [])


class CaptionCheckTests(unittest.TestCase):
    def test_good_captions_pass(self):
        checks = caption_checks(parse_srt(SAMPLE_SRT), duration=25.0)
        self.assertTrue(all(c.status == PASS for c in checks))

    def test_overlap_fails(self):
        captions = parse_srt(
            "1\n00:00:00,000 --> 00:00:03,000\nHello\n\n"
            "2\n00:00:02,000 --> 00:00:04,000\nOverlap\n"
        )
        statuses = {c.name: c.status for c in caption_checks(captions, 25.0)}
        self.assertEqual(statuses["caption-overlap"], FAIL)

    def test_caption_past_video_end_fails(self):
        captions = parse_srt(SAMPLE_SRT)
        statuses = {c.name: c.status for c in caption_checks(captions, 3.0)}
        self.assertEqual(statuses["caption-range"], FAIL)

    def test_long_gap_warns(self):
        captions = parse_srt(
            "1\n00:00:00,000 --> 00:00:01,000\nHi\n\n"
            "2\n00:00:05,000 --> 00:00:06,000\nLater\n"
        )
        statuses = {c.name: c.status for c in caption_checks(captions, 25.0)}
        self.assertEqual(statuses["caption-gaps"], WARN)


class VideoCheckTests(unittest.TestCase):
    def test_full_hd_vertical_passes(self):
        checks, duration = video_checks(probe())
        self.assertEqual(duration, 25.0)
        self.assertTrue(all(c.status == PASS for c in checks))

    def test_landscape_fails(self):
        checks, _ = video_checks(probe(width=1920, height=1080))
        statuses = {c.name: c.status for c in checks}
        self.assertEqual(statuses["aspect-ratio"], FAIL)
        self.assertEqual(statuses["resolution"], FAIL)

    def test_missing_audio_fails(self):
        checks, _ = video_checks(probe(audio=False))
        statuses = {c.name: c.status for c in checks}
        self.assertEqual(statuses["audio-stream"], FAIL)

    def test_parse_fps(self):
        self.assertEqual(parse_fps("30000/1001"), 30000 / 1001)
        self.assertEqual(parse_fps("30"), 30.0)
        self.assertIsNone(parse_fps(None))
        self.assertIsNone(parse_fps("0/0"))


class ReportTests(unittest.TestCase):
    def test_score(self):
        report = Report(file="x.mp4")
        report.add("a", PASS, "ok")
        report.add("b", WARN, "meh")
        report.add("c", FAIL, "bad")
        self.assertEqual(report.score, 100 - 7 - 20)
        self.assertEqual(report.to_dict()["score"], 73)


if __name__ == "__main__":
    unittest.main()
