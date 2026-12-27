# ADR-0001: Monolito FastAPI con PostgreSQL, sin Redis

- Estado: aceptada como supuesto, revisable. Fecha: 2026-12-27
- Contexto: aplicación personal, un usuario. El encargo pide Redis «cuando sea necesario».
- Opciones: A) API, PostgreSQL y Redis. B) API y PostgreSQL.
- Decisión: B. No hay tareas en segundo plano en el MVP.
- Razón: PostgreSQL ya cubre la búsqueda en español y la similitud (`pg_trgm`).
- Consecuencias: en la fase de conectores se añade un worker con cola en una tabla. Redis solo entrará si una medición lo justifica. El límite de intentos vive en memoria y exige un único proceso.
