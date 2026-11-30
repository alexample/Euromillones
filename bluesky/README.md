# Bot de Bluesky: números aleatorios

Publica en Bluesky números al azar (azar criptográfico del sistema: `secrets.SystemRandom`).
Corre gratis en GitHub Actions o en cualquier servidor con Python 3.9+, sin instalar nada.

## Puesta en marcha (GitHub Actions)
1. En Bluesky: **Ajustes → Privacidad y seguridad → Contraseñas de aplicación → Añadir**. Copia la contraseña (xxxx-xxxx-xxxx-xxxx).
2. En GitHub: repositorio → **Settings → Secrets and variables → Actions → New repository secret**:
   - `BSKY_HANDLE` → tu usuario, p. ej. `minombre.bsky.social`
   - `BSKY_APP_PASSWORD` → la contraseña de aplicación
3. Pestaña **Actions → Bluesky azar → Run workflow** para probar (marca «Solo probar» si no quieres publicar aún).

Publica solo cada día a las 09:03 (hora de Madrid en invierno). La hora está en `.github/workflows/bluesky-azar.yml` (cron en UTC).

## Qué publica — `config.json`
- `tipo`: `euromillones`, `primitiva`, `bonoloto`, `gordo`, `navidad`, `nino`, `quiniela`, `dado`, `moneda`, `rango` o `rotar`.
- `rotacion`: lista que usa `rotar` (al azar, o en orden por hora si `rotar_en_orden` es `true`).
- `rango`: para `tipo: rango` → `min`, `max`, `cantidad`, `sin_repetir`.
- `cabecera`, `pie`, `con_fecha`, `hashtags` (true/false o lista de etiquetas extra), `zona`, `idioma`.

## En un servidor propio
```bash
export BSKY_HANDLE=minombre.bsky.social BSKY_APP_PASSWORD=xxxx-xxxx-xxxx-xxxx
python3 azar_bsky.py --prueba            # ver el texto sin publicar
python3 azar_bsky.py --cada 60           # publicar cada hora sin parar
```
