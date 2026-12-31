import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_new_recordings as cnr  # noqa: E402
import drive  # noqa: E402
from googleapiclient.errors import HttpError  # noqa: E402
from googleapiclient.http import HttpRequest  # noqa: E402


class CutOffAnswerTest(unittest.TestCase):
    def test_an_answer_cut_off_in_the_middle_is_asked_for_again(self):
        asked = []

        class Drive(BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(self.path)
                body = b'{"files": []}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body[:5] if len(asked) == 1 else body)

            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Drive)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        request = HttpRequest(drive.Connection(timeout=5, proxy_info=None), lambda resp, content: content,
                              f"http://127.0.0.1:{server.server_port}/files")
        request._sleep = lambda seconds: None
        self.assertEqual(request.execute(num_retries=drive.RETRIES), b'{"files": []}')
        self.assertEqual(len(asked), 2)


class DriveHiccupTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.multiple(cnr, STATE_FILE=self.root / "seen.json", RECORDINGS_DIR="",
                                               DOWNLOAD_DIR=self.root / "downloads", LOCAL_ONLY=True))

    def test_one_failed_download_skips_that_file_not_the_run(self):
        def download(service, file_id, dest):
            if file_id == "bad":
                raise HttpError(mock.Mock(status=503, reason="Backend Error"), b"")
            return Path(dest)

        items = [{"id": "bad", "name": "a.wav"}, {"id": "ok", "name": "b.wav"}]
        seen: set = set()
        with mock.patch.object(drive, "download_file", download), \
                mock.patch.object(cnr, "transcribe_with_segments", return_value=[]), \
                mock.patch.object(cnr, "describe", return_value={"_script": None}), \
                mock.patch.object(cnr, "notify_macos") as notify:
            processed = cnr.process_new(None, items, [], seen)
        self.assertEqual([p["file"]["id"] for p in processed], ["ok"])
        # No acknowledgement, including for successful downloads, before the index is written.
        self.assertEqual(seen, set())
        self.assertIn("a.wav", notify.call_args[0][1])


    def test_retry_after_indexing_keeps_same_name_recordings_separate(self):
        items = [{"id": key, "name": "take.wav"} for key in ("first", "second")]
        attempts = []

        def download(service, file_id, dest):
            attempts.append((file_id, dest))
            if len(attempts) == 1:
                raise TimeoutError()
            return dest

        self.enterContext(mock.patch.object(cnr, "gather_sources", return_value=(items, [], {})))
        self.enterContext(mock.patch.object(cnr, "load_context", return_value=({}, [], [], {})))
        self.enterContext(mock.patch.object(cnr, "send_heads_ups", return_value=[]))
        self.enterContext(mock.patch.object(drive, "download_file", download))
        self.enterContext(mock.patch.object(cnr, "transcribe_with_segments", return_value=[]))
        self.enterContext(mock.patch.object(cnr, "describe", side_effect=lambda *args: {"_script": None}))
        self.enterContext(mock.patch.object(cnr, "assign_sessions", return_value=([], {}, None)))
        self.enterContext(mock.patch.object(cnr, "notify_macos"))
        self.enterContext(mock.patch.object(cnr, "report"))
        index = self.enterContext(mock.patch.object(cnr, "write_index"))
        cnr.main()
        self.assertEqual(cnr.load_seen_state()["seen_ids"], ["second"])
        cnr.main()
        self.assertEqual(cnr.load_seen_state()["seen_ids"], ["first", "second"])
        cnr.main()
        self.assertEqual([key for key, _ in attempts], ["first", "second", "first"])
        self.assertEqual(attempts[0][1], attempts[2][1])
        self.assertNotEqual(attempts[0][1], attempts[1][1])
        self.assertEqual(index.call_count, 2)

    def test_failed_script_export_leaves_recording_pending(self):
        service = mock.Mock()
        export = service.files.return_value.export.return_value.execute
        export.side_effect = TimeoutError()
        script = {"id": "script", "name": "script", "mimeType": "application/vnd.google-apps.document"}
        items = [{"id": key, "name": key, "path": self.root / key} for key in ("one.wav", "two.wav")]
        for item in items:
            item["path"].write_bytes(b"x")
        with mock.patch.object(cnr, "transcribe_with_segments", return_value=[]), \
                mock.patch.object(cnr, "describe", side_effect=[{"_script": script}, {"_script": None}]), \
                mock.patch.object(cnr, "notify_macos") as notify:
            processed = cnr.process_new(service, items, [], set())
        export.assert_called_once_with(num_retries=3)
        self.assertEqual([p["file"]["id"] for p in processed], ["two.wav"])
        self.assertIn("one.wav", notify.call_args.args[1])

    def test_drive_client_retries_each_chunk(self):
        with mock.patch.object(drive, "MediaIoBaseDownload") as downloader:
            chunk = downloader.return_value.next_chunk
            chunk.side_effect = [(None, False), (None, True)]
            drive.download_file(mock.Mock(), "item", self.root / "out.wav")
        self.assertEqual(chunk.call_args_list, [mock.call(num_retries=3)] * 2)

    def test_interrupted_run_keeps_complete_downloads_only(self):
        item = {"id": "a", "name": "a.wav", "size": "5"}
        target = self.root / "downloads" / "by-id" / cnr.recording_key("a") / "a.wav"

        def client(fh, request):
            def next_chunk(num_retries):
                fh.write(b"sound")
                if lost:
                    raise TimeoutError()
                return None, True
            return mock.Mock(next_chunk=next_chunk)

        self.enterContext(mock.patch.object(cnr, "transcribe_with_segments", return_value=[]))
        self.enterContext(mock.patch.object(cnr, "describe", side_effect=lambda *args: {"_script": None}))
        self.enterContext(mock.patch.object(cnr, "notify_macos"))
        with mock.patch.object(drive, "MediaIoBaseDownload", side_effect=client) as downloader:
            lost = True
            self.assertEqual(cnr.process_new(mock.Mock(), [item], [], set()), [])
            self.assertFalse(target.exists())
            lost = False
            for _ in range(2):  # the second run was interrupted before the index was written
                self.assertEqual(len(cnr.process_new(mock.Mock(), [item], [], set())), 1)
            self.assertEqual(downloader.call_count, 2)
        self.assertEqual(target.read_bytes(), b"sound")


if __name__ == "__main__":
    unittest.main()
