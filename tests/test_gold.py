"""Rankings não misturam indicadores e não colocam ausência no topo."""

import pandas as pd

from src.gold import construir_ouro_estados, construir_ouro_municipios


def _estado(uf, dependencia, autonomia, dcl, dcl_rcl, recorte="fechado_2025"):
    return {
        "id_recorte": recorte,
        "ano": 2025,
        "rotulo_periodo": "2025 fechado",
        "parcial": False,
        "uf": uf,
        "nome": uf,
        "regiao": "Norte",
        "receita_corrente": 100.0,
        "receita_corrente_propria": autonomia,
        "transferencias_correntes": dependencia,
        "autonomia_pct": autonomia,
        "dependencia_transferencias_pct": dependencia,
        "dependencia_uniao_pct": dependencia,
        "transferencias_capital": 1.0,
        "dcl": dcl,
        "rcl_ajustada": 100.0,
        "dcl_rcl_pct": dcl_rcl,
        "status_endividamento": "dentro do limite de alerta",
        "resultado_primario_com_rpps": 1.0,
        "campos_nao_informados": "",
        "status_rreo_anexo_01": "publicado",
        "status_rreo_anexo_06": "publicado",
        "status_rgf_anexo_02": "publicado",
        "operacoes_credito": None,
    }


def test_ranking_dependencia_nao_usa_divida():
    prata = pd.DataFrame(
        [
            _estado("AC", dependencia=80, autonomia=20, dcl=10, dcl_rcl=10),
            _estado("SP", dependencia=20, autonomia=80, dcl=900, dcl_rcl=120),
            _estado("RR", dependencia=None, autonomia=None, dcl=5, dcl_rcl=5),
        ]
    )
    ouro = construir_ouro_estados(prata)
    dep = ouro["rankings_estados"]
    dep = dep[dep["ranking"] == "dependencia_transferencias"].sort_values("posicao")
    assert list(dep["uf"]) == ["AC", "SP"]
    assert "RR" not in set(dep["uf"])

    divida = ouro["rankings_estados"]
    divida = divida[divida["ranking"] == "divida_dcl_absoluta"].sort_values("posicao")
    assert list(divida["uf"]) == ["SP", "AC", "RR"]


def test_top10_municipal_separa_absoluto_e_relativo():
    linhas = []
    for i in range(12):
        linhas.append(
            {
                "id_recorte": "fechado_2025",
                "rotulo_periodo": "2025 fechado",
                "parcial": False,
                "cod_ibge": 1000 + i,
                "municipio": f"M{i}",
                "uf": "SP",
                "status_rgf_anexo_02": "publicado",
                "periodicidade": "Q" if i % 2 == 0 else "S",
                "dcl": float(i * 10),
                # O menor em valor absoluto pode ser o maior em percentual.
                "dcl_rcl_pct": float(100 - i),
                "status_endividamento": "dentro do limite de alerta",
            }
        )
    # Município sem publicação não pode aparecer no top.
    linhas.append(
        {
            "id_recorte": "fechado_2025",
            "rotulo_periodo": "2025 fechado",
            "parcial": False,
            "cod_ibge": 9999,
            "municipio": "Ausente",
            "uf": "SP",
            "status_rgf_anexo_02": "não publicado",
            "periodicidade": None,
            "dcl": None,
            "dcl_rcl_pct": None,
            "status_endividamento": "não informado",
        }
    )
    ouro = construir_ouro_municipios(pd.DataFrame(linhas))
    top_abs = ouro["top10_municipios_dcl"]
    top_pct = ouro["top10_municipios_dcl_rcl"]
    assert list(top_abs["municipio"])[:1] == ["M11"]
    assert list(top_pct["municipio"])[:1] == ["M0"]
    assert "Ausente" not in set(top_abs["municipio"])
    cobertura = ouro["cobertura_municipios"].iloc[0]
    assert cobertura["municipios_na_lista_siconfi"] == 13
    assert cobertura["rgf_publicado"] == 12
    assert cobertura["rgf_semestral"] == 6
