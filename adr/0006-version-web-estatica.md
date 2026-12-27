# ADR-0006: Versión web estática en GitHub Pages

- Estado: aceptada. Fecha: 2026-12-28
- Contexto: se quiere usar JOBRADAR desde una dirección web y no hay servidor contratado. GitHub Pages solo sirve archivos.
- Opciones: A) contratar un servidor para FastAPI. B) portar la lógica a JavaScript y guardar en el navegador.
- Decisión: B. Los datos van a IndexedDB; se exportan e importan en JSON.
- Consecuencias: sin coste y sin datos personales en servidores. No hay sincronización entre dispositivos ni IA, porque una clave en una página pública quedaría expuesta. La lógica existe en dos lenguajes y hay que mantenerlas iguales.
