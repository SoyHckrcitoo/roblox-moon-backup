from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .core import BackupError

USER_AGENT = "MoonBackupRoblox/1.2"


@dataclass(frozen=True)
class RobloxGameInfo:
    place_id: int
    universe_id: int | None
    name: str
    creator_name: str
    creator_id: int | None
    copying_allowed: bool
    url: str


def parse_place_id(value: str) -> int:
    """Acepta enlace de juego de Roblox o Place ID suelto."""
    text = value.strip()
    if re.fullmatch(r"\d+", text):
        return int(text)
    parsed = urllib.parse.urlparse(text if "://" in text else f"https://{text}")
    host = parsed.netloc.lower()
    if "roblox.com" not in host:
        raise BackupError("Pega un enlace de roblox.com o el Place ID del juego.")
    match = re.search(r"/games/(\d+)", parsed.path)
    if match:
        return int(match.group(1))
    query = urllib.parse.parse_qs(parsed.query)
    for key in ("placeId", "place_id", "id"):
        values = query.get(key) or []
        if values and values[0].isdigit():
            return int(values[0])
    raise BackupError("No encontré el Place ID en ese enlace. Usa el enlace del juego: roblox.com/games/123456/Nombre")


def _get_json(url: str, timeout: float = 10.0) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise BackupError(f"Roblox respondió {exc.code} al consultar el juego.") from exc
    except Exception as exc:
        raise BackupError("No pude consultar Roblox. Revisa tu conexión y el enlace.") from exc


def fetch_game_info(place_id: int, timeout: float = 10.0) -> RobloxGameInfo:
    universe = _get_json(
        f"https://apis.roblox.com/universes/v1/places/{place_id}/universe",
        timeout=timeout,
    )
    universe_id = universe.get("universeId")
    name = f"Juego {place_id}"
    creator_name = "desconocido"
    creator_id = None
    copying_allowed = False
    if universe_id:
        games = _get_json(
            f"https://games.roblox.com/v1/games?universeIds={int(universe_id)}",
            timeout=timeout,
        )
        data = games.get("data") or []
        if data:
            game = data[0]
            name = str(game.get("name") or name)
            creator = game.get("creator") or {}
            creator_name = str(creator.get("name") or creator_name)
            creator_id = int(creator["id"]) if creator.get("id") else None
            copying_allowed = bool(game.get("copyingAllowed"))
    return RobloxGameInfo(
        place_id=int(place_id),
        universe_id=int(universe_id) if universe_id else None,
        name=name,
        creator_name=creator_name,
        creator_id=creator_id,
        copying_allowed=copying_allowed,
        url=f"https://www.roblox.com/games/{place_id}",
    )


def download_place_file(info: RobloxGameInfo, destination: Path, timeout: float = 60.0) -> Path:
    """Descarga el .rbxl solo si Roblox marca el juego como copiable.

    No usa cookies ni intenta saltar el copylock: si copyingAllowed es False,
    Roblox no entrega el archivo y la app lo explica.
    """
    if not info.copying_allowed:
        raise BackupError(
            f"«{info.name}» de {info.creator_name} está copylocked: Roblox no permite descargarlo. "
            "Si es tuyo o tienes permiso, el creador tiene que exportar el .rbxl desde Studio, "
            "pasártelo o ponerlo uncopylocked. El tratado jurado no desbloquea un juego copylocked."
        )
    delivery = _get_json(
        f"https://assetdelivery.roblox.com/v2/assetId/{info.place_id}",
        timeout=timeout,
    )
    locations = delivery.get("locations") or []
    if not locations or not locations[0].get("location"):
        raise BackupError("Roblox no entregó el archivo del juego aunque figura como copiable.")
    location = str(locations[0]["location"])
    request = urllib.request.Request(location, headers={"User-Agent": USER_AGENT})
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read()
    except Exception as exc:
        raise BackupError("Falló la descarga del juego desde Roblox.") from exc
    if len(data) < 100 or b"<roblox" not in data[:200].lower():
        raise BackupError("Lo descargado no parece un archivo .rbxl válido; no se ha guardado.")
    destination.write_bytes(data)
    return destination
