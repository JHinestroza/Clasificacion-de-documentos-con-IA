# F005A — Motor de extracción de texto recuperable

> 2026-11-26: propuesta sustituida sin implementar por la [entrega consolidada](F005-procesamiento-ia-proposal.md).

- Estado: **propuesta pendiente de aprobación; sin implementación**.
- Fecha: 2026-11-19.
- Rama: `feature/extraccion-texto`, desde `develop` (`07d9204`).
- Antecedente: F004B verificada. [ADR 0008 propuesto](../decisions/0008-text-extraction-proposal.md).

## Problema y resultado

El proveedor entregará PDF con OCR. Necesitamos extraer su capa de texto por
página y recuperar interrupciones sin publicar artefactos incompletos.
Actualmente F004B registra documentos y publica trabajos; no extrae texto.

Se propone dividir F005 en F005A (motor y demostración sintética) y F005B
(integración con trabajos persistidos, fallidos, reencolado y adaptador Celery).
La ejecución del worker Linux y el flujo automático completo siguen en la
feature final de Docker. F005A permite probar el motor en Windows sin consumir
la cola operativa ni implantar otro consumidor.

## Alternativas

| Alternativa | Coste y resultado | Recomendación |
| --- | --- | --- |
| A. Reutilizar pypdf 7.1.0 en un hijo limitado | Aprovecha la dependencia fijada y permite probar texto y recuperación localmente. | Recomendada. |
| B. Añadir otro motor ahora | Añade dependencia y evaluación antes de demostrar una carencia del actual. | Reconsiderar con ejemplos representativos. |
| C. Esperar a Docker | Mantiene una sola entrega F005, pero aplaza probar la extracción. | Disponible si se prefiere conservar F005 unificada. |

No se promete reconstruir tablas/columnas ni corregir errores del OCR. pypdf no
reconoce texto de imágenes. Las fuentes primarias se enlazan en el ADR.

## Alcance recomendado

1. Caso de uso separado de HTTP/mensajería, contratos tipados y adaptador pypdf.
2. TXT UTF-8 por página y manifiesto versionado: orden, hashes, conteos,
   advertencias, hash del PDF, versión del motor y configuración efectiva.
   Texto solo en archivos privados; nunca en stdout, logs o mensajes RabbitMQ.
3. Comprobar SHA-256 antes/después, impedir escritura concurrente del PDF y
   rechazar rutas inseguras, enlaces y sobrescrituras.
4. Reutilizar límites probados de F004B sin alterar su validación estructural:
   512 MiB, 30 segundos, 5 000 páginas y PDF de hasta 100 000 000 bytes.
   Proponer además 1 MiB UTF-8 de salida por página y 50 MiB por documento.
   Superarlos causa fallo controlado; no truncar silenciosamente. Son límites
   iniciales de pruebas, pendientes de medir para producción.
5. Publicar manifiesto completo al final, después de verificar todas las páginas.
   Preservar parciales como incompletos. Reutilizar un resultado solo si está
   completo y coinciden hashes/configuración. Tras una interrupción, comenzar
   otra generación privada del mismo intento conservando la evidencia anterior.
   Proteger la publicación concurrente del mismo intento mediante exclusión mutua.
6. Demostrador que genere PDF ficticios y use exclusivamente
   `.local/feature-evidence/F005A/<UUID>/`, con propietario Usuario y permisos
   privados. Sin ruta libre de entrada, documentos institucionales ni acceso a
   `.local/documents`. Su resumen mostrará estados/conteos/IDs, sin texto.
7. Documentar el contrato del futuro worker y la evidencia de recuperación.

## Política propuesta para documentos sin texto

- Página sin caracteres distintos de espacios: conservar vacía con advertencia.
  Un documento mixto puede completar esta etapa técnica.
- Documento entero sin texto distinto de espacios: `no_extractable_text`,
  sin manifiesto completo utilizable.
- Esto no certifica legibilidad, idioma ni exactitud del OCR.
- Sin reintentos automáticos de errores permanentes. F005A no crea intentos
  PostgreSQL ni hace reencolado de negocio; F005B concretará esa política.

**Extraer texto no equivale a `success`.** El artefacto completo alimentará la
futura etapa de metadatos. No cambiarán estados ni ubicaciones de PDF operativos.

## Exclusiones

- Sin cambios de esquema, usuarios, permisos, certificados ni secretos de `.env`.
- Sin consumo, purga, reenvío ni nuevos permisos de las colas actuales.
- Sin workers Celery Windows, Docker, contenedores ni nuevos servicios.
- F005B consultará coordinación SQL/RabbitMQ, estados/leases, reentregas, fallidos,
  movimientos recuperables, permisos y acciones auditadas de reprocesar/retirar,
  cola de fallidos y reintentos limitados.
- El worker Linux y su verificación completa con RabbitMQ siguen en la feature
  final. Probar el motor local no acreditará ese despliegue.
- Metadatos, prompts, IA, OCR nuevo, vista de texto/PDF y reportes quedan para
  sus features posteriores. Sin servicios externos ni costes de procesamiento.

## Archivos previstos tras la aprobación

| Zona | Trabajo |
| --- | --- |
| `backend/src/document_platform/domain/extraction/` | Resultados, límites y causas públicas; solo módulos necesarios. |
| `backend/src/document_platform/application/extraction/` | Caso de uso y puertos. |
| `backend/src/document_platform/infrastructure/extraction/` | Hijo pypdf, archivos, manifiesto y recuperación. |
| `backend/src/document_platform/pdf_probe.py` y utilidad compartida si procede | Reutilizar límites sin mezclar validación estructural y extracción. |
| `backend/src/document_platform/extraction_demo.py` | Demostración sintética autocontenida. |
| `backend/src/document_platform/config.py` y `.env.example` | Límites validados/documentados, sin valores secretos. |
| `backend/tests/extraction/` | Fixtures generadas y verificaciones del motor. |
| `docs/extraction-local.md`, requisitos, ADR y esta ficha | Operación, evidencia y pendientes. |

## Riesgos

- PDF costoso/hostil: límites de proceso y salida; no se presenta como sandbox.
- Texto incorrecto u orden visual distinto: conservar páginas y advertencias;
  no declarar calidad del OCR por completar la extracción.
- Caídas, disco lleno o artefactos alterados: manifiesto al final, hashes y
  recuperación sin sobrescribir, con evidencia conservada.
- Concurrencia: exclusión mutua, publicación única y recuperación del bloqueo.
- Exposición: raíz privada fuera de Git, errores saneados y ninguna ruta HTTP nueva.

## Aceptación prevista

- PDF sintéticos con varias páginas, texto español, páginas vacías y sin texto.
- PDF roto/cifrado/cambiado, rutas inseguras y límites de tiempo/memoria/páginas/
  salida: causas estables, sin resultado completo ni filtración documental.
- Caídas antes/durante páginas y antes/después del manifiesto: recuperar y
  reutilizar solo resultados completos, íntegros y compatibles.
- Repetición/concurrencia: no sobrescribir, no aceptar resultados incompatibles
  y como máximo una publicación completa por intento/configuración.
- Demostración repetible con propietario Usuario y resumen sin contenido.
- Regresión backend apropiada, Ruff, formato y mypy según la guía de desarrollo.
  React no cambia; no atribuir pruebas Windows a un worker Celery Linux.

## Resultados reales y decisiones pendientes

2026-11-19: requisitos, Git, lector actual y fuentes primarias inspeccionados.
Propuesta preparada desde el develop verificado. **No se ha implementado el motor,
el demostrador ni sus pruebas.** Esta ficha no acredita procesamiento ni consumo.

Pendiente aprobar alternativa A, división F005A/F005B, política sin texto,
límites iniciales y recuperación descritos. No se pide reaprobar F004B, TLS,
cuentas locales ni la confianza de la CA existente.
