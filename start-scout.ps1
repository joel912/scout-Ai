param(
  [switch]$SkipInstall
)
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $ProjectRoot 'backend'
$FrontendDir = Join-Path $ProjectRoot 'frontend'
$VenvDir = Join-Path $BackendDir '.venv'
$PythonExe = Join-Path $VenvDir 'Scripts\python.exe'

function Test-HttpReady([string]$Url) {
  try { $null = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2; return $true } catch { return $false }
}

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw 'Install Python 3.12 and Node.js 20 or newer, then run this script again.'
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
  throw 'Install Node.js 20 or newer, then run this script again.'
}
if (-not (Test-Path $PythonExe)) {
  python -m venv $VenvDir
  if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
}
if (-not $SkipInstall) {
  & $PythonExe -m pip install --upgrade pip
  if ($LASTEXITCODE -ne 0) { throw 'Could not prepare Python packages.' }
  & $PythonExe -m pip install -r (Join-Path $BackendDir 'requirements.txt')
  if ($LASTEXITCODE -ne 0) { throw 'Could not install backend packages.' }
  & $PythonExe -m playwright install chromium
  if ($LASTEXITCODE -ne 0) { throw 'Could not install Chromium for the test agent.' }
  Push-Location $FrontendDir
  try {
    npm install
    if ($LASTEXITCODE -ne 0) { throw 'Could not install frontend packages.' }
  } finally { Pop-Location }
}

if (-not (Test-HttpReady 'http://127.0.0.1:8000/health')) {
  Start-Process -FilePath $PythonExe -ArgumentList @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000') -WorkingDirectory $BackendDir -WindowStyle Hidden
}
if (-not (Test-HttpReady 'http://127.0.0.1:5173/')) {
  Start-Process -FilePath 'npm' -ArgumentList @('run','dev','--','--host','127.0.0.1','--port','5173') -WorkingDirectory $FrontendDir -WindowStyle Hidden
}

$Ready = $false
for ($i = 0; $i -lt 30; $i++) {
  if ((Test-HttpReady 'http://127.0.0.1:8000/health') -and (Test-HttpReady 'http://127.0.0.1:5173/')) { $Ready = $true; break }
  Start-Sleep -Seconds 1
}
if (-not $Ready) { throw 'Scout did not start. Check that ports 5173 and 8000 are available.' }
Start-Process 'http://127.0.0.1:5173/'
Write-Host 'Scout is running at http://127.0.0.1:5173/' -ForegroundColor Cyan
