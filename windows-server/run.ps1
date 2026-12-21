$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path ".venv\\Scripts\\python.exe")) {
  py -3.12 -m venv .venv
  & ".venv\\Scripts\\python.exe" -m pip install --upgrade pip
  & ".venv\\Scripts\\python.exe" -m pip install -r requirements.txt
}
if (-not (Test-Path "config.yaml")) { Copy-Item "config.example.yaml" "config.yaml" }
& ".venv\\Scripts\\python.exe" main.py
exit $LASTEXITCODE
