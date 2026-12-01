# Requisitos y restricciones

Actualizado: 2026-12-01. Fuente: instrucciones del responsable del proyecto.
Este documento registra requisitos; no acredita funcionalidades implementadas.

## Especificación general y entregas incrementales — 2026-12-01

El prompt maestro recibido define el objetivo del producto y no una única entrega.
[F010](features/F010-evolucion-incremental.md) contrasta los requisitos RF-01–RF-39
y RNF-01–RNF-13 con el código, registra la línea base y ordena la evolución.
Cada incremento tendrá alcance, exclusiones, decisiones, aceptación y evidencia.
Pruebas, seguridad y documentación acompañan cada entrega.

La dirección actual prioriza un perfil general configurable y conserva las
diferencias por fondo cuando estén justificadas. Las propuestas anteriores de
perfiles por tipo/subtipo y recuperación vectorial de F009 no guían el alcance
inicial. No se ha aprobado un backend vectorial. El esquema y las acciones F010A
y F010B/D06 están aprobados con las restricciones de superusuario y prueba sintética registradas.
La unicidad global y normalización de códigos F004B permanecen operativas mientras
se concreta su revisión; no se reinterpretan documentos históricos.

## Acordado

| ID | Requisito |
| --- | --- |
| R01 | Trabajar por features con alcance, documentación, verificación y pendientes propios. |
| R02 | Mantener estado persistente e historial de documentos y trabajos para identificar avances y fallos. |
| R03 | Desarrollar inicialmente en Windows. Docker Compose con servicios Linux está aprobado; F008 adelanta un piloto aislado, inicialmente un PDF ficticio y máximo USD 5. El responsable instaló Docker Desktop con motor Linux; F008B verifica el piloto con proveedor simulado; F008C completa una petición real ficticia autorizada. El despliegue institucional completo permanece en FINAL. |
| R04 | Mover físicamente las copias administradas desde ingreso/procesamiento hacia `failed` o `success` mediante operaciones recuperables. El disco original queda fuera de la aplicación y el disco de trabajo es origen de solo lectura: nunca se retiran sus archivos. |
| R05 | Ingresar documentos desde una carpeta mediante una interfaz amigable con controles de inicio y parada. Definir pausa y cancelación por separado. |
| R06 | Evitar la ingestión duplicada por código y registrar el motivo; conservar códigos completos y ceros (CAB01/CAB02). RF-17 amplía la omisión vigente: distinguir código existente con igual SHA-256 de un conflicto con contenido diferente, sin sobrescribir ni eliminar automáticamente. Cambio previsto en F010C. |
| R07 | Configurar fondo y metadatos según los archivos o lotes, mediante configuración y prompts. La salida debe respetar un esquema validado. |
| R08 | Administrar usuarios mediante un superusuario de la aplicación y aplicar mínimo privilegio. |
| R09 | Distinguir permisos para consultar documentos, ver dashboard y reportes, iniciar, pausar, detener, reencolar y eliminar. El backend debe verificar los permisos. |
| R10 | Registrar fallidos con motivo y permitir reprocesarlos o retirarlos de la lista de reencolamiento. Retirar exige actor, fecha y motivo, conserva el PDF y la auditoría y no destruye resultados ni historial. |
| R11 | Cifrar todas las comunicaciones de la aplicación, incluidos documentos, credenciales y control, verificando la identidad del servidor. Proteger también los datos en reposo y sus copias; el mecanismo debe definirse y comprobarse. |
| R12 | Crear nuevas ramas `feature/nombre-feature` desde `develop` hasta nueva indicación; integrar localmente features verificadas. Conservar ramas anteriores. Preparar releases con versión y tag según criterios acordados. |
| R13 | Incorporar un dashboard avanzado más adelante; la consulta operativa de estados e historial debe acompañar al procesamiento. |
| R14 | `success` significa que pasó por la cola y terminó el procesamiento de metadatos. No requiere aprobación humana habitual. La intervención manual inicial atiende fallidos y sus acciones. |
| R15 | El responsable confirma cifrado en las ubicaciones actuales de datos. La cobertura de futuros volúmenes, respaldos y servidor se verificará antes del despliegue con documentos reales. Esta confirmación no es una auditoría técnica del host. |
| R16 | Guardar los secretos operativos en el `.env` de la raíz, excluido de Git. `.env.example` solo documenta nombres y valores ficticios/vacíos. Los certificados y claves TLS siguen en archivos protegidos referenciados desde la configuración. |
| R17 | Usar cuentas locales administradas por el superusuario. F003 implementa y verifica localmente sesiones revocables, permisos, auditoría y esquema PostgreSQL por TLS. |
| R18 | F005 consolida motor OpenAI con API key en .env, perfiles versionados, resultados completos y gestión auditada de fallidos. Aprobada el 2026-11-26. Pruebas sintéticas, sin inferencia de pago; el consumidor piloto Linux se verifica en F008. |
| R19 | Prioridad institucional de personas/autores y distinción de roles. El sentido de la prioridad y la lista concreta están por aclarar. |
| R20 | Clasificar cartas y subtipos (presentación, Navidad), artículos y otras agrupaciones. Definir el caso con/sin columna de Guatemala y conservar las características documentales pertinentes. |
| R21 | Referencias y recuperación vectorial quedan como objetivo futuro de F009, fuera del alcance inicial del prompt maestro. No instalar índices, generar embeddings ni implementar RAG; backend, corpus y autorizaciones se decidirán en su propia entrega. |
| R22 | Usar inicialmente un perfil general de campos descriptivos configurables; conservar perfiles por fondo ante diferencias institucionales reales. No crear perfiles únicamente por tipo documental. Exportar el inventario conforme a columnas y filtros acordados. |
| R23 | Identificar prioridad de revisión mediante evidencia, ambigüedades y contradicciones. La escala alto/medio/bajo de F009 sigue propuesta; no declarar porcentajes calibrados ni definir umbrales sin validación y política institucional. |
| R24 | Mantener un registro maestro de todo lo procesado y su historia, sujeto a permisos, además de los Excel por grupo. |
| R25 | Comenzar consumo real de OpenAI mediante F008 aprobada: piloto Linux/Docker aislado, primer PDF ficticio y techo USD 5. Confirmar cada prueba económica concreta antes del envío. Las pruebas automáticas siguen sin consumo de pago. |
| R26 | Usar un perfil archivístico institucional compatible con estándares de descripción, autoridades y relaciones; no basta clasificar visualmente ni añadir un nombre de norma. |
| R27 | Pasar a los contenedores solo las variables necesarias mediante Compose en ejecución. No copiar .env ni incorporar secretos en imágenes o frontend. |
| R28 | El responsable aporta la API key con saldo. Nunca añadir fondos, comprar crédito, cambiar facturación ni aceptar suscripciones. Consultar antes de toda acción económica, incluso dentro del techo del piloto. |
| R29 | Distinguir disco original, disco de trabajo de solo lectura y almacenamiento administrado. La copia inicial del original es un procedimiento institucional externo. |
| R30 | Explorar orígenes autorizados mediante identificadores y rutas relativas validadas, con navegación bajo demanda y descubrimiento recursivo controlado de PDF. No aceptar rutas arbitrarias ni gestionar dispositivos físicos. |
| R31 | Presentar preexploración y confirmación de importación sin copias ni IA: conteos, tamaños, códigos, duplicados potenciales y errores según las verificaciones realizadas. SHA-256 confirma contenido durante admisión, no por semejanza de nombre. |
| R32 | Copiar por documento a almacenamiento administrado con temporal, hash, validación, publicación sin reemplazo y procedencia; importar por lotes recuperables con capacidad acotada y continuidad de admitidos al desconectar el origen. |
| R33 | Separar UUID, código archivístico, nombre/ruta original, ruta administrada y SHA-256. Revisar formatos y grafía oficial sin perder ceros, sobrescribir documentos ni cambiar unicidad hasta confirmación. |
| R34 | Incorporar series opcionales por fondo con integridad en PostgreSQL, asignación explícita y corrección autorizada/auditada. Código, fondo, serie, caja, carpeta y número documental proceden de personas o inventario validado, nunca de IA. |
| R35 | Conservar campos configurables, evidencia y versiones. Evaluar ausencias, aplicabilidad y fechas históricas sin inventar precisión ni reinterpretar resultados previos; palabras clave como lista, con reglas institucionales pendientes. |
| R36 | Permitir revisar PDF administrados y corregir/completar/aprobar descripciones con autorización e historia propias. Separar propuesta IA y aprobación archivística; reprocesar no sobrescribe aprobaciones y success conserva su significado técnico. |
| R37 | Consultar inventario por fondo, serie, código y estados; exportar las 18 columnas recibidas más código/fondo, distinguiendo propuesta y aprobación, preservando ceros/fechas y evitando interpretación como fórmulas. La importación de Excel sigue por concretar. |
| R38 | Separar explorar, importar/admitir y autorizar IA. Seleccionar una carpeta o admitir documentos no autoriza consumo generativo; reutilizar RabbitMQ/Celery sin infraestructura adicional. |
| R39 | F010A D04/D05 aprobadas el 2026-12-01: catálogo e historial administrativo con identidad vigente; solo el superusuario administra series/corrige contexto. Acciones no delegables y grants SELECT/INSERT en tablas nuevas. Migración solo en bases sintéticas; no aplicarla todavía a la real. |
| R40 | F010B D06.1–D06.6 aprobadas el 2026-12-01: binding privado de origen local de solo lectura, scopes virtuales, navegación y preexploración de metadatos acotadas, sin lectura PDF/importación/IA. Solo superusuario; probar exclusivamente orígenes/bases sintéticas y mantener la base real sin cambios. |

El superusuario de la aplicación no implica permisos de administrador del sistema,
de Docker o de PostgreSQL. El acceso a documentos y reportes deberá considerar el
alcance autorizado, por ejemplo por fondo, además del permiso de ejecutar una acción.

## Restricciones persistentes

- Consultar cambios relevantes de arquitectura, infraestructura, autenticación,
  seguridad, base de datos o alcance antes de implementarlos.
- No publicar código, imágenes, releases ni realizar operaciones Git remotas sin
  autorización expresa. Los merges locales de features verificadas están autorizados.
- No ejecutar borrados destructivos de datos o volúmenes sin autorización.
- No enviar documentos reales a proveedores de IA u otros servicios externos sin
  autorización. Utilizar documentos sintéticos durante las pruebas.
- No guardar secretos ni contenido documental en logs; limitar sus datos y proteger
  el acceso al historial y a la auditoría.
- No declarar una función terminada sin implementación, verificación y evidencia.
- No habilitar comunicaciones en texto plano ni desactivar la verificación de
  certificados. HTTPS y conexiones TLS verificadas serán obligatorias en los
  componentes seleccionados, también dentro de la red de Docker.

## Base técnica aprobada

- FastAPI, PostgreSQL, RabbitMQ y Celery; aplicación modular con API/workers separados.
- Docker Compose y contenedores Linux; excepción aprobada F008 para piloto aislado.
  Despliegue institucional completo en FINAL.
- F002: backend local, configuración segura, certificados y pruebas TLS. La
  integración con servicios reales y la ejecución Linux no son parte de su cierre.

## Recomendaciones y detalles pendientes

- Reintentos automáticos limitados para errores transitorios y evaluación manual
  de fallidos definitivos; la base de datos conserva el historial, aunque exista
  una cola separada de fallidos.
- Una reejecución autorizada crea un intento para el mismo documento, no una nueva
  ingestión que entre en conflicto con el control de código repetido.
- Perfiles, esquema de metadatos y prompts versionados por ejecución. Proveedor elegido: OpenAI; las
  pruebas usarán un simulador hasta verificar su integración y tratamiento real de datos.
- Un fallo puede ocurrir antes o después de generar artefactos parciales. Solo una
  ejecución completada publica metadatos válidos; se conserva la causa y etapa del
  fallo para diagnóstico. La retirada lógica no debe borrar esa evidencia.
- Mover con registro recuperable: renombrar de forma atómica donde sea posible; si
  cruza unidades, copiar a temporal, verificar contenido, publicar destino y solo
  entonces retirar origen. Probar reinicios entre pasos antes de habilitarlo.

## Secuencia propuesta de features

| Feature | Resultado demostrable propuesto |
| --- | --- |
| F001 — Acuerdos de trabajo | Requisitos, decisiones pendientes y ficha verificable de esta entrega documental. |
| F002 — Base backend segura | API HTTPS local, configuración validada, secretos en archivos, certificados y pruebas TLS. Docker y servicios reales se verifican en la feature final. |
| F002A — Secretos en .env | Migrar credenciales sin rotarlas, validar lectura literal y mantener redacción de errores y exclusiones de Git. |
| F002B — RabbitMQ local TLS | Broker real, permisos mínimos y cola sintética verificable en Windows; sin worker Celery. |
| F003 — Usuarios y permisos | Cuentas locales, sesiones revocables, permisos y auditoría implementados y verificados con PostgreSQL TLS nativo Windows. |
| F004A — Portal React | Portal React de acceso, cuentas, permisos y auditoría verificado en navegador por HTTPS con confianza autorizada para Usuario. |
| F004B — Ingreso por carpetas (verificado) | [Alcance aprobado para UFM](features/F004B-ingestion-carpetas-proposal.md): carpeta por fondo, ingreso recuperable, estados e historial y publicación RabbitMQ. |
| F005 — Procesamiento OpenAI aprobado | [Entrega consolidada](features/F005-procesamiento-ia-proposal.md): motor PDF, perfiles, metadatos, recuperación y fallidos implementados con pruebas sintéticas. Cuenta/datos reales y worker Linux conservan verificaciones posteriores. |
| F006 — Metadatos configurables | Perfiles y esquema versionados incluidos en F005. |
| F007 — Resultados y operación | Consulta y acciones auditadas sobre fallidos incluidas en F005. Dashboard/reportes avanzados posteriores. |
| F008 — Piloto real (aprobado) | [Entorno aislado](features/F008-ia-real-piloto-proposal.md) verificado en Docker/Linux con simulador y una inferencia real ficticia autorizada, documentada en [F008C](features/F008C-evaluacion-ahorro-tokens.md). Un PDF ficticio inicial, techo USD 5, Compose con variables en ejecución y confirmación económica antes del consumo. |
| F008D — Comparación e inducción | [Preparación sin consumo](features/F008D-evaluacion-induccion.md): prompt de cartas, perfil v4, selección acotada de PILOT002, reporte puntual privado y manuales de usuario/técnico/inducción. Otra inferencia exige confirmación concreta. |
| F009 — Antecedente archivístico (propuesta) | [Propuesta histórica](features/F009-clasificacion-archivistica-proposal.md) reordenada por el prompt maestro. Vectores y perfiles por tipo quedan fuera del alcance inicial; conservar decisiones y preguntas todavía pertinentes. |
| F010 — Diagnóstico y plan incremental | [Primera entrega documental](features/F010-evolucion-incremental.md): arquitectura y flujos contrastados, brechas, línea base, riesgos y secuencia verificable; sin modificar aplicación ni aplicar migraciones. |
| F010A — Series/contexto aprobados | [Implementación](features/F010A-series-contexto-administrativo.md) de D04/D05: tres tablas con historia inmutable, API/React, edición solo del superusuario y migración verificada únicamente en bases sintéticas. La identidad vigente se conserva; la aplicación real y procedencia B/C siguen pendientes. |
| F010B — Orígenes/preexploración aprobados | [Implementación](features/F010B-origenes-preexploracion.md) de D06.1–D06.6: catálogo privado, navegación y spool de metadatos por scope, solo superusuario; fuentes/bases sintéticas, sin importación ni IA. Aplicación real pendiente. |
| F010C–F010G — Entregas previstas | Importación recuperable → progresividad y autorización IA → perfil/revisión → inventario/Excel → cierre de integración. Las propuestas de esquema, permisos e infraestructura se concretan antes de su implementación. |
| Final — Despliegue Linux | Docker/Compose, servicios PostgreSQL/RabbitMQ reales, workers Linux, cifrado de almacenamiento, integración, reinicios y evidencia de ejecución completa. |

La base técnica y F002/F002B/F003/F004A/F004B/F005/F008 están aprobadas. F008 completa
la aceptación del piloto Linux con un PDF ficticio; otra petición necesita
confirmación económica nueva. F009 conserva su propia propuesta y decisiones.
El dashboard y los reportes avanzados
se planificarán después. Las funciones de seguridad, historial y recuperación
acompañarán a las features que las necesitan; no serán un endurecimiento posterior.

## Actualización del 2026-11-12

RabbitMQ instalado y prueba real por TLS autorizada antes de Docker. El responsable
exige archivos bajo Usuario, sin propietarios Codex. F003 está implementada y verificada con PostgreSQL 18.7 nativo Windows y TLS.
La integración real local no sustituye el despliegue Linux/Compose de la feature final.

## Reglas concretadas para F004

Código completo sin extensión: CAB01.pdf → CAB01, CAB02.pdf → CAB02. Conservar
ceros; máximo de 100 MB por PDF. Controles por lote: pausar/detener finaliza la
admisión iniciada y conserva pendientes. React o Vue autorizado; F004A adopta React.

## Solicitud del 2026-11-26 — agrupar procesamiento y metadatos

El responsable pidió agrupar requisitos y eligió OpenAI con clave en el .env.
Aprobó [F005 consolidada](features/F005-procesamiento-ia-proposal.md) mediante
«Continuemos»: esquema/grants, perfiles, límites, portal y pruebas sintéticas están
autorizados. Se implementa esa entrega y se conserva F005A como antecedente sin
implementar. Pendientes: condiciones de la cuenta, tratamiento y calidad con datos
reales autorizados, y despliegue/consumidor Linux de FINAL.
