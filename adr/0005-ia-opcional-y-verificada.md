# ADR-0005: IA opcional, intercambiable y verificada

- Estado: aceptada como supuesto, revisable. Fecha: 2026-12-27
- Contexto: el encargo pide OpenAI y Ollama, funcionar sin IA y no inventar nada. Los modelos que caben en los equipos disponibles son pequeños y poco fiables redactando.
- Opciones: A) el modelo redacta el documento entero. B) plantillas con datos del perfil y el modelo solo en tramos acotados, con comprobación por reglas.
- Decisión: B. Proveedor y modelo por tarea se eligen en Ajustes. Se llama a las API por HTTP, sin SDK.
- Seguridad: el texto de la oferta se trata como dato; el modelo no tiene herramientas. El nombre, el contacto y las adaptaciones no se envían. OpenAI exige autorización expresa, que queda en la auditoría.
- Consecuencias: la comprobación solo cubre el vocabulario conocido, así que la lectura humana sigue siendo obligatoria. La generación es síncrona y de una en una; con el worker pasará a segundo plano.
