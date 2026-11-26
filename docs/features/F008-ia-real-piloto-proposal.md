# F008 — Piloto operativo de OpenAI

- Estado: **aprobado; implementación preparada, verificación Docker/Linux pendiente**.
- Aprobación: 2026-11-26, un PDF ficticio inicial y techo global de USD 5.
- Rama: feature/ia-real-piloto, desde develop 088f6ca.
- Operación: [guía del piloto](../pilot-linux.md).
- Decisión: [ADR 0011](../decisions/0011-piloto-linux.md).
- [F009](F009-clasificacion-archivistica-proposal.md) conserva su estado de propuesta.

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

## Verificación realizada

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

## Aceptación pendiente antes de merge

- Docker Desktop instalado, motor Linux operativo y recursos disponibles.
- Cerrar o explicar con evidencia la incidencia nativa de mtime en recuperación;
  la repetición aislada no sustituye una regresión completa consistente.
- Descargar las imágenes fijadas por digest y construir ambas imágenes; comprobar contexto,
  capas, variables y frontend sin secretos.
- Arranque Compose, permisos POSIX, health/readiness y portal HTTPS verificado.
- Pruebas dentro de Linux: suite completa, entrega Celery/late ACK, recuperación
  después de perder un proceso, grants negativos y separación respecto de Windows.
- Confirmación económica concreta del responsable, una petición real con el PDF
  ficticio, metadatos válidos, movimiento a success, uso reportado e historial.
- Registrar resultados reales y cualquier límite antes de integrar en develop.

## Riesgos y exclusiones

Docker no se encontró en PATH ni en las rutas habituales durante la preparación.
El usuario indicó que lo instalará; no se intentó instalarlo o aceptar su licencia.
Las imágenes están fijadas por versión/digest, pero todavía no fueron descargadas ni
ejecutadas. No declarar verificados los health checks ni el consumidor Linux.

El cifrado comunicado para Windows no acredita por sí solo volúmenes Docker/WSL
ni respaldos. Solo se usan documentos ficticios. Datos institucionales, calidad
archivística, autores prioritarios, corpus/vector, confianza y Excel pertenecen a
decisiones posteriores. No incluye despliegue institucional, acceso remoto,
publicaciones, migración del backlog ni purgas.

Esta rama permanece sin merge mientras la verificación requerida esté pendiente.
