# installer/build.ps1 — build the one-dir standalone bundle into dist\msi-bridge\
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    throw "Dev venv not found at $py. Create it: py -3 -m venv .venv; .\.venv\Scripts\python.exe -m pip install -e .[dev]"
}
& $py -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller not installed. Run: .\.venv\Scripts\python.exe -m pip install -e .[dev]"
}
Remove-Item -Recurse -Force (Join-Path $root "build"), (Join-Path $root "dist") -ErrorAction SilentlyContinue
& $py -m PyInstaller (Join-Path $PSScriptRoot "msi-bridge.spec") --noconfirm `
    --distpath (Join-Path $root "dist") --workpath (Join-Path $root "build")
$exe = Join-Path $root "dist\msi-bridge\msi-bridge.exe"
if (-not (Test-Path $exe)) { throw "Build failed: $exe not found" }
Write-Host "Built $exe"
