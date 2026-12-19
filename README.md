# Moon Backup — Roblox

App de **SoyHckrcitoo** para guardar copias versionadas de **tus propios juegos de Roblox** en Windows, macOS y Linux.

No descarga ni copia juegos de otras personas. Trabaja con el archivo que tú exportas desde Roblox Studio.

## Descargar

Entra en [Releases](https://github.com/SoyHckrcitoo/roblox-moon-backup/releases) y elige:

- **Windows:** `MoonBackup-Roblox-Windows.exe`
- **Mac Intel:** `MoonBackup-Roblox-macOS-Intel.zip`
- **Mac Apple Silicon:** `MoonBackup-Roblox-macOS-AppleSilicon.zip`
- **Linux:** `MoonBackup-Roblox-Linux.tar.gz`

La app no está firmada con certificado de pago. Windows puede mostrar SmartScreen y macOS puede pedir clic derecho → **Abrir** la primera vez.

## Cómo se usa

1. En Roblox Studio abre tu juego.
2. Exporta una copia local con **File → Save to File As…** y guárdala como `.rbxl`.
   - Para un modelo: clic derecho sobre el modelo → **Save to File…** (`.rbxm`).
3. Abre Moon Backup.
4. Pulsa **Importar backup**, elige el archivo, pon nombre/nota y confirma que es tu juego o que tienes permiso.
5. Cada cambio nuevo se guarda como `v1`, `v2`, `v3`… Si importas exactamente el mismo archivo otra vez, no lo duplica.
6. Para recuperar una versión, selecciónala y pulsa **Restaurar**. Después abre ese `.rbxl` en Studio.

También puedes:

- verificar que una copia no está dañada con SHA-256;
- exportar un ZIP con el juego y su manifiesto;
- buscar por nombre o nota;
- cambiar la carpeta de la biblioteca;
- borrar una copia local sin tocar tu juego en Roblox.

Por defecto la biblioteca vive en `Documentos/Moon Backup Roblox`.

## Uso desde terminal

Requiere Python 3.11 o superior:

```bash
python -m moon_backup add "MiJuego.rbxl" --name "Mi Juego" --note "antes del boss" --confirm-own
python -m moon_backup list
python -m moon_backup verify
python -m moon_backup export ID_DEL_BACKUP ./restaurado
python -m moon_backup export ID_DEL_BACKUP ./restaurado --zip
```

## Desarrollo

```bash
python -m unittest discover -s tests -v
python app.py
```

GitHub Actions compila y prueba la app en Windows, macOS Intel, macOS Apple Silicon y Linux.

## Privacidad

Todo es local. La app no pide tu contraseña de Roblox, no entra en tu cuenta y no sube tus juegos a ningún servidor.
