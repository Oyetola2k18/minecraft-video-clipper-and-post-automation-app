"""Offline unit and integration tests. Only short, newly generated fixtures are used."""

from __future__ import annotations

import itertools
import json
import subprocess
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from minecraft_studio import settings
from minecraft_studio.core import rules
from minecraft_studio.core.errors import StudioError
from minecraft_studio.core.models import Job, mark_posted
from minecraft_studio.core.rules import heading, split_frames, youtube_url
from minecraft_studio.core.store import Store
from minecraft_studio.media import inspection, pipeline, renderer, source, tools
from minecraft_studio.media.inspection import probe, validate
from minecraft_studio.media.pipeline import run_job
from minecraft_studio.media.renderer import preview_bytes
from minecraft_studio.media.tools import binary


class PlanTests(unittest.TestCase):
    def test_examples(self):
        for secs, n in [
            (300, 1),
            (480, 1),
            (481, 2),
            (900, 2),
            (970, 3),
            (1260, 3),
            (1800, 4),
            (2400, 5),
            (3600, 8),
        ]:
            with self.subTest(secs=secs):
                self.assertEqual(len(split_frames(secs)), n)
        self.assertEqual(
            split_frames(1260), [(0, 12600), (12600, 25200), (25200, 37800)]
        )
        self.assertEqual(len(split_frames("480.000001")), 2)

    def test_alignment(self):
        for ticks in range(1, 250000, 173):
            splits = split_frames(Decimal(ticks) / 100)
            self.assertEqual(splits[0][0], 0)
            self.assertEqual(splits[-1][1], (ticks * 30 + 99) // 100)
            self.assertTrue(
                all(left[1] == right[0] for left, right in itertools.pairwise(splits))
            )
            sizes = [b - a for a, b in splits]
            self.assertTrue(0 < min(sizes) <= max(sizes) <= 14400)
            self.assertLessEqual(max(sizes) - min(sizes), 1)

    def test_bad_durations(self):
        for value in ("0", "-0.01", "NaN", "Infinity"):
            with self.assertRaises(StudioError):
                split_frames(value)

    def test_heading(self):
        self.assertEqual(heading("NIGHT'S 100%", "")[0][0], "NIGHT'S 100%")
        self.assertEqual(len(heading("MineCraft but", "diamonds disappear")), 2)
        for one, two in (("  ", "Second"), ("X" * 100, ""), ("👾", "")):
            with self.assertRaises(StudioError):
                heading(one, two)

    def test_links(self):
        expected = "https://www.youtube.com/watch?v=A34-567_901"
        for u in (
            "https://youtu.be/A34-567_901?si=test",
            "https://youtube.com/shorts/A34-567_901",
            "https://m.youtube.com/watch?v=A34-567_901&list=foo",
            expected,
        ):
            self.assertEqual(youtube_url(u), expected)
        for invalid in (
            "file:///path",
            "https://www.youtube.com.evil.test/watch?v=A34-567_901",
            "https://www.youtube.com/playlist?list=abc",
            "https://youtube.com/@some_channel",
            "https://user@youtu.be/A34-567_901",
            "https://youtu.be/short",
            "--get-title",
        ):
            with self.assertRaises(StudioError):
                youtube_url(invalid)

    def test_single_video_only_no_caption_flags(self):
        with patch(
            "minecraft_studio.media.source.binary", side_effect=lambda v: f"/tools/{v}"
        ):
            args = source.download_args(
                "https://youtu.be/00000000000?list=AB", Path(".")
            )
        for a in [
            "--no-write-auto-subs",
            "--no-write-subs",
            "--no-embed-subs",
            "--no-playlist",
            "--ignore-config",
        ]:
            self.assertIn(a, args)
        self.assertEqual(
            args[args.index("-f") + 1], "bv*[height<=720]+ba/b[height<=720]"
        )
        self.assertIn("res:720,fps:30,codec:h264", args)
        self.assertNotIn("list=", args[-1])
        self.assertEqual(args[-1], "https://www.youtube.com/watch?v=00000000000")

    def test_credit_and_publication(self):
        j = Job("sample.mp4", "Heading", "second", "@person", total=3)
        self.assertIn("PART 1/3", j.caption(1))
        self.assertIn("@person", j.caption(2))
        j.status = "Ready"
        j.parts = [{"posted": False} for _ in range(3)]
        with self.assertRaises(StudioError):
            mark_posted(j, 1)
        mark_posted(j, 0)
        with self.assertRaises(StudioError):
            mark_posted(j, 0)
        self.assertEqual(j.next_part, 1)
        mark_posted(j, 1)
        mark_posted(j, 2)
        self.assertEqual(j.status, "Posted")
        self.assertIsNone(j.next_part)

    def test_empty_source_caption(self):
        j = Job("sample.mp4", "One", "", "", total=1)
        self.assertNotIn("PART", j.caption(1))
        self.assertNotIn("Original creator", j.caption(1))

    def test_bitrate_and_limits(self):
        self.assertLess(
            (renderer.rate_limit(14400, True) + 160) * 1000 * 480 / 8, 285_000_000
        )
        self.assertGreater(
            renderer.rate_limit(3000, True), renderer.rate_limit(14400, True)
        )
        self.assertEqual(settings.MAX_BYTES, 300_000_000)

    def test_state_recovery(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Store(Path(temp) / "data.db")
            j = Job("src", "Text", status="Working")
            store.save(j)
            self.assertEqual(store.load()[0].status, "Paused")
            j.archived = True
            store.save(j)
            self.assertEqual(store.load(), [])
            self.assertEqual(len(store.load(history=True)), 1)


def fixture(path, seconds=6, audio=True, size="320x180", rate=24, pattern="testsrc2"):
    cmd = [
        binary("ffmpeg"),
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"{pattern}=size={size}:rate={rate}:duration={seconds}",
    ]
    if audio:
        cmd += [
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=400:duration={seconds}:sample_rate=48000",
            "-c:a",
            "aac",
        ]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, check=True, creationflags=tools.NO_WINDOW)


class VideoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="Studio check - ")
        self.base = Path(self.tmp.name)
        self.source = self.base / "Test #01's 100% clip.mp4"
        self.store = Store(self.base / "history.db")
        self.j = Job(str(self.source), "Test's 100%", "NOW: 1/3", "@Creator", crop=True)
        self.events = []

    def tearDown(self):
        self.tmp.cleanup()

    def fire(self, j=None, stop=lambda: False):
        return run_job(
            j or self.j,
            self.base,
            self.store,
            lambda *args: self.events.append(args),
            stop,
        )

    def test_preview_and_flash(self):
        fixture(self.source, pattern="color")
        self.j.total = 2
        self.assertTrue(preview_bytes(self.j, self.source).startswith(b"\x89PNG"))
        self.fire()
        self.assertEqual(self.j.status, "Ready", self.j.error)
        out = Path(self.j.folder) / self.j.parts[0]["file"]
        self.assertEqual(int(probe(out)["video"]["nb_frames"]), 180)
        # Recover and count yellow title pixels in the top band on both sides of 5 s.
        counts = []
        for t in (4.95, 5.10):
            data = subprocess.check_output(
                [
                    binary("ffmpeg"),
                    "-v",
                    "error",
                    "-ss",
                    str(t),
                    "-i",
                    str(out),
                    "-frames:v",
                    "1",
                    "-vf",
                    "crop=1080:130:0:426",
                    "-pix_fmt",
                    "rgb24",
                    "-f",
                    "rawvideo",
                    "-",
                ],
                creationflags=tools.NO_WINDOW,
            )
            counts.append(
                sum(
                    r > 224 and g > 211 and b < 114
                    for r, g, b in zip(data[0::3], data[1::3], data[2::3], strict=True)
                )
            )
        self.assertGreater(counts[0], counts[1] + 1200)

    def test_multipart_pause_resume_and_validate(self):
        fixture(self.source, 6, True, rate=12)
        with patch.object(rules, "MAX_SECONDS", 2):
            self.fire(stop=lambda: len(self.j.parts) == 1)
            self.assertEqual(self.j.status, "Paused", self.j.error)
            first = Path(self.j.folder) / self.j.parts[0]["file"]
            stamp = first.stat().st_mtime_ns
            resumed = self.store.load()[0]
            self.fire(resumed)
            self.assertEqual(resumed.status, "Ready", resumed.error)
            self.assertEqual(len(resumed.parts), 3)
            self.assertEqual(first.stat().st_mtime_ns, stamp)
            for i, part in enumerate(resumed.parts, 1):
                f = first.parent / part["file"]
                self.assertEqual(probe(f)["video"]["nb_frames"], "60")
                self.assertIn(f"PART {i}/3", part["caption"])
                self.assertIn("@Creator", f.with_suffix(".txt").read_text("utf8"))
                self.assertEqual(validate(f, 60, True)["seconds"], 2)
                with (
                    patch.object(inspection, "MAX_BYTES", 10),
                    self.assertRaises(StudioError),
                ):
                    validate(f, 60, True)
            self.assertEqual(
                json.loads((first.parent / "parts.json").read_text("utf8"))["total"], 3
            )
            self.fire(resumed)
            self.assertEqual(first.stat().st_mtime_ns, stamp)

    def test_changed_source(self):
        fixture(self.source, 2)
        with patch.object(rules, "MAX_SECONDS", 1):
            self.fire(stop=lambda: len(self.j.parts) == 1)
            self.source.touch()
            self.fire()
            self.assertEqual(self.j.status, "Error")
            self.assertIn("changed", self.j.error)

    def test_no_audio_portrait(self):
        fixture(self.source, 1.25, False, "180x320")
        self.j.crop = False
        self.fire()
        self.assertEqual(self.j.status, "Ready", self.j.error)
        info = probe(Path(self.j.folder) / self.j.parts[0]["file"])
        self.assertFalse(info["audio"])
        self.assertEqual(
            (info["video"]["width"], info["video"]["height"]), (1080, 1920)
        )
        self.assertEqual(int(info["video"]["nb_frames"]), 38)

    def test_subtitle_track_not_exported(self):
        fixture(self.source, 1)
        vtt = self.base / "sample.srt"
        vtt.write_text(
            "1\n00:00:00,000 --> 00:00:00,700\nWORDS THAT MUST BE IGNORED\n",
            encoding="utf-8",
        )
        muxed = self.base / "has-subs.mkv"
        subprocess.run(
            [
                binary("ffmpeg"),
                "-v",
                "error",
                "-i",
                str(self.source),
                "-i",
                str(vtt),
                "-map",
                "0",
                "-map",
                "1",
                "-c",
                "copy",
                str(muxed),
            ],
            creationflags=tools.NO_WINDOW,
            check=True,
        )
        self.j.source = str(muxed)
        self.fire()
        self.assertEqual(self.j.status, "Ready", self.j.error)
        self.assertNotIn("WORDS THAT MUST", self.j.parts[0]["caption"])
        self.assertEqual(
            [
                s["codec_type"]
                for s in probe(Path(self.j.folder) / self.j.parts[0]["file"])["streams"]
            ],
            ["video", "audio"],
        )

    def test_corrupt_input_stops(self):
        self.source.write_bytes(b"bad movie")
        self.fire()
        self.assertEqual(self.j.status, "Error")
        self.assertFalse(self.j.parts)

    def test_bad_heading_stops_before_download(self):
        self.j.source = "https://www.youtube.com/watch?v=A34-567_901"
        self.j.first = "   "
        with patch.object(pipeline, "get_input") as get:
            self.fire()
            get.assert_not_called()
        self.assertIn("heading", self.j.error)

    def test_oversize_retries_never_release(self):
        fixture(self.source, 0.4)
        rates = []

        def fake(cmd, work, callback):
            rates.append(cmd[cmd.index("-maxrate") + 1])
            (work / "video.mp4").write_bytes(b"x" * 1024)

        with (
            patch.object(renderer, "MAX_BYTES", 100),
            patch.object(renderer, "TARGET_BYTES", 90),
            patch.object(renderer, "run_progress", fake),
        ):
            self.fire()
        self.assertEqual(len(set(rates)), 3)
        self.assertEqual(self.j.status, "Error")
        self.assertFalse(self.j.parts)
        self.assertFalse(list(Path(self.j.folder).glob("*.mp4")))


if __name__ == "__main__":
    unittest.main()
