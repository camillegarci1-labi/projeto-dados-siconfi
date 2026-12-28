# Abre o painel. Os CSV de data/silver e data/gold ja precisam existir.
$ErrorActionPreference = "Stop"
& .\.venv\Scripts\Activate.ps1
streamlit run dashboard/app.py
