"""MCP server exposing the book-audio splitter to DeepSeek Harness."""
from __future__ import annotations

import json
import os
import subprocess
import sys

from mcp.server.fastmcp import FastMCP

from . import pipeline

BUNDLE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

mcp = FastMCP("bookaudio")


def _summary(res: pipeline.BookResult) -> dict:
    return {
        "book": res.book,
        "ok": res.ok,
        "error": res.error,
        "output": res.output_dir,
        "duration_s": round(res.duration, 2),
        "pages": len(res.segments),
        "elapsed_s": res.elapsed,
        "warnings": res.warnings,
        "segments": res.segments,
        "files": ["timeline.csv", "report.json", "preview.jpg"],
    }


@mcp.tool()
def split_book(pdf_path: str, audio_path: str, out_dir: str,
               unit: str = "auto", language: str = "en", ocr: bool = True) -> dict:
    """按页切分一本 PDF 绘本的配套 MP3。

    unit: auto（默认，识别拼版后按书本页切）/ sheet（按 PDF 页切）/ page（强制按书本页）。
    language: en / zh / auto。
    返回每页的时间轴、覆盖率和输出目录；成片为 p<PDF页><a|b>.mp3。
    """
    opts = pipeline.Options(unit=unit, language=None if language == "auto" else language,
                            ocr=ocr, preview=True)
    res = pipeline.process_book(pdf_path, audio_path, out_dir, opts)
    return _summary(res)


@mcp.tool()
def start_batch(pdf_dir: str, audio_dir: str, out_dir: str,
                unit: str = "auto", language: str = "en", limit: int = 0) -> dict:
    """后台批量切分一个目录里的所有 PDF/MP3 配对，立即返回运行信息。

    PDF 与音频按文件名前导编号或主文件名配对。limit>0 时只处理前 N 本。
    用 batch_status 查询进度；结果写入 out_dir/batch_report.json。
    """
    os.makedirs(out_dir, exist_ok=True)
    log = os.path.join(out_dir, "batch.log")
    cmd = [sys.executable, "-m", "book_audio.cli", "batch",
           "--pdf-dir", pdf_dir, "--audio-dir", audio_dir, "--out", out_dir,
           "--unit", unit, "--language", language]
    if limit:
        cmd += ["--limit", str(limit)]
    with open(log, "ab") as fh:
        proc = subprocess.Popen(cmd, cwd=BUNDLE_DIR, stdout=fh,
                                stderr=subprocess.STDOUT, start_new_session=True)
    return {"pid": proc.pid, "log": log, "out": out_dir,
            "status": "started", "hint": "进度见 batch_status 或 progress.json"}


@mcp.tool()
def batch_status(out_dir: str) -> dict:
    """读取批量任务的进度和最终报告。"""
    out = {"out": out_dir}
    progress = os.path.join(out_dir, "progress.json")
    report = os.path.join(out_dir, "batch_report.json")
    if os.path.exists(progress):
        try:
            out["progress"] = json.load(open(progress, encoding="utf-8"))
        except Exception as exc:
            out["progress_error"] = str(exc)
    if os.path.exists(report):
        try:
            data = json.load(open(report, encoding="utf-8"))
            out["done"] = True
            out["total"] = data.get("total")
            out["failed"] = data.get("failed")
            out["books"] = [{"book": b["book"], "ok": b["ok"], "pages": b["pages"],
                             "error": b["error"], "warnings": b["warnings"]}
                            for b in data.get("books", [])]
        except Exception as exc:
            out["report_error"] = str(exc)
    if "progress" not in out and not out.get("done"):
        out["note"] = "还没有进度文件，任务可能刚启动"
    return out


if __name__ == "__main__":
    mcp.run()
