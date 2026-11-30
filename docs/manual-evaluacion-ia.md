# Manual de evaluación de IA

Actualizado: 2026-11-30. Primer alcance: **un PDF ficticio, PILOT001.pdf**.
El piloto utiliza OpenAI con el perfil de descripción que configure el superusuario.
Esta guía sirve para preparar la prueba y revisar su resultado.

**Primera prueba completada el 2026-11-30:** PILOT001 está en success, con una
petición real y perfil general UFM v3. Reportó 845 tokens de entrada y 183 de salida;
estimación estándar USD 0.00146, sin equivaler a factura. El worker quedó detenido
y la autorización desactivada. Puedes consultar el resultado sin volver a consumir.
El tipo quedó como carta, sin precisar presentación. El prompt para actas editado
por el operador y su versión v2 se conservan; no se usaron para esta carta.
[Detalles y evidencia](features/F008C-evaluacion-ahorro-tokens.md).

El procedimiento de envío siguiente describe la preparación inicial. No repetir
approve/start-paid con la autorización ya utilizada; otra evaluación requiere
selección compatible y confirmación económica nueva.

## Dónde se configura cada cosa

| Qué necesitas | Dónde se cambia |
| --- | --- |
| API key de OpenAI | Archivo .env de la raíz del proyecto, variable APP_AI_API_KEY. |
| Prompt de evaluación | Portal del piloto → Documentos y metadatos → UFM → Perfiles → Nueva versión → Instrucciones de descripción. |
| Metadatos que esperas recibir | En esa misma ventana, sección Campos a recuperar. |
| Modelo | APP_AI_MODEL del .env; el primer piloto admite gpt-5.4-mini-2026-03-17. |
| Resultados y evidencia | Portal → Documentos y metadatos → UFM → Documentos → detalle del documento/intento. |
| Estado, errores y reintentos | Detalle/historial del documento y pestaña Fallidos. |

Carpeta del proyecto en este equipo:

~~~text
C:\Users\Usuario\Desktop\Clasificacion con IA\Clasificacion-de-documentos-con-IA
~~~

Usaremos [el portal del piloto](https://localhost:9443/#procesamiento).
El piloto tiene usuarios, documentos, base y broker separados del entorno local
que puedas tener abierto en otro puerto. Configura el perfil y ejecuta el lote
dentro del mismo portal.

## 1. Colocar la API key

Abre el archivo oculto .env de la raíz con un editor de texto bajo Usuario.
Busca esta línea y pega allí la clave privada de OpenAI:

~~~dotenv
APP_AI_API_KEY=
~~~

Modifica la línea existente y guarda el archivo con el nombre exacto .env,
sin extensión .txt y con una sola entrada APP_AI_API_KEY.
La clave la aporta el responsable con saldo existente. No se
compra crédito ni se cambia facturación desde este proyecto. No pegues la clave
en el chat, el prompt, una captura, .env.example ni archivos del frontend.

Mantén APP_AI_ENABLED=false en el .env raíz. El lanzador activa únicamente el
worker del piloto cuando existe una autorización concreta de consumo. La API y
el proceso de ingreso no reciben la clave.

El valor se lee al arrancar/recrear el worker; guardar .env no actualiza un
contenedor que ya esté corriendo. start-paid recrea ese worker después de validar
la autorización. No hace falta reconstruir la imagen para cambiar la clave.

## 2. Arrancar el entorno de prueba

Abre Docker Desktop con motor Linux. Desde PowerShell, en la carpeta del proyecto,
con tu cuenta Usuario:

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot prepare
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot build
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot up
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot status
~~~

Estos pasos preparan servicios y el PDF ficticio; **no envían el PDF a OpenAI**.
El worker de consumo queda detenido.

Abre [HTTPS del piloto](https://localhost:9443/) e inicia sesión:

- Usuario: pilot_admin.
- Contraseña: valor de APP_PILOT_BOOTSTRAP_ADMIN_PASSWORD en el mismo .env raíz.
- Fondo documental: UFM.

La contraseña del portal y la API key son credenciales distintas. Si HTTPS muestra
un error, revisa el certificado sin omitir su validación. La CA de desarrollo ya
tiene confianza autorizada para Usuario.

## 3. Ingresar o cambiar el prompt

1. Abre **Documentos y metadatos**, selecciona **UFM** y entra en **Perfiles**.
2. Pulsa **Nueva versión**. Si aún no hay perfil, usa **Crear primer perfil**.
3. Escribe un nombre que identifique la evaluación, por ejemplo: UFM — evaluación 01.
4. Pega el prompt en **Instrucciones de descripción**.
5. Revisa **Campos a recuperar**. El prompt y esta lista deben corresponderse.
6. Completa **Motivo de esta versión**, por ejemplo: Evaluación inicial con PDF ficticio.
7. Pulsa **Guardar nueva versión** y confirma que aparece **Activa**.

Solo el superusuario administra perfiles. Una nueva versión conserva el historial.
Para la primera prueba, guarda la versión antes de iniciar el lote y de autorizar
el envío. En cuanto el worker toma un intento, captura el perfil de esa ejecución;
cambiar el prompt después conserva el resultado anterior.

Borrador de evaluación editable:
[prompt-evaluacion-ufm.txt](examples/prompt-evaluacion-ufm.txt).

El archivo de ejemplo está versionado y solo contiene instrucciones genéricas.
Para un borrador privado puedes usar .local/pilot/prompt-evaluacion.txt.
Editar un archivo de texto sirve para preparar el prompt. Para aplicarlo, copia su
contenido al campo del portal y guarda una nueva versión. El perfil activo se
almacena en PostgreSQL, no se lee automáticamente de ese archivo ni de una variable
APP_PROMPT.

## 4. Definir los campos

Para comenzar, conserva estos ocho campos del perfil inicial:

| Identificador | Tipo de dato del portal | Obligatorio |
| --- | --- | --- |
| titulo | Texto | Sí |
| tipo_documental | Texto | Sí |
| fecha | Fecha completa | No |
| personas | Lista de textos | No |
| instituciones | Lista de textos | No |
| asunto | Texto | No |
| idioma | Texto | No |
| resumen | Texto | No |

Los identificadores usan minúsculas, números y guion bajo, empezando por una letra.
Fecha completa significa AAAA-MM-DD. Un campo obligatorio ausente puede hacer
fallar la validación; usa esa opción cuando realmente exijas ese dato para terminar.

Para pedir otro metadato, añade su campo y describe en las instrucciones qué
significa y cuándo dejarlo vacío. Escribirlo solo en el prompt no crea una columna
de salida. La interfaz permite hasta 32 campos y categorías permitidas en campos
de texto. Los cambios se guardan como otra versión.

El borrador puede adaptarse a otros tipos. Antes del envío, alinea sus
instrucciones con el PDF y con la lista/tipos de campos; guardar un prompt para
actas no convierte una carta en acta ni cambia el esquema de fechas.
Autores normalizados/prioridad, relaciones vectoriales, confianza institucional
alto/medio/bajo y Excel automáticos pertenecen a F009, todavía propuesta. Un campo
de texto o una instrucción por sí solos no implementan esas funciones.

## 5. Poner el PDF ficticio en cola

El arranque deja una copia de PILOT001.pdf en incoming del volumen del piloto.
Su original de prueba está en .local/pilot/fixtures/PILOT001.pdf.

En el portal, entra en **Ingreso**, elige **UFM** y pulsa **Iniciar lote**.
Después consulta:

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot describe
~~~

Debe indicar PILOT001, una página, estado queued y cero llamadas antes del primer
envío. Estar en cola significa que todavía espera al worker; no acredita consumo
de IA ni procesamiento completado.

No copies de nuevo el mismo código para repetir una evaluación: la ingestión
duplicada se omite y queda registrada. Tampoco reemplaces el PDF de prueba por uno
institucional; la autorización inicial está ligada a su hash.

## 6. Autorizar y ejecutar la primera prueba real

Antes del envío se confirma la prueba concreta: documento, modelo, perfil,
una petición y reserva conservadora de USD 1, dentro del techo global de USD 5.
La reserva no es el cargo exacto facturado. Los precios se revalidan antes de
consumir. La autorización dura una hora y se comprueba contra el intento/hash/perfil.

**Estos dos comandos corresponden a la fase de consumo y se ejecutan después de
la confirmación económica del responsable.**

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot approve --budget-usd 1 --reason "Evaluación concreta autorizada por el responsable" --confirm-paid-consumption
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot start-paid
~~~

approve registra la autorización; start-paid inicia el consumidor que puede hacer
la petición real. Tener saldo en la clave no los ejecuta automáticamente.

El primer piloto está limitado a una página, un PDF de hasta 1 MB, una petición y
4 096 tokens máximos de salida. No hay reintentos ocultos del SDK ni consolidación.

## 7. Evaluar el resultado

Abre el detalle de PILOT001 y su intento en **Documentos y metadatos**.
Verifica el estado Procesado, campos, páginas de evidencia, advertencias, modelo,
versión del perfil e historial. success significa resultado completo validado y
movimiento confirmado; no exige aprobación humana habitual.

El PDF ficticio tiene fecha 26 de noviembre de 2026, aunque lo analices otro día.
Esta es la referencia para revisar su extracción:

| Campo | Qué esperar |
| --- | --- |
| titulo | El título del PDF o una descripción fiel de la carta ficticia. |
| tipo_documental | Carta de presentación; se admite una formulación equivalente sustentada. |
| fecha | 2026-11-26. |
| personas | Ana Ficticia y Luis Ficticio. La lista no distingue sus roles. |
| instituciones | Vacío: no aparece una institución con nombre propio. No inferir UFM. |
| asunto | Presentación de una biblioteca imaginaria. |
| idioma | Español o equivalente. |
| resumen | Carta ficticia que presenta una biblioteca imaginaria, sin hechos añadidos. |
| Evidencia | Página 1 para cada valor presente; sin páginas para datos ausentes. |

Registra para cada prueba: fecha, código/ID del intento, modelo, versión del perfil,
campos correctos, datos inventados/omitidos, evidencia, advertencias y tokens de
entrada/salida reportados. Conserva las observaciones con acceso privado, por
ejemplo en .local/pilot/evaluaciones.md. No guardes contenido real en Git.

Los tokens reportados y una estimación son distintos de la factura del proveedor.
La validación técnica de JSON y páginas no demuestra exactitud archivística.

## 8. Repetir, detener y atender errores

Para comparar versiones, cambia una regla del prompt cada vez y anota el motivo.
El resultado anterior y su perfil se conservan. El piloto inicial autoriza un solo
envío; una segunda evaluación necesita concretar su alcance y otra confirmación
económica, incluso si queda presupuesto.

En **Fallidos**, **Reprocesar** crea otro intento con el perfil activo y conserva
el anterior. Requiere permiso y motivo. **Retirar** conserva PDF e historial y
registra quién, cuándo y por qué lo retiró. No borra el documento.

Si ves un resultado desconocido o timeout, revisa el historial antes de intentar
de nuevo: el proveedor pudo recibir la petición. Si aparece Requiere revisión por
un cambio de archivo/conflicto, conserva los archivos y revisa la causa.

Para parar el consumo y luego el entorno sin borrar datos:

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot stop-paid
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot stop
~~~

Parar no retira una petición ya enviada. Mantén volúmenes y colas; no uses purgas
ni down -v para repetir una prueba.

## Comparación preparada del prompt

F008D guarda [el prompt de cartas](examples/prompt-carta-presentacion.txt) como
perfil UFM v4, con los ocho campos originales. PILOT002 contiene la misma carta
ficticia para contrastar la finalidad de presentación con la respuesta v3.
El cambio configura criterios, sin insertar el resultado esperado como hecho.

El informe puntual de PILOT001 tiene dos hojas: valores/páginas con revisión
editable y contexto de ejecución. El JSON conserva el resultado completo.
Carpetas e instrucciones en el [manual de usuario](manual-usuario.md).
No existe todavía exportación masiva mediante un botón del portal.

Consultar la selección con scripts.pilot describe --code PILOT002 no consume IA.
Ejecutar otro análisis necesita la nueva confirmación descrita en
[F008D](features/F008D-evaluacion-induccion.md); no reutilizar la autorización cerrada.

## Referencias técnicas

- [Operación del piloto](pilot-linux.md): TLS, volúmenes y comandos.
- [Procesamiento y permisos](processing-local.md).
- [F008](features/F008-ia-real-piloto-proposal.md): estado real de verificación.
- [F009 propuesta](features/F009-clasificacion-archivistica-proposal.md).
- Plantilla inicial del perfil: backend/src/document_platform/domain/processing/defaults.py.
- Instrucciones técnicas fijas del adaptador: backend/src/document_platform/infrastructure/ai/openai.py, constante SYSTEM.
  Los cambios de evaluación se hacen en Perfiles; las instrucciones técnicas
  protegen identidad, evidencia y tratamiento del PDF.
