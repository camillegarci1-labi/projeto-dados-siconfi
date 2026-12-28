"""Testes das regras do saldo federal. Não baixam dados."""

from src.gold_balanco import _soma_bloco
from src.silver_balanco import COLUNAS_RFB_ATIVAS, SUL, _numero_br, _numero_tesouro
import pandas as pd


def test_sul_tem_tres_estados():
    assert SUL == {"PR", "SC", "RS"}


def test_numero_brasileiro_com_espaco():
    assert _numero_br(" 87.825.892,30 ") == 87825892.30
    assert _numero_br("") is None
    assert _numero_br("0,00") == 0.0
    assert _numero_br("-") is None


def test_traco_do_tesouro_em_mes_publicado_e_repasse_zero():
    assert _numero_tesouro(" -   ") == 0.0
    assert _numero_tesouro("") is None
    assert _numero_tesouro("1.234,56") == 1234.56


def test_rfb_nao_soma_total_e_partes():
    # Depois de 2003, COFINS total fica em branco e as partes é que valem.
    assert "COFINS" not in COLUNAS_RFB_ATIVAS
    assert "COFINS - FINANCEIRAS" in COLUNAS_RFB_ATIVAS
    assert "COFINS - DEMAIS" in COLUNAS_RFB_ATIVAS
    assert "RECEITA PREVIDENCIÁRIA" in COLUNAS_RFB_ATIVAS
    assert "RECEITA PREVIDENCIÁRIA - PRÓPRIA" not in COLUNAS_RFB_ATIVAS


def test_soma_do_bloco_fica_vazia_se_um_estado_faltou():
    grupo = pd.DataFrame({"saldo_fiscal_parcial": [10.0, None, 3.0]})
    assert pd.isna(_soma_bloco(grupo, "saldo_fiscal_parcial"))


def test_soma_do_bloco_quando_todos_informaram():
    grupo = pd.DataFrame({"saldo_fiscal_parcial": [10.0, -2.0, 3.0]})
    assert _soma_bloco(grupo, "saldo_fiscal_parcial") == 11.0
