# ADR-0003: JOBRADAR no descarga páginas de portales

- Estado: aceptada como supuesto, revisable. Fecha: 2026-12-27
- Contexto: el encargo excluye el scraping que incumpla condiciones.
- Decisión: el enlace se guarda, pero el texto lo pega el usuario. Los conectores usarán solo API documentadas.
- Consecuencias: un paso manual por oferta. Se evita además que el servidor haga peticiones a direcciones elegidas por terceros (SSRF).
