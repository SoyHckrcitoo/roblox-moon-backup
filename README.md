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

### Por enlace

1. Inicia sesión con Roblox en la app.
2. Pulsa **Importar por enlace** y pega el enlace de tu juego o de uno con permiso/uncopylocked.
3. Pulsa **Comprobar enlace**: verás nombre, creador y si Roblox lo marca copiable.
4. Acepta el tratado jurado y descarga. Si está **copylocked**, la app no lo descarga ni lo fuerza: el creador debe exportar el `.rbxl`, pasártelo o ponerlo uncopylocked.

### Por archivo

1. En Roblox Studio abre tu juego.
2. Exporta una copia local con **File → Save to File As…** y guárdala como `.rbxl`.
   - Para un modelo: clic derecho sobre el modelo → **Save to File…** (`.rbxm`).
3. Abre Moon Backup.
4. Pulsa **Importar backup**, elige el archivo, pon nombre/nota, tu usuario de Roblox y la base legal: tu juego, permiso escrito o uncopylocked. Acepta el **tratado jurado**: si mientes, permaban por tu ID de Roblox y el hash del juego.
5. Cada cambio nuevo se guarda como `v1`, `v2`, `v3`… Si importas exactamente el mismo archivo otra vez, no lo duplica.
6. Para recuperar una versión, selecciónala y pulsa **Restaurar**. Después abre ese `.rbxl` en Studio.

También puedes:

- verificar que una copia no está dañada con SHA-256;
- exportar un ZIP con el juego y su manifiesto;
- buscar por nombre o nota;
- cambiar la carpeta de la biblioteca;
- borrar una copia local sin tocar tu juego en Roblox;
- reportar un tratado jurado falso con el botón **Reportar** (genera el reporte y abre GitHub para enviar pruebas).

## Login con Roblox

La app usa OAuth 2.0 oficial con PKCE: se abre Roblox en tu navegador y nunca escribes tu contraseña en Moon Backup ni se usa tu cookie. La sesión queda ligada a tu ID de Roblox; si esa cuenta está en `banlist.json`, no puede unirse ni importar/compartir.

Para activar el login público, el dueño debe registrar la app en **Roblox Creator Dashboard > Credentials > OAuth 2.0 Apps** con scopes `openid` + `profile` y redirect `http://localhost:8765/oauth/callback`, y poner el **Client ID público** en `oauth_config.json` (nunca el client secret). Roblox deja las apps nuevas en modo privado con límite de usuarios hasta que pasan revisión para modo público.

## Tratado jurado y permaban

Cada backup nuevo guarda en `manifest.json` y `treaty.json` tu usuario/ID de Roblox, la base legal, la fuente del permiso si aplica, la fecha, el hash SHA-256 del juego y el texto jurado. El ZIP exportado incluye el tratado.

La lista pública [`banlist.json`](banlist.json) se consulta al abrir la app. Si se prueba que alguien mintió, entra ahí por **ID de Roblox y/o hash del juego** —nunca por IP— y la app bloquea guardar/exportar paquetes de esa persona o ese juego. Como es una app local y de código abierto, el permaban protege las funciones compartidas; no puede impedir que alguien modifique su copia local.

Por defecto la biblioteca vive en `Documentos/Moon Backup Roblox`.

## Uso desde terminal

Requiere Python 3.11 o superior:

```bash
python -m moon_backup add "MiJuego.rbxl" --name "Mi Juego" --note "antes del boss" --roblox-user SoyHckrcitoo --basis own --swear
python -m moon_backup list
python -m moon_backup verify
python -m moon_backup export ID_DEL_BACKUP ./restaurado
python -m moon_backup export ID_DEL_BACKUP ./restaurado --zip
python -m moon_backup report ID_DEL_BACKUP ./reportes --reporter TuUsuario --reason "pruebas"
python -m moon_backup login --client-id TU_CLIENT_ID_PUBLICO
python -m moon_backup add-link "https://www.roblox.com/games/1818/Crossroads" --roblox-user TuUsuario --basis uncopylocked --swear
```

## Desarrollo

```bash
python -m unittest discover -s tests -v
python app.py
```

GitHub Actions compila y prueba la app en Windows, macOS Intel, macOS Apple Silicon y Linux.

## Privacidad

Todo es local. La app no pide tu contraseña de Roblox, no entra en tu cuenta y no sube tus juegos a ningún servidor.
