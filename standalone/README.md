# 绘本切分工作台（独立版）

把一本 PDF 绘本 + 整本 MP3，自动切成「一页一段」音频。不需要 DSH，浏览器里直接用。

## 需要什么

- macOS 13+
- Python 3.10+
- ffmpeg（`brew install ffmpeg`）
- 首次安装会下载 faster-whisper small 模型（约 460MB）

## 安装与启动

```bash
cd dsh-book-audio-standalone
./setup.sh      # 第一次：建环境、装依赖、下模型
./start.sh      # 启动，自动打开浏览器
```

默认地址 `http://127.0.0.1:8787`，要换端口：`PORT=9000 ./start.sh`。

## 使用

1. 上传 PDF 和整本 MP3。
2. 点「开始匹配」（5 分半音频约 60–70 秒）。
3. 页码卡片看缩略图，点图片放大；文字区可编辑后重新切分。
4. 音轨里拖页间竖线微调切点，松手自动保存；底部可试听、保存、撤销。
5. 输出设置里选 MP3 192/320 或 WAV，导出到 `导出-<格式>` 子目录。

输出文件名按 PDF 页码：`005.mp3`；拼版为 `003a.mp3` / `003b.mp3`。

## 目录

```
server.py      本地服务（只用 Python 标准库）
app.js/index.html/style.css   工作台界面
engine/        Python 引擎
setup.sh       首次安装
start.sh       启动
```
