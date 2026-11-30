# Procesamiento y metadatos con OpenAI — F005

Actualizado: 2026-11-26. F005 reúne motor, perfiles, resultados y gestión de fallidos.
La aplicación sigue usando cuentas locales y HTTPS en el mismo origen.

Para operar la primera prueba: [manual de evaluación de IA](manual-evaluacion-ia.md).
El prompt se guarda por versión desde Perfiles; la API key se guarda en el .env raíz.

## Qué está disponible

En **Documentos y metadatos**, seleccionar el fondo UFM y consultar documentos,
intentos y fallidos. El superusuario puede crear perfiles de descripción. Cada
versión define instrucciones, categorías y hasta 32 campos con tipo, obligatoriedad,
límites y páginas de evidencia. Una nueva versión se aplica a los próximos intentos;
las versiones y resultados anteriores se conservan.

Los valores y las páginas de evidencia requieren `documents.content.read`; tener
permiso de ver estados no concede acceso al contenido. No se sirve el PDF privado
ni los artefactos del motor mediante un directorio web.

**Límite operativo:** la API y el proceso de ingreso funcionan en Windows. El
consumidor Celery Linux se verificó con FakeProvider en el [piloto F008](pilot-linux.md),
aislado y con Docker. La primera inferencia real requiere clave y confirmación. F005 implementa el handler y su registro de tarea, y verifica el flujo
mediante un arnés sintético. No hay consumidor Windows alternativo. Configurar la
clave y arrancar el ingreso no empieza a analizar automáticamente la cola.

## Clave y ajustes

Editar únicamente el `.env` ignorado de la raíz, bajo la cuenta Windows Usuario:

```dotenv
APP_AI_ENABLED=false
APP_AI_PROVIDER=openai
APP_AI_MODEL=gpt-5.4-mini-2026-03-17
APP_AI_API_KEY=
```

Poner la clave real en `APP_AI_API_KEY`, sin enviarla por chat ni incorporarla a
`VITE_*`. Los nombres faltantes pueden añadirse de forma idempotente con:

```powershell
.\backend\.venv\Scripts\python.exe -B scripts/configure_ai_local.py
```

Este comando conserva los valores existentes y las ACL del archivo; no imprime
secretos ni hace inferencias. La activación queda deshabilitada hasta preparar el
worker final. Los cambios de configuración requieren reiniciar el proceso que los
usa. El SDK recibe la clave explícitamente desde Settings.

| Ajuste | Valor inicial | Función |
| --- | --- | --- |
| APP_AI_TIMEOUT_SECONDS | 120 | Plazo por petición externa. |
| APP_AI_LEASE_SECONDS | 600 | Lease superior al plazo externo más 30 segundos. |
| APP_AI_FRAGMENT_BYTES | 10000000 | Tamaño máximo por fragmento PDF. |
| APP_AI_FRAGMENT_PAGES | 25 | Páginas máximas por fragmento. |
| APP_AI_MAX_FRAGMENTS | 20 | Máximo de fragmentos por documento. |
| APP_AI_MAX_CALLS | 24 | Total de llamadas, incluidos reintentos y consolidación. |
| APP_AI_MAX_OUTPUT_TOKENS | 8192 | Límite de salida por llamada. |

El límite de ingreso sigue siendo 100 MB. No garantiza que cualquier PDF de ese
tamaño pueda analizarse: se prepara el plan completo antes del primer envío; una
página que no cabe, demasiados fragmentos o un plan fuera del presupuesto falla con
causa explícita. No se omiten páginas silenciosamente. La concurrencia inicial es
uno mediante bloqueo PostgreSQL y de archivo; ampliarla requiere otro diseño.

## Preparar y arrancar

Con dependencias instaladas y servicios PostgreSQL/RabbitMQ TLS disponibles:

```powershell
.\backend\.venv\Scripts\python.exe -m document_platform.identity_admin init-db
.\scripts\configure_processing_rabbitmq_windows.ps1
```

La migración 0003 es aditiva, conserva documentos y usuarios y limita los grants.
El preparador RabbitMQ conserva credenciales, CA, colas y mensajes; incorpora solo
configure/write de la cola failed. Puede requerir UAC para reiniciar el servicio
si la CLI local no puede importar las definiciones. No ejecutar durante pruebas
AMQPS en curso ni purgar colas para resolver un error.

Compilar React desde `frontend` con `npm.cmd run build`. Desde la raíz, ejecutar
en dos terminales PowerShell como Usuario:

```powershell
.\backend\.venv\Scripts\python.exe -m document_platform
```

```powershell
.\backend\.venv\Scripts\python.exe -m document_platform.ingestion_runtime run
```

Abrir [el portal HTTPS](https://localhost:8443/#procesamiento). En **Perfiles**,
crear una versión para UFM con las instrucciones y campos deseados. El ejemplo
[UFM](examples/ufm-metadata-profile.example.json) es ficticio y editable.
Para depositar archivos y controlar lotes, seguir [ingreso local](ingestion-local.md).
El segundo proceso admite/publica documentos y notificaciones pendientes; no
consume trabajos ni envía PDF a OpenAI.

## Estados y recuperación

`Procesado` significa resultado completo validado y movimiento confirmado a
`UFM/success/<intento>.pdf`. Los fallos definitivos mueven el PDF a `failed`.
Un conflicto o cambio de contenido preserva los archivos y muestra **Requiere
revisión**; no publica metadatos parciales como resultado válido.

**Reprocesar** exige permiso, fondo y motivo. Crea otro intento del mismo documento
con el perfil activo y modelo configurado; conserva código, hash y el intento
anterior. Un fallo de admisión se vuelve a someter a validación y unicidad.
**Retirar** elimina la elegibilidad de reintento; conserva PDF, evidencia, actor,
fecha y motivo en el historial y auditoría.

Los rechazos transitorios permiten hasta tres llamadas por fragmento dentro del
presupuesto global, con espera persistida y sin reintentos ocultos del SDK.
Credenciales, cuota, modelo no disponible, rechazo, salida incompleta o esquema
inválido tienen causas separadas. Un timeout o caída después de registrar un envío
puede implicar cargo: se marca **respuesta desconocida** y no se reenvía
automáticamente. Un reintento manual puede generar otro cargo.

El outbox conserva publicaciones fallidas. Tras diez fallos se bloquea; el control
**Reintentar publicación** del lote permite publicarlas de nuevo con motivo y
auditoría, sin repetir la inferencia. PostgreSQL conserva el estado real; la cola
failed recibe solamente identificadores y una causa, sin contenido.

## Privilegios

| Acción | Permiso y ámbito |
| --- | --- |
| Listados, detalle de estados e intentos | documents.read + fondo |
| Valores y evidencia del resultado | documents.content.read + fondo |
| Ver fallidos | failed.read + fondo |
| Reprocesar | failed.retry + fondo; admisión también processing.start |
| Retirar de reintentos | failed.dismiss + fondo |
| Crear/consultar perfiles e instrucciones | Superusuario de aplicación |
| Reintentar publicación de lote | processing.start + fondo |

Se revalida el permiso del actor antes de cada envío externo. Una revocación no
puede retirar una petición ya enviada; impide envíos posteriores y publicación
exitosa nueva. No concede administración SQL ni del host.

## Tratamiento y verificaciones pendientes

Responses API usa HTTPS público verificado, PDF en línea, salida bajo esquema,
`store=false`, sin herramientas, redirecciones, Files API ni conversaciones.
El contenido del documento se trata como datos, no como instrucciones ejecutables.
La validación comprueba forma, tipos y citas; no acredita exactitud factual.

Antes de datos institucionales, verificar condiciones de la cuenta, retención,
región, modelo, presupuesto y cifrado de datos/respaldos. `store=false` no equivale
a retención cero. No se han realizado llamadas reales de pago ni evaluado calidad
sobre documentos institucionales. F008 prepara el worker Linux y las pruebas de
ACK/redelivery con proveedor simulado, verificadas en Docker por F008B. El despliegue
institucional, volúmenes/respaldos cifrados y recuperación integral quedan en FINAL.
La primera petición real exige confirmación económica, sin añadir saldo.

La evidencia verificable y sus límites están en
[F005](features/F005-procesamiento-ia-proposal.md). El contrato HTTP estático es
[F005 OpenAPI](api/F005-openapi.json). No habilitar Swagger público ni exponer
artefactos privados como solución de diagnóstico.
