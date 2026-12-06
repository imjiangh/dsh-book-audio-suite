"""绘本切分工作台 · 独立本地版（只用 Python 标准库）。"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent
ENGINE = Path(os.environ.get("BOOK_AUDIO_ENGINE", str(ROOT / "engine")))
SUPPORT = Path.home() / "Library" / "Application Support" / "dsh-book-audio"
PY = Path(os.environ.get("BOOK_AUDIO_PY", str(SUPPORT / "venv" / "bin" / "python")))
UPLOADS = SUPPORT / "uploads"
CACHE = Path(tempfile.gettempdir()) / "bookaudio-standalone"
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
SEGMENT_RE = re.compile(r"^p\d{2}[ab]?\.mp3$")
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".aac", ".flac"}


def run(args: list[str], timeout: int = 900) -> tuple[int, str, str]:
    try:
        result = subprocess.run([str(PY), "-m", "book_audio.cli", *args],
                                cwd=str(ENGINE), capture_output=True, text=True, timeout=timeout)
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "处理超时"
    except Exception as error:  # noqa: BLE001
        return -1, "", str(error)


def parse_json(text: str) -> dict | None:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except ValueError:
        return None


class Handler(BaseHTTPRequestHandler):
    server_version = "bookaudio/1.0"

    def log_message(self, *args):  # noqa: D102
        pass

    def send_json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_bytes(self, data: bytes, content_type: str, range_header: str | None = None) -> None:
        if range_header:
            match = re.match(r"bytes=(\d*)-(\d*)", range_header)
            start = int(match.group(1)) if match and match.group(1) else 0
            end = int(match.group(2)) if match and match.group(2) else len(data) - 1
            end = min(end, len(data) - 1)
            if start > end:
                self.send_response(416)
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("content-type", content_type)
            self.send_header("accept-ranges", "bytes")
            self.send_header("content-range", f"bytes {start}-{end}/{len(data)}")
            self.send_header("content-length", str(end - start + 1))
            self.end_headers()
            self.wfile.write(data[start:end + 1])
            return
        self.send_response(200)
        self.send_header("content-type", content_type)
        self.send_header("content-length", str(len(data)))
        self.send_header("accept-ranges", "bytes")
        self.end_headers()
        self.wfile.write(data)

    def body(self) -> bytes:
        length = int(self.headers.get("content-length") or 0)
        return self.rfile.read(length) if length else b""

    def do_GET(self):  # noqa: N802
        url = urlparse(self.path)
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        try:
            if url.path.startswith("/api/"):
                self.handle_api("GET", url.path[4:], query, b"")
                return
            name = "index.html" if url.path == "/" else unquote(url.path.lstrip("/"))
            file = (ROOT / name).resolve()
            if not str(file).startswith(str(ROOT)) or not file.is_file():
                self.send_json({"error": "not found"}, 404)
                return
            self.send_bytes(file.read_bytes(), MIME.get(file.suffix, "application/octet-stream"),
                            self.headers.get("range"))
        except Exception as error:  # noqa: BLE001
            self.send_json({"error": str(error)}, 500)

    def do_POST(self):  # noqa: N802
        url = urlparse(self.path)
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        try:
            self.handle_api("POST", url.path[4:], query, self.body())
        except Exception as error:  # noqa: BLE001
            self.send_json({"error": str(error)}, 500)

    def handle_api(self, method: str, route: str, query: dict, raw: bytes) -> None:
        if route == "/health":
            self.send_json({"ok": True, "engine": str(ENGINE), "python": str(PY),
                            "pythonExists": PY.exists()})
            return

        if route == "/upload" and method == "POST":
            name = os.path.basename(query.get("name") or "upload")
            ext = Path(name).suffix.lower()
            if ext != ".pdf" and ext not in AUDIO_EXT:
                self.send_json({"error": "只支持 PDF 或音频文件"}, 400)
                return
            if not raw:
                self.send_json({"error": "文件是空的"}, 400)
                return
            target = UPLOADS / f"{int(__import__('time').time() * 1000)}-{os.urandom(3).hex()}"
            target.mkdir(parents=True, exist_ok=True)
            file = target / name
            file.write_bytes(raw)
            self.send_json({"ok": True, "path": str(file), "name": name, "size": len(raw),
                            "outDir": str(Path.home() / "Desktop" / "绘本切分输出" / Path(name).stem)})
            return

        payload = {}
        if raw:
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
            except ValueError:
                pass

        if route == "/split" and method == "POST":
            pdf = payload.get("pdf") or ""
            audio = payload.get("audio") or ""
            if not pdf or not Path(pdf).exists():
                self.send_json({"error": "找不到 PDF"}, 400)
                return
            if not audio or not Path(audio).exists():
                self.send_json({"error": "找不到音频"}, 400)
                return
            if not PY.exists():
                self.send_json({"error": "Python 环境还没装好：请先运行 setup.sh"}, 500)
                return
            out = payload.get("out") or str(Path(pdf).parent / "切分输出" / Path(pdf).stem)
            Path(out).mkdir(parents=True, exist_ok=True)
            code, stdout, stderr = run(
                ["split", "--pdf", pdf, "--audio", audio, "--out", out,
                 "--unit", "auto", "--language", "en"])
            summary = parse_json(stdout)
            if code != 0 or not summary or not summary.get("ok"):
                self.send_json({"error": (summary or {}).get("error") or stderr[-800:] or "切分失败"}, 500)
                return
            self.send_json({"ok": True, "summary": summary})
            return

        if route == "/report" and method == "GET":
            out = query.get("out")
            if not out:
                self.send_json({"error": "缺少 out"}, 400)
                return
            file = Path(out) / "report.json"
            if not file.exists():
                self.send_json({"error": "还没有报告，请先切分"}, 404)
                return
            self.send_json(json.loads(file.read_text("utf-8")))
            return

        if route == "/page" and method == "GET":
            pdf = query.get("pdf")
            page = int(query.get("page") or 0)
            part = query.get("part") or ""
            width = int(query.get("w") or 900)
            if not pdf or not Path(pdf).exists() or not page:
                self.send_json({"error": "参数不完整"}, 400)
                return
            CACHE.mkdir(parents=True, exist_ok=True)
            key = hashlib.sha1(f"{pdf}|{Path(pdf).stat().st_mtime}|{page}|{part}|{width}"
                               .encode()).hexdigest()
            target = CACHE / f"{key}.png"
            if not target.exists():
                code, _, stderr = run(["page", "--pdf", pdf, "--page", str(page),
                                       "--width", str(width), "--part", part,
                                       "--output", str(target)], 120)
                if code != 0 or not target.exists():
                    self.send_json({"error": stderr[-500:] or "渲染失败"}, 500)
                    return
            self.send_bytes(target.read_bytes(), "image/png", self.headers.get("range"))
            return

        if route == "/audio" and method == "GET":
            out = query.get("out")
            name = query.get("file") or ""
            if not out or not SEGMENT_RE.match(name):
                self.send_json({"error": "参数不完整"}, 400)
                return
            target = Path(out) / name
            if not target.exists():
                self.send_json({"error": "音频不存在"}, 404)
                return
            self.send_bytes(target.read_bytes(), "audio/mpeg", self.headers.get("range"))
            return

        if route == "/preview" and method == "GET":
            out = query.get("out")
            start = float(query.get("start") or 0)
            end = float(query.get("end") or 0)
            if not out or not end > start:
                self.send_json({"error": "时间参数不正确"}, 400)
                return
            CACHE.mkdir(parents=True, exist_ok=True)
            target = CACHE / f"preview-{os.getpid()}-{os.urandom(4).hex()}.mp3"
            code, _, stderr = run(["preview", "--out", out, "--start", str(start),
                                   "--end", str(end), "--output", str(target)], 120)
            if code != 0 or not target.exists():
                self.send_json({"error": stderr[-500:] or "预览失败"}, 500)
                return
            self.send_bytes(target.read_bytes(), "audio/mpeg")
            target.unlink(missing_ok=True)
            return

        if route in ("/recut", "/snapshot", "/undo", "/applytext", "/exportall") and method == "POST":
            out = payload.get("out") or ""
            if not out or not Path(out).exists():
                self.send_json({"error": "找不到输出目录"}, 400)
                return
            if route == "/recut":
                args = ["recut", "--out", out, "--label", str(payload.get("label")),
                        "--start", str(payload.get("start")), "--end", str(payload.get("end"))]
            elif route == "/snapshot":
                args = ["snapshot", "--out", out, "--label", str(payload.get("label") or "edit")]
            elif route == "/undo":
                args = ["undo", "--out", out]
            elif route == "/exportall":
                fmt = "wav" if payload.get("format") == "wav" else "mp3"
                bitrate = payload.get("bitrate") if payload.get("bitrate") in (192, 320) else 192
                args = ["exportall", "--out", out, "--format", fmt, "--bitrate", str(bitrate)]
            else:
                text = str(payload.get("text") or "").strip()
                if not text:
                    self.send_json({"error": "文字稿是空的"}, 400)
                    return
                CACHE.mkdir(parents=True, exist_ok=True)
                file = CACHE / f"apply-{os.getpid()}-{os.urandom(4).hex()}.txt"
                file.write_text(text, "utf-8")
                try:
                    code, stdout, stderr = run(["applytext", "--out", out, "--text-file", str(file)], 180)
                finally:
                    file.unlink(missing_ok=True)
                data = parse_json(stdout)
                if code != 0 or not data:
                    self.send_json({"error": stderr[-800:] or "重切失败"}, 500)
                    return
                self.send_json(data)
                return
            code, stdout, stderr = run(args, 180)
            data = parse_json(stdout)
            if code != 0 or not data:
                self.send_json({"error": stderr[-600:] or "操作失败"}, 500)
                return
            self.send_json(data)
            return

        if route == "/open" and method == "POST":
            path = payload.get("path") or ""
            if not path or not Path(path).exists():
                self.send_json({"error": "目录不存在"}, 400)
                return
            subprocess.Popen(["open", path])
            self.send_json({"ok": True})
            return

        self.send_json({"error": "not found"}, 404)


def main() -> None:
    port = int(os.environ.get("PORT", "8787"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}"
    print(f"绘本切分工作台（独立版）已启动：{url}")
    if os.environ.get("NO_OPEN") != "1":
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")


if __name__ == "__main__":
    main()
