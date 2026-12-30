import { useState } from "react"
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
  const [q, search] = useState(""),
    [filter, setFilter] = useState("all")
  const [lang, setLang] = useState("")
  const rows = info.voices.filter(
    (v) =>
      (filter === "all" || filter === v.kind) &&
      (!lang || v.lang === lang) &&
      [v.name, v.id, voiceLabel(v), languages[v.lang]]
        .join(" ")
        .toLowerCase()
        .includes(q.trim().toLowerCase()),
  )
  return (
    <Modal title="声音库" close={close} wide>
      <div className="row">
        <div className="segmented">
          {[
            ["all", "全部"],
            ["mini", "NeuTTS"],
            ["clone", "我的克隆"],
            ["system", "系统"],
          ].map(([key, title]) => (
            <button key={key} aria-pressed={filter === key} onClick={() => setFilter(key)}>
              {title}
            </button>
          ))}
        </div>
        <button className="primary" onClick={clone}>
          <Mic />
          克隆声音
        </button>
      </div>
      <div className="row voice-search">
        <label className="search">
          <Search />
          <input
            value={q}
            onChange={(e) => search(e.target.value)}
            placeholder="搜索音色或语言"
            aria-label="搜索音色或语言"
          />
        </label>
        <select aria-label="筛选语种" value={lang} onChange={(e) => setLang(e.target.value)}>
          <option value="">所有语言</option>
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
                {voiceLabel(v)} · {kinds[v.kind]}
              </small>
            </div>
            {v.kind === "clone" && (
              <IconButton label="删除音色" onClick={() => remove(v)}>
                <Trash2 />
              </IconButton>
            )}
            <IconButton label={playing === v.id ? "停止试听" : "试听 " + v.name} onClick={() => preview(v)}>
              {playing === v.id ? <Pause /> : <Play />}
            </IconButton>
            <button className="secondary" onClick={() => pick(v)}>
              使用
            </button>
          </div>
        ))}
        {!rows.length && (
          <div className="empty">
            {filter === "clone" ? "暂无匹配音色，可从已授权的录音克隆声音" : "没有符合条件的音色"}
          </div>
        )}
      </div>
    </Modal>
  )
}

export function LanguageOptions() {
  return (
    <>
      {Object.entries(languages).map(([key, name]) => (
        <option value={key} key={key}>
          {name}
        </option>
      ))}
    </>
  )
}

export function Settings({ info, close, update }: Base & { update: (patch: Partial<Info>) => void }) {
  const [tab, setTab] = useState("model")
  const [notices, setNotices] = useState(""),
    [addPath, setAddPath] = useState(false)
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [note, setNote] = useState("")
  const { model, cli, skill } = info
  const cliLabels = { missing: "未安装", installed: "已安装", stale: "需要重新关联", conflict: "路径冲突" }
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
    <Modal title="设置" close={close} busy={busy} wide>
      <fieldset disabled={busy}>
        <div className="tabs">
          {(
            [
              ["model", "语音模型", Cpu],
              ["cli", "命令行", Terminal],
              ["skill", "技能", Blocks],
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
                  {model.ready ? "已内置" : "开发预览 · 仅系统音色"}
                </span>
              </div>
              <p>
                {model.ready
                  ? "使用内置模型在本机合成语音、克隆声音。无需联网，文稿和声纹保存在本机。"
                  : "此构建未包含 NeuTTS 权重，可使用系统音色进行合成和音轨编辑。"}
              </p>
              <div className="components">
                <div className="row">
                  语音合成 · 20 种预设音色<span>{model.ready ? "可用" : "未包含"}</span>
                </div>
                <div className="row">
                  声纹编码器<span>{model.encoder ? "可用" : "未包含"}</span>
                </div>
                <div className="row">
                  日语词典<span>{model.japanese ? "可用" : "未包含"}</span>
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
                  {notices ? "收起许可说明" : "模型许可与第三方声明"}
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
              <p>在当前用户目录中创建 sonora 命令，指向此应用。移动应用后可在这里重新关联。</p>
              <div className="path">{cli.path}</div>
              <label className="check">
                <input
                  type="checkbox"
                  disabled={!canInstall}
                  checked={addPath}
                  onChange={(e) => setAddPath(e.target.checked)}
                />
                安装时将命令目录加入 PATH{cli.platform === "mac" ? "（~/.zshrc）" : "（当前用户）"}
              </label>
              <pre>sonora voices</pre>
              {!cli.packaged && <p>请从打包后的 Sonora 应用安装 CLI。</p>}
              {cli.state === "conflict" && (
                <p role="alert">命令位置已被占用或无法读取。请检查上方路径，已有文件将保留。</p>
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
                        ? "已安装 CLI 并配置 PATH。请在新终端中运行 sonora voices。"
                        : "已安装 CLI。若命令目录不在 PATH 中，请使用上方完整路径。"
                    })
                  }
                >
                  <Terminal />
                  {cli.installed ? "重新安装 CLI" : cli.state === "stale" ? "修复关联" : "安装 CLI"}
                </button>
              </div>
            </>
          ) : (
            <>
              <div className="row">
                <h3>sonora-tts</h3>
                <span className={skill.current ? "ok" : ""}>
                  {skill.current ? "已是随附版本" : skill.installed ? "已安装" : "未安装"}
                </span>
              </div>
              <p>
                为支持 Skills 的智能助手提供本地合成、声纹克隆和音轨编辑说明。请先安装
                CLI。更新会使用当前应用内附的技能版本。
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
                  更改父目录
                </button>
                <button
                  className="primary"
                  onClick={() =>
                    run(async () => {
                      update({ skill: await api().install_skill() })
                      return "技能已写入，重新加载助手后生效"
                    })
                  }
                >
                  <Blocks />
                  {skill.installed ? "更新技能" : "安装技能"}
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
          <button className="link" onClick={() => api().website()}>
            基于 NeuTTS <ExternalLink />
          </button>
        </div>
      </fieldset>
    </Modal>
  )
}
