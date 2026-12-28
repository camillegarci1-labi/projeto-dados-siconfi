"""Testes das regras de leitura: ausência não vira zero e conta-pai não soma filha."""

from src.contas import diferenca, percentual, status_endividamento, valor_da_conta


def test_linha_ausente_nao_vira_zero():
    itens = [
        {
            "cod_conta": "ReceitasCorrentes",
            "coluna": "Até o Bimestre (c)",
            "valor": 100.0,
        }
    ]
    assert valor_da_conta(itens, "ReceitasDeOperacoesDeCredito", "Até o Bimestre (c)") is None


def test_zero_publicado_continua_zero():
    itens = [
        {
            "cod_conta": "ReceitasDeOperacoesDeCredito",
            "coluna": "Até o Bimestre (c)",
            "valor": 0,
        }
    ]
    assert valor_da_conta(itens, "ReceitasDeOperacoesDeCredito", "Até o Bimestre (c)") == 0.0


def test_nao_usa_previsao_quando_pede_realizado():
    itens = [
        {
            "cod_conta": "ReceitasCorrentes",
            "coluna": "PREVISÃO INICIAL",
            "valor": 999.0,
        },
        {
            "cod_conta": "ReceitasCorrentes",
            "coluna": "Até o Bimestre (c)",
            "valor": 50.0,
        },
    ]
    assert valor_da_conta(itens, "ReceitasCorrentes", "Até o Bimestre (c)") == 50.0


def test_percentual_exige_os_dois_lados():
    assert percentual(10, None) is None
    assert percentual(None, 10) is None
    assert percentual(10, 0) is None
    assert percentual(25, 100) == 25.0


def test_diferenca_nao_completa_ausencia():
    assert diferenca(100, None) is None
    assert diferenca(100, 40) == 60


def test_status_divida_estadual():
    assert status_endividamento(None, 180, 200) == "não informado"
    assert status_endividamento(150, 180, 200) == "dentro do limite de alerta"
    assert status_endividamento(180.1, 180, 200) == "acima do limite de alerta"
    assert status_endividamento(200.1, 180, 200) == "acima do limite máximo"
    # DCL negativa: ente credor líquido, abaixo do alerta.
    assert status_endividamento(-10, 180, 200) == "dentro do limite de alerta"
