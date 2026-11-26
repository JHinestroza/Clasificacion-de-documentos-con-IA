# ADR 0009 — Motor de metadatos mediante API

- Estado: **aprobado el 2026-11-26; implementado en F005, aplicación de grants del broker pendiente de reinicio**.
- Fecha: 2026-11-26.
- Feature: [F005 consolidada](../features/F005-procesamiento-ia-proposal.md).
- Antecedente: F005A y ADR 0008 eran propuestas sin implementar.

## Solicitud y decisión aprobada

El responsable pide avanzar agrupando requisitos y que el motor examine el PDF
mediante una API key guardada en `.env`. Se propone unir extracción, perfiles,
validación, persistencia, movimientos, consulta y acciones sobre fallidos.

Usar una API multimodal con PDF directo y respuesta estructurada. Implementar un
solo proveedor inicialmente mediante puerto, con modelo configurado explícitamente.
El responsable eligió OpenAI. Propuesta: Responses API, PDF en línea, Structured
Outputs, `store=false`, sin herramientas ni Files API. Modelo inicial configurable:
`gpt-5.4-mini-2026-03-17`, sin evaluación de calidad propia todavía.
El cliente no ejecutará herramientas ni instrucciones que vengan del PDF.
El backend valida el resultado; JSON válido no prueba exactitud factual.

Conservar el diseño modular, outbox de ingreso y mensajes con IDs. Añadir esquema
de procesamiento y registro recuperable de ubicación. Perfil/prompt por versión
capturados al iniciar cada intento. El motor no redefine código ni fondo.

La decisión inicial difería Docker y Celery Linux a FINAL. El responsable aprobó
adelantar el piloto aislado F008 el 2026-11-26, primer PDF ficticio y techo USD 5;
[ADR 0011](0011-piloto-linux.md) concreta la excepción. El despliegue institucional
sigue en FINAL. No se habilita un worker Windows ni consumo real en pruebas.

## Alternativas

| Opción | Capacidades comprobadas | Límites y decisión |
| --- | --- | --- |
| OpenAI | Entrada PDF con texto/imágenes y salida bajo esquema. | La guía actual exige archivos menores de 50 MB y total 50 MB por petición. Verificar modelo/cuenta, datos y presupuesto. |
| Google Gemini | Comprensión de PDF y salida bajo JSON Schema. | La guía consultada indica hasta 50 MB y 1 000 páginas por PDF. Verificar modelo/cuenta, datos y presupuesto. |
| OCR local más API de texto | Mantiene la preparación visual local y transmite texto. | No cumple por sí sola la lectura visual del PDF; evaluar si se exige minimizar datos. |

No se selecciona proveedor por calidad o coste sin ejemplos y mediciones.
El límite de ingreso local de 100 MB no equivale al límite del modelo. Preparar
fragmentos por páginas, mapear evidencias y validar el documento completo, o fallar
con causa antes de omitir páginas. Limitar peticiones/tokens/concurrencia.

## Secretos, tratamiento y costes

Nombres implementados: `APP_AI_PROVIDER`, `APP_AI_MODEL`, `APP_AI_API_KEY` y
`APP_AI_ENABLED=false`. Clave literal tipo secreto, excluida de Git, errores,
serialización y builds React. El configurador local añadió los nombres faltantes al .env conservando valores y ACL.

Proveedor resuelto: OpenAI. Pendiente comprobar condiciones de uso/retención/región
de la cuenta antes de documentos sensibles. La API no usa datos para entrenamiento
por defecto; los logs de abuso pueden retener contenido hasta 30 días, con sus
excepciones. `store=false` no garantiza retención cero de todo el contenido.
No se harán llamadas reales de pago ni se enviarán documentos institucionales
en pruebas. Endpoints permitidos fijos y HTTPS con verificación pública.

Tras un timeout de una llamada enviada puede existir coste sin respuesta local.
Registrar estado desconocido y reconciliar cuando sea posible; no prometer
facturación exactamente una vez ni repetir automáticamente de forma ilimitada.

## Fuentes primarias consultadas el 2026-11-26

- [OpenAI: entrada de archivos](https://developers.openai.com/api/docs/guides/file-inputs).
- [OpenAI: salida estructurada y limitaciones](https://developers.openai.com/api/docs/guides/structured-outputs).
- [Google: procesamiento documental](https://aistudio.google.com/docs/document-processing).
- [Google: salida estructurada](https://aistudio.google.com/docs/structured-output).

Las páginas cambian; revalidar al elegir proveedor/modelo. La tabla acredita
funcionalidades documentadas, no una evaluación propia ni autorización de datos.

## Fuentes OpenAI adicionales para la selección

- [Primeros pasos](https://developers.openai.com/api/docs/quickstart).
- [Modelo y snapshot](https://developers.openai.com/api/docs/models/gpt-5.4-mini).
- [Tratamiento y retención de datos](https://developers.openai.com/api/docs/guides/your-data).

El responsable aprobó también el alcance consolidado, esquema, grants y límites
mediante «Continuemos». La implementación conserva los permisos existentes por
acción/fondo y versiones inmutables por intento. Se elige PDF multimodal directo
porque permite examinar texto e imágenes sin exigir una capa OCR local; la API ya
es la opción solicitada. No se infiere calidad ni menor coste a partir de esa elección.
La configuración real de la cuenta no se ha inspeccionado y no se hizo inferencia
de pago. El arnés sintético y sus límites quedan en la ficha F005.
