from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .banlist import load_banlist, lookup_roblox_user_id, report_issue_url
from .core import BackupError, Vault, default_vault, human_size, verify_treaty
from .gui import load_vault_path, run_gui
from .core import find_ban
from .roblox_auth import clear_session, load_client_id, load_session, login_with_browser, save_local_client_id
from .roblox_link import download_place_file, fetch_game_info, parse_place_id


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="moon-backup",
        description="Copias versionadas de tus propios juegos de Roblox.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--vault", type=Path, help="Carpeta de la biblioteca")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("gui", help="Abrir la app")

    login = sub.add_parser("login", help="Iniciar sesión oficial con Roblox (OAuth+PKCE)")
    login.add_argument("--client-id", help="Client ID público de tu app OAuth de Roblox")
    sub.add_parser("whoami", help="Ver la sesión de Roblox guardada")
    sub.add_parser("logout", help="Cerrar la sesión de Roblox")

    add = sub.add_parser("add", help="Guardar un .rbxl/.rbxm exportado por ti")
    add.add_argument("file", type=Path)
    add.add_argument("--name", help="Nombre del juego")
    add.add_argument("--note", default="", help="Nota de esta versión")
    add.add_argument("--roblox-user", required=True, help="Tu usuario de Roblox")
    add.add_argument("--roblox-id", type=int, help="Tu ID de Roblox (si no, se busca)")
    add.add_argument(
        "--basis",
        choices=["own", "permission", "uncopylocked"],
        default="own",
        help="own=mi juego, permission=permiso escrito, uncopylocked=creador permite copiar",
    )
    add.add_argument("--permission-source", default="", help="Fuente del permiso/enlace")
    add.add_argument(
        "--swear",
        action="store_true",
        help="Aceptas el tratado jurado; si mientes, permaban por ID + hash",
    )
    add.add_argument("--confirm-own", action="store_true", help="Alias antiguo de --swear")

    link = sub.add_parser("add-link", help="Descargar backup desde enlace si Roblox lo marca copiable")
    link.add_argument("url", help="Enlace roblox.com/games/... o Place ID")
    link.add_argument("--name", help="Nombre (por defecto el del juego)")
    link.add_argument("--note", default="")
    link.add_argument("--roblox-user", required=True)
    link.add_argument("--roblox-id", type=int)
    link.add_argument("--basis", choices=["own", "permission", "uncopylocked"], default="uncopylocked")
    link.add_argument("--swear", action="store_true", help="Aceptas el tratado jurado")

    sub.add_parser("list", help="Listar backups")

    verify = sub.add_parser("verify", help="Comprobar un backup o todos")
    verify.add_argument("backup_id", nargs="?", help="ID; vacío = todos")

    export = sub.add_parser("export", help="Restaurar/exportar un backup")
    export.add_argument("backup_id")
    export.add_argument("destination", type=Path)
    export.add_argument("--zip", action="store_true", help="Exportar como ZIP")

    report = sub.add_parser("report", help="Crear reporte de tratado jurado falso")
    report.add_argument("backup_id")
    report.add_argument("destination", type=Path)
    report.add_argument("--reporter", default="", help="Tu usuario de Roblox")
    report.add_argument("--reason", default="", help="Motivo y pruebas")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command in (None, "gui"):
        return run_gui()

    if args.command == "login":
        client_id = args.client_id or load_client_id()
        if args.client_id:
            save_local_client_id(args.client_id)
        try:
            session = login_with_browser(client_id)
        except BackupError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        ban = find_ban(load_banlist(), roblox_username=session.username, roblox_user_id=session.roblox_user_id)
        if ban:
            clear_session()
            print(f"Permaban: @{session.username} no puede unirse a Moon Backup.", file=sys.stderr)
            return 3
        print(f"Sesión iniciada: @{session.username} · ID {session.roblox_user_id}")
        return 0
    if args.command == "whoami":
        session = load_session()
        print(f"@{session.username} · ID {session.roblox_user_id}" if session else "Sin sesión")
        return 0 if session else 1
    if args.command == "logout":
        clear_session()
        print("Sesión cerrada")
        return 0

    vault = Vault(args.vault or load_vault_path() or default_vault(), ban_entries=load_banlist())
    try:
        if args.command == "add":
            record, existed = vault.add_backup(
                args.file,
                game_name=args.name,
                note=args.note,
                sworn=args.swear or args.confirm_own,
                roblox_username=args.roblox_user,
                roblox_user_id=args.roblox_id or lookup_roblox_user_id(args.roblox_user),
                basis=args.basis,
                permission_source=args.permission_source,
            )
            print(
                f"{'Ya existía' if existed else 'Guardado'}: "
                f"{record.game_name} v{record.version} · {record.id}"
            )
            return 0

        if args.command == "add-link":
            import tempfile

            info = fetch_game_info(parse_place_id(args.url))
            print(f"{info.name} · creador: {info.creator_name} · copiable: {info.copying_allowed}")
            with tempfile.TemporaryDirectory() as tmp:
                downloaded = download_place_file(info, Path(tmp) / f"{info.place_id}.rbxl")
                record, existed = vault.add_backup(
                    downloaded,
                    game_name=args.name or info.name,
                    note=args.note or f"Importado por enlace: {info.url}",
                    sworn=args.swear,
                    roblox_username=args.roblox_user,
                    roblox_user_id=args.roblox_id or lookup_roblox_user_id(args.roblox_user),
                    basis=args.basis,
                    permission_source=info.url,
                )
            print(f"{'Ya existía' if existed else 'Guardado'}: {record.game_name} v{record.version} · {record.id}")
            return 0

        if args.command == "list":
            records = vault.list_backups()
            if not records:
                print("No hay backups todavía.")
                return 0
            for record in records:
                print(
                    f"{record.id}\t{record.game_name} v{record.version}\t"
                    f"{human_size(record.size_bytes)}\t{record.created_at[:10]}"
                )
            return 0

        if args.command == "verify":
            records = [vault.get(args.backup_id)] if args.backup_id else vault.list_backups()
            if not records:
                print("No hay backups que verificar.")
                return 0
            all_ok = True
            for record in records:
                ok = vault.verify(record.id)
                treaty_ok = verify_treaty(record) if record.treaty else None
                all_ok = all_ok and ok and treaty_ok is not False
                treaty_label = "sin tratado" if treaty_ok is None else ("tratado OK" if treaty_ok else "TRATADO ALTERADO")
                print(f"{'OK' if ok else 'DAÑADO'}\t{record.id}\t{treaty_label}")
            return 0 if all_ok else 1

        if args.command == "report":
            record = vault.get(args.backup_id)
            target = vault.create_report(
                args.backup_id,
                args.destination,
                reporter_username=args.reporter,
                reason=args.reason,
            )
            print(target)
            print(report_issue_url(record, args.reason))
            return 0

        if args.command == "export":
            target = vault.export_backup(args.backup_id, args.destination, as_zip=args.zip)
            print(target)
            return 0
    except (BackupError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
