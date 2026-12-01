# Clasificación de documentos con IA

Plataforma institucional para ingresar PDF con OCR, procesarlos de forma asíncrona,
generar metadatos configurables y conservar trazabilidad del procesamiento y los fallos.

El backend local dispone de HTTPS, cuentas locales, permisos y auditoría persistida
en PostgreSQL con TLS. RabbitMQ está integrado por AMQPS. F004A incorpora un portal React
para cuentas y auditoría. F004B añade ingreso por carpetas para UFM, lotes con
controles, movimientos recuperables, estados e historial y publicación por AMQPS.
F005 incorpora el motor OpenAI, perfiles versionados, consulta de metadatos y gestión
de fallidos con pruebas sintéticas. F008 dispone de un piloto Docker/Linux aislado, aprobado para un PDF ficticio y un
techo de USD 5. F008B verifica Linux y F008C completa una primera petición real con
el PDF ficticio, resultado válido y movimiento a success. El worker de pago quedó
detenido y su autorización cerrada; otra petición requiere confirmación nueva.
La cola operativa Windows todavía no se procesa automáticamente.

## Desarrollo por features

Cada feature tendrá una ficha en `docs/features/` con alcance, exclusiones, rama,
decisiones, pruebas, evidencia y pendientes. Las recomendaciones se identificarán
como propuestas hasta su aprobación.

Flujo local: rama desde `develop` → implementación y verificación → commit → merge
en `develop`. Las ramas nuevas usarán `feature/nombre-feature` hasta nueva indicación.
No se renombrarán las
ramas existentes. Los releases tendrán versión y tag cuando cumplan criterios
acordados. Las publicaciones remotas requieren autorización expresa.

## Documentación

El [diagnóstico y plan incremental F010](docs/features/F010-evolucion-incremental.md)
organiza la especificación general recibida el 2026-12-01. La primera entrega
documenta el estado real y la línea base; las siguientes incorporarán series y
procedencia, exploración, importación, revisión e inventario por separado.
El perfil inicial será general configurable. RAG, vectores y OpenRouter quedan
fuera del alcance inicial; F009 se conserva como antecedente propuesto.

El [contrato F010A](docs/features/F010A-identidad-series-procedencia-proposal.md)
concreta identidad, series e historia administrativa y procedencia por entrega.
D04/D05 están aprobadas, con edición solo del superusuario e identidad vigente.
La [implementación F010A](docs/features/F010A-series-contexto-administrativo.md) incorpora
catálogo/contexto con revisiones; [uso y verificación](docs/series-contexto.md).
La migración se prueba en bases sintéticas; su aplicación real queda pendiente.

F010B incorpora [orígenes autorizados y preexploración](docs/features/F010B-origenes-preexploracion.md),
con D06.1–D06.6 aprobadas: catálogo, navegación y metadatos privados, inicialmente solo
para superusuario. [Uso y operación](docs/origenes-preexploracion.md). Se verifica con
orígenes/bases sintéticas, sin importación ni IA; la base real permanece sin migrar.

Para conocer y enseñar el programa: [manual de usuario](docs/manual-usuario.md),
[manual técnico](docs/manual-tecnico.md) y [ruta de inducción](docs/induccion.md).

Para comenzar las pruebas: [manual de evaluación de IA](docs/manual-evaluacion-ia.md),
con ubicación de la API key, edición del prompt y criterios del PDF ficticio.
Para decidir la recuperación de referencias: [ahorro de tokens](docs/ahorro-tokens.md)
y [consulta breve para Chat](docs/examples/consulta-generativa-ahorro-tokens.txt).

- [Requisitos y restricciones](docs/requirements.md).
- [Preguntas y decisiones pendientes](docs/open-questions.md).
- [F001: acuerdos de trabajo](docs/features/F001-project-agreements.md).
- [F002: base backend segura](docs/features/F002-secure-foundation.md).
- [F002A: secretos en .env](docs/features/F002A-secrets-env.md).
- [F002B: RabbitMQ con TLS](docs/features/F002B-rabbitmq-tls.md).
- [Publicar y ver mensajes de prueba](docs/rabbitmq-local.md).
- [F003: cuentas locales, permisos y auditoría](docs/features/F003-local-accounts-proposal.md).
- [Arrancar y probar usuarios por HTTPS](docs/identity-local.md).
- [F004A: portal React](docs/features/F004A-react-portal.md).
- [Compilar y utilizar el portal](docs/react-portal.md).
- [F004B: ingreso recuperable por carpetas](docs/features/F004B-ingestion-carpetas-proposal.md).
- [Operar UFM y sus carpetas](docs/ingestion-local.md).
- [F005: motor OpenAI y metadatos](docs/features/F005-procesamiento-ia-proposal.md).
- [Configurar y consultar metadatos](docs/processing-local.md).
- [F008: piloto aprobado, verificación Linux pendiente](docs/features/F008-ia-real-piloto-proposal.md).
- [Arrancar el piloto sin consumo de IA](docs/pilot-linux.md).
- [F008B: manual y preparación de la evaluación](docs/features/F008B-manual-evaluacion-ia.md).
- [ADR: aislamiento y autorización económica](docs/decisions/0011-piloto-linux.md).
- [F009 antecedente propuesto, reordenado por F010: clasificación, confianza y Excel](docs/features/F009-clasificacion-archivistica-proposal.md).
- [Contrato OpenAPI del piloto F008](docs/api/F008-openapi.json).
- [Contrato OpenAPI local F005](docs/api/F005-openapi.json).
- [Contrato de la entrega F003](docs/api/F003-openapi.json).
- [Desarrollo y verificación local](docs/development.md).
- [Arquitectura y patrones actuales](docs/architecture.md).
- [ADR aprobado: mensajería](docs/decisions/0001-messaging.md).
- [ADR: alcance local y TLS](docs/decisions/0002-secure-foundation.md).

Base aprobada: Python/FastAPI, PostgreSQL, RabbitMQ y Celery con una aplicación
modular y procesos API/workers separados. Docker Compose y el arranque de servicios
Linux institucionales se comprobarán en la feature final. F008 adelanta solo el
piloto aislado; no forma parte de F002.

## Protección de la información

Es requisito cifrar las comunicaciones y proteger los datos almacenados, incluidos
PDF, texto, base de datos, registros, respaldos y claves. La red interna de Docker
no sustituye TLS. El responsable confirma cifrado en las ubicaciones actuales; la
cobertura del despliegue y respaldos deberá comprobarse antes de usar datos reales.

La base local usa una CA privada de desarrollo. El responsable autorizó su confianza
en el almacén de la cuenta Windows Usuario; el almacén de la máquina no se modificó. Los
certificados y claves TLS se generan en `.local/`; las credenciales operativas se
guardan en el `.env` de la raíz. Ambos están ignorados por Git. No hay contraseñas
predeterminadas. Consulte la guía de desarrollo para arrancar HTTPS.

No incorporar documentos institucionales reales, credenciales, claves privadas ni
volcados de base de datos al repositorio. Las pruebas utilizarán datos sintéticos.

## Ingresar PDF de prueba

Consultar [Ingreso local — UFM](docs/ingestion-local.md). Arrancar API y proceso
de ingreso, depositar PDF completos en `.local/documents/UFM/incoming` y pulsar
**Iniciar lote** en [el portal HTTPS](https://localhost:8443/#ingreso). `En cola`
no equivale a metadatos completados. F005 verifica el motor con un arnés sintético;
el consumidor Linux del piloto se verifica en [F008](docs/pilot-linux.md).
El despliegue institucional queda en FINAL. Consultar [procesamiento](docs/processing-local.md).
El ayudante de depósito prepara `.part` y publica `.pdf` sin sobrescribir archivos.
