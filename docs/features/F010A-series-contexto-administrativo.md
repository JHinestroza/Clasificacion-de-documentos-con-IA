# F010A — Series y contexto administrativo con historial

- Fecha: 2026-12-01. Estado: **implementado y verificado en bases sintéticas; aplicación real pendiente**.
- Rama: `feature/series-contexto-administrativo` desde `develop 3ce164c`.
- Contrato: [F010A](F010A-identidad-series-procedencia-proposal.md).
- Aprobación expresa del responsable: D04 y D05, conservando identidad vigente;
  por ahora **solo el superusuario** administra series y corrige contexto.
- Migración autorizada únicamente sobre bases sintéticas. Aplicación real pendiente,
  expresamente fuera de esta entrega.

## Alcance y exclusiones

Catálogo por fondo, nombre/actividad versionados, contexto administrativo por documento,
historia de correcciones, control de concurrencia y API/React. El UUID, código normalizado
global, fondo, PDF/hash, perfiles y resultados previos se conservan.

No incorpora explorador, origen físico, copia recursiva, procedencia por entrega,
cambio de unicidad/código, revisión descriptiva, exportación o nuevas digitalizaciones.
Estas capacidades conservan F010B–F010F y sus decisiones. No genera tareas ni consumo IA.

## Implementación y razones

La migración aditiva `0004_series_context` añade únicamente:

- `ingestion.series`: identidad UUID y fondo inmutables.
- `ingestion.series_revisions`: nombre/actividad, versión, actor, fecha y motivo.
- `ingestion.document_context_revisions`: serie y versión observada opcionales,
  caja, número/nombre de carpeta y número documental, actor/fecha/motivo.

Las FK compuestas garantizan documento y serie del mismo fondo; ambos campos de serie
son nulos o están informados. Los textos son acotados, no vacíos ni con controles.
Los números administrativos siguen siendo texto para conservar ceros y letras.
Un documento sin revisiones devuelve versión 0 y campos nulos: no hay backfill inventado.

Cada modificación inserta un snapshot. `expected_revision` se comprueba bajo el bloqueo
transaccional de seguridad, con autorización y auditoría en la misma unidad de trabajo.
Una versión obsoleta devuelve 409; el formulario conserva el borrador para revisarlo.
No se necesita UPDATE ni SELECT FOR UPDATE sobre documentos.

La serie inactiva conserva asociaciones; impide nuevas. Una corrección puede mantener
su serie anterior o retirarla. La consulta distingue etiqueta observada y etiqueta/actividad
actuales; renombrar el catálogo no reescribe historia. Los homónimos se distinguen por UUID.

Dos acciones quedan catalogadas y reservadas: `series.manage` y
`documents.context.update`. Las mutaciones exigen además `admin=True`; una cuenta ordinaria
queda denegada aunque alguien le asigne esos strings directamente por SQL.
No aparecen como permisos delegables y su concesión se rechaza.
La lectura conserva `documents.read` + fondo; `documents.content.read` sigue separado.
El rol SQL runtime recibe SELECT/INSERT en las tablas nuevas, sin ampliar privilegios
sobre documentos/eventos/auditoría. El aprovisionador restaura ese contrato al repetirse.

Las nuevas definiciones de perfiles rechazan claves administrativas. El modelo histórico
`Profile` sigue interpretando versiones anteriores, incluso si contenían una clave que
ahora se reserva; no se modifica ciegamente el validador global.
Los resultados de IA nunca escriben contexto, independientemente del nombre de campo.

## API e interfaz

Bajo `/api/v1/ingestion`:

| Ruta | Comportamiento |
| --- | --- |
| GET/POST `/fonds/{id}/series` | Lista vigente paginada / crear serie (superusuario). |
| GET/POST `/series/{id}/revisions` | Historia paginada / nueva versión (superusuario). |
| GET/PUT `/documents/{id}/context` | Contexto actual / snapshot completo (superusuario). |
| GET `/documents/{id}/context/revisions` | Historia administrativa paginada. |

Ingreso ofrece **Series del fondo**; el detalle documental, **Consultar contexto**.
La carga es explícita: abrir las vistas existentes no consulta automáticamente tablas
que todavía no existen en la base real. Las nuevas funciones requieren aplicar el
esquema en el entorno correspondiente antes de su uso operativo.
La compilación de verificación se escribe en una salida aislada, no en el portal activo.

## Archivos y mantenimiento

| Responsabilidad | Archivos |
| --- | --- |
| Migración/permisos SQL | `backend/migrations/versions/0004_series_context.py`; `backend/src/document_platform/identity_admin.py`. |
| Autorización no delegable | `domain/identity/models.py` y `application/identity/service.py`. |
| Texto administrativo y contratos HTTP | `domain/ingestion/models.py`, `api/ingestion.py`. |
| Casos de uso/puertos/repositorio | `application/ingestion/service.py`, `ports.py` e `infrastructure/persistence/ingestion.py`. |
| Perfiles nuevos frente a históricos | `domain/processing/models.py` y `application/processing/service.py`. |
| Cliente/portal | `frontend/src/api/archival.ts`, `client.ts`, `models.ts`; `pages/SeriesCatalog.tsx`, `DocumentContext.tsx`, `Intake.tsx` y `ProcessingDetail.tsx`; `processing.css`. |
| Pruebas nuevas | `backend/tests/identity/test_series_context_migration.py`, `test_series_context_postgres.py`, `backend/tests/test_series_context_contracts.py`, `backend/tests/processing/test_profile_creation_context.py` y `frontend/src/Archival.test.tsx`. |

Rutas backend abreviadas desde `backend/src/document_platform/`. Se actualizan AGENTS,
requisitos, preguntas, arquitectura, contrato, diagnóstico, desarrollo, README y manuales.
[Guía de operación y consultas](../series-contexto.md) y
[contrato OpenAPI estático](../api/F010A-openapi.json), generado con TLS sintético.

## Verificación y evidencia

La prueba de upgrade crea una base nueva `document_platform_test_<uuid>`, instala
0003, inserta documentos/intentos/perfiles/resultados **sintéticos** y compara snapshots
antes y después de 0004. Verifica tablas nuevas vacías, TLS, FK y privilegios negativos;
reaprovisionar conserva SELECT/INSERT y no altera historia. No ejecuta DROP.
Las bases de prueba quedan conservadas en el registro privado habitual.

Pruebas de aplicación verifican contexto 0, conservación de identidad, historial,
inactivación, conflictos de versión, comandos concurrentes, CSRF, autorización por
fondo, rechazo de ordinarios con permisos inyectados y rollback al fallar auditoría.
El portal prueba ceros/NULL, conflictos sin pérdida del borrador y referencias inequívocas.

| Comprobación ejecutada | Resultado |
| --- | --- |
| Regresión backend, PostgreSQL sintético TLS habilitado | **334 passed, 6 skipped**, 316,94 s. |
| Migración dirigida 0003→0004, históricos, FK y grants | **14 passed**; también incluida en regresión. |
| Operaciones/contratos dirigidos de contexto y series | **20 passed**; también incluidos en regresión. |
| Nuevos perfiles y contratos de procesamiento | **44 passed** dirigidos; incluidos en regresión. |
| Ruff check y format | Correctos; 121 archivos con formato verificado. |
| mypy | Correcto en 79 archivos fuente. |
| pip check | Sin dependencias incompatibles declaradas. |
| Frontend final | **43 pruebas, 5 archivos** correctos; incluye dos regresiones de homónimos. |
| ESLint, Prettier y TypeScript | Correctos. |
| Compilación Vite final | Correcta en salida aislada `.local/test-runs/f010a-web-build-final`. |
| Consulta SQL de la guía | Ejecutada en base sintética, transacción de solo lectura. |
| Base real, antes/después | Esquema `0003_processing` y ausencia de las tres tablas F010A, sin cambios. |

Las seis omisiones son cuatro pruebas AMQPS y dos de worker Linux: flags desactivados,
sin cambios de mensajería/worker en esta entrega. No se presentan como aprobadas.
No se suman pruebas dirigidas a la cifra de regresión, porque son los mismos casos.
Verificación documental final: enlaces internos, JSON, diff y propietarios Usuario.

Se registró una comprobación real de solo lectura: `0003_processing` y ausencia de
tablas F010A antes del trabajo. La comprobación posterior coincidió exactamente;
la evidencia privada está en .local/f010a-checks/real-schema-before.json y real-schema-after.json.
No se han aplicado cambios en la base real, arrancado workers ni consumido IA.

## Riesgos, límites y pendientes

- El despliegue real y sus respaldos requieren una operación posterior autorizada;
  integrar código localmente no aplica migraciones ni despliega servicios.
- Orígenes y procedencia por entrega siguen pendientes B/C; no se atribuye esa función
  a la ruta administrada ni a la huella actual de intake.
- D01/D02 se conservan compatibles para esta entrega. D03 del inventario general
  y D06 de orígenes no se dan por resueltas.
- Auditoría referencia documento/serie; los valores se reconstruyen con sus revisiones,
  sin inferir una relación uno a uno con eventos por cercanía de timestamps.
- No se acredita revisión visual de un portal real migrado ni ejecución Linux de 0004.
  La comprobación funcional HTTP usa TestClient y PostgreSQL sintético TLS.
