(() => {
  const $ = (s) => document.querySelector(s)
  const enc = encodeURIComponent
  const fmt = (n) => (Number.isFinite(Number(n)) ? Number(n).toFixed(2) : '0.00')

  const S = {
    pdf: null, audio: null, out: '', outRoot: '', report: null, segments: [],
    sel: 0, editing: false, rows: [], drag: null, zoom: null, zoomScale: 1,
    audioDuration: 0, busy: false, estimate: 45, started: 0,
  }

  const audioEl = new Audio()
  audioEl.preload = 'auto'

  function toast(text, kind = '') {
    const el = $('#toast')
    el.textContent = text
    el.className = kind === 'err' ? 'show err' : 'show'
    clearTimeout(toast.timer)
    toast.timer = setTimeout(() => { el.className = '' }, 2600)
  }

  async function api(path, options) {
    const response = await fetch(path, options)
    const text = await response.text()
    let data = null
    try { data = text ? JSON.parse(text) : null } catch { data = { error: text } }
    if (!response.ok) throw new Error((data && data.error) || `请求失败 ${response.status}`)
    return data
  }

  const post = (path, body) => api(path, {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
  })

  function pageUrl(segment, width) {
    if (!segment || !segment.page || !S.report) return ''
    return `/api/page?pdf=${enc(S.report.pdf)}&page=${segment.page}&part=${enc(segment.part || '')}&w=${width}`
  }

  function wordsFor(segment) {
    const words = (S.report && S.report.asr && S.report.asr.words) || []
    const text = words.filter((w) => w.s >= segment.start && w.s < segment.end).map((w) => w.w).join(' ')
    return text || segment.text || ''
  }

  function pageLabel(segment, index) {
    const page = segment.page || index + 1
    const part = segment.part ? (segment.part === 'a' ? '·上' : '·下') : ''
    return `第 ${page} 页${part}`
  }

  async function upload(file, kind) {
    const response = await fetch(`/api/upload?name=${enc(file.name)}`, { method: 'POST', body: file })
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || '上传失败')
    if (kind === 'pdf') {
      S.pdf = data
      S.outRoot = S.outRoot || data.outDir
      $('#pdfName').textContent = data.name
      $('#pdfBtn').classList.add('active')
    } else {
      S.audio = data
      $('#audioName').textContent = data.name
      $('#audioBtn').classList.add('active')
      try {
        const url = URL.createObjectURL(file)
        const probe = new Audio(url)
        probe.addEventListener('loadedmetadata', () => {
          S.audioDuration = probe.duration || 0
          URL.revokeObjectURL(url)
        })
      } catch { /* optional */ }
    }
    updateButtons()
  }

  function updateButtons() {
    const ready = !!S.pdf && !!S.audio
    $('#splitBtn').disabled = S.busy || !ready
    $('#matchHint').textContent = S.report ? '已匹配；换素材后可重新匹配'
      : ready ? '点击开始识别与按页匹配' : '先上传 PDF 和音频'
    $('#undoBtn').disabled = !S.report || S.busy
    $('#openBtn').disabled = !S.report
  }

  function showProgress() {
    const panel = $('#progress')
    panel.classList.remove('hidden')
    S.started = Date.now()
    const tick = () => {
      const elapsed = (Date.now() - S.started) / 1000
      const ratio = Math.min(0.95, elapsed / Math.max(S.estimate, 1))
      $('#pBar').style.width = `${Math.max(3, ratio * 100)}%`
      $('#pTime').textContent = `${Math.round(elapsed)}s / 预计 ${Math.round(S.estimate)}s`
    }
    tick()
    clearInterval(showProgress.timer)
    showProgress.timer = setInterval(tick, 300)
  }

  function hideProgress() {
    clearInterval(showProgress.timer)
    $('#progress').classList.add('hidden')
  }

  async function split() {
    if (!S.pdf || !S.audio) { toast('先上传 PDF 和音频', 'err'); return }
    S.busy = true
    updateButtons()
    S.estimate = Math.max(20, (S.audioDuration || 0) * 0.18 + 15)
    showProgress()
    try {
      const data = await post('/api/split', {
        pdf: S.pdf.path, audio: S.audio.path, out: S.outRoot || undefined, unit: 'auto', language: 'en',
      })
      S.out = data.summary.output
      S.outRoot = S.out
      await loadReport()
      hideProgress()
      toast(`匹配完成：${S.segments.length} 页`)
    } catch (error) {
      hideProgress()
      toast(String(error.message || error), 'err')
    } finally {
      S.busy = false
      updateButtons()
      $('#splitBtn').textContent = '开始匹配'
    }
  }

  async function loadReport() {
    const report = await api(`/api/report?out=${enc(S.out)}`)
    S.report = report
    S.segments = report.segments || []
    if (S.sel >= S.segments.length) S.sel = 0
    $('#editSec').hidden = false
    $('#outSec').hidden = false
    render()
  }

  function render() {
    renderPages()
    renderText()
    renderTrack()
    renderControls()
    renderOutput()
    $('#subtitle').textContent = S.report
      ? `${String(S.report.pdf).split('/').pop()} · ${S.segments.length} 页 · ${fmt(S.report.duration_s)} 秒`
      : '上传 PDF 与音频，自动按页对齐'
    updateButtons()
  }

  function renderPages() {
    const host = $('#pages')
    host.innerHTML = ''
    S.segments.forEach((segment, index) => {
      const card = document.createElement('div')
      card.className = `page${index === S.sel ? ' active' : ''}`
      card.innerHTML = `
        <div class="thumb">${pageUrl(segment, 260)
          ? `<img src="${pageUrl(segment, 260)}" alt="" />`
          : '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:#8ea3bb;font-size:11px">新段</div>'}
          <span class="zoom-badge">🔍</span>
        </div>
        <b>${pageLabel(segment, index)}</b>
        <small>顺序 ${index + 1} · ${fmt(segment.duration)} 秒</small>`
      card.addEventListener('click', () => select(index))
      const thumb = card.querySelector('.thumb')
      thumb.addEventListener('click', (event) => {
        event.stopPropagation()
        select(index)
        if (pageUrl(segment, 1200)) openZoom(segment)
      })
      host.appendChild(card)
    })
  }

  function select(index) {
    if (index < 0 || index >= S.segments.length) return
    S.sel = index
    const segment = S.segments[index]
    try { audioEl.currentTime = segment.start } catch { /* ignore */ }
    renderPages()
    renderText()
    renderTrack()
    renderControls()
  }

  function renderText() {
    const body = $('#textBody')
    if (S.editing) {
      body.innerHTML = `<div class="edit-area">
        <textarea id="rowsArea"></textarea>
        <div class="edit-actions">
          <button id="applyEdit" class="primary">应用文字切分</button>
          <button id="cancelEdit">取消</button>
          <button id="addLine">新增一行</button>
          <span class="hint">每行一段 · 空行忽略</span>
        </div>
      </div>`
      const area = $('#rowsArea')
      area.value = S.rows.join('\n')
      $('#applyEdit').addEventListener('click', applyText)
      $('#cancelEdit').addEventListener('click', () => { S.editing = false; renderText() })
      $('#addLine').addEventListener('click', () => { area.value += '\n' })
      return
    }
    body.innerHTML = ''
    S.segments.forEach((segment, index) => {
      const row = document.createElement('div')
      row.className = `trow${index === S.sel ? ' active' : ''}`
      row.innerHTML = `<div class="no">PDF ${segment.page || index + 1} 页</div><div class="tx"></div>`
      row.querySelector('.tx').textContent = wordsFor(segment) || '（无旁白）'
      row.addEventListener('click', () => select(index))
      body.appendChild(row)
    })
  }

  function startEdit() {
    S.rows = S.segments.map((segment) => wordsFor(segment) || segment.text || '')
    S.editing = true
    renderText()
  }

  async function applyText() {
    const text = $('#rowsArea') ? $('#rowsArea').value : S.rows.join('\n')
    const lines = text.split('\n').map((line) => line.trim()).filter(Boolean)
    if (!lines.length) { toast('文字稿是空的', 'err'); return }
    try {
      await post('/api/snapshot', { out: S.out, label: 'text' })
      await post('/api/applytext', { out: S.out, text: lines.join('\n') })
      S.editing = false
      await loadReport()
      toast('已按文字稿重新切分')
    } catch (error) {
      toast(String(error.message || error), 'err')
    }
  }

  function boundaryTime(index) {
    if (S.drag && S.drag.index === index) return S.drag.t
    return S.segments[index].end
  }

  function renderTrack() {
    const host = $('#track')
    const total = Math.max(Number(S.report && S.report.duration_s) || 0.001, 0.001)
    host.innerHTML = ''
    S.segments.forEach((segment, index) => {
      const start = S.drag && S.drag.index === index ? S.drag.t : segment.start
      const end = S.drag && S.drag.index === index + 1 ? S.drag.t : segment.end
      const block = document.createElement('div')
      block.className = `blk${index === S.sel ? ' active' : ''}`
      block.style.left = `${(start / total) * 100}%`
      block.style.width = `${Math.max(0.25, ((end - start) / total) * 100)}%`
      block.textContent = index + 1
      block.addEventListener('click', () => select(index))
      host.appendChild(block)
    })
    S.segments.slice(0, -1).forEach((segment, index) => {
      const handle = document.createElement('div')
      handle.className = `handle${S.drag && S.drag.index === index ? ' active' : ''}`
      handle.style.left = `${(boundaryTime(index) / total) * 100}%`
      handle.innerHTML = '<i></i>'
      handle.addEventListener('pointerdown', (event) => startDrag(event, index))
      host.appendChild(handle)
    })
  }

  function startDrag(event, index) {
    event.preventDefault()
    event.stopPropagation()
    S.drag = { index, t: boundaryTime(index) }
    event.target.setPointerCapture(event.pointerId)
    renderTrack()
  }

  function trackTime(event) {
    const rect = $('#track').getBoundingClientRect()
    const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width))
    return ratio * Math.max(Number(S.report.duration_s) || 0.001, 0.001)
  }

  $('#track')?.addEventListener('pointermove', (event) => {
    if (!S.drag) return
    const left = S.segments[S.drag.index]
    const right = S.segments[S.drag.index + 1]
    if (!left || !right) return
    const raw = trackTime(event)
    S.drag.t = Math.min(Math.max(raw, left.start + 0.3), Math.min(right.end - 0.3, left.end + 4))
    renderTrack()
  })

  $('#track')?.addEventListener('pointerup', () => {
    if (!S.drag) return
    const drag = S.drag
    S.drag = null
    if (Math.abs(drag.t - S.segments[drag.index].end) > 0.03) commitBoundary(drag.index, drag.t)
    renderTrack()
  })

  async function commitBoundary(index, time) {
    const left = S.segments[index]
    const right = S.segments[index + 1]
    if (!left || !right) return
    try {
      await post('/api/snapshot', { out: S.out, label: 'boundary' })
      await post('/api/recut', { out: S.out, label: left.label, start: left.start, end: time })
      await post('/api/recut', { out: S.out, label: right.label, start: time, end: right.end })
      await loadReport()
      toast(`切点已移到 ${fmt(time)} 秒`)
    } catch (error) {
      toast(String(error.message || error), 'err')
    }
  }

  function renderControls() {
    const host = $('#controls')
    const segment = S.segments[S.sel]
    if (!segment) { host.innerHTML = ''; return }
    host.innerHTML = `
      <div class="col">
        <label>${pageLabel(segment, S.sel)} · ${segment.label}</label>
        <audio controls src="/api/audio?out=${enc(S.out)}&file=${enc(segment.file)}&t=${Date.now()}"></audio>
      </div>
      <div class="col"><label>开始（秒）</label>
        <div class="inline"><button id="startMinus">−0.1</button><input id="startInput" value="${fmt(segment.start)}" /><button id="startPlus">+0.1</button></div>
      </div>
      <div class="col"><label>结束（秒）</label>
        <div class="inline"><button id="endMinus">−0.1</button><input id="endInput" value="${fmt(segment.end)}" /><button id="endPlus">+0.1</button></div>
      </div>
      <button id="snapPrev">贴齐上页</button>
      <button id="snapNext">贴齐下页</button>
      <button id="previewBtn">试听</button>
      <button id="saveBtn" class="primary">保存</button>
      <button id="prevPage">◀</button>
      <button id="nextPage">▶</button>`
    const startInput = $('#startInput')
    const endInput = $('#endInput')
    const shift = (input, delta) => { input.value = fmt(Number(input.value) + delta) }
    $('#startMinus').addEventListener('click', () => shift(startInput, -0.1))
    $('#startPlus').addEventListener('click', () => shift(startInput, 0.1))
    $('#endMinus').addEventListener('click', () => shift(endInput, -0.1))
    $('#endPlus').addEventListener('click', () => shift(endInput, 0.1))
    $('#snapPrev').addEventListener('click', () => { if (S.sel > 0) startInput.value = fmt(S.segments[S.sel - 1].end) })
    $('#snapNext').addEventListener('click', () => {
      if (S.sel < S.segments.length - 1) endInput.value = fmt(S.segments[S.sel + 1].start)
    })
    $('#previewBtn').addEventListener('click', () => previewCut(startInput.value, endInput.value))
    $('#saveBtn').addEventListener('click', () => saveCut(startInput.value, endInput.value))
    $('#prevPage').addEventListener('click', () => select(S.sel - 1))
    $('#nextPage').addEventListener('click', () => select(S.sel + 1))
  }

  async function previewCut(start, end) {
    const s = Number(start)
    const e = Number(end)
    if (!(e > s)) { toast('结束时间必须大于开始时间', 'err'); return }
    try {
      const url = `/api/preview?out=${enc(S.out)}&start=${s}&end=${e}&t=${Date.now()}`
      const response = await fetch(url)
      if (!response.ok) throw new Error(await response.text() || '试听失败')
      const blob = await response.blob()
      audioEl.pause()
      new Audio(URL.createObjectURL(blob)).play()
      toast('试听中…')
    } catch (error) {
      toast(String(error.message || error), 'err')
    }
  }

  async function saveCut(start, end) {
    const s = Number(start)
    const e = Number(end)
    if (!(e > s)) { toast('结束时间必须大于开始时间', 'err'); return }
    const segment = S.segments[S.sel]
    try {
      await post('/api/snapshot', { out: S.out, label: 'recut' })
      await post('/api/recut', { out: S.out, label: segment.label, start: s, end: e })
      await loadReport()
      toast(`已保存：${fmt(s)} – ${fmt(e)} 秒`)
    } catch (error) {
      toast(String(error.message || error), 'err')
    }
  }

  async function undo() {
    try {
      const data = await post('/api/undo', { out: S.out })
      if (data.report) {
        S.report = data.report
        S.segments = data.report.segments || []
        render()
        toast('已撤销上一次修改')
      }
    } catch (error) {
      toast(String(error.message || error), 'err')
    }
  }

  async function exportAll() {
    const value = $('#format').value
    const format = value === 'wav' ? 'wav' : 'mp3'
    const bitrate = value === 'mp3-320' ? 320 : 192
    try {
      const data = await post('/api/exportall', { out: S.out, format, bitrate })
      $('#exportHint').textContent = `已导出 ${data.count} 个文件到 ${data.dir}`
      toast(`已导出 ${data.count} 个文件`)
    } catch (error) {
      toast(String(error.message || error), 'err')
    }
  }

  function openZoom(segment) {
    S.zoom = segment
    S.zoomScale = 1
    $('#zoom').classList.remove('hidden')
    updateZoom()
  }

  function updateZoom() {
    if (!S.zoom) return
    $('#zoomImg').src = pageUrl(S.zoom, 1800)
    const width = Math.round(window.innerWidth * 0.9 * S.zoomScale)
    $('#zoomImg').style.width = `${width}px`
    $('#zoomPct').textContent = `${Math.round(S.zoomScale * 100)}%`
  }

  function closeZoom() {
    S.zoom = null
    $('#zoom').classList.add('hidden')
  }

  $('#pdfBtn').addEventListener('click', () => $('#pdfInput').click())
  $('#audioBtn').addEventListener('click', () => $('#audioInput').click())
  $('#pdfInput').addEventListener('change', (event) => {
    const file = event.target.files && event.target.files[0]
    if (file) upload(file, 'pdf').catch((error) => toast(String(error.message || error), 'err'))
    event.target.value = ''
  })
  $('#audioInput').addEventListener('change', (event) => {
    const file = event.target.files && event.target.files[0]
    if (file) upload(file, 'audio').catch((error) => toast(String(error.message || error), 'err'))
    event.target.value = ''
  })
  $('#splitBtn').addEventListener('click', split)
  $('#undoBtn').addEventListener('click', undo)
  $('#openBtn').addEventListener('click', () => { if (S.out) post('/api/open', { path: S.out }).catch(() => {}) })
  $('#editTextBtn').addEventListener('click', startEdit)
  $('#exportBtn').addEventListener('click', exportAll)
  $('#outRoot').addEventListener('input', (event) => { S.outRoot = event.target.value })
  $('#zoomClose').addEventListener('click', closeZoom)
  $('#zoomIn').addEventListener('click', () => { S.zoomScale = Math.min(4, S.zoomScale + 0.25); updateZoom() })
  $('#zoomOut').addEventListener('click', () => { S.zoomScale = Math.max(0.5, S.zoomScale - 0.25); updateZoom() })
  $('#zoom').addEventListener('click', (event) => { if (event.target.id === 'zoom') closeZoom() })
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && S.zoom) closeZoom()
  })

  function renderOutput() {
    if (S.outRoot) $('#outRoot').value = S.outRoot
    $('#exportHint').textContent = '导出会写到当前结果目录下的「导出-<格式>」子目录；换目录请在下次匹配前设置。'
  }

  api('/api/health').catch(() => toast('本地服务未响应', 'err'))
  updateButtons()
})()
