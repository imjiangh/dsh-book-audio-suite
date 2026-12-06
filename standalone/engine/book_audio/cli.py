"""Command line entry point: split one book, or a whole folder."""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time

from . import export, history, pipeline, pdf, studio, textsplit


def _opts(args) -> pipeline.Options:
    return pipeline.Options(
        language=None if args.language in ("auto", "") else args.language,
        unit=args.unit,
        keep_empty=args.keep_empty,
        dedupe=not args.no_dedupe,
        snap=not args.no_snap,
        ocr=not args.no_ocr,
        preview=not args.no_preview,
        bitrate=args.bitrate,
        model=args.model,
    )


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--language", default=os.environ.get("BOOK_AUDIO_LANG", "en"),
                   help="朗读语言：en / zh / auto（默认 en）")
    p.add_argument("--unit", choices=["auto", "sheet", "page"], default="auto",
                   help="切分单位：auto=识别拼版按书本页；sheet=按 PDF 页；page=强制按书本页")
    p.add_argument("--model", default=os.environ.get("BOOK_AUDIO_MODEL"),
                   help="faster-whisper 模型目录")
    p.add_argument("--bitrate", type=int, default=int(os.environ.get("BOOK_AUDIO_BITRATE", "192")))
    p.add_argument("--keep-empty", action="store_true", help="保留中间的纯图片页")
    p.add_argument("--no-dedupe", action="store_true", help="不合并重复页")
    p.add_argument("--no-snap", action="store_true", help="不做静音吸附")
    p.add_argument("--no-ocr", action="store_true", help="扫描版不启用 OCR（默认启用）")
    p.add_argument("--no-preview", action="store_true", help="不生成对照图")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="book-audio", description="PDF 绘本 + MP3 按页切分")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("split", help="处理一本")
    s.add_argument("--pdf", required=True)
    s.add_argument("--audio", required=True)
    s.add_argument("--out", required=True, help="输出根目录")
    s.add_argument("--name", help="输出子目录名，默认取 PDF 文件名")
    _common(s)

    tr = sub.add_parser("transcribe", help="转写音频为文字稿（文字驱动切分）")
    tr.add_argument("--audio", required=True)
    tr.add_argument("--language", default="en")
    tr.add_argument("--project", default="")

    ts = sub.add_parser("textsplit", help="按任意符号切分文字稿")
    ts.add_argument("--project", required=True)
    ts.add_argument("--text-file", required=True)

    ex = sub.add_parser("exportall", help="按指定格式导出所有分段")
    ex.add_argument("--out", required=True)
    ex.add_argument("--format", default="mp3", choices=["mp3", "wav"])
    ex.add_argument("--bitrate", type=int, default=192)

    snap = sub.add_parser("snapshot", help="保存一次可撤销的快照")
    snap.add_argument("--out", required=True)
    snap.add_argument("--label", default="edit")

    undo = sub.add_parser("undo", help="撤销到上一次快照")
    undo.add_argument("--out", required=True)

    atext = sub.add_parser("applytext", help="按文字稿里的符号重切一本书")
    atext.add_argument("--out", required=True)
    atext.add_argument("--text-file", required=True)

    zp = sub.add_parser("zipproject", help="打包切分结果")
    zp.add_argument("--project", required=True)
    zp.add_argument("--output", required=True)

    pg = sub.add_parser("page", help="渲染 PDF 单页为 PNG")
    pg.add_argument("--pdf", required=True)
    pg.add_argument("--page", type=int, required=True)
    pg.add_argument("--width", type=int, default=900)
    pg.add_argument("--part", default="", choices=["", "a", "b"])
    pg.add_argument("--output", required=True)

    rc = sub.add_parser("recut", help="按新的起止时间重切某一页")
    rc.add_argument("--out", required=True)
    rc.add_argument("--label", required=True)
    rc.add_argument("--start", type=float, required=True)
    rc.add_argument("--end", type=float, required=True)

    pv = sub.add_parser("preview", help="生成临时试听片段（不落库）")
    pv.add_argument("--out", required=True)
    pv.add_argument("--start", type=float, required=True)
    pv.add_argument("--end", type=float, required=True)
    pv.add_argument("--output", required=True)

    q = sub.add_parser("qc", help="汇总输出目录的质检结果")
    q.add_argument("--out", required=True, help="批量输出根目录")

    b = sub.add_parser("batch", help="按目录批量处理")
    b.add_argument("--pdf-dir", required=True)
    b.add_argument("--audio-dir", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--limit", type=int, help="只处理前 N 本，便于试跑")
    b.add_argument("--start", type=int, default=0, help="跳过前 N 本")
    _common(b)
    return ap


def _summary(res: pipeline.BookResult) -> dict:
    return {
        "book": res.book,
        "ok": res.ok,
        "error": res.error,
        "output": res.output_dir,
        "duration": round(res.duration, 2),
        "pages": len(res.segments),
        "elapsed": res.elapsed,
        "warnings": res.warnings,
        "segments": res.segments,
    }


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.cmd == "transcribe":
        print(json.dumps(textsplit.transcribe(args.audio, args.language, args.project or None),
                         ensure_ascii=False))
        return 0

    if args.cmd == "textsplit":
        with open(args.text_file, encoding="utf-8") as handle:
            text = handle.read()
        print(json.dumps(textsplit.split_text(args.project, text), ensure_ascii=False))
        return 0

    if args.cmd == "exportall":
        print(json.dumps(export.export_all(args.out, args.format, args.bitrate),
                         ensure_ascii=False))
        return 0

    if args.cmd == "snapshot":
        print(json.dumps(history.snapshot(args.out, args.label), ensure_ascii=False))
        return 0

    if args.cmd == "undo":
        print(json.dumps(history.undo(args.out), ensure_ascii=False))
        return 0

    if args.cmd == "applytext":
        with open(args.text_file, encoding="utf-8") as handle:
            text = handle.read()
        print(json.dumps(textsplit.resplit_book(args.out, text), ensure_ascii=False))
        return 0

    if args.cmd == "zipproject":
        textsplit.export_zip(args.project, args.output)
        print(json.dumps({"ok": True, "output": args.output}, ensure_ascii=False))
        return 0

    if args.cmd == "page":
        data = studio.render_page(args.pdf, args.page, args.width, args.output, args.part)
        print(json.dumps(data, ensure_ascii=False))
        return 0

    if args.cmd == "recut":
        seg = studio.recut(args.out, args.label, args.start, args.end)
        print(json.dumps({"ok": True, "segment": seg}, ensure_ascii=False))
        return 0

    if args.cmd == "preview":
        data = studio.preview(args.out, args.start, args.end, args.output)
        print(json.dumps({"ok": True, **data}, ensure_ascii=False))
        return 0

    if args.cmd == "qc":
        return _qc(args.out)

    opts = _opts(args)

    if args.cmd == "split":
        res = pipeline.process_book(args.pdf, args.audio, args.out, opts, book_name=args.name)
        print(json.dumps(_summary(res), ensure_ascii=False, indent=2))
        return 0 if res.ok else 1

    pairs = pdf.pair_book(args.pdf_dir, args.audio_dir)
    pairs = pairs[args.start:]
    if args.limit:
        pairs = pairs[:args.limit]
    if not pairs:
        print(json.dumps({"ok": False, "error": "没有匹配到 PDF/音频 对"}, ensure_ascii=False))
        return 2

    results = []
    failed = 0
    _write_progress(args.out, {"total": len(pairs), "done": 0, "failed": 0, "current": ""})
    for i, (pdf_path, audio_path, stem) in enumerate(pairs, 1):
        print(f"[{i}/{len(pairs)}] {stem}", file=sys.stderr, flush=True)
        res = pipeline.process_book(pdf_path, audio_path, args.out, opts, book_name=stem)
        results.append(_summary(res))
        if not res.ok:
            failed += 1
            print(f"  FAILED: {res.error}", file=sys.stderr, flush=True)
        else:
            print(f"  {len(res.segments)} pages in {res.elapsed}s", file=sys.stderr, flush=True)
        _write_progress(args.out, {"total": len(pairs), "done": i, "failed": failed,
                                   "current": stem, "elapsed": res.elapsed})

    report = {"total": len(results), "failed": failed, "books": results}
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "batch_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"total": len(results), "failed": failed,
                      "report": os.path.join(args.out, "batch_report.json")},
                     ensure_ascii=False, indent=2))
    return 0 if failed == 0 else 1


def _qc(out_dir: str) -> int:
    import glob
    import statistics

    rows = []
    for path in sorted(glob.glob(os.path.join(out_dir, "*", "report.json"))):
        try:
            d = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
        segs = d.get("segments") or []
        cov = [s["coverage"] for s in segs] or [0]
        low = [s["label"] for s in segs if s["coverage"] < 0.3]
        serious = [w for w in (d.get("warnings") or [])
                   if "插值" in w or "估算" in w or "整体匹配率" in w]
        rows.append({
            "book": d.get("book", os.path.basename(os.path.dirname(path))),
            "ok": d.get("ok", False),
            "pages": len(segs),
            "duration_s": d.get("duration_s", 0),
            "coverage_median": round(statistics.median(cov), 2),
            "coverage_min": round(min(cov), 2),
            "low_pages": " ".join(low),
            "interpolated": len(serious),
        })
    if not rows:
        print(json.dumps({"ok": False, "error": "没有找到 report.json"}, ensure_ascii=False))
        return 2
    out_csv = os.path.join(out_dir, "qc_summary.csv")
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    bad = [r for r in rows if not r["ok"] or r["coverage_min"] < 0.3 or r["interpolated"]]
    print(json.dumps({"books": len(rows), "failed": sum(1 for r in rows if not r["ok"]),
                      "need_review": len(bad), "csv": out_csv},
                     ensure_ascii=False, indent=2))
    return 0


def _write_progress(out_dir: str, data: dict) -> None:
    data["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "progress.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    raise SystemExit(main())
