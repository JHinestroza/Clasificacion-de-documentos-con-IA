# F010B — Contrato de orígenes autorizados y preexploración segura

- Fecha: 2026-12-01. Estado: **D06.1–D06.6 aprobadas expresamente; implementación y pruebas sintéticas en F010B**.
- Rama: `feature/contrato-origenes-preexploracion`, desde `develop 985f451`.
- Continuidad: [F010](F010-evolucion-incremental.md), [contrato F010A](F010A-identidad-series-procedencia-proposal.md)
  e [implementación F010A](F010A-series-contexto-administrativo.md).
- El responsable aprobó las recomendaciones e indicó acceso inicial exclusivo del superusuario,
  pruebas con orígenes/bases sintéticas, sin importación ni IA y base real sin cambios.
- El texto siguiente conserva el contrato presentado; su implementación y evidencia se
  registran en [F010B implementada](F010B-origenes-preexploracion.md). La entrega documental
  original no ejecutó conexiones ni migraciones. No confundir su evidencia con las pruebas nuevas.

## Alcance y frontera con ingestión

Definir catálogo autorizado, navegación bajo demanda y preexploración recursiva acotada
de la copia de trabajo. Los originales del archivista quedan fuera de la aplicación.
Seleccionar no copia, admite, mueve, valida contenido PDF ni autoriza procesamiento.
F010C implementará copia/admisión recuperable y F010D completará progresividad/autorización IA.

| Código existente comprobado | Consecuencia |
| --- | --- |
| `api/ingestion.py::BatchInput` solo recibe fondo; no hay rutas de orígenes/previews. | Añadir contratos después de D06; no aceptar ruta absoluta como autoridad. |
| `IngestionService.start()` captura candidatos administrados y crea lote/ítems. | Preexplorar no puede reutilizar ese comando ni presentarse como lote admitido. |
| `IntakeRunner.step()/_claim()/_validate()` mueve/admite; `admit()` crea documento, job y outbox. | No usar el runner de admisión para explorar. |
| `IntakeStorage.candidates()` usa `iterdir()` en incoming administrado. | No es explorador externo; recursividad necesita identidad/rutas propias. |
| `IntakeStorage.inspect()` calcula hash; `deposit()` copia/verifica; `pdf_pages()` parsea. | Quedan excluidos de B: solo nombres y atributos, sin bytes PDF. |
| `safe_parents()/fingerprint()` rechazan enlaces/reparse y tipos inseguros observados. | Defensas reutilizables, no prueba completa frente a sustituciones concurrentes. |
| `IdentityApi.request()` usa HTTPS, sesión, POST con CSRF y timeout de 12 s. | Reutilizar transporte; timeout del cliente no cancela I/O de disco bloqueado. |
| `__main__.py::build_server()` ya configura `access_log=False`. | Preservarlo; no introducir logs que expongan paths. |
| `api/identity.py::InputModel` prohíbe extras y oculta inputs en errores; `validation_error de main.py::create_app()` responde genérico. | Mantener esos controles para componentes y selecciones nuevas. |

Backend abreviado desde `backend/src/document_platform/`; cliente en
`frontend/src/api/client.ts`. La lectura de código no inspecciona la base real.
Las pruebas históricas F010A no se presentan como ejecuciones nuevas de B.

## Conceptos y alcance autorizado

| Concepto propuesto | Significado y autoridad |
| --- | --- |
| Origen, `source_id UUID` | Conjunto estable de una copia de trabajo autorizada; etiqueta, actividad y revisión. No letra de unidad ni hash de PDF. |
| Binding privado | Referencia a raíz/volumen, evidencias y revisión; provisionado por operador del host en allowlist protegida. |
| Scope, `scope_id UUID` | Origen, fondo y prefijo permitido; raíz virtual navegable. |
| Preexploración, `preview_id UUID` | Selección temporal de un actor sobre scope/revisiones; no documento, ingreso o consentimiento IA. |
| Observación | Nombre, componentes relativos, tipo y atributos disponibles; causa pública/código candidato cuando corresponda. No acredita PDF válido. |

El administrador web solo elige `binding_ref` previamente provisionado y autorizado.
No suministra rutas absolutas arbitrarias ni monta dispositivos. Operador del host
y superusuario de aplicación son responsabilidades distintas, aunque coincidan.
La configuración privada queda fuera de Git/build/frontend y de registros públicos.

Cada scope expone `path_components=[]` como raíz virtual; el servidor compone su
prefijo interno. No se atraviesan ancestros para llegar al subárbol permitido.
No revelar nombres, conteos o disponibilidad de hermanos/subárboles no autorizados.
Varios prefijos permitidos son scopes separados. El scope determina su fondo:
no aceptar otro `fonds_id` para reinterpretarlo.

Propuesta inicial: rechazar scopes activos con prefijos solapados entre fondos distintos
en el mismo binding. Autorizar la raíz de A también permitiría ver B si B está debajo;
ocultar el padre no resuelve ese solapamiento. Múltiples prefijos del mismo fondo se
exponen como scopes separados. Revisar aliases físicas según capacidades comprobadas,
sin prometer que una comparación de strings identifica todos los accesos equivalentes.

El superusuario también queda limitado a bindings/scopes configurados, sin explorar
todo el host. No inferir fondo/serie de directorios. Cambiar prefijo requiere otro
scope o revisión explícita que invalide continuaciones; nunca cambiar silenciosamente
el significado de una referencia emitida.

```mermaid
flowchart LR
    OP[Operador del host] --> BP[Binding privado allowlisted]
    BP --> S[Origen estable]
    S --> SC[Scope: prefijo y fondo]
    SC --> NAV[Navegación por raíz virtual]
    NAV --> PRE[Preexploración de metadatos]
    PRE -. confirmación y revalidación futuras .-> IMP[Importación F010C]
```

## Roles, revocación y auditoría

D06.1 propone `sources.manage` y `sources.explore`; inicialmente ambas exclusivas
del superusuario y no delegables, aun con esos strings asignados por SQL.
Explore agrupa navegación y preexploración. D04/D05 no aprueban tácitamente D06.
`documents.read`, `processing.start` o fondo por sí solos no autorizan preingesta.

Las observaciones de un preview son privadas para su actor y ámbito. Administrar
un origen no concede acceso automático al preview de otra persona, incluso superusuarios.
Revalidar sesión/acción/ámbito y revisiones antes del I/O y antes de responder.
Revocación, desactivación o cambio de binding/scope invalida cursores y previews.
No mantener bloqueos SQL mientras se espera al filesystem.
El cursor es continuación opaca, no autorización; UUID o sesión ajenos no amplían acceso.

Auditoría mínima: acción, recurso, actor, hora, resultado y fondo cuando corresponda.
`IdentityRepository.list_audit()` permite hoy leer eventos con fondo NULL a lectores
de auditoría: no incluir allí rutas, nombres, inventarios o motivos libres del origen.
Detalles técnicos privados y causas acotadas; nunca documentos ni URLs/consultas con paths.
Preservar `access_log=False` y revisar cualquier nuevo logger/proxy antes de exponer B.
React trata nombres como texto, nunca HTML. Rechazar controles como
`unsupported_name` sin eliminar caracteres ni renombrar archivos.

## Binding, solo lectura y rutas

Propuesta inicial: volúmenes locales reconocidos por el SO, ya montados y accesibles
al proceso en solo lectura. La aplicación no monta ni concede ACL.
SMB/NFS/UNC y otros transportes no se habilitan por inercia: requieren decisión propia
compatible con TLS verificado y el modelo operativo del proyecto.
Docker requerirá montaje autorizado de solo lectura y las mismas comprobaciones;
esta ficha no modifica Compose ni habilita el despliegue institucional.

Reaparecer en `E:` o `/mnt/trabajo` no demuestra que sea la copia autorizada.
Registrar/revincular requiere motivo, nueva revisión y evidencia externa acordada:
identidad del volumen/conjunto y verificación institucional de la copia según D06.3.
Un fingerprint es observación, no identidad permanente del soporte.
No escribir marcadores en el disco de trabajo para reconocerlo.

No permitir solapamiento, como ancestro/descendiente, con almacenamiento administrado,
certificados, secretos o carpetas privadas de la aplicación; tampoco aliases que lo burlen.
Un binding no comprobable queda no disponible. Una bandera `read_only=true` no demuestra
permisos reales de solo lectura: debe comprobarse el acceso operativo del proceso.

### Componentes relativos y entradas inseguras

- Conservar grafía/Unicode y comparar según el filesystem autorizado. No aplicar
  lowercase universal ni normalización que fusione nombres.
- Rechazar componentes vacíos, `.`, `..`, separadores `/` o `\`, NUL, controles,
  prefijos de unidad/UNC y `:` para evitar ADS/interpretaciones alternativas.
- Nombres Linux con barra inversa o dos puntos quedan no soportados por este contrato
  portable; nunca sustituirlos ni renombrarlos silenciosamente.
- Resolver componentes JSON una sola vez, sin doble URL-decode. No aceptar rutas
  absolutas, dispositivos ni componentes ambiguos para el adaptador. En Windows,
  incluir nombres DOS reservados (también con extensión) y puntos/espacios finales
  entre los casos rechazados; no corregirlos silenciosamente. Referencia:
  [convenciones de nombres de Windows](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file).
- Validar binding vigente, contención del scope y tipo permitido en cada acceso;
  `resolve()` y una comparación textual de prefijos no bastan por sí solos.
- Excluir symlinks, junctions/reparse, archivos especiales y submontajes no autorizados.
  Propuesta conservadora: excluir archivos regulares con enlaces múltiples
  (`st_nlink>1`) con causa, sin llamarlos duplicados. No aplicar esa regla al número
  de enlaces habitual de directorios POSIX.
- `st_dev` no detecta todos los bind mounts. El adaptador debe anclar/revalidar
  mediante handles/capacidades apropiados; si no puede sostener el contrato,
  falla cerrado como origen no soportado.

Los [reparse points de Windows](https://learn.microsoft.com/en-us/windows/win32/fileio/reparse-points)
también intervienen en montajes y enlaces: no tratarlos como directorios ordinarios.
La documentación Linux de [openat2](https://man7.org/linux/man-pages/man2/openat2.2.html)
explica que RESOLVE_NO_XDEV contempla bind mounts; no se afirma disponibilidad del kernel
o de esas capacidades en el servidor actual ni se prescribe una API sin verificarla.

D06.4 confirma la política. No se atribuye a los helpers actuales una solución completa
de TOCTOU/montajes. Pruebas adversariales y control operativo de quién puede modificar
el árbol forman parte de la aceptación futura.

## Navegación bajo demanda

Una llamada enumera un nivel autorizado y devuelve subdirectorios con nombres y
componentes relativos al scope; no toda la unidad ni todos sus PDF.
La raíz virtual no tiene padre navegable y volver arriba nunca sale del scope.
Los presupuestos de observaciones/tiempo/memoria también se aplican a este listado:
una carpeta con miles de archivos y pocas subcarpetas puede devolver página vacía
con continuación, sin significar directorio vacío. No construir ni ordenar todo el
directorio en RAM para después paginar; el adaptador debe demostrarlo en pruebas.

Cursor vinculado a actor/sesión, scope, revisión de binding, directorio y consulta.
No reutilizar offsets SQL como si un directorio mutable fuera una tabla estable.
Cambios incompatibles invalidan página y exigen refrescar. La respuesta indica
enumeración parcial y causa pública. Cursor/huella no son snapshot atómico.
[os.scandir](https://docs.python.org/3.13/library/os.html#os.scandir) no garantiza orden
ni inclusión estable ante cambios del directorio; un recorrido con
[os.walk](https://docs.python.org/3.13/library/os.html#os.walk) debe manejar onerror
explícitamente para no silenciar errores. Referencias primarias consultadas el 2026-12-01.

## Preexploración: observaciones y ciclo de vida

Recorrido controlado tipo `scandir/lstat`, podando entradas inseguras. Reconocer
`.pdf` sin depender de mayúsculas y sin abrir bytes del PDF.
Distinguir extensión PDF, candidato regular y futura validación de contenido.
Obtener tamaño/mtime cuando sea posible: no hash, parser, renderizado, copia o IA.

Código candidato solo con regla vigente y convención confirmada para la selección.
CAB01/CAB02 y ACTA no se reabren. Fuente nueva sin convención D03 devuelve
`not_checked`, no cero duplicados ni código oficial inventado.
Comparar repeticiones entre rutas y documentos del fondo autorizado, sin
`code_exists()` global que revele otros fondos. No hay SHA-256 confirmado.
Homónimos de rutas distintas siguen siendo observaciones distintas; C resolverá identidad.

Estados propuestos: `ready` → `scanning` → `paused` / `finished`;
también `cancelled`, `expired` o `interrupted`. `scan_finished` significa agotamiento
del recorrido intentado; `coverage=complete|partial` informa lo observado.
Recorrido terminado con subárboles inaccesibles sigue siendo parcial. Ausencia observada
no significa carpeta vacía cuando quedan errores o trabajo desconocido.

Contadores separados: entradas observadas, nombres PDF, candidatos regulares,
bytes conocidos, tamaños desconocidos, exclusiones, errores y códigos potencialmente repetidos.
Marcas por código pueden superponerse: no sumarlas como categorías disjuntas.
No inventar tamaño total, pendientes exactos ni 100% si son desconocidos.
Completo describe observación bajo estas reglas, no foto atómica del disco.

Repetir un paso debe ser idempotente, sin duplicar observaciones/contadores.
Cada página revalida actor/scope. Cancelar/caducar cierra recursos y detiene nuevos
pasos sin modificar origen. Desconexión/cambio/límite/error deja parcial y causa,
nunca éxito vacío.

### Estado temporal, recursos y retención propuestos

D06.5 recomienda repetir preview tras reinicio; no recuperación durable de ejecución B.
C tendrá importación recuperable propia. Se distinguen dos caducidades propuestas:

- Cursor de ejecución: 15 minutos de inactividad; cierra el recorrido y deja estado
  `interrupted` con causa `cursor_expired`. No se renueva para seguir contando;
  continuar explorando exige crear otro preview.
- Observaciones: vigentes durante 24 horas desde la creación del preview. Mientras
  sigan vigentes, el mismo actor puede consultar lo ya observado con sesión válida,
  autorización y revisiones de scope/binding aún compatibles, también si el recorrido
  está cancelado/interrumpido. Un cursor de lectura vencido puede emitirse de nuevo
  desde una página inicial, sin reanudar ejecución ni ampliar esas 24 horas.
- Al vencer las observaciones, estado `expired`: se deniega su contenido/continuación.
  Revocar acceso o cambiar binding/scope invalida la consulta aunque aún no venza el plazo.

Reiniciar o desconectar de forma invalidante deja `interrupted` y cobertura parcial;
un nuevo recorrido requiere revalidar el origen. No continuar automáticamente al
reaparecer una letra de unidad. Caducar no borra filas: sin purga automática hasta
aprobar política específica, conservando auditoría y sin tocar PDF ni su historia.

Observaciones paginables sin todo el árbol en RAM. Propuesta: spool de metadatos
PostgreSQL, distinto de intake/jobs/outbox, si se acepta D06.5.
Persistir páginas no promete reanudar ejecución tras reinicio: el recorrido queda
interrumpido y se solicita otro preview; la lectura conserva el plazo anterior.
D06.6 debe fijar cuotas de bytes de metadatos por preview y global, incluida información
expirada retenida. Al agotarse, rechazar nuevos previews/pasos o dejar parcial con
`metadata_quota` antes de exceder el presupuesto. La caducidad no libera cuota por sí
sola. No habilitar el spool sin contabilización y umbrales medidos/aprobados; no confundir
bytes de payload con espacio físico de índices/WAL ni prometer un límite de disco no probado.
Mecanismo/cierre/limpieza requieren pruebas.

D06.6 propone páginas de 20, máximo 100; pasos de 1.000 atributos o 2 segundos
cooperativos; profundidad 128; un preview activo por actor y dos globales.
Son presupuestos sujetos a medición sintética, no máximo de documentos por fondo.
Al alcanzar presupuesto, pausar o declarar parcial con causa, sin truncar silenciosamente.
El límite cooperativo no interrumpe una syscall bloqueada ni lo hace el timeout del cliente.
Si se requiere deadline estricto, aislar I/O y demostrar cierre/limpieza antes de aceptar
el adaptador; no anunciar hard timeout sin esas garantías.

## API conceptual y ejemplos sintéticos

Propuesta bajo `/api/v1/ingestion`; no endpoints implementados.

| Operación | Contrato |
| --- | --- |
| Administración de sources/scopes | Binding_ref allowlisted, motivo y versión esperada; sin root absoluto del cliente. |
| GET `/fonds/{id}/source-scopes` | Etiquetas/IDs, fondo y estado solo autorizados; sin montajes privados. |
| POST `/source-scopes/{id}/directories/list` | Componentes/cursor en body; un nivel y siguiente cursor. CSRF con patrón POST actual. |
| POST `/source-previews` | Scope/componentes y serie opcional explícita del mismo fondo; no asigna serie ni admite. |
| GET `/source-previews/{id}` | Estado, revisiones, contadores, cobertura y caducidad. |
| POST `/source-previews/{id}/continue` o `/cancel` | Tramo acotado idempotente o cancelación; CSRF. |
| POST `/source-previews/{id}/entries/list` | Página privada de observaciones con cursor; CSRF. |

En navegación/previews, paths en body JSON, no en URLs. Rechazar extras: actor,
binding, fondo alternativo, raíces o rutas administradas. Solo la administración
acepta `binding_ref` de la allowlist. Serie nula es válida; no inferirla desde carpeta.

Solicitud exclusivamente sintética:

```json
{
  "scope_id": "11111111-1111-4111-8111-111111111111",
  "path_components": ["Correspondencia"],
  "series_id": null
}
```

Estado parcial ilustrativo, no resultado de ejecución:

```json
{
  "state": "interrupted",
  "scan_finished": false,
  "coverage": "partial",
  "pdf_named_entries": 27,
  "regular_pdf_candidates": 25,
  "known_size_bytes": 18000000,
  "unknown_size_count": 2,
  "potential_duplicate_codes": null,
  "code_check": "not_checked",
  "access_error_count": 1,
  "content_hashes_checked": false,
  "pdf_structure_checked": false,
  "stop_reason": "source_unavailable"
}
```

El preview no autoriza importar ni consumir. F010C revalida origen, scope, permisos,
archivos/códigos y obtiene confirmación de selección. Antes de habilitar C debe existir
la puerta persistente IA ya acordada: pruebas con proveedor simulado, worker habilitado
y reinicio/reentrega demuestran cero llamadas sin autorización.

## Modelo y grants pendientes

Propuesta B: sources y source_scopes con IDs, fondo/prefijo privado, actividad y
revisiones auditables de binding/alcance; previews/observaciones si se acepta D06.5.
No añadir tablas de revisiones por inercia ni fijar DDL antes de decidir persistencia.
Cambiar autoridad invalida versiones emitidas.

Grants futuros por tabla/columna y operación aprobada; adaptar las listas de
`identity_admin.initialize_database()`, que revoca/reconcede privilegios.
No ampliar grants de documentos/historia ni broker, ni crear todavía copia,
item_origins, documentos o trabajos de C.

## Decisiones D06 aprobadas el 2026-12-01

| ID | Decisión y alternativas | Recomendación y dependencia |
| --- | --- | --- |
| D06.1 | ¿Quién configura, explora y preexplora? Superusuario o delegación específica. | Inicialmente sources.manage/sources.explore solo superusuario, no delegables. Bloquea autorización/API. |
| D06.2 | ¿Qué copias, fondos y subárboles se autorizan? | Scopes por prefijo/fondo y raíz virtual; sin inferir series. Bloquea listado del origen concreto. |
| D06.3 | ¿Quién provisiona bindings y qué evidencia de solo lectura/reconexión se acepta? | Operador prepara allowlist; superusuario autoriza/revincula con motivo/revisión; volúmenes locales montados. Red requiere decisión aparte. |
| D06.4 | ¿Política de rutas/tipos/montajes/hardlinks? | Exclusión conservadora y fallo cerrado de lo no comprobable; probar Windows/Linux y TOCTOU. Bloquea acceso al filesystem. |
| D06.5 | ¿Temporal repetible o recuperable tras reinicio? ¿Persistencia y retención? | Repetir ejecución tras reinicio; cursor de ejecución 15 min, lectura de observaciones 24 h desde creación con renovación de cursor de lectura; spool SQL privado propuesto, sin purga implícita. Bloquea estado/retención. |
| D06.6 | ¿Presupuestos/concurrencia y agotamiento? | 20/100 por página, 1.000 atributos/2 s cooperativos también en navegación, profundidad 128, uno por actor/dos globales; fijar cuotas de metadatos por preview/global antes de habilitar spool. Medir y declarar parcialidad. Bloquea aceptación de capacidad. |

Las políticas D06 preceden a la implementación, pero no se necesitan ubicaciones,
copias o bindings reales para desarrollarla y probarla después con fixtures sintéticas.
El catálogo inicial puede quedar sin fuentes reales. Registrar/activar una fuente real
es una operación posterior autorizada; no pedir rutas privadas como condición para
el desarrollo sintético.

D04/D05 siguen aprobadas. [AGENTS.md](../../AGENTS.md) exige consultar nuevas decisiones
de seguridad, base de datos e infraestructura: D06 presenta esos cambios antes de
implementarlos. No autoriza modificar la base real; migraciones posteriores se
verificarán primero en sintético.

## Criterios de aceptación y evidencia documental original

Probar scopes antes de listar; ancestros/hermanos invisibles; sesión/cursor ajenos o
revocados; cambio de binding; Unicode/nombres no soportados; symlink/junction/reparse,
hardlinks/submontajes; desconexión; árbol mutable; directorios enormes/profundidad;
I/O bloqueable y limpieza. Continuación idempotente, caducidad/reinicio y contadores
parciales sin falso vacío/completo; homónimos/códigos no comprobados y datos ajenos.

Instrumentar que B no abre bytes PDF, hace hash, parsea, copia, admite, crea jobs o
llama proveedores, incluso con IA/worker habilitados. Probar HTTP/CSRF, logs sin paths
sensibles y UI sin ejecución de nombres. Ningún criterio futuro se declara aprobado hoy.

Archivo nuevo: esta ficha; README, requisitos, preguntas, F010 y contrato F010A sincronizados.
Se verificaron enlaces internos, dos ejemplos JSON sintéticos, referencias de código,
caracteres de control y diff; propietarios Usuario comprobados en el cierre.
La revisión independiente de ámbitos y almacenamiento resolvió las precisiones sobre
caducidades, cuotas y paginación; no quedan hallazgos documentales pendientes.
No se ejecutaron pruebas funcionales, migraciones, exploraciones reales ni conexiones BD.
El resultado actual de esos criterios se registra en la ficha de implementación, sin alterar la evidencia histórica de este contrato.
