window.__ModuleLoader__.load({
  id: '@local/dsh-book-audio-studio',
  factory(require) {
    const React = require('react')
    const h = React.createElement
    const { useEffect, useRef, useState } = React

    const colors = {
      text: '#e9f1fb',
      sub: '#8ea3bb',
      bg: 'radial-gradient(1100px 520px at 12% -8%, rgba(91,140,255,0.20), transparent 60%), radial-gradient(900px 480px at 88% 6%, rgba(87,200,255,0.12), transparent 55%), #0b1220',
      layer: 'rgba(20,29,44,0.70)',
      layer2: 'rgba(32,45,66,0.86)',
      border: 'rgba(255,255,255,0.09)',
      border2: 'rgba(255,255,255,0.18)',
      brand: '#5b8cff',
      grad: 'linear-gradient(135deg, #5b8cff, #57c8ff)',
      ok: '#43d17c',
      err: '#ff6b6b',
      warn: '#f5b74e',
    }

    const input = {
      height: 32, padding: '0 10px', borderRadius: 9,
      border: `1px solid ${colors.border}`, background: colors.layer,
      color: colors.text, fontSize: 13, boxSizing: 'border-box', width: '100%',
    }
    const select = { ...input, width: 'auto', minWidth: 130 }

    const enc = encodeURIComponent
    const baseName = (path) => (path || '').split('/').pop()
    const fmt = (value) => (Number.isFinite(Number(value)) ? Number(value).toFixed(2) : '0.00')

    function btn(label, onClick, opts = {}) {
      return h('button', {
        type: 'button',
        onClick,
        disabled: opts.disabled,
        style: {
          height: 32, padding: '0 12px', borderRadius: 9,
          border: `1px solid ${opts.primary ? 'transparent' : colors.border}`,
          background: opts.primary ? colors.grad : colors.layer,
          color: opts.primary ? '#fff' : colors.text,
          fontSize: 13, fontWeight: opts.primary ? 600 : 500,
          cursor: opts.disabled ? 'not-allowed' : 'pointer',
          opacity: opts.disabled ? 0.5 : 1, whiteSpace: 'nowrap',
          backdropFilter: 'blur(8px)',
        },
      }, label)
    }

    function defaultOut(pdf) {
      if (!pdf) return ''
      const cut = pdf.lastIndexOf('/')
      const dir = cut >= 0 ? pdf.slice(0, cut) : '.'
      return `${dir}/切分输出/${pdf.slice(cut + 1).replace(/\.pdf$/i, '')}`
    }

    async function callJson(url, options) {
      const response = await fetch(url, options)
      let data = null
      const text = await response.text()
      try { data = text ? JSON.parse(text) : null } catch { data = { error: text } }
      if (!response.ok) throw new Error((data && data.error) || `请求失败 ${response.status}`)
      return data
    }

    function DockButton({ onOpen }) {
      return h('button', {
        type: 'button',
        title: '打开绘本切分工作台',
        onClick: onOpen,
        style: {
          display: 'inline-flex', alignItems: 'center', gap: 6,
          height: 30, padding: '0 12px', margin: '2px 0 0',
          borderRadius: 999, border: `1px solid ${colors.border2}`,
          background: colors.layer, color: colors.text,
          fontSize: 12.5, fontWeight: 600, cursor: 'pointer',
        },
      }, h('span', { style: { fontSize: 13 } }, '🎧'), '绘本切分')
    }

    function Label({ children }) {
      return h('div', { style: { fontSize: 12, color: colors.sub, marginBottom: 4 } }, children)
    }

    function UploadZone({ label, accept, busy, file, onPick, onError }) {
      const [over, setOver] = useState(false)
      const inputRef = useRef(null)
      const choose = () => { if (inputRef.current) inputRef.current.click() }
      return h('div', {
        onDragOver: (event) => { event.preventDefault(); setOver(true) },
        onDragLeave: () => setOver(false),
        onDrop: (event) => {
          event.preventDefault()
          setOver(false)
          const picked = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0]
          if (picked) onPick(picked)
          else onError('没有读到文件')
        },
        style: {
          border: `1.5px dashed ${over ? colors.brand : colors.border2}`,
          borderRadius: 12, padding: '12px 14px',
          background: over ? colors.layer2 : 'transparent',
          transition: 'border-color .15s, background .15s',
        },
      },
      h('input', {
        ref: inputRef, type: 'file', accept,
        onChange: (event) => {
          const picked = event.target.files && event.target.files[0]
          if (picked) onPick(picked)
          event.target.value = ''
        },
        style: { display: 'none' },
      }),
      h('div', { style: { display: 'flex', alignItems: 'center', gap: 10 } },
        h('div', { style: { flex: 1, minWidth: 0 } },
          h('div', { style: { fontSize: 13, fontWeight: 600 } }, label),
          h('div', {
            style: { fontSize: 12, color: colors.sub, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
          }, busy ? '上传中…' : file ? `${file.name} · ${(file.size / 1048576).toFixed(1)} MB` : '拖到这里，或点右侧选择文件'),
        ),
        btn(busy ? '上传中…' : file ? '重选' : '选择文件', choose, { disabled: busy }),
      ))
    }

    function PageStudio({ ctx, onMode }) {
      const [pdfFile, setPdfFile] = useState(null)
      const [audioFile, setAudioFile] = useState(null)
      const [outDir, setOutDir] = useState('')
      const [uploading, setUploading] = useState('')
      const [report, setReport] = useState(null)
      const [sel, setSel] = useState(0)
      const [busy, setBusy] = useState(false)
      const [splitting, setSplitting] = useState(false)
      const [audioDuration, setAudioDuration] = useState(0)
      const [estimate, setEstimate] = useState(45)
      const [elapsed, setElapsed] = useState(0)
      const [error, setError] = useState('')
      const [notice, setNotice] = useState('')
      const [startText, setStartText] = useState('')
      const [endText, setEndText] = useState('')
      const [audioStamp, setAudioStamp] = useState(0)
      const [previewUrl, setPreviewUrl] = useState('')
      const previewRef = useRef('')
      const busyRef = useRef(false)
      const pdfInput = useRef(null)
      const audioInput = useRef(null)
      const trackRef = useRef(null)
      const [outRoot, setOutRoot] = useState('')
      const [format, setFormat] = useState('mp3-192')
      const [exporting, setExporting] = useState(false)
      const [exportResult, setExportResult] = useState(null)
      const [zoom, setZoom] = useState(null)
      const [zoomScale, setZoomScale] = useState(1)
      const [editing, setEditing] = useState(false)
      const [rows, setRows] = useState([])
      const [drag, setDrag] = useState(null)
      const rowsHistory = useRef([])

      const segments = (report && report.segments) || []
      const current = segments[sel] || null
      const words = (report && report.asr && report.asr.words) || []
      const total = (report && report.duration_s) || 0

      useEffect(() => () => {
        if (previewRef.current) URL.revokeObjectURL(previewRef.current)
      }, [])

      useEffect(() => {
        if (!busy) return undefined
        const started = Date.now()
        const timer = setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000)
        return () => clearInterval(timer)
      }, [busy])

      useEffect(() => {
        if (current && !busyRef.current) {
          setStartText(String(current.start))
          setEndText(String(current.end))
        }
      }, [report, sel])

      const pick = (index) => {
        setSel(index)
        setError('')
        setNotice('')
      }

      const upload = async (file, kind) => {
        if (!file) return
        setUploading(kind)
        setError('')
        try {
          const response = await fetch(`/api/bookaudio/upload?name=${enc(file.name)}`, { method: 'POST', body: file })
          const data = await response.json()
          if (!response.ok) throw new Error(data.error || '上传失败')
          if (kind === 'pdf') {
            setPdfFile(data)
            if (data.outDir) setOutRoot(data.outDir)
          } else {
            setAudioFile(data)
            try {
              const url = URL.createObjectURL(file)
              const probe = new Audio(url)
              probe.addEventListener('loadedmetadata', () => {
                setAudioDuration(probe.duration || 0)
                URL.revokeObjectURL(url)
              })
            } catch { /* duration optional */ }
          }
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setUploading('')
        }
      }

      const split = async () => {
        if (!pdfFile || !audioFile) { setError('先上传 PDF 和音频'); return }
        setBusy(true)
        busyRef.current = true
        setSplitting(true)
        setEstimate(Math.max(20, (audioDuration || 0) * 0.18 + 15))
        setError('')
        setNotice('')
        try {
          const data = await callJson('/api/bookaudio/split', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ pdf: pdfFile.path, audio: audioFile.path, out: outRoot || undefined, unit: 'auto', language: 'en' }),
          })
          const target = data.summary.output
          const rep = await callJson(`/api/bookaudio/report?out=${enc(target)}`)
          setOutDir(target)
          setOutRoot(target)
          setReport(rep)
          setSel(0)
          setAudioStamp((value) => value + 1)
          setNotice(`匹配完成：${rep.segments.length} 页`)
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setBusy(false)
          busyRef.current = false
          setSplitting(false)
        }
      }

      const reload = async () => {
        const rep = await callJson(`/api/bookaudio/report?out=${enc(outDir)}`)
        setReport(rep)
        setAudioStamp((value) => value + 1)
      }

      const save = async () => {
        if (!current) return
        const start = Number(startText)
        const end = Number(endText)
        if (!(end > start)) { setError('结束时间必须大于开始时间'); return }
        setBusy(true)
        setError('')
        try {
          await snapshot('recut')
          await callJson('/api/bookaudio/recut', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ out: outDir, label: current.label, start, end }),
          })
          await reload()
          setNotice(`已保存：${fmt(start)} – ${fmt(end)} 秒`)
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setBusy(false)
        }
      }

      const preview = async () => {
        if (!current) return
        const start = Number(startText)
        const end = Number(endText)
        if (!(end > start)) { setError('结束时间必须大于开始时间'); return }
        setBusy(true)
        setError('')
        try {
          const url = `/api/bookaudio/preview?out=${enc(outDir)}&start=${start}&end=${end}&t=${Date.now()}`
          const response = await fetch(url)
          if (!response.ok) throw new Error(await response.text() || '试听失败')
          const blob = await response.blob()
          if (previewRef.current) URL.revokeObjectURL(previewRef.current)
          previewRef.current = URL.createObjectURL(blob)
          setPreviewUrl(previewRef.current)
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setBusy(false)
        }
      }

      const shift = (which, delta) => {
        if (which === 'start') setStartText((text) => fmt(Number(text || 0) + delta))
        else setEndText((text) => fmt(Number(text || 0) + delta))
      }
      const snapPrev = () => { const before = segments[sel - 1]; if (before) setStartText(String(before.end)) }
      const snapNext = () => { const after = segments[sel + 1]; if (after) setEndText(String(after.start)) }

      const updateRows = (next) => {
        rowsHistory.current.push(rows)
        if (rowsHistory.current.length > 50) rowsHistory.current.shift()
        setRows(next)
      }

      const undoRows = () => {
        const previous = rowsHistory.current.pop()
        if (previous) setRows(previous)
      }

      const startEdit = () => {
        setEditing(true)
        rowsHistory.current = []
        setRows(segments.map((segment) => wordsFor(segment) || segment.text || ''))
        setError('')
      }

      const mergeRow = (index) => {
        if (index <= 0) return
        const next = rows.slice()
        next[index - 1] = `${next[index - 1]} ${next[index]}`.trim()
        next.splice(index, 1)
        updateRows(next)
      }

      const onRowKey = (event, index) => {
        if ((event.metaKey || event.ctrlKey) && String(event.key).toLowerCase() === 'z') {
          event.preventDefault()
          undoRows()
          return
        }
        if (event.key === 'Enter') {
          event.preventDefault()
          const value = rows[index] || ''
          const pos = event.target.selectionStart == null ? value.length : event.target.selectionStart
          const next = rows.slice()
          next.splice(index, 1, value.slice(0, pos).trim(), value.slice(pos).trim())
          updateRows(next)
        } else if (event.key === 'Backspace'
          && event.target.selectionStart === 0 && event.target.selectionEnd === 0 && index > 0) {
          event.preventDefault()
          mergeRow(index)
        }
      }

      const snapshot = async (label) => {
        try {
          await callJson('/api/bookaudio/snapshot', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ out: outDir, label }),
          })
        } catch { /* best effort */ }
      }

      const undoAudio = async () => {
        if (!outDir) return
        setBusy(true)
        setError('')
        try {
          const data = await callJson('/api/bookaudio/undo', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ out: outDir }),
          })
          if (data.report) {
            setReport(data.report)
            setAudioStamp((value) => value + 1)
            setNotice('已撤销上一次修改')
          }
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setBusy(false)
        }
      }

      const applyEdit = async () => {
        setBusy(true)
        setError('')
        try {
          await snapshot('text')
          await callJson('/api/bookaudio/applytext', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ out: outDir, text: rows.join('\n') }),
          })
          await reload()
          setEditing(false)
          setNotice('已按文字稿重新切分')
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setBusy(false)
        }
      }

      const boundaryTime = (index) => (drag && drag.index === index ? drag.t : segments[index].end)

      const onBoundaryDown = (index) => (event) => {
        event.preventDefault()
        if (event.currentTarget.setPointerCapture) event.currentTarget.setPointerCapture(event.pointerId)
        setDrag({ index, t: segments[index].end })
      }

      const onTrackMove = (event) => {
        if (!drag || !trackRef.current) return
        const rect = trackRef.current.getBoundingClientRect()
        if (!rect.width) return
        const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width))
        const left = segments[drag.index]
        const right = segments[drag.index + 1]
        if (!left || !right) return
        const lo = Math.max(left.start + 0.3, left.end - 4)
        const hi = Math.min(right.end - 0.3, left.end + 4)
        const t = Math.min(Math.max(ratio * total, lo), hi)
        setDrag({ index: drag.index, t })
      }

      const onTrackUp = async () => {
        if (!drag) return
        const index = drag.index
        const t = drag.t
        setDrag(null)
        if (Math.abs(t - segments[index].end) < 0.03) return
        setBusy(true)
        setError('')
        try {
          await snapshot('boundary')
          const left = segments[index]
          const right = segments[index + 1]
          await callJson('/api/bookaudio/recut', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ out: outDir, label: left.label, start: left.start, end: t }),
          })
          await callJson('/api/bookaudio/recut', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ out: outDir, label: right.label, start: t, end: right.end }),
          })
          await reload()
          setNotice(`切点已移到 ${fmt(t)} 秒`)
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setBusy(false)
        }
      }

      const openFolder = () => {
        if (!outDir) return
        callJson('/api/bookaudio/open', {
          method: 'POST', headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ path: outDir }),
        }).catch((failure) => setError(String(failure.message || failure)))
      }

      const pageUrl = (segment, width) => segment.page
        ? `/api/bookaudio/page?pdf=${enc(report.pdf)}&page=${segment.page}&part=${enc(segment.part || '')}&w=${width}`
        : ''

      const wordsFor = (segment) => words
        .filter((word) => word.s >= segment.start && word.s < segment.end)
        .map((word) => word.w)
        .join(' ')

      const progressOverlay = splitting ? h('div', {
        style: {
          position: 'fixed', right: 20, bottom: 20, zIndex: 40, width: 300,
          background: colors.layer, border: `1px solid ${colors.border}`, borderRadius: 14,
          padding: 14, boxShadow: '0 18px 50px rgba(0,0,0,0.45)',
        },
      },
      h('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 8 } },
        h('b', { style: { fontSize: 12.5 } }, '正在识别并对齐…'),
        h('span', { style: { fontSize: 11.5, color: colors.sub } }, `${elapsed}s / 预计 ${Math.round(estimate)}s`)),
      h('div', { style: { height: 6, borderRadius: 3, background: colors.border, overflow: 'hidden' } },
        h('i', {
          style: {
            display: 'block', height: '100%',
            width: `${Math.max(3, Math.min(95, (elapsed / Math.max(estimate, 1)) * 100))}%`,
            background: colors.brand, transition: 'width .3s',
          },
        })),
      ) : null

      const chooseOut = async () => {
        try {
          const picked = await ctx.uiWorkspace.pickDirectory()
          if (picked) setOutRoot(picked)
        } catch { /* optional */ }
      }

      const exportAll = async () => {
        if (!report) return
        setExporting(true)
        setError('')
        try {
          const data = await callJson('/api/bookaudio/exportall', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({
              out: outDir,
              format: format === 'wav' ? 'wav' : 'mp3',
              bitrate: format === 'mp3-320' ? 320 : 192,
            }),
          })
          setExportResult(data)
          setNotice(`已导出 ${data.count} 个文件`)
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setExporting(false)
        }
      }

      const header = h('div', {
        style: {
          height: 50, display: 'flex', alignItems: 'center', gap: 8, padding: '0 14px',
          borderBottom: `1px solid ${colors.border}`, background: 'rgba(12,19,30,0.78)',
          backdropFilter: 'blur(14px)', flexShrink: 0,
        },
      },
      h('button', {
        type: 'button', onClick: () => ctx.layout.selectPanel('conversation'),
        style: {
          height: 28, padding: '0 10px', borderRadius: 8, border: `1px solid ${colors.border}`,
          background: 'transparent', color: colors.text, fontSize: 12.5, cursor: 'pointer',
        },
      }, '← 对话'),
      h('div', { style: { fontSize: 14, fontWeight: 650, marginLeft: 4 } }, '绘本切分'),
      h('div', {
        style: { fontSize: 11, color: colors.sub, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: 420 },
      }, report ? `${baseName(report.pdf)} · ${segments.length} 页 · ${fmt(total)} 秒` : ''),
      h('div', { style: { flex: 1 } }),
      report ? btn('撤销', undoAudio, { disabled: busy }) : null,
      report ? btn('打开目录', openFolder) : null,
      )

      const uploadButton = (icon, label, active, onClick) => h('button', {
        type: 'button', onClick,
        style: {
          flex: 1, height: 52, borderRadius: 14, cursor: 'pointer',
          border: `1.5px solid ${active ? colors.brand : colors.border2}`,
          background: active ? colors.layer2 : colors.layer,
          color: colors.text, fontSize: 14, fontWeight: 600,
          display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
        },
      }, h('span', { style: { fontSize: 16 } }, icon), label)

      const uploadRow = h('div', { style: { display: 'flex', gap: 10 } },
        h('input', {
          ref: pdfInput, type: 'file', accept: '.pdf', style: { display: 'none' },
          onChange: (event) => { const file = event.target.files && event.target.files[0]; if (file) upload(file, 'pdf'); event.target.value = '' },
        }),
        h('input', {
          ref: audioInput, type: 'file', accept: '.mp3,.m4a,.wav,.aac,.flac', style: { display: 'none' },
          onChange: (event) => { const file = event.target.files && event.target.files[0]; if (file) upload(file, 'audio'); event.target.value = '' },
        }),
        uploadButton('📄', uploading === 'pdf' ? '上传中…' : pdfFile ? `PDF：${baseName(pdfFile.name)}` : '上传 PDF', !!pdfFile, () => { if (pdfInput.current) pdfInput.current.click() }),
        uploadButton('🎵', uploading === 'audio' ? '上传中…' : audioFile ? `音频：${baseName(audioFile.name)}` : '上传音频', !!audioFile, () => { if (audioInput.current) audioInput.current.click() }),
        )

      const matchRow = h('div', { style: { display: 'flex', alignItems: 'center', gap: 10 } },
        btn(busy ? `匹配中… ${elapsed}s` : '开始匹配', split, { primary: true, disabled: busy || !pdfFile || !audioFile }),
        h('div', { style: { fontSize: 11.5, color: colors.sub } },
          report ? '已匹配；换素材后重新匹配即可' : !pdfFile || !audioFile ? '先上传 PDF 和音频' : '点击开始识别与按页匹配'),
        h('div', { style: { flex: 1 } }),
        error ? h('div', { style: { color: colors.err, fontSize: 12 } }, error) : null,
        )

      const pageStrip = report ? h('div', {
        style: { display: 'flex', gap: 10, overflowX: 'auto', paddingBottom: 4 },
      }, segments.map((segment, index) => {
        const active = index === sel
        return h('button', {
          key: segment.label,
          type: 'button',
          onClick: (event) => {
            pick(index)
            if (event.detail === 2) { setZoomScale(1); setZoom(segment) }
          },
          title: '单击选中，双击看大图',
          style: {
            width: 118, flexShrink: 0, padding: 4, borderRadius: 12, cursor: 'pointer',
            border: `1.5px solid ${active ? colors.brand : colors.border}`,
            background: active ? colors.layer2 : colors.layer,
            display: 'flex', flexDirection: 'column', gap: 4, alignItems: 'center', color: colors.text,
            transition: 'transform .15s, border-color .15s, background .15s',
          },
        },
        h('div', {
          onClick: (event) => {
            event.stopPropagation()
            pick(index)
            setZoomScale(1)
            setZoom(segment)
          },
          title: '点击看大图',
          style: {
            position: 'relative', width: '100%', height: 138, borderRadius: 8,
            overflow: 'hidden', background: '#fff', cursor: 'zoom-in',
          },
        },
        pageUrl(segment, 260)
          ? h('img', { src: pageUrl(segment, 260), alt: '', style: { width: '100%', height: '100%', objectFit: 'contain' } })
          : h('div', {
              style: {
                width: '100%', height: '100%', display: 'flex', alignItems: 'center',
                justifyContent: 'center', color: colors.sub, fontSize: 11,
              },
            }, '新段'),
        h('div', {
          style: {
            position: 'absolute', right: 4, bottom: 4, padding: '1px 5px',
            borderRadius: 6, background: 'rgba(0,0,0,0.55)', color: '#fff', fontSize: 10,
          },
        }, '🔍')),
        h('div', { style: { fontSize: 11.5, fontWeight: 600 } },
          `第 ${segment.page || index + 1} 页${segment.part ? (segment.part === 'a' ? '·上' : '·下') : ''}`),
        h('div', { style: { fontSize: 10, color: colors.sub } }, `顺序 ${index + 1} · ${fmt(segment.duration)} 秒`),
        )
      })) : h('div', {
        style: {
          border: `1px dashed ${colors.border2}`, borderRadius: 12, height: 160,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          color: colors.sub, fontSize: 12,
        },
      }, '上传后这里显示每一页的 PDF 缩略图')

      const textContent = !report
        ? h('div', { style: { color: colors.sub, fontSize: 12 } }, '上传后这里显示识别出的全部文字')
        : editing
          ? h('div', null,
              rows.map((row, index) => h('div', { key: `row-${index}`, style: { display: 'flex', gap: 6, alignItems: 'center', marginBottom: 5 } },
                h('div', { style: { width: 46, flexShrink: 0, fontSize: 11, color: colors.sub } }, `第${index + 1}段`),
                h('input', {
                  value: row,
                  onChange: (event) => {
                    const next = rows.slice()
                    next[index] = event.target.value
                    updateRows(next)
                  },
                  onKeyDown: (event) => onRowKey(event, index),
                  style: { ...input, flex: 1, minWidth: 0, height: 28, fontSize: 12 },
                }),
                btn('删', () => updateRows(rows.filter((_, position) => position !== index))),
              )),
              h('div', { style: { display: 'flex', gap: 8, alignItems: 'center', marginTop: 10, flexWrap: 'wrap' } },
                btn('应用文字切分', applyEdit, { primary: true, disabled: busy }),
                btn('取消', () => setEditing(false)),
                btn('新增一行', () => updateRows([...rows, ''])),
                btn('撤销输入', undoRows),
                h('div', { style: { fontSize: 11, color: colors.sub } }, '回车拆行 · 行首退格合并'),
              ))
          : segments.map((segment, index) => h('div', {
              key: segment.label,
              onClick: () => pick(index),
              style: {
                display: 'flex', gap: 10, padding: '5px 6px', borderRadius: 8, cursor: 'pointer',
                background: index === sel ? colors.layer2 : 'transparent',
              },
            },
            h('div', { style: { width: 66, flexShrink: 0, fontSize: 11, color: colors.sub, paddingTop: 2 } },
              `PDF ${segment.page || index + 1} 页`),
            h('div', { style: { flex: 1, minWidth: 0, fontSize: 12.5, lineHeight: 1.7 } }, wordsFor(segment) || '（无旁白）'),
            ))

      const textCard = h('div', {
        style: { background: colors.layer, border: `1px solid ${colors.border}`, borderRadius: 14, overflow: 'hidden' },
      },
      h('div', {
        style: { height: 38, display: 'flex', alignItems: 'center', gap: 8, padding: '0 12px', borderBottom: `1px solid ${colors.border}` },
      },
      h('b', { style: { fontSize: 12.5 } }, '识别的 MP3 文字'),
      h('div', { style: { flex: 1 } }),
      report && !editing ? btn('编辑文字切分', startEdit) : null,
      ),
      h('div', { style: { maxHeight: 230, overflowY: 'auto', padding: '8px 10px' } }, textContent))

      const trackTotal = Math.max(total, 0.001)
      const trackCard = h('div', {
        style: { background: colors.layer, border: `1px solid ${colors.border}`, borderRadius: 14, padding: '10px 12px' },
      },
      h('div', { style: { display: 'flex', alignItems: 'baseline', gap: 8, marginBottom: 6 } },
        h('b', { style: { fontSize: 12.5 } }, '音轨'),
        h('span', { style: { fontSize: 11, color: colors.sub } }, report ? '拖动页间竖线微调切点，松手自动保存' : '')),
      h('div', { style: { position: 'relative', height: 14, marginBottom: 4 } },
        [0, 0.25, 0.5, 0.75, 1].map((ratio) => h('div', {
          key: `tick-${ratio}`,
          style: {
            position: 'absolute', left: `${ratio * 100}%`, transform: 'translateX(-50%)',
            fontSize: 9.5, color: colors.sub, whiteSpace: 'nowrap',
          },
        }, report ? `${Math.floor((trackTotal * ratio) / 60)}:${String(Math.round((trackTotal * ratio) % 60)).padStart(2, '0')}` : ''))),
      report ? h('div', {
        ref: trackRef,
        onPointerMove: onTrackMove,
        onPointerUp: onTrackUp,
        onPointerCancel: () => setDrag(null),
        style: { position: 'relative', height: 52, borderRadius: 8, border: `1px solid ${colors.border}`, background: colors.layer2, overflow: 'hidden' },
      },
      segments.map((segment, index) => {
        const start = drag && drag.index === index ? drag.t : segment.start
        const end = drag && drag.index === index + 1 ? drag.t : segment.end
        return h('div', {
          key: segment.label,
          onClick: () => pick(index),
          style: {
            position: 'absolute', top: 5, bottom: 5,
            left: `${(start / trackTotal) * 100}%`,
            width: `${Math.max(0.25, ((end - start) / trackTotal) * 100)}%`,
            background: index === sel ? colors.brand : colors.layer,
            color: index === sel ? '#fff' : colors.sub,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: 10, cursor: 'pointer', overflow: 'hidden', whiteSpace: 'nowrap',
            borderRight: `1px solid ${colors.border}`, borderRadius: 3,
          },
        }, index + 1)
      }),
      segments.slice(0, -1).map((segment, index) => h('div', {
        key: `boundary-${index}`,
        onPointerDown: onBoundaryDown(index),
        style: {
          position: 'absolute', top: 0, bottom: 0,
          left: `calc(${(boundaryTime(index) / trackTotal) * 100}% - 5px)`,
          width: 10, cursor: 'col-resize', display: 'flex', justifyContent: 'center', zIndex: 2,
        },
      }, h('div', { style: { width: 2, background: drag && drag.index === index ? colors.brand : colors.border2 } }))))
        : h('div', {
            style: {
              height: 52, borderRadius: 8, border: `1px dashed ${colors.border2}`,
              display: 'flex', alignItems: 'center', justifyContent: 'center', color: colors.sub, fontSize: 12,
            },
          }, '上传并匹配后显示音轨'),
      )

      const controls = current ? h('div', {
        style: {
          background: colors.layer, border: `1px solid ${colors.border}`, borderRadius: 14,
          padding: '10px 12px', display: 'flex', gap: 12, alignItems: 'flex-end', flexWrap: 'wrap',
        },
      },
      h('div', { style: { display: 'flex', flexDirection: 'column', gap: 4, minWidth: 240 } },
        h('div', { style: { fontSize: 11.5, color: colors.sub } },
          `PDF 第 ${current.page || sel + 1} 页 · ${current.label} · 顺序 ${sel + 1}`),
        h('audio', {
          key: `${current.label}-${audioStamp}`,
          controls: true, src: `/api/bookaudio/audio?out=${enc(outDir)}&file=${enc(current.file)}&t=${audioStamp}`,
          style: { width: 260, height: 32 },
        })),
      h('div', null, h('div', { style: { fontSize: 11, color: colors.sub, marginBottom: 4 } }, '开始（秒）'),
        h('div', { style: { display: 'flex', gap: 4 } },
          btn('−0.1', () => shift('start', -0.1)),
          h('input', { value: startText, onChange: (event) => setStartText(event.target.value), style: { ...input, width: 84, height: 30 } }),
          btn('+0.1', () => shift('start', 0.1)))),
      h('div', null, h('div', { style: { fontSize: 11, color: colors.sub, marginBottom: 4 } }, '结束（秒）'),
        h('div', { style: { display: 'flex', gap: 4 } },
          btn('−0.1', () => shift('end', -0.1)),
          h('input', { value: endText, onChange: (event) => setEndText(event.target.value), style: { ...input, width: 84, height: 30 } }),
          btn('+0.1', () => shift('end', 0.1)))),
      h('div', { style: { fontSize: 11.5, color: colors.sub, paddingBottom: 9 } }, `时长 ${fmt(Number(endText) - Number(startText))} 秒`),
      h('div', { style: { display: 'flex', gap: 6, flexWrap: 'wrap' } },
        btn('贴齐上页', snapPrev, { disabled: sel === 0 }),
        btn('贴齐下页', snapNext, { disabled: sel >= segments.length - 1 }),
        btn('看大图', () => { setZoomScale(1); setZoom(current) }),
        btn('试听', preview, { disabled: busy }),
        btn('保存', save, { primary: true, disabled: busy })),
      h('div', { style: { display: 'flex', gap: 6 } },
        btn('◀', () => sel > 0 && pick(sel - 1), { disabled: sel === 0 }),
        btn('▶', () => sel < segments.length - 1 && pick(sel + 1), { disabled: sel >= segments.length - 1 })),
      notice ? h('div', { style: { color: colors.ok, fontSize: 12, width: '100%' } }, notice) : null,
      ) : h('div', null)

      const lightbox = zoom ? h('div', {
        onClick: () => setZoom(null),
        style: {
          position: 'fixed', inset: 0, zIndex: 60, padding: 20,
          background: 'rgba(8,12,18,0.85)', display: 'flex', flexDirection: 'column',
          alignItems: 'center', gap: 10,
        },
      },
      h('div', {
        onClick: (event) => event.stopPropagation(),
        style: { display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 },
      },
      btn('−', () => setZoomScale((value) => Math.max(0.5, value - 0.25))),
      h('div', { style: { color: '#fff', fontSize: 12 } }, `${Math.round(zoomScale * 100)}%`),
      btn('+', () => setZoomScale((value) => Math.min(4, value + 0.25))),
      btn('关闭', () => setZoom(null))),
      h('div', {
        onClick: (event) => event.stopPropagation(),
        style: { flex: 1, width: '100%', overflow: 'auto', display: 'flex', alignItems: 'center', justifyContent: 'center' },
      },
      h('img', {
        src: pageUrl(zoom, 1800), alt: '',
        style: { width: `${zoomScale * 100}%`, maxWidth: 'none', background: '#fff', borderRadius: 8 },
      }))) : null

      const sectionTitle = (text) => h('div', {
        style: { fontSize: 11.5, color: colors.sub, fontWeight: 600, letterSpacing: '0.3px', margin: '2px 0 -2px 2px' },
      }, text)

      const outputCard = report ? h('div', {
        style: {
          background: colors.layer, border: `1px solid ${colors.border}`, borderRadius: 14,
          padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 10,
        },
      },
      h('div', { style: { display: 'flex', gap: 12, alignItems: 'flex-end', flexWrap: 'wrap' } },
        h('div', null,
          h('div', { style: { fontSize: 11, color: colors.sub, marginBottom: 4 } }, '输出格式'),
          h('select', {
            value: format,
            onChange: (event) => { setFormat(event.target.value); setExportResult(null) },
            style: {
              height: 32, padding: '0 8px', borderRadius: 8, minWidth: 150,
              border: `1px solid ${colors.border}`, background: colors.layer2, color: colors.text, fontSize: 12.5,
            },
          },
          h('option', { value: 'mp3-192' }, 'MP3 · 192kbps'),
          h('option', { value: 'mp3-320' }, 'MP3 · 320kbps'),
          h('option', { value: 'wav' }, 'WAV · 无损'))),
        h('div', { style: { flex: 1, minWidth: 260 } },
          h('div', { style: { fontSize: 11, color: colors.sub, marginBottom: 4 } }, '输出目录（下次匹配使用）'),
          h('div', { style: { display: 'flex', gap: 6 } },
            h('input', {
              value: outRoot,
              onChange: (event) => setOutRoot(event.target.value),
              placeholder: '默认放到桌面的「绘本切分输出」',
              style: { ...input, flex: 1, minWidth: 0, height: 32 },
            }),
            btn('选择', chooseOut))),
        btn(exporting ? '导出中…' : '按此格式导出', exportAll, { primary: true, disabled: exporting || !report }),
      ),
      h('div', { style: { fontSize: 11.5, color: colors.sub } },
        exportResult
          ? `已导出 ${exportResult.count} 个文件到 ${exportResult.dir}`
          : `导出会写到当前结果目录下的「导出-${format}」子目录；改名或换目录请在下次匹配前设置。`),
      error ? h('div', { style: { color: colors.err, fontSize: 12 } }, error) : null,
      ) : null

      return h('div', { style: { display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0, background: colors.bg, color: colors.text } },
        header,
        progressOverlay,
        lightbox,
        h('div', { style: { flex: 1, overflowY: 'auto', padding: '14px 16px 28px' } },
          h('div', { style: { maxWidth: 980, margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 14 } },
            sectionTitle('输入区'),
            uploadRow,
            matchRow,
            report ? sectionTitle('编辑区') : null,
            report ? pageStrip : null,
            report ? textCard : null,
            report ? trackCard : null,
            report ? controls : null,
            report ? sectionTitle('音频输出设置') : null,
            outputCard,
          )))
    }

    function TextStudio({ ctx, onMode }) {
      const [audioFile, setAudioFile] = useState(null)
      const [language, setLanguage] = useState('en')
      const [project, setProject] = useState('')
      const [transcript, setTranscript] = useState('')
      const [segments, setSegments] = useState([])
      const [busy, setBusy] = useState('')
      const [elapsed, setElapsed] = useState(0)
      const [error, setError] = useState('')
      const [notice, setNotice] = useState('')

      useEffect(() => {
        if (!busy) return undefined
        const started = Date.now()
        const timer = setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000)
        return () => clearInterval(timer)
      }, [busy])

      const upload = async (file) => {
        if (!file) return
        setBusy('upload')
        setError('')
        setNotice('')
        try {
          const response = await fetch(`/api/bookaudio/upload?name=${enc(file.name)}`, { method: 'POST', body: file })
          const data = await response.json()
          if (!response.ok) throw new Error(data.error || '上传失败')
          setAudioFile(data)
          setProject('')
          setTranscript('')
          setSegments([])
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setBusy('')
        }
      }

      const transcribe = async () => {
        if (!audioFile) { setError('先选择音频'); return }
        setBusy('transcribe')
        setError('')
        setNotice('')
        try {
          const data = await callJson('/api/bookaudio/transcribe', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ audio: audioFile.path, language }),
          })
          setProject(data.project)
          setTranscript(data.text)
          setSegments([])
          setNotice(`转写完成：${data.word_count} 个词，${fmt(data.duration)} 秒`)
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setBusy('')
        }
      }

      const split = async () => {
        if (!project) { setError('先转写'); return }
        setBusy('split')
        setError('')
        setNotice('')
        try {
          const data = await callJson('/api/bookaudio/textsplit', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ project, text: transcript }),
          })
          setSegments(data.segments)
          setNotice(`已切出 ${data.count} 段，试听后导出`)
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setBusy('')
        }
      }

      const exportZip = async () => {
        if (!segments.length) return
        setBusy('export')
        setError('')
        try {
          const stem = ((audioFile && audioFile.name) || 'segments').replace(/\.[^.]+$/, '')
          const response = await fetch(`/api/bookaudio/export?project=${enc(project)}&name=${enc(`${stem}-分段`)}`)
          if (!response.ok) {
            const text = await response.text()
            throw new Error(text || '打包失败')
          }
          const blob = await response.blob()
          const url = URL.createObjectURL(blob)
          const anchor = document.createElement('a')
          anchor.href = url
          anchor.download = `${stem}-分段.zip`
          document.body.appendChild(anchor)
          anchor.click()
          anchor.remove()
          setTimeout(() => URL.revokeObjectURL(url), 8000)
        } catch (failure) {
          setError(String(failure.message || failure))
        } finally {
          setBusy('')
        }
      }

      const addMarks = () => setTranscript((text) => text.replace(/([.?!])\s+/g, '$1 | '))
      const clearMarks = () => setTranscript((text) => text.replace(/\s*[|｜]\s*/g, ' '))

      const header = h('div', {
        style: {
          display: 'flex', alignItems: 'center', gap: 10, padding: '10px 16px',
          borderBottom: `1px solid ${colors.border}`, background: colors.layer, flexShrink: 0,
        },
      },
      h('button', {
        type: 'button',
        onClick: () => ctx.layout.selectPanel('conversation'),
        style: {
          height: 30, padding: '0 10px', borderRadius: 9, border: `1px solid ${colors.border}`,
          background: 'transparent', color: colors.text, fontSize: 13, cursor: 'pointer',
        },
      }, '← 对话'),
      h('div', { style: { display: 'flex', flexDirection: 'column', minWidth: 0 } },
        h('div', { style: { fontSize: 15, fontWeight: 650 } }, '文字稿切分音频'),
        h('div', { style: { fontSize: 11.5, color: colors.sub, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' } },
          '导入音频 → 转写 → 在文字里插符号 → 切分 → 打包导出'),
      ),
      h('div', { style: { flex: 1 } }),
      btn('按 PDF 页切分', () => onMode && onMode('page')),
      )

      return h('div', {
        style: { display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0, background: colors.bg, color: colors.text },
      },
      header,
      h('div', { style: { flex: 1, overflowY: 'auto', padding: 18 } },
        h('div', { style: { width: 900, maxWidth: '100%', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 12 } },
          h(UploadZone, {
            label: '音频（MP3 / m4a / wav）', accept: '.mp3,.m4a,.wav,.aac,.flac',
            busy: busy === 'upload', file: audioFile, onPick: upload, onError: setError,
          }),
          h('div', { style: { display: 'flex', gap: 10, alignItems: 'flex-end', flexWrap: 'wrap' } },
            h('div', null, h(Label, null, '语言'),
              h('select', { value: language, onChange: (event) => setLanguage(event.target.value), style: select },
                h('option', { value: 'en' }, '英文'),
                h('option', { value: 'zh' }, '中文'),
                h('option', { value: 'auto' }, '自动'),
              )),
            btn(busy === 'transcribe' ? `转写中… ${elapsed}s` : '开始转写', transcribe, { primary: true, disabled: !!busy || !audioFile }),
            notice ? h('div', { style: { fontSize: 12, color: colors.ok, paddingBottom: 8 } }, notice) : null,
          ),
          transcript ? h('div', null,
            h(Label, null, '文字稿（在任意位置插入 | 或换行就是切点）'),
            h('textarea', {
              value: transcript,
              onChange: (event) => setTranscript(event.target.value),
              style: { ...input, height: 240, padding: 10, resize: 'vertical', lineHeight: 1.6, fontSize: 13 },
            }),
            h('div', { style: { display: 'flex', gap: 8, marginTop: 8, flexWrap: 'wrap' } },
              btn('按句号插入分隔符', addMarks),
              btn('清空分隔符', clearMarks),
              btn(busy === 'split' ? '切分中…' : '应用切分', split, { primary: true, disabled: !!busy }),
              segments.length ? btn(busy === 'export' ? '打包中…' : '导出 ZIP', exportZip, { disabled: !!busy }) : null,
            ),
          ) : null,
          segments.length ? h('div', { style: { display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 } },
            h('div', { style: { fontSize: 12, color: colors.sub } }, `共 ${segments.length} 段`),
            segments.map((segment) => h('div', {
              key: segment.label,
              style: {
                display: 'flex', gap: 10, alignItems: 'center', padding: '6px 8px',
                border: `1px solid ${colors.border}`, borderRadius: 8,
              },
            },
            h('div', { style: { width: 64, fontSize: 12, color: colors.sub } }, segment.label),
            h('div', { style: { width: 150, fontSize: 12, color: colors.sub } },
              `${fmt(segment.start)}–${fmt(segment.end)}（${fmt(segment.duration)}s）`),
            h('div', { style: { flex: 1, minWidth: 0, fontSize: 12, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }, title: segment.text }, segment.text),
            h('audio', {
              controls: true,
              src: `/api/bookaudio/segment?project=${enc(project)}&file=${enc(segment.file)}`,
              style: { height: 32 },
            }),
            )),
          ) : null,
          error ? h('div', { style: { color: colors.err, fontSize: 12, whiteSpace: 'pre-wrap' } }, error) : null,
        )))
    }

    function Root({ ctx }) {
      const [mode, setMode] = useState('page')
      return mode === 'text'
        ? h(TextStudio, { ctx, onMode: setMode })
        : h(PageStudio, { ctx, onMode: setMode })
    }

    return {
      inject: ['slots', 'layout', 'uiWorkspace'],
      apply(ctx) {
        const open = () => ctx.layout.selectPanel('bookaudio')
        const Page = () => h(Root, { ctx })
        const Trigger = () => h(DockButton, { onOpen: open })
        ctx.slots.inject('main', () => ctx.slots.register({ name: 'main', key: 'bookaudio' }, Page))
        ctx.slots.inject('conversation.session.header.actions', () => ctx.slots.register({
          name: 'conversation.session.header.actions', id: 'bookaudio-header', order: 20,
        }, Trigger))
        ctx.slots.inject('conversation.composer.dock', () => ctx.slots.register({
          name: 'conversation.composer.dock', id: 'bookaudio-dock', order: 8,
        }, Trigger))
      },
    }
  },
})
