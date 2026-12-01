# F009 — Clasificación archivística, autoridades, referencias, confianza y Excel

- Estado: **requisitos recibidos y propuesta técnica; no implementada**.
- Fecha: 2026-11-26. Fondo inicial UFM.
- Rama documental: feature/plan-clasificacion-archivistica, base develop d6f580d.
- Rama prevista: feature/clasificacion-archivistica.
- Dependencias: núcleo F005 y [piloto real F008](F008-ia-real-piloto-proposal.md).
- Decisión conjunta: [ADR 0010](../decisions/0010-clasificacion-archivistica-proposal.md).

## Actualización de alcance — 2026-12-01

El prompt maestro y la indicación de implementar incrementalmente reordenan esta
propuesta. [F010](F010-evolucion-incremental.md) registra el diagnóstico y el plan
actual. Las secciones siguientes conservan la propuesta histórica de F009 y no
constituyen una implementación ni una autorización de sus diseños.

El alcance inicial usa un perfil general configurable, con diferencias por fondo
solo cuando estén justificadas. No se crearán perfiles por tipo/subtipo ni se
implementarán RAG, pgvector, Vector Stores, embeddings u OpenRouter en esa etapa.
Series y procedencia explícitas, importación desde copia de trabajo de solo lectura,
revisión separada de success e inventario avanzarán en entregas verificables.
Las decisiones concretas de esquema, seguridad y permisos conservan su consulta.
La escala de confianza y EDTF siguen alternativas por evaluar.

## Objetivo y requisitos recibidos (antecedente)

Clasificar PDF usando ejemplos identificados, aplicar perfiles de metadatos por
familia/tipo/subtipo, reconocer autores según autoridades y política institucional,
y mostrar confianza alta/media/baja con evidencia. Entregar Excel por grupos y un
registro maestro de todo lo procesado, incluidos intentos y fallos, según permisos.

Esta ficha agrupa el flujo completo para evitar entregas pequeñas inconexas. El
responsable pidió estas capacidades; motor vectorial, esquema, reglas concretas,
prioridad de autoría, exportación y permisos requieren la decisión descrita aquí.
No presentar estos diseños como funciones disponibles en F005.

Ejemplo exclusivamente sintético del contrato: [registro propuesto](../examples/F009-registro-propuesto.example.json).
No es un perfil importable por F005 ni acredita una ejecución de IA.

## 1. Clasificación y contexto archivístico

Conservar separados:

- Fondo/serie/expediente/unidad y código de referencia: procedencia y estructura
  institucional. No reasignarlos automáticamente por parecido temático.
- Tipo documental: carta, artículo u otros del catálogo controlado.
- Subtipo: presentación, Navidad, etc., bajo el tipo correspondiente.
- Forma de conservación/presentación: por ejemplo recorte.
- Técnica de registro: manuscrito, mecanografiado, impreso o combinación.
- Publicación/sección/columna y otras características institucionales definidas.

Una carta puede ser manuscrita; un artículo puede estar conservado como recorte.
Los Excel podrán ser vistas que se superponen, manteniendo un ID estable y sin
duplicar el documento canónico en el maestro. Si se necesita una salida exclusiva,
se definirá expresamente el grupo principal de exportación.

La regla «artículo con/sin columna de Guatemala» está pendiente de aclaración. No
suponer que significa país, número de columnas, lugar de publicación o un periódico.
Hasta definirla se permite no_determinado y se conserva la evidencia disponible.

El catálogo tendrá ID, etiqueta, definición, criterios positivos/negativos,
ejemplos, versión y vigencia. Evitar sinónimos duplicados y categorías creadas
libremente por el modelo. Incluir salida indeterminada cuando el esquema lo admita,
sin forzar siempre la categoría más cercana.

## 2. Autoridades y prioridad de autores

Catálogo de personas/entidades con ID estable, forma autorizada, variantes, alias,
fechas/contexto, fuentes y estado de validación. No unificar homónimos por nombre
parecido. Autor, productor del fondo, remitente, destinatario, firmante, editor y
persona mencionada son roles distintos y pueden ser múltiples.

La prioridad pedida puede significar elegir autor principal o procesar documentos
antes. Se consultó al responsable; no se ha elegido silenciosamente una de ellas.
Propuesta si se trata de autor principal: ordenar únicamente candidatos con rol
y evidencia compatibles; conservar todas las autorías y registrar regla/versión
y por qué se eligió el principal. Una lista preferente no convierte a una persona
mencionada en autora. En un empate no resuelto, conservar candidatos y ambigüedad.

Las referencias visuales o textuales pueden sugerir una atribución, pero la
similitud sola no prueba identidad ni autoría. Diferenciar dato transcrito,
normalización mediante autoridad y atribución inferida.

## Actualización del 2026-11-30

El responsable confirmó que quiere un corpus de ejemplos identificados, recuperar
referencias parecidas y contrastarlas para catalogar. Solicitó comparar alternativas
y consumo. La [investigación](../ahorro-tokens.md) propone medir primero catálogo
breve/reglas, prototipos e híbrida con fichas compactas. No se decidió backend ni
se instaló/creó un índice, generaron embeddings o subieron documentos. Las nuevas
operaciones económicas y el corpus conservan su autorización propia.

## 3. Referencias y búsqueda vectorial

Mantener un corpus curado de ejemplos por tipo/subtipo, con documento/páginas,
etiqueta validada, metadatos de ejemplo, ámbito permitido, hash, versión y curador.
El índice vectorial sirve para recuperar referencias. PostgreSQL conserva la
identidad, permisos, etiquetas y resultados; el índice no sustituye ese registro.

Flujo propuesto:

```mermaid
flowchart LR
    A[PDF y contexto autorizado] --> B[Observaciones del documento]
    B --> C[Búsqueda de ejemplos permitidos]
    C --> D[Clasificación y contraste con el PDF]
    D --> E[Perfil versionado por tipo y subtipo]
    E --> F[Metadatos, roles, evidencia y confianza]
    F --> G[Historial PostgreSQL]
    G --> H[Excel por grupo y registro maestro]
```

- Aprovechar texto cuando exista y observaciones visuales cuando sea necesario.
  Los embeddings de texto no examinan por sí solos imágenes, firmas o diseño.
  Un PDF escaneado requiere lectura visual/OCR para formar la consulta; no se
  asumirá que F005 ya incorpora un OCR local completo.
- Recuperación híbrida: variantes/nombres/códigos por coincidencia textual y
  similitud semántica para contenido; contrastar candidatos y ejemplos negativos.
- Aplicar ámbito y estado de referencia validada antes de formar el contexto para
  el modelo. Nunca confiar al prompt el filtrado de permisos ni consultar otro
  fondo como fallback no autorizado. Probar ausencia de filtraciones.
- No restringir irreversiblemente por una clasificación preliminar incierta;
  comparar tipos plausibles para evitar confirmar el primer error.
- Guardar IDs/versiones de referencias, consultas técnicas reproducibles mediante
  hashes, modelo de embeddings y medida de semejanza. Texto documental y consultas
  sensibles permanecen privados; no se imprimen en logs.
- El documento actual aporta los hechos; los ejemplos aportan reglas y contexto.
  No copiar autores, fechas o destinatarios del ejemplo a un PDF nuevo.
- Si no hay referencias, abstenerse de atribuir una coincidencia y marcar confianza
  baja de coincidencia. Una falla del índice se distingue de cero coincidencias.
- Solo una validación curatorial explícita permite incorporar resultados al corpus;
  no convertir automáticamente la propia salida del modelo en ejemplo correcto.

Alternativas: pgvector en PostgreSQL (recomendada inicialmente por integración con
la base existente) o Vector Stores administrado de OpenAI. La instalación real de
pgvector en Windows/Linux debe verificarse; no se afirma que ya esté disponible.
El índice local no evita que el texto enviado a una API de embeddings salga al
proveedor. La opción OpenAI almacena archivos/índice externamente y exige una
política de retención/autorización distinta del PDF en línea de F005. No elegir
backend silenciosamente ni incorporar otra base dedicada sin una necesidad medida.

## 4. Perfiles, prompts y datos de cada campo

La configuración versionada definirá tipo/subtipo, instrucciones, campos, tipos,
obligatoriedad, vocabularios, normalización y reglas de exportación. El prompt y
el esquema deben mantenerse sincronizados; el backend valida la respuesta.
Resolver perfil del fondo y tipo/subtipo de forma explícita, capturando la versión
exacta en el intento. Conservar un perfil de base para lo que no esté clasificado.

Separar un núcleo archivístico del perfil específico: referencia, título y si es
transcrito/atribuido, fechas/precisión, nivel de descripción, volumen/soporte,
creador/contexto, alcance/contenido, idioma y condiciones institucionales de acceso.
El productor o la historia archivística pueden venir de configuración institucional;
no exigir al modelo que los invente a partir del contenido del PDF.

Por campo se propone conservar valor, literal de origen cuando exista, estado
(presente/no_consta/no_aplica/ilegible/ambiguo), rol/autoridad si corresponde,
fuente (documento/autoridad/contexto/inferencia), páginas y evidencia privada,
confianza y motivo. Un contexto institucional tiene fuente/versiones propias,
sin inventarle una página del documento.

Fechas: conservar literal y precisión real. Añadir tipo de fecha archivística con
EDTF validado para año/mes, intervalos e incertidumbre; no completar día/mes por
conveniencia. Cambiar el tipo date actual requiere el esquema nuevo, sin reinterpretar
resultados F005 históricos. Una carta de Navidad no prueba un año de creación.

Si las plantillas vienen en Excel, importarlas primero como borrador de configuración
con tipos y mapeos visibles. No ejecutar fórmulas, macros ni instrucciones de celdas.
La lista de columnas de un Excel no define por sí sola semántica u obligatoriedad.

## 5. Confianza y evidencia

Escala institucional propuesta, **no un nivel universal certificado por ICA**:

| Nivel | Coincidencia/clasificación | Consecuencia |
| --- | --- | --- |
| Alto | Evidencia clara y compatible con la referencia/regla, sin contradicciones relevantes. | Conservar fuente y motivo; no equivale a garantía absoluta. |
| Medio | Candidato plausible con evidencia incompleta, ambigua o alternativas cercanas. | Mostrar alternativas y qué impide decidir. |
| Bajo | No hay coincidencia sustentada, el material es ilegible o no permite una atribución. | Abstenerse de inventar; registrar la causa concreta. |

Distinguir confianza de coincidencia, de clasificación y de cada campo. Por ejemplo,
puede leerse claramente una fecha aunque no exista ejemplo vectorial comparable:
fecha con confianza alta, coincidencia baja. El resumen global será conservador
respecto a campos críticos y clasificación; no promediar para esconder una autoría
incierta. No usar coseno 0.90 como «90 % correcto» ni tomar la certeza declarada
por el modelo como una probabilidad calibrada.

Guardar reglas/versión y método usado. Antes de fijar umbrales de producción,
medir errores y casos clasificados alto incorrectamente sobre un conjunto curado
separado del corpus de recuperación. Inicialmente las etiquetas serán una política
heurística explícita; no se publicarán porcentajes de precisión inventados.

Conservar separados estado técnico y calidad descriptiva. Success sigue siendo
procesamiento completado según esquema; no se impone aprobación humana habitual.
Baja confianza en un campo opcional no convierte por sí sola un PDF en fallo técnico.
Los obligatorios ausentes conservan el comportamiento de fallo hasta que el perfil
apruebe expresamente una representación de indeterminado. La revisión de calidad
puede filtrarse por necesidad, sin reencolar fallos técnicos para cada duda.

## 6. Relaciones entre documentos

Conservar relaciones tipadas, procedencia y confianza: es_respuesta_a, version_de,
publicado_en, parte_de y agentes con sus roles. Similaridad temática sola no prueba
correspondencia ni autoría. Mantener relación sugerida y confirmada separadas,
y registrar quién/qué la confirmó. Usar tablas/consultas del PostgreSQL existente;
una base de grafos no es requisito inicial.

## 7. Excel y registro maestro

Exportaciones privadas generadas desde un snapshot consistente del historial:

- cartas.xlsx: subtipo, autor(es)/remitente, destinatario(s), fecha/lugar/asunto y
  metadatos configurados, con confianza/motivo/evidencia de cada campo.
- articulos.xlsx: autor(es), publicación/sección/columna cuando consten, título,
  fecha/páginas y atributos institucionales cuya definición esté aprobada.
- recortes.xlsx y manuscritos.xlsx como vistas por faceta, si se mantiene esta
  agrupación. La misma pieza puede aparecer en una vista de tipo y otra de técnica.
- registro_maestro.xlsx: una hoja Documentos con el último intento de cada documento,
  Intentos con su historia, Incidencias para ingresos fallidos/omitidos y retirados,
  y Relaciones/Autorias cuando corresponda. Inclusión según permisos del solicitante.
- Snapshot JSON/JSONL versionado como opción de intercambio completo, además del
  Excel; no sustituye PostgreSQL ni se mezcla con los logs de aplicación.

Columnas comunes: IDs de documento/intento, código, fondo/nivel, tipo/subtipo,
forma/técnica, estado técnico, perfil/modelo/política, fecha de proceso, confianza
global/de coincidencia, causas y referencias utilizadas. Metadatos específicos
con valor/estado/confianza/motivo/página/fuente. Hoja de autorías/relaciones para
preservar multiplicidad, sin perder datos al aplanar listas en una celda.

Registrar filtros, ámbito, instante de corte, versiones, número de registros y
hash del export. No hacer append concurrente de workers a un único Excel: generar
snapshots recuperables y permitir regenerar el maestro desde la base. Si se divide
por tamaño, registrar partes; nunca truncar silenciosamente. Códigos y ceros se
preservan. No permitir interpretación de metadatos como fórmulas o enlaces activos.

Aplicar permisos de reporte y de fondo en backend, más documents.content.read para
valores/evidencias. El maestro de todos los fondos requiere acceso a todos ellos;
la palabra «maestro» no concede ese permiso. Acordar concesiones de catálogos,
referencias y exportaciones antes de añadirlas al esquema/roles. Eventos y logs
operativos solo contienen IDs/causas; los valores sensibles van en resultados y
exportaciones privadas autorizadas, no en un log global accesible a todos.

## Estándares y límites de la propuesta

[RiC-CM](https://www.ica.org/ica-network/expert-groups/egad/records-in-contexts-conceptual-model/)
orienta recursos, agentes y relaciones. ICA lo presenta como integración/evolución
que reemplaza sus cuatro estándares anteriores. Mantener mapeo de compatibilidad
con [ISAD(G)](https://www.ica.org/app/uploads/2024/01/CBPS_2000_Guidelines_ISADG_Second-edition_EN.pdf)
para niveles/contexto y [ISAAR(CPF)](https://www.ica.org/resource/isaar-cpf-international-standard-archival-authority-record-for-corporate-bodies-persons-and-families-2nd-edition/)
para autoridades. El cuadro de clasificación institucional sigue siendo necesario;
estas normas no establecen la taxonomía local ni la escala de confianza de IA.

[EDTF](https://www.loc.gov/standards/datetime/) sirve para expresar fechas parciales
e inciertas. Preparar un mapeo documentado para futura exportación
[EAD](https://www.loc.gov/ead/index.html); un Excel no es una exportación EAD.
[PREMIS](https://www.loc.gov/standards/premis/) orienta futuras ampliaciones de
preservación. No declarar conformidad completa por añadir unos campos o un hash:
se necesita un perfil de aplicación validado con el responsable archivístico.

## Archivos y modelo previstos

- domain/application/processing y nuevos módulos de autoridades/referencias solo
  cuando haya responsabilidad concreta; mantener API/casos de uso/adaptadores separados.
- Migraciones aditivas para catálogo/versiones, agentes/alias/roles/prioridad,
  referencias/embeddings/alcances, decisiones/evidencias/confianza y exportaciones.
- Adaptador de recuperación/embeddings y consultas PostgreSQL, con backend elegido.
- Ampliar perfiles/resultado, snapshots e interfaz sin alterar resultados históricos.
- Exportador y almacenamiento privado, cliente React/controles por permiso.
- Pruebas sintéticas, ejemplos, esquema de salida y mapeo del perfil archivístico.

Los nombres concretos de tablas, endpoints y grants se fijarán con la decisión
aprobada y contratos revisables antes de aplicar migraciones. No ejecutar DDL,
instalar extensiones ni enviar corpus a terceros desde esta propuesta documental.

## Pruebas y aceptación

1. Catálogo permite carta manuscrita y artículo en recorte; evita etiquetas no
   definidas y conserva el nivel/fondo originales.
2. Roles/alias/homónimos y prioridad: una persona mencionada prioritaria no desplaza
   al autor sustentado; empates no resueltos producen ambigüedad verificable.
3. Recuperación sin datos de otro fondo; referencia inválida/revocada nunca entra
   al contexto. Registrar cero coincidencias y fallo del índice como casos distintos.
4. Ejemplos negativos: mismo formato con otro autor, Navidad mencionada en otra
   clase, títulos similares y documento sin referencia. No copiar datos del ejemplo.
5. Confianza/motivo/fuente por campo y global presentes tanto en portal como en Excel
   y maestro. No presentar score vectorial como exactitud ni calidad como estado técnico.
6. Fechas parciales y personas ilegibles se conservan sin invención. Un obligatorio
   ausente sigue la política explícita del perfil.
7. Excel con códigos/Unicode/listas/fechas, celdas con contenido de fórmula, snapshot
   de intentos/fallidos/retirados y regeneración consistente; sin pérdida silenciosa.
8. Evaluación separada de los ejemplos de recuperación: precisión por clase/autor,
   matriz de confusión, cobertura/abstenciones, aciertos entre alto y coste observado.
   No anunciar una exactitud objetivo como si ya se hubiese obtenido.
9. Regresión TLS/CSRF/acciones/ámbitos, idempotencia, movimientos y secretos; controles
   normales de formato/tipos/frontend/backend. Pruebas sin API de pago ni PDF real.

## Ideas adicionales priorizadas

| Prioridad | Mejora y utilidad |
| --- | --- |
| V1 | Vocabulario y lista de autoridades versionados; evitar nombres/categorías distintos para lo mismo. |
| V1 | Estado de dato y evidencia por campo; distinguir ilegible, ausente, ambiguo y no aplicable. |
| V1 | Comparar decisiones al cambiar modelo/perfil/corpus y reprocesar solo la etapa necesaria. |
| V1 | Vista de baja confianza y contradicciones, sin obligar a aprobar cada documento. |
| V1 | Límites de consumo y métricas de error/coste sobre una muestra controlada. |
| V2 | PDFs con varias piezas: segmentos/páginas y unidades relacionadas, sin alterar el original. |
| V2 | Correspondencia, versiones y cronología con relaciones propuestas/confirmadas. |
| V2 | Exportación interoperable EAD y metadatos de preservación ampliados. |
| Opcional | Afinado de modelo después de medir que referencias/reglas no resuelven el problema. |
| Fuera inicialmente | Entrenar automáticamente con resultados sin validar o crear una base de grafos aparte. |

## Estado real y pendientes

Se documentaron requisitos, alternativas, riesgos, archivos y aceptación. No se
cambiaron aplicación, esquema, servicios, .env, claves, permisos ni dependencias;
no se creó un índice ni se generaron Excel operativos. Validaciones de esta entrega:
revisión documental, enlaces internos, ejemplo sintético parseable y propietarios.
Los siete archivos de esta planificación pasaron validación de enlaces internos,
sintaxis JSON y caracteres de control; propietarios Usuario y git diff --check
correctos. Las pruebas funcionales anteriores son criterios pendientes, no pruebas
ejecutadas; no hay cambios de aplicación que requieran una regresión nueva.

Pendientes de respuesta: sentido/lista de prioridad de autores; corpus/plantillas
existentes; definición de «columna de Guatemala»; política institucional de
clasificación/autoridades. Pendientes de aprobación técnica: backend vectorial,
perfil de aplicación/esquema/permisos y agrupación de exportaciones. Se recomienda
pgvector local sujeto a compatibilidad y evaluación; no se ha aprobado ni instalado.
