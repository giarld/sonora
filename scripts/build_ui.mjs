import { build } from "esbuild"
import { Resvg } from "@resvg/resvg-js"
import pngToIco from "png-to-ico"
import { readFileSync, writeFileSync, mkdirSync } from "node:fs"

const output = "build/assets"
mkdirSync(output, { recursive: true })
const bundle = await build({
  entryPoints: ["ui/main.tsx"],
  bundle: true,
  minify: true,
  write: false,
  define: { "process.env.NODE_ENV": '"production"' },
  target: ["safari16", "chrome110"],
})
const css = readFileSync("ui/style.css", "utf8")
const logo = readFileSync("ui/assets/sonora.svg", "utf8")
const src = "data:image/svg+xml;base64," + Buffer.from(logo).toString("base64")
const js = bundle.outputFiles[0].text.replaceAll("__APP_LOGO__", src).replace(/<\/script/gi, "<\\/script")
writeFileSync(
  output + "/index.html",
  `<!doctype html><html lang="zh-CN">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline' 'unsafe-eval'; media-src blob: data:; base-uri 'none'; form-action 'none'">
<title>Sonora</title><style>${css}</style></head>
<body><div id="root"></div><script>${js}</script></body></html>`,
)
const render = (width) => new Resvg(logo, { fitTo: { mode: "width", value: width } }).render().asPng()
writeFileSync("build/sonora.ico", await pngToIco([16, 32, 48, 64, 128, 256].map(render)))
if (process.platform === "darwin") {
  const chunk = (tag, bytes) => {
    const header = Buffer.alloc(8)
    header.write(tag)
    header.writeUInt32BE(8 + bytes.length, 4)
    return Buffer.concat([header, bytes])
  }
  const images = {
    icp4: 16,
    icp5: 32,
    icp6: 64,
    ic07: 128,
    ic08: 256,
    ic09: 512,
    ic10: 1024,
    ic11: 32,
    ic12: 64,
    ic13: 256,
    ic14: 512,
  }
  const entries = Object.entries(images).map(([tag, w]) => chunk(tag, render(w)))
  writeFileSync("build/sonora.icns", chunk("icns", Buffer.concat(entries)))
  // dmgbuild combines the standard and Retina artwork into one Finder background.
  const artwork = readFileSync("ui/assets/installer.svg", "utf8")
  for (const scale of [1, 2]) {
    const image = new Resvg(artwork, { fitTo: { mode: "zoom", value: scale } })
    writeFileSync(`build/installer${scale === 2 ? "@2x" : ""}.png`, image.render().asPng())
  }
}
const licenses = ["lucide-react", "react", "react-dom", "scheduler"].map(
  (name) => name + "\n" + readFileSync("node_modules/" + name + "/LICENSE", "utf-8"),
)
licenses.unshift("Sonora\n" + readFileSync("LICENSE", "utf8"))
writeFileSync(output + "/NOTICES.txt", licenses.join("\n\n"))
