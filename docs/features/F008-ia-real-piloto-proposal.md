# F008 — Piloto operativo de OpenAI

- Estado: **piloto ficticio verificado en Docker/Linux; una inferencia real
  autorizada completada el 2026-11-30**.
- Aprobación: 2026-11-26, un PDF ficticio inicial y techo global de USD 5.
- Rama: feature/ia-real-piloto, desde develop 088f6ca.
- Operación: [guía del piloto](../pilot-linux.md).
- Decisión: [ADR 0011](../decisions/0011-piloto-linux.md).
- [F009](F009-clasificacion-archivistica-proposal.md) conserva su estado de propuesta.

## Actualización del 2026-11-30

El responsable instaló Docker Desktop con motor Linux. [F008B](F008B-manual-evaluacion-ia.md)
entrega el [manual del operador](../manual-evaluacion-ia.md), prompt copiable y
verificación real de construcción/arranque/TLS. Pasaron 279 pruebas Linux (3 casos
exclusivos de Windows omitidos) y 53 pruebas nativas dirigidas. La CA y las claves
permanecieron iguales; se corrigieron certificados hoja, tmpfs y aislamiento de
pruebas. Se inspeccionaron capas/configuración/historial y código contra secretos
conocidos, sin coincidencias. El portal está en https://localhost:9443/.

Al verificar F008B, la clave estaba vacía y no se había enviado el PDF. El commit
b4676be ya estaba en develop al comenzar esa entrega; se conserva ese estado
observado. Posteriormente, [F008C](F008C-evaluacion-ahorro-tokens.md) completó la
aceptación real: PILOT001, perfil general v3 elegido por el responsable, una llamada
al modelo fijado, 845 tokens de entrada y 183 de salida. Resultado válido, PDF en
success con el hash intacto e historial guardado. El subtipo presentación no se
precisó; la calidad archivística necesita una evaluación más amplia. El worker
quedó detenido y la autorización cerrada.

## Objetivo y autorizaciones

Ejecutar el motor F005 mediante Celery Linux en un entorno aislado del backlog
Windows. El responsable aprobó adelantar esta parte de FINAL y se encargará de
instalar Docker Desktop con motor Linux. La instalación, licencia y posibles costes
quedan en sus manos. El despliegue institucional completo sigue en FINAL.

El responsable aporta una API key con saldo. No se añade dinero, compra crédito,
cambia facturación ni acepta una suscripción. Antes del primer consumo se requiere
una confirmación nueva para la prueba concreta, incluso dentro del techo de USD 5.
Las pruebas automáticas usan exclusivamente proveedores simulados.

Compose recibe variables explícitas en ejecución desde el .env raíz ignorado.
No se copia ese archivo ni se incorporan secretos mediante ARG, ENV de construcción
o compilación del frontend. La clave OpenAI solo llega al worker de consumo.

## Alcance implementado

1. Una imagen de aplicación con React compilado y procesos separados de API,
   ingreso y worker; PostgreSQL y RabbitMQ propios. Son cinco servicios de
   ejecución, incluyendo el ingreso que la propuesta inicial omitía de su cuenta.
   Inicializadores y contenedor de pruebas son tareas auxiliares.
2. Proyecto Compose document-platform-pilot; volúmenes, credenciales y vhosts
   propios. No se conectan los contenedores a PostgreSQL/RabbitMQ Windows.
   Solo se publica HTTPS en 127.0.0.1:9443; ningún puerto SQL/broker/administrativo.
3. HTTPS, SQL verify-full y AMQPS con CA/hostname verificados. Los certificados
   hoja usan la CA de desarrollo ya autorizada; no se instala otra raíz ni se
   cambia confianza. Un inicializador sin red prepara permisos POSIX de claves
   en volúmenes separados, sin modificar permisos de las fuentes Windows.
4. API/ingreso/worker como UID 10001, filesystem raíz de solo lectura, capacidades
   retiradas y temporales privados. PostgreSQL/RabbitMQ usan sus usuarios de
   imagen tras su inicialización. Sus UID y arranque deben comprobarse en Linux.
5. Aprovisionamiento SQL fuera de la API; productor y consumidor RabbitMQ
   distintos, sin tags administrativos y con recursos concretos. Las pruebas
   tienen otro vhost y un consumidor limitado a colas sintéticas únicas.
6. Usuario local pilot_admin, fondo UFM, perfil ficticio y PILOT001.pdf generado,
   de una página, con SHA-256. El arranque deposita el PDF, sin iniciar un lote.
   Las carpetas incoming/processing/success/failed residen en el volumen del piloto.
7. Cookies __Host-pilot-session y __Host-pilot-csrf separadas de las locales;
   Origin/CSRF siguen siendo obligatorios. Los puertos por sí solos no separan
   cookies del navegador. Ambos procesos locales son de confianza.
8. Worker de pago fuera del arranque normal, en perfil paid. La clave con saldo y
   un valor en .env no bastan para iniciarlo. La autorización privada vincula
   documento/hash, intento, perfil y modelo; caduca y permite una petición.
9. Modelo inicial fijo gpt-5.4-mini-2026-03-17, una página, PDF máximo 1 MB,
   sin consolidación, hasta 4 096 tokens de salida, SDK sin reintentos ocultos y
   service_tier=default. El historial SQL de intenciones limita el presupuesto
   conservador incluso después de reiniciar contenedores.
10. Reintentos de infraestructura conservan mensajes sin agotarse tras tres fallos;
    los reintentos de proveedor mantienen sus límites. La prueba Linux preparada
    verifica entrega real y pérdida del hijo Celery con FakeProvider, nunca OpenAI.

La reserva es USD 1 por intención registrada en la base persistente, máximo cinco
dentro del techo aprobado. No representa el cargo facturado. La autorización
inicial solo admite PILOT001 y una petición; cualquier ampliación exige nueva
decisión. Un timeout puede implicar consumo sin resultado, sin reenvío automático.

## Archivos

- Dockerfile.pilot, docker-compose.pilot.yml, .dockerignore y .gitattributes.
- deploy/pilot/: configuración TLS de PostgreSQL/RabbitMQ, inicialización de
  permisos, health checks y ejecución de pruebas.
- scripts/pilot.py y scripts/pilot_assets.py: preparación idempotente bajo Usuario,
  variables literales, comandos sin secretos en argumentos y bloqueo económico.
- config.py, pilot_cli.py, pilot_worker.py, processing_runtime.py y adaptador
  infrastructure/ai/pilot.py: composición y validación del piloto.
- Repositorio de llamadas y puerto de procesamiento: consulta de la intención
  confirmada; sin migración nueva ni cambios del esquema F005.
- Adaptadores HTTP de identidad/ingreso/procesamiento y main.py: selección de
  cookies por despliegue. Portal: aviso del piloto y causa de autorización pendiente.
- Pruebas de sesiones, contratos, guardas, SQL y worker Linux; guías, requisitos,
  ADR y [OpenAPI del piloto](../api/F008-openapi.json).

## Verificación de la preparación inicial — 2026-11-26

- Regresión completa nativa Windows: **272 pruebas pasaron** con PostgreSQL y
  RabbitMQ reales por TLS; proveedor de IA simulado. Evidencia privada:
  .local/feature-evidence/F008/regression-run1.txt.
- Pruebas posteriores de identidad/guardas/ledger: 35 pasaron; se corrigió la
  construcción de settings de la prueba de cookies. Su repetición pasó y confirma
  login/logout del piloto sin reemplazar o revocar la sesión local.
- Celery real, sin broker ni proveedor: **8 pruebas pasaron**, incluyendo cuatro
  casos con 50 reintentos previos. La tarea fija max_retries=None y shared=False;
  pasar None solo al método retry conservaba el límite predeterminado de Celery.
- Frontend: **32 pruebas pasaron**, lint y compilación correctos.
- Las cuatro etiquetas se consultaron en el registro oficial Docker Hub: existen
  para Linux/amd64 y se fijaron por digest. No se descargaron ni ejecutaron imágenes.
- Preparación privada ejecutada bajo Usuario: credenciales distintas del piloto,
  certificados hoja, broker definitions, fixture y autorización denegada por defecto.
  Se preservaron CA, secretos operativos existentes y DACL del .env.
- No se realizaron llamadas OpenAI, compra de saldo, publicación de imágenes,
  operaciones Git remotas ni borrado de bases/colas/volúmenes.

Ruff: 115 archivos con formato correcto; mypy: 79 fuentes correctas; pip check sin
incompatibilidades. Auditoría de 205 archivos sin valores privados; enlaces locales
y JSON de documentación válidos. Archivos modificados/nuevos, .env y carpeta privada
del piloto con propietario Usuario. git diff --check correcto. La última regresión
nativa se detalla a continuación; estas cifras no acreditan Linux.

Regresión posterior al cambio de cookies: **273 pasaron, 1 falló y 2 se omitieron**
(solo Linux). El fallo de recuperación de lease registró un cambio de mtime entre
preparar y ejecutar el movimiento; dispositivo, identidad, tamaño y SHA-256 del PDF
sintético permanecieron iguales. El motor conservó el PDF y lo bloqueó como changed,
conforme al control de huella. La repetición aislada pasó (23.73 s). No se conoce
qué originó el cambio de fecha y no se relajó la protección para ocultarlo. La
observación y su verificación Linux permanecen pendientes. Evidencia privada:
regression-final.txt y lease-repro.txt. Los ocho casos de política Celery se
verificaron aparte después de su corrección final.

## Aceptación actualizada

- Comprobados en F008B: Docker Linux, ambas imágenes, Compose, TLS, readiness,
  acceso del operador, ausencia de secretos conocidos y suite completa Linux.
- La recuperación de lease y la pérdida/reentrega Celery pasaron en Linux. Se
  conserva la observación nativa de mtime y sus evidencias, sin relajar la huella.
- Comprobados en F008C: clave configurada sin exposición, perfil general v3 y
  autorización económica concreta; una petición ficticia real, resultado completo,
  movimiento a success, conservación del hash, uso e historial persistidos.
- Worker detenido y autorización desactivada después de la prueba. Cualquier nuevo
  consumo requiere otra confirmación concreta; no se amplía el piloto.
- F008 completa su aceptación limitada al PDF ficticio. F009 y el despliegue
  institucional conservan sus decisiones y comprobaciones pendientes.

## Riesgos y exclusiones

Docker faltaba en la preparación del 2026-11-26. El responsable lo instaló y se
verificó el motor Linux el 2026-11-30; no se instaló ni aceptó licencia en su nombre.
Las imágenes fijadas por digest se descargaron/construyeron localmente y se ejecutó
el consumidor Linux con FakeProvider. No se publicaron imágenes.

El cifrado comunicado para Windows no acredita por sí solo volúmenes Docker/WSL
ni respaldos. Solo se usan documentos ficticios. Datos institucionales, calidad
archivística, autores prioritarios, corpus/vector, confianza y Excel pertenecen a
decisiones posteriores. No incluye despliegue institucional, acceso remoto,
publicaciones, migración del backlog ni purgas.

La preparación inicial se dejó sin merge. Al iniciar F008B se observó b4676be en
develop; se conserva ese estado recibido. Ese commit no acreditaba por sí solo la
aceptación real, completada posteriormente en F008C. Los requisitos institucionales
posteriores mantienen sus límites; esta aceptación no autoriza datos sensibles.
