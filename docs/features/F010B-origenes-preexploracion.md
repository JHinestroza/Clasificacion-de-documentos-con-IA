# F010B — Orígenes autorizados, navegación y preexploración

- Fecha: 2026-12-01. Estado: **implementado y verificado con orígenes/bases sintéticas; activación real pendiente**.
- Rama: feature/origenes-preexploracion desde develop a5e6aca.
- D06.1–D06.6 aprobadas expresamente con las recomendaciones del
  [contrato](F010B-origenes-preexploracion-proposal.md).
- Acceso inicialmente exclusivo del superusuario; orígenes/bases de prueba sintéticos.
- Aplicación real de migraciones/configuración excluida. No importación ni consumo IA.

## Alcance y exclusiones

Catálogo de orígenes y scopes por fondo, revisión con motivo, allowlist privada del operador,
navegación de un nivel y preexploración recursiva por pasos. El recorrido observa nombres
y atributos, conserva resultados privados paginables y distingue cobertura parcial/completa.
El UUID/código global vigente y la historia documental no cambian.

No copia/mueve/abre contenido PDF, calcula hashes de documentos, parsea, admite, crea jobs,
publica outbox, reencola ni llama IA. F010C conserva importación/procedencia por entrega;
F010D, autorización progresiva IA. No se configuran fuentes reales ni se cambia el portal
compilado operativo. La base real continúa con su esquema anterior.

## Implementación

| Área | Archivos y responsabilidad |
| --- | --- |
| Dominio/adaptador | domain/sources/models.py e infrastructure/storage/sources.py: componentes portables, causas acotadas, binding local de solo lectura y handles relativos. |
| Casos de uso | application/sources/: autorización antes/después de I/O, revisiones, cursores privados y presupuestos. |
| SQL | infrastructure/persistence/sources.py y migración 0005_sources: catálogo, historia administrativa privada y spool. |
| Composición/HTTP | source_runtime.py, api/sources.py y main.py: una instancia por API, cierre al detener, CSRF y contratos sin rutas absolutas. |
| Configuración/permisos | config.py, identity_admin.py, domain/identity/models.py y .env.example: valores iniciales, acciones reservadas y grants por columna. |
| React | api/sources.ts, páginas Sources/SourceExplorer/SourcePreview, Intake y Modal: entrada explícita, formularios por revisión, recorrido y observaciones. |
| Verificación | test_source_settings.py, test_source_storage.py y tests/identity/test_sources_*; pruebas frontend sintéticas. |

Rutas abreviadas desde backend/src/document_platform y frontend/src. No se modifican
migraciones históricas. 0005 depende de 0004 y añade cinco tablas: sources, source_scopes,
source_admin_events, source_previews y source_observations. Los nuevos permisos están
catalogados, sin asignarse a cuentas. El rol SQL recibe SELECT/INSERT y UPDATE solo de
columnas de catálogo/estado; observaciones y eventos conservan historia inmutable para
el runtime. No DELETE/DDL ni ampliación de grants de documentos/broker.

Las acciones sources.manage y sources.explore requieren además superusuario en backend;
no son delegables aunque se asignen sus strings por SQL. Cada preview pertenece a un
actor y scope/revisiones; los cursores de ejecución están ligados a su sesión. Otra
sesión válida del mismo actor puede leer resultados aún vigentes. Ni otro superusuario puede consultar sus observaciones.
La auditoría general usa causas fijas sin paths/nombres/motivos libres; el detalle de
administración queda en historia privada del origen.

Windows abre/enumera mediante handles relativos sin seguir reparse y comprueba acceso
efectivo de escritura en cada objeto. Linux requiere O_PATH/dir_fd, /proc, filesystem
admitido ro y mnt_id para rechazar submontajes. 9p/DrvFS de Docker Desktop se rechaza;
los positivos Linux usan un volumen nativo sintético. El adaptador falla cerrado si no puede probar sus condiciones.
Una bandera de configuración no declara el filesystem de solo lectura. Los errores no
conservan excepciones crudas. No se modifican ACL ni se hacen sondas de escritura.

Las transacciones SQL cortas serializan autorización, configuración, cupos y publicación
de observaciones; el I/O del origen queda fuera de ellas. Las continuaciones vuelven a
comprobar sesión, ámbito y revisión antes de responder. Los cursores son opacos y caducan;
la última continuación repetida no duplica conteos/filas. Tras reinicio se interrumpe la
ejecución, sin prometer reanudar un snapshot del disco. Leer resultados persistidos no
necesita que el dispositivo esté conectado, conservando autorización y configuración.

Presupuestos iniciales D06.6: páginas 20/100; pasos 1000 atributos/2 segundos cooperativos;
profundidad 128; un preview activo por actor/dos globales. Navegación mantiene hasta
dos cursores por actor/cuatro globales. Cuotas de payload JSON contabilizado:
64 MiB/preview y 512 MiB global, incluidos expirados retenidos. Selección, contadores y
observaciones cuentan. Al agotarse hay parcialidad/rechazo explícito; no hay purga automática.
No equivalen a límites físicos de PostgreSQL/WAL. Una syscall bloqueada puede superar el
presupuesto cooperativo; no se anuncia hard timeout.

## Uso y contrato

[Guía operativa](../origenes-preexploracion.md), [ADR aprobado](../decisions/0012-origenes-preexploracion.md)
y [OpenAPI estático](../api/F010B-openapi.json). Desde Ingreso, el superusuario abre
**Orígenes y preexploración**. El catálogo inicial de bindings está vacío: no se registran
raíces reales. Las vistas previas siguen abriendo sin consultar automáticamente las tablas
nuevas, necesarias solo al invocar estas acciones en un entorno migrado.

El cliente envía componentes de la raíz virtual en body JSON, nunca rutas del host/URL.
La serie opcional procede del mismo fondo y no se infiere de carpetas. Los códigos/posibles
duplicados se comparan solo bajo la convención filename_v1 explícita; por defecto el estado
es not_checked. Los duplicados se comparan dentro de la selección y el fondo autorizado.
Un nombre .pdf no acredita contenido válido; hashes y estructura PDF quedan false.
No hay botón de importación ni autorización IA en esta pantalla.

## Verificación y evidencia

Los casos de migración son aditivos sobre bases nuevas document_platform_test_<uuid>,
con TLS, conservadas y registradas privadamente; nunca init-db sobre la base real.

| Comprobación | Evidencia |
| --- | --- |
| Upgrade 0004→0005 y reprovisionamiento | Conserva documento, series/revisiones y contexto sintéticos; tablas nuevas inicialmente vacías, sin permisos asignados. Grants por columna y rechazo SQL de serie de otro fondo/bytes negativos. |
| Windows nativo | ACL efectiva RO, writable rechazado, hijo permisivo excluido, NTFS hardlinks y junction fuera de scope excluidos, identidad reemplazada, cierre de handles y presupuesto de profundidad. |
| Linux nativo aislado | Volumen nuevo ro/rw; O_PATH sin contenido; bind submount/alias del mismo st_dev, hardlinks, symlink y FIFO excluidos; cierre streaming y scopes. 9p/DrvFS rechazado. |
| HTTP + disco Windows + SQL TLS | Dos PDF sintéticos observados dentro del scope, vecino invisible, sin hash/estructura/códigos no confirmados; proveedor habilitado con clave ficticia sin incremento de documentos/jobs/outbox/ejecuciones/provider_calls. |
| Capacidad y spool | 5.007 candidatos en pasos de hasta 1.000, páginas SQL, replay del último paso sin duplicar, contabilidad UTF-8 exacta y agotamiento por preview/global incluyendo expirados retenidos. |
| Autoridad y concurrencia | Cuenta ordinaria con permisos mal asignados denegada antes del disco; otro superusuario no lee ni cancela el preview; CSRF/extras rechazados, sesión/revisiones revalidadas, revocación durante I/O no publica observaciones. Inicios/continuaciones concurrentes acotados y reactivación que solaparía otro fondo rechazada. |
| Caducidad y privacidad | 15 min de ejecución, 24 h desde creación, cancel/reinicio interrumpen y cierran; observaciones disponibles desconectado; binding cambiado invalida. Auditoría general sin motivo libre/path; duplicados distintos limitados al fondo. |
| React | 57 pruebas completas (14 nuevas), ESLint, Prettier, TypeScript y Vite correctos. Nombres hostiles como texto, cambios de versión preservan borrador, navegación vacía parcial y cierre con cancelación. |
| Calidad | Ruff y formato del backend; mypy en 77 módulos, pip check, JSON/OpenAPI, enlaces locales y propietarios Usuario comprobados. Un import de una prueba previa se reordena para Ruff, sin cambio funcional. |

La compilación se escribió en .local/test-runs/f010b-web-build-final, sin tocar frontend/dist.
Las pruebas no arrancan el ingreso/worker ni utilizan proveedor real. El arnés Linux usa
la imagen local de pruebas con --pull=never --network none, sin builds, red o despliegue.
Los volúmenes y contenedores nuevos llevan labels sintéticas y se conservan; no se purgan
volúmenes o bases. Evidencia privada bajo .local/f010b-checks: manifiestos Windows/Linux,
IDs/labels, scripts de reproducción, salida de backend y comparación de esquema real.

Resultado final de regresión backend: **363 passed, 6 skipped en 423,26 s**, con
RUN_PG_INTEGRATION=1, RUN_RABBIT_INGESTION=0 y RUN_LINUX_WORKER=0, -W error y basetemp nuevo.
Los 57 casos nuevos de backend están incluidos. Las seis omisiones corresponden a tres
integraciones de ingreso con broker, dos del worker piloto Linux y una AMQPS de procesamiento.
No se presentan como ejecutadas; Linux F010B se comprobó aparte con el arnés descrito.
El frontend completo obtuvo **57 passed**. Ruff/formato (121 archivos), mypy (77 módulos)
y pip check pasaron. Enlaces/JSON y diff sin errores; propietarios BIB-30\Usuario.

Comprobación real antes/después por TLS y transacción READ ONLY: mismo destino identificado
por hash privado, versión **0003_processing**, cinco tablas F010B ausentes. No se ejecutó
migración, inicializador, escrituras ni configuración de origen sobre el entorno real.
La configuración .env real y las migraciones históricas permanecen intactas.

Rama conservada e integración local autorizada en develop tras estas comprobaciones;
sin publicación, Git remoto, tags, imágenes nuevas ni activación de las funciones reales.

## Riesgos y pendientes

- Aplicar 0004/0005 a la base real y configurar fuentes reales requiere autorización posterior.
- Operar una única instancia API; cursores/iteradores son locales al proceso.
- Control operativo del árbol y evidencia de copia/reconexión siguen a cargo del operador;
  las observaciones no son snapshot atómico ni prueba de integridad de contenido.
- Decidir retención/purga antes de agotar el spool; caducar no libera cuota ni elimina PDF/auditoría.
- Red/UNC/SMB/NFS, despliegue institucional, importación y autorización IA quedan fuera de B.
