# Manual de usuario

## Actualización F010A — 2026-12-01

[Series y contexto administrativo](series-contexto.md) incorpora catálogo por fondo
e historial de correcciones. Solo el superusuario crea/renombra/desactiva series
y corrige datos administrativos; la identidad vigente se conserva.
La implementación se verifica en bases sintéticas. **La base real y el piloto
no se han migrado**; las funciones nuevas requieren esquema F010A en su entorno.
Esta actualización no incorpora revisión/aprobación descriptiva ni procedencia externa.

Guía base del 2026-11-30. Esta guía describe el piloto Docker/Linux y diferencia
sus funciones disponibles de las ampliaciones pendientes. El caso de práctica
es una carta ficticia del fondo UFM.

## Entrar y orientarse

Abrir [el portal del piloto](https://localhost:9443/). La cuenta inicial es
pilot_admin. Su contraseña inicial está en APP_PILOT_BOOTSTRAP_ADMIN_PASSWORD
del .env raíz, consultable en el editor local. Una contraseña cambiada en
Mi cuenta reemplaza la de inicio; editar el .env no restablece una cuenta existente.

El entorno nativo anterior usa otro puerto y la cuenta admin. Cada entorno tiene
sus propios usuarios y datos. El bloqueo de inicio de sesión cuenta cinco fallos
por nombre en quince minutos. Evita seguir probando una credencial que no corresponde.

Documentos y metadatos permite consultar resultados. Ingreso de documentos permite
administrar fondos y lotes. Usuarios y permisos y Perfiles requieren superusuario.
Auditoría muestra operaciones según el acceso permitido. Mi cuenta permite cambiar
la contraseña y cerrar las sesiones anteriores.

## Qué representa cada elemento

| Elemento | Significado |
| --- | --- |
| Fondo | Procedencia y ámbito de acceso, como UFM. No equivale al tipo carta o artículo. |
| Perfil | Instrucciones y campos que debe recuperar el motor. Cada cambio crea una versión. |
| Documento | PDF identificado por un código canónico y su hash. |
| Intento | Ejecución concreta del procesamiento, con modelo, perfil, uso y resultado propios. |
| Lote | Grupo finito de candidatos capturado al pulsar Iniciar lote. |
| Cola | Trabajos pendientes de un consumidor. Estar en cola todavía no significa extracción terminada. |

Los fondos ya se separan por carpetas, perfiles y acceso. El superusuario puede
usar Nuevo fondo en Ingreso. Cada usuario ordinario necesita permiso para la acción
y acceso al fondo. Los códigos son únicos en toda la aplicación: repetir CAB01
en otro fondo también se considera duplicado con la política actual.

## Preparar un perfil

En Documentos y metadatos, seleccionar el fondo y abrir Perfiles. Crear una nueva
versión con instrucciones de descripción y Campos a recuperar.

Se admiten hasta 32 campos, con identificador, etiqueta, tipo, obligatoriedad y
límites. Los tipos actuales son texto, fecha completa, lista de textos, entero,
número y booleano. Un campo de texto puede tener valores permitidos. Las fechas
completas usan AAAA-MM-DD. Una fecha parcial requiere un diseño compatible.

El prompt define el significado y la evidencia esperada; la lista de campos
define la estructura validada de salida. Pedir un dato solo en el texto no crea
su columna. Código y fondo proceden de la aplicación y no los adivina el modelo.

Hay una versión activa por fondo. Cambiarla afecta a los intentos que todavía no
han capturado su configuración. Los resultados anteriores conservan su perfil.
La elección automática de distintos perfiles según tipo documental pertenece a F009.

Para esta comparación se preparó el perfil UFM v4 con los mismos ocho campos
generales y [criterios de cartas](examples/prompt-carta-presentacion.txt).
El borrador para actas del responsable se conserva por separado.

## Dónde están los archivos

Dentro del contenedor, el volumen de documentos está en:

~~~text
/var/lib/document-platform/
  UFM/
    incoming/
    processing/
    success/
    failed/
~~~

incoming contiene entregas completas pendientes de ingreso; processing, los PDF
admitidos; success, los que terminaron sus metadatos; failed, los que requieren
atención. Los nombres internos pueden ser UUID: el portal conserva el código
documental para buscar sin depender del nombre físico.

En Docker Desktop, consultar el volumen documents del proyecto
document-platform-pilot. La ruta del contenedor no es una carpeta Windows
montada directamente. La aplicación administra movimientos y ubicaciones;
evitar reorganizar sus archivos a mano.

Carpetas locales para la práctica:

- .local/pilot/fixtures/: original ficticio de preparación. No es una bandeja vigilada.
- .local/pilot/evaluaciones/F008D/: copia JSON completa del resultado y contexto.
- .local/pilot/exports/outputs/f008d-20261130/: Excel de evaluación de PILOT001.

Los metadatos e historial canónicos están en PostgreSQL. Una carpeta success
contiene el PDF, no representa por sí sola el reporte de campos.

## Ingresar y procesar

El flujo operativo es perfil, entrega completa, lote, cola, worker, resultado y
movimiento confirmado. Una entrega .part se publica como .pdf al terminar.
Los archivos que llegan después de capturar un lote se atienden en otro lote.

En Ingreso, seleccionar el fondo y pulsar Iniciar lote. Pausar deja terminar la
admisión iniciada y detiene nuevas admisiones del lote. Reanudar continúa sus
pendientes. Detener cierra el lote y conserva lo pendiente para otro inicio.
Estos controles no retiran una petición externa que ya se envió.

El piloto tiene un consumidor de pago separado. El arranque normal de servicios
y la creación de un lote no lo activan. Tener saldo y clave tampoco autoriza un
envío. Consultar el [procedimiento económico](pilot-linux.md) y la ficha de la
prueba concreta antes de iniciar consumo.

PILOT001 ya terminó con perfil general v3. PILOT002 es una copia deliberada del
mismo contenido ficticio para comparar el perfil v4 bajo otro código de prueba.
Esto conserva el resultado anterior y no elude el control de códigos repetidos.
El piloto mantiene una página, hasta 1 MB, una llamada y máximo 4 096 tokens de
salida por autorización. No es una bandeja habilitada para documentos institucionales.

## Consultar y evaluar metadatos

Abrir Documentos y metadatos, UFM, Documentos, Ver detalle. Seleccionar el intento.
Se muestran valores, páginas de origen, observaciones, estado, perfil y modelo.
La pantalla presenta la suma de tokens; la API conserva entrada y salida.

Comparar cada campo con el PDF. Marcar correcto, incompleto, incorrecto o inventado;
anotar el valor esperado y la página que lo sustenta. Distinguir dato ausente de
dato ilegible o ambiguo. Procesado confirma la finalización técnica, pero no
certifica la exactitud archivística.

En la primera respuesta de PILOT001 coincidieron fecha, personas, idioma y páginas
de evidencia. El tipo quedó como Carta: faltó precisar presentación.
La segunda prueba evaluará esa precisión sin cambiar simultáneamente los campos.
También harán falta ejemplos de Navidad y cartas genéricas para comprobar que
la regla no clasifique todo como presentación.

## Reportes y exportación

Se puede consultar el resultado completo de los campos configurados mediante el
portal y la API autorizada. Completo no significa todos los hechos posibles del PDF.

Esta entrega incluye un Excel puntual de PILOT001, con Metadatos y Ejecucion,
más un JSON con valores, listas, nulos, páginas y advertencias. Las columnas de
revisión del Excel son editables y no modifican el registro de la aplicación.
Es una fotografía de la consulta; abrirlo no actualiza su contenido.

El botón de exportación masiva, reportes por fondo/tipo, registro maestro y
confianza alto/medio/bajo aún forman parte de [F009 propuesta](features/F009-clasificacion-archivistica-proposal.md).

## Atender fallidos y problemas

En Fallidos se consulta la causa. Reprocesar requiere permiso y motivo, crea otro
intento y conserva el anterior. Retirar de reintentos conserva el PDF, actor,
fecha, motivo e historial. No significa borrar físicamente el archivo.

Ante un resultado desconocido del proveedor, revisar el historial antes de
reintentar: pudo existir consumo aunque faltase la respuesta. Las nuevas acciones
económicas siempre requieren confirmación concreta.

Si solo se ve estado, revisar el permiso documents.content.read y el fondo.
Si no aparece un PDF, comprobar el fondo, la extensión final y que se inició un
lote posterior a la entrega. Para diagnóstico técnico usar [el manual técnico](manual-tecnico.md).

## Orígenes y preexploración F010B

Cuando el entorno tenga el esquema nuevo y orígenes autorizados, el superusuario puede
abrir **Orígenes y preexploración** desde Ingreso. La navegación permanece dentro del
subárbol del fondo. **Preexplorar** crea una selección; cada continuación procesa un
paso de atributos. Consultar cobertura, exclusiones y causa de parada, además de los
conteos. Un candidato con extensión PDF aún no está validado ni importado.

Los códigos y duplicados solo se comparan si se confirmó la convención del nombre;
**no comprobado** no equivale a cero duplicados. Cancelar conserva las observaciones
obtenidas durante su plazo de consulta. Cerrar la ventana intenta cancelar el recorrido
activo. No existe confirmación de importación o envío IA en esta pantalla.
[Uso detallado y límites](origenes-preexploracion.md). La base real sigue sin activar F010B.
