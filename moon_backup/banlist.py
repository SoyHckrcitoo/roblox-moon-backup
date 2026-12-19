from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

BANLIST_URL = (
    "https://raw.githubusercontent.com/SoyHckrcitoo/roblox-moon-backup/main/banlist.json"
)
CACHE_PATH = Path.home() / ".moon-backup-banlist.json"
ISSUES_URL = "https://github.com/SoyHckrcitoo/roblox-moon-backup/issues/new"


def parse_banlist(data: object) -> list[dict]:
    if isinstance(data, dict):
        entries = data.get("bans", [])
    else:
        entries = data
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]


def load_banlist(*, fetch_remote: bool = True, timeout: float = 3.0) -> list[dict]:
    """Carga la lista pública de baneados; si no hay red usa la caché local."""
    if fetch_remote:
        try:
            request = urllib.request.Request(
                BANLIST_URL, headers={"User-Agent": "MoonBackupRoblox/1.1"}
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8")
            entries = parse_banlist(json.loads(raw))
            try:
                CACHE_PATH.write_text(raw, encoding="utf-8")
            except OSError:
                pass
            return entries
        except Exception:
            pass
    try:
        return parse_banlist(json.loads(CACHE_PATH.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return []


def lookup_roblox_user_id(username: str, timeout: float = 3.0) -> int | None:
    """Resuelve usuario -> ID con la API pública de Roblox. None si no se puede."""
    clean = username.strip().lstrip("@")
    if not clean:
        return None
    payload = json.dumps(
        {"usernames": [clean], "excludeBannedUsers": False}
    ).encode("utf-8")
    request = urllib.request.Request(
        "https://users.roblox.com/v1/usernames/users",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "MoonBackupRoblox/1.1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        users = data.get("data") or []
        if users and users[0].get("id"):
            return int(users[0]["id"])
    except Exception:
        return None
    return None


def report_issue_url(record, reason: str = "") -> str:
    treaty = record.treaty or {}
    title = f"Reporte tratado jurado: {record.game_name} ({record.id})"
    body = "\n".join(
        [
            "Reporte de posible tratado jurado falso en Moon Backup Roblox.",
            "",
            f"- Backup: `{record.id}`",
            f"- Juego: {record.game_name} v{record.version}",
            f"- Hash SHA-256: `{record.sha256}`",
            f"- Usuario declarado: @{treaty.get('roblox_username', 'sin tratado')}",
            f"- ID de Roblox declarado: {treaty.get('roblox_user_id') or 'sin resolver'}",
            f"- Base declarada: {treaty.get('basis', 'sin tratado')}",
            f"- Fuente del permiso: {treaty.get('permission_source') or 'no indicada'}",
            f"- Motivo del reporte: {reason.strip() or 'explica aquí las pruebas'}",
            "",
            "Adjunta pruebas de autoría/permiso. Si se confirma, se añadirá a banlist.json por ID + hash.",
        ]
    )
    query = urllib.parse.urlencode({"title": title, "body": body})
    return f"{ISSUES_URL}?{query}"
