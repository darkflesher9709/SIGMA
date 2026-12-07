param([switch]$AddUserOnly)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$backendRoot = Join-Path $projectRoot 'backend'
$python = Join-Path $backendRoot '.venv\Scripts\python.exe'
$cloud = Join-Path $backendRoot '.venv\Scripts\fastapi.exe'

if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $cloud)) {
    throw 'Faltan las dependencias locales del backend. Consulta docs/fastapi-cloud.md.'
}
if (-not (Test-Path -LiteralPath (Join-Path $backendRoot '.fastapicloud\cloud.json'))) {
    throw 'Primero vincula esta carpeta a la aplicación SIGMA con fastapi cloud deploy.'
}

$username = Read-Host 'Cédula o identificador para tu cuenta de prueba'
$displayName = Read-Host 'Nombre visible (Enter para Alexander Sabogal)'
if (-not $displayName) { $displayName = 'Alexander Sabogal' }

$secureUrl = Read-Host 'Pega Connection string de Neon (no la URL del navegador; no se mostrará)' -AsSecureString
$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureUrl)
try {
    $databaseUrl = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
}
$connectionMatches = [regex]::Matches($databaseUrl, '(?i)postgres(?:ql)?://[^\s''"`<>]+')
if ($connectionMatches.Count -ne 1) {
    throw 'Copia la cadena de conexión de Neon. Debe contener una sola URL que empiece por postgresql:// o postgres://.'
}
$databaseUrl = $connectionMatches[0].Value.TrimEnd(';')

Push-Location $backendRoot
try {
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    $env:DATABASE_URL = $databaseUrl
    & $python add_user.py $username $displayName
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear la cuenta en Neon.' }
    if ($AddUserOnly) { return }

    $databaseUrl | & $cloud cloud env set DATABASE_URL --value-stdin --secret --no-redeploy
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo guardar DATABASE_URL en FastAPI Cloud.' }

    $randomBytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($randomBytes) } finally { $rng.Dispose() }
    $sessionSecret = [Convert]::ToBase64String($randomBytes)
    $sessionSecret | & $cloud cloud env set SIGMA_SESSION_SECRET --value-stdin --secret --no-redeploy
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo guardar SIGMA_SESSION_SECRET.' }

    'true' | & $cloud cloud env set SIGMA_SERVE_FRONTEND --value-stdin --no-redeploy
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo habilitar el frontend.' }

    & $cloud cloud deploy
    if ($LASTEXITCODE -ne 0) { throw 'El despliegue no terminó correctamente.' }
} finally {
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Variable databaseUrl, sessionSecret -ErrorAction SilentlyContinue
    Pop-Location
}
