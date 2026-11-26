# F008 — Piloto operativo de OpenAI

- Estado: **propuesta; no implementada ni habilitada**.
- Solicitud: 2026-11-26, comenzar consumo real de IA.
- Rama documental: feature/plan-clasificacion-archivistica, desde develop d6f580d.
- Rama de implementación prevista: feature/ia-real-piloto.
- Relación: [F009](F009-clasificacion-archivistica-proposal.md) y [ADR 0010](../decisions/0010-clasificacion-archivistica-proposal.md).

## Objetivo y decisión a consultar

Procesar un lote acotado mediante OpenAI real y un worker Celery Linux, conservando
la API HTTPS, permisos, historial, movimientos y secretos de F005. La solicitud
habilita preparar este piloto; no determina todavía su presupuesto ni documentos.
No se ha realizado ninguna llamada de pago en esta entrega documental.

El despliegue Linux/Docker fue diferido expresamente a FINAL. Se propone adelantar
solo un entorno piloto aislado para empezar a consumir IA; la verificación y
publicación del despliegue institucional siguen después. Requiere aprobar ese
cambio de orden. No introducir un consumidor Celery Windows ni ocultar llamadas
operativas como si fueran pruebas simuladas.

## Alcance recomendado

1. Compose Linux de piloto: API con React compilado, worker de la misma aplicación,
   PostgreSQL y RabbitMQ. Cuatro procesos/servicios; sin servidor Vite ni nuevos
   microservicios, motor de grafos, dashboard externo o servicios de observabilidad.
2. Base, broker/credenciales, almacenamiento y cola aislados del entorno operativo.
   Un worker que arranca no debe consumir el backlog operativo existente.
3. HTTPS del piloto solo en loopback, por ejemplo localhost:9443. SQL y AMQPS
   verificados también en la red interna. Sin puertos administrativos públicos.
4. Certificados de servicio con SAN de los nombres internos y localhost donde
   corresponda, firmados por la CA de desarrollo ya autorizada. La CA y claves
   permanecen en archivos protegidos fuera del contexto de construcción. No se
   instala otra raíz ni se modifica la confianza de máquina silenciosamente.
5. Secretos exclusivamente en el .env raíz ignorado. El Compose permitirá solo
   variables explícitas por servicio; no inyectará todo el .env, credenciales SQL
   administrativas ni clave OpenAI a contenedores que no las necesiten. El secreto
   OpenAI corresponde al worker; el estado de configuración visible no expone la clave.
6. Aprovisionamiento SQL separado del arranque API, roles sin administración y
   usuario broker del consumidor con grants limitados a sus recursos de piloto.
   Verificar declaraciones, bind, retry y consumo realmente necesarios, y pruebas
   negativas de otras colas/vhosts. No ampliar el productor operativo a consumidor.
7. Contenedores sin root cuando sea posible, imagen local con dependencias fijadas,
   health checks y apagado/recuperación controlados. Archivos Windows bajo Usuario.
8. Primer envío manual de un PDF ficticio; después lote piloto autorizado de hasta
   10 PDF ficticios/no sensibles. Modelo y perfil quedan capturados por intento.
   Documentos institucionales requieren identificar el conjunto y verificar las
   condiciones de la cuenta antes de enviarlos o indexarlos externamente.
9. Límites por lote de documentos, llamadas y salida, estimación/reserva de consumo
   antes de nuevos envíos y consumo reportado por la API. Presupuesto monetario a
   fijar por el responsable. No prometer un coste exacto antes de medir PDF/imágenes.

La clave seguirá en APP_AI_API_KEY; no pedirla en chat. Las credenciales y rutas
específicas del piloto tendrán nombres documentados y validados, sin sobrescribir
los ajustes operativos actuales. Modelo inicial F005 configurable, sin sustitución
automática por un modelo más caro o con otro tratamiento de datos.

## Alternativas y dependencias

| Alternativa | Evaluación |
| --- | --- |
| Compose de piloto aislado | Recomendado: verifica Linux y evita exponer o alterar los servicios Windows actuales. Requiere adelantar Docker. |
| Worker Linux contra servicios Windows actuales | Posible, pero exige revisar listeners/firewall/DNS/SAN y acceso desde contenedores. No es un cambio equivalente a usar localhost. |
| Mantener Docker en FINAL | Conserva el acuerdo anterior; todavía no habilita el procesamiento automático real. |

F005 está en el develop observado (d6f580d). Su ficha aún registra un pendiente de
reinicio/grants del broker Windows; este plan no afirma haberlo cerrado. El piloto
se verifica con su propio broker. La situación del entorno operativo se conserva
como evidencia independiente, sin purgar colas ni leer/copiar cookies Erlang.

## Archivos previstos

- Compose/Dockerfile, exclusiones del contexto y scripts locales de piloto.
- config.py y composición del runtime para aislar ajustes de piloto.
- Aprovisionamiento de roles/grants y certificados, sin secretos en ejemplos.
- Registro de tarea y recuperación si la verificación Linux revela ajustes.
- Pruebas Linux con proveedor simulado y guía del envío manual real.
- Esta ficha, guías de operación, requisitos y evidencia de límites/coste observado.

## Aceptación antes de habilitar el piloto

- Desde el portal HTTPS del piloto, un PDF ficticio llega por AMQPS al worker Linux,
  obtiene metadatos reales, se mueve a success y presenta evidencia/modelo/perfil.
- Una clave inválida, cuota agotada, rechazo y respuesta desconocida conservan
  PDF/causa/historial. No provocar gastos o errores reales repetidos para probarlos;
  sus pruebas automatizadas usan simuladores.
- Verificar late ACK, reentrega tras terminar un proceso, recuperación después de
  rename y fencing; una entrega ocupada se conserva. No descartar silenciosamente
  un trabajo al agotarse reintentos de infraestructura.
- Ningún mensaje/documento del entorno operativo entra al piloto y viceversa.
- SQL/AMQP/HTTPS rechazan CA o hostname incorrectos y texto plano. Cifrado interno
  no se sustituye por la existencia de una red Docker.
- La clave no aparece en frontend, logs, Git, capas de imagen ni exportaciones.
- Los límites de lote detienen nuevos envíos; coste estimado y consumo reportado
  se distinguen. Un timeout puede implicar coste sin resultado recuperable.
- Registrar resultados observados, comandos, versiones y pendientes antes de merge.

## Riesgos, exclusiones y estado real

Confirmar Docker/WSL/recursos disponibles; no se instalaron ni modificaron aquí.
La confirmación previa de cifrado Windows no acredita por sí sola el volumen de
Docker/WSL ni sus respaldos. El primer piloto usará documentos ficticios.

No se incluyen publicación de imágenes/releases, Git remoto, acceso desde otros
equipos, migración de datos operativos, carga institucional masiva ni certificación
archivística. La automatización de pruebas sigue sin utilizar APIs de pago.

**Resultado de esta entrega:** propuesta y criterios documentados. Sin cambios de
servicios, base, ACL, confianza, SDK, .env o claves, y sin inferencias externas.
Pendientes: aprobar el adelanto de Docker/piloto, fijar presupuesto y conjunto de
prueba, y resolver las preguntas de F009. La implementación no comenzó.

Verificación documental del 2026-11-26: los siete archivos de esta planificación
pasaron validación de enlaces internos, sintaxis JSON y caracteres de control;
propietarios Usuario y git diff --check correctos. No se ejecutaron pruebas
funcionales nuevas porque esta rama cambia únicamente documentación.
