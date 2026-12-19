from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .banlist import load_banlist, lookup_roblox_user_id, report_issue_url
from .core import BackupError, Vault, default_vault, human_size, verify_treaty
from .gui import load_vault_path, run_gui


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="moon-backup",
        description="Copias versionadas de tus propios juegos de Roblox.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--vault", type=Path, help="Carpeta de la biblioteca")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("gui", help="Abrir la app")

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
