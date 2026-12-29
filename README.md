# JOBRADAR

[![Pruebas](https://github.com/Marbi8891/jobradar/actions/workflows/ci.yml/badge.svg)](https://github.com/Marbi8891/jobradar/actions/workflows/ci.yml)

Asistente personal de búsqueda de empleo: guarda ofertas de cualquier portal, las compara con tu perfil, explica la nota y sigue cada candidatura.

**Usarla ahora:** <https://marbi8891.github.io/jobradar/>

![Portada de JOBRADAR con el análisis de una oferta de ejemplo](docs/img/portada.webp)

Hay dos versiones, con datos independientes:

| | Web (`docs/`) | Servidor (`app/` y `web/`) |
| --- | --- | --- |
| Instalación | Ninguna | Docker |
| Datos | En tu navegador (IndexedDB) | En tu PostgreSQL, con cuenta y contraseña |
| IA | No | Ollama u OpenAI, opcional |
| Puestos objetivo con búsquedas en portales | Sí | No |
| Tecnología | JavaScript sin frameworks | Python, FastAPI, SQLAlchemy |

La web no envía tus datos a ningún servidor. A cambio, solo existen en ese navegador: descarga una copia desde **Ajustes** de vez en cuando. Esa copia también sirve para pasar los datos a otro dispositivo.

## Arrancar la versión de servidor

Necesitas Docker Desktop en marcha. Desde la carpeta del proyecto, en PowerShell o en la terminal de macOS:

1. Crea los secretos (una sola vez):

   ```
   docker run --rm -v "${PWD}:/work" python:3.13-slim python /work/scripts/init_env.py
   ```

2. Arranca:

   ```
   docker compose up -d --build
   ```

3. Abre <http://localhost:8020> y crea tu cuenta. Es la única: después, el registro se cierra.

4. Completa tu **Perfil**, con los años de cada experiencia. Sin ellos no se puede comprobar la experiencia que pide una oferta.

Si el puerto 8020 está ocupado, cambia `JOBRADAR_PORT` en `.env`. Para ver los registros: `docker compose logs -f app`.

## Qué hace

- **Añadir ofertas** pegando el texto. Extrae por reglas ubicación, modalidad, contrato, jornada, salario y requisitos, para que los revises antes de guardar.
- **Compatibilidad de 0 a 100**, con el motivo de cada criterio.
- **Buscador en lenguaje natural** sobre tus ofertas guardadas: «ofertas híbridas de Python en Madrid».
- **Aviso de duplicados** por enlace o por parecido de empresa, puesto y ubicación.
- **Tablero** de diez estados, con notas e historial.
- **Panel** con contadores y gráficos.
- **CV, cartas, mensajes y respuestas** para cada oferta, con plantilla o con IA, versiones, comprobación con tu perfil y descarga en PDF, DOCX y TXT.
- **Exportación y borrado** de todos tus datos.

## Activar la IA

En **Ajustes, Inteligencia artificial**, elige proveedor y un modelo para cada tarea. La lista muestra los modelos que tienes disponibles.

**Ollama (local, nada sale de tu equipo).** Instálalo, descarga un modelo (`ollama pull qwen2.5:3b`) y déjalo en marcha. Si corre en un contenedor, publica su puerto 11434. Otra dirección se indica con `JOBRADAR_OLLAMA_URL` en `.env`.

**OpenAI (externo y de pago).** Añade `JOBRADAR_OPENAI_API_KEY=...` a `.env`, ejecuta `docker compose up -d` y marca la autorización en Ajustes. Se envían la oferta y tu perfil profesional, sin tu nombre, contacto ni adaptaciones del puesto. El detalle de tu experiencia sí se envía: se ocultan los correos y teléfonos españoles que contenga, pero no otros datos.

Límites que conviene conocer:

- La IA no pone la nota. Propone requisitos y redacta.
- Un requisito propuesto se descarta si no aparece literalmente en la oferta.
- En el CV, la IA solo escribe el resumen. El resto sale de tu perfil.
- La comprobación del texto detecta herramientas, idiomas, títulos y años conocidos que no constan en tu perfil. No detecta empresas, logros ni funciones inventadas: lee cada documento entero.
- Se atiende una petición de IA a la vez.

## Actualizar

1. Haz una copia de seguridad (más abajo).
2. Descomprime la versión nueva sobre la carpeta, conservando tu `.env`.
3. Ejecuta `docker compose up -d --build`. La base de datos se actualiza sola.

## Cómo se calcula la nota

1. Cada criterio vale de 0 a 1. Dentro de él, un requisito obligatorio pesa 1 y uno deseable 0,4.
2. Se hace la media con los pesos de **Ajustes** (suman 100).
3. Un criterio sin datos no cuenta y su peso se reparte. Si hay datos para menos del 50 % del peso, no se da nota.
4. Un requisito obligatorio que no consta limita la nota a 74. Uno excluyente que no se cumple del todo, a 49.
5. Desde 75, «Recomendada»; de 50 a 74, «Para revisar»; por debajo, «Encaje bajo».

La formación en curso cuenta la mitad. El código está en `app/scoring.py`.

## Qué no hace

- No busca ofertas en internet por sí solo. Los enlaces a LinkedIn, Indeed e InfoJobs abren su buscador en tu navegador.
- No envía alertas ni recordatorios.
- No guarda contactos ni archivos adjuntos.
- No envía candidaturas: descargas el documento y lo envías tú.

## Copias de seguridad

Guarda también `.env`: sin `JOBRADAR_ENCRYPTION_KEY`, las adaptaciones del puesto no se pueden descifrar.

```
docker compose exec db pg_dump -U jobradar -Fc -f /tmp/jobradar.dump jobradar
docker compose cp db:/tmp/jobradar.dump ./jobradar.dump
```

Restaurar (sustituye los datos actuales):

```
docker compose stop app
docker compose cp ./jobradar.dump db:/tmp/jobradar.dump
docker compose exec db pg_restore -U jobradar --clean --if-exists -d jobradar /tmp/jobradar.dump
docker compose start app
```

`docker compose down` conserva los datos. `docker compose down -v` los **borra**.

## Desarrollo

Python 3.12 o superior y un PostgreSQL con dos bases: una de trabajo y otra de pruebas, que se vacía en cada test. Créalas en UTF-8.

```
pip install -r requirements-dev.txt
playwright install chromium             # una vez; con JOBRADAR_BROWSER=chrome usa tu Chrome
pytest tests/unit                       # sin base de datos
pytest tests/web                        # la versión web, en un navegador real
JOBRADAR_TEST_DATABASE_URL=postgresql+psycopg://usuario:clave@localhost/jobradar_test pytest
ruff check . && ruff format --check . && mypy
```

| Archivo | Contenido |
| --- | --- |
| `app/text.py` | Vocabulario: sectores, competencias, municipios. Amplíalo aquí |
| `app/extract.py` | Lectura del texto de una oferta |
| `app/scoring.py` | Compatibilidad, funciones puras |
| `app/ai.py` | Proveedores de IA y lectura asistida |
| `app/compose.py`, `review.py`, `export.py` | Redacción, comprobación y exportación |
| `app/nlsearch.py` | Consulta en español a filtros |
| `app/jobs.py`, `account.py`, `auth.py`, `dashboard.py` | API |
| `web/` | Interfaz del servidor, sin compilación |
| `docs/` | Versión web completa, la que publica GitHub Pages |
| `docs/js/core.js`, `engine.js` | La misma lógica portada a JavaScript. Si cambias una regla en Python, cámbiala también aquí: `tests/web/test_parity.py` falla si no coinciden |
| `adr/` | Decisiones de arquitectura |

La especificación OpenAPI está en `/api/openapi.json`. Se importa en Postman o Bruno.

Tras cambiar un modelo: `alembic revision --autogenerate -m "descripción"`.

Para probar la versión web en local: `python -m http.server -d docs 8000` y abre <http://localhost:8000>.

## Producción del servidor

Pon delante un proxy con HTTPS y define en `.env` `JOBRADAR_COOKIE_SECURE=true` y `JOBRADAR_ALLOWED_HOSTS=tu-dominio,localhost`. El límite de intentos de acceso cuenta por IP de conexión: detrás de un proxy, todos comparten el mismo contador. Ajústalo antes de exponerlo a internet.

## Licencia

MIT. Consulta [LICENSE](LICENSE).

## Licencias de terceros

- Tipografía Atkinson Hyperlegible Next, SIL Open Font License (`web/fonts/LICENSE.txt`). `app/fonts` y `docs/fonts` contienen la misma tipografía convertida a TTF para los PDF.
- jsPDF 2.5.2 y JSZip 3.10.1, licencia MIT (`docs/vendor`).
