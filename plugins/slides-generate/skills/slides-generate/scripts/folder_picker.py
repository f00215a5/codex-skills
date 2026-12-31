"""Short-lived local folder chooser for one settings page. Python 3.9+."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import destination

IDLE_SECONDS = 15 * 60
EDITOR_TITLE = "互動簡報與講稿｜簡報設定"


def editor_window(user):
    """Only the active settings tab can own the picker. Never accept an HWND over HTTP."""
    import ctypes as c

    user.GetForegroundWindow.restype = c.c_void_p
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return None
    name = c.create_unicode_buffer(128)
    user.GetClassNameW(c.c_void_p(hwnd), name, len(name))
    if name.value not in ("Chrome_WidgetWin_1", "MozillaWindowClass"):
        return None
    name.value = ""
    user.GetWindowTextW(c.c_void_p(hwnd), name, len(name))
    return hwnd if EDITOR_TITLE in name.value else None


def windows_dialog(initial):
    """Run the system IFileOpenDialog in a dedicated STA with no console owner."""
    import ctypes as c
    from uuid import UUID

    user = c.WinDLL("user32")
    if hasattr(user, "SetThreadDpiAwarenessContext"):
        user.SetThreadDpiAwarenessContext(c.c_void_p(-4))  # per-monitor v2, picker thread only
    owner = editor_window(user)
    ole = c.WinDLL("ole32")
    shell = c.WinDLL("shell32")
    ptr = c.c_void_p
    ref = c.byref

    def guid(value):
        return (c.c_byte * 16).from_buffer_copy(UUID(value).bytes_le)

    def check(hr):
        if hr < 0:
            raise OSError(f"Folder picker HRESULT {hr & 0xffffffff:#x}")

    def call(obj, index, *types):
        # COM methods use the interface vtable, starting with IUnknown (0..2).
        address = c.cast(obj, c.POINTER(c.POINTER(ptr))).contents[index]
        return c.WINFUNCTYPE(c.c_long, ptr, *types)(address)

    def release(obj):
        if obj:
            call(obj, 2)(obj)

    dialog, start, item, name = ptr(), ptr(), ptr(), ptr()
    clsid = guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")
    iid = guid("D57C7288-D4AD-4768-BE02-9D969532D960")
    check(ole.CoInitializeEx(None, 2))
    try:
        check(ole.CoCreateInstance(ref(clsid), None, 1, ref(iid), ref(dialog)))
        options = c.c_uint()
        check(call(dialog, 10, ptr)(dialog, ref(options)))
        # FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_DONTADDTORECENT
        check(call(dialog, 9, c.c_uint)(dialog, options.value | 0x20 | 0x40 | 0x02000000))
        check(call(dialog, 17, c.c_wchar_p)(dialog, "選擇簡報輸出資料夾"))
        if initial:
            shell_id = guid("43826D1E-E718-42EE-BC55-A1E261C37BFE")
            if shell.SHCreateItemFromParsingName(c.c_wchar_p(initial), None, ref(shell_id), ref(start)) >= 0:
                call(dialog, 12, ptr)(dialog, start)
        # IModalWindow.Show positions the chooser relative to the settings window.
        if owner and owner != editor_window(user):
            return ""
        hr = call(dialog, 3, ptr)(dialog, owner)
        if hr & 0xffffffff == 0x800704C7:  # ERROR_CANCELLED
            return ""
        check(hr)
        check(call(dialog, 20, ptr)(dialog, ref(item)))
        check(call(item, 5, c.c_uint, ptr)(item, 0x80058000, ref(name)))  # SIGDN_FILESYSPATH
        return c.wstring_at(name)
    finally:
        ole.CoTaskMemFree(name)
        for obj in (item, start, dialog):
            release(obj)
        ole.CoUninitialize()


def native_dialog(initial=""):
    """No browser-provided commands. Pass the initial location only as data."""
    if initial and sys.platform != "darwin" and not Path(initial).is_dir():
        initial = ""
    options = {}
    if sys.platform == "win32":
        cmd = [sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()), "--windows", initial]
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    elif sys.platform == "darwin":
        # No Tk, PyObjC or browser automation. Pass the path separately from the program.
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", str(Path(__file__).with_name("macos_picker.js"))]
        if initial:
            cmd.append(initial)
    else:
        # Optional desktop support. No Tk requirement on Windows or macOS.
        cmd = [sys.executable, "-I", "-B", "-c",
               "import sys, tkinter as tk; from tkinter import filedialog; "
               "root=tk.Tk(); root.withdraw(); "
               "p=filedialog.askdirectory(title='選擇輸出資料夾', initialdir=sys.argv[1], mustexist=True); "
               "sys.stdout.buffer.write(p.encode('utf-8')); root.destroy()", initial]
    result = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=300, check=True, **options)
    selected = result.stdout.decode("utf-8-sig").rstrip("\r\n")
    if not selected:
        return ""
    destination.validate({"output_mode": "fixed", "output_dir": selected})
    # The AppKit panel only returns directories. Avoid a second macOS privacy prompt
    # caused by a separate Python process accessing the folder just to display its path.
    if not Path(selected).is_absolute() or (sys.platform != "darwin" and not Path(selected).is_dir()):
        raise ValueError("Unsupported folder")
    return str(Path(selected))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # The session URL and directory are private.

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def reply(self, status, data=b"", mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        s = self.server
        if self.headers.get("Host") != s.host or self.path != s.route:
            return self.reply(404)
        s.expires = time.monotonic() + IDLE_SECONDS
        self.reply(200, s.page, "text/html")

    def do_POST(self):
        s = self.server
        if (self.headers.get("Host") != s.host or self.headers.get("Origin") != "http://" + s.host
                or self.headers.get("X-Slides-Settings") != "1"
                or self.headers.get("Content-Length", "0") != "0"
                or self.headers.get("Transfer-Encoding")):
            return self.reply(403)
        if self.path == s.route + "close":
            # Allow the next GET to renew the session on a reload.
            s.expires = time.monotonic() + 3
            return self.reply(204)
        if self.path != s.route + "choose":
            return self.reply(404)
        if not s.choosing.acquire(blocking=False):
            return self.reply(409)
        try:
            s.expires = time.monotonic() + IDLE_SECONDS
            folder = native_dialog(s.initial)
            if folder:
                s.initial = folder
            self.reply(200, json.dumps({"folder": folder}).encode())
        except (OSError, ValueError, subprocess.SubprocessError):
            self.reply(503)
        finally:
            s.choosing.release()


def serve(html, initial="", *, ready=None, idle=IDLE_SECONDS):
    """Serve only the generated editor, never a directory or arbitrary file."""
    script = (Path(__file__).resolve().parents[1] / "assets/folder-picker.js").read_text(encoding="utf-8")
    script = script.replace("__EDITOR_TITLE__", EDITOR_TITLE)
    if "<!--folder-picker-->" not in html:
        raise ValueError("Missing folder control")
    html = html.replace("default-src 'none';", "default-src 'none'; connect-src 'self';", 1)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.host = "127.0.0.1:" + str(server.server_port)
        server.route = "/" + secrets.token_urlsafe(32) + "/"
        server.page = html.replace("<!--folder-picker-->", "<script>"+script+"</script>", 1).encode("utf-8")
        server.initial = initial
        server.choosing = threading.Lock()
        server.timeout = 0.4
        server.expires = time.monotonic() + idle
        url = "http://" + server.host + server.route
        if ready:
            ready(url)
        else:
            print(url, flush=True)
        while time.monotonic() < server.expires or server.choosing.locked():
            server.handle_request()


def start(page, initial=""):
    """Spawn one helper with an in-memory snapshot, no token or profile on disk."""
    flags = (subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    process = subprocess.Popen([sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve())],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               creationflags=flags, start_new_session=sys.platform != "win32")
    try:
        with process.stdin as pipe:
            pipe.write(json.dumps([page.read_text(encoding="utf-8"), initial]).encode("utf-8"))
        with process.stdout as pipe:
            url = pipe.readline(256).decode("ascii").strip()
        if not url.startswith("http://127.0.0.1:"):
            raise OSError("Folder picker unavailable")
        return url
    except (OSError, ValueError):
        process.terminate()
        process.wait()
        raise


if __name__ == "__main__":
    if sys.argv[1:2] == ["--windows"]:
        sys.stdout.buffer.write(windows_dialog(sys.argv[2]).encode("utf-8"))
        sys.exit(0)
    page, initial = json.load(sys.stdin.buffer)
    if (not initial or initial.startswith(("\\", "//")) or not Path(initial).is_absolute()):
        initial = ""
    serve(page, initial)
