# ADR 0010 — Descripción archivística asistida y recuperación de referencias

- Estado: **propuesta archivística; solo el punto 1 (piloto F008) fue aprobado**.
- El piloto se concreta en [ADR 0011](0011-piloto-linux.md), con techo USD 5 y primer
  PDF ficticio. F009 conserva sus decisiones de arquitectura/base/seguridad pendientes.
- Fecha: 2026-11-26.
- Features: [F008](../features/F008-ia-real-piloto-proposal.md) y [F009](../features/F009-clasificacion-archivistica-proposal.md).

## Actualización de alcance — 2026-12-01

La especificación general actual y su [plan incremental F010](../features/F010-evolucion-incremental.md)
reordenan la propuesta archivística, que no pasa a aceptada. Se conserva el perfil
general configurable por fondo; no se implementan perfiles por tipo/subtipo ni
recuperación vectorial/RAG en el alcance inicial. EDTF y los niveles de confianza
siguen alternativas pendientes de criterios archivísticos. El texto inferior
conserva el razonamiento histórico y no debe usarse para ampliar esa primera etapa.

El piloto aprobado y el ADR 0011 mantienen sus controles. success técnico se
conserva separado de la futura corrección/aprobación archivística. Esta actualización
no autoriza DDL, grants nuevos, proveedores, instalaciones ni consumo económico.

## Contexto (antecedente)

El responsable quiere comenzar uso real de OpenAI y añadir autores prioritarios,
tipos/subtipos documentales, referencias vectoriales, confianza y Excel por grupos
con registro maestro. F005 ofrece motor/perfiles/resultado básicos; la ejecución
Linux/Docker institucional permanece en FINAL; se aprobó adelantar el piloto
F008 aislado. El resultado actual no incluye todo este modelo archivístico. Un prompt mayor por sí solo no implementa esos requisitos.

## Propuesta

1. Adelantar un piloto Compose Linux aislado, conservando módulos y servicios
   aprobados, TLS interno y separación de API/worker. Primera llamada real manual
   con PDF ficticio y límites acordados; pruebas automáticas con simuladores.
2. PostgreSQL como registro de documentos/contexto, autoridades, reglas/versiones,
   referencias, evidencia/confianza y exportaciones. Mantener original y hash.
3. Tipología/subtipología y facetas separadas de procedencia/nivel archivístico.
   Autoría y prioridad separadas de remitente/destinatario/mención.
4. Recuperación híbrida sobre corpus validado y autorizado; referencias como ayuda,
   sin convertir similitud en prueba ni copiar sus valores al documento nuevo.
5. Perfiles versionados por fondo/tipo/subtipo y salida tipada que incorpora fuente,
   estado del dato, evidencia y confianza por campo, más resumen conservador.
6. Excel privados regenerables desde un snapshot del historial. La escala de
   confianza es política institucional, no una certificación o probabilidad del modelo.

## Alternativas para referencias

| Alternativa | Ventajas | Costes y límites |
| --- | --- | --- |
| PostgreSQL con pgvector | Reutiliza base y cliente TLS; une embeddings a IDs/etiquetas/ámbitos. Opción inicial recomendada. | Nueva extensión y tablas; verificar compatibilidad e instalación, filtrado y recuperación. Embeddings externos siguen transmitiendo texto. |
| OpenAI Vector Stores | SDK existente ofrece búsqueda y filtros; gestiona segmentación/índice. | Archivos/índice externos, consumo/almacenamiento y retención por servicio. Cambia las exclusiones Files API de F005; exige autorización propia. |
| Corpus pequeño seleccionado sin vectores | Permite medir clasificación inicial sin instalar índice. | No cumple el objetivo final de búsqueda vectorial ni escala sin evaluación; usar solo como baseline explícito de piloto. |

No incorporar Qdrant, Elasticsearch u otro servicio por defecto ni fijar umbrales
universales sin corpus evaluado. El índice se filtra por alcance antes de presentar
referencias al modelo. La opción local no garantiza privacidad de inferencia ni
embeddings si sus entradas se envían al proveedor.

## Consecuencias y riesgos

- Hay nuevos contratos y migraciones; los resultados F005 conservan su versión y
  no se reinterpretan silenciosamente.
- Se añade consumo por lectura, embeddings y consolidación; medir coste y reservar
  presupuesto antes de nuevas peticiones. Timeout desconocido puede implicar cargo.
- El piloto aislado evita que habilitar un worker consuma todo el backlog operativo.
- Referencias sin validar pueden propagar errores; su promoción requiere curación.
- Un documento puede pertenecer a varias vistas Excel; la identidad canónica evita
  duplicación del maestro. Vistas exportables no redefinen el cuadro de clasificación.
- Confianza alta también puede equivocarse; evaluar falsos altos y conservar razón.
- Registro maestro con contenido es un resultado privado, no un log de aplicación.
- No crear aprobación humana rutinaria de cada éxito; mostrar ambigüedad y habilitar
  revisión selectiva con historia, sin mezclarla con fallos técnicos.

## Estándares y método

Perfil institucional basado en RiC para recursos/agentes/relaciones, con mapeo a
ISAD(G)/ISAAR(CPF) cuando se requiera compatibilidad. EDTF para fechas incompletas;
EAD como intercambio futuro y PREMIS para ampliar preservación. La descripción
semántica, el formato de intercambio y la conservación son responsabilidades
distintas. No afirmar conformidad completa antes de validar el perfil de aplicación.

Fuentes primarias consultadas el 2026-11-26:

- [ICA RiC-CM](https://www.ica.org/ica-network/expert-groups/egad/records-in-contexts-conceptual-model/).
- [ISAD(G)](https://www.ica.org/app/uploads/2024/01/CBPS_2000_Guidelines_ISADG_Second-edition_EN.pdf).
- [ISAAR(CPF)](https://www.ica.org/resource/isaar-cpf-international-standard-archival-authority-record-for-corporate-bodies-persons-and-families-2nd-edition/).
- [EDTF](https://www.loc.gov/standards/datetime/).
- [EAD](https://www.loc.gov/ead/index.html) y [PREMIS](https://www.loc.gov/standards/premis/).
- [pgvector](https://github.com/pgvector/pgvector): extensión, búsquedas y requisitos de instalación.
- [OpenAI embeddings](https://developers.openai.com/api/docs/guides/embeddings): vectores de texto.
- [OpenAI retrieval](https://developers.openai.com/api/docs/guides/retrieval): índice, filtros y ranking.
- [OpenAI tratamiento de datos](https://developers.openai.com/api/docs/guides/your-data): Vector Stores/Files tienen estado persistente distinto de una petición inline.

La documentación de OpenAI confirma capacidades del SDK/servicio, no compatibilidad
archivística ni certeza factual. La documentación pgvector no prueba que esté
instalado en el host actual. Estas fuentes fundamentan la propuesta; no autorizan
instalaciones, envío de corpus o consumo de pago por sí mismas.

## Decisiones que faltan

- Resuelto para F008: piloto aislado, primer PDF ficticio y techo USD 5; el
  responsable instalará Docker Desktop. Consumo concreto requiere confirmación.
- Precisar la prioridad de autoría y «columna de Guatemala».
- Identificar corpus y plantillas, y elegir backend de recuperación.
- Revisar perfil institucional, esquema, permisos y exportaciones de F009.

**F009 no implementada:** las alternativas archivísticas siguen propuestas.
F008 tiene implementación preparada en su rama, sin consumo real y con verificación
Docker/Linux pendiente. No implica aprobación del corpus/vector/esquema de F009.
