# F005 — Procesamiento documental con IA por API

- Estado: **propuesta consolidada; OpenAI elegido, aprobación técnica pendiente**.
- Fecha: 2026-11-26.
- Rama: `feature/procesamiento-ia`, desde `develop` (`07d9204`).
- Solicitud del responsable: agrupar más requisitos en una entrega y utilizar una
  API key en el `.env` para que el motor examine el documento y extraiga metadatos.
- Sustituye la división F005A/F005B propuesta, que no se llegó a implementar.
- [ADR 0009](../decisions/0009-procesamiento-ia-api-proposal.md).

## Resultado que se propone entregar

Reunir F005, F006 y la consulta/gestión de fallidos de F007 en una sola feature:
un caso de uso que recibe un trabajo admitido, analiza el PDF mediante el proveedor
OpenAI, valida metadatos configurables y publica el resultado completo con su
historial. El portal mostrará resultados y permitirá reprocesar o retirar fallidos.

La admisión por carpetas UFM de F004B se reutiliza. Un documento completado se mueve
a `success`; un fallo final conserva el PDF en `failed`. Extraer datos parciales,
recibir un HTTP 200 o publicar en RabbitMQ no bastan para declarar `success`.

**Límite operativo vigente:** Docker y la ejecución real de Celery Linux siguen en
la feature final, como indicó el responsable. Esta entrega desarrollará el motor,
su adaptador de tareas, persistencia e interfaz, con pruebas integradas sintéticas
en Windows. No habilitará un consumidor alternativo Windows ni procesará la cola
operativa automáticamente. Una prueba que invoque el caso de uso directamente no
se presentará como un worker Celery funcionando. Si se quiere adelantar el flujo
automático real, habrá que cambiar expresamente esa decisión de despliegue.

## Alternativas del motor

| Alternativa | Implicación | Propuesta |
| --- | --- | --- |
| PDF directo a una API multimodal | El proveedor recibe el documento y puede analizar texto e imágenes; requiere límites, costes y tratamiento de datos definidos. | Recomendada para el objetivo indicado, sujeto a proveedor. |
| Extraer OCR local y enviar texto | Solo se envía la capa de texto; el modelo no recibe la apariencia completa del documento. | Opción si el tratamiento de datos o las mediciones lo requieren. |
| Motor totalmente local | Requiere elegir modelo, recursos y operación local; no utiliza la API key propuesta. | Fuera de esta entrega. |

El responsable eligió **OpenAI** en esta conversación. Implementar solo ese
adaptador detrás de un puerto, con Responses API, entrada PDF y Structured Outputs.
Modelo inicial propuesto: `gpt-5.4-mini-2026-03-17`, configurable y capturado por
intento. Su selección es un punto de partida, sin afirmar calidad/coste medidos
para estos fondos. Gemini queda únicamente como alternativa documentada.

## Requisitos agrupados

| Bloque | Comportamiento y aceptación |
| --- | --- |
| Configuración y secretos | API key solo en `.env` ignorado, tipo secreto y excluida de respuestas/errores/logs; modelo explícito. Ningún `VITE_*` contiene credenciales. Activación deshabilitada hasta configurar proveedor/modelo/clave. |
| Entrada documental | PDF privado identificado por UUID/hash/fondo, protegido frente a cambios; mensajes solo con IDs. Conserva límite de ingreso de 100 MB. |
| Preparación por páginas | Comprobar límites del proveedor antes de enviar. Segmentar por páginas/tamaño cuando corresponda, registrar todas las páginas y recomponer evidencias. No omitir páginas ni truncar silenciosamente. Un límite no resoluble produce causa explícita. |
| Perfil por fondo | Prompt, tipos de fondo/documentales y campos tipados, versionados y administrados inicialmente por el superusuario. Capturar una versión inmutable por intento. Ejemplo UFM ficticio enlazado abajo. |
| Respuesta | Solicitar JSON según el esquema y validar localmente tipos, campos, límites y páginas de evidencia. Ausencias opcionales como null; datos obligatorios ausentes o respuesta inválida producen fallo. |
| Fiabilidad | Reclamo exclusivo por intento, lease con token de generación, recuperación de caídas y deduplicación de reentregas. No mantener transacciones abiertas mientras se espera a la API. |
| Resultados | Publicar metadatos solo al completar validación, persistencia y movimiento recuperable. Guardar modelo, perfil/prompt/versiones, hash del PDF y consumo que informe la API. |
| Fallidos | Causa y etapa estables; reintentar crea otro intento del mismo documento, conserva el anterior. Retirar exige actor/fecha/motivo y mantiene PDF/historia. |
| Portal React | Listas de procesados/fallidos, detalle de metadatos y evidencia por página, historial y acciones con sus permisos; sin visor público ni nueva API de carga. |
| Auditoría | Acciones de configuración, ejecución, reintento y retirada con actor/fondo/fecha/motivo; nunca contenido documental, prompt completo ni errores crudos del proveedor. |

## Metadatos y validación

[Perfil UFM de ejemplo](../examples/ufm-metadata-profile.example.json), exclusivamente
para revisión: título, tipo documental, fecha, personas, instituciones, asunto,
idioma y resumen. Son campos propuestos, no un esquema institucional ya aprobado.
El código y fondo canónicos proceden del sistema y no se aceptan del modelo.

El perfil define campos y tipos soportados, obligatoriedad, longitudes máximas
y categorías permitidas. La definición genera el esquema solicitado y el validador
local. La primera versión no ejecutará código, plantillas ni esquemas arbitrarios.
El documento se trata como datos no confiables: no puede cambiar instrucciones,
habilitar herramientas, elegir endpoints ni pedir acceso a otros documentos.
Las páginas citadas deben existir; una cita válida en rango no demuestra por sí
sola que el valor sea correcto. No se promete exactitud absoluta de la IA.

Un PDF sin capa OCR podrá analizarse visualmente si el modelo lo soporta; deja de
aplicarse la política F005A de fallar solo por no tener texto local. Un documento
ilegible, rechazo del proveedor, esquema incumplido o metadatos obligatorios
ausentes termina con causa específica, sin publicar parciales como válidos.

## Persistencia y permisos propuestos

Migración aditiva `0003_processing`, sin DROP/reset ni aplicación automática:

- `processing.profiles` y asignación activa por fondo: versiones inmutables.
- `processing.executions`: un registro por trabajo de ingreso, perfil/modelo, estado
  de ejecución, lease, generación y timestamps. Separar estado del procesamiento
  del estado de publicación de `ingestion.jobs` para preservar el historial actual.
- `processing.provider_calls`: fragmento/hash, estado de llamada, IDs técnicos y
  consumo; sin PDF, prompt, cuerpos HTTP ni claves. Distinguir resultado desconocido.
- `processing.results`: resultado validado por intento; solo visible tras completar.
- `processing.locations` y `processing.file_moves`: ubicación actual y movimientos
  recuperables por documento. Conservar inmutables código/hash de ingreso.
- `processing.failures`: elegibilidad de reintento/retirada con historial y razón.
  Diferenciar fallo de admisión sin documento canónico y fallo de procesamiento;
  no permitir que reintentar eluda la unicidad del código.

Concesiones limitadas por tabla/operación; eventos/resultados/versiones append-only
para runtime, sin DELETE/TRUNCATE/administración. El diseño detallado se verificará
con pruebas SQL negativas antes de aplicar migración/grants a la base principal.

Usar permisos existentes más fondo autorizado: `documents.read` para listados,
`documents.content.read` para valores/evidencias, `failed.read`, `failed.retry`,
`failed.dismiss` y `audit.read`. Solo el superusuario gestiona perfiles inicialmente.
Revocar el permiso o fondo debe impedir nuevas ejecuciones/acciones autorizadas;
los resultados ya generados no se borran. Revalidar antes de cada envío externo.

## Fallos, llamadas y recuperación

- Límites iniciales propuestos: concurrencia 1; timeout por llamada 120 segundos;
  fragmentos de hasta 10 000 000 bytes y 25 páginas; máximo 20 fragmentos y
  24 llamadas totales por intento, incluyendo reintentos/consolidación;
  `max_output_tokens=8192` por llamada. Validar todo el plan antes del primer envío.
  Si no cabe una página o se excede el presupuesto de llamadas/páginas, fallar
  explícitamente sin enviar un documento incompleto. Son límites configurables
  de pruebas, no garantía de coste monetario ni de admitir automáticamente 5 000 páginas.
- Reintentos transitorios centralizados y limitados: propuesta máximo 3 ejecuciones
  de llamada cuando el proveedor confirma rechazo transitorio o no se envió contenido.
  Respetar Retry-After con límite, sin multiplicarlo con reintentos ocultos del SDK.
- Un timeout tras enviar contenido puede haber sido facturado. Registrar
  `provider_outcome_unknown`; no repetir automáticamente sin poder reconciliar.
  La idempotencia local no garantiza una sola facturación externa.
- Rechazo, contenido ilegible, esquema inválido, credenciales rechazadas o cuota
  agotada tienen causas diferenciadas; no hacer bucles de reintento.
- Pausar/detener el lote conserva el comportamiento de admisión ya aprobado.
  No purga la cola ni cancela una petición externa iniciada. Parada de worker
  Linux y recuperación de mensajes se verificarán en la feature final.
- Caídas entre resultado/movimiento/publicación deben reconciliarse por hash e
  intención persistida. Un worker antiguo no puede publicar después de perder lease.

## TLS y tratamiento externo

HTTPS verificado al proveedor y TLS verificado a PostgreSQL/RabbitMQ. No permitir
endpoints arbitrarios editables desde el perfil, redirects que expongan la clave
ni desactivar validación de certificado/hostname. La CA local no reemplaza la
validación pública del proveedor. Limitar las credenciales del proveedor al proyecto.

OpenAI está elegido. Propuesta de envío: `POST https://api.openai.com/v1/responses`,
PDF de cada fragmento en línea (base64), `store=false`, sin background, herramientas,
Files API, URLs públicas de documentos ni conversaciones persistentes. Usar SDK
oficial con sus reintentos desactivados y orquestación centralizada del presupuesto.

## RabbitMQ y grants concretos propuestos

Añadir cola durable `document_platform.failed` al exchange directo existente,
con routing key homónima. Notificaciones solo con IDs/causa estable; PostgreSQL
conserva la elegibilidad e historia. Retirar/reintentar cambia esa elegibilidad,
no purga mensajes ni borra PDF.

Para el productor existente, ampliar únicamente configure/write a
`^document_platform[.](integration|tasks|processing|ingestion_test|failed)$`.
Read permanece `^document_platform[.](integration|tasks|ingestion_test)$`:
la API/ingreso no obtiene consumo de processing/failed. Pruebas sintéticas usan
solo ingestion_test. Conservar contraseñas, colas, mensajes y CA existentes.
El rol consumidor y sus credenciales/grants de producción se aprovisionarán con
el worker Linux en la feature final; no habilitar un consumidor Windows.

En SQL, perfiles/versiones y resultados: SELECT/INSERT; asignaciones, ejecuciones,
llamadas, ubicaciones, movimientos y elegibilidad: SELECT/INSERT/UPDATE;
auditoría/eventos: SELECT/INSERT. Sin UPDATE de código/hash canónicos ni DELETE
sobre contenido/historia. La migración y estos grants se consultan como parte de
esta propuesta; todavía no se han aplicado.

## Archivos previstos

- `backend/src/document_platform/{domain,application}/processing/`: contratos y casos de uso.
- `backend/src/document_platform/infrastructure/{ai,persistence,storage,messaging}/`: adaptadores.
- `backend/src/document_platform/api/processing.py`, `main.py` y composición del runtime.
- `backend/src/document_platform/config.py`, `.env.example`, `identity_admin.py` y
  `backend/migrations/versions/0003_processing.py`.
- `frontend/src/pages/`, cliente API, navegación y componentes existentes.
- Pruebas backend/frontend, fixtures generadas, instantánea OpenAPI y guías de operación.
- Este registro, ADR, requisitos, arquitectura y preguntas pendientes.

## Evidencia requerida antes de integrar

1. Pruebas de contrato con proveedor HTTP simulado, sin servicios de pago ni documentos reales.
2. Flujo sintético con PostgreSQL y RabbitMQ TLS: ingreso, mensaje, invocación del
   handler desde arnés de pruebas, metadatos, movimiento y consulta. No acreditará Celery Linux.
3. Duplicados, reentregas concurrentes, expiración de lease, caída antes/después de
   cada efecto, timeout ambiguo y recuperación sin metadatos parciales publicados.
4. Segmentación: cobertura exacta de páginas, límites y agregación; salida inválida,
   vacía, rechazada, inventada o con citas fuera de rango.
5. Permisos/fondos por HTTP directo y SQL, revocaciones, CSRF y ausencia de secretos/contenido en logs.
6. Reprocesar/retirar con actor/motivo/fecha, conservando archivos e historial.
7. Ruff, formato, mypy, regresión backend y frontend, build y revisión visual HTTPS.

## Estado real y decisiones pendientes

Se preparó la propuesta, no el motor. No se ha enviado ningún PDF, usado una API key
ni cambiado base, permisos o servicios. La propuesta F005A anterior se conserva
como antecedente, sustituida sin implementar.

Proveedor resuelto: OpenAI. Pendiente aprobar juntos esquema/grants, límites y
tratamiento propuestos, perfil inicial editable y alcance del portal. El permiso
para probar documentos reales o consumir servicios de pago no se presume de las
pruebas simuladas. La cuenta y controles de tratamiento real requieren verificación.
La elección Docker final no se vuelve a consultar ni se altera implícitamente.

## Configuración de referencia prevista

```dotenv
APP_AI_ENABLED=false
APP_AI_PROVIDER=openai
APP_AI_MODEL=gpt-5.4-mini-2026-03-17
APP_AI_API_KEY=
```

La clave se pasará explícitamente desde Settings al cliente; no depender del
nombre de variable que el SDK lea automáticamente. Esto es documentación: aún no
se ha modificado `.env` ni `.env.example` ni se han instalado dependencias.
