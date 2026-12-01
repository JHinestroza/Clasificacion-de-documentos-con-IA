# F010A — Contrato de identidad documental, series y procedencia

- Fecha: 2026-12-01. Estado: **D04/D05 aprobadas e implementadas; aplicación real pendiente**.
- Rama: `feature/contrato-identidad-series-procedencia`, base `develop e586769`.
- Continuidad: [diagnóstico F010](F010-evolucion-incremental.md), [requisitos](../requirements.md)
  y [decisiones pendientes](../open-questions.md).
- Actualización: el responsable aprobó D04/D05, con edición solo del superusuario
  e identidad vigente. [Implementación y resultados](F010A-series-contexto-administrativo.md).
- Se creó 0004 y se prueba únicamente en bases sintéticas. No se ha aplicado a la real
  ni se ejecutaron inferencias. Orígenes/procedencia B/C conservan su carácter propuesto.

## Alcance y límites de esta entrega

Definir identidad, asociación de series y datos administrativos, procedencia de futuras
entregas y una primera ampliación SQL mínima. Presentar alternativas y decisiones
D01–D06 antes de implementar el diseño que dependa de ellas.
Las tablas/acciones administrativas D04/D05 están aprobadas; el diseño de orígenes B/C sigue propuesto.

Primera implementación prevista: catálogo de series e historial administrativo con tres
tablas, consultas y comandos autorizados. Orígenes, explorador y copia pertenecen a
F010B/C; aquí se fijan sus límites para evitar un contrato incompatible.
No se crean tablas de origen vacías, motor genérico de versiones ni jerarquías de cajas.
Revisión descriptiva, nuevas digitalizaciones, Excel y cambios de proveedor son posteriores.

Se mantienen F003/F004B/F005 y F008: TLS, cuentas, fondos, historia, perfiles,
semántica técnica de `success` y confirmación concreta antes de cada consumo real.
El `docker-compose.yml` preexistente queda fuera de esta entrega.

## Punto de partida comprobado

| Evidencia actual | Consecuencia contractual |
| --- | --- |
| `domain/ingestion/models.py::document_code()` valida ASCII de 1–64 caracteres y aplica mayúsculas. | Ya admite CAB001, ART001 y UFM-001; conservar ceros. La representación almacenada no prueba la grafía oficial. |
| `0002_ingestion.py` impone `UNIQUE(code)` global y CHECK de código en mayúsculas. | No basta modificar Python para ampliar identidad; restricción y consultas deben evolucionar juntas. |
| `IntakeRunner._validate()` omite código existente antes de calcular SHA-256. | El código actual no distingue entrega repetida de contenido distinto con igual código. |
| `IngestionRepository.admit()` usa `ON CONFLICT(code) DO NOTHING`. | La restricción SQL resuelve carreras; la futura aplicación debe releer al ganador y clasificar el conflicto. |
| `0003_processing.py` añade `UNIQUE(id,fonds_id)` a documentos. | Permite FK compuesta de contexto a documento y fondo sin modificar admisiones. |
| Runtime no puede actualizar/eliminar documentos; auditoría/eventos son insertables. | Mantener admisión inmutable y registrar correcciones en relaciones separadas. |
| Auditoría actual tiene acción, actor, recurso y motivo, sin snapshots administrativos. | No reconstruye por sí sola los valores anteriores; el historial requiere revisiones explícitas. |
| `intake_items` usa `UNIQUE(batch_id,original_name)`. | Dos archivos homónimos en directorios diferentes exigen identidad de candidato distinta antes de recursividad. |

Rutas abreviadas de código pertenecen a `backend/src/document_platform/`; migraciones
a `backend/migrations/versions/`. Este diagnóstico de código no inspecciona datos reales.

## Identidad: invariantes y compatibilidad

| Concepto | Contrato propuesto |
| --- | --- |
| UUID documental | `ingestion.documents.id` es identidad técnica canónica estable. Reintentar IA conserva documento y crea trabajo/intento nuevo. |
| Código suministrado | Literal aportado por persona, inventario validado o nombre bajo convención confirmada; jamás por IA. Conservar grafía, signos y ceros como evidencia. |
| Clave de comparación | `documents.code` y regla F004B siguen vigentes provisionalmente. Comparación y grafía oficial son conceptos distintos, sujetos a D01/D02. |
| Nombre original | `intake_items.original_name` identifica el nombre observado, no una identidad archivística suficiente. |
| Ruta de origen | Referencia relativa al origen autorizado de una entrega; no se usa como UUID ni código canónico. |
| Ruta administrada | Ubicación operativa basada en UUID y áreas existentes; no depende del código ni reproduce obligatoriamente toda la jerarquía física. |
| SHA-256 | Igualdad binaria de la digitalización; no identidad archivística ni garantía de autenticidad. No imponer UNIQUE al hash. |

No se reescriben códigos, UUID, hash, fondo, intentos, perfiles ni resultados históricos.
El literal oficial histórico permanece **desconocido** si no existe evidencia validada;
no se reconstruye de mayúsculas ni del nombre automáticamente.
La futura entrega registra código literal y método `confirmed_filename`, `operator` o
`validated_inventory`, además del actor. Un nombre observado no es código confirmado.
F004B ya acordó CAB01/CAB02 desde el nombre; no se reabre ese acuerdo.
El prompt ACTA actual en `docs/examples/prompt-evaluacion-ufm.txt` indica expresamente
que No. Documento (código) es el nombre exacto del PDF sin extensión, distinto del
número interno del acta. Esa convención ya existe para esa plantilla; D03 pregunta
su extensión a nuevos orígenes e inventarios, sin inventarle un ordinal alternativo.

Mientras siga la regla F004B, códigos fuera de ella no se sanitizan, truncan ni reciben
equivalentes inventados. La futura observación se conserva y requiere resolver la
identificación; no puede admitirse un canónico mediante una equivalencia silenciosa.
Los códigos nunca construyen rutas de almacenamiento.

### Duplicados y conflictos

La decisión exige alcance de código, fondo y SHA comprobado; no basta el nombre.

| Código / fondo / contenido | Resultado propuesto |
| --- | --- |
| Código nuevo y contenido nuevo | Admitir una unidad canónica. |
| Código existente, mismo fondo y mismo SHA-256 | Registrar entrega repetida; no crear documento ni trabajo IA nuevos. |
| Código existente, mismo fondo y SHA-256 diferente | Conflicto de identificación/contenido; conservar evidencia y no sobrescribir. |
| Código diferente y SHA-256 igual | Advertir; pueden ser unidades distintas. No eliminar automáticamente. |
| Código global existente en otro fondo, con cualquier SHA-256 | Conflicto de ámbito; nunca vincular automáticamente la entrega al documento de otro fondo. |

Incluso un actor con acceso a ambos fondos no convierte ese último caso en duplicado
vinculable: requiere resolver D01 o una operación institucional específica.
Fuera del ámbito autorizado, devolver causa genérica sin IDs, hashes, rutas ni metadatos
del otro fondo. Las advertencias por contenido se limitan a recursos autorizados.

Dos rutas con el mismo basename son dos entregas candidatas, no necesariamente dos
documentos canónicos. En una carrera, el perdedor de `INSERT` relee el registro ganador
y clasifica fondo/hash con autorización; no etiqueta todo conflicto como “contenido igual”.
La comprobación previa mejora mensajes, pero PostgreSQL conserva la garantía concurrente.

## Series y contexto administrativo: primera ampliación propuesta

Se implementan **tres tablas** dentro de `ingestion`. Es la misma estrategia de snapshots
inmutables para catálogo y asignaciones; no un mecanismo universal de versionado.

| Tabla | Campos y restricciones esenciales |
| --- | --- |
| `series` | `id UUID PK`; `fonds_id UUID NOT NULL FK fonds`; `UNIQUE(id,fonds_id)`. Identidad/fondo inmutables. |
| `series_revisions` | `series_id UUID`, `fonds_id UUID`; `revision INTEGER > 0`; `PK(series_id,revision)`; `name VARCHAR(200)`, `active BOOLEAN`, `actor_id FK identity.users`, `created_at TIMESTAMPTZ`, `reason VARCHAR(500)`, todos NOT NULL; FK compuesta a serie/fondo. |
| `document_context_revisions` | `document_id UUID`, `fonds_id UUID`; `revision INTEGER > 0`; `PK(document_id,revision)`; `series_id UUID` y `series_revision INTEGER` opcionales juntos; `box_number`, `folder_number` y `document_number VARCHAR(100)` opcionales; `folder_name VARCHAR(255)` opcional; `actor_id UUID FK identity.users`, `created_at TIMESTAMPTZ` y `reason VARCHAR(500)` obligatorios; identidad, fondo y revisión NOT NULL. |

El contexto tiene FK `(document_id,fonds_id) → documents(id,fonds_id)`,
FK `(series_id,fonds_id) → series(id,fonds_id)` y
FK `(series_id,series_revision) → series_revisions(series_id,revision)`.
CHECK exige ambos campos de serie nulos o ambos informados. La FK de documento mantiene
el fondo aun cuando la serie sea nula; la FK compuesta impide series de otro fondo.

`name` debe ser no vacío y `reason` de 3–500 caracteres; datos textuales opcionales
son `null` o valores no vacíos dentro del límite, sin caracteres de control.
No convertir números administrativos a enteros, recortar información ni transformar
blancos ambiguos silenciosamente. El cliente indica `null` para un dato desconocido.
Las longitudes son límites técnicos propuestos; validar muestras antes de aceptarlos.

La identidad de una serie es su UUID. No exigir código archivístico propio de serie,
ni usar nombre o nombre de directorio como clave única. Dos nombres iguales necesitan
identificación por UUID y contexto visible; no fusionarlos automáticamente.

### Versiones y correcciones

- Crear serie e insertar revisión 1 en la misma transacción.
- El estado vigente es la última revisión, tanto del catálogo como del documento.
- Documento sin filas de contexto equivale a versión lógica 0, sin serie/datos conocidos.
  No hacer backfill inventado ni insertar revisiones atribuidas al migrador.
- Cada comando lleva `expected_revision`. Comprobarlo dentro de la transacción con
  el bloqueo de seguridad existente; discrepancia devuelve conflicto 409 sin escribir.
- Registrar actor de sesión, hora del servidor, motivo y snapshot completo; el cliente
  no elige `document_id`, `fonds_id`, actor ni número de revisión como campos mutables.
- `series_revision` captura la versión de catálogo comprobada por el backend al asignar.
  No aceptarla libremente del cliente ni usar una versión antigua para evitar inactividad.
- Renombrar/desactivar una serie inserta revisión nueva; no cambia asignaciones históricas.
  Mostrar por separado el nombre vigente y la versión observada cuando sea relevante.
- Una serie inactiva conserva sus asociaciones; impide asignaciones nuevas. Se pueden
  corregir otros datos conservando la asociación anterior o retirar la serie con motivo.

Corregir código, trasladar de fondo, sustituir PDF/hash o elegir una nueva digitalización
queda fuera de la corrección ordinaria. Requiere flujo específico posterior.
Cambiar serie/caja/carpeta tampoco autoriza reejecución IA ni altera descripciones aprobadas.

No usar `SELECT FOR UPDATE` sobre documentos inmutables para este flujo, porque
necesitaría permiso de actualización. Reutilizar `lock_security_state()` con autorización,
mutación y auditoría; PK de revisión y validación de versión protegen concurrencia.

### Relaciones y consultas

```mermaid
erDiagram
    FONDS ||--o{ DOCUMENTS : contiene
    FONDS ||--o{ SERIES : identifica
    SERIES ||--|{ SERIES_REVISIONS : conserva
    DOCUMENTS ||--o{ DOCUMENT_CONTEXT_REVISIONS : conserva
    SERIES_REVISIONS o|--o{ DOCUMENT_CONTEXT_REVISIONS : asignacion_observada
```

El diagrama representa la primera ampliación propuesta; orígenes futuros no son tablas
ya implementadas. Cada consulta obtiene primero la última revisión por documento y
**después** filtra serie: filtrar historial antes mostraría asignaciones obsoletas.
Índice inicial adicional: `series(fonds_id)`. Las PK ya cubren revisión por identidad;
otros índices dependen de consultas/mediciones, sin indexar todo anticipadamente.

## Procedencia: contrato para F010B/C, sin DDL anticipado

Distinguir disco original del archivista, copia de trabajo de solo lectura y copia
administrada. La copia inicial queda fuera de la aplicación.
El procesamiento de un documento admitido usa la copia administrada y no el disco externo.

F010B propone un origen estable (`source_id`) y binding operativo privado hacia raíz
absoluta y subárboles autorizados por fondo. Aplicar autorización **antes de listar**;
tener acceso a un fondo no permite explorar todos los directorios de un disco.
Letra de unidad/montaje es ubicación revinculable, nunca identidad permanente.
No entregar bindings o rutas absolutas al frontend ni incluirlos en auditoría global.

Registrar/revincular el binding requiere responsable autorizado y evidencia verificable
del soporte/copia. Se recomienda superusuario de la aplicación para esa configuración.
No escribir marcadores en el disco de trabajo para reconocerlo. Revincular no permite
aceptar silenciosamente otro volumen con archivos diferentes.

F010C propone evidencia por entrega (`item_origins`, nombre aún conceptual), incluidas
entregas fallidas y repetidas: `source_id`, ruta relativa preservada, `source_fingerprint`,
`observed_at`, código literal/método y actor; vínculo al ítem y resolución dentro del fondo.
Reutilizar `original_name` existente. No duplicar nombre/hash/tamaño canónicos sin necesidad.
La huella externa es distinta de `intake_items.fingerprint`, que identifica la copia
administrada utilizada por ingreso/movimientos; no sustituir una por otra.

La identidad del candidato combina importación + origen + clave de ruta validada.
Preservar grafía; no aplicar `lower()` indiscriminado a rutas Linux. Definir comparación
según filesystem sin confundirla con código archivístico.
Reanudar una importación conserva candidato; una nueva entrega crea evidencia nueva,
aunque termine vinculada como repetida dentro del mismo fondo.
La procedencia histórica no disponible se representa desconocida, sin inventar origen.

`documents.relative_path` conserva la ubicación de admisión; `processing.locations`
representa ubicación posterior cuando existe. Consultar ambas con ese significado,
sin crear otra “ruta actual” duplicada. Archivos `.part` nunca son documentos admitidos.
No hay atomicidad conjunta PostgreSQL/filesystem: usar intención, copia verificada,
publicación sin reemplazo y conciliación durable.

Antes de habilitar importación F010C debe existir una puerta persistente de IA implementada
y probada: importar sin autorización produce cero llamadas aun con IA/worker habilitados
y proveedor simulado, incluso tras reinicio/reentrega. El contrato no sustituye ese control.

## Superficie de aplicación y permisos propuestos

Las rutas nuevas siguientes son conceptuales bajo los prefijos actuales de ingreso/
procesamiento, no endpoints disponibles ni un backend adicional.

| Operación conceptual | Autorización backend |
| --- | --- |
| `GET /fonds/{id}/series` | `documents.read` y ámbito del fondo. |
| `POST /fonds/{id}/series`; `POST /series/{id}/revisions` | Solo superusuario; acción reservada `series.manage`, ámbito, CSRF y versión esperada cuando corresponda. |
| `GET /documents/{id}/context` | `documents.read` y fondo del documento, sin ampliar acceso al PDF/contenido descriptivo. |
| `PUT /documents/{id}/context` | Solo superusuario; acción reservada `documents.context.update` y fondo; CSRF, motivo y versión esperada. |

Ejemplo sintético de comando de contexto; el backend resuelve documento/fondo por URL,
actor por sesión y versión observada de serie desde el catálogo:

```json
{
  "expected_revision": 0,
  "series_id": "22222222-2222-4222-8222-222222222222",
  "box_number": "003",
  "folder_number": "001",
  "folder_name": "Carpeta sintética",
  "document_number": null,
  "reason": "Asignación administrativa de prueba"
}
```

El comando es snapshot completo: campos opcionales deben estar presentes y pueden
ser `null`; omisión o campo extra produce error validado, no una actualización parcial
ambigua. Un `PUT` autorizado inserta revisión; nunca sobrescribe filas anteriores.
D05 limita estas mutaciones al superusuario; no son acciones delegables a cuentas ordinarias, incluso si un string fue asignado directamente por SQL.

Runtime: `SELECT, INSERT` sobre las tres tablas, sin `UPDATE/DELETE/TRUNCATE/DDL`.
Actualizar `domain/identity/models.py::PERMISSIONS`, catálogo SQL y aprovisionador
`identity_admin.py`: este revoca privilegios antes de conceder listas explícitas.
No afirmar aislamiento RLS: los ámbitos se verifican en casos de uso.
La auditoría referencia documento/serie y fondo; las revisiones conservan actor, hora,
motivo y snapshot en la misma transacción. La auditoría actual no tiene columna de
revisión: no inferir un vínculo uno a uno por cercanía de timestamps. Para reconstruir
valores usar las revisiones, no los mensajes de auditoría. No ampliar grants de tablas
existentes ni del broker. Mantener documents.content.read separado de administrar series.
Los eventos con fondo nulo pueden ser visibles globalmente y no deben transportar
rutas privadas ni datos de procedencia.

## Decisiones para resolver antes de migraciones

| ID | Decisión y alternativas | Recomendación / dependencia |
| --- | --- | --- |
| D01 | ¿Código único institucional o por fondo? Por serie añade nulos y cambios de clasificación a identidad. | Mantener global provisional. Cambiarla exige decisión y migración coordinada; diferir por serie. No bloquea primeras tablas si se conserva identidad vigente. |
| D02 | ¿Mayúsculas distinguen identidad? ¿Qué signos, Unicode y longitud son oficiales? Literal y comparación pueden diferir. | Preservar literal separado; comparación ASCII/mayúsculas/64 vigente hasta decisión. Sin nuevas admisiones fuera de regla ni reinterpretación histórica. |
| D03 | ¿La convención nombre sin extensión de F004B y del ejemplo ACTA se extiende a cada nuevo origen y al inventario general? | Para ACTA, No. Documento ya es código, no número interno ni ordinal nuevo. Confirmar mapeo del inventario general antes de usar `document_number`; puede seguir nulo, sin bloquear catálogo/contexto. |
| D04 | **Aprobada el 2026-12-01.** Tres tablas, serie opcional del mismo fondo y números textuales, sin backfill. | Implementar y probar únicamente en bases sintéticas. Código/fondo/PDF quedan fuera de correcciones ordinarias; aplicación real pendiente. |
| D05 | **Aprobada el 2026-12-01: solo superusuario.** Las acciones no se delegan. | Mutación con admin=True, CSRF, versión y auditoría; lectura documents.read + fondo. Runtime solo SELECT/INSERT en tablas nuevas. |
| D06 | ¿Quién registra/revincula origen y qué evidencia identifica copia/soporte y subárbol autorizado? | Desglose [D06.1–D06.6 en contrato F010B](F010B-origenes-preexploracion-proposal.md), con responsables, ámbitos, seguridad, caducidad y presupuestos todavía pendientes. **Bloquea F010B/C**, no las tablas aprobadas de series/contexto. |

D04/D05 quedan cerradas con esa restricción y autorización sintética. D01/D02 conservan
la identidad vigente por indicación del responsable; D03/D06 siguen condicionando las
futuras funciones afectadas. No volver a solicitar aprobaciones de F003–F008 o D04/D05.

## Implementación posterior, riesgos y aceptación prevista

La implementación añade `0004_series_context` sobre `0003_processing` y actualiza
repositorios/puertos/servicios/controladores/UI junto con permisos y guía operativa.
La prueba sintética no autoriza aplicarla a la base real.
No alterar `0001–0003` ni ejecutar downgrade destructivo para volver atrás.
Validar offline y después online en una base sintética TLS, con fixtures históricos.
Antes de una base real: respaldo verificado y recuperación ensayada; no DROP/reset.
Si falla la ampliación, conservar datos y resolver hacia delante con diagnóstico.

Archivos principales: `application/ingestion/ports.py`, `application/ingestion/service.py`,
`infrastructure/persistence/ingestion.py`, `api/ingestion.py` y servicios/consultas de
procesamiento para el contexto del documento; `identity_admin.py` y catálogo de permisos.
UI actual: `frontend/src/pages/Intake.tsx`, `ProcessingDetail.tsx` y contratos `src/api/`.
Mantener HTTP sin negocio; reutilizar unidades de trabajo y validación centralizada.

Riesgo de metadatos: serie/caja/carpeta/número son administrativos y no inferibles.
Agregar claves reservadas sin más al validador global podría invalidar perfiles/resultados
históricos. Inventariar compatibilidad y validar nuevas versiones en `save_profile()`,
con lectura histórica preservada; no reescribir perfiles activos ni salidas antiguas.

Criterios de aceptación para la implementación, con resultados reales en la ficha enlazada:
serie nula/histórica y mismo fondo por SQL; rechazo de otro fondo; revisiones consecutivas,
versión obsoleta y correcciones concurrentes; desactivación/renombre sin perder historia;
códigos/ceros intactos; filtros sobre estado vigente; permisos/CSRF/revocación; runtime
sin UPDATE/DELETE/DDL; snapshots y auditoría íntegros; cero inferencias en pruebas.
F010B/C añadirán traversal, symlinks/junctions, homónimos, desconexión y reconciliación.

La entrega original del contrato fue documental. La implementación posterior aprobada
ejecuta pruebas funcionales y de migración sintética; la [ficha de evidencia](F010A-series-contexto-administrativo.md)
distingue comprobaciones actuales, omisiones y la aplicación real pendiente.
La línea base F010 conserva su valor histórico.

La consulta original derivó de [AGENTS.md](../../AGENTS.md), que exige consultar nuevas
decisiones de base de datos/seguridad. El responsable ya aprobó D04/D05; no se reabre
esa consulta. Su aplicación a la base real queda expresamente pendiente.
