$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
  py -3.12 -m venv (Join-Path $PSScriptRoot ".venv")
  if (-not (Test-Path $python)) { throw "Python 3.12 virtual environment creation failed." }
  & $python -m pip install --upgrade pip
}
# Always reconcile dependencies so branch updates install newly added providers.
& $python -m pip install -r (Join-Path $PSScriptRoot "requirements.txt")
if (-not (Test-Path (Join-Path $PSScriptRoot "config.yaml"))) {
  Copy-Item (Join-Path $PSScriptRoot "config.example.yaml") (Join-Path $PSScriptRoot "config.yaml")
}
& $python (Join-Path $PSScriptRoot "main.py")
exit $LASTEXITCODE
