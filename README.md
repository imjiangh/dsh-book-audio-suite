# 绘本切分工作台（DSH 插件）

把一本 PDF 绘本 + 整本 MP3，自动切成「一页一段」音频；带整页工作台，可逐页试听、微调切点、改文字、撤销，并按 MP3/WAV 导出。

## 需要什么

- macOS 13+（OCR 用系统 Vision 框架）
- DeepSeek Harness（DSH）
- Python 3.10+
- ffmpeg（`brew install ffmpeg`）
- 首次安装会下载 faster-whisper small 模型（约 460MB）

## 安装

### 方式一：从 Git 安装（推荐）

```bash
# 在 DSH 的插件页「安装 bundle」里填：
github:imjiangh/dsh-book-audio-suite

# 或者命令行：
dsh plugin add github:imjiangh/dsh-book-audio-suite
```

装好后找到包目录（`~/.dsh/profiles/<profile>/node_modules/dsh-book-audio-suite`），运行一次 `./setup.sh` 装 Python 环境。

### 方式二：下载 Release zip

1. 在 Releases 页下载 `dsh-book-audio-suite-*.zip` 并解压；没有附件时，下载 tag `v0.1.0` 的 **Source code (zip)** 也一样（内容完整）。
2. 在终端运行：

   ```bash
   cd dsh-book-audio-suite
   ./setup.sh
   ```

   脚本会建 venv、装依赖、下模型、检查 ffmpeg。

3. 在 DSH 里安装 bundle：插件页选择本地目录（或让 agent 用插件管理器安装这个目录）。
4. 进入任意会话，点输入框下方的「🎧 绘本切分」。

## 使用

1. 上传 PDF 和整本 MP3。
2. 点「开始匹配」（5 分半音频约 60–70 秒，右下角有进度）。
3. 页码卡片显示 PDF 页码与缩略图；点图片看大图。
4. 文字区可逐行编辑；音轨页间竖线可拖动微调；底部可试听、保存、撤销。
5. 「音频输出设置」选 MP3 192/320 或 WAV，导出到 `导出-<格式>`。

## 输出

- 每页一段 mp3，按 PDF 页码命名：`005.mp3`；拼版为 `003a.mp3` / `003b.mp3`。
- `timeline.csv`、`report.json`、`preview.jpg` 同目录。

## 没有 DSH 的独立版

仓库里的 `standalone/` 是同一套能力的**独立本地版**，不需要 DSH：

```bash
cd standalone
./setup.sh
./start.sh
```

浏览器打开 `http://127.0.0.1:8787` 使用。详见 `standalone/README.md`。

## 环境变量（可选）

| 变量 | 作用 |
| --- | --- |
| `BOOK_AUDIO_PY` | 指定 Python 解释器（默认 `~/Library/Application Support/dsh-book-audio/venv/bin/python`） |
| `BOOK_AUDIO_ENGINE` | 指定引擎目录（默认本包的 `engine/`） |
| `BOOK_AUDIO_MODEL` | 指定 faster-whisper 模型目录 |
| `BOOK_AUDIO_FFMPEG` / `BOOK_AUDIO_FFPROBE` | 指定 ffmpeg/ffprobe |
| `HF_ENDPOINT` | 模型下载镜像，默认 `https://hf-mirror.com` |

## 常见问题

- **匹配报「Python 环境还没装好」**：没运行 `setup.sh`，或 venv 路径不在默认位置（用 `BOOK_AUDIO_PY` 指过去）。
- **找不到 ffmpeg**：`brew install ffmpeg`，或用 `BOOK_AUDIO_FFMPEG` 指定。
- **模型下载失败**：设置 `HF_ENDPOINT=https://huggingface.co` 或换镜像重跑 `setup.sh`。
- **界面没更新**：强刷（⌘⇧R）；插件升级会更换客户端脚本入口。

## 目录

```
index.js        宿主接口（上传/切分/页面/音频/预览/重切/导出/撤销/文字重切）
client.js       工作台界面
engine/         Python 引擎（book_audio）
setup.sh        首次安装脚本
cordis.patch.yml
locale/ icon.svg
```
