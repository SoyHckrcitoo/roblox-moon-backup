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
TREATY_NAME = "treaty.json"
TREATY_VERSION = 1
TREATY_BASES = {"own", "permission", "uncopylocked"}
TREATY_TEXT = (
    "Juro que este juego es mío, que tengo permiso escrito de su creador, "
    "o que su creador lo publicó como uncopylocked/template para copiar. "
    "Si miento, acepto el permaban de Moon Backup por mi ID de Roblox y el hash del juego."
)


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
    treaty: dict | None = None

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
            treaty=data.get("treaty") if isinstance(data.get("treaty"), dict) else None,
        )


def treaty_digest(treaty: dict) -> str:
    payload = {key: value for key, value in treaty.items() if key != "treaty_digest"}
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def make_treaty(
    *,
    roblox_username: str,
    roblox_user_id: int | None,
    basis: str,
    permission_source: str,
    game_sha256: str,
    accepted_at: str,
) -> dict:
    username = roblox_username.strip().lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", username):
        raise BackupError("Pon tu usuario de Roblox válido (3-20 letras, números o _).")
    if basis not in TREATY_BASES:
        raise BackupError("Elige si es tu juego, tienes permiso o es uncopylocked.")
    source = permission_source.strip()
    if basis in {"permission", "uncopylocked"} and not source:
        raise BackupError("Indica la fuente del permiso o el enlace uncopylocked.")
    if roblox_user_id is not None and int(roblox_user_id) <= 0:
        raise BackupError("El ID de Roblox no es válido.")
    treaty = {
        "treaty_version": TREATY_VERSION,
        "roblox_username": username,
        "roblox_user_id": int(roblox_user_id) if roblox_user_id else None,
        "basis": basis,
        "permission_source": source,
        "game_sha256": game_sha256,
        "accepted_at": accepted_at,
        "declaration": TREATY_TEXT,
    }
    treaty["treaty_digest"] = treaty_digest(treaty)
    return treaty


def verify_treaty(record: "BackupRecord") -> bool:
    if not record.treaty:
        return False
    return (
        record.treaty.get("game_sha256") == record.sha256
        and record.treaty.get("treaty_digest") == treaty_digest(record.treaty)
    )


def find_ban(
    entries: list[dict],
    *,
    roblox_username: str = "",
    roblox_user_id: int | None = None,
    game_sha256: str = "",
) -> dict | None:
    username = roblox_username.strip().lstrip("@").lower()
    for entry in entries or []:
        entry_id = entry.get("roblox_user_id")
        entry_name = str(entry.get("roblox_username", "")).strip().lstrip("@").lower()
        entry_hash = str(entry.get("game_sha256", "")).strip().lower()
        if roblox_user_id and entry_id and int(entry_id) == int(roblox_user_id):
            return entry
        if username and entry_name and username == entry_name:
            return entry
        if game_sha256 and entry_hash and game_sha256.lower() == entry_hash:
            return entry
    return None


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

    def __init__(self, root: Path | str, ban_entries: list[dict] | None = None):
        self.root = Path(root).expanduser()
        self.root.mkdir(parents=True, exist_ok=True)
        self.ban_entries = ban_entries or []

    def _raise_if_banned(self, **kwargs) -> None:
        ban = find_ban(self.ban_entries, **kwargs)
        if ban:
            reason = str(ban.get("reason", "tratado jurado falso")).strip()
            raise BackupError(f"Permaban de Moon Backup: {reason}.")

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
        sworn: bool = False,
        roblox_username: str = "",
        roblox_user_id: int | None = None,
        basis: str = "own",
        permission_source: str = "",
    ) -> tuple[BackupRecord, bool]:
        """Añade una copia con tratado jurado. Devuelve (registro, ya_existía)."""
        if not (sworn or confirmed_own_or_permission):
            raise BackupError("Tienes que aceptar el tratado jurado para guardar la copia.")
        if not roblox_username.strip():
            raise BackupError("Pon tu usuario de Roblox para firmar el tratado jurado.")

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
        self._raise_if_banned(
            roblox_username=roblox_username,
            roblox_user_id=roblox_user_id,
            game_sha256=digest,
        )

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
                format_version=2,
                treaty=make_treaty(
                    roblox_username=roblox_username,
                    roblox_user_id=roblox_user_id,
                    basis=basis,
                    permission_source=permission_source,
                    game_sha256=digest,
                    accepted_at=now.isoformat(),
                ),
            )
            (folder / MANIFEST_NAME).write_text(
                json.dumps(asdict(record), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            (folder / TREATY_NAME).write_text(
                json.dumps(record.treaty, ensure_ascii=False, indent=2) + "\n",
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
        if as_zip:
            treaty = record.treaty or {}
            self._raise_if_banned(
                roblox_username=str(treaty.get("roblox_username", "")),
                roblox_user_id=treaty.get("roblox_user_id"),
                game_sha256=record.sha256,
            )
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
                treaty_file = self.backup_dir(record) / TREATY_NAME
                if treaty_file.exists():
                    archive.write(treaty_file, arcname=TREATY_NAME)
                elif record.treaty:
                    archive.writestr(
                        TREATY_NAME,
                        json.dumps(record.treaty, ensure_ascii=False, indent=2) + "\n",
                    )
            return target

        target = self._unique_destination(destination, record.stored_filename)
        shutil.copy2(source, target)
        if sha256_file(target) != record.sha256:
            target.unlink(missing_ok=True)
            raise BackupError("La exportación no coincide con el backup.")
        return target

    def create_report(
        self,
        backup_id: str,
        destination_dir: Path | str,
        *,
        reporter_username: str = "",
        reason: str = "",
    ) -> Path:
        record = self.get(backup_id)
        destination = Path(destination_dir).expanduser()
        destination.mkdir(parents=True, exist_ok=True)
        report = {
            "report_version": 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "reporter_roblox_username": reporter_username.strip().lstrip("@"),
            "reason": reason.strip(),
            "backup": asdict(record),
            "treaty_valid": verify_treaty(record),
            "next_step": (
                "Envía este reporte al mantenedor. Si se prueba que el tratado era falso, "
                "se añade a banlist.json por ID de Roblox y hash del juego."
            ),
        }
        target = self._unique_destination(destination, f"reporte-{record.id}.json")
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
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
