"""Normaliza el resultado de PyInstaller en un asset descargable por sistema."""

from __future__ import annotations

import argparse
import shutil
import tarfile
import zipfile
from pathlib import Path


def zip_path(source: Path, target: Path) -> None:
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        if source.is_file():
            archive.write(source, arcname=source.name)
            return
        for path in sorted(source.rglob("*")):
            if path.is_file() or path.is_symlink():
                archive.write(path, arcname=path.relative_to(source.parent))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("label", help="Windows, macOS-Intel, macOS-AppleSilicon o Linux")
    args = parser.parse_args()

    dist = Path("dist")
    output = Path("release-assets")
    output.mkdir(exist_ok=True)

    windows_exe = dist / "MoonBackup.exe"
    mac_app = dist / "MoonBackup.app"
    plain_binary = dist / "MoonBackup"

    if args.label == "Windows":
        if not windows_exe.is_file():
            raise SystemExit("No se encontró dist/MoonBackup.exe")
        shutil.copy2(windows_exe, output / "MoonBackup-Roblox-Windows.exe")
    elif args.label.startswith("macOS"):
        target = output / f"MoonBackup-Roblox-{args.label}.zip"
        if mac_app.exists():
            zip_path(mac_app, target)
        elif plain_binary.is_file():
            zip_path(plain_binary, target)
        else:
            raise SystemExit("No se encontró la app de macOS en dist/")
    elif args.label == "Linux":
        if not plain_binary.is_file():
            raise SystemExit("No se encontró dist/MoonBackup")
        target = output / "MoonBackup-Roblox-Linux.tar.gz"
        with tarfile.open(target, "w:gz") as archive:
            archive.add(plain_binary, arcname="MoonBackup")
            if Path("README.md").exists():
                archive.add("README.md", arcname="README.md")
    else:
        raise SystemExit(f"Etiqueta no soportada: {args.label}")

    for asset in sorted(output.iterdir()):
        print(asset)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
