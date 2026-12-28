"""Testes da prata estadual com um demonstrativo mínimo, sem chamar a API."""

from src.contas import valor_da_conta
from src.silver_estados import (
    CONTA_RECEITA_CORRENTE,
    CONTA_TRANSFERENCIAS_CORRENTES,
    montar_linha_estado,
)
from src.config import UFS


def _item(cod, coluna, valor, conta="x"):
    return {
        "cod_conta": cod,
        "conta": conta,
        "coluna": coluna,
        "valor": valor,
        "populacao": 1000,
    }


def test_receita_propria_subtrai_transferencia_corrente_e_ignora_filhas(monkeypatch, tmp_path):
    """
    A conta-pai de transferências vale 40. As filhas também somam 40.
    A prata deve usar só a pai: receita própria = 100 - 40 = 60, não 100 - 80.
    """
    itens_01 = [
        _item("ReceitasCorrentes", "Até o Bimestre (c)", 100),
        _item("TransferenciasCorrentes", "Até o Bimestre (c)", 40),
        _item("TransferenciasCorrentesDaUniaoEDeSuasEntidades", "Até o Bimestre (c)", 30),
        _item("TransferenciasCorrentesDosMunicipiosEDeSuasEntidades", "Até o Bimestre (c)", 10),
        _item("ReceitaTributaria", "Até o Bimestre (c)", 55),
        _item("TransferenciasDeCapital", "Até o Bimestre (c)", 7),
        _item("TotalReceitas", "Até o Bimestre (c)", 120),
        _item("TotalDespesas", "DESPESAS EMPENHADAS ATÉ O BIMESTRE (f)", 90),
        _item("TotalDespesas", "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (h)", 80),
        _item("TotalDespesas", "DESPESAS PAGAS ATÉ O BIMESTRE (j)", 70),
        # Operação de crédito ausente de propósito.
        # Previsão não pode entrar no realizado.
        _item("ReceitasCorrentes", "PREVISÃO INICIAL", 500),
    ]
    itens_06 = [
        _item("ResultadoPrimarioComRPPSAcimaDaLinha", "VALOR", 12),
        _item("ResultadoPrimarioSemRPPSAcimaDaLinha", "VALOR", 99),
    ]
    itens_rgf = [
        _item("DividaConsolidadaLiquida", "Até o 3º Quadrimestre", 200),
        _item(
            "ReceitaCorrenteLiquidaAjustadaParaCalculoDosLimitesDeEndividamento",
            "Até o 3º Quadrimestre",
            100,
        ),
        _item("PercentualDaDCLSobreARCL", "Até o 3º Quadrimestre", 200),
    ]

    def falso_leitura(caminho):
        texto = str(caminho)
        if "Anexo 01" in texto or "Anexo_01" in texto:
            itens = itens_01
        elif "Anexo 06" in texto or "Anexo_06" in texto:
            itens = itens_06
        else:
            itens = itens_rgf
        return {"publicado": True, "items": itens}

    monkeypatch.setattr("src.silver_estados.ler_bronze", falso_leitura)
    monkeypatch.setattr("src.silver_estados.caminho_rreo", lambda *a, **k: tmp_path / f"rreo_{a[3]}.json")
    monkeypatch.setattr("src.silver_estados.caminho_rgf", lambda *a, **k: tmp_path / "rgf.json")

    # Os caminhos falsos precisam existir para a função tentar ler.
    (tmp_path / "rreo_RREO-Anexo 01.json").write_text("{}", encoding="utf-8")
    (tmp_path / "rreo_RREO-Anexo 06.json").write_text("{}", encoding="utf-8")
    (tmp_path / "rgf.json").write_text("{}", encoding="utf-8")

    # caminho_rreo real inclui o nome do anexo. O monkeypatch acima ignora isso
    # e devolve um arquivo conforme o anexo recebido. Ajusta o exists:
    ente = next(u for u in UFS if u["uf"] == "SP")
    recorte = {
        "id_recorte": "fechado_2025",
        "ano": 2025,
        "bimestre_rreo": 6,
        "quadrimestre_rgf": 3,
        "tipo_periodo": "fechado",
        "rotulo": "2025 fechado",
        "parcial": False,
    }

    # Garante que Path.exists seja verdadeiro para os caminhos inventados.
    monkeypatch.setattr("pathlib.Path.exists", lambda self: True)

    linha = montar_linha_estado(ente, recorte)

    assert linha["receita_corrente"] == 100
    assert linha["transferencias_correntes"] == 40
    assert linha["receita_corrente_propria"] == 60
    assert linha["autonomia_pct"] == 60
    assert linha["dependencia_transferencias_pct"] == 40
    assert linha["transferencias_capital"] == 7
    assert linha["operacoes_credito"] is None
    assert linha["receita_exceto_credito"] is None
    assert "operacoes_credito" in linha["campos_nao_informados"]
    assert linha["resultado_primario_com_rpps"] == 12
    assert linha["dcl_rcl_pct"] == 200
    # 200% ainda não ultrapassa o máximo; fica na faixa de alerta, acima de 180%.
    assert linha["status_endividamento"] == "acima do limite de alerta"

    # Confirma que a função de conta não somaria as filhas se alguém pedisse a pai.
    assert valor_da_conta(itens_01, CONTA_TRANSFERENCIAS_CORRENTES, "Até o Bimestre (c)") == 40
    assert valor_da_conta(itens_01, CONTA_RECEITA_CORRENTE, "Até o Bimestre (c)") == 100


def test_relatorio_nao_publicado_fica_nao_informado(monkeypatch):
    monkeypatch.setattr("pathlib.Path.exists", lambda self: True)
    monkeypatch.setattr(
        "src.silver_estados.ler_bronze",
        lambda caminho: {"publicado": False, "items": []},
    )
    ente = next(u for u in UFS if u["uf"] == "AC")
    recorte = {
        "id_recorte": "parcial_2026",
        "ano": 2026,
        "bimestre_rreo": 5,
        "quadrimestre_rgf": 2,
        "tipo_periodo": "parcial",
        "rotulo": "2026 PARCIAL",
        "parcial": True,
    }
    linha = montar_linha_estado(ente, recorte)
    assert linha["status_rreo_anexo_01"] == "não publicado"
    assert linha["receita_corrente"] is None
    assert linha["dependencia_transferencias_pct"] is None
    assert linha["dcl"] is None
    assert linha["parcial"] is True
