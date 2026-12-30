import { useText } from "./i18n"
import { useEffect, useRef, useState } from "react"
import {
  Play,
  Pause,
  SkipBack,
  SkipForward,
  Undo2,
  Redo2,
  Scissors,
  Crop,
  VolumeX,
  TrendingUp,
  TrendingDown,
  ZoomIn,
  ZoomOut,
  Repeat2,
  AudioLines,
  MousePointer2,
} from "lucide-react"
import { readAudio, time, type Clip } from "./bridge"
import { IconButton, Modal, Spinner, errorText } from "./common"

type Props = {
  clip?: Clip
  busy: boolean
  undo: boolean
  redo: boolean
  step: (dir: number) => void
  edit: (op: string, a: number, b: number) => void
  fail: (msg: string) => void
  audio: React.RefObject<HTMLAudioElement | null>
  onPlay: () => void
}
const tools = [
  ["trim", "裁剪", "仅保留选区", Crop],
  ["cut", "删除", "删除选区", Scissors],
  ["mute", "静音", "将选区静音", VolumeX],
  ["fade-in", "淡入", "选区渐强", TrendingUp],
  ["fade-out", "淡出", "选区渐弱", TrendingDown],
] as const

function Peaks({ samples }: { samples: Int16Array }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const canvas = ref.current!
    const paint = () => {
      const rect = canvas.getBoundingClientRect(),
        dpr = Math.min(2, window.devicePixelRatio)
      const w = rect.width,
        h = rect.height
      canvas.width = w * dpr
      canvas.height = h * dpr
      const ctx = canvas.getContext("2d")!
      ctx.scale(dpr, dpr)
      const grad = ctx.createLinearGradient(0, 0, w, 0)
      grad.addColorStop(0, "#5485ff")
      grad.addColorStop(0.5, "#396ef4")
      grad.addColorStop(1, "#6b72fa")
      ctx.fillStyle = grad
      let max = 1
      const bars = Math.ceil(w / 3)
      const peaks = Array.from({ length: bars }, (_, i) => {
        let peak = 0
        for (let j = Math.floor((i * samples.length) / bars); j < ((i + 1) * samples.length) / bars; j++)
          peak = Math.max(peak, Math.abs(samples[j]))
        max = Math.max(max, peak)
        return peak
      })
      peaks.forEach((peak, i) => {
        const height = Math.max(2, Math.pow(peak / max, 0.64) * (h - 12))
        ctx.beginPath()
        ctx.roundRect(i * 3, (h - height) / 2, 2.05, height, 1)
        ctx.fill()
      })
    }
    const observer = new ResizeObserver(paint)
    observer.observe(canvas)
    paint()
    return () => observer.disconnect()
  }, [samples])
  return <canvas ref={ref} aria-hidden />
}

export function Timeline({ clip, busy, undo, redo, step, edit, fail, audio, onPlay }: Props) {
  const t = useText()
  const [samples, setSamples] = useState<Int16Array>()
  const [pos, setPos] = useState(0),
    [playing, setPlaying] = useState(false)
  const [selection, select] = useState<[number, number]>()
  const [range, setRange] = useState(false)
  const [loop, setLoop] = useState(false),
    [zoom, setZoom] = useState(1)
  const [loadError, setLoadError] = useState(false)
  const viewport = useRef<HTMLDivElement>(null),
    anchor = useRef<number | null>(null)
  const duration = clip?.seconds || 0
  const [a, b] = selection || [0, duration]
  const seek = (n: number) => {
    const t = Math.max(0, Math.min(n, duration))
    if (audio.current && samples) audio.current.currentTime = t
    setPos(t)
  }
  const play = () => {
    const el = audio.current
    if (!el || !samples) return
    if (!el.paused) {
      el.pause()
      return
    }
    if (el.currentTime < a || el.currentTime >= b - 0.005) seek(a)
    onPlay()
    el.play().catch((e) => fail(errorText(e)))
  }
  useEffect(() => {
    const el = audio.current!
    let stale = false,
      url = ""
    el.pause()
    setPlaying(false)
    setSamples(undefined)
    setPos(0)
    select(undefined)
    setZoom(1)
    setLoadError(false)
    if (clip)
      readAudio(clip.id)
        .then((data) => {
          if (stale) {
            URL.revokeObjectURL(data.url)
            return
          }
          url = data.url
          el.src = url
          setSamples(data.data)
        })
        .catch((e) => {
          if (!stale) {
            setLoadError(true)
            fail(errorText(e))
          }
        })
    return () => {
      stale = true
      el.pause()
      el.removeAttribute("src")
      if (url) URL.revokeObjectURL(url)
    }
  }, [clip?.id])
  useEffect(() => {
    if (!playing || !samples || !duration) return
    const el = audio.current!
    let frame = 0
    const tick = () => {
      const t = el.currentTime
      if (t >= b && selection) {
        if (loop) seek(a)
        else {
          el.pause()
          seek(b)
        }
      } else setPos(t)
      const view = viewport.current
      if (!view) return
      const x = (t / duration) * view.scrollWidth
      if (x > view.scrollLeft + view.clientWidth || x < view.scrollLeft) view.scrollLeft = Math.max(0, x - 32)
      frame = requestAnimationFrame(tick)
    }
    tick()
    return () => cancelAnimationFrame(frame)
  }, [playing, a, b, loop, samples, duration])
  useEffect(() => {
    const shortcut = (e: KeyboardEvent) => {
      if (
        document.querySelector("dialog[open]") ||
        (e.target as HTMLElement).closest("textarea,input,select,[contenteditable]")
      )
        return
      if (e.code === "Space" && !(e.target as HTMLElement).closest("button")) {
        e.preventDefault()
        if (!e.repeat) play()
      }
      if (e.key === "Escape") select(undefined)
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        e.preventDefault()
        seek(pos + (e.key === "ArrowRight" ? 1 : -1))
      }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "a" && duration) {
        e.preventDefault()
        select([0, duration])
      }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z" && !busy) {
        e.preventDefault()
        step(e.shiftKey ? 1 : -1)
      }
    }
    window.addEventListener("keydown", shortcut)
    return () => window.removeEventListener("keydown", shortcut)
  })
  function at(e: React.PointerEvent<HTMLDivElement>) {
    const box = e.currentTarget.getBoundingClientRect()
    return Math.min(duration, Math.max(0, ((e.clientX - box.left) / box.width) * duration))
  }
  const interval =
    [0.01, 0.02, 0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5, 10, 15, 20, 30, 60, 120, 300].find(
      (n) => duration / zoom / n <= 11,
    ) || 600
  return (
    <section className="panel timeline">
      <audio
        ref={audio}
        preload="auto"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => {
          seek(a)
          if (loop) audio.current?.play()
        }}
      />
      <div className="row timeline-head">
        <h2>
          <AudioLines />
          {t("音轨编辑")}
        </h2>
        <div className="tools">
          <IconButton label={t("撤销")} disabled={busy || !undo} onClick={() => step(-1)}>
            <Undo2 />
          </IconButton>
          <IconButton label={t("重做")} disabled={busy || !redo} onClick={() => step(1)}>
            <Redo2 />
          </IconButton>
          <i />
          <button
            className="range-button"
            onClick={() => {
              audio.current?.pause()
              setRange(true)
            }}
            disabled={!samples || busy}
            title={t("输入选区起止秒数")}
          >
            {t("选区")}
          </button>
          {tools.map(([op, name, tip, Icon]) => (
            <button
              key={op}
              title={selection ? t(tip) : t("在波形上拖动以选择片段")}
              disabled={busy || !selection}
              onClick={() => edit(op, a, b)}
            >
              <Icon />
              {t(name)}
            </button>
          ))}
        </div>
      </div>
      {samples ? (
        <div className="viewport" ref={viewport} style={{ overflowX: zoom === 1 ? "hidden" : "auto" }}>
          <div
            className="track"
            style={{ width: zoom * 100 + "%" }}
            role="slider"
            tabIndex={0}
            aria-label={t("音频播放位置")}
            aria-valuemin={0}
            aria-valuenow={+pos.toFixed(3)}
            aria-valuemax={duration}
            onPointerDown={(e) => {
              if (e.button !== 0) return
              e.currentTarget.focus()
              audio.current?.pause()
              e.currentTarget.setPointerCapture(e.pointerId)
              anchor.current = at(e)
              select(undefined)
              seek(at(e))
            }}
            onPointerMove={(e) => {
              const t = anchor.current
              if (t === null) return
              const n = at(e)
              if ((Math.abs(t - n) / duration) * e.currentTarget.clientWidth > 3) {
                select([Math.min(n, t), Math.max(n, t)])
                seek(Math.min(n, t))
              } else select(undefined)
            }}
            onLostPointerCapture={() => {
              anchor.current = null
            }}
            onDoubleClick={() => {
              select([0, duration])
              seek(0)
            }}
          >
            <div className="ruler">
              {Array.from({ length: Math.ceil(duration / interval) }, (_, i) => i * interval)
                .filter((n) => n < duration * (1 - 0.045 / zoom))
                .map((n) => (
                  <span key={n} style={{ left: (n / duration) * 100 + "%" }}>
                    {time(n, interval < 1)}
                  </span>
                ))}
              <span className="end">{time(duration, interval < 1)}</span>
            </div>
            <div className="peaks">
              <Peaks samples={samples} />
              {selection && (
                <div
                  className="selection"
                  style={{ left: (a / duration) * 100 + "%", width: ((b - a) / duration) * 100 + "%" }}
                />
              )}
            </div>
            <div className="cursor" style={{ left: Math.min(99.9, (pos / duration) * 100) + "%" }} />
          </div>
        </div>
      ) : (
        <div className="empty-wave">
          {loadError ? (
            t("无法读取该音轨")
          ) : clip || busy ? (
            <>
              <Spinner />
              {t("正在准备音轨…")}
            </>
          ) : (
            <>
              <AudioLines />
              {t("生成语音后，可在这里试听和编辑")}
            </>
          )}
        </div>
      )}
      <div className="transport">
        <div className="timing">
          <b>{time(pos, true)}</b>
          <span>/</span>
          {time(duration, true)}
        </div>
        <div className="playback">
          <IconButton
            label={t("回到起点")}
            disabled={!samples}
            onClick={() => {
              seek(a)
              if (viewport.current)
                viewport.current.scrollLeft = (a / duration) * viewport.current.scrollWidth
            }}
          >
            <SkipBack fill="currentColor" />
          </IconButton>
          <IconButton
            className="play"
            label={playing ? t("暂停") : t("播放")}
            disabled={!samples}
            onClick={play}
          >
            {playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
          </IconButton>
          <IconButton
            label={t("跳至结尾")}
            disabled={!samples}
            onClick={() => {
              audio.current?.pause()
              seek(b)
              if (viewport.current)
                viewport.current.scrollLeft =
                  (b / duration) * viewport.current.scrollWidth - viewport.current.clientWidth
            }}
          >
            <SkipForward fill="currentColor" />
          </IconButton>
        </div>
        <div className="tools zoom">
          <IconButton label={t("循环播放")} aria-pressed={loop} onClick={() => setLoop(!loop)}>
            <Repeat2 />
          </IconButton>
          <i />
          <IconButton label={t("缩小")} disabled={zoom <= 1} onClick={() => setZoom(zoom / 2)}>
            <ZoomOut />
          </IconButton>
          <button className="ratio" title={t("恢复原始缩放")} onClick={() => setZoom(1)}>
            {zoom * 100}%
          </button>
          <IconButton label={t("放大")} disabled={!samples || zoom >= 8} onClick={() => setZoom(zoom * 2)}>
            <ZoomIn />
          </IconButton>
        </div>
      </div>
      {range && (
        <Modal title={t("精确选择片段")} close={() => setRange(false)}>
          <form
            onInput={(e) => {
              ;(e.currentTarget.elements.namedItem("end") as HTMLInputElement).setCustomValidity("")
            }}
            onSubmit={(e) => {
              e.preventDefault()
              const fields = new FormData(e.currentTarget),
                start = Number(fields.get("start")),
                end = Number(fields.get("end"))
              if (start >= end) {
                const input = e.currentTarget.elements.namedItem("end") as HTMLInputElement
                input.setCustomValidity(t("结束时间应晚于开始时间"))
                input.reportValidity()
                return
              }
              select([start, end])
              seek(start)
              setRange(false)
            }}
          >
            <div className="row fields">
              <label>
                {t("开始（秒）")}
                <input
                  type="number"
                  name="start"
                  required
                  min="0"
                  max={duration}
                  step="any"
                  defaultValue={+a.toFixed(4)}
                />
              </label>
              <label>
                {t("结束（秒）")}
                <input
                  type="number"
                  name="end"
                  required
                  min="0"
                  max={duration}
                  step="any"
                  defaultValue={Math.floor(b * 10000) / 10000}
                />
              </label>
            </div>
            <div className="actions">
              <button type="button" className="secondary" onClick={() => setRange(false)}>
                {t("取消")}
              </button>
              <button className="primary">{t("选择片段")}</button>
            </div>
          </form>
        </Modal>
      )}
      <div className="hint">
        <MousePointer2 />
        {selection
          ? t("已选择 {start} – {end} · 单击取消选择", { start: time(a, true), end: time(b, true) })
          : t("拖动波形选择片段，双击全选")}
      </div>
    </section>
  )
}
