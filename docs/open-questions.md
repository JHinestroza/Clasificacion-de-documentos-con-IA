# Preguntas y decisiones pendientes

Actualización 2026-11-26: F008 adelanta el piloto aislado Docker/Linux con un PDF
ficticio y techo USD 5. Las referencias históricas a FINAL conservan el despliegue
institucional; la excepción y el bloqueo económico se describen al final.

Actualizado: 2026-12-01. Cerrar cada decisión antes de implementar la feature afectada.

## Próximas decisiones para la evolución incremental

El [diagnóstico F010](features/F010-evolucion-incremental.md) aplica el prompt maestro
como especificación general. Perfil general configurable, orígenes de solo lectura
y exclusión inicial de RAG/vectores/OpenRouter son la dirección recibida. F009 y
ADR 0010 conservan valor como antecedentes propuestos, con ese alcance actualizado.

El responsable aprobó **D04 y D05** el 2026-12-01: solo el superusuario administra
series y corrige contexto; conservar identidad vigente y probar migración en una
base sintética, sin aplicarla aún a la real. [Implementación F010A](features/F010A-series-contexto-administrativo.md).
D01/D02 siguen compatibles con las reglas actuales para esta entrega. Su eventual
revisión, D03 del inventario general y D06 de orígenes se concretan antes de las
funciones que dependan de ellas; no bloquean F010A ni requieren repetir su aprobación.

El [contrato F010B](features/F010B-origenes-preexploracion-proposal.md) desglosa D06
en seis decisiones todavía pendientes:

| Decisión | Propuesta para revisar antes de implementar |
| --- | --- |
| D06.1: responsables y acciones | Inicialmente solo superusuario para administrar y explorar/preexplorar; dos acciones separadas sources.manage/sources.explore, no heredadas de documents.read ni processing.start. La restricción previa de series/contexto no aprueba automáticamente orígenes. |
| D06.2: copia y ámbitos | Identificar copia de trabajo y subárboles por fondo; cada scope tiene raíz virtual y no expone padres/hermanos. Definir etiquetas y ubicaciones autorizadas reales mediante configuración privada, no rutas del navegador. |
| D06.3: binding y solo lectura | Operador provisiona raíz permitida; superusuario autoriza/revincula con evidencia y motivo. Propuestos volúmenes locales de solo lectura, sin confiar solo en letra/montaje ni habilitar recursos de red por inercia. |
| D06.4: entradas inseguras | Rechazar enlaces/reparse/especiales y submontajes no autorizados; propuesta inicial conservadora para hardlinks. Registrar exclusiones y límites sin presentarlos como PDF validado ni cobertura completa. |
| D06.5: vida de la preexploración | Temporal: repetir recorrido tras reinicio/cursor de ejecución vencido; lectura privada aún vigente puede emitir cursor nuevo. Decidir 15 min frente a 24 h, soporte/retención de metadatos y no confundir caducidad con purga. |
| D06.6: presupuestos | Límites también para listar un nivel: página/paso, memoria, profundidad y concurrencia, más cuotas de metadatos por preview/global incluso expirados retenidos. Medir; al agotarse, parcialidad/rechazo explícito sin máximo artificial por fondo. |

Esta entrega de F010B es documental: no ejecuta conexiones, migraciones, recorridos
de discos operativos ni inferencias. Mantener la base real sin cambios sigue vigente.

| Entrega afectada | Decisión y criterio para avanzar |
| --- | --- |
| F010A: identidad, D01–D03 | Resolver alcance global/fondo, comparación/grafía y alcance de la convención nombre→código, ya expresada para CAB01/CAB02 y el ejemplo ACTA; concretar No. Documento en el inventario general. Recomendación provisional: clave vigente y literal separado; no inferir grafía histórica ni sanitizar códigos incompatibles. CAB001 y prefijos variables ya son compatibles. |
| F010A: D04–D05 cerradas | Tres tablas de identidad/revisiones y FK del mismo fondo; edición exclusivamente del superusuario, no delegable. Lectura documents.read + fondo y SELECT/INSERT SQL nuevos; no UPDATE documentos ni backfill. Aplicación real de la migración pendiente de autorización posterior. |
| F010B–C: orígenes, D06.1–D06.6 | Resolver las seis decisiones del contrato F010B antes de implementar el nuevo catálogo/explorador. F010C conservará procedencia por entrega y su confirmación de importación independiente; preexplorar no crea documentos ni autoriza IA. |
| F010C–D: importación e IA | Concretar diario de copia/reanudación y confirmación independiente de IA para documentos admitidos. La admisión actual crea trabajo automáticamente; la nueva separación necesita estado y control backend. Medir espacio/backlog antes de fijar límites. |
| F010E: descripción | Criterios de campos, Fuente, Personaje, roles/prioridad de autoría, fechas históricas, vocabulario y aplicabilidad; no convertir ejemplos simulados en reglas definitivas. |
| F010E: revisión | Definir permisos de visor/corrección/aprobación, prioridad de revisión e historia de la descripción vigente. success técnico no depende de aprobar cada propuesta; reprocesar no debe sobrescribir aprobaciones. |
| F010F: inventario/Excel | Definir propuesta/aprobación exportada, posición de código/fondo respecto de las 18 columnas, exceso de tres palabras clave, filtros y permisos. Confirmar si Excel existente es fuente de datos, borrador o salida; no implementar importador universal. |
| Operación institucional | Retención de copias administradas, respaldo/recuperación, servidor/dispositivos, cifrado y autorización para enviar documentos sensibles al proveedor. No bloquean diagnóstico o pruebas sintéticas. |

El esquema/acciones/grants F010A están aprobados con esa restricción de superusuario
y prueba sintética; los diseños de orígenes/importación y su alcance siguen pendientes.
No se reabren las aprobaciones de TLS, CA de Usuario, identidad F003, ingestión F004B,
procesamiento F005 ni el piloto F008. La aprobación económica concreta sigue siendo nueva para
cada consumo; no se infiere de esta especificación.

## Decisiones cerradas

- FastAPI, PostgreSQL, RabbitMQ, Celery y Docker Compose aprobados.
- Nuevas ramas `feature/nombre-feature` hasta nueva indicación.
- `success`: procesamiento de metadatos terminado, sin aprobación humana habitual.
- Las copias administradas se mueven físicamente a su carpeta de resultado; el disco original queda fuera de alcance y el disco de trabajo no se modifica.
- Eliminar un fallido: retirarlo del reencolamiento conservando PDF e historial,
  registrando quién, cuándo y por qué. No es una autorización de borrado físico.
- Docker Desktop Linux instalado por el responsable y verificado para F008.
  El despliegue institucional completo conserva su alcance FINAL.
- El responsable confirma que las ubicaciones actuales están cifradas; no se ha
  comprobado técnicamente la cobertura del host ni la de un futuro servidor.
- Los secretos operativos se guardan en `.env`, excluido del repositorio.
- Las cuentas serán locales y administradas por el superusuario; no se integrará
  inicio de sesión institucional en F003.

## Antes de los usuarios y de utilizar datos reales

- Custodia, recuperación y renovación de claves y certificados institucionales.
  El bootstrap genera una CA de desarrollo sin instalar confianza. En F004A se
  autorizó y verificó su importación únicamente en Usuario CurrentUser\Root.
- El alcance por fondo está implementado en F004B; el de reportes deberá concretarse
  cuando se expongan esos recursos.
  F003 ya implementa cuentas locales, sesiones revocables, permisos y auditoría.
  Recuperación de cuentas y políticas de retención necesitan diseño antes de ampliarlas.
- Acceso solo local o desde otros equipos; API keys para clientes externos si se
  habilita también una API de carga.

## Antes de ingestión, extracción y metadatos

- El primer fondo es UFM; fondos adicionales se administran en el portal.
- Vigente desde F004B: normalización ASCII/mayúsculas, código global único y SHA-256
  como advertencia acotada; entregas completas .part → .pdf. El prompt maestro pide
  revisar grafía/formatos y unicidad; la reevaluación está pendiente, sin cambiar
  restricciones ni valores históricos en esta entrega.
- Medir páginas habituales/máximas y picos de carga antes de dimensionar producción.
  Límites iniciales de validación aprobados: 5 000 páginas, 30 segundos y 512 MiB.
- Controles por lote confirmados: finalizar la admisión iniciada al pausar/detener;
  conservar pendientes. No purga la cola ni cancela una petición externa iniciada;
  la parada del worker Linux se verifica en FINAL.
- F005 define reintentos transitorios limitados y resultado desconocido sin reenvío
  automático; los PDF sin texto local pueden analizarse visualmente por la API.
- F005 incorpora perfil inicial ficticio editable y esquema tipado por fondo;
  ajustar campos y evaluar exactitud con ejemplos institucionales autorizados.
- Motor por API OpenAI elegido; concretar tratamiento de datos de la cuenta.
  Las pruebas siguen usando proveedor simulado, sin servicios de pago.

## Avance del 2026-11-30 — evaluación del piloto

Docker Desktop Linux está disponible. [F008B](features/F008B-manual-evaluacion-ia.md)
entrega el [manual](manual-evaluacion-ia.md), prompt de ejemplo y el piloto HTTPS
con arranque y 279 pruebas Linux correctas (3 exclusivas de Windows omitidas),
además de 53 pruebas Windows dirigidas. Certificados hoja reparados conservando
CA, claves y confianza. Esa entrega no hizo inferencias reales.

Posteriormente, [F008C](features/F008C-evaluacion-ahorro-tokens.md) completó la primera
petición autorizada: carta PILOT001 con perfil general UFM v3, una llamada y reserva
USD 1 dentro de USD 5. Resultado válido y PDF en success con hash intacto; 845 tokens
de entrada y 183 de salida. Worker detenido y autorización cerrada. El subtipo
presentación no se precisó. El borrador del usuario para actas/v2 se conserva.
Cualquier otro consumo necesita confirmación concreta nueva. F009 conserva sus
preguntas y propuesta; la [investigación de ahorro](ahorro-tokens.md) no elige backend.

## Preparación F008D del 2026-11-30

El responsable pidió precisar presentación, preparar otra prueba con coste previo,
reportes completos y manuales para inducción. El perfil v4 conserva ocho campos;
PILOT002 compara el mismo contenido ficticio sin sobrescribir PILOT001.
[Alcance y coste supuesto](features/F008D-evaluacion-induccion.md).

Los fondos ya se separan por carpetas, perfiles y permisos. Índices por fondo o
filtros de namespace, reporte masivo, Excel por tipo y maestro siguen en F009.
La consulta sobre OpenRouter registra una posible ampliación futura: falta elegir
adaptador/modelos, política de proveedor/retención y validación de capacidades.
No se interpreta como autorización para migrar, consumir ni cambiar seguridad.

## Antes del primer release

- Piloto F008 Linux comprobado con un PDF ficticio. En FINAL, completar el
  despliegue institucional, ubicación de volúmenes, cifrado y respaldos.
- Revalidar PostgreSQL, RabbitMQ, permisos, reinicios y workers en el despliegue
  Linux; las pruebas locales Windows no sustituyen esa verificación.
- Versión, criterios de aceptación, CI y estrategia de integración de `develop`
  hacia `main`. Publicar el tag, release o imágenes requiere autorización remota.

## Resuelto el 2026-11-12

El alcance detallado de F003 ya fue aprobado; no volver a consultarlo. RabbitMQ está
instalado y se autorizó verificarlo por TLS antes de Docker. PostgreSQL 18.7 está
instalado e integrado por TLS en F003; allí persisten usuarios, sesiones y auditoría.
Docker, los workers Linux y el despliegue completo siguen diferidos a la feature final.

## Respuestas para F004 y entrega inicial F004A

- Se eligió React o Vue; se adopta React/TypeScript/Vite para la interfaz.
- Ejemplos: CAB01.pdf y CAB02.pdf; códigos completos CAB01 y CAB02 conservando ceros.
- Límite por archivo: 100 MB (100 000 000 bytes para la implementación del ingreso).
- Pausa y detención por lote con finalización de la admisión iniciada.
- F004A implementa el portal de cuentas/auditoría; no cambia el esquema documental
  ni permisos del broker. El plan F004 permanece en `feature/ingestion-operacion`.
- Resuelto el 2026-11-13: el responsable autorizó la CA existente en Usuario
  CurrentUser\Root. Confianza y revisión visual del portal verificadas; no se pide
  esa aprobación otra vez. PKI institucional y nuevos equipos conservan sus pendientes.

## F004B — ingreso por carpetas aprobado

El responsable confirmó UFM y aprobó la [propuesta concreta](features/F004B-ingestion-carpetas-proposal.md)
el 2026-11-13. Esquema/ámbito, reglas adicionales, validación/entrega completa y
grants están autorizados; la rama `feature/ingestion-carpetas` entrega implementación y evidencia verificada
antes de integrar en develop. Docker y extracción/metadatos conservan
su alcance posterior. No volver a pedir esa aprobación.

## F005 — procesamiento por API y metadatos

El responsable aprobó la [entrega consolidada](features/F005-procesamiento-ia-proposal.md)
y el [ADR 0009](decisions/0009-procesamiento-ia-api-proposal.md) el 2026-11-26.
Esquema, grants, límites, perfiles y portal están autorizados; no volver a consultarlos.
F005A/ADR 0008 se conservan sustituidos sin implementar.

- Resuelto: OpenAI, modelo inicial configurable gpt-5.4-mini-2026-03-17.
- Condiciones de la cuenta para PDF sensibles; store=false no equivale a retención cero.
- Resueltos e implementados: límites, estado desconocido, esquema y permisos por fondo.
- Verificar calidad/costes del modelo con una muestra autorizada antes del uso real.
- Revisar el [perfil UFM ficticio](examples/ufm-metadata-profile.example.json); los campos seguirán siendo configurables.
- Docker y worker Linux siguen en la feature final, sin consumidor Windows alternativo.

Sin envío de PDF ni llamadas de pago durante estas pruebas. Clave solo en `.env`.

## Actualización: IA real y clasificación archivística, 2026-11-26

El responsable pidió iniciar consumo real y ampliar autores, tipos, búsqueda por
referencias, confianza y Excel/registro maestro. Requisitos recibidos R19–R26.
Las propuestas [F008](features/F008-ia-real-piloto-proposal.md),
[F009](features/F009-clasificacion-archivistica-proposal.md) y
[ADR 0010](decisions/0010-clasificacion-archivistica-proposal.md) distinguen el
piloto aprobado de la ampliación archivística todavía propuesta.

- Resuelto: adelantar F008 aislada, primer PDF ficticio y techo global USD 5.
  El responsable instalará Docker Desktop; la ejecución Linux sigue pendiente.
- Resuelto: .env raíz y variables explícitas en Compose, sin secretos en imágenes.
- El responsable aporta la clave con saldo. Nunca añadir fondos o cambiar
  facturación; confirmar cada prueba económica concreta antes de consumir.
  No pedir la clave en chat. Las pruebas automatizadas permanecen simuladas.
- Qué significa prioridad: autor principal, orden de procesamiento o ambos; lista,
  variantes y reglas de empate. Se consultó al responsable.
- Corpus de ejemplos, índice vectorial y plantillas Excel existentes o por crear.
  Se consultó; backend propuesto pgvector, alternativa OpenAI Vector Stores.
- Definición institucional de «columna de Guatemala». Se consultó; no inferir su significado.
- Perfil de aplicación archivístico y cuadro de clasificación, nivel de unidad,
  reglas de autores y campos por tipo/subtipo; revisión del responsable archivístico.
- Esquema/ámbitos/grants de autoridades, referencias, confianza y exportación.
- Excel por vistas que pueden superponerse o grupo principal exclusivo; alcance
  de maestro y futuras unidades múltiples dentro de un PDF.

El estado anterior corresponde a la preparación del 2026-11-26. La actualización
del 2026-11-30 registra contenedores verificados y una inferencia ficticia real.
El worker de pago sigue detenido tras esa prueba; no se autoriza enviar documentos
institucionales ni hacer nuevos consumos. F009 sigue en planificación.
Consultar [guía del piloto](pilot-linux.md).
