from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .core import BackupError, Vault, default_vault, human_size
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
    add.add_argument(
        "--confirm-own",
        action="store_true",
        help="Confirmas que es tu juego o que tienes permiso",
    )

    sub.add_parser("list", help="Listar backups")

    verify = sub.add_parser("verify", help="Comprobar un backup o todos")
    verify.add_argument("backup_id", nargs="?", help="ID; vacío = todos")

    export = sub.add_parser("export", help="Restaurar/exportar un backup")
    export.add_argument("backup_id")
    export.add_argument("destination", type=Path)
    export.add_argument("--zip", action="store_true", help="Exportar como ZIP")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command in (None, "gui"):
        return run_gui()

    vault = Vault(args.vault or load_vault_path() or default_vault())
    try:
        if args.command == "add":
            record, existed = vault.add_backup(
                args.file,
                game_name=args.name,
                note=args.note,
                confirmed_own_or_permission=args.confirm_own,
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
                all_ok = all_ok and ok
                print(f"{'OK' if ok else 'DAÑADO'}\t{record.id}")
            return 0 if all_ok else 1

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
