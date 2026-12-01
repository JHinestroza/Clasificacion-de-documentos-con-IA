# Orígenes autorizados y preexploración — F010B

D06.1–D06.6 aprobadas el 2026-12-01. [Contrato](features/F010B-origenes-preexploracion-proposal.md)
y [entrega/evidencia](features/F010B-origenes-preexploracion.md). Solo superusuario,
fuentes y bases sintéticas en esta entrega; no se ha migrado la base real.

## Modelo de autorización y uso

El operador del host prepara una copia de trabajo local montada y de solo lectura,
fuera del almacenamiento administrado, certificados y secretos. La aplicación no monta,
concede ACL, cambia permisos ni crea marcadores. Red/UNC/SMB/NFS no están habilitados.
Una letra de disco o ruta reaparecida no prueba identidad. Se registra identidad del
volumen/directorio y revisión en una allowlist privada. La evidencia institucional
sobre la copia y su reconexión sigue siendo responsabilidad del operador.

El superusuario elige una referencia ya permitida y registra origen con motivo. Define
scopes de prefijo/fondo, etiqueta y convención de código. Un scope no cambia de fondo
ni de origen: otra asociación requiere un scope nuevo. Su prefijo/actividad puede
versionarse con motivo y versión esperada. Scopes activos de fondos distintos no pueden
solaparse sobre el mismo binding/identidad física. Por precaución, B rechaza raíces
distintas del mismo dispositivo entre fondos si no puede probar su separación; usar
un binding compartido con prefijos disjuntos. Las revisiones invalidan recorridos.

En Ingreso, abrir **Orígenes y preexploración** explícitamente. No se cargan tablas nuevas
al abrir vistas anteriores. Elegir fondo/scope y navegar la raíz virtual. Nunca se muestran
ancestros/hermanos. Un listado vacío con continuación aún no prueba carpeta vacía.
La selección y serie opcional del mismo fondo son explícitas, sin inferencia de carpetas.

Iniciar y continuar por pasos, consultar páginas privadas de observaciones y cancelar.
Los resultados pertenecen al actor que los creó; ni otro superusuario puede leerlos.
Una cuenta ordinaria sigue denegada aunque se le asignen por SQL las acciones reservadas.
Los conflictos de revisión preservan el borrador para revisarlo antes de guardar.

## Allowlist privada del operador

La ruta opcional APP_SOURCE_BINDINGS_FILE apunta fuera de Git/build/frontend a JSON
UTF-8 de hasta 64 KiB. Vacía significa ningún binding, sin tocar fuentes reales. No poner
raíces en URLs ni en .env.example. Ejemplo exclusivamente sintético (dev/ino deben obtenerse
del directorio montado efectivo del entorno, no copiar estos números):

```json
{
  "version": 1,
  "bindings": [{"ref": "fixture", "root": "C:\\synthetic-readonly", "revision": 1, "dev": 123, "ino": 456}]
}
```

No se acepta read_only:true como evidencia. Windows verifica ACL efectiva con AccessCheck
y handles relativos; Linux requiere O_PATH, /proc/self/mountinfo y /proc/self/fdinfo,
filesystem admitido montado ro y descriptores relativos, comprobando
mnt_id del kernel para excluir submontajes, incluidos bind mounts con el mismo st_dev.
La comprobación se repite en los hijos. Solo se leen nombres/atributos; no bytes PDF.
Se rechazan enlaces/reparse, entradas especiales, archivos con enlaces múltiples,
componentes ambiguos/no portables, cambios de identidad o capacidades no comprobables.
Los montajes 9p/DrvFS del host Windows en Docker se rechazan como no soportados;
las pruebas Linux usan un volumen sintético nativo montado ro.
Los controles de solo lectura no sustituyen el cifrado requerido para datos reales.

Modificar la allowlist exige aumentar su revisión y autorizar una revisión del origen
con motivo. Un cambio silencioso de raíz/fingerprint deja el origen indisponible.
La API pública ofrece referencias y revisiones, nunca raíces absolutas. No registrar
esta configuración ni datos de observaciones en la auditoría general.

## Presupuestos y ciclo de vida

| Ajuste APP_ | Valor inicial | Alcance |
| --- | --- | --- |
| SOURCE_STEP_ENTRIES / SOURCE_STEP_SECONDS | 1000 / 2 | Presupuesto cooperativo por llamada, también en navegación. |
| SOURCE_MAX_DEPTH | 128 | Límite de descenso; causa explícita al alcanzarlo. |
| SOURCE_CURSOR_SECONDS | 900 | Inactividad máxima de ejecución/cursores. |
| SOURCE_RESULT_SECONDS | 86400 | Lectura de resultados desde creación; no se extiende al continuar. |
| SOURCE_PREVIEW_BYTES | 67108864 | 64 MiB de payload JSON contabilizado por preview. |
| SOURCE_TOTAL_BYTES | 536870912 | 512 MiB global; incluye expirados retenidos. |
| SOURCE_MAX_ACTIVE | 2 | Un preview activo por actor y dos globales; no es cupo documental por fondo. |

La navegación mantiene hasta dos cursores por actor/cuatro globales, separados de los
cupos de previews. Las páginas usan 20 y máximo 100. Las cuotas incluyen selección, contadores y observaciones;
no miden espacio físico PostgreSQL, índices, WAL o respaldos. Al agotarse se informa
metadata_quota/cobertura parcial y se rechazan asignaciones que excedan el presupuesto.
No existe purga automática: la caducidad no libera bytes. Resolver retención/purga antes
de agotar capacidad operativa, con autorización de cualquier acción destructiva.

El proceso API único mantiene iteradores acotados; reiniciar interrumpe la ejecución.
No lanzar varias instancias API con esta implementación. Cursores opacos no son permisos.
Repetir la última continuación no duplica observaciones; un cursor obsoleto se rechaza.
Al vencer el cursor de ejecución se cierra el recorrido: crear otro preview para repetirlo.
Las observaciones ya obtenidas siguen legibles hasta 24 h desde creación (cursor de lectura
renovable). Cancelar no borra resultados; revocar sesión/ámbito o cambiar binding/scope
puede invalidar su consulta antes. Una fuente desconectada no elimina el spool ya obtenido.

Dos segundos son presupuesto entre syscalls; no interrumpen una llamada bloqueada al SO.
El timeout HTTPS del cliente tampoco cancela una operación de disco bloqueada. Los cierres
liberan handles/iteradores al completar, cancelar o invalidar sin prometer deadline estricto.

## Comprobación aislada

Ejecutar bajo Usuario con PostgreSQL TLS ya disponible y dependencias locales. Las fixtures
eligen document_platform_test_<uuid> antes de aplicar migraciones. Nunca ejecutar init-db
con el destino real para esta entrega. No se arrancan el ingreso, worker ni proveedor IA.

```powershell
$env:RUN_PG_INTEGRATION = '1'
$env:RUN_RABBIT_INGESTION = '0'
$env:RUN_LINUX_WORKER = '0'
$env:PYTHONDONTWRITEBYTECODE = '1'
$testRun = Join-Path (Get-Location).Path ('.local/test-runs/f010b-' + (Get-Date -Format 'yyyyMMdd-HHmmssfff'))
.\backend\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml backend/tests -q -W error -p no:cacheprovider --basetemp $testRun
```

Las bases sintéticas se conservan y registran en .local/identity-test-databases.json;
no se ejecuta DROP/reset. La evidencia distingue pruebas nativas Windows, Linux ro aislado,
HTTP/SQL y frontend. El portal compilado se verifica en salida aislada de .local.

La migración aditiva 0005_sources añade sources, source_scopes, source_admin_events,
source_previews y source_observations. Conserva documentos/series/historia y no crea
jobs/outbox. El rol runtime obtiene SELECT/INSERT y UPDATE de columnas estrictamente
necesarias en catálogo/estado; no DELETE, DDL o reescritura de observaciones/eventos.
Los downgrade destructivos se rechazan. Aplicación real, importación F010C y autorización
IA F010D quedan fuera de esta entrega.
