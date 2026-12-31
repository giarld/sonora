import { useEffect, useState } from "react"
import { Check, CircleArrowUp, Download, ExternalLink, RefreshCw } from "lucide-react"
import { api, type UpdateCheck } from "./bridge"
import { Modal, Spinner, errorText } from "./common"
import { useText, type Message, type Translate } from "./i18n"

type Phase = "idle" | "downloading" | "canceling" | "ready" | "opening"

export function useUpdates(t: Translate) {
  const [result, setResult] = useState<UpdateCheck | { status: "checking" | "idle" }>({ status: "checking" })
  const [phase, setPhase] = useState<Phase>("idle")
  const [percent, setPercent] = useState(0)
  const [error, setError] = useState("")
  const release = result.status === "available" ? result : null

  async function check(manual = false) {
    setResult({ status: "checking" })
    const next = await api()
      .check_update()
      .catch(() => ({ status: "failed" }) as const)
    // Keep offline startup quiet. Manual checks always show their outcome.
    setResult(manual || next.status === "available" ? next : { status: "idle" })
  }
  useEffect(() => {
    void check()
  }, [])

  useEffect(() => {
    if (phase !== "downloading" || !release) return
    let stopped = false
    let timer: number
    const poll = async () => {
      const bytes = await api()
        .update_progress()
        .catch(() => null)
      if (stopped) return
      if (bytes !== null) setPercent(Math.floor((bytes / release.size) * 100))
      timer = window.setTimeout(poll, 400)
    }
    timer = window.setTimeout(poll, 400)
    return () => {
      stopped = true
      window.clearTimeout(timer)
    }
  }, [phase, release])

  async function download() {
    if (!release || phase !== "idle") return
    setError("")
    setPercent(0)
    setPhase("downloading")
    try {
      setPhase((await api().download_update(release.tag)) ? "ready" : "idle")
    } catch (e) {
      setError(errorText(e))
      setPhase("idle")
    }
  }
  async function cancel() {
    setPhase("canceling")
    try {
      await api().cancel_update()
    } catch (e) {
      setError(errorText(e))
      setPhase((old) => (old === "canceling" ? "downloading" : old))
    }
  }
  async function install() {
    if (!release || phase !== "ready") return
    setError("")
    setPhase("opening")
    try {
      if (!(await api().open_update(release.tag))) {
        setError(t("安装包已丢失或被修改，请重新下载。"))
        setPhase("idle")
        return
      }
      setPhase("ready")
    } catch (e) {
      setError(errorText(e))
      setPhase("ready")
    }
  }
  return { status: result.status, release, phase, percent, error, setError, check, download, cancel, install }
}

type Updates = ReturnType<typeof useUpdates>

export function UpdateButton({ updates, open }: { updates: Updates; open: () => void }) {
  const t = useText()
  const { status, phase, percent, release } = updates
  if (release) {
    const downloading = phase === "downloading" || phase === "canceling"
    const label = downloading
      ? t("下载中 {percent}%", { percent })
      : phase === "ready" || phase === "opening"
        ? t("打开安装包")
        : t("更新至 {tag}", { tag: release.tag })
    return (
      <button className="update-button available" title={label} onClick={open}>
        {downloading ? <Download /> : <CircleArrowUp />}
        <span>{label}</span>
      </button>
    )
  }
  const labels: Record<string, Message> = {
    checking: "检查中…",
    idle: "检查更新",
    current: "已是最新",
    failed: "检查失败，重试",
  }
  return (
    <button
      className="update-button"
      title={t("检查更新")}
      disabled={status === "checking"}
      onClick={() => updates.check(true)}
    >
      {status === "checking" ? <Spinner /> : status === "current" ? <Check /> : <RefreshCw />}
      {t(labels[status])}
    </button>
  )
}

export function UpdateDialog({
  updates,
  version,
  close,
}: {
  updates: Updates
  version: string
  close: () => void
}) {
  const t = useText()
  const { release, phase, percent, error } = updates
  if (!release) return null
  const downloading = phase === "downloading" || phase === "canceling"
  const ready = phase === "ready" || phase === "opening"
  const notes = () =>
    api()
      .github(true)
      .catch((e) => updates.setError(errorText(e)))
  return (
    <Modal title={t("发现新版本")} close={close} busy={phase === "opening"}>
      <div className="row release-info">
        <strong>
          Sonora v{version} → {release.tag}
        </strong>
        {release.filename && (
          <button className="link" onClick={notes}>
            {t("版本说明")} <ExternalLink />
          </button>
        )}
      </div>
      {release.filename ? (
        <>
          <small>
            {release.filename} · {(release.size / 1_000_000).toFixed(1)} MB
          </small>
          {downloading ? (
            <div className="download-progress">
              <progress value={percent} max={100} aria-label={t("下载更新")} />
              <small>{t("下载中 {percent}%", { percent })}</small>
            </div>
          ) : ready ? (
            <>
              <p className="ok" role="status">
                <Check />
                {t("安装包已通过 SHA-256 校验")}
              </p>
              <p>
                {release.filename.endsWith(".dmg")
                  ? t("打开安装包后，退出 Sonora。将新版本拖到「应用程序」并选择「替换」。")
                  : t("打开安装包后，退出 Sonora，按安装向导提示授予管理员权限并完成更新。")}
              </p>
            </>
          ) : (
            <p>{t("将从 GitHub 下载并校验安装包。你可以在下载期间继续使用 Sonora。")}</p>
          )}
        </>
      ) : (
        <p>{t("此版本没有可供当前系统自动校验的安装包，请前往 GitHub 查看下载选项。")}</p>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        {downloading ? (
          <>
            <button className="secondary" disabled={phase === "canceling"} onClick={updates.cancel}>
              {phase === "canceling" ? t("正在取消…") : t("取消下载")}
            </button>
            <button className="primary" onClick={close}>
              {t("后台下载")}
            </button>
          </>
        ) : (
          <>
            <button className="secondary" onClick={close} disabled={phase === "opening"}>
              {t("稍后")}
            </button>
            {!release.filename ? (
              <button className="primary" onClick={notes}>
                {t("前往 GitHub")} <ExternalLink />
              </button>
            ) : ready ? (
              <button className="primary" disabled={phase === "opening"} onClick={updates.install}>
                {phase === "opening" ? <Spinner /> : <ExternalLink />}
                {t("打开安装包")}
              </button>
            ) : (
              <button className="primary" onClick={updates.download}>
                <Download />
                {t("下载更新")}
              </button>
            )}
          </>
        )}
      </div>
    </Modal>
  )
}
