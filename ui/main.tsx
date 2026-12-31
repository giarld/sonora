import { TextContext, translator } from "./i18n"
import { useEffect, useRef, useState } from "react"
import { createPortal } from "react-dom"
import { createRoot } from "react-dom/client"
import {
  AudioLines,
  BookAudio,
  ChevronDown,
  ChevronRight,
  CircleCheck,
  Ellipsis,
  ExternalLink,
  FileText,
  FileUp,
  Folder,
  Github,
  Globe2,
  History,
  ListMusic,
  Mic,
  PanelLeft,
  Pencil,
  Play,
  Plus,
  RotateCcw,
  Settings2,
  Settings as Gear,
  Share,
  Square,
  Trash2,
  Volume2,
  Wind,
  X,
} from "lucide-react"
import {
  api,
  defaultVoice,
  newProject,
  initial,
  kinds,
  phrases,
  save,
  time,
  voiceLabel,
  type Clip,
  type Draft,
  type Info,
  type Project,
  type Take,
  type Voice,
  type Workspace,
} from "./bridge"
import { IconButton, Modal, Orb, Spinner, errorText } from "./common"
import { Clone } from "./Clone"
import { Voices, Settings, LanguageOptions } from "./Dialogs"
import { Timeline } from "./Timeline"
import { UpdateButton, UpdateDialog, useUpdates } from "./Updates"

type Screen =
  | ""
  | "settings"
  | "update"
  | "voices"
  | "history"
  | "clone"
  | "new"
  | "rename"
  | "delete"
  | "removeVoice"
  | "replace"
let previewAudio: HTMLAudioElement | undefined
let previewId = 0

function draftChanged(p: Project, draft: Draft) {
  return (
    p.text !== draft.text ||
    p.voice !== draft.voice ||
    p.lang !== draft.lang ||
    p.speed !== draft.speed ||
    p.volume !== draft.volume
  )
}

function App({ data, first }: { data: Info & { workspace: Workspace | null }; first: boolean }) {
  const [info, setInfo] = useState<Info>(data)
  const t = translator(info.interface.language)
  const updates = useUpdates(t)
  useEffect(() => {
    document.documentElement.lang = info.interface.language === "zh" ? "zh-CN" : "en"
  }, [info.interface.language])
  const [ws, setWs] = useState<Workspace>(() => data.workspace || initial(data))
  const [screen, show] = useState<Screen>(""),
    [sidebar, toggleSidebar] = useState(true)
  const [busy, setBusy] = useState(""),
    [note, setNote] = useState(""),
    [err, setError] = useState("")
  const [target, setTarget] = useState<Project>(),
    [name, setName] = useState("")
  const [removeV, setRemoveV] = useState<Voice>(),
    [previewKey, setPreviewKey] = useState("")
  const [imported, setImported] = useState("")
  const audio = useRef<HTMLAudioElement>(null)
  const p = ws.projects.find((item) => item.id === ws.current) || ws.projects[0]
  const v = info.voices.find((item) => item.id === p.voice)
  const take = p.takes.find((t) => t.id === p.active),
    clip = take?.clips[take.index]
  const allTakes = ws.projects
    .flatMap((project) => project.takes.map((take) => ({ project, take })))
    .sort((a, b) => b.take.created - a.take.created)
  const mac = info.cli.platform === "mac"
  const patch = (changes: Partial<Project>, key = p.id) =>
    setWs((old) => ({
      ...old,
      projects: old.projects.map((it) => (it.id === key ? { ...it, ...changes } : it)),
    }))
  const fail = (e: unknown) => setError(errorText(e))
  const stopPreview = () => {
    previewId++
    previewAudio?.pause()
    setPreviewKey("")
  }
  const open = (s: Screen) => {
    stopPreview()
    setError("")
    if (s) audio.current?.pause()
    show(s)
  }
  const close = () => open("")
  const notReady = (voice: Voice, lang = voice.lang) =>
    voice.kind !== "system" &&
    (!info.model.ready || (!info.model.japanese && (voice.lang === "ja" || lang === "ja")))
  function pick(voice: Voice) {
    patch({ voice: voice.id, lang: voice.lang })
    if (notReady(voice)) open("settings")
    else close()
  }
  async function preview(voice: Voice) {
    stopPreview()
    if (previewKey === voice.id) return
    if (notReady(voice)) {
      open("settings")
      return
    }
    const myId = previewId
    audio.current?.pause()
    setPreviewKey(voice.id)
    try {
      const src = await api().preview(phrases[voice.lang], voice.id, voice.lang)
      if (previewId !== myId) return
      const player = (previewAudio = new Audio("data:audio/wav;base64," + src))
      player.onended = () => {
        if (previewId === myId) setPreviewKey("")
      }
      await player.play()
    } catch (e) {
      if (previewId === myId) {
        setPreviewKey("")
        fail(e)
      }
    }
  }
  async function generate() {
    if (!v || !p.text.trim() || busy) return
    if (notReady(v, p.lang)) {
      open("settings")
      return
    }
    setError("")
    stopPreview()
    audio.current?.pause()
    setBusy("generate")
    const { text, voice, lang, speed, volume } = p
    const draft: Draft = { text, voice, lang, speed, volume }
    try {
      const clip = await api().generate(text, voice, lang, speed, volume)
      const result = { id: clip.id, draft, created: Date.now(), clips: [clip], index: 0 }
      patch({ takes: [result, ...p.takes], active: result.id })
    } catch (e) {
      fail(e)
    } finally {
      setBusy("")
    }
  }
  function updateTake(t: Take) {
    patch({ takes: p.takes.map((other) => (other.id === t.id ? t : other)) })
  }
  function step(dir: number) {
    if (!busy && take && take.clips[take.index + dir]) updateTake({ ...take, index: take.index + dir })
  }
  async function edit(op: string, a: number, b: number) {
    if (!clip || !take || busy) return
    setBusy("edit")
    setError("")
    try {
      const next = await api().edit(clip.id, op, a, b)
      const clips = [...take.clips.slice(0, take.index + 1), next]
      updateTake({ ...take, clips, index: clips.length - 1 })
      const removed = take.clips.slice(take.index + 1)
      if (removed.length) pending.current.push(...removed.map((c) => c.id))
    } catch (e) {
      fail(e)
    } finally {
      setBusy("")
    }
  }
  async function exportClip(c?: Clip, title = p.title) {
    if (!c) return
    try {
      if (await api().export(c.id, title)) setNote(t("音频已导出"))
    } catch (e) {
      fail(e)
    }
  }
  function nameDialog(s: "new" | "rename" | "delete", project = p) {
    setName(s === "new" ? "" : project.title)
    setTarget(project)
    open(s)
  }
  const pending = useRef<string[]>([])
  function commit() {
    if (screen === "new") {
      const project = newProject(v || defaultVoice(info), name.trim() || t("未命名项目"))
      setWs({ projects: [project, ...ws.projects], current: project.id })
    } else if (screen === "rename" && name.trim()) patch({ title: name.trim() }, target?.id)
    else if (screen === "delete" && target) {
      const projects = ws.projects.filter((it) => it.id !== target.id)
      if (!projects.length) projects.push(newProject(defaultVoice(info), t("未命名项目")))
      pending.current.push(...target.takes.flatMap((t) => t.clips.map((c) => c.id)))
      setWs({ projects, current: target.id === p.id ? projects[0].id : p.id })
    }
    close()
  }
  function switchProject(project: Project, t?: Take) {
    if (busy) return
    close()
    audio.current?.pause()
    // The selected recording can change without erasing an unrendered draft.
    const previous = project.takes.find((it) => it.id === project.active)
    const modified = previous && draftChanged(project, previous.draft)
    const next = t ? { ...project, ...(modified ? {} : t.draft), active: t.id } : project
    setWs({ current: project.id, projects: [next, ...ws.projects.filter((pr) => pr.id !== project.id)] })
  }
  useEffect(() => {
    const removed = pending.current.splice(0)
    save(ws)
      .then(() => (removed.length ? api().discard(removed) : undefined))
      .catch(fail)
  }, [ws])
  useEffect(() => {
    if (first && v && !notReady(v)) generate()
    const refresh = () =>
      api()
        .voices()
        .then((voices) => setInfo((old) => ({ ...old, voices })))
        .catch(fail)
    window.addEventListener("focus", refresh)
    return () => window.removeEventListener("focus", refresh)
  }, [])
  useEffect(() => {
    if (!note) return
    const t = setTimeout(() => setNote(""), 3000)
    return () => clearTimeout(t)
  }, [note])
  useEffect(() => {
    function handle(e: KeyboardEvent) {
      if (screen || !(e.metaKey || e.ctrlKey)) return
      if (e.key === "Enter") {
        e.preventDefault()
        generate()
      }
      if (e.key === ",") {
        e.preventDefault()
        open("settings")
      }
      if (e.key.toLowerCase() === "n" && !busy) {
        e.preventDefault()
        nameDialog("new")
      }
      if (e.key.toLowerCase() === "e" && clip) {
        e.preventDefault()
        exportClip(clip)
      }
    }
    function preferences() {
      if (!screen) open("settings")
    }
    window.addEventListener("sonoraSettings", preferences)
    window.addEventListener("keydown", handle)
    return () => {
      window.removeEventListener("keydown", handle)
      window.removeEventListener("sonoraSettings", preferences)
    }
  })
  const need = v && notReady(v, p.lang)
  const updateButton = <UpdateButton updates={updates} open={() => open("update")} />
  const feedback = (err || note) && (
    <div className={"toast " + (err ? "error" : "")} role={err ? "alert" : "status"}>
      {!err && <CircleCheck />}
      <span>{err || note}</span>
      <IconButton
        label={t("关闭提示")}
        onClick={() => {
          setError("")
          setNote("")
        }}
      >
        <X />
      </IconButton>
    </div>
  )
  const content = (
    <div className={"shell " + (sidebar ? "" : "collapsed ") + (mac ? "mac" : "win")}>
      {sidebar && (
        <aside>
          <div className="brand">
            <img src="__APP_LOGO__" alt="" />
            Sonora
          </div>
          <nav>
            <button className="current" aria-current="page" onClick={close}>
              <AudioLines />
              {t("创作台")}
            </button>
            <button onClick={() => open("voices")}>
              <BookAudio />
              {t("声音库")}
            </button>
            <button onClick={() => open("clone")}>
              <Mic />
              {t("声音克隆")}
            </button>
            <button onClick={() => open("history")}>
              <History />
              {t("生成历史")}
            </button>
          </nav>
          <div className="divider" />
          <div className="row section-title">
            {t("最近项目")}
            <IconButton label={t("新建项目")} disabled={!!busy} onClick={() => nameDialog("new")}>
              <Plus />
            </IconButton>
          </div>
          <div className="projects">
            {ws.projects.map((it) => (
              <div key={it.id} className={"project " + (it.id === p.id ? "chosen" : "")}>
                <button className="grow" disabled={!!busy} title={it.title} onClick={() => switchProject(it)}>
                  <Folder />
                  <span>{it.title}</span>
                </button>
                <IconButton
                  label={t("管理项目 {name}", { name: it.title })}
                  disabled={!!busy}
                  onClick={() => nameDialog("rename", it)}
                >
                  <Ellipsis />
                </IconButton>
              </div>
            ))}
          </div>
          <div className="sidebar-foot">
            <button className="model" onClick={() => open("settings")}>
              <i className={info.model.ready ? "live" : ""} />
              <div>
                NeuTTS Mini 1<small>{info.model.ready ? t("本地模型已就绪") : t("仅系统音色")}</small>
              </div>
              <ChevronRight />
            </button>
            <button
              className="github"
              title={t("在 GitHub 上查看 Sonora")}
              onClick={() => api().github(false).catch(fail)}
            >
              <Github />
              GitHub
              <ExternalLink />
            </button>
            <button onClick={() => open("settings")}>
              <Gear />
              {t("设置")}
              <kbd>{mac ? "⌘" : "Ctrl"} ,</kbd>
            </button>
            <div className="row version" aria-live="polite">
              <span>v{info.version}</span>
              {updateButton}
            </div>
          </div>
        </aside>
      )}
      <main>
        <header className="row">
          <div className="title">
            <IconButton
              label={sidebar ? t("隐藏侧边栏") : t("显示侧边栏")}
              onClick={() => toggleSidebar(!sidebar)}
            >
              <PanelLeft />
            </IconButton>
            <i />
            <button title={t("重命名项目")} onClick={() => nameDialog("rename")}>
              <h1>{p.title}</h1>
              <Pencil />
            </button>
          </div>
          <div className="header-actions">
            {!sidebar && (
              <IconButton label={t("设置")} onClick={() => open("settings")}>
                <Gear />
              </IconButton>
            )}
            <button onClick={() => nameDialog("new")} disabled={!!busy}>
              <Plus />
              {t("新建项目")}
            </button>
            <button className="secondary" disabled={!clip || !!busy} onClick={() => exportClip(clip)}>
              <Share />
              {t("导出音频")}
            </button>
          </div>
        </header>
        <div className="workspace">
          <div className="top">
            <section className="panel script">
              <div className="row">
                <h2>
                  <FileText />
                  {t("配音文稿")}
                </h2>
                <button
                  className="import"
                  onClick={async () => {
                    try {
                      const text = await api().import_text()
                      if (text != null) {
                        if (p.text.trim()) {
                          setImported(text)
                          open("replace")
                        } else patch({ text })
                      }
                    } catch (e) {
                      fail(e)
                    }
                  }}
                >
                  <FileUp />
                  {t("导入文本")}
                </button>
              </div>
              <textarea
                aria-label={t("配音文稿")}
                placeholder={t("输入文字，或导入 TXT 文稿…")}
                maxLength={2000}
                spellCheck={false}
                value={p.text}
                onChange={(e) => patch({ text: e.target.value })}
              />
              <div className="row script-foot">
                <span>{t("{count} / 2,000 字", { count: [...p.text].length })}</span>
                {take && draftChanged(p, take.draft) && (
                  <span className="modified" title={t("当前文稿或声音设置已有变化，导出仍使用现有音轨")}>
                    {t("更改后尚未生成")}
                  </span>
                )}
                <button disabled={!p.text} onClick={() => patch({ text: "" })}>
                  <Trash2 />
                  {t("清空")}
                </button>
              </div>
            </section>
            <section className="panel params">
              <div className="row">
                <h2>
                  <Settings2 />
                  {t("声音设置")}
                </h2>
                <IconButton label={t("恢复默认语速与音量")} onClick={() => patch({ speed: 1, volume: 1 })}>
                  <RotateCcw />
                </IconButton>
              </div>
              <div className="selector">
                <button onClick={() => open("voices")} className="grow">
                  {v ? (
                    <>
                      <Orb v={v} size={42} />
                      <div className="grow">
                        {v.name}
                        <small>
                          {voiceLabel(v, t)} · {t(kinds[v.kind])}
                        </small>
                      </div>
                    </>
                  ) : (
                    <div>{t("请选择音色")}</div>
                  )}
                </button>
                {v && (
                  <IconButton
                    label={previewKey === v.id ? t("停止试听") : t("试听音色")}
                    className="audition"
                    onClick={() => preview(v)}
                  >
                    {previewKey === v.id ? <Square fill="currentColor" /> : <Play fill="currentColor" />}
                  </IconButton>
                )}
                <IconButton label={t("切换音色")} onClick={() => open("voices")}>
                  <ChevronDown />
                </IconButton>
              </div>
              <label className="row language">
                <span>
                  <Globe2 />
                  {t("语言")}
                </span>
                <select
                  aria-label={t("语言")}
                  value={p.lang}
                  onChange={(e) => {
                    const lang = e.target.value
                    if (v && v.kind !== "clone" && lang !== v.lang) {
                      const other =
                        info.voices.find((n) => n.kind === v.kind && n.lang === lang) ||
                        info.voices.find((n) => n.lang === lang)
                      if (other) pick(other)
                    } else patch({ lang })
                  }}
                >
                  <LanguageOptions />
                </select>
              </label>
              {(["speed", "volume"] as const).map((key) => {
                const speed = key === "speed",
                  min = speed ? 0.5 : 0,
                  max = speed ? 2 : 1.5
                return (
                  <label key={key} className="param">
                    <span className="row">
                      <span>
                        {speed ? <Wind /> : <Volume2 />}
                        {speed ? t("语速") : t("音量")}
                      </span>
                      <span className="number">
                        {speed ? p.speed.toFixed(2) + "×" : Math.round(p.volume * 100) + "%"}
                      </span>
                    </span>
                    <input
                      type="range"
                      min={min}
                      max={max}
                      step={speed ? 0.05 : 0.01}
                      value={p[key]}
                      style={{ backgroundSize: ((p[key] - min) / (max - min)) * 100 + "% 100%" }}
                      onChange={(e) => patch({ [key]: +e.target.value })}
                    />
                  </label>
                )
              })}
              <button
                className="primary generate"
                disabled={!v || !!busy || !p.text.trim()}
                onClick={generate}
              >
                {busy === "generate" ? <Spinner /> : <AudioLines />}
                {busy === "generate" ? t("正在生成…") : need ? t("查看模型状态") : t("生成语音")}
                {!busy && <kbd>{mac ? "⌘ ↵" : "Ctrl ↵"}</kbd>}
              </button>
            </section>
          </div>
          <Timeline
            clip={clip}
            busy={!!busy}
            step={step}
            edit={edit}
            audio={audio}
            onPlay={stopPreview}
            fail={fail}
            undo={!!take && take.index > 0}
            redo={!!take && take.index < take.clips.length - 1}
          />
        </div>
      </main>
      {screen === "voices" && (
        <Voices
          info={info}
          close={close}
          pick={pick}
          playing={previewKey}
          preview={preview}
          clone={() => open("clone")}
          remove={(voice) => {
            setRemoveV(voice)
            open("removeVoice")
          }}
        />
      )}
      {screen === "clone" && (
        <Clone
          initialLang={p.lang}
          info={info}
          close={close}
          settings={() => open("settings")}
          done={async (key) => {
            const voices = await api().voices()
            setInfo({ ...info, voices })
            pick(voices.find((voice) => voice.id === key)!)
            setNote(t("声音已添加到声音库"))
          }}
        />
      )}
      {screen === "settings" && (
        <Settings
          info={info}
          updateButton={updateButton}
          close={close}
          update={(changes) => setInfo((old) => ({ ...old, ...changes }))}
        />
      )}
      {screen === "update" && <UpdateDialog updates={updates} version={info.version} close={close} />}
      {screen === "history" && (
        <Modal title={t("生成历史")} close={close} wide>
          {!allTakes.length && <div className="empty">{t("生成的音轨会出现在这里")}</div>}
          <div className="history">
            {allTakes.map(({ project, take: entry }) => (
              <div className="item" key={entry.id}>
                <ListMusic />
                <button disabled={!!busy} className="grow" onClick={() => switchProject(project, entry)}>
                  <strong>{project.title}</strong>
                  <span>{entry.draft.text}</span>
                  <small>
                    {new Date(entry.created).toLocaleString(info.interface.language)} ·{" "}
                    {info.voices.find((voice) => voice.id === entry.draft.voice)?.name || t("原音色已删除")} ·{" "}
                    {time(entry.clips[entry.index].seconds, true)}
                  </small>
                </button>
                <IconButton
                  label={t("导出该版本")}
                  onClick={() => exportClip(entry.clips[entry.index], project.title)}
                >
                  <Share />
                </IconButton>
              </div>
            ))}
          </div>
        </Modal>
      )}
      {(screen === "new" || screen === "rename") && (
        <Modal title={screen === "new" ? t("新建项目") : t("项目名称")} close={close}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              commit()
            }}
          >
            <input
              autoFocus
              aria-label={t("项目名称")}
              placeholder={t("未命名项目")}
              value={name}
              maxLength={60}
              onChange={(e) => setName(e.target.value)}
            />
            <div className="actions">
              {screen === "rename" && (
                <button
                  type="button"
                  className="danger left"
                  disabled={!!busy}
                  onClick={() => open("delete")}
                >
                  <Trash2 />
                  {t("删除项目")}
                </button>
              )}
              <button type="button" className="secondary" onClick={close}>
                {t("取消")}
              </button>
              <button className="primary" disabled={screen === "rename" && !name.trim()}>
                {screen === "new" ? t("创建") : t("保存")}
              </button>
            </div>
          </form>
        </Modal>
      )}
      {(screen === "delete" || screen === "removeVoice" || screen === "replace") && (
        <Modal
          title={
            screen === "delete"
              ? t("删除项目？")
              : screen === "removeVoice"
                ? t("删除克隆声音？")
                : t("替换当前文稿？")
          }
          close={close}
        >
          <p>
            {screen === "delete"
              ? t("将永久删除「{name}」和它的所有音轨版本。", { name: target?.title ?? "" })
              : screen === "removeVoice"
                ? t("删除「{name}」的声纹和逐字稿。已生成的音频将保留。", { name: removeV?.name ?? "" })
                : t("导入的文本将替换当前文稿。已生成的音轨不受影响。")}
          </p>
          <div className="actions">
            <button className="secondary" onClick={close}>
              {t("取消")}
            </button>
            <button
              className={"primary " + (screen === "replace" ? "" : "red")}
              onClick={async () => {
                if (screen === "replace") {
                  patch({ text: imported })
                  close()
                } else if (screen === "delete") commit()
                else if (removeV) {
                  try {
                    await api().remove_clone(removeV.id)
                    setInfo({ ...info, voices: await api().voices() })
                    open("voices")
                  } catch (e) {
                    fail(e)
                  }
                }
              }}
            >
              {screen === "replace" ? t("替换文稿") : t("删除")}
            </button>
          </div>
        </Modal>
      )}
      {feedback && screen && document.querySelector("dialog[open]")
        ? createPortal(feedback, document.querySelector("dialog[open]")!)
        : feedback}
    </div>
  )
  return <TextContext.Provider value={t}>{content}</TextContext.Provider>
}

const root = createRoot(document.getElementById("root")!)
async function start() {
  try {
    const data = await api().boot()
    root.render(<App data={data} first={!data.workspace} />)
  } catch (e) {
    const t = translator(document.documentElement.lang.startsWith("zh") ? "zh" : "en")
    root.render(
      <div className="empty" role="alert">
        {t("无法载入工作室")} · {errorText(e)}
      </div>,
    )
  }
}
if (typeof window.pywebview?.api?.boot === "function") start()
else window.addEventListener("pywebviewready", start, { once: true })
