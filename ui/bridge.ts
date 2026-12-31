import { translator, type Interface, type Message, type Preference, type Translate } from "./i18n"

export const languages: Record<string, Message> = {
  zh: "中文",
  en: "英语",
  ja: "日语",
  ko: "韩语",
  fr: "法语",
  de: "德语",
  es: "西班牙语",
  pt: "葡萄牙语",
  it: "意大利语",
}
export const phrases: Record<string, string> = {
  zh: "你好，欢迎试听。今天的海风很温柔。",
  en: "Hello. Welcome to your new voice studio.",
  ja: "こんにちは。今日も素敵な一日を。",
  ko: "안녕하세요. 오늘도 좋은 하루 보내세요.",
  fr: "Bonjour. Je vous souhaite une très belle journée.",
  de: "Hallo und herzlich willkommen im Studio.",
  es: "Hola. Espero que tengas un bonito día.",
  pt: "Olá. Espero que tenha um bom dia.",
  it: "Ciao. Ti auguro una buona giornata.",
}
export const kinds = { system: "系统", mini: "NeuTTS", clone: "克隆" } as const
export type Voice = { id: string; name: string; lang: string; kind: keyof typeof kinds; locale?: string }
export type Clip = { id: string; seconds: number }
export type Draft = { text: string; voice: string; lang: string; speed: number; volume: number }
export type Take = { id: string; created: number; draft: Draft; clips: Clip[]; index: number }
export type Project = Draft & { id: string; title: string; active: string; takes: Take[] }
export type Workspace = { current: string; projects: Project[] }
export type Model = { folder: string; ready: boolean; encoder: boolean; japanese: boolean }
type Cli = {
  path: string
  platform: "mac" | "windows"
  installed: boolean
  packaged: boolean
  state: "missing" | "installed" | "stale" | "conflict"
  warning?: string
}
type Skill = { path: string; installed: boolean; current: boolean }
export type Info = {
  version: string
  voices: Voice[]
  model: Model
  cli: Cli
  skill: Skill
  interface: Interface
}
export type Recording = { audio: string; name: string; seconds: number }
export type UpdateCheck =
  { status: "current" | "failed" } | { status: "available"; tag: string; filename: string; size: number }
interface Bridge {
  boot(): Promise<Info & { workspace: Workspace | null }>
  set_language(preference: Preference): Promise<Interface>
  save(workspace: Workspace, revision: number): Promise<void>
  voices(): Promise<Voice[]>
  generate(text: string, voice: string, lang: string, speed: number, volume: number): Promise<Clip>
  edit(id: string, op: string, start: number, end: number): Promise<Clip>
  discard(keys: string[]): Promise<void>
  preview(text: string, voice: string, lang: string): Promise<string>
  audio_chunk(id: string, offset: number): Promise<string>
  export(id: string, title: string): Promise<string | null>
  import_text(): Promise<string | null>
  recording(): Promise<Recording | null>
  mic_start(key: string): Promise<boolean>
  mic_status(key: string): Promise<{ active: boolean; seconds: number; level: number }>
  mic_finish(key: string): Promise<Recording>
  mic_cancel(key: string): Promise<void>
  clone(name: string, transcript: string, lang: string, consent: boolean, audio: string): Promise<string>
  remove_clone(id: string): Promise<void>
  website(): Promise<void>
  github(release: boolean): Promise<void>
  check_update(): Promise<UpdateCheck>
  download_update(tag: string): Promise<boolean>
  update_progress(): Promise<number>
  cancel_update(): Promise<void>
  open_update(tag: string): Promise<boolean>
  notices(): Promise<string>
  cli_state(): Promise<Cli>
  install_cli(addPath: boolean): Promise<Cli>
  skill_folder(): Promise<Skill>
  install_skill(): Promise<Skill>
}
declare global {
  interface Window {
    pywebview: { api: Bridge }
  }
}
export const api = () => window.pywebview.api
let revision = 0
export const save = (ws: Workspace) => api().save(ws, ++revision)
export const id = () => Array.from(crypto.getRandomValues(new Uint32Array(4)), (v) => v.toString(16)).join("")
const accents: Record<string, Message> = {
  "zh-CN": "普通话",
  "zh-TW": "台湾普通话",
  "zh-HK": "粤语",
  "en-US": "美式英语",
  "en-GB": "英式英语",
}
export const voiceLabel = (v: Voice, t: Translate) => t(accents[v.locale || ""] || languages[v.lang])
export function newProject(v: Voice, title: string, text = ""): Project {
  return { id: id(), title, text, voice: v.id, lang: v.lang, speed: 1, volume: 1, takes: [], active: "" }
}
export function defaultVoice(info: Info) {
  const lang = info.interface.language
  return (
    info.voices.find((v) =>
      info.model.ready ? v.id === (lang === "zh" ? "lin" : "nora") : v.kind === "system" && v.lang === lang,
    ) ||
    info.voices.find((v) => v.kind === "system") ||
    info.voices[0]
  )
}
export function initial(info: Info): Workspace {
  const v = defaultVoice(info)
  const project =
    v.lang === "zh"
      ? newProject(
          v,
          "晨间电台 · 开场白",
          "早上好，欢迎收听今天的晨间电台。\n\n窗外的城市刚刚醒来，阳光穿过树梢，落在还带着露水的草地上。\n\n给自己倒一杯热咖啡，和我一起，慢慢开启新的一天。",
        )
      : v.lang === "en"
        ? newProject(
            v,
            "Morning Radio · Opening",
            "Good morning, and welcome to Morning Radio.\n\nThe city is just waking up. Sunlight filters through the trees, and there's still dew on the grass.\n\nPour yourself a cup of coffee and ease into the day with me.",
          )
        : newProject(v, translator(info.interface.language)("声音示例"), phrases[v.lang])
  return { current: project.id, projects: [project] }
}
export function time(n: number, precise = false) {
  const cs = Math.floor(n * 100 + 0.00001)
  return (
    [Math.floor(cs / 6000), Math.floor(cs / 100) % 60].map((n) => String(n).padStart(2, "0")).join(":") +
    (precise ? "." + String(cs % 100).padStart(2, "0") : "")
  )
}
export function decode(s: string) {
  return Uint8Array.from(atob(s), (c) => c.charCodeAt(0))
}
export async function readAudio(id: string) {
  const chunks: Uint8Array<ArrayBuffer>[] = []
  let count = 0
  while (true) {
    const data = decode(await api().audio_chunk(id, count))
    chunks.push(data)
    count += data.length
    if (data.length < 768 * 1024) break
  }
  const blob = new Blob(chunks, { type: "audio/wav" })
  // Studio writes canonical RIFF/PCM16 with a fixed 44-byte header.
  return { data: new Int16Array(await blob.arrayBuffer(), 44), url: URL.createObjectURL(blob) }
}
