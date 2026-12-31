"""The private editor can choose a directory. Static decks never open a socket."""
import http.client
import json
from pathlib import Path
from queue import Queue
import sys
import tempfile
import threading
from unittest import TestCase, mock
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import folder_picker
import preferences
import startup


class Chooser(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.page = startup.write_editor(self.root / "editor", preferences.DEFAULT_PREFERENCES)
        self.html = self.page.read_text(encoding="utf8")
        self.assertNotIn("fetch(", self.html)
        self.assertNotIn("connect-src", self.html)
        self.assertIn('id="browse-folder" hidden', self.html)
        ready = Queue()
        self.thread = threading.Thread(target=folder_picker.serve, args=(self.html,),
                                       kwargs={"ready":ready.put,"idle":6}, daemon=True)
        self.thread.start()
        self.url = urlsplit(ready.get(timeout=5))
        self.headers = {"Origin":"http://" + self.url.netloc, "X-Slides-Settings":"1"}

    def request(self, method, endpoint="", headers=None, body=None):
        conn = http.client.HTTPConnection(self.url.hostname, self.url.port, timeout=3)
        try:
            conn.request(method, endpoint if endpoint.startswith("/") else self.url.path + endpoint,
                         headers=self.headers if headers is None else headers, body=body)
            res = conn.getresponse()
            return res.status, res.read()
        finally:
            conn.close()

    def tearDown(self):
        if self.thread.is_alive():
            self.request("POST","close")
            self.thread.join(timeout=5)
        self.assertFalse(self.thread.is_alive())

    def test_private_editor_only(self):
        self.assertEqual(self.url.hostname, "127.0.0.1")
        status, body = self.request("GET")
        self.assertEqual(status, 200)
        self.assertIn(b"connect-src 'self'",body)
        self.assertIn(b'fetch(action',body)
        self.assertIn(folder_picker.EDITOR_TITLE.encode(), body)
        self.assertNotIn(b"__EDITOR_TITLE__", body)
        self.assertIn(b'aria-busy', body)
        self.assertNotIn(self.url.path.encode(),body)
        for endpoint in ("/","playback.json","choose","../","/favicon.ico"):
            self.assertEqual(self.request("GET",endpoint)[0],404)
        with mock.patch.object(folder_picker, "native_dialog") as pick:
            for headers in ({}, {"Origin":self.headers["Origin"]},
                            {**self.headers,"Origin":"null"},
                            {**self.headers,"Host":"localhost"},
                            {**self.headers,"Origin":"https://example.org"}):
                self.assertEqual(self.request("POST","choose",headers)[0],403)
            self.assertEqual(self.request("POST","choose",body=b"ignored")[0],403)
            self.assertEqual(self.request("POST","/choose")[0],404)
            pick.assert_not_called()

    def test_select_cancel_failure_and_no_changes_to_disk(self):
        selected = str(self.root / "簡報 👋")
        with mock.patch.object(folder_picker,"native_dialog", side_effect=[selected, "", OSError()]) as pick:
            for value in (selected,""):
                code, data = self.request("POST","choose")
                self.assertEqual(code,200)
                self.assertEqual(json.loads(data), {"folder":value})
            self.assertEqual(self.request("POST","choose")[0],503)
            self.assertEqual(pick.call_args_list, [mock.call(""),mock.call(selected),mock.call(selected)])
        self.assertFalse(Path(selected).exists())
        self.assertEqual(self.page.read_text(encoding="utf8"),self.html)

    def test_reload_and_close(self):
        self.assertEqual(self.request("POST","close")[0],204)
        self.assertEqual(self.request("GET")[0],200)
        self.assertEqual(self.request("POST","close")[0],204)
        self.thread.join(timeout=5)
        self.assertFalse(self.thread.is_alive())

    def test_one_dialog_at_a_time(self):
        started = threading.Event()
        finish = threading.Event()
        def pick(initial):
            started.set()
            finish.wait(3)
            return ""
        with mock.patch.object(folder_picker,"native_dialog",side_effect=pick):
            first = threading.Thread(target=self.request,args=("POST","choose"))
            first.start()
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(self.request("POST","choose")[0],409)
            finally:
                finish.set()
                first.join(3)


class Native(TestCase):
    def test_mac_path_kept_as_data(self):
        with tempfile.TemporaryDirectory(prefix="測試 O'Neil ") as folder:
            result = mock.Mock(stdout=(folder+"\n").encode())
            with mock.patch.object(sys,"platform","darwin"), \
                 mock.patch.object(folder_picker.subprocess,"run",return_value=result) as run:
                self.assertEqual(folder_picker.native_dialog(folder),folder)
                command = run.call_args.args[0]
                self.assertEqual(command[:3],["/usr/bin/osascript","-l","JavaScript"])
                self.assertEqual(Path(command[3]), ROOT / "scripts/macos_picker.js")
                self.assertTrue(Path(command[3]).is_file())
                self.assertEqual(command[-1],folder)
                self.assertNotIn("shell",run.call_args.kwargs)

    def test_mac_chooser_does_not_access_private_folder(self):
        with mock.patch.object(sys,"platform","darwin"), \
             mock.patch.object(Path,"is_dir",side_effect=AssertionError("unexpected filesystem access")), \
             mock.patch.object(folder_picker.subprocess,"run",return_value=mock.Mock(stdout=b"")) as run:
            self.assertEqual(folder_picker.native_dialog("/Users/Name/Desktop/Slides"),"")
            self.assertEqual(run.call_args.args[0][-1],"/Users/Name/Desktop/Slides")
            run.return_value.stdout = b"relative"
            with self.assertRaises(ValueError):
                folder_picker.native_dialog()

    def test_chooser_uses_only_active_browser_editor_as_owner(self):
        user = mock.Mock()
        handle = (1 << 33) + 5 if sys.maxsize > 2**32 else 5
        user.GetForegroundWindow.return_value = handle
        def write(value):
            def fill(hwnd, buffer, size):
                self.assertEqual(hwnd.value, handle)
                buffer.value = value
            return fill
        user.GetClassNameW.side_effect = write("Chrome_WidgetWin_1")
        user.GetWindowTextW.side_effect = write(folder_picker.EDITOR_TITLE + " - Google Chrome")
        self.assertEqual(folder_picker.editor_window(user), handle)
        user.GetWindowTextW.side_effect = write("Other tab - Google Chrome")
        self.assertIsNone(folder_picker.editor_window(user))
        user.GetClassNameW.side_effect = write("Notepad")
        user.GetWindowTextW.side_effect = write(folder_picker.EDITOR_TITLE)
        self.assertIsNone(folder_picker.editor_window(user))
        user.GetForegroundWindow.return_value = None
        self.assertIsNone(folder_picker.editor_window(user))

    def test_no_directory_or_auto_save_on_cancel(self):
        with mock.patch.object(folder_picker.subprocess,"run",return_value=mock.Mock(stdout=b"")):
            self.assertEqual(folder_picker.native_dialog(),"")
        with mock.patch.object(folder_picker.subprocess,"run",return_value=mock.Mock(stdout=b"relative")):
            with self.assertRaises(ValueError):
                folder_picker.native_dialog()

    def test_session_expires_even_without_pagehide(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)/"empty"
            page = startup.write_editor(root,preferences.DEFAULT_PREFERENCES)
            served = []
            folder_picker.serve(page.read_text(encoding="utf8"),ready=served.append,idle=.01)
            url = urlsplit(served[0])
            conn = http.client.HTTPConnection(url.hostname, url.port, timeout=.5)
            try:
                with self.assertRaises(OSError):
                    conn.request("GET",url.path)
            finally:
                conn.close()
