# ADR-0002: La nota la calcula un algoritmo, no la IA

- Estado: aceptada como supuesto, revisable. Fecha: 2026-12-27
- Contexto: la nota debe explicarse, repetirse y funcionar sin IA externa. Los equipos disponibles no tienen GPU dedicada.
- Opciones: A) nota por modelo de lenguaje. B) reglas y pesos.
- Decisión: B. En el futuro, la IA podrá proponer requisitos, que el usuario revisa.
- Consecuencias: una competencia fuera de `app/text.py` solo se reconoce si se escribe igual en la oferta y en el perfil. Los umbrales (75, 50) y los límites (74, 49) son iniciales y hay que calibrarlos con ofertas reales.
