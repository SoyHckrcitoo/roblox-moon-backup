from __future__ import annotations

import json
import os
import platform
import subprocess
from pathlib import Path

from .banlist import load_banlist, lookup_roblox_user_id, report_issue_url
from .core import find_ban
from .roblox_auth import (
    clear_session,
    load_client_id,
    load_session,
    login_with_browser,
    save_local_client_id,
)
from .roblox_link import download_place_file, fetch_game_info, parse_place_id
from .core import TREATY_TEXT, BackupError, BackupRecord, Vault, default_vault, human_size

CONFIG_PATH = Path.home() / ".moon-backup-roblox.json"
BG = "#101116"
PANEL = "#191b22"
TEXT = "#f4f4f5"
MUTED = "#a1a1aa"
ACCENT = "#7c3aed"
ACCENT_HOVER = "#8b5cf6"


def load_vault_path() -> Path:
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        path = Path(str(data["vault"])).expanduser()
        if str(path):
            return path
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return default_vault()


def save_vault_path(path: Path) -> None:
    try:
        CONFIG_PATH.write_text(
            json.dumps({"vault": str(path)}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass


def open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    system = platform.system()
    if system == "Windows":
        os.startfile(path)  # type: ignore[attr-defined]
    elif system == "Darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def run_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("Moon Backup — Roblox")
    root.geometry("980x640")
    root.minsize(820, 540)
    root.configure(bg=BG)

    vault = Vault(load_vault_path(), ban_entries=load_banlist())
    records_by_id: dict[str, BackupRecord] = {}
    session = load_session()
    if session and find_ban(
        vault.ban_entries,
        roblox_username=session.username,
        roblox_user_id=session.roblox_user_id,
    ):
        clear_session()
        session = None

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("TFrame", background=BG)
    style.configure("Panel.TFrame", background=PANEL)
    style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
    style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"))
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure(
        "TButton",
        background="#262833",
        foreground=TEXT,
        borderwidth=0,
        padding=(12, 8),
        font=("Segoe UI", 10),
    )
    style.map("TButton", background=[("active", "#333644")])
    style.configure("Accent.TButton", background=ACCENT, foreground="white")
    style.map("Accent.TButton", background=[("active", ACCENT_HOVER)])
    style.configure(
        "Treeview",
        background=PANEL,
        fieldbackground=PANEL,
        foreground=TEXT,
        rowheight=30,
        borderwidth=0,
    )
    style.configure(
        "Treeview.Heading",
        background="#262833",
        foreground=TEXT,
        borderwidth=0,
        font=("Segoe UI", 10, "bold"),
    )
    style.map("Treeview", background=[("selected", ACCENT)])
    style.configure(
        "TEntry",
        fieldbackground=PANEL,
        foreground=TEXT,
        insertcolor=TEXT,
        borderwidth=0,
        padding=8,
    )

    container = ttk.Frame(root, padding=22)
    container.pack(fill="both", expand=True)

    ttk.Label(container, text="Moon Backup", style="Title.TLabel").pack(anchor="w")
    ttk.Label(
        container,
        text="Copias versionadas de tus juegos de Roblox. Importa el .rbxl que exportaste desde Studio.",
        style="Muted.TLabel",
    ).pack(anchor="w", pady=(2, 16))

    account_bar = ttk.Frame(container)
    account_bar.pack(fill="x", pady=(0, 12))
    account_var = tk.StringVar()
    ttk.Label(account_bar, textvariable=account_var).pack(side="left")

    def refresh_account() -> None:
        if session:
            account_var.set(f"Roblox: @{session.username} · ID {session.roblox_user_id}")
        else:
            account_var.set("Sin sesión de Roblox: inicia sesión para importar, descargar por enlace o compartir.")

    def require_login() -> bool:
        if session:
            return True
        messagebox.showinfo(
            "Moon Backup",
            "Inicia sesión con Roblox primero. Así el tratado jurado va ligado a tu cuenta y un baneado no puede unirse con otra identidad inventada.",
        )
        return False

    def do_login() -> None:
        nonlocal session
        client_id = load_client_id()
        if not client_id:
            dialog = tk.Toplevel(root)
            dialog.title("Configurar login de Roblox")
            dialog.geometry("560x360")
            dialog.configure(bg=BG)
            dialog.transient(root)
            dialog.grab_set()
            frame = ttk.Frame(dialog, padding=20)
            frame.pack(fill="both", expand=True)
            ttk.Label(frame, text="Falta registrar la app OAuth", font=("Segoe UI", 15, "bold")).pack(anchor="w")
            ttk.Label(
                frame,
                text=(
                    "El dueño debe crear la app en Roblox Creator Dashboard > Credentials > OAuth 2.0 Apps, "
                    "con scopes openid + profile y redirect http://localhost:8765/oauth/callback. "
                    "Pega aquí solo el Client ID público, nunca el secret ni tu contraseña."
                ),
                style="Muted.TLabel",
                wraplength=500,
            ).pack(anchor="w", pady=(6, 14))
            client_var = tk.StringVar()
            ttk.Entry(frame, textvariable=client_var).pack(fill="x", pady=(0, 14))

            def save_client() -> None:
                if not client_var.get().strip():
                    return
                save_local_client_id(client_var.get())
                dialog.destroy()
                do_login()

            ttk.Button(frame, text="Guardar Client ID y entrar", style="Accent.TButton", command=save_client).pack(anchor="e")
            return
        status_var.set("Abriendo login oficial de Roblox en tu navegador…")
        root.update_idletasks()
        try:
            new_session = login_with_browser(client_id)
        except BackupError as exc:
            messagebox.showerror("Moon Backup", str(exc))
            refresh_account()
            return
        ban = find_ban(
            load_banlist(),
            roblox_username=new_session.username,
            roblox_user_id=new_session.roblox_user_id,
        )
        if ban:
            clear_session()
            session = None
            refresh_account()
            messagebox.showerror(
                "Moon Backup",
                f"Permaban: la cuenta @{new_session.username} no puede unirse a Moon Backup. Motivo: {ban.get('reason', 'tratado jurado falso')}",
            )
            return
        session = new_session
        refresh_account()
        status_var.set(f"Sesión iniciada como @{session.username} ✅")

    def do_logout() -> None:
        nonlocal session
        clear_session()
        session = None
        refresh_account()
        status_var.set("Sesión de Roblox cerrada.")

    ttk.Button(account_bar, text="Iniciar sesión con Roblox", style="Accent.TButton", command=do_login).pack(side="right", padx=(8, 0))
    ttk.Button(account_bar, text="Cerrar sesión", command=do_logout).pack(side="right")
    refresh_account()

    top = ttk.Frame(container)
    top.pack(fill="x", pady=(0, 12))

    search_var = tk.StringVar()
    search = ttk.Entry(top, textvariable=search_var, width=34)
    search.pack(side="left", fill="x", expand=True)
    search.insert(0, "")

    vault_label = ttk.Label(container, text="", style="Muted.TLabel")
    vault_label.pack(anchor="w", pady=(0, 8))

    columns = ("game", "version", "date", "size", "type", "note")
    tree = ttk.Treeview(container, columns=columns, show="headings", selectmode="browse")
    headings = {
        "game": ("Juego", 250),
        "version": ("Versión", 80),
        "date": ("Fecha", 170),
        "size": ("Tamaño", 100),
        "type": ("Tipo", 80),
        "note": ("Nota", 230),
    }
    for key, (label, width) in headings.items():
        tree.heading(key, text=label)
        tree.column(key, width=width, anchor="w")
    tree.pack(fill="both", expand=True)

    status_var = tk.StringVar(value="Listo.")
    ttk.Label(container, textvariable=status_var, style="Muted.TLabel").pack(
        anchor="w", pady=(10, 0)
    )

    def selected_record() -> BackupRecord | None:
        selection = tree.selection()
        if not selection:
            messagebox.showinfo("Moon Backup", "Elige primero un backup de la lista.")
            return None
        return records_by_id.get(selection[0])

    def refresh() -> None:
        nonlocal records_by_id
        query = search_var.get().strip().lower()
        records = vault.list_backups()
        records_by_id = {record.id: record for record in records}
        for item in tree.get_children():
            tree.delete(item)
        shown = 0
        for record in records:
            haystack = f"{record.game_name} {record.note} v{record.version}".lower()
            if query and query not in haystack:
                continue
            date = record.created_at.replace("T", " ")[:16]
            tree.insert(
                "",
                "end",
                iid=record.id,
                values=(
                    record.game_name,
                    f"v{record.version}",
                    date,
                    human_size(record.size_bytes),
                    record.extension,
                    record.note,
                ),
            )
            shown += 1
        vault_label.configure(text=f"Biblioteca: {vault.root}")
        status_var.set(f"{shown} backup(s) en la lista · {len(records)} en total.")

    def import_backup() -> None:
        if not require_login():
            return
        filename = filedialog.askopenfilename(
            title="Elige tu juego exportado desde Roblox Studio",
            filetypes=[
                ("Juegos y modelos de Roblox", "*.rbxl *.rbxlx *.rbxm *.rbxmx"),
                ("Todos los archivos", "*.*"),
            ],
        )
        if not filename:
            return
        source = Path(filename)

        dialog = tk.Toplevel(root)
        dialog.title("Guardar backup")
        dialog.geometry("560x620")
        dialog.configure(bg=BG)
        dialog.transient(root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Guardar backup", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(frame, text=source.name, style="Muted.TLabel").pack(anchor="w", pady=(2, 16))

        ttk.Label(frame, text="Nombre del juego").pack(anchor="w")
        name_var = tk.StringVar(value=source.stem)
        ttk.Entry(frame, textvariable=name_var).pack(fill="x", pady=(4, 12))

        ttk.Label(frame, text="Nota (opcional)").pack(anchor="w")
        note_var = tk.StringVar()
        ttk.Entry(frame, textvariable=note_var).pack(fill="x", pady=(4, 14))

        ttk.Label(frame, text="Tu usuario de Roblox").pack(anchor="w")
        username_var = tk.StringVar(value=session.username if session else "")
        ttk.Entry(frame, textvariable=username_var).pack(fill="x", pady=(4, 12))

        ttk.Label(frame, text="Base legal").pack(anchor="w")
        basis_var = tk.StringVar(value="own")
        basis_box = ttk.Combobox(
            frame,
            textvariable=basis_var,
            state="readonly",
            values=("own", "permission", "uncopylocked"),
        )
        basis_box.pack(fill="x", pady=(4, 4))
        ttk.Label(
            frame,
            text="own = mi juego · permission = permiso escrito · uncopylocked = el creador permite copiarlo",
            style="Muted.TLabel",
            wraplength=500,
        ).pack(anchor="w", pady=(0, 12))

        ttk.Label(frame, text="Fuente del permiso / enlace uncopylocked").pack(anchor="w")
        source_var = tk.StringVar()
        ttk.Entry(frame, textvariable=source_var).pack(fill="x", pady=(4, 14))

        ttk.Label(frame, text="Tratado jurado", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(frame, text=TREATY_TEXT, style="Muted.TLabel", wraplength=500).pack(
            anchor="w", pady=(4, 10)
        )

        confirm_var = tk.BooleanVar(value=False)
        check = tk.Checkbutton(
            frame,
            text="Juro que lo anterior es verdad.",
            variable=confirm_var,
            bg=BG,
            fg=TEXT,
            activebackground=BG,
            activeforeground=TEXT,
            selectcolor=PANEL,
            wraplength=450,
            justify="left",
        )
        check.pack(anchor="w", pady=(0, 18))

        def save() -> None:
            try:
                username = session.username if session else username_var.get().strip().lstrip("@")
                record, existed = vault.add_backup(
                    source,
                    game_name=name_var.get(),
                    note=note_var.get(),
                    sworn=confirm_var.get(),
                    roblox_username=username,
                    roblox_user_id=session.roblox_user_id if session else lookup_roblox_user_id(username),
                    basis=basis_var.get(),
                    permission_source=source_var.get(),
                )
            except (BackupError, OSError) as exc:
                messagebox.showerror("Moon Backup", str(exc), parent=dialog)
                return
            dialog.destroy()
            refresh()
            if tree.exists(record.id):
                tree.selection_set(record.id)
                tree.focus(record.id)
            if existed:
                status_var.set("Esa copia exacta ya estaba guardada; no se ha duplicado.")
            else:
                status_var.set(f"Guardado {record.game_name} v{record.version} y verificado.")

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Cancelar", command=dialog.destroy).pack(side="left")
        ttk.Button(buttons, text="Guardar backup", style="Accent.TButton", command=save).pack(
            side="right"
        )

    def import_from_link() -> None:
        if not require_login():
            return
        dialog = tk.Toplevel(root)
        dialog.title("Importar por enlace de Roblox")
        dialog.geometry("580x640")
        dialog.configure(bg=BG)
        dialog.transient(root)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Importar por enlace", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text="Pega el enlace de tu juego o de uno con permiso/uncopylocked. Solo se descarga si Roblox lo marca copiable.",
            style="Muted.TLabel",
            wraplength=520,
        ).pack(anchor="w", pady=(2, 14))

        ttk.Label(frame, text="Enlace del juego de Roblox").pack(anchor="w")
        link_var = tk.StringVar()
        ttk.Entry(frame, textvariable=link_var).pack(fill="x", pady=(4, 8))
        info_var = tk.StringVar(value="Pulsa Comprobar para ver nombre, creador y si es copiable.")
        ttk.Label(frame, textvariable=info_var, style="Muted.TLabel", wraplength=520).pack(anchor="w", pady=(0, 8))
        state = {"info": None}

        def check_link() -> None:
            try:
                info = fetch_game_info(parse_place_id(link_var.get()))
            except BackupError as exc:
                messagebox.showerror("Moon Backup", str(exc), parent=dialog)
                return
            state["info"] = info
            estado = "copiable ✅" if info.copying_allowed else "copylocked ⛔"
            info_var.set(f"{info.name} · creador: {info.creator_name} · {estado}")

        ttk.Button(frame, text="Comprobar enlace", command=check_link).pack(anchor="w", pady=(0, 14))

        ttk.Label(frame, text="Tu usuario de Roblox").pack(anchor="w")
        username_var = tk.StringVar(value=session.username if session else "")
        ttk.Entry(frame, textvariable=username_var).pack(fill="x", pady=(4, 12))
        ttk.Label(frame, text="Base legal").pack(anchor="w")
        basis_var = tk.StringVar(value="uncopylocked")
        ttk.Combobox(frame, textvariable=basis_var, state="readonly", values=("own", "permission", "uncopylocked")).pack(fill="x", pady=(4, 12))
        ttk.Label(frame, text="Nota (opcional)").pack(anchor="w")
        note_var = tk.StringVar()
        ttk.Entry(frame, textvariable=note_var).pack(fill="x", pady=(4, 14))
        ttk.Label(frame, text="Tratado jurado", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(frame, text=TREATY_TEXT, style="Muted.TLabel", wraplength=520).pack(anchor="w", pady=(4, 10))
        confirm_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            frame,
            text="Juro que lo anterior es verdad.",
            variable=confirm_var,
            bg=BG,
            fg=TEXT,
            activebackground=BG,
            activeforeground=TEXT,
            selectcolor=PANEL,
        ).pack(anchor="w", pady=(0, 18))

        def save_link() -> None:
            import tempfile

            try:
                info = state["info"] or fetch_game_info(parse_place_id(link_var.get()))
                username = session.username if session else username_var.get().strip().lstrip("@")
                with tempfile.TemporaryDirectory() as tmp:
                    downloaded = download_place_file(info, Path(tmp) / f"{info.place_id}.rbxl")
                    record, existed = vault.add_backup(
                        downloaded,
                        game_name=info.name,
                        note=note_var.get() or f"Importado por enlace: {info.url}",
                        sworn=confirm_var.get(),
                        roblox_username=username,
                        roblox_user_id=session.roblox_user_id if session else lookup_roblox_user_id(username),
                        basis=basis_var.get(),
                        permission_source=info.url,
                    )
            except (BackupError, OSError) as exc:
                messagebox.showerror("Moon Backup", str(exc), parent=dialog)
                return
            dialog.destroy()
            refresh()
            if tree.exists(record.id):
                tree.selection_set(record.id)
                tree.focus(record.id)
            status_var.set(
                "Esa copia exacta ya estaba guardada." if existed else f"Descargado y guardado {record.game_name} v{record.version} ✅"
            )

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Cancelar", command=dialog.destroy).pack(side="left")
        ttk.Button(buttons, text="Jurar y descargar", style="Accent.TButton", command=save_link).pack(side="right")


    def verify_selected() -> None:
        record = selected_record()
        if not record:
            return
        try:
            ok = vault.verify(record.id)
        except (BackupError, OSError) as exc:
            messagebox.showerror("Moon Backup", str(exc))
            return
        if ok:
            status_var.set(f"{record.game_name} v{record.version}: copia íntegra ✅")
            messagebox.showinfo("Moon Backup", "La copia está completa y coincide con su hash.")
        else:
            status_var.set(f"{record.game_name} v{record.version}: copia dañada ⚠️")
            messagebox.showwarning("Moon Backup", "La copia está dañada o incompleta.")

    def export_selected(as_zip: bool) -> None:
        if as_zip and not require_login():
            return
        record = selected_record()
        if not record:
            return
        folder = filedialog.askdirectory(title="¿Dónde quieres restaurar/exportar?")
        if not folder:
            return
        try:
            target = vault.export_backup(record.id, folder, as_zip=as_zip)
        except (BackupError, OSError) as exc:
            messagebox.showerror("Moon Backup", str(exc))
            return
        status_var.set(f"Exportado: {target}")
        messagebox.showinfo("Moon Backup", f"Listo:\n{target}")

    def delete_selected() -> None:
        record = selected_record()
        if not record:
            return
        answer = messagebox.askyesno(
            "Borrar backup",
            f"¿Borrar {record.game_name} v{record.version} de esta biblioteca?\n"
            "No se toca tu juego en Roblox.",
        )
        if not answer:
            return
        try:
            vault.delete_backup(record.id)
        except (BackupError, OSError) as exc:
            messagebox.showerror("Moon Backup", str(exc))
            return
        refresh()
        status_var.set("Backup borrado de la biblioteca.")

    def report_selected() -> None:
        if not require_login():
            return
        record = selected_record()
        if not record:
            return
        dialog = tk.Toplevel(root)
        dialog.title("Reportar tratado jurado")
        dialog.geometry("540x430")
        dialog.configure(bg=BG)
        dialog.transient(root)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Reportar tratado jurado", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        treaty = record.treaty or {}
        ttk.Label(
            frame,
            text=(
                f"{record.game_name} v{record.version}\n"
                f"Declarado por @{treaty.get('roblox_username', 'sin tratado')} · "
                f"base: {treaty.get('basis', 'sin tratado')}\n"
                f"Hash: {record.sha256[:16]}…"
            ),
            style="Muted.TLabel",
            wraplength=480,
        ).pack(anchor="w", pady=(4, 16))
        ttk.Label(frame, text="Tu usuario de Roblox (opcional)").pack(anchor="w")
        reporter_var = tk.StringVar(value=session.username if session else "")
        ttk.Entry(frame, textvariable=reporter_var).pack(fill="x", pady=(4, 12))
        ttk.Label(frame, text="Motivo y pruebas").pack(anchor="w")
        reason_text = tk.Text(frame, height=6, bg=PANEL, fg=TEXT, insertcolor=TEXT, borderwidth=0)
        reason_text.pack(fill="x", pady=(4, 16))

        def send_report() -> None:
            reason = reason_text.get("1.0", "end").strip()
            folder = filedialog.askdirectory(title="Guardar el reporte JSON", parent=dialog)
            if not folder:
                return
            try:
                target = vault.create_report(
                    record.id,
                    folder,
                    reporter_username=reporter_var.get(),
                    reason=reason,
                )
            except (BackupError, OSError) as exc:
                messagebox.showerror("Moon Backup", str(exc), parent=dialog)
                return
            import webbrowser

            webbrowser.open(report_issue_url(record, reason))
            dialog.destroy()
            status_var.set(f"Reporte guardado: {target}")
            messagebox.showinfo(
                "Moon Backup",
                "Reporte guardado y GitHub abierto para enviarlo con pruebas.\n"
                "Si se confirma la mentira, entrará en banlist.json por ID + hash.",
            )

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Cancelar", command=dialog.destroy).pack(side="left")
        ttk.Button(buttons, text="Guardar y reportar", style="Accent.TButton", command=send_report).pack(side="right")


    def change_vault() -> None:
        nonlocal vault
        folder = filedialog.askdirectory(title="Elige la carpeta de la biblioteca")
        if not folder:
            return
        vault = Vault(folder, ban_entries=load_banlist())
        save_vault_path(vault.root)
        refresh()

    actions = ttk.Frame(top)
    actions.pack(side="right", padx=(12, 0))
    ttk.Button(actions, text="Importar por enlace", style="Accent.TButton", command=import_from_link).pack(
        side="left", padx=(0, 8)
    )
    ttk.Button(actions, text="Importar archivo", command=import_backup).pack(side="left", padx=(0, 8))
    ttk.Button(actions, text="Verificar", command=verify_selected).pack(side="left", padx=(0, 8))
    ttk.Button(actions, text="Restaurar", command=lambda: export_selected(False)).pack(
        side="left", padx=(0, 8)
    )
    ttk.Button(actions, text="Exportar ZIP", command=lambda: export_selected(True)).pack(side="left")

    bottom = ttk.Frame(container)
    bottom.pack(fill="x", pady=(12, 0))
    ttk.Button(bottom, text="Abrir biblioteca", command=lambda: open_folder(vault.root)).pack(
        side="left", padx=(0, 8)
    )
    ttk.Button(bottom, text="Cambiar carpeta", command=change_vault).pack(side="left", padx=(0, 8))
    ttk.Button(bottom, text="Actualizar", command=refresh).pack(side="left")
    ttk.Button(bottom, text="Reportar", command=report_selected).pack(side="right", padx=(8, 0))
    ttk.Button(bottom, text="Borrar backup", command=delete_selected).pack(side="right")

    search_var.trace_add("write", lambda *_: refresh())
    tree.bind("<Double-1>", lambda _event: verify_selected())
    refresh()
    root.mainloop()
    return 0
