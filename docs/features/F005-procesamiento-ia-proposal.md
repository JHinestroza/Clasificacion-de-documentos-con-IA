# F005 — Procesamiento documental con OpenAI

- Estado: **implementada y probada; integración pendiente del reinicio autorizado por Windows**.
- Aprobación: «Continuemos», 2026-11-26, después de la propuesta conjunta y elección de OpenAI.
- Rama: `feature/procesamiento-ia`, desde `develop` (`07d9204`).
- Reúne motor F005, perfiles F006 y consulta/acciones de fallidos de F007.
- F005A y ADR 0008 quedan como antecedentes sustituidos sin implementar.
- [Operación](../processing-local.md) · [ADR 0009](../decisions/0009-procesamiento-ia-api-proposal.md).

## Alcance entregado

El handler recibe el sobre de identificadores admitido en F004B, comprueba su
vinculación al trabajo/documento/fondo/lote y reclama una ejecución. Prepara PDF
por páginas, envía fragmentos al adaptador OpenAI Responses, valida una respuesta
estructurada y consolida evidencia. Usa el snapshot configurable
`gpt-5.4-mini-2026-03-17`; no se ha medido todavía su calidad para estos fondos.

Los perfiles por fondo conservan instrucciones y campos tipados en versiones
inmutables. Cada intento captura versión y modelo. El código/hash canónicos no
se redefinen mediante el prompt. Fechas incompletas no se inventan; datos
opcionales pueden faltar; la ausencia de obligatorios produce fallo explícito.
La validación estructural no demuestra exactitud factual ni elimina alucinaciones.

El portal React incorpora Documentos, Fallidos y Perfiles. Separa consulta de
estados de lectura de valores/evidencia. Reprocesar crea otro intento del mismo
documento; retirar conserva PDF e historial, con actor, fecha y motivo. Un fallo
de admisión se valida otra vez antes de poder convertirse en documento canónico.

Un resultado se publica únicamente después de la validación y movimiento
confirmado a success. El fallo definitivo mueve a failed; conflicto/cambio de
contenido conserva los archivos y deja el caso para revisión. Los artefactos
parciales privados nunca se presentan como metadatos completados.

## Exclusiones y límite operativo

Docker, el consumidor Celery Linux, sus credenciales/grants y la verificación de
ACK/redelivery/reinicios reales siguen en FINAL. No se habilitó un consumidor
Windows alternativo. Las pruebas AMQPS invocan el handler desde un arnés y no
acreditan un worker Celery operativo. La tarea rechaza el arranque en Windows.

Tampoco se incluyen inferencias de pago, documentos institucionales, evaluación
de calidad, dashboard avanzado, reportes, PKI institucional ni retención definitiva.
La API y el ingreso siguen siendo procesos separados; el ingreso publica outboxes,
no consume trabajos ni hace inferencias. Activar la clave no inicia la cola.

## Seguridad y decisiones aplicadas

- Clave solo en el .env ignorado y Settings secreto, excluida de logs/serialización.
  El configurador añade únicamente nombres faltantes conservando valores y ACL.
- HTTPS al proveedor fijo con verificación pública, sin redirects ni trust_env;
  PostgreSQL verify-full y RabbitMQ AMQPS. Sin cambios de CA/confianza.
- PDF en línea; store=false, background=false, sin herramientas, Files API ni
  conversación persistente. El PDF es dato no confiable; no ejecuta instrucciones.
- Perfiles y resultados SQL con SELECT/INSERT; estado mutable con
  SELECT/INSERT/UPDATE. Sin DELETE/TRUNCATE/administración ni cambios de código/hash.
- Sesión, CSRF, permiso y fondo verificados en backend. Solo el superusuario gestiona
  perfiles. Se revalida autoridad antes de cada envío externo y publicación exitosa.
- Concurrencia inicial uno, bloqueos PostgreSQL/archivo, lease con token de generación.
  Ninguna transacción SQL permanece abierta durante la petición al proveedor.
- Cada envío tiene intención confirmada. Una caída/timeout ambiguo se registra
  desconocido y exige revisión antes de otro envío; no se garantiza una sola factura.
- Hasta tres rechazos transitorios por llamada, dentro del máximo total; SDK sin
  reintentos ocultos. Esperas y publicaciones se conservan en SQL.
- Outbox bloqueado tras diez fallos recuperable mediante Reintentar publicación
  del lote, con motivo/auditoría y sin repetir inferencias.

Límites iniciales aprobados: entrada 100 MB; fragmentos de 10 000 000 bytes/25
páginas, máximo 20 fragmentos y 24 llamadas totales; salida 8192 tokens por llamada;
timeout 120 s y lease 600 s. El plan completo se prepara antes del primer envío.
Una página que no cabe o un presupuesto insuficiente falla sin omitir páginas.

La migración aditiva 0003 crea processing.profiles/assignments/executions,
provider_calls/results/locations/file_moves/failures/outbox y claves compuestas
para vincular ámbitos. Se conserva la historia de ingreso/publicación F004B.

El productor RabbitMQ añade únicamente configure/write de
`^document_platform[.](integration|tasks|processing|ingestion_test|failed)$`.
Read sigue en `^document_platform[.](integration|tasks|ingestion_test)$`.
La cola failed recibe IDs y una causa; la elegibilidad vive en PostgreSQL.
Las pruebas publican exclusivamente en ingestion_test y conservan mensajes ajenos.

## Archivos de la entrega

- Dominio/casos de uso: backend/src/document_platform/{domain,application}/processing/.
- Adaptadores: infrastructure/{ai,persistence,storage,messaging}/processing* y document_task.py.
- processing_probe.py, processing_runtime.py, API processing.py, composición main/ingestion_runtime.
- config.py, identity_admin.py, migración 0003, pyproject y ambos locks de dependencias.
- Scripts de .env y permisos RabbitMQ; corrección del fallback de CLI a UAC en PowerShell.
- React: Processing/ProfileEditor/ProcessingDetail, cliente tipado, navegación y estilos.
- Pruebas backend/frontend, contrato OpenAPI F005, guía local, ADR, requisitos y arquitectura.

## Verificaciones y resultados

| Comprobación | Resultado observado |
| --- | --- |
| Regresión backend completa, PostgreSQL y RabbitMQ TLS activados | 248 pasaron, sin omitidas, 400.38 s. |
| Suite del motor antes de regresión | 56 pasaron, incluyendo flujo AMQPS real con handler simulado. |
| Contrato HTTP después de corregir contadores PostgreSQL | 1 pasó, 23 no seleccionadas; contadores JSON enteros. |
| React | 31 pasaron en 4 archivos; lint y compilación de producción correctos. |
| Ruff/formato y mypy backend/scripts | Sin errores; mypy comprobó 74 archivos. |
| Dependencias | SDK openai 3.60.0 y cierre transitivo fijados; pip check correcto. |
| Esquema principal | init-db aplicó 0003 y grants por TLS sin reset. |
| Contratos finales tras revisión del adaptador de tarea | 36 pasaron; incluye entrega ocupada que se difiere sin descartarse. |
| Revisión visual HTTPS | Escritorio y móvil 390×844: resultados, motivo de reintento, historial y perfil v2 conservando v1. Contenido móvil 375 px y tabla con scroll interno. |
| API principal actualizada | health/ready 200 por TLS verificado; overview sin sesión 401. |
| Propietarios | 63 archivos cambiados y .env pertenecen a BIB-30\\Usuario. |
| Grants reales failed | Pendiente: declaración denegada, consumo denegado como corresponde. Definiciones preparadas, UAC de reinicio cancelado por Windows. |

Las pruebas cubren segmentación/cobertura exacta, límites, esquema inválido,
refusal/incomplete/timeout, deduplicación y entrega concurrente, caídas tras envío
y rename, pérdida de lease, revocación durante fragmentos, conflicto de destino,
reintento con perfil nuevo, retirada, CSRF/ámbitos y privilegios SQL negativos.
La revisión de navegador detectó y corrigió la representación de contadores y el
desbordamiento móvil de tablas; ambas correcciones se volvieron a comprobar.

Evidencia privada en .local/feature-evidence/F005; bases sintéticas registradas y
conservadas, sin DROP ni purgas. Ninguna prueba usó una API real de pago ni PDF
institucional. No se publicaron commits, tags, releases ni imágenes remotamente.

## Pendiente para integrar localmente

Windows informó que se canceló el aviso UAC para reiniciar RabbitMQ. La migración
principal sí quedó aplicada; las definiciones nuevas del broker están preparadas
y preservan secretos/mensajes. Hace falta reiniciar el servicio, comprobar que el
productor declara/binda failed y sigue sin poder consumirla, y registrar ese
resultado antes del merge. Se solicitó elegir entre mostrar UAC otra vez o reinicio
manual. No se cambió la autenticación Erlang ni se leyeron cookies privadas.

## Riesgos y pendientes del despliegue

Verificar cuenta OpenAI, región, retención, modelo, presupuesto y calidad antes de
contenido sensible. store=false no equivale a retención cero de todo contenido.
La confirmación del responsable sobre cifrado actual no sustituye verificar
volúmenes, respaldos y custodia de claves del despliegue final.

En FINAL: operación Linux/Compose, consumidor y permisos propios, ACK/redelivery,
recuperación tras agotar reintentos de infraestructura, señales de parada,
reinicios y mediciones con documentos autorizados. No presentar el arnés como
evidencia de estas capacidades.
