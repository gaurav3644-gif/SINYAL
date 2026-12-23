$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$appRoot = Join-Path $projectRoot 'app'
$frontendRoot = Join-Path $projectRoot 'frontend'
$pythonExe = Join-Path $projectRoot 'python\python.exe'
$database = Join-Path $projectRoot 'data\DATA_NYATA_publik.sqlite3'

if (-not (Test-Path -LiteralPath $pythonExe)) { throw 'Portable Python was not found.' }
if (-not (Test-Path -LiteralPath $database)) { throw 'The public data database was not found.' }
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Node.js and npm are required.' }

if (-not (Test-Path -LiteralPath (Join-Path $frontendRoot 'node_modules'))) {
    Push-Location $frontendRoot
    try { & npm.cmd ci --no-audit --no-fund; if ($LASTEXITCODE -ne 0) { throw 'npm ci failed.' } }
    finally { Pop-Location }
}

$env:SQLITE_PATH = $database
$env:DJANGO_ORIGIN = 'http://127.0.0.1:8000'
$djangoProcess = Start-Process -FilePath $pythonExe -ArgumentList @('manage.py', 'runserver', '127.0.0.1:8000', '--noreload') -WorkingDirectory $appRoot -PassThru -WindowStyle Hidden
try {
    Start-Sleep -Seconds 2
    if ($djangoProcess.HasExited) { throw 'Django could not start on port 8000. Close the existing server and try again.' }
    Write-Host 'SINYAL Next.js: http://127.0.0.1:3000/'
    Write-Host 'Press Ctrl+C to stop both servers.'
    Push-Location $frontendRoot
    try { & npm.cmd run dev }
    finally { Pop-Location }
}
finally {
    if (-not $djangoProcess.HasExited) { Stop-Process -Id $djangoProcess.Id }
}
