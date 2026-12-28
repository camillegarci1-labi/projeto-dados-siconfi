"""
Camada prata dos municípios.

O quê: uma linha por município e recorte, com DCL e RCL ajustada do RGF Anexo 02.
Como: aceita relatório quadrimestral ou semestral e marca quem não publicou.
Por quê: o top 10 municipal só é honesto se a cobertura vier junto. Município
ausente não entra no ranking como se tivesse dívida zero.
"""

from __future__ import annotations

import pandas as pd

from src.bronze import baixar_entes, localizar_rgf_municipal
from src.config import (
    COLUNA_RGF_POR_PERIODO,
    LIMITE_ALERTA_MUNICIPIO,
    LIMITE_MAXIMO_MUNICIPIO,
    PASTA_PRATA,
    RECORTES_MUNICIPAIS,
)
from src.contas import juntar_campos_ausentes, percentual, status_endividamento, valor_da_conta
from src.io_tabelas import salvar_csv
from src.siconfi_api import ClienteSiconfi

CONTA_DCL = "DividaConsolidadaLiquida"
CONTA_RCL = "RGF2ReceitaCorrenteLiquida"
CONTA_RCL_AJUSTADA = "ReceitaCorrenteLiquidaAjustadaParaCalculoDosLimitesDeEndividamento"
CONTA_DCL_RCL_PUBLICADO = "PercentualDaDCLSobreARCL"


def _periodicidade_e_periodo(pacote: dict, recorte: dict) -> tuple[str, int, str]:
    consulta = pacote.get("consulta") or {}
    periodicidade = consulta.get("in_periodicidade")
    periodo = consulta.get("nr_periodo")
    if periodicidade in ("Q", "S") and periodo is not None:
        periodo = int(periodo)
        return periodicidade, periodo, COLUNA_RGF_POR_PERIODO[(periodicidade, periodo)]

    # Se o cache antigo não tiver a consulta, infere pelo conteúdo das colunas.
    itens = pacote.get("items") or []
    colunas = {item.get("coluna") for item in itens}
    if "Até o 3º Quadrimestre" in colunas or "Até o 2º Quadrimestre" in colunas:
        periodo = recorte["periodo_quadrimestral"]
        return "Q", periodo, COLUNA_RGF_POR_PERIODO[("Q", periodo)]
    periodo = recorte["periodo_semestral"]
    return "S", periodo, COLUNA_RGF_POR_PERIODO[("S", periodo)]


def montar_linha_municipio(municipio: dict, recorte: dict) -> dict:
    id_ente = int(municipio["cod_ibge"])
    pacote = localizar_rgf_municipal(
        ano=recorte["ano"],
        id_ente=id_ente,
        periodo_q=recorte["periodo_quadrimestral"],
        periodo_s=recorte["periodo_semestral"],
    )

    base = {
        "id_recorte": recorte["id_recorte"],
        "ano": recorte["ano"],
        "rotulo_periodo": recorte["rotulo"],
        "parcial": recorte["parcial"],
        "cod_ibge": id_ente,
        "municipio": municipio.get("ente"),
        "uf": municipio.get("uf"),
        "populacao": municipio.get("populacao"),
        "periodicidade": None,
        "periodo": None,
        "status_rgf_anexo_02": "não publicado",
        "dcl": None,
        "rcl": None,
        "rcl_ajustada": None,
        "dcl_rcl_pct": None,
        "dcl_rcl_pct_publicado": None,
        "limite_alerta_pct": LIMITE_ALERTA_MUNICIPIO,
        "limite_maximo_pct": LIMITE_MAXIMO_MUNICIPIO,
        "status_endividamento": "não informado",
        "campos_nao_informados": "dcl; rcl; rcl_ajustada; dcl_rcl_pct",
    }

    if pacote is None:
        base["status_rgf_anexo_02"] = "coleta ausente"
        return base
    if not pacote.get("publicado"):
        return base

    periodicidade, periodo, coluna = _periodicidade_e_periodo(pacote, recorte)
    itens = pacote.get("items") or []

    dcl = valor_da_conta(itens, CONTA_DCL, coluna)
    rcl = valor_da_conta(itens, CONTA_RCL, coluna)
    rcl_ajustada = valor_da_conta(itens, CONTA_RCL_AJUSTADA, coluna)
    dcl_rcl_publicado = valor_da_conta(itens, CONTA_DCL_RCL_PUBLICADO, coluna)
    dcl_rcl_pct = percentual(dcl, rcl_ajustada)

    base.update(
        {
            "periodicidade": periodicidade,
            "periodo": periodo,
            "status_rgf_anexo_02": "publicado",
            "dcl": dcl,
            "rcl": rcl,
            "rcl_ajustada": rcl_ajustada,
            "dcl_rcl_pct": dcl_rcl_pct,
            "dcl_rcl_pct_publicado": dcl_rcl_publicado,
            "status_endividamento": status_endividamento(
                dcl_rcl_pct, LIMITE_ALERTA_MUNICIPIO, LIMITE_MAXIMO_MUNICIPIO
            ),
            "campos_nao_informados": juntar_campos_ausentes(
                [
                    ("dcl", dcl),
                    ("rcl", rcl),
                    ("rcl_ajustada", rcl_ajustada),
                    ("dcl_rcl_pct", dcl_rcl_pct),
                ]
            ),
        }
    )
    return base


def construir_prata_municipios(entes: list[dict] | None = None) -> pd.DataFrame:
    """Gera a prata municipal. Se a lista de entes não vier, lê o bronze."""
    if entes is None:
        from src.bronze import caminho_entes, ler_bronze

        if not caminho_entes().exists():
            entes = baixar_entes(ClienteSiconfi())
        else:
            entes = ler_bronze(caminho_entes())["items"]

    municipios = [e for e in entes if e.get("esfera") == "M"]
    linhas = [
        montar_linha_municipio(municipio, recorte)
        for recorte in RECORTES_MUNICIPAIS
        for municipio in municipios
    ]
    df = pd.DataFrame(linhas)
    caminho = PASTA_PRATA / "municipios_divida_silver.csv"
    salvar_csv(df, caminho)
    print(f"[prata] municipios: {len(df)} linhas -> {caminho}", flush=True)
    return df
