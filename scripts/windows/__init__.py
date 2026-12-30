"""Build a self-contained x64 MSI from the staged PyInstaller directory."""

import struct
import subprocess

from scripts.bundle_model import BUNDLED
from studio import ROOT, VERSION


def license_rtf(text):
    # WiX reads text as UTF-8 before writing the MSI database. Keep the RTF
    # source ASCII, using signed UTF-16 code units for Unicode (including pairs).
    parts = [r"{\rtf1\ansi\uc1{\fonttbl{\f0 Segoe UI;}}\f0\fs18 "]
    for (unit,) in struct.iter_unpack("<h", text.encode("utf-16-le")):
        if unit == 10:
            parts.append("\\par\n")
        elif 32 <= unit <= 126:
            char = chr(unit)
            parts.append("\\" + char if char in "\\{}" else char)
        else:
            parts.append(rf"\u{unit}?")
    return "".join(parts) + "}"


def build_msi(destination, out):
    build = ROOT / "build"
    licenses = "\n\n".join(
        path.read_text(encoding="utf-8").strip() for path in (ROOT / "LICENSE", BUNDLED / "LICENSE")
    )
    (build / "licenses.rtf").write_text(license_rtf(licenses), encoding="ascii")
    subprocess.run(
        [
            "dotnet",
            "build",
            str(ROOT / "scripts/windows/Sonora.wixproj"),
            "--configuration",
            "Release",
            "--output",
            str(destination),
            "-p:Platform=x64",
            f"-p:BaseIntermediateOutputPath={build / 'wix'}/",
            f"-p:SonoraVersion={VERSION}",
            f"-p:BuildDir={build}",
            f"-p:AppDir={destination / 'Sonora'}",
        ],
        check=True,
    )
    installer = destination / "Sonora-Windows-x64.msi"
    installer.replace(out / installer.name)
