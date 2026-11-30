# Piloto Linux aislado — F008

Actualizado: 2026-11-30. Docker Desktop con motor Linux disponible y construcción
local comprobada. API, ingreso, PostgreSQL y RabbitMQ disponibles por TLS; 279
pruebas Linux pasaron y tres exclusivas de Windows se omitieron. Consultar
[resultados F008B](features/F008B-manual-evaluacion-ia.md).
[F008C](features/F008C-evaluacion-ahorro-tokens.md) completó una petición ficticia
real con perfil general v3: succeeded, 845 tokens de entrada y 183 de salida.
Worker detenido y autorización desactivada. Consultar el resultado no consume IA.
Usa PILOT001.pdf ficticio y, para la comparación solicitada F008D, PILOT002 con el
mismo contenido y perfil nuevo. No sustituye el entorno Windows existente.
Alcance y aceptación: [F008](features/F008-ia-real-piloto-proposal.md) y
[ADR 0011](decisions/0011-piloto-linux.md).
Contrato estático: [OpenAPI del piloto](api/F008-openapi.json).
Guía para el operador: [manual de evaluación de IA](manual-evaluacion-ia.md).

## Preparación

El responsable instaló Docker Desktop; mantener el motor Linux abierto. La instalación, licencia y cualquier coste los decide él. Este proyecto
no instala Docker ni acepta sus términos.

Ejecutar PowerShell en la raíz del repositorio como Usuario. Usar el entorno Python
ya preparado; no ejecutar los comandos bajo una cuenta Codex.

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot prepare
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot build
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot up
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot status
~~~

prepare conserva las credenciales operativas y añade contraseñas distintas
APP_PILOT_* al .env ignorado. Usa la CA existente para certificados hoja privados
en .local/pilot/tls; no instala confianza. Genera un PDF de una página, su hash,
definiciones RabbitMQ y una autorización denegada por defecto.

build construye la imagen local. up prepara permisos TLS en volúmenes Linux,
inicializa PostgreSQL/RabbitMQ del piloto y arranca API e ingreso. No inicia
worker de pago, no manda PDF a OpenAI y no añade saldo.

Las versiones y digests de imagen están fijados en Dockerfile.pilot y
docker-compose.pilot.yml. Se consultaron sus etiquetas oficiales el 2026-11-26;
su descarga, construcción local y ejecución se comprobaron el 2026-11-30.
Si falta Docker o el motor no es Linux, el ayudante se detiene.

## Renovar certificados del mismo piloto

Para los certificados antiguos sin identificador de autoridad, o una renovación
explícita de los mismos servicios con certificados aún vigentes, construir la
imagen y ejecutar:

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot build
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot renew-tls
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot up
~~~

renew-tls detiene solo el proyecto del piloto, reemite certificados con la misma CA
y claves, conserva los anteriores como previous-<huella>.crt y actualiza sus
volúmenes sin cambiar claves ni CA. No instala confianza. Rechaza diferencias en
claves/CA; esos cambios conservan su decisión de seguridad aparte. No desactivar
la validación TLS para resolver un certificado inválido.

## Entrar y poner el PDF en cola

Abrir [el portal del piloto](https://localhost:9443/) con Usuario:

- Usuario: pilot_admin.
- Contraseña: APP_PILOT_BOOTSTRAP_ADMIN_PASSWORD del .env raíz; consultarla en el
  editor local, sin pegarla en chat ni guardar capturas con secretos.
- Fondo: UFM.
- Documento preparado: PILOT001.pdf ficticio, una página.

La contraseña del piloto es distinta de la cuenta local de https://localhost:8443/.
Sus sesiones usan cookies diferentes. No omitir avisos de certificado: verificar
CA, vigencia y nombre si el navegador rechaza HTTPS.

En **Ingreso**, elegir UFM y pulsar **Iniciar lote**. El PDF pasará de incoming a
processing y aparecerá en cola. Se mantiene pendiente porque el worker de consumo
está detenido. En **Documentos y metadatos** se consultan su estado e historial.

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot describe
~~~

describe muestra IDs, hash, modelo, perfil y número de llamadas, sin contenido del
documento ni secretos. Antes del primer envío deben aparecer PILOT001, una
página, estado queued y cero llamadas. Después de la prueba completada muestra
succeeded, una llamada y el perfil/modelo utilizados, aunque cambie la configuración
actual. No repetir la carga ni el envío para consultar ese resultado.

Los PDF viven en el volumen documents del proyecto Compose. El original ficticio
de preparación está en .local/pilot/fixtures/PILOT001.pdf; esa carpeta no es una
bandeja de carga institucional ni se monta en el worker. No depositar más documentos
en este piloto sin ampliar su alcance.

## Comprobar Linux sin consumo

Con los servicios del piloto arrancados:

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot verify
~~~

Construye una imagen separada con herramientas de prueba y ejecuta la suite.
Las pruebas usan bases nuevas, vhost document_platform_pilot_checks y colas
sintéticas únicas. El worker de prueba inyecta FakeProvider y no recibe la clave
OpenAI. Se comprueban TLS, permisos, persistencia, entrega Celery y reentrega tras
perder el hijo. La bandera local de las pruebas conserva los contratos históricos;
los tests específicos verifican también las cookies y guardas del modo pilot.

No se purgan colas, bases ni volúmenes. Las bases de prueba y sus artefactos quedan
conservados en el entorno aislado. Registrar resultados antes del merge.

## Primera petición real: requiere confirmación económica

El techo autorizado es USD 5. La primera petición ya se realizó tras confirmación
concreta, con reserva USD 1. El procedimiento siguiente describe esa primera fase;
la autorización usada quedó cerrada y no habilita otra petición. El responsable
aporta APP_AI_API_KEY con saldo en el .env; la clave nunca se pide por chat.
El proyecto no compra crédito ni cambia facturación.

Antes de ejecutar start-paid, obtener confirmación nueva sobre PILOT001, el
modelo gpt-5.4-mini-2026-03-17, una petición y la reserva de USD 1, dentro del
techo global de USD 5. Revisar precio y condiciones vigentes. La reserva es una
cota conservadora de operación, no una factura.

Después de esa confirmación, el operador puede registrar la autorización concreta:

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot approve --budget-usd 1 --reason "Prueba concreta autorizada por el responsable" --confirm-paid-consumption
~~~

approve no hace inferencia: valida el PDF ficticio en cola y escribe una
autorización de una hora ligada a intento/hash/perfil/modelo. El siguiente comando
**sí habilita el consumo real** y solo se ejecuta después de la confirmación:

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot start-paid
~~~

El perfil paid arranca un único consumidor y recibe exclusivamente los secretos
necesarios. Hay una página, PDF máximo 1 MB, una petición, hasta 4 096 tokens de
salida, sin consolidación ni reintentos ocultos del SDK. Los precios guardados deben
tener menos de siete días. El registro SQL de intenciones no se reinicia al
reiniciar contenedores. Se rechaza un nuevo envío si el total de intenciones,
incluida la actual, excede la reserva presupuestada, con máximo de USD 5.

Comprobar resultado completo, evidencia, modelo/perfil/uso e historial, y el
movimiento confirmado a success. Un fallo o timeout preserva el PDF y la causa;
un resultado desconocido no se reenvía automáticamente. Reprocesar exige acción
auditada y otra confirmación. No modificar una autorización para saltar un bloqueo.

## Comparar el prompt con PILOT002

F008D prepara una copia del mismo fixture bajo el código de prueba PILOT002 y
perfil UFM v4. El resultado v3 de PILOT001 queda intacto. La admisión registra
el mismo hash como coincidencia de contenido; el código diferente es deliberado
para esta comparación sintética, no una política para duplicar documentos reales.

Consultar sin consumir:

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot describe --code PILOT002
~~~

Debe mostrar una página, queued, perfil v4 y cero llamadas. La autorización del
primer envío está cerrada. Después de una confirmación económica NUEVA que cubra
esta selección concreta, los comandos de consumo serían:

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot approve --code PILOT002 --budget-usd 2 --reason "Comparación concreta autorizada por el responsable" --confirm-paid-consumption
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot start-paid --code PILOT002
~~~

El importe 2 es el presupuesto acumulado de reservas del ledger: una del primer
intento y otra para esta petición. El techo global continúa en USD 5. No representa
un cargo real de USD 2 ni autoriza otras peticiones. Mantener el worker detenido y
approval false mientras no exista la nueva confirmación. La estimación y el alcance
están en [F008D](features/F008D-evaluacion-induccion.md).

## Parar y conservar el trabajo

~~~powershell
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot stop-paid
.\backend\.venv\Scripts\python.exe -B -m scripts.pilot stop
~~~

La parada permite terminar lo iniciado y conserva los volúmenes. No anula una
petición que el proveedor ya recibió. Volver a up no inicia el worker de pago.
No usar down -v, reset, prune, DROP ni purgas como parte de estas pruebas.

No ejecutar docker compose config sin control sobre su salida: puede resolver y
mostrar secretos. El ayudante usa .local/pilot/compose.env vacío, lectura literal
del .env y variables explícitas por servicio, sin pasarlas como argumentos.

## Límites pendientes

F008B comprobó construcción/arranque, red TLS, UID, ausencia de secretos conocidos
en capas y recuperación real Celery con FakeProvider. F008C añade la aceptación de
una inferencia real ficticia, con selección compatible, confirmación económica y
evidencia propia. La aceptación se limita al PDF ficticio. La calidad sobre otros
tipos requiere evaluación adicional; los nuevos consumos y el despliegue
institucional conservan sus decisiones y verificaciones propias.

El cifrado de Windows comunicado por el responsable no acredita por sí solo
volúmenes Docker/WSL y respaldos. Solo datos ficticios hasta comprobarlo. La
clasificación archivística, autores prioritarios, vector, confianza y Excel están
en [F009](features/F009-clasificacion-archivistica-proposal.md), todavía propuesta.
