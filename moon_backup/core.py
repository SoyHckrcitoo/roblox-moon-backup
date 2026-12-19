from __future__ import annotations

import hashlib
import json
import re
import shutil
import unicodedata
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_EXTENSIONS = {".rbxl", ".rbxlx", ".rbxm", ".rbxmx"}
MANIFEST_NAME = "manifest.json"


class BackupError(ValueError):
    """Error comprensible para mostrar en la interfaz."""


@dataclass(frozen=True)
class BackupRecord:
    id: str
    game_name: str
    game_slug: str
    version: int
    created_at: str
    original_filename: str
    stored_filename: str
    extension: str
    size_bytes: int
    sha256: str
    note: str = ""
    format_version: int = 1

    @classmethod
    def from_dict(cls, data: dict) -> "BackupRecord":
        return cls(
            id=str(data["id"]),
            game_name=str(data["game_name"]),
            game_slug=str(data["game_slug"]),
            version=int(data["version"]),
            created_at=str(data["created_at"]),
            original_filename=str(data["original_filename"]),
            stored_filename=str(data["stored_filename"]),
            extension=str(data["extension"]),
            size_bytes=int(data["size_bytes"]),
            sha256=str(data["sha256"]),
            note=str(data.get("note", "")),
            format_version=int(data.get("format_version", 1)),
        )


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()
    return slug or "mi-juego"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def human_size(size: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def default_vault() -> Path:
    documents = Path.home() / "Documents"
    base = documents if documents.exists() else Path.home()
    return base / "Moon Backup Roblox"


class Vault:
    """Biblioteca local de copias versionadas.

    Solo organiza archivos que el usuario ya exportó desde Roblox Studio.
    No descarga ni extrae juegos de otras personas.
    """

    def __init__(self, root: Path | str):
        self.root = Path(root).expanduser()
        self.root.mkdir(parents=True, exist_ok=True)

    def _manifest_paths(self) -> list[Path]:
        return sorted(self.root.glob(f"*/*/{MANIFEST_NAME}"))

    def list_backups(self) -> list[BackupRecord]:
        records: list[BackupRecord] = []
        for manifest in self._manifest_paths():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
                records.append(BackupRecord.from_dict(data))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return sorted(records, key=lambda r: (r.created_at, r.version), reverse=True)

    def get(self, backup_id: str) -> BackupRecord:
        for record in self.list_backups():
            if record.id == backup_id:
                return record
        raise BackupError(f"No existe el backup {backup_id!r}.")

    def backup_dir(self, record: BackupRecord) -> Path:
        matches = list((self.root / record.game_slug).glob(f"v{record.version:04d}_*"))
        for candidate in matches:
            manifest = candidate / MANIFEST_NAME
            if not manifest.exists():
                continue
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if data.get("id") == record.id:
                return candidate
        raise BackupError("No se encontró la carpeta de ese backup.")

    def backup_file(self, record: BackupRecord) -> Path:
        return self.backup_dir(record) / record.stored_filename

    def add_backup(
        self,
        source: Path | str,
        game_name: str | None = None,
        note: str = "",
        *,
        confirmed_own_or_permission: bool = False,
    ) -> tuple[BackupRecord, bool]:
        """Añade una copia. Devuelve (registro, ya_existía)."""
        if not confirmed_own_or_permission:
            raise BackupError(
                "Confirma que es tu juego o que tienes permiso para guardar esta copia."
            )

        source_path = Path(source).expanduser()
        if not source_path.is_file():
            raise BackupError("Ese archivo no existe.")
        extension = source_path.suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
            raise BackupError(f"Formato no válido. Usa uno de estos: {allowed}.")
        size = source_path.stat().st_size
        if size <= 0:
            raise BackupError("El archivo está vacío.")

        clean_name = (game_name or source_path.stem).strip() or source_path.stem
        slug = slugify(clean_name)
        digest = sha256_file(source_path)

        existing = [
            record
            for record in self.list_backups()
            if record.game_slug == slug and record.sha256 == digest
        ]
        if existing:
            return existing[0], True

        versions = [r.version for r in self.list_backups() if r.game_slug == slug]
        version = (max(versions) + 1) if versions else 1
        now = datetime.now(timezone.utc)
        stamp = now.strftime("%Y%m%d-%H%M%S")
        backup_id = f"{slug}-v{version:04d}-{digest[:8]}"
        folder = self.root / slug / f"v{version:04d}_{stamp}"
        folder.mkdir(parents=True, exist_ok=False)

        stored_filename = f"{slug}-v{version:04d}{extension}"
        destination = folder / stored_filename
        temporary = folder / f".{stored_filename}.tmp"
        try:
            shutil.copy2(source_path, temporary)
            if sha256_file(temporary) != digest:
                raise BackupError("La copia no coincide con el original. No se ha guardado.")
            temporary.replace(destination)

            record = BackupRecord(
                id=backup_id,
                game_name=clean_name,
                game_slug=slug,
                version=version,
                created_at=now.isoformat(),
                original_filename=source_path.name,
                stored_filename=stored_filename,
                extension=extension,
                size_bytes=size,
                sha256=digest,
                note=note.strip(),
            )
            (folder / MANIFEST_NAME).write_text(
                json.dumps(asdict(record), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            return record, False
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    def verify(self, backup_id: str) -> bool:
        record = self.get(backup_id)
        path = self.backup_file(record)
        return (
            path.is_file()
            and path.stat().st_size == record.size_bytes
            and sha256_file(path) == record.sha256
        )

    @staticmethod
    def _unique_destination(folder: Path, filename: str) -> Path:
        candidate = folder / filename
        if not candidate.exists():
            return candidate
        stem = Path(filename).stem
        suffix = Path(filename).suffix
        counter = 2
        while True:
            candidate = folder / f"{stem} ({counter}){suffix}"
            if not candidate.exists():
                return candidate
            counter += 1

    def export_backup(
        self,
        backup_id: str,
        destination_dir: Path | str,
        *,
        as_zip: bool = False,
    ) -> Path:
        record = self.get(backup_id)
        if not self.verify(backup_id):
            raise BackupError("El backup está dañado o incompleto; no se ha exportado.")

        destination = Path(destination_dir).expanduser()
        destination.mkdir(parents=True, exist_ok=True)
        source = self.backup_file(record)

        if as_zip:
            target = self._unique_destination(
                destination, f"{record.game_slug}-v{record.version:04d}-backup.zip"
            )
            manifest = self.backup_dir(record) / MANIFEST_NAME
            with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.write(source, arcname=record.stored_filename)
                archive.write(manifest, arcname=MANIFEST_NAME)
            return target

        target = self._unique_destination(destination, record.stored_filename)
        shutil.copy2(source, target)
        if sha256_file(target) != record.sha256:
            target.unlink(missing_ok=True)
            raise BackupError("La exportación no coincide con el backup.")
        return target

    def delete_backup(self, backup_id: str) -> None:
        record = self.get(backup_id)
        folder = self.backup_dir(record).resolve()
        root = self.root.resolve()
        if root not in folder.parents:
            raise BackupError("Ruta de backup no segura; no se ha borrado nada.")
        shutil.rmtree(folder)
        game_folder = root / record.game_slug
        try:
            game_folder.rmdir()
        except OSError:
            pass
