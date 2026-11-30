# Referencias vectoriales y ahorro de tokens

Revisión: 2026-11-30. **Propuesta para F009, sin implementar ni crear índices.**
La primera prueba F008 conserva el motor actual: una petición, 845 tokens de
entrada y 183 de salida. Es una medida inicial de un PDF ficticio de una página,
no una estimación representativa de un fondo ni una comparación de alternativas.
[Resultado y límites de la evaluación](features/F008C-evaluacion-ahorro-tokens.md).

## Recomendación

La idea de recuperar ejemplos parecidos es útil. Conviene contrastar varias
referencias y reglas de clase con el documento actual. El vecino más cercano puede
compartir tema o personas sin pertenecer al mismo tipo documental; su puntuación
no es una probabilidad de clasificación correcta.

Para pocos tipos, empezaría con un catálogo breve y reglas verificables. Cuando
el catálogo o los ejemplos crezcan, probaría fichas compactas por tipo/subtipo,
recuperación textual y vectorial, y solo unas pocas referencias pertinentes.
OpenAI documenta clasificación con embeddings de descripciones cortas de clase.
No hace falta enviar todos los PDF de referencia en cada inferencia.
[Embeddings](https://developers.openai.com/api/docs/guides/embeddings).

| Opción | Cuándo la evaluaría | Costes y límites |
| --- | --- | --- |
| Catálogo breve + reglas | Pocas clases bien definidas | Sin búsqueda externa ni embeddings; el catálogo ocupa contexto. |
| Prototipos con embeddings | Muchas etiquetas con descripciones claras | Hay que generar/reutilizar embeddings; el parecido temático puede confundir el tipo. |
| Recuperación híbrida + fichas breves | Ejemplos variados y clases cercanas | Añade consulta/índice; puede acortar el contexto enviado al generador. |
| OpenAI Vector Stores/File Search | Prioridad en reducir operación del índice | Archivos/índice externos y costes según uso/almacenamiento; requiere autorización propia. |

Por la base PostgreSQL existente, propongo evaluar pgvector junto con su búsqueda
textual antes de introducir otro servicio. El proyecto pgvector describe esta
combinación. Sigue siendo una decisión pendiente: no instalé la extensión.
[pgvector](https://github.com/pgvector/pgvector#hybrid-search).

## Flujo que compararía

Texto de todas las páginas u OCR local → reglas/fichas candidatas → recuperación
de 2–3 referencias breves → una llamada para clasificar y extraer los campos
necesarios → validación/evidencia/historial.

Dos o tres referencias son un punto de partida para medir, no un umbral universal.
OpenAI permite limitar los resultados de File Search; reducirlos puede ahorrar
tokens y también perjudicar la calidad.
[File Search](https://developers.openai.com/api/docs/guides/tools-file-search).

Cada ficha debería tener ID/versión, tipo/subtipo, señales positivas, exclusiones,
un ejemplo mínimo validado y campos esperados. Los autores, fechas y destinatarios
se obtienen del documento nuevo. Fondo/procedencia y permisos no se infieren por
parecido. Carta manuscrita y artículo conservado como recorte requieren facetas
compatibles, no etiquetas necesariamente excluyentes.

El índice se filtra por el ámbito autorizado antes de formar el contexto. Si no
hay evidencia suficiente, se conserva indeterminación; una caída técnica del
índice se distingue de cero coincidencias. La confianza por campo y la confianza
de coincidencia necesitan evaluación propia; 0.9 de similitud no significa 90 %
de certeza. Estos requisitos continúan en [F009](features/F009-clasificacion-archivistica-proposal.md).

## Qué priorizar para ahorrar

1. **Texto local cuando sea suficiente.** La API incorpora texto e imágenes de
   páginas al recibir PDF. Para la futura ruta económica, aprovechar primero la
   capa de texto/OCR y escalar a visión cuando diseño, manuscrito o calidad lo
   requieran. No declarar cobertura de páginas que se omitieron.
   [Entradas de archivos](https://developers.openai.com/api/docs/guides/file-inputs).
2. **Referencias pequeñas y reutilizables.** Indexar una vez cada versión validada;
   conservar hashes y reutilizar embeddings. Recuperar el contexto pertinente,
   evitando incluir bibliotecas completas.
3. **Menos llamadas y salida breve.** Combinar clasificación/extracción cuando sea
   adecuado. Pedir JSON con campos/evidencia y advertencias útiles; calcular en
   código los datos conocidos. Un límite de salida demasiado bajo puede truncar
   el JSON y provocar otro intento, por lo que se mide antes de reducirlo.
   [Optimización](https://developers.openai.com/api/docs/guides/latency-optimization).
4. **Prefijo estable para caché.** Instrucciones/esquema estables primero y contenido
   variable después, según las capacidades del modelo. La elegibilidad y retención
   varían; no se garantiza caché para esta primera petición. Caché reduce el coste
   de entrada reutilizada, no convierte el contenido nuevo en gratuito.
   [Prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching).
5. **Lotes posteriores si la espera es aceptable.** Batch API anuncia 50 % menos
   coste y una ventana de hasta 24 horas. Es una integración distinta que no se
   habilita en esta prueba ni se confunde con los lotes actuales de ingestión.
   [Batch API](https://developers.openai.com/api/docs/guides/batch).

Un índice no garantiza ahorro neto. Comparar el coste de embeddings, consulta,
almacenamiento e inferencias con el contexto que se evita enviar y con los errores
que obligan a repetir. Menos tokens no siempre equivale a menor coste total.

## Alinear el perfil antes de pagar

En la preparación de esta prueba se detectó un caso concreto: el texto guardado
pide ACTAS y fechas DD-MM-AAAA o parciales, mientras PILOT001 es una carta y los
ocho campos generales incluyen fecha completa ISO. Esa combinación no se envió.
El responsable eligió la carta con perfil general, guardado como v3, y se realizó
una sola petición autorizada; su borrador para actas permanece intacto. Guardar instrucciones no cambia
por sí solo la lista ni el tipo de los campos.

El código y el fondo ya los conoce la aplicación: deben completarse desde sus
datos canónicos, sin pedir al modelo que los adivine. El adaptador usa un nombre
genérico para el PDF enviado. Asimismo, la presentación de una fecha puede
formatearse en código; una fecha parcial requiere un campo/esquema compatible.
Esto evita errores y repeticiones de pago antes de optimizar el tamaño del prompt.

## Cómo comprobarlo

Usar los mismos documentos ficticios etiquetados, con muestras reservadas que no
estén entre las referencias. Comparar catálogo breve, prototipos e híbrida con el
mismo objetivo de calidad. Medir exactitud por clase/campo, errores de confianza
alta, abstenciones, recuperación de referencias, llamadas, tokens, latencia y
coste estimado por documento correcto. No prometer un porcentaje de ahorro sin
esa comparación. Una carta ficticia solo prueba el recorrido del sistema.

El adaptador actual registra entrada y salida agregadas. Para una evaluación
futura de caché/razonamiento haría falta ampliar esos detalles de uso; no sumar
otra vez tokens que ya forman parte del total.

## Work, Chat y API

Work y Codex comparten límites/créditos según la documentación. Las sesiones con
API key usan precios API; no se debe estimar la cuota del plan con esas tarifas.
[Precios Work/Codex](https://learn.chatgpt.com/docs/pricing).

Para ideas o explicaciones breves, la guía recomienda Chat. Work sirve para
tareas con herramientas y entregables. El plan/acuerdo determina el consumo
aplicable; cambiar de superficie no garantiza una bolsa gratuita.
[Chat y Work](https://learn.chatgpt.com/docs/get-started-with-work).

Para reducir uso de Work: encargar una tarea concreta, aportar solo archivos
pertinentes, limitar la respuesta y evitar investigación/implementación cuando
solo se necesitan ideas. No se consultaron ni modificaron tu plan o facturación.

Consulta preparada: [prompt para Chat](examples/consulta-generativa-ahorro-tokens.txt).
Es asesoría de arquitectura; no reemplaza el prompt de extracción de Perfiles.
