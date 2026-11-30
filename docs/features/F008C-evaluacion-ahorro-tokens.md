# F008C — Primera evaluación y ahorro de tokens

- Solicitud y verificación: 2026-11-30.
- Rama: feature/evaluacion-ahorro-tokens, desde develop 1671ab2.
- Estado: **primera inferencia ficticia completada; investigación documentada**.
- Se conserva sin modificar ni incluir en commits el prompt editado por el usuario
  en docs/examples/prompt-evaluacion-ufm.txt.

## Alcance y exclusiones

Ejecutar una petición concreta con PILOT001.pdf ficticio, conservar el límite
autorizado y comprobar resultado, uso, historial y movimiento físico. Investigar
fuentes primarias y preparar una consulta breve para pedir ideas en Chat.

No instalar pgvector, crear Vector Stores, generar embeddings, subir corpus,
cambiar arquitectura/esquema ni implementar F009 sin su decisión correspondiente.
No añadir saldo, cambiar facturación, publicar o purgar datos. Las pruebas
automatizadas mantienen proveedor simulado y no reciben la API key.

## Perfil y autorización utilizados

El archivo del operador contenía un prompt para ACTAS; el portal conservaba el
perfil general inicial v1. Se registró el borrador como v2 por HTTPS, con auditoría,
sin cambiar su archivo. Antes de consumir se detectó que el prompt, las fechas
parciales y el esquema general de ocho campos no correspondían a la carta ficticia.

Se consultó la incompatibilidad. El responsable eligió expresamente:
«Autorizar carta con perfil general y reserva de USD 1». Esta decisión concreta
sustituyó la selección v2 de la primera consulta económica. Se creó el perfil v3
copiando la definición general validada, conservando v2 y el borrador del operador.

La autorización quedó vinculada al intento, perfil v3, hash del fixture, una página,
modelo gpt-5.4-mini-2026-03-17, una petición y máximo 4 096 tokens de salida.
Reserva conservadora USD 1 dentro del techo global USD 5, sin cargo fijo ni compra
de saldo. No se habilitó búsqueda vectorial.

## Resultado operativo

| Comprobación | Resultado |
| --- | --- |
| Llamadas al proveedor | Una, completada con recibo real registrado. |
| Estado | succeeded; resultado de metadatos completo validado. |
| Perfil | UFM v3, general, ocho campos. |
| PDF | Movido a success; SHA-256 original conservado; origen processing ausente. |
| Historial | Un evento de finalización y uso persistido. |
| Uso reportado | 845 tokens de entrada y 183 de salida. |
| Estimación estándar | USD 0.00145725, aproximadamente USD 0.00146. |
| Consumo posterior | Worker detenido; autorización desactivada; cola sin mensajes listos ni consumidores. |

La estimación supone toda la entrada sin descuento de caché, a USD 0.75/M, y salida
a USD 4.50/M, según [precios del modelo](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
revisados el 2026-11-30. No equivale a factura ni incluye conciliación de descuentos,
impuestos u otros conceptos. La reserva USD 1 no es el gasto medido.

Las comprobaciones del fixture confirmaron carta, fecha, personas, idioma y
evidencia en página 1, sin inventar una institución. El tipo quedó genérico:
**no precisó el subtipo presentación**. La respuesta es técnicamente válida,
pero una muestra no demuestra exactitud archivística ni completa la evaluación
de tipos/subtipos. No se repitió la petición para mejorar ese dato.

## Corrección y comprobaciones

El comando describe mostraba queued porque consultaba el estado de ingestión
aunque la ejecución ya había terminado. Ahora usa el estado de procesamiento y
su modelo congelado, conservando el estado/modelo inicial cuando aún no hay
ejecución. No cambia el procesamiento ni el contrato de la API.

- Prueba SQL con FakeProvider: queued → succeeded, una llamada y modelo histórico
  conservado al cambiar la configuración actual.
- Dos pruebas PostgreSQL del piloto pasaron en Linux, 8.99 s, sin inferencia real.
- Ruff y formato correctos en los tres archivos Python cambiados; mypy correcto
  para el módulo afectado.
- Imagen reconstruida y servicios API/ingreso actualizados sin iniciar consumo.
  describe confirmó succeeded, una llamada y perfil v3 al consultar el mismo
  resultado persistido, sin reprocesarlo.
- Auditoría de imagen reconstruida y 212 archivos públicos: sin valores secretos
  conocidos en capas, configuración, historial ni fuentes; UID 10001, sin variables
  APP_* incorporadas en la imagen ni archivos privados de aplicación.
- La suite Linux de 279 pruebas y los 53 casos Windows de F008B conservan su
  evidencia histórica; no se presentan como una repetición de esta entrega.
- Portal y readiness respondieron 200 con HTTPS verificado tras la actualización;
  los cuatro servicios sin consumo siguen activos y el worker está detenido.
- Catorce archivos de feature y configuración privada con propietario Usuario;
  85 enlaces locales comprobados y diferencias sin errores de espacios.

## Archivos y evidencia

- pilot_cli.py y pruebas processing/test_pilot_postgres.py/test_postgres.py:
  corrección del descriptor y regresión.
- [Investigación](../ahorro-tokens.md), [consulta para Chat](../examples/consulta-generativa-ahorro-tokens.txt)
  y actualización de [F009 propuesta](F009-clasificacion-archivistica-proposal.md).
- README, requisitos, preguntas abiertas, F008 y guías de operación/evaluación:
  estado y límites sincronizados.
- Evidencia privada en .local/feature-evidence/F008C/: approved-selection.json,
  approval-used.json, live-operation.txt, acceptance.json, queue-after.json,
  descriptor-after.json y cli-checks.txt. El resultado normalizado permanece privado;
  no se guardan prompts documentales, claves ni respuestas completas en Git.

## Riesgos y pendientes

F008 completa su aceptación del único PDF ficticio autorizado. No habilita otros
envíos, datos institucionales ni ejecución continua. La autorización usada quedó
cerrada; cualquier otra acción económica requiere confirmación concreta nueva.

La investigación recomienda comparar catálogo breve, prototipos e híbrida con
fichas compactas antes de elegir backend. No se midió todavía ahorro comparativo.
F009, corpus, autores, confianza evaluada y exportaciones continúan pendientes de
sus decisiones. El cifrado de volúmenes Docker/WSL y respaldos debe comprobarse
antes de incorporar documentos institucionales. No hay publicación ni release.
