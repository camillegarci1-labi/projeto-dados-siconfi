"""
Leitura e escrita das tabelas processadas.

O quê: grava CSV em UTF-8 com BOM e ponto e vírgula.
Como: o Excel em português abre esse formato sem quebrar acentos nem colunas.
Por quê: o público do projeto usa Windows e costuma conferir a tabela no Excel.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def salvar_csv(df: pd.DataFrame, caminho: Path) -> None:
    """Salva a tabela criando a pasta se ainda não existir."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(caminho, index=False, sep=";", encoding="utf-8-sig")


def ler_csv(caminho: Path) -> pd.DataFrame:
    """Lê uma tabela gerada por salvar_csv."""
    return pd.read_csv(caminho, sep=";", encoding="utf-8-sig")
