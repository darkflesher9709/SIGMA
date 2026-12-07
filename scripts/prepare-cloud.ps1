$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$frontendRoot = Join-Path $projectRoot 'front'
$buildRoot = $frontendRoot
if (-not (Test-Path -LiteralPath (Join-Path $frontendRoot 'node_modules\.bin\tsc.cmd'))) {
    $buildRoot = Join-Path $projectRoot '.deploy-build'
    New-Item -ItemType Directory -Path $buildRoot -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $frontendRoot 'package.json'), (Join-Path $frontendRoot 'package-lock.json'), (Join-Path $frontendRoot 'index.html'), (Join-Path $frontendRoot 'tsconfig.json'), (Join-Path $frontendRoot 'vite.config.ts') -Destination $buildRoot -Force
    Copy-Item -Path (Join-Path $frontendRoot 'src') -Destination $buildRoot -Recurse -Force
}
$source = Join-Path $buildRoot 'dist'
$target = Join-Path $projectRoot 'backend\app\static'

Push-Location $buildRoot
try {
    $oldHostedDemo = $env:VITE_HOSTED_DEMO
    $env:VITE_HOSTED_DEMO = 'true'
    if (-not (Test-Path -LiteralPath (Join-Path $buildRoot 'node_modules\.bin\tsc.cmd'))) {
        npm ci
        if ($LASTEXITCODE -ne 0) { throw 'npm ci falló' }
    }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'La compilación del frontend falló' }
} finally {
    $env:VITE_HOSTED_DEMO = $oldHostedDemo
    Pop-Location
}

if (-not (Test-Path -LiteralPath (Join-Path $source 'index.html'))) { throw 'Falta front/dist/index.html' }
$targetFull = [IO.Path]::GetFullPath($target)
$expectedTarget = [IO.Path]::GetFullPath((Join-Path $projectRoot 'backend\app\static'))
if ($targetFull -ne $expectedTarget -or -not $targetFull.StartsWith($projectRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'La carpeta de salida no está dentro del proyecto.'
}
if (Test-Path -LiteralPath $targetFull) { Remove-Item -LiteralPath $targetFull -Recurse -Force }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -Path (Join-Path $source '*') -Destination $target -Recurse -Force
Write-Host 'Frontend preparado en backend/app/static para FastAPI Cloud.'
