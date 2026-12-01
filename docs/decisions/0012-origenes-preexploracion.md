# ADR 0012 — Orígenes autorizados y preexploración de metadatos

- Estado: aprobado por el responsable el 2026-12-01 (D06.1–D06.6).
- Alcance autorizado de implementación: superusuario, fuentes/bases sintéticas,
  sin importación ni IA; base real sin cambios.
- Contrato: [F010B/D06](../features/F010B-origenes-preexploracion-proposal.md).
- Implementación y evidencia: [F010B](../features/F010B-origenes-preexploracion.md).

## Contexto

La ingestión existente opera sobre incoming administrado y crea trabajos al admitir.
La preexploración de la copia de trabajo necesita autoridad distinta y no debe ejecutar
ese flujo. Una ruta del navegador, una letra de disco o una bandera de solo lectura
no prueban identidad, contención ni permisos efectivos del proceso.

## Decisión

El operador del host provisiona una allowlist privada de raíces locales montadas y de
solo lectura, identificadas por volumen/directorio y revisión. El superusuario de la
aplicación registra orígenes/scopes con motivo, binding permitido y versión esperada.
Ambas acciones sources.manage y sources.explore quedan reservadas y no delegables.
El navegador usa UUID y componentes JSON dentro de la raíz virtual de cada scope/fondo.
No se infiere serie/fondo. Un cambio de autoridad invalida referencias anteriores.

El adaptador ancla accesos a handles/descriptores, rechaza enlaces/reparse, especiales,
hardlinks regulares, submontajes y nombres ambiguos. Comprueba solo lectura efectiva sin
modificar ACL ni escribir sondas. Las capacidades no comprobables fallan cerradas.
Orígenes de red necesitan una decisión aparte. Entre fondos, prefijos no pueden solaparse;
B rechaza conservadoramente raíces distintas del mismo dispositivo si no puede probar
su separación. Para subárboles disjuntos se usa un binding compartido con scopes separados.

La navegación enumera un nivel bajo demanda. La preexploración recorre atributos por
pasos y conserva metadatos privados en PostgreSQL, sin bytes PDF, hashes de contenido,
parseo, copia, admisión, jobs ni proveedores. Autoriza/revalida sesión, ámbito y revisiones
antes/después del I/O, sin mantener una transacción SQL mientras espera al origen.
Los nombres y motivos libres quedan fuera de la auditoría general.

Páginas de 20/máximo 100, pasos iniciales de 1000 atributos/2 s cooperativos, profundidad 128,
uno activo por actor/dos globales. Cuotas iniciales de 64 MiB por preview y 512 MiB global
sobre UTF-8 JSON contabilizado (selección/contadores/observaciones), también expirados
retenidos. Columnas SQL acotadas, índices/WAL y respaldos no son parte de esa medición.
Agotar cuota declara parcialidad/rechazo; no se impone máximo de documentos por fondo.

Los iteradores/cursores son locales a una instancia API, con ejecución de 15 min de
inactividad. Reiniciar interrumpe ejecución; el resultado privado se conserva consultable
hasta 24 h desde creación con cursor de lectura renovable. Cancelar conserva observaciones;
caducar no purga ni libera cuota. Revocaciones/cambios de scope o binding pueden invalidar
antes el acceso. Solo el actor propietario consulta resultados, incluso entre superusuarios.

## Consecuencias y límites

Una única instancia API, sin nuevo microservicio ni infraestructura de mensajería. El
presupuesto cooperativo no interrumpe una syscall bloqueada ni el timeout del navegador
cancela I/O. Las observaciones son parciales/mutables y no snapshot de contenido válido.
Aplicación real, fuentes reales, procedimiento de purga, importación F010C, autorización
IA F010D y despliegue institucional quedan pendientes de sus operaciones/entregas.
