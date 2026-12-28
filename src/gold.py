"""
Camada ouro: rankings e variações.

O quê: ordena estados por autonomia, dependência de transferências e dívida,
e monta os top 10 municipais em valor absoluto e em percentual da RCL.
Como: cada ranking usa um único indicador. Não existe nota composta.
Por quê: juntar autonomia e dívida num índice esconderia o que cada número diz.
Ausência fica de fora do ranking e aparece na cobertura.
"""

from __future__ import annotations

import pandas as pd

from src.config import PASTA_OURO
from src.io_tabelas import salvar_csv


def _ranking(
    df: pd.DataFrame,
    coluna: str,
    crescente: bool,
    colunas_saida: list[str],
) -> pd.DataFrame:
    """Ordena só quem tem o indicador informado. Empate recebe a mesma posição."""
    base = df[df[coluna].notna()].copy()
    base = base.sort_values([coluna, "uf"], ascending=[crescente, True])
    base["posicao"] = base[coluna].rank(method="min", ascending=crescente).astype(int)
    return base[["posicao", *colunas_saida]].reset_index(drop=True)


def _variacao(atual: pd.Series, anterior: pd.Series) -> pd.Series:
    """Diferença só quando os dois anos têm valor. Sem isso, fica vazio."""
    return atual - anterior


def construir_ouro_estados(prata: pd.DataFrame) -> dict[str, pd.DataFrame]:
    saidas: dict[str, pd.DataFrame] = {}

    colunas_rank = [
        "id_recorte",
        "ano",
        "rotulo_periodo",
        "parcial",
        "uf",
        "nome",
        "regiao",
        "receita_corrente",
        "receita_corrente_propria",
        "transferencias_correntes",
        "autonomia_pct",
        "dependencia_transferencias_pct",
        "dependencia_uniao_pct",
        "transferencias_capital",
        "dcl",
        "rcl_ajustada",
        "dcl_rcl_pct",
        "status_endividamento",
        "resultado_primario_com_rpps",
        "campos_nao_informados",
    ]

    rankings = []
    for id_recorte, grupo in prata.groupby("id_recorte", sort=False):
        autonomia = _ranking(grupo, "autonomia_pct", crescente=False, colunas_saida=colunas_rank)
        autonomia.insert(1, "ranking", "autonomia")
        dependencia = _ranking(
            grupo, "dependencia_transferencias_pct", crescente=False, colunas_saida=colunas_rank
        )
        dependencia.insert(1, "ranking", "dependencia_transferencias")
        divida_pct = _ranking(grupo, "dcl_rcl_pct", crescente=False, colunas_saida=colunas_rank)
        divida_pct.insert(1, "ranking", "divida_dcl_rcl")
        divida_abs = _ranking(grupo, "dcl", crescente=False, colunas_saida=colunas_rank)
        divida_abs.insert(1, "ranking", "divida_dcl_absoluta")
        rankings.extend([autonomia, dependencia, divida_pct, divida_abs])

    ouro_rankings = pd.concat(rankings, ignore_index=True)
    saidas["rankings_estados"] = ouro_rankings

    # Variação entre anos fechados e, à parte, entre os recortes parciais comparáveis.
    pares = [
        ("fechado_2024", "fechado_2025", "2025 fechado menos 2024 fechado"),
        ("parcial_2024", "parcial_2025", "2025 parcial menos 2024 parcial"),
        ("parcial_2025", "parcial_2026", "2026 parcial menos 2025 parcial"),
    ]
    indicadores = [
        "autonomia_pct",
        "dependencia_transferencias_pct",
        "dependencia_uniao_pct",
        "receita_corrente_propria",
        "transferencias_correntes",
        "dcl",
        "dcl_rcl_pct",
        "resultado_primario_com_rpps",
    ]

    linhas_var = []
    for id_antes, id_depois, rotulo in pares:
        antes = prata[prata["id_recorte"] == id_antes].set_index("uf")
        depois = prata[prata["id_recorte"] == id_depois].set_index("uf")
        for uf in depois.index:
            linha = {
                "comparacao": rotulo,
                "id_recorte_base": id_antes,
                "id_recorte_atual": id_depois,
                "uf": uf,
                "nome": depois.loc[uf, "nome"],
                "parcial": bool(depois.loc[uf, "parcial"]),
            }
            for indicador in indicadores:
                valor_atual = depois.loc[uf, indicador] if uf in depois.index else pd.NA
                valor_antes = antes.loc[uf, indicador] if uf in antes.index else pd.NA
                linha[f"{indicador}_base"] = valor_antes
                linha[f"{indicador}_atual"] = valor_atual
                if pd.notna(valor_atual) and pd.notna(valor_antes):
                    linha[f"delta_{indicador}"] = valor_atual - valor_antes
                else:
                    linha[f"delta_{indicador}"] = pd.NA
            linhas_var.append(linha)

    saidas["variacao_estados"] = pd.DataFrame(linhas_var)

    # Cobertura: quantos estados entraram em cada ranking.
    cobertura = []
    for id_recorte, grupo in prata.groupby("id_recorte", sort=False):
        cobertura.append(
            {
                "id_recorte": id_recorte,
                "rotulo_periodo": grupo["rotulo_periodo"].iloc[0],
                "estados_no_recorte": int(len(grupo)),
                "rreo_anexo_01_publicado": int((grupo["status_rreo_anexo_01"] == "publicado").sum()),
                "rreo_anexo_06_publicado": int((grupo["status_rreo_anexo_06"] == "publicado").sum()),
                "rgf_anexo_02_publicado": int((grupo["status_rgf_anexo_02"] == "publicado").sum()),
                "com_dependencia": int(grupo["dependencia_transferencias_pct"].notna().sum()),
                "com_autonomia": int(grupo["autonomia_pct"].notna().sum()),
                "com_dcl_rcl": int(grupo["dcl_rcl_pct"].notna().sum()),
                "operacoes_credito_nao_informadas": int(grupo["operacoes_credito"].isna().sum()),
            }
        )
    saidas["cobertura_estados"] = pd.DataFrame(cobertura)

    # Tabela larga do recorte, útil para o painel e para conferência.
    saidas["painel_estados"] = prata.copy()
    return saidas


def construir_ouro_municipios(prata: pd.DataFrame) -> dict[str, pd.DataFrame]:
    saidas: dict[str, pd.DataFrame] = {}
    coberturas = []
    tops_abs = []
    tops_pct = []

    for id_recorte, grupo in prata.groupby("id_recorte", sort=False):
        publicados = grupo[grupo["status_rgf_anexo_02"] == "publicado"]
        com_dcl = publicados[publicados["dcl"].notna()]
        com_pct = publicados[publicados["dcl_rcl_pct"].notna()]
        total = int(len(grupo))

        coberturas.append(
            {
                "id_recorte": id_recorte,
                "rotulo_periodo": grupo["rotulo_periodo"].iloc[0],
                "parcial": bool(grupo["parcial"].iloc[0]),
                "municipios_na_lista_siconfi": total,
                "rgf_publicado": int(len(publicados)),
                "rgf_quadrimestral": int((publicados["periodicidade"] == "Q").sum()),
                "rgf_semestral": int((publicados["periodicidade"] == "S").sum()),
                "com_dcl": int(len(com_dcl)),
                "com_dcl_rcl": int(len(com_pct)),
                "cobertura_publicacao_pct": (100.0 * len(publicados) / total) if total else pd.NA,
                "cobertura_ranking_absoluto_pct": (100.0 * len(com_dcl) / total) if total else pd.NA,
                "cobertura_ranking_relativo_pct": (100.0 * len(com_pct) / total) if total else pd.NA,
                "acima_limite_maximo": int(
                    (com_pct["status_endividamento"] == "acima do limite máximo").sum()
                ),
                "acima_limite_alerta": int(
                    (com_pct["status_endividamento"] == "acima do limite de alerta").sum()
                ),
            }
        )

        top_abs = com_dcl.sort_values(["dcl", "cod_ibge"], ascending=[False, True]).head(10).copy()
        top_abs.insert(0, "posicao", range(1, len(top_abs) + 1))
        top_abs.insert(1, "ranking", "dcl_absoluta")
        tops_abs.append(top_abs)

        top_pct = com_pct.sort_values(
            ["dcl_rcl_pct", "cod_ibge"], ascending=[False, True]
        ).head(10).copy()
        top_pct.insert(0, "posicao", range(1, len(top_pct) + 1))
        top_pct.insert(1, "ranking", "dcl_rcl_pct")
        tops_pct.append(top_pct)

    saidas["cobertura_municipios"] = pd.DataFrame(coberturas)
    saidas["top10_municipios_dcl"] = pd.concat(tops_abs, ignore_index=True) if tops_abs else pd.DataFrame()
    saidas["top10_municipios_dcl_rcl"] = pd.concat(tops_pct, ignore_index=True) if tops_pct else pd.DataFrame()
    return saidas


def salvar_ouro(tabelas: dict[str, pd.DataFrame]) -> None:
    PASTA_OURO.mkdir(parents=True, exist_ok=True)
    for nome, df in tabelas.items():
        caminho = PASTA_OURO / f"{nome}.csv"
        salvar_csv(df, caminho)
        print(f"[ouro] {nome}: {len(df)} linhas -> {caminho}", flush=True)


def construir_ouro(prata_estados: pd.DataFrame, prata_municipios: pd.DataFrame) -> dict[str, pd.DataFrame]:
    tabelas = {}
    tabelas.update(construir_ouro_estados(prata_estados))
    tabelas.update(construir_ouro_municipios(prata_municipios))
    salvar_ouro(tabelas)
    return tabelas
