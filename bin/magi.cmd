@echo off
rem Peluncur MAGI tanpa mengaktifkan venv (Windows cmd). Tambahkan folder bin ini ke PATH.
set "ROOT=%~dp0.."
if not exist "%ROOT%\.venv\Scripts\python.exe" (
  echo MAGI: venv tidak ditemukan di %ROOT%\.venv. Buat dulu: py -3.11 -m venv .venv ^&^& .venv\Scripts\pip install -e .
  exit /b 1
)
"%ROOT%\.venv\Scripts\python.exe" -m magi %*
