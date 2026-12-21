# Build a standalone PrintXen.exe with PyInstaller.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = $env:PYTHON
if (-not $python) {
    $venvPython = Join-Path $root ".venv\Scripts\python.exe"
    if (Test-Path $venvPython) {
        $python = $venvPython
    } else {
        $python = "python"
    }
}

& $python -m PyInstaller `
  --noconfirm `
  --clean `
  --onefile `
  --windowed `
  --paths . `
  --distpath dist `
  --workpath build/pyinstaller `
  --specpath . `
  --collect-data printxen `
  --collect-data timiniprint `
  --copy-metadata timini-print `
  --collect-all bleak `
  --collect-all pypdfium2 `
  --collect-all pypdfium2_raw `
  --icon (Join-Path $root "printxen\assets\app.ico") `
  --name PrintXen `
  run_printxen.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE"
}
Write-Host "Built: $(Join-Path $root 'dist\PrintXen.exe')"
