"""Offline integration tests. All provider traffic is simulated at the HTTP layer."""

import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from test_pipeline import fixture

from minecraft_studio.core.errors import StudioError
from minecraft_studio.core.models import Job
from minecraft_studio.core.store import Store
from minecraft_studio.media import inspection, source, tools
from minecraft_studio.publishing.client import Account, Refused, Stopped, Zernio
from minecraft_studio.publishing.workflow import Clip, check_post, pending, publish
from minecraft_studio.ui.direct import Connect, Review, run_task
from minecraft_studio.ui.theme import setup_app
from minecraft_studio.ui.window import StudioWindow

KEY = "sk_" + "3a" * 32
ACC = Account("a001", "@sample")
LIMITS = {
    "platform": "tiktok",
    "canPostMore": True,
    "creator": {"nickname": "Sample"},
    "postingLimits": {
        "maxVideoDurationSec": 600,
        "interactionSettings": {
            "allow_comment": {"enabled": True},
            "allow_duet": {"enabled": False},
            "allow_stitch": {"enabled": True},
        },
    },
    "privacyLevels": [
        {"value": "PUBLIC_TO_EVERYONE", "label": "Public"},
        {"value": "SELF_ONLY", "label": "Only me"},
    ],
    "commercialContentTypes": [
        {"value": "none", "label": "No commercial content"},
        {"value": "brand_content", "label": "Partner"},
    ],
}
OPTIONS = {
    "privacyLevel": "PUBLIC_TO_EVERYONE",
    "commercialContentType": "none",
    "allowComment": True,
    "allowDuet": False,
    "allowStitch": False,
    "contentPreviewConfirmed": True,
    "expressConsentGiven": True,
}


def noop(*args):
    pass


class FakeWire:
    """One HTTPS connection per operation, with credential isolation assertions."""

    def __init__(self):
        self.requests = []
        self.sent = []
        self.responses = []
        self.blocks = []
        self.posts = []
        self.state = "published"
        self.statuses = []
        self.reject = None
        self.lose_reply = False
        self.account = ACC.id
        self.limits = LIMITS

    def __call__(self, host, timeout):
        self.host = host
        self.headers = {}
        self.data = None
        self.buffer = bytearray()
        return self

    def request(self, method, path, body, headers):
        assert self.host == "api.zernio.com"
        assert headers["Authorization"] == "Bearer " + KEY
        assert path.startswith("/v2/")
        self.headers = headers
        if body:
            self.data = json.loads(body)
        self.requests.append((method, path))
        self.path = path

    def putrequest(self, method, path, skip_accept_encoding):
        assert self.host == "upload.example.org"
        assert method == "PUT" and path == "/example?signature=temporary"
        self.requests.append((method, path))
        self.path = path

    def putheader(self, name, value):
        self.headers[name] = value

    def endheaders(self):
        assert set(self.headers) == {"Content-Length", "Content-Type"}
        assert self.headers["Content-Type"] == "video/mp4"

    def send(self, data):
        self.blocks.append(len(data))
        self.buffer.extend(data)

    def close(self):
        pass

    def reply(self, body, code=200):
        r = Mock()
        r.status = code
        r.read.return_value = json.dumps(body).encode()
        return r

    def getresponse(self):
        path = self.path
        if path.startswith("/v2/accounts?"):
            row = {
                "id": ACC.id,
                "platform": "tiktok",
                "username": "sample",
                "status": "connected",
                "isActive": True,
            }
            if "cursor=next" in path:
                return self.reply({"data": [row], "pagination": {}})
            return self.reply(
                {
                    "data": [dict(row, id="other", needsReconnection=True)],
                    "pagination": {"nextCursor": "next"},
                }
            )
        if path == "/v2/accounts/a001/publishing-limits?mediaType=video":
            return self.reply(self.limits)
        if path == "/v2/media/uploads":
            assert self.headers["Idempotency-Key"]
            assert self.data["contentType"] == "video/mp4"
            return self.reply(
                {
                    "id": "m1",
                    "uploadUrl": "https://upload.example.org/example?signature=temporary",
                    "url": "https://media.example.org/test",
                },
                201,
            )
        if path.startswith("/example?"):
            assert len(self.buffer) == int(self.headers["Content-Length"])
            self.sent.append(bytes(self.buffer))
            return self.reply({})
        if path == "/v2/media/uploads/m1/complete":
            return self.reply(
                {
                    "id": "m1",
                    "status": "completed",
                    "url": "https://media.example.org/test",
                }
            )
        if path == "/v2/posts":
            assert self.headers["Idempotency-Key"] == self.data["externalId"]
            if self.reject:
                return self.reply(
                    {"error": {"code": "bad_response", "message": KEY}}, self.reject
                )
            self.posts.append(self.data)
            if self.lose_reply:
                raise TimeoutError
            return self.reply(
                {"id": "p" + str(len(self.posts)), "status": "scheduled"}, 202
            )
        if path.startswith("/v2/posts?"):
            ref = self.posts[-1]["externalId"]
            assert "externalId=" + ref in path
            return self.reply({"data": [{"externalId": ref, "id": "p1"}]})
        if path.startswith("/v2/posts/p"):
            return self.reply(
                {
                    "id": path.split("/")[-1],
                    "platforms": [
                        {
                            "platform": "tiktok",
                            "accountId": self.account,
                            "status": self.statuses.pop(0)
                            if self.statuses
                            else self.state,
                        }
                    ],
                }
            )
        raise AssertionError(path)


class PublisherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        setup_app(cls.app)
        cls.folder = tempfile.TemporaryDirectory()
        cls.file = Path(cls.folder.name) / "test.mp4"
        fixture(
            cls.file,
            seconds=3.2,
            audio=False,
            size="1080x1920",
            rate=30,
            pattern="smptebars",
        )

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.store = Store(self.base / "history.sqlite3")
        self.job = Job(
            "test.mp4",
            "Heading",
            "Test",
            "@creator",
            folder=str(self.base),
            total=2,
            status="Ready",
            duration="6.4",
        )
        for i in range(2):
            file = self.base / f"part-0{i + 1}-of-02.mp4"
            shutil.copy2(self.file, file)
            self.job.parts.append(
                {
                    "number": i + 1,
                    "file": file.name,
                    "bytes": file.stat().st_size,
                    "seconds": 3.2,
                    "posted": False,
                    "start_frame": 96 * i,
                    "end_frame": 96 * (i + 1),
                    "caption": self.job.caption(i + 1),
                }
            )
        self.store.save(self.job)
        self.clips = [Clip.load(self.job, i) for i in range(2)]
        self.stop = threading.Event()
        self.wire = FakeWire()
        mock = patch(
            "minecraft_studio.publishing.client.http.HTTPSConnection", self.wire
        )
        mock.start()
        self.addCleanup(mock.stop)
        self.api = Zernio(KEY)

    def send(self, options=OPTIONS):
        return publish(self.api, ACC, self.store, self.clips, options, noop, self.stop)

    def reload_status(self, acc=ACC):
        job = self.store.load()[0]
        check_post(self.api, acc, self.store, job, 0, noop, self.stop)
        return job

    def test_schedule(self):
        self.assertEqual(
            publish(
                self.api,
                ACC,
                self.store,
                self.clips,
                OPTIONS,
                noop,
                self.stop,
                4102444800,
                15,
            ),
            2,
        )
        self.assertEqual(
            [p["scheduledFor"] for p in self.wire.posts],
            ["2100-01-01T00:00:00Z", "2100-01-01T00:15:00Z"],
        )
        self.assertFalse(any("publishNow" in p for p in self.wire.posts))
        job = self.store.load()[0]
        self.assertTrue(all(pending(p) and not p["posted"] for p in job.parts))
        with self.assertRaises(StudioError):
            self.send()
        self.assertEqual(len(self.wire.sent), 2)
        self.assertEqual(self.reload_status().next_part, 1)

    def test_past_time(self):
        with self.assertRaises(StudioError):
            publish(self.api, ACC, self.store, self.clips, OPTIONS, noop, self.stop, 1)
        self.assertFalse(self.wire.sent)

    def test_session_and_sequential_complete(self):
        self.assertEqual(self.api.accounts(self.stop), [ACC])
        self.clips[0].caption = "Edited title\nPART 1/2\n@creator"
        self.assertEqual(self.send(), 2)
        self.assertEqual(self.wire.sent, [self.file.read_bytes()] * 2)
        self.assertEqual(self.store.load()[0].status, "Posted")
        self.assertEqual(
            self.wire.posts[0]["platforms"],
            [{"platform": "tiktok", "accountId": ACC.id, "platformOptions": OPTIONS}],
        )
        self.assertEqual(self.wire.posts[0]["content"], self.clips[0].caption)
        self.assertIn("2/2", self.wire.posts[1]["content"])
        self.assertTrue(self.wire.posts[0]["publishNow"])
        self.assertNotEqual(
            self.wire.posts[0]["externalId"], self.wire.posts[1]["externalId"]
        )
        self.assertEqual(self.wire.requests[7], ("GET", "/v2/posts/p1"))
        self.assertIn("publishing-limits", self.wire.requests[8][1])
        self.assertEqual(
            self.clips[0].path.with_suffix(".txt").read_text("utf8"),
            self.clips[0].caption,
        )
        self.assertNotIn("delivery", (self.base / "parts.json").read_text())
        for f in self.base.iterdir():
            self.assertNotIn(KEY.encode(), f.read_bytes())
            self.assertNotIn(b"signature=temporary", f.read_bytes())
            self.assertNotIn(b"media.example.org", f.read_bytes())
        with self.assertRaises(StudioError):
            self.send()
        self.assertEqual(len(self.wire.sent), 2)

    def test_network_loss_then_find_no_reupload(self):
        self.wire.lose_reply = True
        with self.assertRaisesRegex(StudioError, "no confirmed result"):
            self.send()
        self.assertTrue(pending(self.store.load()[0].parts[0]))
        with self.assertRaises(StudioError):
            self.send()
        self.assertEqual(self.reload_status().next_part, 1)
        self.assertEqual(len(self.wire.posts), 1)
        self.assertEqual(len(self.wire.sent), 1)

    def test_pending_reopen_wait_for_correct_account(self):
        self.wire.state = "uploading"
        with (
            patch.object(self.stop, "wait", return_value=False),
            self.assertRaisesRegex(StudioError, "Still pending"),
        ):
            self.send()
        self.assertEqual(len(self.wire.posts), 1)
        self.assertTrue(pending(self.store.load()[0].parts[0]))
        with self.assertRaisesRegex(StudioError, "Select the TikTok"):
            self.reload_status(Account("a002", "@other"))
        self.wire.account = "a002"
        self.wire.state = "published"
        with self.assertRaisesRegex(StudioError, "verify"):
            self.reload_status()
        self.wire.account = ACC.id
        self.assertEqual(self.reload_status().next_part, 1)
        self.assertEqual(len(self.wire.posts), 1)

    def test_error_stops_before_part_two(self):
        self.wire.state = "failed"
        with self.assertRaisesRegex(StudioError, "failed"):
            self.send()
        self.assertFalse(pending(self.job.parts[0]))
        self.assertEqual(len(self.wire.sent), 1)
        self.assertEqual(self.store.load()[0].next_part, 0)
        self.assertNotIn("delivery", self.job.parts[1])

    def test_refusal_redacts_and_allows_new_review(self):
        self.wire.reject = 403
        with self.assertRaises(Refused) as exc:
            self.send()
        self.assertNotIn(KEY, str(exc.exception))
        self.assertFalse(pending(self.job.parts[0]))
        self.assertEqual(self.job.parts[0]["delivery"]["phase"], "refused")
        self.wire.reject = 409
        with self.assertRaises(StudioError):
            self.send()
        self.assertTrue(pending(self.job.parts[0]))

    def test_consent_limits_and_mutation_guard(self):
        for overrides in [
            {"privacyLevel": ""},
            {"allowDuet": True},
            {"expressConsentGiven": False},
            {"contentPreviewConfirmed": False},
            {"privacyLevel": "SELF_ONLY", "commercialContentType": "brand_content"},
        ]:
            with self.assertRaises(StudioError):
                self.send(dict(OPTIONS, **overrides))
        self.wire.limits = dict(LIMITS, canPostMore=False)
        with self.assertRaises(StudioError):
            self.send()
        self.wire.limits = LIMITS
        self.clips[0].path.write_bytes(b"changed")
        with self.assertRaisesRegex(StudioError, "changed"):
            self.send()
        self.assertFalse(self.wire.posts or self.wire.sent)

    def test_stop_mid_transfer_and_chunk_sizes(self):
        c = self.clips[0]
        content = os.urandom(2200000)
        c.path.write_bytes(content)
        c.part["bytes"] = len(content)
        c = Clip.load(self.job, 0)

        def interrupt(stage, progress):
            if progress > 0:
                self.stop.set()

        with self.assertRaises(Stopped):
            self.api.upload(c, interrupt, self.stop)
        self.assertEqual(self.wire.blocks, [1048576])
        self.assertFalse(self.wire.sent or self.wire.posts)

    def test_qt_connect_review_edit_and_post(self):
        w = StudioWindow(self.store, self.base)
        self.addCleanup(w.close)
        w.show()
        w.set_page(1)
        p = w.posts
        p.direct.alert = Mock()
        con = Connect(w, p.direct)
        con.key.setText(KEY)
        con.load.click()
        con.apply.click()
        self.assertEqual(p.direct.account, ACC)
        self.assertFalse(self.wire.sent)

        def approve():
            dlg = self.app.activeModalWidget()
            if not isinstance(dlg, Review):
                QTimer.singleShot(5, approve)
                return
            dlg.scope.setCurrentIndex(1)
            dlg.timing.setCurrentIndex(1)
            self.schedule_controls = dlg.when.isVisible() and dlg.spacing.isVisible()
            dlg.timing.setCurrentIndex(0)
            dlg.text.setPlainText("new post one")
            dlg.privacy.setCurrentIndex(1)
            self.observations = [
                dlg.agree.isEnabled(),
                dlg.post.isEnabled(),
                dlg.toggles["allowDuet"].isEnabled(),
            ]
            dlg.next.click()
            dlg.agree.click()
            self.observations.append(dlg.post.isEnabled())
            dlg.text.setPlainText("new post two")
            self.observations.append(dlg.post.isEnabled())
            dlg.agree.click()
            if dlg.post.isEnabled():
                dlg.post.click()
            else:
                dlg.reject()

        QTimer.singleShot(5, approve)
        p.send.click()
        self.assertTrue(self.schedule_controls)
        self.assertEqual(self.observations, [False, False, False, True, False])
        self.assertEqual(
            [q["content"] for q in self.wire.posts], ["new post one", "new post two"]
        )
        self.assertEqual(self.store.load()[0].status, "Posted")
        self.assertFalse(p.send.isEnabled())
        self.assertFalse(p.mark.isEnabled())

    def test_tiktok_limit_deferred(self):
        with (
            patch.object(
                self.api,
                "request",
                return_value={
                    "id": "p1",
                    "platforms": [
                        {
                            "accountId": "a001",
                            "platform": "tiktok",
                            "status": "pending",
                            "deferral": {"reason": "tiktok_daily_cap"},
                        }
                    ],
                },
            ),
            self.assertRaisesRegex(StudioError, "daily limit"),
        ):
            self.api.status("p1", ACC)

    def test_no_secret_in_caption(self):
        self.clips[0].caption = KEY
        with self.assertRaisesRegex(StudioError, "API key"):
            self.send()
        self.assertFalse(self.wire.sent or self.wire.posts)

    def test_qt_worker_safe_error(self):
        with self.assertRaisesRegex(StudioError, "Unexpected response") as caught:
            run_task(
                None,
                "Checking",
                lambda progress, stop: (_ for _ in ()).throw(ValueError(KEY)),
            )
        self.assertNotIn(KEY, str(caught.exception))


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.src = self.base / "source"
        self.src.mkdir()
        self.job = Job("https://youtu.be/00000000000", "Heading")

    def test_packaged_command_no_self_extractor(self):
        runtime = self.base / "runtime"
        with patch.object(tools, "ROOT", self.base):
            runtime.mkdir()
            with self.assertRaisesRegex(StudioError, "component"):
                tools.downloader()
            for name in (
                "python.exe",
                "unicodedata.pyd",
                "yt_dlp/__main__.py",
                "yt_dlp_ejs/__init__.py",
                "certifi/cacert.pem",
            ):
                f = runtime / name
                f.parent.mkdir(exist_ok=True)
                f.touch()
            self.assertEqual(
                tools.downloader(),
                [str(runtime / "python.exe"), "-B", "-I", "-m", "yt_dlp"],
            )

    def test_finished_file_recovery(self):
        fixture(self.src / "source.mp4", 1)
        with patch("minecraft_studio.media.source.run_progress") as runner:
            path = source.get_input(self.job, self.base, noop)
            self.assertEqual(path, self.src / "source.mp4")
            runner.assert_not_called()

    def test_partial_and_runtime_error(self):
        (self.src / "source.mkv.part").write_bytes(b"unfinished")
        fixture(self.src / "source.f137.mp4", 1)
        with (
            patch(
                "minecraft_studio.media.source.run_progress",
                side_effect=StudioError(
                    "[PYI-15600:ERROR] Failed to extract unicodedata.pyd: decompression resulted in return code -1!"
                ),
            ),
            self.assertRaisesRegex(StudioError, "downloader could not start"),
        ):
            source.get_input(self.job, self.base, noop)
        self.assertTrue((self.src / "source.mkv.part").exists())

    def test_downloader_start_and_remux_offline(self):
        # Only this local test enables file:// to supply a generated fixture.
        local = self.base / "input.mp4"
        fixture(local, 1)
        args = source.download_args(self.job.source, self.src)
        self.assertNotIn("--enable-file-urls", args)
        # Local file URLs have no height metadata. Simulate the YouTube format list.
        metadata = self.base / "clip.info.json"
        metadata.write_text(
            json.dumps(
                {
                    "id": "clip",
                    "title": "clip",
                    "extractor": "youtube",
                    "extractor_key": "Youtube",
                    "formats": [
                        {
                            "format_id": str(h),
                            "height": h,
                            "ext": "mp4",
                            "url": (
                                local if h == 720 else self.base / "forbidden.mp4"
                            ).as_uri(),
                            "acodec": "aac",
                            "vcodec": "h264",
                        }
                        for h in (720, 1080)
                    ],
                }
            )
        )
        args[-2:] = ["--enable-file-urls", "--load-info-json", str(metadata)]
        subprocess.run(
            args,
            cwd=self.src,
            capture_output=True,
            check=True,
            timeout=40,
            creationflags=tools.NO_WINDOW,
        )
        self.assertTrue(inspection.probe(self.src / "source.mkv")["audio"])
