# Manual técnico

## Actualización F010A — 2026-12-01

[Series y contexto administrativo](series-contexto.md) incorpora catálogo por fondo
e historial de correcciones. Solo el superusuario crea/renombra/desactiva series
y corrige datos administrativos; la identidad vigente se conserva.
La implementación se verifica en bases sintéticas. **La base real y el piloto
no se han migrado**; las funciones nuevas requieren esquema F010A en su entorno.
Esta actualización no incorpora revisión/aprobación descriptiva ni procedencia externa.

Guía base del 2026-11-30. Referencia para mantener la aplicación y preparar una
inducción. La operación institucional, datos sensibles y nuevas integraciones
conservan sus decisiones pendientes. El piloto utiliza únicamente datos ficticios.

## Componentes y recorrido

React/TypeScript/Vite genera activos estáticos que sirve FastAPI por HTTPS.
PostgreSQL guarda usuarios, ámbitos, perfiles, documentos, intentos, resultados,
movimientos y auditoría. RabbitMQ/Celery transporta trabajos; un proceso de ingreso
admite PDF y otro worker analiza documentos. Son procesos de una aplicación modular.

~~~mermaid
flowchart LR
    Portal[Portal React] -->|HTTPS| API[FastAPI y autorización]
    API -->|TLS| DB[(PostgreSQL)]
    Inbox[Carpetas por fondo] --> Ingreso[Ingreso y publicación]
    Ingreso -->|AMQPS| Cola[RabbitMQ]
    Cola --> Worker[Worker Celery Linux]
    Worker -->|HTTPS verificado| IA[Adaptador OpenAI]
    Worker -->|TLS| DB
    Worker --> Archivos[Movimientos a success o failed]
~~~

El esquema validado y el perfil capturado acompañan al intento. El mensaje
de cola transporta identificadores, no PDF, prompts o credenciales. Outbox,
leases, hashes y registro de movimientos permiten recuperaciones y evitan publicar
artefactos parciales como resultados completos.

## Mapa del código

| Pregunta | Archivo o directorio |
| --- | --- |
| ¿Dónde empieza la aplicación? | [main.py](../backend/src/document_platform/main.py) y [__main__.py](../backend/src/document_platform/__main__.py). |
| ¿Dónde se definen variables y límites? | [config.py](../backend/src/document_platform/config.py), [.env.example](../.env.example) y [Compose](../docker-compose.pilot.yml). |
| ¿Dónde está la interfaz de resultados? | [Processing.tsx](../frontend/src/pages/Processing.tsx) y [ProcessingDetail.tsx](../frontend/src/pages/ProcessingDetail.tsx). |
| ¿Qué recibe la API? | [api/processing.py](../backend/src/document_platform/api/processing.py) y [api/ingestion.py](../backend/src/document_platform/api/ingestion.py). |
| ¿Quién verifica permisos y fondo? | [application/processing/service.py](../backend/src/document_platform/application/processing/service.py), servicios de identidad e ingreso. |
| ¿Quién orquesta el análisis? | [application/processing/engine.py](../backend/src/document_platform/application/processing/engine.py), método process. |
| ¿Dónde se forma la petición real? | [infrastructure/ai/openai.py](../backend/src/document_platform/infrastructure/ai/openai.py), método analyze y constante SYSTEM. |
| ¿Dónde se bloquea un consumo sin aprobación? | [infrastructure/ai/pilot.py](../backend/src/document_platform/infrastructure/ai/pilot.py) y [pilot_worker.py](../backend/src/document_platform/pilot_worker.py). |
| ¿Dónde están el esquema y su validador? | [domain/processing/models.py](../backend/src/document_platform/domain/processing/models.py). |
| ¿Dónde está el perfil inicial? | [domain/processing/defaults.py](../backend/src/document_platform/domain/processing/defaults.py). |
| ¿Dónde se guardan resultados/versiones? | [persistence/processing.py](../backend/src/document_platform/infrastructure/persistence/processing.py), processing_state.py y processing_moves.py del mismo directorio. |
| ¿Dónde se mueven y preparan PDF? | [storage/intake.py](../backend/src/document_platform/infrastructure/storage/intake.py) y [storage/processing.py](../backend/src/document_platform/infrastructure/storage/processing.py). |
| ¿Dónde se componen adaptadores? | [processing_runtime.py](../backend/src/document_platform/processing_runtime.py) e ingestion_runtime.py. |
| ¿Dónde están los comandos del piloto? | [scripts/pilot.py](../scripts/pilot.py), pilot_assets.py y [pilot_cli.py](../backend/src/document_platform/pilot_cli.py). |
| ¿Qué pruebas respaldan el recorrido? | [backend/tests/processing/](../backend/tests/processing/) y las fichas de feature. |

SYSTEM protege el contrato técnico. El prompt de evaluación se cambia en Perfiles,
no editando el adaptador en cada prueba. El archivo de texto sirve de borrador;
la versión activa reside en PostgreSQL.

## Consultas, reportes y evidencia de ejecución

Las rutas existentes incluyen:

~~~text
GET /api/v1/processing/fonds/{fonds_id}/documents
GET /api/v1/processing/documents/{document_id}
GET /api/v1/processing/documents/{document_id}/results/{job_id}
~~~

Requieren sesión HTTPS. El contenido exige documents.content.read y ámbito por
fondo; listar estados no concede lectura del contenido. Las lecturas y cambios
de perfiles pasan por los casos de uso y su auditoría. La paginación admite
hasta 100 registros por petición. Las rutas públicas de Swagger están deshabilitadas.

El resultado incluye fields y warnings; cada campo tiene value y pages.
Código, fondo, intento, perfil/modelo y uso se consultan con su contexto, en vez
de pedir al modelo que los vuelva a inventar. Las tablas principales son
ingestion.documents/jobs/events y processing.profiles/executions/provider_calls/
results/locations. Un resultado solo se devuelve como válido tras la validación completa de los
metadatos y la confirmación del movimiento final.

La exportación puntual F008D se obtuvo mediante estos endpoints con la cuenta
autorizada. No añadió una API de reportes ni permisos nuevos. El JSON conserva
los tipos; el Excel presenta listas de forma legible y conserva páginas e IDs.
Los textos se tratan como datos, evitando fórmulas interpretables en la exportación.
El exportador masivo del producto necesita su diseño y aceptación en F009.

## Qué puede configurarse

| Ajuste | Dónde | Aplicación |
| --- | --- | --- |
| Instrucciones y campos | Portal, Perfiles por fondo | Nueva versión; no cambia resultados anteriores. |
| Vocabulario y obligatoriedad | Editor de campos | Validación coherente con instrucciones. |
| Fondos y acceso | Portal, Ingreso y Usuarios | Verificado en backend por acción y fondo. |
| Clave IA | APP_AI_API_KEY del .env | Recrear el worker autorizado; nunca compilarla en frontend/imagen. |
| Modelo | APP_AI_MODEL | Fuera del piloto según capacidades verificadas; el piloto fija su snapshot. |
| Límites de llamadas, fragmentos, salida y tiempos | APP_AI_* validado y Compose | Solo llegan al contenedor las variables mapeadas expresamente. |
| Raíz de archivos | APP_STORAGE_ROOT y montaje | Cambiar una ruta no migra datos ni historia existentes. |
| Sesiones y bloqueo | APP_AUTH_* | Ajuste operativo con revisión de seguridad; no usarlo para eludir un bloqueo. |
| PostgreSQL/RabbitMQ/TLS | .env y archivos protegidos | Cambio de infraestructura coordinado y verificado. |

Modificar .env no altera procesos ya iniciados. Los contenedores se recrean para
leer variables; una variable no mapeada por Compose no llega al servicio. Los
guardas del piloto siguen aplicándose aunque se cambie una variable local.
Los cambios de esquema, alcance o seguridad requieren la consulta del proyecto.

## Escalabilidad y proveedores

La separación API, ingreso y worker y la cola persistente permiten ampliar la
capacidad por etapas. La implementación actual usa locks de base y almacenamiento
para serializar el procesamiento. Añadir workers no prueba paralelismo ni mayor
rendimiento. Antes de escalar hay que medir cuotas del proveedor, disco, PDF,
latencia, memoria, concurrencia, outbox y recuperación, manteniendo ámbitos.

Provider en application/processing/ports.py es el contrato del motor y
processing_runtime.py compone la implementación. Esto permite otro adaptador
sin reescribir la interfaz ni los casos de uso. Actualmente ai_provider solo
admite openai, la URL es fija y el identificador de modelo no admite barras.
OpenRouter no es todavía una opción intercambiable por .env.

OpenRouter documenta una API compatible con el SDK de OpenAI, incluida Responses,
pero la compatibilidad de Structured Outputs varía por endpoint/proveedor.
Una futura integración debe verificar PDF/visión, esquema estricto, normalización
de errores/uso, política de reintentos, precios y proveedor efectivo. El enrutamiento
y la retención de datos forman parte de la decisión de seguridad; no habilitar
fallbacks hacia proveedores distintos sin aprobarlos.

Fuentes consultadas el 2026-11-30: [OpenRouter Quickstart](https://openrouter.ai/docs/quickstart),
[Structured Outputs](https://openrouter.ai/docs/guides/features/structured-outputs) y
[retención por proveedor](https://openrouter.ai/docs/guides/privacy/provider-logging).
No se configuró ni consumió OpenRouter.

## Fondos y referencias futuras

La separación por fondo ya existe en almacenamiento, perfiles y permisos.
Un índice futuro puede aplicar particiones o filtros de ámbito; elegir esa forma
física es una decisión pendiente. Fondo y clasificación son conceptos distintos:
una semejanza temática no debe mover procedencia ni ampliar permisos.

F009 propone recuperar referencias curadas con filtros previos de ámbito y
contrastar pocas fichas. El parecido no es probabilidad de acierto. No hay
pgvector, corpus de referencias ni índices administrados operativos todavía.
Consultar [la propuesta](features/F009-clasificacion-archivistica-proposal.md).

## Operar y verificar

Usar PowerShell con la cuenta Usuario y Docker Desktop Linux. Comandos en
[pilot-linux.md](pilot-linux.md). status y describe son consultas; build y up
preparan servicios, sin iniciar el worker de pago. approve y start-paid son
operaciones económicas explícitas y requieren la autorización concreta vigente.

El selector --code admite PILOT001 y PILOT002. PILOT002 conserva el mismo contenido
ficticio para la comparación solicitada. Cada autorización sigue vinculada a un
intento/hash/perfil/modelo, una página, máximo 1 MB, una llamada y salida hasta 4 096.
El registro global de reservas conserva la primera intención: para la segunda se
necesita un presupuesto acumulado de al menos USD 2, dentro de USD 5. Eso no es
un cargo real de USD 2.

Las pruebas automatizadas usan FakeProvider. La ficha [F008D](features/F008D-evaluacion-induccion.md)
distingue pruebas, preparación y envío real. El worker de pago permanece detenido
hasta la autorización. No purgar datos, colas o volúmenes para repetir una evaluación.

## Dónde consultar las decisiones

[Requisitos](requirements.md) registra acuerdos; [preguntas pendientes](open-questions.md),
lo que falta decidir. [architecture.md](architecture.md) detalla componentes.
[docs/decisions](decisions/) conserva ADR con estado aprobado o propuesto, y
[docs/features](features/) sus archivos, límites, comprobaciones y evidencia.

ADR 0007 recoge React; 0005, cuentas locales; 0006, ingreso; 0009, OpenAI;
0011, excepción del piloto Linux. ADR 0010 conserva propuesta archivística.
El nombre histórico de un archivo terminado en proposal no reemplaza su estado
de aprobación indicado dentro del documento.

## Orígenes y preexploración F010B

D06 está aprobada; [provisionamiento, solo lectura y cuotas](origenes-preexploracion.md).
Las nuevas tablas y grants se verifican solo en bases sintéticas. La base real no está
migrada ni tiene orígenes registrados. Un despliegue posterior necesita autorización
para aplicar esquema/configuración real, sin repetir las decisiones D06 ya aprobadas.
