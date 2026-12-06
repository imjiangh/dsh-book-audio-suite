#!/usr/bin/env bash
# 首次安装：建 Python 环境、装依赖、下载语音模型。
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SUPPORT="$HOME/Library/Application Support/dsh-book-audio"
VENV="$SUPPORT/venv"
MODEL="$SUPPORT/models/faster-whisper-small"
PY="$VENV/bin/python"

echo "== 1/4 检查系统 =="
if [ "$(uname -s)" != "Darwin" ]; then
  echo "这个插件目前只支持 macOS（OCR 依赖系统 Vision 框架）。" >&2
  exit 1
fi
command -v python3 >/dev/null || { echo "缺少 python3，请先安装（brew install python）" >&2; exit 1; }
echo "python3: $(python3 --version)"

echo "== 2/4 建 Python 环境 =="
mkdir -p "$SUPPORT"
if [ ! -x "$PY" ]; then
  python3 -m venv "$VENV"
fi
"$PY" -m ensurepip --upgrade >/dev/null 2>&1 || true
"$PY" -m pip install --upgrade pip >/dev/null
"$PY" -m pip install -U faster-whisper pypdf pillow lameenc numpy \
  "pyobjc-framework-Vision" "pyobjc-framework-Quartz" "huggingface-hub"

echo "== 3/4 下载语音模型（约 460MB） =="
mkdir -p "$(dirname "$MODEL")"
if [ ! -f "$MODEL/model.bin" ]; then
  HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}" "$PY" - "$MODEL" <<'PY'
import sys
from huggingface_hub import snapshot_download
target = sys.argv[1]
snapshot_download("Systran/faster-whisper-small", local_dir=target)
print("model ->", target)
PY
else
  echo "模型已存在：$MODEL"
fi

echo "== 4/4 检查 ffmpeg =="
if command -v ffmpeg >/dev/null; then
  echo "ffmpeg: $(ffmpeg -version | head -n 1)"
else
  echo "缺少 ffmpeg：请运行  brew install ffmpeg  后重试" >&2
  exit 1
fi

echo
echo "完成。引擎目录：$DIR/engine"
echo "接下来：在 DSH 里安装这个 bundle（选择目录 $DIR），然后点「🎧 绘本切分」。"
