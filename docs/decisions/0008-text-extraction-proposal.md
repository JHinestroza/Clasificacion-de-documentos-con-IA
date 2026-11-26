# ADR 0008 — Extracción de la capa de texto existente

> 2026-11-26: propuesta sustituida sin implementar por la [entrega consolidada](0009-procesamiento-ia-api-proposal.md).

- Estado: **propuesto; pendiente de aprobación**.
- Fecha: 2026-11-19.
- Feature: [F005A](../features/F005A-extraccion-texto-proposal.md).

## Contexto

El proveedor entregará PDF con OCR. F004B valida estructura con pypdf 7.1.0,
en un hijo limitado; no extrae texto. Docker y worker Linux están diferidos.

## Decisión propuesta

Reutilizar pypdf 7.1.0 mediante un adaptador separado del caso de uso. Probar
texto por página y recuperación en Windows con PDF sintéticos, sin consumir
la cola operativa. Sin actualizar dependencias ni crear un consumidor alternativo.

Guardar TXT por página y manifiesto técnico versionado en archivos privados.
Publicar manifiesto al final; verificar hashes/configuración antes de reutilizar.
Preservar generaciones incompletas. Límites/política de vacíos en el alcance.

F005A no necesita migración ni nuevos permisos. F005B concretará coordinación
SQL/RabbitMQ y acciones sobre fallidos. El despliegue completo sigue al final.

## Alternativas y consecuencias

- Reutilizar pypdf evita otra dependencia. No garantiza orden visual, tablas
  ni calidad del OCR; tampoco reconoce texto de imágenes.
- Otro motor se evaluará si ejemplos representativos demuestran una limitación.
- Esperar a Docker mantiene F005 unificada, pero aplaza probar el núcleo.
- Limitar recursos no convierte al parser en sandbox completo.
- Un artefacto de texto no es metadata final ni estado `success`.
- Pruebas locales no acreditan un worker Linux ni sus confirmaciones RabbitMQ.

## Fuentes primarias consultadas el 2026-11-19

- [pypdf: extracción de texto](https://pypdf.readthedocs.io/en/stable/user/extract-text.html):
  API por página, dificultades de estructura/orden y ausencia de reconocimiento OCR.
- [Celery: plataformas](https://docs.celeryq.dev/en/stable/getting-started/introduction.html#what-do-i-need):
  Windows no está soportado oficialmente.

Las fuentes describen capacidades/límites. La selección y división de entregas
son recomendaciones locales pendientes de aprobación, no decisiones ya aceptadas.
