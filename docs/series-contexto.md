# Series y contexto administrativo — F010A

El responsable aprobó D04/D05 el 2026-12-01 con administración exclusiva del superusuario.
[Entrega y resultados](features/F010A-series-contexto-administrativo.md) y
[contrato HTTP estático](api/F010A-openapi.json).
Esta versión se verifica en bases sintéticas; **la migración real sigue pendiente**.

## Uso cuando el entorno tenga el esquema F010A

En **Ingreso**, seleccionar fondo y abrir **Series del fondo**. El superusuario puede
crear una serie, renombrarla, activarla o desactivarla, siempre con motivo.
El nombre no es identidad única: usar la referencia visible para distinguir homónimos.
El historial conserva etiqueta, actividad, responsable y fecha de cada versión.

En **Documentos y metadatos**, abrir el detalle y pulsar **Consultar contexto**.
El superusuario puede asignar/quitar serie y corregir caja, número/nombre de carpeta
y el dato administrativo No. Documento. Los ceros se conservan; vacío se guarda como NULL.
Este dato adicional no modifica el código canónico. Dejarlo vacío mientras no exista
un valor confirmado para el inventario; no copiar automáticamente un número de acta.

Una serie inactiva no puede asignarse a otro documento, pero mantiene asociaciones
previas. Se permite corregir otros datos conservándola o retirarla con motivo.
Las etiquetas observadas y actuales se distinguen cuando el catálogo cambia.
**Ver historial del contexto** muestra revisiones completas; no se elimina historia.

Si otra sesión guarda antes, aparece conflicto y el borrador permanece. Cancelar la
edición, actualizar y revisar la versión vigente antes de preparar otra corrección.
No cambiar el número de versión manualmente para forzar una escritura.

Una cuenta ordinaria con `documents.read` y fondo puede consultar catálogo/contexto.
No obtiene botones de edición, permiso de contenido PDF ni metadatos descriptivos privados.
Las acciones reservadas no se delegan desde Usuarios y el backend exige superusuario.

## Verificar únicamente en bases sintéticas

Ejecutar desde la raíz con Usuario, PostgreSQL TLS provisionado y dependencias instaladas:

```powershell
$env:RUN_PG_INTEGRATION = '1'
$env:RUN_RABBIT_INGESTION = '0'
$env:RUN_LINUX_WORKER = '0'
$env:PYTHONDONTWRITEBYTECODE = '1'
$testRun = Join-Path (Get-Location).Path ('.local/test-runs/f010a-' + (Get-Date -Format 'yyyyMMdd-HHmmssfff'))
.\backend\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml backend/tests/identity/test_series_context_migration.py backend/tests/identity/test_series_context_postgres.py -q -W error -p no:cacheprovider --basetemp $testRun
```

Las fixtures seleccionan nombres nuevos `document_platform_test_<uuid>` antes de migrar.
El caso de upgrade instala primero 0003, incorpora fixtures históricas y aplica 0004;
los casos de API prueban la aplicación sobre una base sintética independiente.
El registro privado de bases está en `.local/identity-test-databases.json`.
Las credenciales se leen del entorno protegido sin imprimirse; no se usan documentos reales.
No ejecutar `identity_admin init-db` con la configuración de la base real para esta entrega.

No se han aplicado cambios al entorno operativo ni al piloto. Una aplicación real posterior
necesita concretar destino, respaldo/recuperación y su autorización.
Los downgrade destructivos están rechazados: conservar tablas e historia y resolver
un fallo mediante diagnóstico y una corrección compatible.

## Modelo y consultas de lectura

`series` conserva UUID/fondo; `series_revisions` conserva versiones del catálogo;
`document_context_revisions` conserva asignaciones y datos administrativos completos.
El estado vigente se obtiene por la mayor revisión, no por timestamp. Históricos
sin contexto son versión lógica 0 y serie desconocida; no se inventan asociaciones.

Ejemplo de inventario administrativo de lectura. La siguiente consulta presupone
una base con 0004; ejecutar en la base sintética seleccionada explícitamente, no
cambiar la conexión para aplicar esquema a otra base.

```sql
SELECT d.id, d.code, d.fonds_id, f.name AS fonds_name,
       COALESCE(c.revision, 0) AS context_revision,
       c.series_id, sr.name AS observed_series_name,
       c.box_number, c.folder_number, c.folder_name, c.document_number,
       d.sha256, d.pages, d.created_at AS admitted_at
FROM ingestion.documents AS d
JOIN ingestion.fonds AS f ON f.id = d.fonds_id
LEFT JOIN LATERAL (
    SELECT *
    FROM ingestion.document_context_revisions
    WHERE document_id = d.id
    ORDER BY revision DESC
    LIMIT 1
) AS c ON true
LEFT JOIN ingestion.series_revisions AS sr
    ON sr.series_id = c.series_id AND sr.revision = c.series_revision
ORDER BY d.created_at DESC, d.id;
```

Para filtrar, añadir WHERE antes de ORDER BY, después de seleccionar la última revisión:

- Fondo: `WHERE d.fonds_id = '<UUID-fondo>'::uuid`.
- Serie actual asignada: `WHERE c.series_id = '<UUID-serie>'::uuid`.
- Sin serie: `WHERE c.series_id IS NULL`, incluidos documentos sin contexto.
- Código vigente: `WHERE d.code = 'CAB001'`; se conserva la regla global en mayúsculas.

Los UUID son marcadores a sustituir por valores sintéticos existentes. La consulta
directa no representa autorización por usuario: la API valida acción/fondo en el backend.
No filtrar por serie dentro del LATERAL: podría recuperar una asociación antigua.
Para historia, consultar todas las revisiones por document_id, ordenadas por revisión.

El contexto no altera código, fondo, bytes, ubicaciones operativas, resultados IA ni
genera procesamiento. La procedencia externa por entrega sigue en F010B/C.
