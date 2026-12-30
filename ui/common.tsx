import { useText } from "./i18n"
import { useEffect, useRef, type ReactNode, type ComponentProps } from "react"
import { X, LoaderCircle } from "lucide-react"
import type { Voice } from "./bridge"
export function IconButton({
  label,
  children,
  className = "",
  ...props
}: { label: string } & ComponentProps<"button">) {
  return (
    <button type="button" className={"icon " + className} title={label} aria-label={label} {...props}>
      {children}
    </button>
  )
}
export function Orb({ v, size = 40 }: { v: Voice; size?: number }) {
  const tint =
    v.id === "lin" || v.id === "sys:Tingting"
      ? 0
      : [...v.id].reduce((n, c) => n + c.charCodeAt(0) * 37, 0) % 360
  return (
    <span
      aria-hidden
      className="orb"
      style={{ width: size, height: size, filter: "hue-rotate(" + tint + "deg)" }}
    />
  )
}
export function Modal({
  title,
  close,
  children,
  wide = false,
  busy = false,
}: {
  title: string
  close: () => void
  children: ReactNode
  wide?: boolean
  busy?: boolean
}) {
  const t = useText()
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current!
    d.showModal()
    return () => d.close()
  }, [])
  return (
    <dialog
      ref={ref}
      className={wide ? "wide" : ""}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault()
        if (!busy) close()
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget && !busy) close()
      }}
    >
      <div className="modal-inner">
        <div className="row modal-head">
          <h2>{title}</h2>
          <IconButton label={t("关闭")} disabled={busy} onClick={close}>
            <X />
          </IconButton>
        </div>
        {children}
      </div>
    </dialog>
  )
}
export const Spinner = () => <LoaderCircle className="spin" />
export const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e))
