# Peluncur MAGI tanpa mengaktifkan venv (Windows PowerShell). Contoh: & "$HOME\magi\bin\magi.ps1" chat
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
  Write-Error "MAGI: venv tidak ditemukan di $Root\.venv. Buat dulu: py -3.11 -m venv .venv; .venv\Scripts\pip install -e ."
  exit 1
}
& $Py -m magi @args
exit $LASTEXITCODE
