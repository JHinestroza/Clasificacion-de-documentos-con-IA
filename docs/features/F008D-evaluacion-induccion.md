# F008D — Comparación de prompt e inducción

- Solicitud: 2026-11-30, preparar otra prueba sin consumir hasta conocer coste.
- Rama: feature/evaluacion-induccion desde develop b2807268.
- Estado: preparación verificada, PILOT002 en cola; pendiente de autorización económica y segunda inferencia.
- El prompt del operador para actas y su docker-compose.yml no se modifican ni incluyen.

## Alcance

Precisar la finalidad de cartas con el mismo esquema de ocho campos. Guardar una
nueva versión de perfil y preparar una comparación sintética conservando PILOT001.
Atender conjuntamente las preguntas sobre carpetas, reportes completos, código,
manuales/decisiones, inducción, fondos, escalabilidad y proveedores.

La solicitud autoriza esta preparación de la segunda prueba. Conserva proveedor,
arquitectura, esquema, permisos, TLS, límite global y guardas. El selector operativo
se limita a PILOT001 y PILOT002; el segundo es el mismo fixture ficticio con código
de comparación nuevo. No se convierte un resultado exitoso en fallo ni se borra
historial para repetirlo. No se habilita una selección arbitraria de PDF.

No se añade exportación masiva al producto, OpenRouter, otro fondo operativo,
vector store, extensión SQL, esquema nuevo ni nuevos grants. No se consume IA,
compra saldo, publica código/imágenes o elimina datos.

## Preparación y coste para autorizar

[Prompt](../examples/prompt-carta-presentacion.txt) y
[definición JSON del perfil](../examples/ufm-carta-presentacion-profile.example.json).
El perfil UFM v4 se guardó por HTTPS mediante el caso de uso existente y su auditoría.
Conserva los ocho campos. PILOT001 mantiene el resultado v3.

La siguiente petición será únicamente PILOT002, una página del mismo fixture,
modelo gpt-5.4-mini-2026-03-17 y máximo 4 096 tokens de salida, sin búsqueda vectorial.
La finalidad de presentación debe inferirse del documento, sin insertar nombres
o fechas esperados en el prompt ni forzar ese subtipo para cualquier carta.

Referencia de presupuesto: si usa 2 000 tokens de entrada y 600 de salida,
el coste estándar estimado sería USD 0.0042. Son supuestos, no una tokenización
previa del PDF ni una factura. Con esos mismos 2 000 tokens de entrada y salida
de 4 096, sería USD 0.019932. La entrada efectiva puede variar.

Tarifas revisadas el 2026-11-30: USD 0.75/M entrada y USD 4.50/M salida,
[modelo oficial](https://developers.openai.com/api/docs/models/gpt-5.4-mini).
Se mantiene una reserva conservadora adicional de USD 1. El ledger ya conserva
la reserva del primer intento; la segunda autorización requiere presupuesto
acumulado de USD 2 dentro del techo global USD 5. La reserva no se factura fija.
Antes de enviar se pide autorización concreta; mientras, approval permanece false
y el worker detenido.

## Reporte puntual y documentación

Los ocho campos completos de PILOT001 se recuperaron por la API autorizada:
valores, páginas y warnings, con contexto de documento/intento/perfil/modelo/uso.
Exportación local privada JSON y Excel con hojas Metadatos y Ejecucion.
No se ejecutó de nuevo la extracción para exportar. Las revisiones del Excel
no sobrescriben el resultado canónico.

- [Manual de usuario](../manual-usuario.md).
- [Manual técnico y mapa de código](../manual-tecnico.md).
- [Ruta de inducción](../induccion.md).
- Fondos ya separados por carpetas, perfiles y permisos; las referencias vectoriales
  y reportes del producto conservan su propuesta F009.
- OpenRouter se investigó con fuentes oficiales: el puerto Provider permite un
  adaptador, pero actualmente el endpoint, proveedor y formato de modelo están
  acotados a OpenAI. No es un cambio solo de .env.

## Archivos y aceptación

Código: infrastructure/ai/pilot.py (dos selecciones fijas), pilot_cli.py y
scripts/pilot.py (--code explícito y consulta parametrizada). Pruebas de selección,
preservación del resultado anterior y reserva acumulada. Sin cambios de API o DB.

Resultados: 32 pruebas nativas pasaron (8.28 s) y mypy verificó tres módulos.
En Linux pasaron ocho pruebas de selección y PostgreSQL con FakeProvider (12.81 s).
El Excel se recalculó, inspeccionó, renderizó en ambas hojas y reabrió con ocho
campos y 1 028 tokens históricos, sin errores de fórmula. La consulta del resultado
y el cambio a perfil v4 se hicieron por HTTPS con auditoría, sin proveedor IA.
La selección operativa confirmó PILOT002 en queued, una página, perfil v4 y cero
llamadas; PILOT001 sigue succeeded con una llamada y perfil v3. RabbitMQ conserva
un mensaje listo y cero consumidores. HTTPS readiness respondió 200. El worker
está detenido y approval false.

Ruff y formato pasaron en seis archivos Python. Se verificaron 133 enlaces locales,
la definición JSON de ocho campos y su alineación con el prompt. Los 19 archivos
de feature, el reporte y la configuración privada pertenecen a Usuario. La imagen
final usa UID 10001; sus capas/configuración/historial y 219 archivos públicos no
contienen secretos conocidos. No incorpora variables APP_* ni archivos privados
de aplicación. La inferencia nueva sigue pendiente de autorización.

Evidencia privada: .local/feature-evidence/F008D/. Reportes y JSON de evaluación
en .local/pilot/exports/outputs/f008d-20261130/ y .local/pilot/evaluaciones/F008D/.
No se incorporan datos, respuestas o secretos al Git ni contexto de imagen.

## Límites

La confianza institucional y exactitud del nuevo prompt no están verificadas hasta
ejecutar y contrastar resultados. Una segunda carta por sí sola no evalúa todos
los subtipos. La escalabilidad del diseño no equivale a paralelismo ya medido:
el procesamiento actual usa locks de exclusión. El cifrado Docker/WSL/respaldos
y datos institucionales conservan las verificaciones pendientes.
