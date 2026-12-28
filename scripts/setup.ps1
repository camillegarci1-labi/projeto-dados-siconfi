# Prepara o ambiente no Windows, dentro do VS Code / PowerShell.
# Rode na pasta do projeto:
#   .\scripts\setup.ps1

$ErrorActionPreference = "Stop"

Write-Host "Criando ambiente virtual em .venv ..."
py -3 -m venv .venv

Write-Host "Ativando o ambiente ..."
& .\.venv\Scripts\Activate.ps1

Write-Host "Instalando dependencias ..."
python -m pip install --upgrade pip
pip install -r requirements.txt

Write-Host ""
Write-Host "Pronto. Proximos comandos:"
Write-Host "  python -m src.pipeline"
Write-Host "  python -m pytest"
Write-Host "  streamlit run dashboard/app.py"
