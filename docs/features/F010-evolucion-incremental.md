# F010 — Diagnóstico y evolución incremental

- Fecha: 2026-12-01. Estado: **fase 1 completada; fases siguientes propuestas**.
- Rama: `feature/evolucion-incremental`, creada desde `develop` en `f25057f`.
- Fuente: prompt maestro recibido el 2026-12-01; especificación general, no entrega única.
- SHA-256 de la fuente: `55592C70AEAABA34B0000C8B3C9288DEA7347FEA779FF144567897284B27ADC3`.
- Continuidad: [F004B](F004B-ingestion-carpetas-proposal.md), [F005](F005-procesamiento-ia-proposal.md)
  y [F008](F008-ia-real-piloto-proposal.md) siguen vigentes.
- [F009](F009-clasificacion-archivistica-proposal.md) conserva antecedentes y propuestas futuras;
  sus vectores y perfiles automáticos por tipo no son el alcance inicial de esta evolución.

## Alcance, exclusiones y entregables de esta fase

Contrastar el prompt con código, migraciones, interfaz y pruebas; reconstruir flujos;
registrar brechas, decisiones y entregas verificables. La planificación no aprueba
automáticamente un nuevo esquema, permiso, grant, montaje o política institucional.
Las preguntas de fases futuras no bloquean el diagnóstico ni sus comprobaciones.

Esta fase modifica documentación: esta ficha, `README.md`, `docs/requirements.md`,
`docs/open-questions.md`, `docs/architecture.md`,
`docs/features/F009-clasificacion-archivistica-proposal.md` y
`docs/decisions/0010-clasificacion-archivistica-proposal.md`.
No cambia runtime, dependencias, migraciones históricas, perfiles activos, secretos,
cuentas, permisos, contenedores ni infraestructura. Los cambios previos del usuario
en `docs/examples/prompt-evaluacion-ufm.txt` y `docker-compose.yml` se conservan.

Quedan fuera: RAG/vector stores/pgvector, OpenRouter, agentes autónomos, microservicios
adicionales, montaje automático, administrador general de archivos, clasificación
automática de fondos/series, entrenamiento, borrado del origen y consumo real de IA.
El despliegue institucional sigue en FINAL; F008 es únicamente el piloto autorizado.

## Arquitectura y flujos comprobados

Un monolito modular Python separa HTTP, casos de uso, dominio y adaptadores.
FastAPI sirve HTTPS y los assets React/TypeScript compilados con Vite; no requiere
servidor HTTP Vite operativo. PostgreSQL conserva identidad, ámbitos, documentos,
lotes, intentos y resultados. RabbitMQ/Celery desacoplan la ejecución.
API, ingreso y worker son procesos separados; no servicios de negocio independientes.

```mermaid
flowchart LR
    UI[React compilado] -->|HTTPS| API[FastAPI y casos de uso]
    API -->|TLS verificado| PG[(PostgreSQL)]
    SRC[Archivo externo seleccionado por CLI] --> DEP[Depósito de copia]
    DEP --> IN[incoming administrado]
    IN --> RUN[Runner de ingreso]
    RUN -->|TLS verificado| PG
    RUN --> COPY[processing administrado]
    RUN -->|AMQPS y outbox| MQ[RabbitMQ]
    MQ --> WORK[Worker Celery Linux del piloto]
    WORK --> ENG[Motor y perfil versionado]
    ENG -->|HTTPS y autorización económica| AI[Proveedor OpenAI]
    ENG --> PG
    ENG --> END[success o failed]
```

### Ingreso actual

1. El operador deposita un PDF completo; CLI `deposit` copia sin borrar el origen.
   También existe entrega manual `.part → .pdf` en la entrada administrada.
2. `IngestionService.start()` comprueba sesión, CSRF, acción y fondo activo.
   `candidates()` toma una instantánea **plana**, con límite configurable.
3. PostgreSQL registra lote e ítems; un fondo admite un solo lote activo.
4. `IntakeRunner._claim()` registra intención de mover a
   `<fondo>/processing/<item_uuid>.pdf`; `reconcile()` completa y registra el movimiento.
5. `_validate()` obtiene código del nombre; si ya existe, omite la entrega **antes**
   del SHA-256. Si es nuevo, comprueba tamaño, hash, fingerprint y PDF en un hijo acotado.
6. `admit()` inserta documento, primer trabajo y outbox juntos; luego se publica con
   confirmación AMQPS. Una caída tras publicar puede repetir el mismo mensaje.
7. Pausa/detención terminan la admisión iniciada; conservan pendientes e historial.
   La revocación de acceso se comprueba de nuevo durante el ingreso.

### Procesamiento actual

El motor valida el sobre de IDs, reclama ejecución con lease y comprueba permisos.
El primer intento fija el perfil activo del fondo al reclamar la ejecución; un reintento
explícito lo fija al crearse. Ambos conservan esa versión. El motor prepara fragmentos
desde la copia administrada, verificando cobertura e integridad. `Profile.schema_for_provider()` genera contrato;
`validate_result()` valida forma, tipos, límites y páginas, no verdad archivística.
El adaptador OpenAI envía fragmentos PDF; no existe un OCR local completo.
Se conservan llamadas, consumo informado, artefactos y resultados por intento.

Una respuesta desconocida no se reenvía automáticamente como si no hubiera consumo.
El resultado solo se publica tras reconciliar el movimiento final.
`success` significa procesamiento técnico terminado; no aprobación archivística.
Los resultados son propuestas: no hay todavía circuito completo de edición/aprobación.
El historial F005 y los perfiles activos deben seguir interpretándose sin reemplazarlos.

La admisión actual crea trabajo/publicación automáticamente; no existe contrato general
independiente de «admitir ahora, autorizar IA después». F008 añade una autorización
económica concreta del piloto. Límites de llamadas/tokens/fragmentos F005 **no equivalen**
a un presupuesto monetario general. Cada nuevo consumo real exige confirmación concreta.

## Buenas prácticas que se conservan y sus límites

| Práctica | Evidencia y problema resuelto | Límite real |
| --- | --- | --- |
| Separación y puertos | `application/ingestion/ports.py` desacopla runner de SQL, disco y broker; HTTP delega en servicio. | No justifica crear módulos vacíos ni una interfaz por cada función. |
| Autorización y unidad de trabajo | `IngestionService._run()` reúne acción, fondo, mutación y auditoría. | Cada nuevo recurso necesita autorización backend; ocultar botones no protege rutas. |
| Copia en flujo y fixity | `IntakeStorage.deposit()/inspect()`: chunks, SHA-256, fingerprint, temporal y verificación. | Hash igual prueba igualdad digital, no autenticidad archivística ni ausencia de malware. |
| Publicación sin reemplazo | `publish_file()` y `complete_move()` preservan destinos existentes. | Windows rename y POSIX link/unlink tienen garantías distintas; no hay atomicidad SQL/disco. |
| Idempotencia y recuperación | Diarios de movimientos, outbox, IDs y leases permiten conciliar caídas. | No existe aún diario de copia externa/reanudación del recorrido. |
| Aislamiento de parser | `pdf_pages()` y probes limitan memoria, CPU, páginas y plazo. | No certifican seguridad del PDF ni dimensionamiento de producción. |
| Contrato único de metadatos | `Profile` genera esquema y validación local desde campos configurables. | Citas y tipos válidos no certifican hechos, autoría, aplicabilidad o fechas históricas. |
| Mínimo privilegio | Documentos/historial inmutables para runtime; TLS verificado en conexiones. | Nuevo SQL exige grants concretos; TLS/ACL no prueban cifrado en reposo. |

## Brechas respecto de la especificación

| Área | Estado comprobado | Consecuencia para la siguiente entrega |
| --- | --- | --- |
| Jerarquía | Hay fondos; no series ni caja/carpeta como datos administrativos. | Asociaciones explícitas, sin inventar series históricas o inferirlas de directorios. |
| Código | ASCII 1–64, mayúsculas, ceros conservados, unicidad global. `CAB001` ya es válido. | Conservar contrato histórico hasta decidir grafía y ámbito; separar código de ruta técnica. |
| Recorrido | `iterdir()`; `path()` exige fondo/área/nombre; `_claim()` usa nombre original. | No basta sustituir por `rglob()`; cambiar identificación, procedencia y recuperación juntas. |
| Homónimos | `UNIQUE(batch_id,original_name)` y depósito por nombre. | Dos carpetas con el mismo basename colisionan; usar identidad del candidato independiente. |
| Orígenes | CLI acepta archivo del operador; no catálogo autorizado ni explorador HTTP. | Origen por ID, ruta relativa validada, permisos y listado bajo demanda. |
| Preexploración | No resumen recursivo previo ni selección de subconjunto. | Metadatos de filesystem y códigos potenciales; hashes definitivos al admitir. |
| Duplicados | Código existente se omite sin calcular SHA; mismo hash con otro código advierte en el fondo. | Distinguir duplicado y conflicto sin sobrescribir ni revelar otro fondo. |
| Copia | `deposit()` conserva fuente y verifica copia; temporales incompletos quedan privados. | Registrar procedencia, intención/publicación y recuperación; no afirmar reanudación automática. |
| Capacidad | Lote inicial 1.000 (configurable 1–10.000), lista ordenada completa y rechazo al exceder. | No es límite de tamaño del fondo ni backpressure; medir espacio y trabajos pendientes. |
| Consentimiento IA | Admisión publica trabajo; F008 controla una prueba económica concreta. | Diseñar estados, comandos y autorización separada en backend antes de modificar flujo. |
| Descripción | Perfil general configurable, seis tipos de campo y páginas de evidencia. | Fechas parciales, estados de dato y revisión necesitan evolución compatible. |
| Consulta/salida | Listas por fondo, detalle e intentos; sin inventario completo/Excel operativo. | Consultas y exportación por ámbito y revisión, preservando datos administrativos. |
| Interfaz | Entrada por fondo/lote, perfiles, resultados y fallidos. | Explorador, serie, preview, progreso importación/IA y revisión se entregan junto al backend. |
| Textos operativos | Intake y runner conservan avisos antiguos de metadatos aún no habilitados. | Corregirlos en una entrega funcional pequeña, sin confundir disponibilidad con consumo autorizado. |

## Mapa de archivos y símbolos para intervenir

Rutas relativas a la raíz; símbolos existentes, no una estructura futura obligatoria.

| Flujo/responsabilidad | Archivos y símbolos actuales | Llamador, resultado y comprobación |
| --- | --- | --- |
| HTTP de ingreso | `backend/src/document_platform/api/ingestion.py`: `BatchInput`, `ingestion_router()` | UI → servicio; hoy recibe fondo. `backend/tests/identity/test_ingestion_postgres.py`. |
| Comandos y alcance | `backend/src/document_platform/application/ingestion/service.py`: `IngestionService.start()/command()/_run()` | Router; lote/auditoría con permisos. Mismos tests PostgreSQL. |
| Recorrido y rutas | `backend/src/document_platform/infrastructure/storage/intake.py`: `candidates()/path()`, `safe_parents()/fingerprint()` | Servicio/runner; candidatos o causa pública. `backend/tests/test_intake_storage.py`. |
| Copia y SHA | Mismo archivo: `deposit()/inspect()/complete_move()`, `publish_file()` | CLI/runner; copia publicada, tamaño/hash o movimiento. Mismos tests de disco. |
| Código | `backend/src/document_platform/domain/ingestion/models.py`: `CODE`, `document_code()` | Depósito/runner; código canónico o rechazo; tests de ceros, grafía y nombres inseguros. |
| Admisión/recuperación | `backend/src/document_platform/application/ingestion/runner.py`: `IntakeRunner.step()/_validate()/reconcile()` | Proceso de ingreso; estados y publicación. Tests de ingreso PostgreSQL. |
| Persistencia de ingreso | `backend/src/document_platform/infrastructure/persistence/ingestion.py`: `start()/admit()/same_content()/claim_outbox()` | Casos de uso; SQL parametrizado y registros. Tests PostgreSQL opt-in. |
| Límites y parser | `backend/src/document_platform/config.py`: `Settings`; `infrastructure/storage/pdf.py`: `pdf_pages()` | Composición/runner; validación acotada. Tests de config e intake. |
| Composición/CLI | `backend/src/document_platform/ingestion_runtime.py`: `build_runner()/build_ingestion_service()/main()` | Operador; inyección de adaptadores y depósito; no regla archivística en CLI. |
| Motor IA | `backend/src/document_platform/application/processing/engine.py`: `process()/_analyze()/_call()/_stage()` | Worker; ejecución, propuesta o fallo. `backend/tests/processing/`. |
| Perfil y contrato | `backend/src/document_platform/domain/processing/models.py`: `MetadataField`, `Profile.schema_for_provider()`, `validate_result()` | Servicio/motor/proveedor; esquema y validación. `test_contracts.py` en tests de processing. |
| Plantilla/perfiles | `domain/processing/defaults.py`; `application/processing/service.py`: `template()/save_profile()/result()` | API/portal; plantilla/versiones/resultado, sin sobrescribir historial. |
| Proveedor y economía | `infrastructure/ai/openai.py`: `OpenAIProvider.analyze()`; `infrastructure/ai/pilot.py`: `ApprovedPilotProvider.analyze()`, `PaymentApproval` | Motor; respuesta o causa permitida. `test_pilot.py` y `test_contracts.py`. |
| Lease y llamadas | `infrastructure/persistence/processing_state.py`: `claim()/fenced()/begin_call()/finish_call()` | Motor; fencing e historial. Tests de procesamiento PostgreSQL opt-in. |
| Ubicación actual | `infrastructure/persistence/processing_moves.py`: `finish_processing_move()` | Reconciliación; actualiza `processing.locations`; no confundir con ruta de admisión. |
| Esquema | `backend/migrations/versions/0001_identity.py`, `0002_ingestion.py`, `0003_processing.py` | Alembic explícito; esquemas identity/ingestion/processing, nunca auto-DDL al arrancar API. |
| Interfaz | `frontend/src/pages/Intake.tsx`, `Processing.tsx`, `ProcessingDetail.tsx`, `ProfileEditor.tsx`; `frontend/src/api/client.ts`, `models.ts`, `processing.ts` | React → API del mismo origen. `Intake.test.tsx`, `Processing.test.tsx`, tests del cliente. |

Los paths abreviados desde `domain/`, `application/` e `infrastructure/` en la tabla
pertenecen a `backend/src/document_platform/`. Series, revisión y Excel no tienen
todavía implementación que pueda citarse como operativa.

## PostgreSQL: propuesta aditiva, no migración ejecutada

La cadena actual termina en `0003_processing`. No se modifica una migración histórica.
Antes del DDL: inventariar incompatibilidades en entorno de prueba autorizado, acordar
contrato, preparar respaldo/restauración y demostrar compatibilidad con datos previos.

- Series: entidad con fondo obligatorio y clave `UNIQUE(id,fonds_id)`; asociación
  opcional al documento con FK compuesta `(series_id,fonds_id)`.
  Documentos históricos sin serie permanecen explícitamente sin asignar.
- Preferencia propuesta: asociación administrativa separada y auditada para serie,
  caja/carpeta y correcciones, preservando la inmutabilidad de la admisión.
  Alternativa: columnas nuevas con grants de actualización estrictamente acotados.
  Ambas requieren decisión de esquema; no ampliar `UPDATE` general sobre documentos.
- Origen/procedencia: ID estable de origen y ruta relativa por ítem/importación;
  relacionar nombre original, documento y copia sin duplicar hash/tamaño ya registrados.
  Letra de unidad o montaje es ubicación operativa, no identidad documental.
- Importaciones: estado/cursor y copia pendiente/publicada/admitida recuperables;
  evaluar tabla o ampliación justificada de lotes, sin una segunda cola.
- Homónimos: revisar unicidad de candidato por importación/origen/ruta;
  conservar `UNIQUE(code)` hasta decisión archivística. Nuevos registros deben poder
  conservar código original sin usarlo para construir paths.
- Revisión: propuestas y descripciones aprobadas con actor, fecha, motivo y versión;
  una nueva ejecución no modifica aprobaciones anteriores.
- Índices: fondo/serie/estado y claves de reanudación según consultas medidas.
  Evitar indexar indiscriminadamente cada campo JSONB o materializar antes de medir.

Los grants runtime actuales no permiten actualizar documentos ni crear tablas.
Cada recurso nuevo exige matriz acción/ámbito, auditoría, SQL y grants de columnas/tablas
concretos. Revisar scripts de aprovisionamiento y pruebas negativas junto al DDL.
No hay autorización implícita para aplicar cambios online en bases reales.

## Decisiones y riesgos: alternativas y recomendación

| Decisión/riesgo | Alternativas y recomendación pendiente |
| --- | --- |
| Identidad archivística | Unicidad institucional/fondo/serie; mantener global actual hasta confirmación. Acordar grafía y extracción desde nombre; no reinterpretar códigos históricos. |
| Caja/carpeta/serie | Entrada explícita o inventario validado frente a deducción física; recomendar datos opcionales y asociaciones confirmadas, sin jerarquía adicional innecesaria. |
| Seguridad del origen | Raíz configurada con ID y ámbitos frente a paths arbitrarios; recomendar ID + relativos, solo lectura del SO, exclusión de links/reparse y controles por operación. |
| Recorrido | `os.walk()` con poda frente a generador equivalente controlado; recomendar recorrido incremental que limite profundidad/recursos y reporte errores, no `rglob()` aislado. |
| TOCTOU/desconexión | Revalidar handles/identidad antes y después de lectura; no prometer bloqueo POSIX porque se abre el archivo. `read_guard()` deniega escritores en Windows, no en Linux. |
| Copia/reinicio | Repetir desde inicio o continuar temporal; preferir repetición segura por archivo y conciliación durable antes de implementar reanudación por bytes. |
| Duplicado/conflicto | Mismo código+hash: omitir; código+hash distinto: conflicto; código distinto+hash igual: advertir. No sustituir ni revelar datos de fondos ajenos. |
| Revisión | Revisión independiente del estado técnico frente a aprobación obligatoria de todo; recomendar estados separados y prioridad por evidencia/reglas explícitas. |
| Fechas y ausencias | Literal/precisión y estructura versionada frente a forzar fecha completa; recomendar conservar literal y definir nuevo contrato, sin completar día/mes ficticios. |
| Criterios institucionales | Esperar reglas de autoría, prioridad, Personaje, Fuente y vocabulario; usar únicamente fixtures simulados mientras tanto. |
| Retención y despliegue | Conservación explícita de copias/artefactos frente a borrado automático; no borrar. Verificar cifrado, backups, ubicación del servidor y accesos antes de datos sensibles. |
| Datos externos/economía | Autorización institucional de documentos y autorización de cada consumo son distintas. Mantener piloto cerrado; nunca añadir fondos ni modificar facturación. |

El explorador opera sobre discos accesibles al backend, no cualquier disco del navegador.
Un servidor remoto requiere transferencia/compartición autorizada o conexión al servidor;
no se añade plataforma de transferencia ni montaje desde la aplicación.

## Plan de fases 2–8 y entregas previstas

Son identificadores previstos; todavía no crean ramas ni aprueban diseños.
La fase 5 (frontend) se integra verticalmente en cada entrega. Pruebas, seguridad,
manuales y evidencia acompañan cada entrega; la fase 8 verifica el conjunto.

| Fase / entrega | Resultado concreto y dependencia | Aceptación y evidencia antes de integrar |
| --- | --- | --- |
| 2 / F010A | Contrato de código/series/procedencia y diseño SQL revisable; después, migración aditiva y consulta/UI mínima de serie. Depende de decisiones de identidad, esquema y grants. | Históricos consultables, serie opcional del mismo fondo, corrección autorizada auditada; migración en BD de prueba, integridad SQL y pruebas de acceso. ER y consultas actualizados. |
| 3 / F010B | Catálogo autorizado de orígenes, navegación bajo demanda y preexploración recursiva en API/React. Depende del contrato de origen F010A. | Raíz/subcarpeta, mayúsculas, vacíos, errores y links/reparse; sin copia ni IA, rutas arbitrarias rechazadas, totales acotados y duplicados solo potenciales. Guía de conexión/montaje de solo lectura propuesta. |
| 3 / F010C | Confirmación de selección y copia/admisión recuperable por archivo, conservando procedencia y homónimos. Depende de A+B y de implementar/probar una puerta backend persistente que impida despachar IA al admitir sin autorización. | Origen intacto, SHA igual, no reemplazo; temporales nunca admitidos, disco ausente/lleno/cambio/reinicio sin duplicados, conflictos visibles; sin autorización, cero llamadas aun con worker/IA habilitados y proveedor simulado tras reinicio/reentrega. Documentar recuperación y límites reales. |
| 4 / F010D | Lotes progresivos, backpressure y autorización de IA separada, con progreso backend/UI. Depende de A+C; C ya debe impedir el despacho IA sin autorización. D completa el comando independiente y la operación progresiva. | Admitidos procesables sin disco externo y sin esperar todo el fondo; pendientes recuperables, cola acotada, pausa/reinicio y revocación. Proveedor simulado y ningún consumo por seleccionar/importar. |
| 5 / transversal | UI de origen/fondo/serie/preview/confirmación/progreso con su backend; sin esperar una reconstrucción visual global. | Accesibilidad funcional, errores claros, ámbito comprobado por API y estados de importación/IA/revisión distintos. Tests React y manual en cada entrega. |
| 6 / F010E | Perfil general configurable, campos conocidos y ausencias; subdividir fechas/revisión si sus contratos lo requieren. Depende de criterios y esquema específicos. | Esquema/proveedor/validación local coherentes, fechas parciales sin invención, evidencia y corrección/aprobación independientes; reproceso preserva aprobados y perfiles antiguos. |
| 7 / F010F | Inventario SQL, filtros fondo/serie/revisión y Excel trazable. Depende de A+E; consulta básica puede adelantarse tras A. | Orden/tipos/ceros/caracteres/vacíos, fórmulas neutralizadas, ámbito y propuesta/aprobado explícitos; prueba de inventario completo e intentos/fallos según contrato. SQL y manual de exportación. |
| 8 / F010G | Integración, recuperación, seguridad y documentación del alcance implementado. Depende de entregas terminadas; no implementa pendientes por obligación de cierre. | Regresión, migraciones online aisladas y Linux cuando corresponda, sin API de pago; arquitectura/ER/flujos/operación/mantenimiento sincronizados. Exponer omisiones y mediciones reales. |

Cada entrega usará `feature/<nombre>` desde `develop`, checks propios y evidencia antes
de merge local. Publicación remota y operaciones destructivas requieren autorización.
No se afirma rendimiento para 5.000+ documentos sin medición sintética representativa.

## Inventario y perfil: campos conocidos, semántica pendiente

Orden recibido del Excel: **No. Carpeta; Caja; Serie; Nombre de la Carpeta;
No. Documento; Título del documento o descripción; Tipo de documento; Fecha;
Fuente (original o copia); Autor; Medio informativo; Remitente; Destinatario;
Personaje; Palabra clave; Palabra clave; Palabra clave; Observaciones**.
Conservar además código archivístico y fondo en salida con ubicación acordada.

Código/fondo/serie/caja/carpeta/número son administrativos; IA no los genera.
El perfil general existente se amplía mediante nuevas versiones, sin perfil automático
por tipo documental ni sustitución de perfiles activos. Ausente, ilegible y no aplicable
necesitan semántica acordada; fechas no deben forzarse al tipo `date` completo.
Fuente no significa automáticamente «copia» por haberse digitalizado el documento.

Palabras clave: lista interna estructurada y tres columnas de salida previstas.
Cantidad, vocabulario, normalización y orden siguen pendientes. Si hay más de tres,
acordar columna adicional/hoja relacionada o regla explícita visible; nunca truncar
silenciosamente. Importación Excel completa espera muestra y procedimiento reales.
La revisión podrá consultar la copia PDF administrada por un endpoint autorizado,
sin exponer filesystem; esa capacidad también es futura, no comprobada hoy.

## Trazabilidad compacta del prompt a entregas

La tabla cubre RF-01–39 y RNF-01–13; indica destino, no cumplimiento ya alcanzado.

| Requisitos del maestro | Entregas previstas |
| --- | --- |
| RF-01–03: disco, explorador, selección | B; A define origen/ámbito; UI transversal. |
| RF-04–05: recursividad y resumen | B; límites y pruebas de recorrido en G. |
| RF-06–07: confirmar/copiar | C; puerta backend implementada/probada antes de habilitar importación. |
| RF-08–12: progresión, independencia, recuperación, separación, progreso | C+D; UI transversal; G integración. |
| RF-13–17: código, UUID, unicidad, duplicados | A+C; conservar global/histórico hasta decisión. |
| RF-18–23: fondo, serie, caja/carpeta, procedencia | A+C; asociaciones explícitas y correcciones auditadas. |
| RF-24–25: SQL e inventario | A consultas mínimas; F inventario; G verificación. |
| RF-26–30: perfil, campos, aplicabilidad, ausencias y fechas | E con compatibilidad histórica. |
| RF-31–34: evidencia, prioridad, aprobación y reproceso | E; estados separados de success; F los distingue. |
| RF-35–37: selección dependiente, consulta, resultado | UI transversal A–F, junto a contratos backend. |
| RF-38: exportación | F. |
| RF-39: inventarios de entrada | F diagnóstico de formato; implementación posterior condicionada. |
| RNF-01–04: raíz, rutas, solo lectura, ubicación | A+B+C y verificación G. |
| RNF-05–06: secretos y rendimiento PostgreSQL | Todas; consultas/índices A+F, evidencia G. |
| RNF-07–08: escala y capacidad | B+C+D; medir en G, sin límite artificial de fondo. |
| RNF-09–10: trazabilidad y observabilidad | A+C+D+E+F, sin texto sensible en logs. |
| RNF-11–12: mantenimiento y compatibilidad | Todas; preservación de históricos y documentación por entrega. |
| RNF-13: economía | Todas; D conserva bloqueo económico, tests simulados. |

## Línea base real del 2026-12-01

Comprobaciones ejecutadas por el agente principal bajo `BIB-30\Usuario`,
sin consumo de IA ni documentos institucionales. Directorio temporal de pruebas:
`.local/test-runs/f010-20261201-095128841`, propietario Usuario.

| Comprobación ejecutada | Resultado real |
| --- | --- |
| `pytest backend/tests tests -q -W error -p no:cacheprovider` | **220 passed, 71 skipped**. |
| Ruff check y format | Correctos; formato de 116 archivos comprobado. |
| mypy | Correcto en 79 archivos fuente. |
| `pip check` | Sin incompatibilidades declaradas. |
| Vitest | **32 pruebas, 4 archivos**, correctas. |
| Frontend lint y Prettier | Correctos. |
| TypeScript y compilación Vite | Correctos. |
| Validación offline de migraciones | Incluida en pytest; no acredita aplicación online. |

Las 71 omisiones corresponden a integraciones PostgreSQL/AMQPS/Linux opt-in desactivadas.
No se ejecutaron migraciones online, reinicios Linux, inferencias pagadas ni validación
con datos reales. No se repite como ejecución actual la evidencia histórica de F008.
El cierre comprueba enlaces internos, referencias de símbolos, caracteres de control,
diff de los siete archivos y propietarios Usuario. El diff global contiene espacios
finales preexistentes en el prompt de evaluación del usuario; se conserva sin cambios.
Las brechas y criterios futuros de esta ficha no son pruebas aprobadas ni funciones disponibles.

## Resultado y siguiente paso

Fase 1 entrega diagnóstico contrastado, baseline reproducible y secuencia de trabajo.
No se alteró comportamiento de aplicación ni se cerraron decisiones archivísticas
por inferencia.

Actualización del 2026-12-01: [D04/D05 del contrato F010A](F010A-identidad-series-procedencia-proposal.md)
fueron aprobadas conservando identidad y restringiendo las mutaciones al superusuario.
La [implementación](F010A-series-contexto-administrativo.md) incorpora catálogo/contexto
con revisiones y migración aplicada únicamente en bases sintéticas para verificarla.
La aplicación real sigue pendiente; procedencia por entrega y orígenes se materializan
en B/C con sus decisiones. El resto puede avanzar en diseño y fixtures reversibles sin
esperar criterios descriptivos definitivos.

F010B cuenta con [contrato de orígenes y preexploración](F010B-origenes-preexploracion-proposal.md):
D06.1–D06.6 aprobados expresamente el 2026-12-01. La
[implementación](F010B-origenes-preexploracion.md) añade navegación/preexploración
exclusivas del superusuario, verificadas con orígenes/bases sintéticas. No importa,
consume IA ni migra la base real. La activación de orígenes reales queda pendiente.
