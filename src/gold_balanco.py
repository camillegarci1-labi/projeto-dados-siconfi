"""
Camada ouro do saldo Sul versus restante do Brasil.

O quê: soma o Sul e o restante e calcula participações.
Como: soma só valores informados. Se um estado do bloco não tem o componente, o bloco fica sem total.
Por quê: a pergunta da separação precisa do bloco inteiro, não de uma média inventada.
"""

from __future__ import annotations

import pandas as pd

from src.config import PASTA_OURO
from src.io_tabelas import salvar_csv

COLUNAS_SOMA = [
    "arrecadacao_federal",
    "transferencias_obrigatorias",
    "fpe",
    "fpm",
    "fundeb_uniao",
    "bolsa_familia",
    "beneficios_inss",
    "royalties",
    "fluxos_federais_alocados",
    "saldo_fiscal_parcial",
    "populacao",
    "pib",
    "exportacoes_fob_usd",
    "importacoes_fob_usd",
]


def _soma_bloco(grupo: pd.DataFrame, coluna: str):
    if grupo[coluna].isna().any():
        return pd.NA
    return grupo[coluna].sum()


def construir_ouro_balanco(prata: pd.DataFrame) -> dict[str, pd.DataFrame]:
    blocos = []
    for (id_recorte, bloco), grupo in prata.groupby(["id_recorte", "bloco"], sort=False):
        linha = {
            "id_recorte": id_recorte,
            "ano": int(grupo["ano"].iloc[0]),
            "rotulo_periodo": grupo["rotulo_periodo"].iloc[0],
            "parcial": bool(grupo["parcial"].iloc[0]),
            "bloco": bloco,
            "ufs": int(grupo["uf"].nunique()),
        }
        for coluna in COLUNAS_SOMA:
            linha[coluna] = _soma_bloco(grupo, coluna)
        if pd.notna(linha["saldo_fiscal_parcial"]) and pd.notna(linha["populacao"]) and linha["populacao"]:
            linha["saldo_per_capita"] = linha["saldo_fiscal_parcial"] / linha["populacao"]
        else:
            linha["saldo_per_capita"] = pd.NA
        if pd.notna(linha["saldo_fiscal_parcial"]) and pd.notna(linha["pib"]) and linha["pib"]:
            linha["saldo_pct_pib"] = 100.0 * linha["saldo_fiscal_parcial"] / linha["pib"]
        else:
            linha["saldo_pct_pib"] = pd.NA
        if pd.notna(linha["pib"]) and pd.notna(linha["populacao"]) and linha["populacao"]:
            linha["pib_per_capita"] = linha["pib"] / linha["populacao"]
        else:
            linha["pib_per_capita"] = pd.NA
        blocos.append(linha)

    ouro_blocos = pd.DataFrame(blocos)

    # Participação do Sul no Brasil, só quando os dois lados existem.
    participacoes = []
    for id_recorte, grupo in ouro_blocos.groupby("id_recorte", sort=False):
        sul = grupo[grupo["bloco"] == "Sul"].iloc[0]
        resto = grupo[grupo["bloco"] == "Restante do Brasil"].iloc[0]
        linha = {
            "id_recorte": id_recorte,
            "rotulo_periodo": sul["rotulo_periodo"],
            "parcial": bool(sul["parcial"]),
        }
        for coluna in [
            "arrecadacao_federal",
            "fluxos_federais_alocados",
            "populacao",
            "pib",
            "exportacoes_fob_usd",
        ]:
            if pd.notna(sul[coluna]) and pd.notna(resto[coluna]) and (sul[coluna] + resto[coluna]) != 0:
                linha[f"participacao_sul_{coluna}_pct"] = 100.0 * sul[coluna] / (sul[coluna] + resto[coluna])
            else:
                linha[f"participacao_sul_{coluna}_pct"] = pd.NA
        participacoes.append(linha)

    saidas = {
        "balanco_blocos": ouro_blocos,
        "balanco_participacao_sul": pd.DataFrame(participacoes),
        "balanco_ufs": prata.copy(),
    }
    PASTA_OURO.mkdir(parents=True, exist_ok=True)
    for nome, df in saidas.items():
        caminho = PASTA_OURO / f"{nome}.csv"
        salvar_csv(df, caminho)
        print(f"[ouro] {nome}: {len(df)} -> {caminho}", flush=True)
    return saidas
