"""
Camada prata dos estados.

O quê: transforma os JSON brutos em uma linha por UF e recorte.
Como: lê só contas-pai, só valores realizados, e deixa ausente o que não veio.
Por quê: o ranking precisa de indicadores comparáveis, sem previsão orçamentária
e sem completar buraco com zero.
"""

from __future__ import annotations

import pandas as pd

from src.bronze import caminho_rreo, caminho_rgf, ler_bronze
from src.config import (
    COLUNA_DESPESA_EMPENHADA,
    COLUNA_DESPESA_LIQUIDADA,
    COLUNA_DESPESA_PAGA,
    COLUNA_RECEITA_REALIZADA,
    COLUNA_RESULTADO_PRIMARIO,
    COLUNA_RGF_POR_PERIODO,
    LIMITE_ALERTA_ESTADO,
    LIMITE_MAXIMO_ESTADO,
    PASTA_PRATA,
    RECORTES_ESTADUAIS,
    UFS,
)
from src.contas import (
    diferenca,
    juntar_campos_ausentes,
    percentual,
    status_endividamento,
    valor_da_conta,
)
from src.io_tabelas import salvar_csv

# Contas-pai do RREO Anexo 01. Não usar as filhas junto com a pai.
CONTA_RECEITA_CORRENTE = "ReceitasCorrentes"
CONTA_RECEITA_TRIBUTARIA = "ReceitaTributaria"
CONTA_TRANSFERENCIAS_CORRENTES = "TransferenciasCorrentes"
CONTA_TRANSFERENCIAS_UNIAO = "TransferenciasCorrentesDaUniaoEDeSuasEntidades"
CONTA_TRANSFERENCIAS_CAPITAL = "TransferenciasDeCapital"
CONTA_OPERACOES_CREDITO = "ReceitasDeOperacoesDeCredito"
CONTA_RECEITA_TOTAL = "TotalReceitas"
CONTA_DESPESA_TOTAL = "TotalDespesas"

# Resultado primário acima da linha, COM RPPS. A linha SEM RPPS não entra na soma.
CONTA_RESULTADO_PRIMARIO_COM_RPPS = "ResultadoPrimarioComRPPSAcimaDaLinha"

# Contas do RGF Anexo 02.
CONTA_DCL = "DividaConsolidadaLiquida"
CONTA_RCL_AJUSTADA = "ReceitaCorrenteLiquidaAjustadaParaCalculoDosLimitesDeEndividamento"
CONTA_DCL_RCL_PUBLICADO = "PercentualDaDCLSobreARCL"


def _itens_se_publicados(caminho) -> tuple[list[dict], str]:
    """Lê o bronze e diz se o relatório foi publicado."""
    if not caminho.exists():
        return [], "coleta ausente"
    pacote = ler_bronze(caminho)
    if not pacote.get("publicado"):
        return [], "não publicado"
    return pacote.get("items") or [], "publicado"


def montar_linha_estado(ente: dict, recorte: dict) -> dict:
    """Monta uma linha da prata para uma UF e um recorte."""
    ano = recorte["ano"]
    bimestre = recorte["bimestre_rreo"]
    quadrimestre = recorte["quadrimestre_rgf"]
    id_ente = ente["cod_ibge"]

    itens_01, status_rreo_01 = _itens_se_publicados(
        caminho_rreo(ano, bimestre, id_ente, "RREO-Anexo 01")
    )
    itens_06, status_rreo_06 = _itens_se_publicados(
        caminho_rreo(ano, bimestre, id_ente, "RREO-Anexo 06")
    )
    itens_rgf, status_rgf = _itens_se_publicados(
        caminho_rgf(ano, "Q", quadrimestre, id_ente, "RGF")
    )

    coluna_receita = COLUNA_RECEITA_REALIZADA
    receita_corrente = valor_da_conta(itens_01, CONTA_RECEITA_CORRENTE, coluna_receita)
    receita_tributaria = valor_da_conta(itens_01, CONTA_RECEITA_TRIBUTARIA, coluna_receita)
    transferencias_correntes = valor_da_conta(
        itens_01, CONTA_TRANSFERENCIAS_CORRENTES, coluna_receita
    )
    transferencias_uniao = valor_da_conta(itens_01, CONTA_TRANSFERENCIAS_UNIAO, coluna_receita)
    transferencias_capital = valor_da_conta(
        itens_01, CONTA_TRANSFERENCIAS_CAPITAL, coluna_receita
    )
    operacoes_credito = valor_da_conta(itens_01, CONTA_OPERACOES_CREDITO, coluna_receita)
    receita_total = valor_da_conta(itens_01, CONTA_RECEITA_TOTAL, coluna_receita)

    despesa_empenhada = valor_da_conta(itens_01, CONTA_DESPESA_TOTAL, COLUNA_DESPESA_EMPENHADA)
    despesa_liquidada = valor_da_conta(itens_01, CONTA_DESPESA_TOTAL, COLUNA_DESPESA_LIQUIDADA)
    despesa_paga = valor_da_conta(itens_01, CONTA_DESPESA_TOTAL, COLUNA_DESPESA_PAGA)

    # Receita corrente própria = receita corrente − transferências correntes.
    # Transferência de capital fica de fora desta conta, em coluna separada.
    receita_corrente_propria = diferenca(receita_corrente, transferencias_correntes)

    # Operação de crédito é financiamento, não receita corrente própria.
    # Só subtraímos quando a linha de crédito foi publicada.
    receita_exceto_credito = diferenca(receita_total, operacoes_credito)

    autonomia_pct = percentual(receita_corrente_propria, receita_corrente)
    dependencia_pct = percentual(transferencias_correntes, receita_corrente)
    dependencia_uniao_pct = percentual(transferencias_uniao, receita_corrente)

    # Saldo de execução: receita orçamentária total realizada menos despesa paga.
    saldo_execucao = diferenca(receita_total, despesa_paga)

    resultado_primario = valor_da_conta(
        itens_06,
        CONTA_RESULTADO_PRIMARIO_COM_RPPS,
        COLUNA_RESULTADO_PRIMARIO,
    )

    coluna_rgf = COLUNA_RGF_POR_PERIODO[("Q", quadrimestre)]
    dcl = valor_da_conta(itens_rgf, CONTA_DCL, coluna_rgf)
    rcl_ajustada = valor_da_conta(itens_rgf, CONTA_RCL_AJUSTADA, coluna_rgf)
    dcl_rcl_publicado = valor_da_conta(itens_rgf, CONTA_DCL_RCL_PUBLICADO, coluna_rgf)

    # O indicador de limite é recalculado com DCL e RCL ajustada publicadas,
    # para o ranking usar a mesma regra em todos os estados.
    dcl_rcl_pct = percentual(dcl, rcl_ajustada)
    status_divida = status_endividamento(
        dcl_rcl_pct, LIMITE_ALERTA_ESTADO, LIMITE_MAXIMO_ESTADO
    )

    campos = juntar_campos_ausentes(
        [
            ("receita_corrente", receita_corrente),
            ("receita_tributaria", receita_tributaria),
            ("transferencias_correntes", transferencias_correntes),
            ("transferencias_uniao", transferencias_uniao),
            ("receita_corrente_propria", receita_corrente_propria),
            ("autonomia_pct", autonomia_pct),
            ("dependencia_transferencias_pct", dependencia_pct),
            ("transferencias_capital", transferencias_capital),
            ("receita_orcamentaria_total", receita_total),
            ("operacoes_credito", operacoes_credito),
            ("receita_exceto_credito", receita_exceto_credito),
            ("despesa_empenhada", despesa_empenhada),
            ("despesa_liquidada", despesa_liquidada),
            ("despesa_paga", despesa_paga),
            ("saldo_execucao", saldo_execucao),
            ("resultado_primario_com_rpps", resultado_primario),
            ("dcl", dcl),
            ("rcl_ajustada", rcl_ajustada),
            ("dcl_rcl_pct", dcl_rcl_pct),
        ]
    )

    populacao = None
    for item in itens_01 or itens_rgf or itens_06:
        if item.get("populacao") is not None:
            populacao = item.get("populacao")
            break

    return {
        "id_recorte": recorte["id_recorte"],
        "ano": ano,
        "tipo_periodo": recorte["tipo_periodo"],
        "rotulo_periodo": recorte["rotulo"],
        "parcial": recorte["parcial"],
        "bimestre_rreo": bimestre,
        "quadrimestre_rgf": quadrimestre,
        "cod_ibge": id_ente,
        "uf": ente["uf"],
        "nome": ente["nome"],
        "regiao": ente["regiao"],
        "populacao": populacao,
        "status_rreo_anexo_01": status_rreo_01,
        "status_rreo_anexo_06": status_rreo_06,
        "status_rgf_anexo_02": status_rgf,
        "receita_corrente": receita_corrente,
        "receita_tributaria": receita_tributaria,
        "transferencias_correntes": transferencias_correntes,
        "transferencias_uniao": transferencias_uniao,
        "receita_corrente_propria": receita_corrente_propria,
        "autonomia_pct": autonomia_pct,
        "dependencia_transferencias_pct": dependencia_pct,
        "dependencia_uniao_pct": dependencia_uniao_pct,
        "transferencias_capital": transferencias_capital,
        "receita_orcamentaria_total": receita_total,
        "operacoes_credito": operacoes_credito,
        "receita_exceto_credito": receita_exceto_credito,
        "despesa_empenhada": despesa_empenhada,
        "despesa_liquidada": despesa_liquidada,
        "despesa_paga": despesa_paga,
        "saldo_execucao": saldo_execucao,
        "resultado_primario_com_rpps": resultado_primario,
        "dcl": dcl,
        "rcl_ajustada": rcl_ajustada,
        "dcl_rcl_pct": dcl_rcl_pct,
        "dcl_rcl_pct_publicado": dcl_rcl_publicado,
        "limite_alerta_pct": LIMITE_ALERTA_ESTADO,
        "limite_maximo_pct": LIMITE_MAXIMO_ESTADO,
        "status_endividamento": status_divida,
        "campos_nao_informados": campos,
    }


def construir_prata_estados() -> pd.DataFrame:
    """Gera a tabela prata dos 27 estados em todos os recortes."""
    linhas = [
        montar_linha_estado(ente, recorte)
        for recorte in RECORTES_ESTADUAIS
        for ente in UFS
    ]
    df = pd.DataFrame(linhas)
    caminho = PASTA_PRATA / "estados_fiscal_silver.csv"
    salvar_csv(df, caminho)
    print(f"[prata] estados: {len(df)} linhas -> {caminho}", flush=True)
    return df
