## Moon Backup Roblox v1.2.0

- **Importar por enlace**: pega el enlace de tu juego o de uno con permiso/uncopylocked. La app comprueba nombre, creador y si Roblox lo marca copiable; solo descarga si `copyingAllowed` es verdadero. Un juego copylocked no se descarga ni se fuerza.
- **Login oficial con Roblox** (OAuth 2.0 + PKCE, sin contraseña ni cookie en la app): el tratado jurado va ligado a tu ID real y una cuenta baneada no puede unirse.
- Tratado jurado, reporte y permaban por ID de Roblox + hash, nunca por IP.
- Descargas para Windows, macOS Intel, macOS Apple Silicon y Linux.

Para activar el login público falta registrar la app OAuth en Roblox Creator Dashboard y poner su Client ID público en `oauth_config.json`; Roblox exige revisión para pasar de modo privado a público.
