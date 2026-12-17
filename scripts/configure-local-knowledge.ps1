$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$backendRoot = Join-Path $projectRoot 'backend'
$envPath = Join-Path $backendRoot '.env'
$python = Join-Path $backendRoot '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $python)) {
    throw 'No se encontró el entorno Python del backend. Instala sus dependencias antes de continuar.'
}
if (-not (Test-Path -LiteralPath $envPath)) {
    throw 'No se encontró backend/.env. Configura primero la cuenta local.'
}

Write-Host 'Pega la Connection String de Neon. El texto no se mostrará ni se enviará al chat.'
$secureUrl = Read-Host 'DATABASE_URL' -AsSecureString
$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureUrl)
try {
    $databaseUrl = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
}
$databaseUrl = $databaseUrl.Trim()
if ($databaseUrl -notmatch '^postgres(?:ql)?://[^\s''"`<>]+$') {
    throw 'La cadena debe comenzar por postgresql:// o postgres://. Copia la Connection String completa de Neon.'
}

Push-Location $backendRoot
try {
    $env:DATABASE_URL = $databaseUrl
    & $python -c 'from app.repositories.accounts import connect; connection = connect(); connection.execute("SELECT 1").fetchone(); connection.close()'
    if ($LASTEXITCODE -ne 0) {
        throw 'No se pudo conectar con Neon. Comprueba la cadena y el certificado TLS; backend/.env no se modificó.'
    }
    $lines = [IO.File]::ReadAllLines($envPath) | Where-Object { $_ -notmatch '^\s*DATABASE_URL\s*=' }
    $content = (($lines + ('DATABASE_URL=' + $databaseUrl)) -join [Environment]::NewLine) + [Environment]::NewLine
    [IO.File]::WriteAllText($envPath, $content, [System.Text.UTF8Encoding]::new($false))
    Write-Host 'Neon verificado y configurado en backend/.env. Reinicia el backend para aplicar el cambio.'
} finally {
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Variable databaseUrl -ErrorAction SilentlyContinue
    Pop-Location
}
