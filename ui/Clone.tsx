import { useText } from "./i18n"
import { useEffect, useRef, useState } from "react"
import { Check, ChevronRight, FileAudio2, Mic, RotateCcw, Square, Trash2 } from "lucide-react"
import { api, id, time, type Info, type Recording } from "./bridge"
import { IconButton, Modal, Spinner, errorText } from "./common"
import { LanguageOptions } from "./Dialogs"

const prompts: Record<string, string> = {
  zh: "清晨，我推开窗，听见树上的小鸟在唱歌。今天的阳光真好，我们出去走走吧。",
  en: "I opened the window this morning and heard the birds singing. It's a beautiful day for a walk.",
  ja: "今朝、窓を開けると、小鳥の歌が聞こえました。天気がいいので、散歩に行きましょう。",
  ko: "아침에 창문을 열었더니 새들이 노래하고 있었어요. 날씨가 좋으니 함께 산책할까요?",
  fr: "Ce matin, j’ai ouvert la fenêtre et entendu les oiseaux chanter. Il fait beau, allons nous promener.",
  de: "Heute Morgen habe ich das Fenster geöffnet und die Vögel singen gehört. Lass uns spazieren gehen.",
  es: "Esta mañana abrí la ventana y oí cantar a los pájaros. Hace un día precioso para salir a pasear.",
  pt: "Hoje de manhã, abri a janela e ouvi os pássaros cantando. Está um lindo dia para passear.",
  it: "Stamattina ho aperto la finestra e ho sentito gli uccelli cantare. È una bella giornata per una passeggiata.",
}
type Phase = "idle" | "starting" | "recording" | "stopping"
type Props = {
  info: Info
  initialLang: string
  close: () => void
  done: (key: string) => Promise<void>
  settings: () => void
}

export function Clone({ info, initialLang, close, done, settings }: Props) {
  const t = useText()
  const mac = info.cli.platform === "mac"
  const [live, setLive] = useState(mac)
  const [name, setName] = useState(""),
    [lang, setLang] = useState(initialLang)
  const [transcript, setTranscript] = useState("")
  const [file, setFile] = useState<Recording>(),
    [take, setTake] = useState<Recording>()
  const [phase, setPhase] = useState<Phase>("idle")
  const [meter, setMeter] = useState({ level: 0, seconds: 0 })
  const [consent, setConsent] = useState(false),
    [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const player = useRef<HTMLAudioElement>(null)
  const session = useRef<string | null>(null)
  const stopping = useRef(false)
  const ready = info.model.ready && info.model.encoder
  const captured = live ? take : file
  const text = live ? prompts[lang] : transcript
  const locked = phase !== "idle"
  useEffect(
    () => () => {
      const key = session.current
      session.current = null
      if (key) void api().mic_cancel(key)
    },
    [],
  )

  function switchMode(mic: boolean) {
    if (live === mic || locked) return
    player.current?.pause()
    setLive(mic)
    setConsent(false)
    setError("")
  }

  async function choose() {
    player.current?.pause()
    try {
      const result = await api().recording()
      if (result) {
        setFile(result)
        setTranscript("")
        setConsent(false)
        setError("")
      }
    } catch (e) {
      setError(errorText(e))
    }
  }

  async function start() {
    if (session.current) return
    player.current?.pause()
    const key = id()
    session.current = key
    stopping.current = false
    setMeter({ seconds: 0, level: 0 })
    setConsent(false)
    setError("")
    setPhase("starting")
    try {
      const active = await api().mic_start(key)
      if (session.current !== key) {
        if (active) await api().mic_cancel(key)
        return
      }
      if (!active) throw new Error(t("录音已取消，请重试"))
      setTake(undefined)
      setPhase("recording")
    } catch (e) {
      if (session.current !== key) return
      session.current = null
      setPhase("idle")
      setError(errorText(e))
    }
  }

  async function finish() {
    const key = session.current
    if (!key || stopping.current) return
    stopping.current = true
    setPhase("stopping")
    try {
      const result = await api().mic_finish(key)
      if (session.current === key) setTake(result)
    } catch (e) {
      if (session.current === key) setError(errorText(e))
    } finally {
      if (session.current === key) {
        session.current = null
        setPhase("idle")
      }
    }
  }

  useEffect(() => {
    if (phase !== "recording") return
    const key = session.current!
    let cancelled = false
    let timer: number
    const poll = async () => {
      try {
        const status = await api().mic_status(key)
        if (cancelled || stopping.current) return
        if (!status.active) {
          void finish()
          return
        }
        setMeter(status)
        timer = window.setTimeout(poll, 85)
      } catch (e) {
        if (cancelled || stopping.current) return
        session.current = null
        void api().mic_cancel(key)
        setPhase("idle")
        setError(errorText(e))
      }
    }
    void poll()
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [phase])

  async function create() {
    if (!captured || locked) return
    player.current?.pause()
    setBusy(true)
    setError("")
    try {
      await done(await api().clone(name, text, lang, consent, captured.audio))
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
    }
  }

  return (
    <Modal title={t("克隆声音")} close={close} busy={busy} wide>
      <fieldset disabled={busy} className="clone">
        {mac && (
          <div className="tabs">
            <button disabled={locked} aria-pressed={live} onClick={() => switchMode(true)}>
              <Mic />
              {t("现场录音")}
            </button>
            <button disabled={locked} aria-pressed={!live} onClick={() => switchMode(false)}>
              <FileAudio2 />
              {t("导入录音")}
            </button>
          </div>
        )}
        <div className="row fields">
          <label className="grow">
            {t("音色名称")}
            <input
              maxLength={48}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t("例如，我的旁白")}
            />
          </label>
          <label>
            {t("录音语言")}
            <select
              value={lang}
              disabled={locked}
              onChange={(e) => {
                setLang(e.target.value)
                setTake(undefined)
                setError("")
                setConsent(false)
              }}
            >
              <LanguageOptions />
            </select>
          </label>
        </div>
        {live ? (
          <div className={"mic-card " + (phase === "recording" ? "is-live" : "")}>
            <div className="row">
              <strong>{t("请自然、完整地朗读以下文字")}</strong>
              <small>{t("建议 5–8 秒")}</small>
            </div>
            <p className="prompt" lang={lang}>
              {text}
            </p>
            <div className="row capture">
              {phase === "recording" ? (
                <>
                  <button className="red primary" onClick={finish}>
                    <Square fill="currentColor" />
                    {t("停止录音")}
                  </button>
                  <div
                    className="input-meter"
                    role="meter"
                    aria-label={t("麦克风电平")}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={Math.round(meter.level * 100)}
                  >
                    {Array.from({ length: 24 }, (_, i) => (
                      <i key={i} className={i < meter.level * 24 ? "lit" : ""} />
                    ))}
                  </div>
                  <span className="clock">{time(meter.seconds)} / 00:20</span>
                </>
              ) : locked ? (
                <span role="status" className="mic-status">
                  <Spinner />
                  {phase === "starting" ? t("正在请求麦克风权限…") : t("正在处理录音…")}
                </span>
              ) : (
                <>
                  <button className="secondary record-now" onClick={start}>
                    {take ? <RotateCcw /> : <i />}
                    {take ? t("重新录音") : t("开始录音")}
                  </button>
                  {take ? (
                    <span className="mic-status">
                      <Check />
                      {t("已录制 {duration} 秒", { duration: take.seconds.toFixed(1) })}
                    </span>
                  ) : (
                    <small>{t("读完后点击停止，最长 20 秒")}</small>
                  )}
                </>
              )}
            </div>
          </div>
        ) : (
          <>
            <p>{t("选择清晰、无背景音乐的单人录音，建议 5–8 秒，最长 20 秒。")}</p>
            <button className="filebox" onClick={choose}>
              <FileAudio2 />
              {file ? file.name + " · " + time(file.seconds, true) : t("选择录音 · WAV / FLAC / AIFF")}
            </button>
          </>
        )}
        {captured && !locked && (
          <div className="row replay">
            <audio
              ref={player}
              controls
              aria-label={t("回放参考录音")}
              src={"data:audio/wav;base64," + captured.audio}
            />
            <IconButton
              label={t("移除本次录音")}
              onClick={() => {
                player.current?.pause()
                if (live) setTake(undefined)
                else setFile(undefined)
                setConsent(false)
                setError("")
              }}
            >
              <Trash2 />
            </IconButton>
          </div>
        )}
        {!live && (
          <label className="transcript">
            {t("逐字稿")}
            <textarea
              maxLength={600}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder={t("输入录音中说出的完整内容")}
            />
          </label>
        )}
        {error && <p role="alert">{error}</p>}
        <label className="check">
          <input
            type="checkbox"
            checked={consent}
            disabled={locked}
            onChange={(e) => setConsent(e.target.checked)}
          />
          {live ? t("我确认已按上文朗读，这是我本人或已获授权的声音") : t("我确认这是我本人或已获授权的声音")}
        </label>
        {!ready && (
          <button className="link" onClick={settings}>
            {t("查看内置模型状态")} <ChevronRight />
          </button>
        )}
        <div className="actions">
          <small className="left">{t("仅在本机处理，不保留原始录音")}</small>
          <button className="secondary" onClick={close}>
            {t("取消")}
          </button>
          <button
            className="primary"
            disabled={locked || !ready || !name.trim() || !text.trim() || !captured || !consent}
            onClick={create}
          >
            {busy ? <Spinner /> : <Mic />}
            {busy ? t("正在克隆") : t("克隆并使用")}
          </button>
        </div>
      </fieldset>
    </Modal>
  )
}
