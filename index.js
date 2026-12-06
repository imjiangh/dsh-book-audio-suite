import { spawn } from 'node:child_process'
import { createHash, randomBytes } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, statSync, unlinkSync, writeFileSync } from 'node:fs'
import { homedir, tmpdir } from 'node:os'
import { basename, dirname, extname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const ENGINE_DIR = process.env.BOOK_AUDIO_ENGINE || fileURLToPath(new URL('./engine', import.meta.url))
const SUPPORT = join(homedir(), 'Library', 'Application Support', 'dsh-book-audio')
const PYTHON = process.env.BOOK_AUDIO_PY || join(SUPPORT, 'venv', 'bin', 'python')
const UPLOADS = join(SUPPORT, 'uploads')
const PAGE_CACHE = join(tmpdir(), 'dsh-bookaudio-page-cache')
const AUDIO_EXT = new Set(['.mp3', '.m4a', '.wav', '.aac', '.flac'])
const SEGMENT_RE = /^p\d{2}[ab]?\.mp3$/
const MAX_UPLOAD = 400 * 1024 * 1024

export const inject = ['connection']

function run(args, timeoutMs = 15 * 60 * 1000) {
  return new Promise((resolve) => {
    let child
    try {
      child = spawn(PYTHON, args, { cwd: ENGINE_DIR, env: process.env })
    } catch (error) {
      resolve({ code: -1, stdout: '', stderr: String(error) })
      return
    }
    let stdout = ''
    let stderr = ''
    const timer = setTimeout(() => {
      child.kill('SIGTERM')
      resolve({ code: -1, stdout, stderr: `${stderr}\n超时` })
    }, timeoutMs)
    child.stdout.on('data', (chunk) => { stdout += chunk })
    child.stderr.on('data', (chunk) => { stderr += chunk })
    child.on('error', (error) => { clearTimeout(timer); resolve({ code: -1, stdout, stderr: String(error) }) })
    child.on('close', (code) => { clearTimeout(timer); resolve({ code, stdout, stderr }) })
  })
}

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' },
  })
}

function parseJson(text) {
  const start = text.indexOf('{')
  const end = text.lastIndexOf('}')
  if (start < 0 || end <= start) return null
  try { return JSON.parse(text.slice(start, end + 1)) } catch { return null }
}

function fileResponse(path, request, type) {
  const data = readFileSync(path)
  const range = request.headers.get('range')
  if (range) {
    const match = /bytes=(\d*)-(\d*)/.exec(range)
    let start = match && match[1] ? Number.parseInt(match[1], 10) : 0
    let end = match && match[2] ? Number.parseInt(match[2], 10) : data.length - 1
    end = Math.min(end, data.length - 1)
    if (start > end) return new Response(null, { status: 416 })
    return new Response(data.subarray(start, end + 1), {
      status: 206,
      headers: {
        'content-type': type, 'accept-ranges': 'bytes',
        'content-range': `bytes ${start}-${end}/${data.length}`,
        'content-length': String(end - start + 1),
      },
    })
  }
  return new Response(data, {
    headers: { 'content-type': type, 'content-length': String(data.length), 'accept-ranges': 'bytes' },
  })
}

function safe(handler) {
  return async (request) => {
    try {
      return await handler(request)
    } catch (error) {
      return jsonResponse({ error: String((error && error.message) || error) }, 500)
    }
  }
}

export function apply(ctx) {
  const register = (path, methods, handler) => ctx.connection.fetch.register({
    path, methods, requestBody: 'buffered', fetch: handler,
  })

  register('/api/bookaudio/health', ['GET'], async () => jsonResponse({
    ok: true, engine: ENGINE_DIR, python: PYTHON, pythonExists: existsSync(PYTHON),
  }))

  register('/api/bookaudio/upload', ['POST'], safe(async (request) => {
    const url = new URL(request.url)
    const name = basename(url.searchParams.get('name') || 'upload')
    const ext = extname(name).toLowerCase()
    if (ext !== '.pdf' && !AUDIO_EXT.has(ext)) return jsonResponse({ error: '只支持 PDF 或音频文件' }, 400)
    const bytes = Buffer.from(await request.arrayBuffer())
    if (!bytes.length) return jsonResponse({ error: '文件是空的' }, 400)
    if (bytes.length > MAX_UPLOAD) return jsonResponse({ error: '文件超过 400MB' }, 413)
    const dir = join(UPLOADS, `${Date.now()}-${randomBytes(3).toString('hex')}`)
    mkdirSync(dir, { recursive: true })
    const path = join(dir, name)
    writeFileSync(path, bytes)
    const stem = name.replace(/\.[^.]+$/, '')
    return jsonResponse({
      ok: true, path, name, size: bytes.length,
      outDir: join(homedir(), 'Desktop', '绘本切分输出', stem),
    })
  }))

  register('/api/bookaudio/split', ['POST'], safe(async (request) => {
    const body = await request.json()
    const { pdf, audio } = body
    if (!pdf || !existsSync(pdf)) return jsonResponse({ error: `找不到 PDF：${pdf || '(空)'}` }, 400)
    if (!audio || !existsSync(audio)) return jsonResponse({ error: `找不到音频：${audio || '(空)'}` }, 400)
    if (extname(pdf).toLowerCase() !== '.pdf') return jsonResponse({ error: '第一个文件必须是 PDF' }, 400)
    if (!AUDIO_EXT.has(extname(audio).toLowerCase())) return jsonResponse({ error: '第二个文件必须是音频' }, 400)
    if (!existsSync(PYTHON)) return jsonResponse({ error: 'Python 环境还没装好：请先运行插件目录里的 setup.sh' }, 500)

    const out = body.out || join(dirname(pdf), '切分输出', basename(pdf, extname(pdf)))
    mkdirSync(out, { recursive: true })
    const unit = ['auto', 'sheet', 'page'].includes(body.unit) ? body.unit : 'auto'
    const language = ['en', 'zh', 'auto'].includes(body.language) ? body.language : 'en'
    const result = await run(['-m', 'book_audio.cli', 'split', '--pdf', pdf, '--audio', audio,
      '--out', out, '--unit', unit, '--language', language])
    const summary = parseJson(result.stdout)
    if (result.code !== 0 || !summary || !summary.ok) {
      return jsonResponse({ error: (summary && summary.error) || result.stderr.slice(-800) || '切分失败' }, 500)
    }
    return jsonResponse({ ok: true, summary })
  }))

  register('/api/bookaudio/report', ['GET'], safe(async (request) => {
    const out = new URL(request.url).searchParams.get('out')
    if (!out) return jsonResponse({ error: '缺少 out' }, 400)
    const path = join(out, 'report.json')
    if (!existsSync(path)) return jsonResponse({ error: '还没有报告，请先切分' }, 404)
    return jsonResponse(JSON.parse(readFileSync(path, 'utf8')))
  }))

  register('/api/bookaudio/page', ['GET'], safe(async (request) => {
    const url = new URL(request.url)
    const pdf = url.searchParams.get('pdf')
    const page = Number.parseInt(url.searchParams.get('page') || '0', 10)
    const part = url.searchParams.get('part') || ''
    const width = Number.parseInt(url.searchParams.get('w') || '900', 10)
    if (!pdf || !existsSync(pdf) || !page) return jsonResponse({ error: '参数不完整' }, 400)
    mkdirSync(PAGE_CACHE, { recursive: true })
    const stamp = statSync(pdf).mtimeMs
    const key = createHash('sha1').update(`${pdf}|${stamp}|${page}|${part}|${width}`).digest('hex')
    const target = join(PAGE_CACHE, `${key}.png`)
    if (!existsSync(target)) {
      const result = await run(['-m', 'book_audio.cli', 'page', '--pdf', pdf, '--page', String(page),
        '--width', String(width), '--part', part, '--output', target], 120000)
      if (result.code !== 0 || !existsSync(target)) {
        return jsonResponse({ error: result.stderr.slice(-500) || '渲染失败' }, 500)
      }
    }
    return fileResponse(target, request, 'image/png')
  }))

  register('/api/bookaudio/audio', ['GET'], safe(async (request) => {
    const url = new URL(request.url)
    const out = url.searchParams.get('out')
    const file = url.searchParams.get('file') || ''
    if (!out || !SEGMENT_RE.test(file)) return jsonResponse({ error: '参数不完整' }, 400)
    const path = join(out, file)
    if (!existsSync(path)) return jsonResponse({ error: '音频不存在' }, 404)
    return fileResponse(path, request, 'audio/mpeg')
  }))

  register('/api/bookaudio/preview', ['GET'], safe(async (request) => {
    const url = new URL(request.url)
    const out = url.searchParams.get('out')
    const start = Number.parseFloat(url.searchParams.get('start') || '0')
    const end = Number.parseFloat(url.searchParams.get('end') || '0')
    if (!out || !(end > start)) return jsonResponse({ error: '时间参数不正确' }, 400)
    mkdirSync(PAGE_CACHE, { recursive: true })
    const target = join(PAGE_CACHE, `preview-${process.pid}-${Date.now()}.mp3`)
    const result = await run(['-m', 'book_audio.cli', 'preview', '--out', out, '--start', String(start),
      '--end', String(end), '--output', target], 120000)
    if (result.code !== 0 || !existsSync(target)) {
      return jsonResponse({ error: result.stderr.slice(-500) || '预览失败' }, 500)
    }
    const data = readFileSync(target)
    try { unlinkSync(target) } catch { /* temp */ }
    return new Response(data, { headers: { 'content-type': 'audio/mpeg', 'cache-control': 'no-store' } })
  }))

  register('/api/bookaudio/recut', ['POST'], safe(async (request) => {
    const body = await request.json()
    const { out, label } = body
    const start = Number(body.start)
    const end = Number(body.end)
    if (!out || !label || !(end > start)) return jsonResponse({ error: '参数不正确' }, 400)
    const result = await run(['-m', 'book_audio.cli', 'recut', '--out', out, '--label', label,
      '--start', String(start), '--end', String(end)], 120000)
    const data = parseJson(result.stdout)
    if (result.code !== 0 || !data) return jsonResponse({ error: result.stderr.slice(-500) || '保存失败' }, 500)
    return jsonResponse(data)
  }))

  register('/api/bookaudio/open', ['POST'], safe(async (request) => {
    const body = await request.json()
    if (!body.path || !existsSync(body.path)) return jsonResponse({ error: '目录不存在' }, 400)
    const child = spawn('open', [body.path], { detached: true, stdio: 'ignore' })
    child.unref()
    return jsonResponse({ ok: true })
  }))

  register('/api/bookaudio/exportall', ['POST'], safe(async (request) => {
    const body = await request.json()
    const out = body.out
    if (!out || !existsSync(out)) return jsonResponse({ error: '找不到输出目录' }, 400)
    const format = body.format === 'wav' ? 'wav' : 'mp3'
    const bitrate = [192, 320].includes(Number(body.bitrate)) ? Number(body.bitrate) : 192
    const result = await run(['-m', 'book_audio.cli', 'exportall', '--out', out,
      '--format', format, '--bitrate', String(bitrate)])
    const data = parseJson(result.stdout)
    if (result.code !== 0 || !data) return jsonResponse({ error: result.stderr.slice(-500) || '导出失败' }, 500)
    return jsonResponse(data)
  }))

  register('/api/bookaudio/snapshot', ['POST'], safe(async (request) => {
    const body = await request.json()
    if (!body.out || !existsSync(body.out)) return jsonResponse({ error: '找不到输出目录' }, 400)
    const result = await run(['-m', 'book_audio.cli', 'snapshot', '--out', body.out,
      '--label', String(body.label || 'edit')], 180000)
    const data = parseJson(result.stdout)
    if (result.code !== 0 || !data) return jsonResponse({ error: result.stderr.slice(-600) || '快照失败' }, 500)
    return jsonResponse(data)
  }))

  register('/api/bookaudio/undo', ['POST'], safe(async (request) => {
    const body = await request.json()
    if (!body.out || !existsSync(body.out)) return jsonResponse({ error: '找不到输出目录' }, 400)
    const result = await run(['-m', 'book_audio.cli', 'undo', '--out', body.out], 180000)
    const data = parseJson(result.stdout)
    if (result.code !== 0 || !data) return jsonResponse({ error: result.stderr.slice(-600) || '撤销失败' }, 500)
    return jsonResponse(data)
  }))

  register('/api/bookaudio/applytext', ['POST'], safe(async (request) => {
    const body = await request.json()
    if (!body.out || !existsSync(body.out)) return jsonResponse({ error: '找不到输出目录' }, 400)
    if (!body.text || !String(body.text).trim()) return jsonResponse({ error: '文字稿是空的' }, 400)
    const file = join(tmpdir(), `bookaudio-apply-${process.pid}-${Date.now()}.txt`)
    writeFileSync(file, String(body.text), 'utf8')
    try {
      const result = await run(['-m', 'book_audio.cli', 'applytext', '--out', body.out, '--text-file', file], 180000)
      const data = parseJson(result.stdout)
      if (result.code !== 0 || !data) return jsonResponse({ error: result.stderr.slice(-800) || '重切失败' }, 500)
      return jsonResponse(data)
    } finally {
      try { unlinkSync(file) } catch { /* temp */ }
    }
  }))
}
