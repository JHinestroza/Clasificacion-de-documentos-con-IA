# ADR 0011 — Piloto Linux aislado y consumo explícito

- Estado: **aprobado el 2026-11-26; ejecución Linux con proveedor simulado y una
  petición real ficticia autorizada verificadas el 2026-11-30**.
- Feature: [F008](../features/F008-ia-real-piloto-proposal.md).
- Antecedente: punto 1 de [ADR 0010](0010-clasificacion-archivistica-proposal.md).
- Operación: [piloto Linux](../pilot-linux.md).

## Decisión

Adelantar únicamente un piloto Docker Compose con motor Linux para ejecutar Celery
y OpenAI, separado de los servicios nativos Windows y sus documentos. El responsable
instalará Docker Desktop y resolverá sus términos/licencia. El despliegue
institucional y su verificación de almacenamiento/respaldos siguen en FINAL.

Conservar una aplicación modular y una imagen común. API HTTPS con React, ingreso
y worker son procesos distintos; PostgreSQL y RabbitMQ completan los cinco servicios.
No se añaden microservicios, servidor Vite ni servicios vectoriales en F008.

Compose mapea las variables necesarias de cada servicio en tiempo de ejecución.
El .env raíz ignorado es su fuente, con lectura literal para evitar expansión de
valores que contengan signos de dólar. No hay secretos en imágenes ni frontend.
La API y el ingreso no reciben la clave OpenAI; solo la recibe el worker de pago.
El aprovisionador SQL recibe credenciales administrativas; la API no las recibe.

## Aislamiento y TLS

Proyecto, base física, broker, vhosts, contraseñas y volúmenes propios. No se
conectan los contenedores al backlog Windows. El único puerto publicado es
127.0.0.1:9443. Las cookies del piloto llevan nombres propios, ya que el navegador
comparte las cookies de un host entre puertos.

Todas las conexiones de aplicación verifican TLS e identidad del servidor, incluso
en la red Docker. Certificados hoja firmados por la CA de desarrollo previamente
autorizada, sin instalar nueva confianza. Claves privadas en archivos protegidos,
fuera del contexto de construcción y montadas con permisos POSIX por servicio.

Productor y consumidor tienen credenciales/grants distintos y recursos concretos.
Las pruebas usan otro vhost y colas únicas; su consumidor no puede tomar la cola
del piloto. El worker de pruebas inyecta FakeProvider y no tiene clave real.

## Autorización económica

El responsable aprobó un techo de USD 5 y un primer PDF ficticio. Aporta la clave
con saldo; nunca se añade dinero ni se modifica facturación. Cualquier acción
económica requiere consultarle. Se pide confirmación fresca para la prueba
concreta antes de hacer consumo real, también dentro del techo.

El arranque normal no inicia el worker de pago. Su perfil requiere modo explícito
y un archivo privado de autorización, de hasta dos horas de vigencia, vinculado al
intento, hash, perfil y modelo. El ayudante lo emite por una hora. Solo una petición
con PILOT001, una página, máximo 1 MB y 4 096 tokens de salida.

Reserva conservadora: USD 1 por intención SQL persistida, hasta USD 5 en total;
reiniciar contenedores no reinicia el contador. Precio revisado con antigüedad
máxima de siete días. Una respuesta desconocida puede tener coste y no se reenvía
automáticamente. No se promete un cargo exacto ni que una clave con saldo limite
el gasto por sí misma.

Modelo fijo inicial gpt-5.4-mini-2026-03-17 y service_tier=default. Referencia
revisada 2026-11-26: entrada USD 0.75/millón, salida USD 4.50/millón, contexto
400 000 y posible recargo regional del 10 %. Incluso usando el contexto completo
y 4 096 tokens de salida, la estimación es USD 0.3502752 con ese recargo; se reserva
USD 1. Se revalida antes de la prueba. El uso reportado no es una factura.

## Consecuencias y límites

Se conserva la recuperación/outbox/historial de F005. Una interrupción de
infraestructura no agota el mensaje tras tres reintentos; los fallos confirmados de
proveedor siguen limitados. success exige resultado completo validado y movimiento
confirmado. Retirar fallidos conserva el PDF y la auditoría.

Los volúmenes Docker/WSL y respaldos requieren comprobar cifrado antes de datos
reales. La verificación nativa no sustituye la ejecución Linux. No integrar F008
en develop hasta completar los criterios de su ficha. No publicar imágenes,
releases ni cambios remotos sin autorización.

## Fuentes primarias

- [Compose: variables por servicio](https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/).
- [Docker: contexto de construcción y exclusiones](https://docs.docker.com/build/concepts/context/).
- [Imagen oficial PostgreSQL 18](https://github.com/docker-library/postgres/tree/master/18/bookworm).
- [RabbitMQ: definiciones](https://www.rabbitmq.com/docs/definitions) y [TLS](https://www.rabbitmq.com/docs/ssl).
- [OpenAI: modelo, snapshot y precios](https://developers.openai.com/api/docs/models/gpt-5.4-mini).

Las fuentes no acreditan la ejecución por sí solas. F008B conserva la evidencia
local del arranque, TLS, imagen y pruebas Linux del 2026-11-30.
[F008C](../features/F008C-evaluacion-ahorro-tokens.md) conserva la aceptación de la
única petición real ficticia autorizada, uso e historial; worker detenido y
autorización cerrada después de completarla. No amplía la decisión de arquitectura
ni permite otro consumo con la misma autorización.
