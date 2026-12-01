# Bot de Bluesky: números aleatorios

Publica en Bluesky números al azar (azar criptográfico del sistema: `secrets.SystemRandom`).
Corre gratis en GitHub Actions o en cualquier servidor con Python 3.9+, sin instalar nada.

## Puesta en marcha (GitHub Actions)
1. En Bluesky: **Ajustes → Privacidad y seguridad → Contraseñas de aplicación → Añadir**. Copia la contraseña (xxxx-xxxx-xxxx-xxxx).
2. En GitHub: repositorio → **Settings → Secrets and variables → Actions → New repository secret**:
   - `BSKY_HANDLE` → tu usuario, p. ej. `minombre.bsky.social`
   - `BSKY_APP_PASSWORD` → la contraseña de aplicación
3. Pestaña **Actions → Bluesky azar → Run workflow** para probar (marca «Solo probar» si no quieres publicar aún).

Publica solo cada día a las 19:00 (hora de Madrid). La hora está en `.github/workflows/bluesky-azar.yml` (cron en UTC).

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

# Sorteo virtual de la Lotería de Navidad (`navidad_bsky.py`)
Cada domingo a las 8:00 (hora de Madrid) abre un hilo en Bluesky y retransmite a la hora real un sorteo simulado:
apertura del salón, mesa, examen y carga de bolas, señal del presidente, cada premio mayor con su **décimo editado**
(número, serie, fracción, banda del premio y marca «SIMULACIÓN»), cierre de cada tabla con relevo de niños,
fin del sorteo y resumen. La lista completa (con la pedrea) se guarda en `bluesky/sorteos/AAAA-MM-DD.md`.
Avisa si un número premiado ya salió en otro sorteo virtual o en un Navidad/Niño real.

Pruebas: Actions → «Sorteo virtual de Navidad (Bluesky)» → Run workflow con `ya = 15` (todo el acto en 15 minutos)
o marcando «Solo probar».

# Última matrícula (`matricula_bsky.py`)
Cada día sobre las 18:00 (si no hay sorteo virtual en marcha) publica la última matrícula asignada por la DGT,
tomada de matricula-smv.com (microdatos oficiales), con una imagen de la placa y cuántas matrículas ha avanzado
desde el aviso anterior. Guarda el último dato en `bluesky/matricula.json`.

# Lugar al azar (`lugar_bsky.py`)
Cada hora (salvo mientras se retransmite el sorteo virtual) publica un núcleo de población de España al azar
con un enlace que abre Google Street View en la panorámica más cercana, mirando en una dirección al azar.

# Quiniela al azar (`quiniela_bsky.py`)
Cada viernes a las 17:00 publica dos columnas al azar y el pleno al 15 de la próxima jornada, dibujadas a lápiz
en el boleto de 1984 de la app Quinielas (misma plantilla `Boleto80.kt`, renderizada con `boleto/Render.kt`).
Si la próxima jornada aún no está publicada, ese día no publica.

# Canción del día (`cancion_bsky.py`)
Cada día a las 21:00 publica un número 1 en España (1980-2026, listas de Wikipedia → `numeros1.json`, se rehace con
el flujo «Datos numeros 1») con su vídeo de YouTube y miniatura. No repite hasta agotar la lista.

# Archivo de RTVE (`rtve_bsky.py`)
Cada día a las 16:00 publica un capítulo al azar de los ~500 programas, series y documentales del Archivo de RTVE Play
(catálogo en `rtve_archivo.json`, se rehace con el flujo «Datos archivo RTVE»), con miniatura y enlace. No repite.

# Wikipedia al azar (`wiki_bsky.py`)
Cada día a las 14:00 publica un artículo al azar de la Wikipedia en español (sin desambiguaciones ni esbozos,
mejor con imagen), con su resumen y la tarjeta del artículo. Etiqueta #RandomWiki.

# Netflix al azar (`netflix_bsky.py`)
Una vez al día (hora al azar) publica una serie de Netflix elegida al azar entre ~2.150 (Wikidata, `netflix.json`)
con su sinopsis de la Wikipedia en español y enlace a Netflix. Etiqueta #RandomNetflix. No repite.
