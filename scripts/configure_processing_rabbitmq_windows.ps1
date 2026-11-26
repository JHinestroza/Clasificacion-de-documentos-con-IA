$ErrorActionPreference = 'Stop'
$processingRoot = Split-Path -Parent $PSScriptRoot
if ([Security.Principal.WindowsIdentity]::GetCurrent().Name -match '(?i)codex') {
    throw 'Run under the real operator account.'
}
Push-Location -LiteralPath $processingRoot
try {
    & .\backend\.venv\Scripts\python.exe -B -m scripts.prepare_processing_rabbitmq
    if ($LASTEXITCODE -ne 0) { throw 'F005 preparation failed; no service change applied.' }
    & (Join-Path $PSScriptRoot 'configure_ingestion_rabbitmq_windows.ps1')
} finally { Pop-Location }
