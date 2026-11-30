# F008B — Manual y preparación de la evaluación de IA

- Estado: **manual y preparación verificados; sin consumo real de IA**.
- Solicitud: 2026-11-30, ubicar el prompt y la API key y comenzar pruebas.
- Rama: feature/manual-evaluacion-ia, desde develop b4676be.
- Alcance base aprobado: [F008](F008-ia-real-piloto-proposal.md).
- Operación: [manual de evaluación](../manual-evaluacion-ia.md).

## Alcance

Manual del operador con ubicación de APP_AI_API_KEY en el .env raíz, ruta exacta
del prompt en Perfiles, ejemplo genérico copiable, campos configurables, criterios
de PILOT001, tratamiento de fallos y separación de la autorización económica.

Verificar el piloto con Docker Desktop Linux ya instalado por el responsable.
Corregir defectos de arranque necesarios dentro de la arquitectura F008 aprobada.
Sin nueva CA, confianza, credenciales operativas, esquema, proveedor o servicios.
No incluye inferencias reales, datos institucionales ni el alcance propuesto F009.

## Cambios

- docs/manual-evaluacion-ia.md y docs/examples/prompt-evaluacion-ufm.txt.
- README y guías existentes enlazados al manual.
- docker-compose.pilot.yml: opciones tmpfs entre comillas para impedir que YAML
  las convierta en rutas separadas; límites generales solo en el contenedor de
  pruebas simuladas. El worker de pago conserva una página/llamada y salida 4096.
- scripts/pilot_assets.py: certificados hoja con AKI, SKI y KeyUsage. Renovación
  explícita con misma CA, claves y nombres; respaldo de certificados previos.
- deploy/pilot/tls_init.py y scripts/pilot.py: comando renew-tls que detiene solo el
  piloto y actualiza certificados sin cambiar claves/CA. Salida CLI UTF-8.
- Pruebas sintéticas de renovación con handshake TLS estricto en memoria y de
  salida Unicode con una consola CP1252. Aislamiento de APP_* en las pruebas de
  bootstrap para que verifiquen su propio .env sintético.

## Verificación realizada

- Identidad de escritura: BIB-30\\Usuario.
- Docker CLI 29.9.3 y motor Linux confirmados; imagen runtime construida localmente.
- PostgreSQL, RabbitMQ, API e ingreso arrancados, health checks correctos.
- HTTPS estricto real: /, /api/v1/health y /api/v1/ready devuelven 200;
  readiness informa database=ok y broker=ok.
- Huellas de la CA y de todas las claves privadas comparadas antes/después:
  permanecieron iguales. Certificados anteriores conservados.
- **279 pruebas pasaron en Linux**, 3 omitidas por ser exclusivas de Windows:
  sharing mode, junctions e identidad del token Windows. Incluye entrega real por
  Celery/AMQPS, pérdida del hijo/reentrega, control de llamadas, movimientos e historial.
  Duración: 67.54 s; evidencia linux-checks-run4.txt.
- **53 pruebas nativas Windows pasaron**: guardas/activos, TLS estricto, consola
  CP1252 y bootstrap sintético (native-final.txt, 6.27 s).
  Ruff y mypy (79 fuentes) correctos.
- Intentos iniciales detectaron tmpfs separados por YAML, certificados sin AKI,
  límites de piloto heredados por las pruebas y contaminación del entorno en un
  test de bootstrap. Se corrigieron y la regresión Linux completa pasó. Se mantiene
  registrada la observación nativa de mtime de F008; ese caso pasó en Linux.
- Ninguna API key se entregó a la API, al ingreso ni a las pruebas.
  Sin llamadas OpenAI, compras/saldo, cambios de facturación, publicación o purgas.

Evidencia privada en .local/feature-evidence/F008B/. La auditoría de la imagen
(23 miembros de archivo; 266 899 757 bytes inspeccionados) no encontró los secretos
conocidos en capas/configuración/historial/código. La imagen no incorpora APP_*
ni archivos privados de aplicación; ejecuta UID 10001. No se generó un tar en disco.
Acceso real del operador por HTTPS comprobado: pilot_admin, UFM, perfil activo v1
con ocho campos, cero documentos admitidos, clave ausente en la API y consumo
bloqueado. El PDF ficticio permanece disponible para su ingreso manual.

## Límites y decisiones pendientes

La API key estaba vacía al comprobar el inicio; el responsable la coloca únicamente
en el .env local. El envío concreto requiere confirmación económica fresca según
AGENTS.md, incluso dentro del techo USD 5. El PDF inicial sigue siendo ficticio.

Los datos sensibles, cifrado comprobado de Docker/WSL/respaldos, prioridad de
autoría, vector, confianza y Excel mantienen sus verificaciones/decisiones propias.
No se declara finalizada F008 por entregar este manual.

Al comenzar esta entrega, develop ya contenía b4676be. Se conserva ese estado
recibido; esta rama no reescribe ni revierte el historial existente.
