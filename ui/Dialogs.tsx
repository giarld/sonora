import { useText, type Preference } from "./i18n"
import { useState, type ReactNode } from "react"
import {
  Check,
  ExternalLink,
  FolderOpen,
  Mic,
  Pause,
  Play,
  Search,
  Terminal,
  Trash2,
  Blocks,
  Cpu,
  Globe2,
} from "lucide-react"
import { api, kinds, languages, voiceLabel, type Info, type Voice } from "./bridge"
import { Modal, IconButton, Orb, errorText } from "./common"

type Base = { close: () => void; info: Info }
type PlayProps = { preview: (v: Voice) => void; playing: string }
export function Voices({
  close,
  info,
  preview,
  playing,
  pick,
  clone,
  remove,
}: Base &
  PlayProps & {
    pick: (v: Voice) => void
    clone: () => void
    remove: (v: Voice) => void
  }) {
  const t = useText()
  const [q, search] = useState(""),
    [filter, setFilter] = useState("all")
  const [lang, setLang] = useState("")
  const rows = info.voices.filter(
    (v) =>
      (filter === "all" || filter === v.kind) &&
      (!lang || v.lang === lang) &&
      [v.name, v.id, voiceLabel(v, t), t(languages[v.lang])]
        .join(" ")
        .toLowerCase()
        .includes(q.trim().toLowerCase()),
  )
  return (
    <Modal title={t("声音库")} close={close} wide>
      <div className="row">
        <div className="segmented">
          {[
            ["all", t("全部")],
            ["mini", "NeuTTS"],
            ["clone", t("我的克隆")],
            ["system", t("系统")],
          ].map(([key, title]) => (
            <button key={key} aria-pressed={filter === key} onClick={() => setFilter(key)}>
              {title}
            </button>
          ))}
        </div>
        <button className="primary" onClick={clone}>
          <Mic />
          {t("克隆声音")}
        </button>
      </div>
      <div className="row voice-search">
        <label className="search">
          <Search />
          <input
            value={q}
            onChange={(e) => search(e.target.value)}
            placeholder={t("搜索音色或语言")}
            aria-label={t("搜索音色或语言")}
          />
        </label>
        <select aria-label={t("筛选语种")} value={lang} onChange={(e) => setLang(e.target.value)}>
          <option value="">{t("所有语言")}</option>
          <LanguageOptions />
        </select>
      </div>
      <div className="voice-list">
        {rows.map((v) => (
          <div className="voice item" key={v.id}>
            <Orb v={v} />
            <div className="grow">
              <strong>{v.name}</strong>
              <small>
                {voiceLabel(v, t)} · {t(kinds[v.kind])}
              </small>
            </div>
            {v.kind === "clone" && (
              <IconButton label={t("删除音色")} onClick={() => remove(v)}>
                <Trash2 />
              </IconButton>
            )}
            <IconButton
              label={playing === v.id ? t("停止试听") : t("试听 {name}", { name: v.name })}
              onClick={() => preview(v)}
            >
              {playing === v.id ? <Pause /> : <Play />}
            </IconButton>
            <button className="secondary" onClick={() => pick(v)}>
              {t("使用")}
            </button>
          </div>
        ))}
        {!rows.length && (
          <div className="empty">
            {filter === "clone" ? t("暂无匹配音色，可从已授权的录音克隆声音") : t("没有符合条件的音色")}
          </div>
        )}
      </div>
    </Modal>
  )
}

export function LanguageOptions() {
  const t = useText()
  return (
    <>
      {Object.entries(languages).map(([key, name]) => (
        <option value={key} key={key}>
          {t(name)}
        </option>
      ))}
    </>
  )
}

export function Settings({
  info,
  close,
  update,
  updateButton,
}: Base & { update: (patch: Partial<Info>) => void; updateButton: ReactNode }) {
  const t = useText()
  const [tab, setTab] = useState("model")
  const [notices, setNotices] = useState(""),
    [addPath, setAddPath] = useState(false)
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [note, setNote] = useState("")
  const { model, cli, skill } = info
  const cliLabels = {
    missing: t("未安装"),
    installed: t("已安装"),
    stale: t("需要重新关联"),
    conflict: t("路径冲突"),
  }
  const canInstall = cli.packaged && cli.state !== "conflict"
  async function run(action: () => Promise<string>) {
    setBusy(true)
    setError("")
    setNote("")
    try {
      setNote(await action())
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={t("设置")} close={close} busy={busy} wide>
      <fieldset disabled={busy}>
        <div className="row app-language">
          <label htmlFor="app-language">
            <Globe2 />
            {t("界面语言")}
          </label>
          <select
            id="app-language"
            value={info.interface.preference}
            onChange={(e) => {
              const preference = e.target.value as Preference
              void run(async () => {
                const next = await api().set_language(preference)
                update({ interface: next })
                update({ voices: await api().voices() })
                return ""
              })
            }}
          >
            <option value="system">{t("跟随系统")}</option>
            <option lang="en" value="en">
              English
            </option>
            <option lang="zh-CN" value="zh">
              简体中文
            </option>
          </select>
        </div>
        <div className="tabs">
          {(
            [
              ["model", t("语音模型"), Cpu],
              ["cli", t("命令行"), Terminal],
              ["skill", t("技能"), Blocks],
            ] as const
          ).map(([key, label, Icon]) => (
            <button
              key={key}
              aria-pressed={tab === key}
              onClick={() => {
                setTab(key)
                setNote("")
                setError("")
                if (key === "cli") {
                  void run(async () => {
                    update({ cli: await api().cli_state() })
                    return ""
                  })
                }
              }}
            >
              <Icon />
              {label}
            </button>
          ))}
        </div>
        <div className="preference">
          {tab === "model" ? (
            <>
              <div className="row">
                <h3>NeuTTS Mini 1</h3>
                <span className={model.ready ? "ok" : ""}>
                  {model.ready ? t("已内置") : t("开发预览 · 仅系统音色")}
                </span>
              </div>
              <p>
                {model.ready
                  ? t("使用内置模型在本机合成语音、克隆声音。无需联网，文稿和声纹保存在本机。")
                  : t("此构建未包含 NeuTTS 权重，可使用系统音色进行合成和音轨编辑。")}
              </p>
              <div className="components">
                <div className="row">
                  {t("语音合成 · 20 种预设音色")}
                  <span>{model.ready ? t("可用") : t("未包含")}</span>
                </div>
                <div className="row">
                  {t("声纹编码器")}
                  <span>{model.encoder ? t("可用") : t("未包含")}</span>
                </div>
                <div className="row">
                  {t("日语词典")}
                  <span>{model.japanese ? t("可用") : t("未包含")}</span>
                </div>
              </div>
              <div className="actions">
                <button
                  className="secondary"
                  onClick={() =>
                    run(async () => {
                      setNotices(notices ? "" : await api().notices())
                      return ""
                    })
                  }
                >
                  {notices ? t("收起许可说明") : t("模型许可与第三方声明")}
                </button>
              </div>
              {notices && <pre className="notices">{notices}</pre>}
            </>
          ) : tab === "cli" ? (
            <>
              <div className="row">
                <h3>Sonora CLI</h3>
                <span className={cli.installed ? "ok" : ""}>
                  {cli.installed && <Check />}
                  {cliLabels[cli.state]}
                </span>
              </div>
              <p>{t("在当前用户目录中创建 sonora 命令，指向此应用。移动应用后可在这里重新关联。")}</p>
              <div className="path">{cli.path}</div>
              <label className="check">
                <input
                  type="checkbox"
                  disabled={!canInstall}
                  checked={addPath}
                  onChange={(e) => setAddPath(e.target.checked)}
                />
                {t("安装时将命令目录加入 PATH")}
                {cli.platform === "mac" ? t("（~/.zshrc）") : t("（当前用户）")}
              </label>
              <pre>sonora voices</pre>
              {!cli.packaged && <p>{t("请从打包后的 Sonora 应用安装 CLI。")}</p>}
              {cli.state === "conflict" && (
                <p role="alert">{t("命令位置已被占用或无法读取。请检查上方路径，已有文件将保留。")}</p>
              )}
              <div className="actions">
                <button
                  className="primary"
                  disabled={!canInstall}
                  onClick={() =>
                    run(async () => {
                      const result = await api().install_cli(addPath)
                      update({ cli: result })
                      if (result.warning) {
                        setError(result.warning)
                        return ""
                      }
                      setAddPath(false)
                      return addPath
                        ? t("已安装 CLI 并配置 PATH。请在新终端中运行 sonora voices。")
                        : t("已安装 CLI。若命令目录不在 PATH 中，请使用上方完整路径。")
                    })
                  }
                >
                  <Terminal />
                  {cli.installed ? t("重新安装 CLI") : cli.state === "stale" ? t("修复关联") : t("安装 CLI")}
                </button>
              </div>
            </>
          ) : (
            <>
              <div className="row">
                <h3>sonora-tts</h3>
                <span className={skill.current ? "ok" : ""}>
                  {skill.current ? t("已是随附版本") : skill.installed ? t("已安装") : t("未安装")}
                </span>
              </div>
              <p>
                {t(
                  "为支持 Skills 的智能助手提供本地合成、声纹克隆和音轨编辑说明。请先安装 CLI。更新会使用当前应用内附的技能版本。",
                )}
              </p>
              <div className="path">{skill.path}</div>
              <div className="actions">
                <button
                  className="secondary"
                  onClick={() =>
                    run(async () => {
                      update({ skill: await api().skill_folder() })
                      return ""
                    })
                  }
                >
                  <FolderOpen />
                  {t("更改父目录")}
                </button>
                <button
                  className="primary"
                  onClick={() =>
                    run(async () => {
                      update({ skill: await api().install_skill() })
                      return t("技能已写入，重新加载助手后生效")
                    })
                  }
                >
                  <Blocks />
                  {skill.installed ? t("更新技能") : t("安装技能")}
                </button>
              </div>
            </>
          )}
          {error && <p role="alert">{error}</p>}
          {note && (
            <p className="ok" role="status">
              {note}
            </p>
          )}
        </div>
        <div className="row about">
          Sonora {info.version}
          <div aria-live="polite">{updateButton}</div>
          <button className="link" onClick={() => api().website()}>
            {t("基于 NeuTTS")} <ExternalLink />
          </button>
        </div>
      </fieldset>
    </Modal>
  )
}
