# Arquitectura actual

## Aplicación modular local

Un paquete Python contiene API, dominio, casos de uso y adaptadores. Windows ejecuta
FastAPI HTTPS, PostgreSQL nativo TLS y RabbitMQ AMQPS. React/TypeScript se compila y
sirve desde la API; no existe un servidor Node operativo ni otro backend web.
F004B añade un proceso independiente de ingreso/validación/publicación. El worker
Celery Linux del [piloto F008](pilot-linux.md) se ejecuta en un Compose aislado,
verificado en F008B con proveedor simulado y TLS. F008C completó una inferencia
real ficticia autorizada; F008D prepara su comparación sin consumir todavía. El despliegue institucional sigue en
FINAL. F005 implementa el motor OpenAI, perfiles, resultados y fallidos con un arnés
sintético; no hay consumidor documental automático en Windows.

```mermaid
flowchart LR
    Browser[Portal React] -->|HTTPS| API[FastAPI]
    API --> UC[Casos de uso y autorización]
    UC -->|TLS verify-full| PG[(PostgreSQL)]
    Runner[Proceso de ingreso] -->|TLS verify-full| PG
    Runner --> Files[Almacenamiento privado por fondo]
    Runner --> Child[Parser limitado]
    Runner -->|AMQPS y confirmación| Rabbit[RabbitMQ]
    PG --> Outbox[Outbox persistido]
    Outbox -. recuperación .-> Runner
```

## Evolución incremental prevista — 2026-12-01

El [diagnóstico F010](features/F010-evolucion-incremental.md) contrasta estos flujos
con el código y contiene el mapa de archivos, brechas y entregas. No añade
componentes en ejecución: API, proceso de ingreso y worker siguen perteneciendo
a la misma aplicación modular.

Actualmente los lotes parten de incoming administrado por fondo y su descubrimiento
es plano. La admisión crea documento, trabajo y outbox; todavía no existe un origen
externo operativo ni importación persistente. F010B añade exploración/preexploración
de metadatos verificada únicamente con fuentes/bases sintéticas. No existe un consentimiento
backend independiente de IA para esa futura importación. El worker usa la copia
administrada; desconectar un origen externo después de una copia correcta no debería
ser una dependencia del procesamiento, pero esa importación aún debe implementarse.

F010A incorpora series relacionales y revisiones de contexto administrativo, con
migración probada en bases sintéticas y aplicación real pendiente.
No hay todavía visor PDF, corrección/aprobación descriptiva ni exportador Excel
operativos. El perfil general por fondo, su definición JSONB y
la validación de resultados ya existen y se reutilizan. Las propuestas de F009 de
perfiles por tipo e índices vectoriales quedan diferidas. Nuevos contratos,
migraciones y permisos se concretarán por entrega; no se alteran los históricos
ni el significado de success.

## Series y contexto administrativo F010A

[Implementación y evidencia](features/F010A-series-contexto-administrativo.md):
tres tablas append-only en ingestion, FK del mismo fondo, versiones esperadas y
auditoría transaccional. Solo el superusuario muta catálogo/contexto; la lectura usa
documents.read + fondo sin ampliar el permiso de contenido. La identidad admitida
permanece inmutable y no se crean trabajos IA por corregir contexto.
Las versiones antiguas de perfiles/resultados siguen legibles; las nuevas
configuraciones no pueden declarar campos administrativos como autoridad IA.
La base real no se ha migrado. [Modelo, uso y SQL](series-contexto.md).

## Orígenes y preexploración F010B

[Implementación y evidencia](features/F010B-origenes-preexploracion.md). La API compone
un SourceService por proceso, con repositorio SQL privado y adaptador de disco de solo
lectura. No reutiliza el runner de ingreso ni dispone de puerto de proveedor IA.
El operador provisiona un binding privado; el superusuario registra origen y scopes.
Cada scope expone una raíz virtual del mismo fondo. El cliente envía componentes JSON,
nunca una ruta absoluta. Las dos acciones sources.manage/explore no son delegables.

El recorrido usa handles relativos y atributos. Las syscalls son cooperativas: 2 s
es presupuesto entre llamadas, no timeout garantizado de un disco bloqueado. PostgreSQL
conserva selecciones/observaciones privadas con cuotas; los iteradores y cursores viven
en una instancia API. Tras reinicio se interrumpe la ejecución, sin intentar reanudar
un snapshot inexistente. La lectura conserva hasta 24 h desde creación y nunca admite
acceso de otro actor. No desplegar varias instancias API para este mecanismo.

Autorización/revisiones antes y después del I/O; ningún bloqueo SQL durante el acceso
al disco. Cambio de scope/binding o revocación invalida cursores. Los nombres y motivos
libres no pasan a auditoría general. No hay borrado automático del spool: expiración
no libera cuota; bytes JSON contabilizados no son un límite físico de índices/WAL.
La allowlist inicial está deshabilitada y la base real sigue sin 0004/0005.
[Provisionamiento y límites](origenes-preexploracion.md).

## Responsabilidades

| Módulo | Responsabilidad |
| --- | --- |
| `__main__.py`, `main.py` | Componer y arrancar HTTPS sin proxy de confianza ni credenciales administrativas. |
| `identity_runtime.py`, `ingestion_runtime.py`, `source_runtime.py` | Composición de identidad/ingreso/orígenes; CLI de operación y depósito. |
| `config.py` | Ajustes validados y `.env` literal con errores sin secretos. |
| `api/` | Contratos HTTP, cookies, Origin/CSRF y errores públicos; sin decisiones de negocio. |
| `domain/`, `application/` | Identidad, reglas, permisos/ámbitos, lotes y orquestación mediante puertos. |
| `infrastructure/persistence/` | SQL parametrizado, unidad de trabajo, TLS e historia persistente. |
| `infrastructure/storage/`, `pdf_probe.py` | Movimiento sin reemplazo, identidad/hash y parser en hijo limitado. |
| `infrastructure/messaging/` | AMQPS, probe y productor Celery JSON con confirmaciones. |
| `identity_admin.py`, migraciones | Aprovisionamiento explícito, fuera del arranque API. |
| `frontend/` | Interfaz, cliente HTTPS del mismo origen y compilación, sin secretos. |
| `scripts/` | Preparación e integración local reproducibles bajo Usuario. |

## Transacciones y autorización

La fábrica compone colaboradores explícitos y no conecta al importar módulos.
Sesiones opacas almacenadas como hashes, cookies Secure/HttpOnly/SameSite y CSRF.
Sesión, acción y ámbito se verifican con la mutación y auditoría en la misma unidad
de trabajo. Un bloqueo transaccional serializa revocaciones/administración y evita
actuar con permisos obsoletos. No se mantiene mientras se parsea o espera al broker.

El superusuario administra cuentas/fondos/concesiones. Una cuenta ordinaria combina
permiso y fondo; filtros e IDs se comprueban también ante HTTP directo. Auditoría
con fondo queda filtrada por alcance. El superusuario no recibe administración SQL/host.

El rol SQL runtime no crea esquemas/tablas ni altera historia. Documentos y claves de
fondos son inmutables para ese rol; eventos/auditoría permiten SELECT/INSERT. La
migración aditiva 0002 y grants se aplican explícitamente, sin DROP/reset automático.

## Archivos, ejecución y mensajes

Una raíz privada/volumen, carpetas por fondo y nombres internos UUID. `.part` no
participa en lotes. El depósito verifica y publica sin sobrescritura; el ingreso
registra intención antes de mover y reconcilia ubicación/identidad después de caídas.
Un código global único impide otra ingestión canónica; el omitido se conserva.

Cada lote captura candidatos. Pausar/detener dejan terminar la admisión iniciada;
la parada conserva pendientes para otro lote. Un bloqueo asesor separado impide
pasos simultáneos de dos procesos en la misma base. Cerrar el navegador no afecta
el procesamiento de comandos persistidos.

Validación estructural sin extracción/renderizado en hijo con límites de tamaño,
páginas, memoria/CPU y plazo propio; el padre mantiene además su timeout. Son límites
verificados, no certificación antimalware ni aislamiento del futuro despliegue.

Documento/intento/evento/outbox se guardan juntos; el sistema de archivos tiene su
propio registro recuperable. El productor confirma mensajes Celery v2 persistentes
con IDs/versiones, sin PDF, texto, prompts, secretos ni rutas absolutas. Un fallo
conserva publicación pendiente; una caída tras publicar puede repetir el mismo ID.
El futuro consumidor debe ser idempotente. `En cola` no es metadatos completos.

El productor puede declarar/bind/publicar únicamente en las entidades aprobadas;
no tiene read de la cola operativa. Pruebas aisladas usan ingestion_test y conservan
mensajes desconocidos. No se ejecuta un worker Celery Windows ni se purgan colas.

## Límites de confianza

API loopback por HTTPS, SQL verify-full y AMQPS con cadena/hostname. La red interna
no sustituye TLS. La CA de desarrollo existente está autorizada en Usuario
CurrentUser\Root, sin confianza de máquina; el arranque no instala ni renueva raíces.

Secretos en `.env` ignorado, claves en `.local` protegido y datos fuera de Git/build.
Los archivos nuevos pertenecen a Usuario. El responsable declara cifrado actual;
no es verificación técnica del host, respaldos o volúmenes Linux futuros.
PKI institucional/renovación, retención y despliegue final siguen pendientes.

[Ingreso UFM](ingestion-local.md), [identidad](identity-local.md),
[ADR 0006](decisions/0006-ingestion-operation-proposal.md) y
[ADR React](decisions/0007-react-portal.md) completan el detalle operativo.

## Procesamiento F005 aprobado el 2026-11-26

[F005](features/F005-procesamiento-ia-proposal.md) añade perfiles inmutables,
ejecuciones con lease, registro de llamadas, resultados, ubicaciones/movimientos,
fallidos y outbox en el esquema aditivo processing (migración 0003). La API compone
consultas y comandos; el handler se compone aparte y no conecta al importar.

El motor serializa ejecuciones mediante bloqueos PostgreSQL y de archivo. Cada
petición externa tiene intención confirmada; la transacción se cierra antes de
esperar la red. La recuperación distingue respuesta completada, rechazo y resultado
desconocido. Token de lease y revalidación de permisos protegen cambios de estado
y nuevos envíos. Un resultado permanece oculto hasta confirmar el movimiento.

La preparación PDF usa un hijo con límites de memoria/CPU/plazo y comprueba cobertura
completa y hashes antes de enviar. Los fragmentos y respuestas normalizadas están
en artefactos privados, fuera de Git y del servidor estático. El adaptador OpenAI
usa un endpoint HTTPS fijo, SDK sin reintentos, PDF en línea y Structured Outputs;
la aplicación valida tipos, límites y páginas de evidencia. No ejecuta herramientas.

El portal usa los permisos existentes y fondo: documents.read, documents.content.read,
failed.read/retry/dismiss. Solo el superusuario gestiona perfiles. Las acciones y
versiones mantienen auditoría; reprocesar crea otro intento del mismo documento.

El ingreso publica también notificaciones y reintentos persistidos, sin analizar
ni consumir documentos. El productor incorpora configure/write de failed y conserva
sus permisos de lectura anteriores. Las pruebas AMQPS usan ingestion_test, sin
purga ni consumo operativo. El registro de tarea rechaza Windows; ciclo de vida,
ACK/redelivery y consumidor Linux se verificaron con FakeProvider en F008B; la integración
institucional completa continúa en FINAL.

[ADR 0009](decisions/0009-procesamiento-ia-api-proposal.md) y
[operación local](processing-local.md) detallan tratamiento, límites y configuración.
