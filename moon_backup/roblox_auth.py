from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .core import BackupError

AUTHORIZE_URL = "https://apis.roblox.com/oauth/v1/authorize"
TOKEN_URL = "https://apis.roblox.com/oauth/v1/token"
USERINFO_URL = "https://apis.roblox.com/oauth/v1/userinfo"
DEFAULT_REDIRECT_URI = "http://localhost:8765/oauth/callback"
SESSION_PATH = Path.home() / ".moon-backup-session.json"
LOCAL_OAUTH_CONFIG = Path.home() / ".moon-backup-oauth.json"
REPO_OAUTH_CONFIG = Path(__file__).resolve().parent.parent / "oauth_config.json"


@dataclass(frozen=True)
class RobloxSession:
    roblox_user_id: int
    username: str
    display_name: str = ""
    logged_in_at: float = 0.0


def load_client_id() -> str:
    env = os.environ.get("MOON_BACKUP_ROBLOX_CLIENT_ID", "").strip()
    if env:
        return env
    for path in (LOCAL_OAUTH_CONFIG, REPO_OAUTH_CONFIG):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            client_id = str(data.get("client_id", "")).strip()
            if client_id:
                return client_id
        except (OSError, ValueError, TypeError):
            continue
    return ""


def save_local_client_id(client_id: str) -> None:
    LOCAL_OAUTH_CONFIG.write_text(
        json.dumps({"client_id": client_id.strip()}, indent=2) + "\n",
        encoding="utf-8",
    )


def make_pkce() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    return verifier, challenge


def build_authorize_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    query = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "openid profile",
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
    )
    return f"{AUTHORIZE_URL}?{query}"


def _post_form(url: str, fields: dict[str, str], timeout: float = 15.0) -> dict:
    request = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(fields).encode(),
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "MoonBackupRoblox/1.2",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:300]
        raise BackupError(f"Roblox rechazó el login ({exc.code}): {detail}") from exc
    except Exception as exc:
        raise BackupError("No pude completar el login con Roblox.") from exc


def exchange_code(client_id: str, redirect_uri: str, code: str, verifier: str) -> dict:
    return _post_form(
        TOKEN_URL,
        {
            "grant_type": "authorization_code",
            "code": code,
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        },
    )


def fetch_userinfo(access_token: str, timeout: float = 15.0) -> RobloxSession:
    request = urllib.request.Request(
        USERINFO_URL,
        headers={
            "Authorization": f"Bearer {access_token}",
            "User-Agent": "MoonBackupRoblox/1.2",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise BackupError("Roblox no devolvió tu perfil tras el login.") from exc
    return session_from_userinfo(data)


def session_from_userinfo(data: dict) -> RobloxSession:
    user_id = data.get("sub") or data.get("id") or data.get("user_id")
    username = (
        data.get("preferred_username")
        or data.get("username")
        or data.get("name")
        or ""
    )
    if not user_id or not username:
        raise BackupError("El perfil de Roblox no trajo usuario e ID.")
    return RobloxSession(
        roblox_user_id=int(user_id),
        username=str(username),
        display_name=str(data.get("name") or data.get("display_name") or ""),
        logged_in_at=time.time(),
    )


def save_session(session: RobloxSession) -> None:
    SESSION_PATH.write_text(json.dumps(asdict(session), indent=2) + "\n", encoding="utf-8")
    try:
        SESSION_PATH.chmod(0o600)
    except OSError:
        pass


def load_session() -> RobloxSession | None:
    try:
        data = json.loads(SESSION_PATH.read_text(encoding="utf-8"))
        return RobloxSession(
            roblox_user_id=int(data["roblox_user_id"]),
            username=str(data["username"]),
            display_name=str(data.get("display_name", "")),
            logged_in_at=float(data.get("logged_in_at", 0)),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def clear_session() -> None:
    SESSION_PATH.unlink(missing_ok=True)


def login_with_browser(
    client_id: str,
    redirect_uri: str = DEFAULT_REDIRECT_URI,
    *,
    timeout: float = 180.0,
    open_browser: bool = True,
) -> RobloxSession:
    """Login oficial OAuth2+PKCE. Nunca pide contraseña ni cookie de Roblox."""
    if not client_id.strip():
        raise BackupError(
            "Falta el Client ID de la app OAuth de Moon Backup. "
            "El dueño debe registrarla en Creator Dashboard > Credentials > OAuth 2.0 Apps "
            f"con redirect {redirect_uri} y scopes openid + profile."
        )
    parsed = urllib.parse.urlparse(redirect_uri)
    if parsed.hostname not in {"localhost", "127.0.0.1"}:
        raise BackupError("La app de escritorio usa redirect localhost para el login.")
    port = parsed.port or 80
    callback_path = parsed.path or "/oauth/callback"
    verifier, challenge = make_pkce()
    state = secrets.token_urlsafe(24)
    result: dict[str, str] = {}
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if urllib.parse.urlparse(self.path).path != callback_path:
                self.send_response(404)
                self.end_headers()
                return
            result["code"] = (query.get("code") or [""])[0]
            result["state"] = (query.get("state") or [""])[0]
            result["error"] = (query.get("error") or [""])[0]
            body = (
                "<html><body style='font-family:sans-serif;background:#101116;color:#fff'>"
                "<h2>Moon Backup</h2><p>Login recibido. Ya puedes cerrar esta pestaña y volver a la app.</p>"
                "</body></html>"
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            done.set()

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = build_authorize_url(client_id.strip(), redirect_uri, state, challenge)
        if open_browser:
            webbrowser.open(url)
        if not done.wait(timeout):
            raise BackupError("El login de Roblox tardó demasiado. Inténtalo otra vez.")
    finally:
        server.shutdown()
        server.server_close()

    if result.get("error"):
        raise BackupError(f"Roblox canceló el login: {result['error']}")
    if result.get("state") != state or not result.get("code"):
        raise BackupError("La respuesta de login de Roblox no es válida.")
    tokens = exchange_code(client_id.strip(), redirect_uri, result["code"], verifier)
    access_token = str(tokens.get("access_token") or "")
    if not access_token:
        raise BackupError("Roblox no entregó token de acceso.")
    session = fetch_userinfo(access_token)
    save_session(session)
    return session
