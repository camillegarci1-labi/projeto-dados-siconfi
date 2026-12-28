"""
Camada bronze das fontes federais usadas no saldo Sul versus o restante do país.

O quê: baixa e guarda a resposta oficial, sem transformar o número.
Como: cada fonte vira um arquivo em data/bronze/federal/. Se o arquivo já existe, reutiliza.
Por quê: o saldo fiscal precisa poder ser refeito e conferido contra a fonte original.
"""

from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

from src.config import PASTA_BRONZE, USER_AGENT

PASTA_FEDERAL = PASTA_BRONZE / "federal"

URL_RFB = "https://www.gov.br/receitafederal/dados/arrecadacao-estado.csv/@@download/file"

# Transferências obrigatórias do Tesouro. FPM_CAPITAIS fica de fora:
# as capitais já estão dentro do FPM somado por estado.
URLS_TESOURO = {
    "fpe": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/d99de819-0efe-4653-9a6d-1f46c208e740/download/fpe.csv",
    "fpm": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/b4058cb2-3bcd-4565-be68-c3a697c40819/download/fpm.csv",
    "ipi_exp": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/f2caeb29-1a84-4562-aedf-e578555278b1/download/ipi-exp.csv",
    "itr": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/334a6d83-ee56-49a5-8723-b35a6c171923/download/itr.csv",
    "lc87_est": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/12b0d335-5e8f-458e-bdf3-aca4e4cc5ec0/download/lc87est.csv",
    "lc87_mun": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/486c4320-a8bd-4184-9b34-14de0407fbc8/download/lc87mun.csv",
    "lc176_est": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/a58f5b6d-4e1f-4571-9597-3c8cca6d8259/download/lc176est.csv",
    "lc176_mun": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/b05b73e1-6189-4be3-8ea6-98d864db8a3c/download/lc176mun.csv",
    "cide_est": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/37a70ae9-3029-4239-81f8-a58294cc05ff/download/cideest.csv",
    "cide_mun": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/9da18bfb-3afa-47b6-9236-b8ba4b2a1327/download/cidemun.csv",
    "fex_est": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/e8ce9bc1-d490-4225-9ab2-06e21766d131/download/fexest.csv",
    "fex_mun": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/42945cd1-9f4b-4815-b4c3-5a87b4e47df7/download/fexmun.csv",
    "iof_est": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/e17f36d7-5953-46fc-b81e-926ac962f238/download/iofest.csv",
    "iof_mun": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/73925c23-4f14-42ef-a8d8-14d9b05ea303/download/iofmun.csv",
    "tcp": "https://www.tesourotransparente.gov.br/ckan/dataset/f85b6632-1c9c-4beb-9e60-72e91156c984/resource/3d6b220a-0106-4ecc-88ce-608245170790/download/tcp.csv",
}

URL_PIB = "https://ftp.ibge.gov.br/Contas_Regionais/2024/ods/Especiais_2010_2024_ods.zip"
URL_POPULACAO = (
    "https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/2024%7C2025%7C2026"
    "/variaveis/9324?localidades=N3%5Ball%5D"
)
URL_COMEX = "https://api-comexstat.mdic.gov.br/general?language=pt"
URL_MISOcial = "https://aplicacoes.mds.gov.br/sagi/servicos/misocial/"

# FUNDEB de origem da União: retenção das transferências federais redistribuída
# pelo fundo, mais a complementação da União. A origem estadual (ICMS, IPVA,
# ITCMD) fica de fora, porque não é fluxo federal.
URLS_FUNDEB = {
    2024: "https://thot-arquivos.tesouro.gov.br/publicacao/48848",
    2025: "https://thot-arquivos.tesouro.gov.br/publicacao/51322",
    2026: "https://thot-arquivos.tesouro.gov.br/publicacao/53824",
}

# Royalties da ANP. A página oficial, atualizada em 22/05/2026, publica até 2025.
# 2026 não estava disponível na coleta.
URLS_ROYALTIES_ESTADO = {
    2024: "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/pg/royalties-estados/royalties-estado-2024.csv",
    2025: "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/pg/royalties-estados/royalties-estado-2025.csv",
}
URLS_ROYALTIES_MUNICIPIO = {
    2024: "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/pg/royalties-municipios/royalties-municipio-2024.csv",
    2025: "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/pg/royalties-municipios/royalties-municipio-2025.csv",
}

URLS_AEPS = {
    2024: (
        "https://www.gov.br/previdencia/pt-br/assuntos/previdencia-social/arquivos/"
        "aeps-2024/secao-i-beneficios/subsecao-b-beneficios-emitidos/beneficios-emitidos/"
        "b-17-valor-mensal-de-beneficios-emitidos-segundo-as-grandes-regioes-e-unidades-da-federacao-2017-2019"
    ),
    2025: (
        "https://www.gov.br/previdencia/pt-br/assuntos/previdencia-social/arquivos/"
        "copy_of_aeps-2025/secao-i-beneficios/subsecao-b-beneficios-emitidos/beneficios-emitidos/"
        "b-17-valor-mensal-de-beneficios-emitidos-segundo-as-grandes-regioes-e-unidades-da-federacao-2017-2019"
    ),
}

MESES_MI_SOCIAL = [
    f"{ano}{mes:02d}"
    for ano in (2024, 2025, 2026)
    for mes in range(1, 13)
    if not (ano == 2026 and mes > 10)
]


def _baixar_bytes(url: str, destino: Path, forcar: bool, dados: bytes | None = None) -> Path:
    if destino.exists() and not forcar:
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    cabecalhos = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
    }
    ultimo_erro: Exception | None = None
    for tentativa in range(1, 5):
        try:
            if dados is None:
                pedido = urllib.request.Request(url, headers=cabecalhos)
            else:
                cabecalhos["Content-Type"] = "application/json"
                pedido = urllib.request.Request(url, data=dados, headers=cabecalhos, method="POST")
            with urllib.request.urlopen(pedido, timeout=120) as resposta:
                conteudo = resposta.read()
            if not conteudo:
                raise RuntimeError(f"Resposta vazia: {url}")
            destino.write_bytes(conteudo)
            time.sleep(0.3)
            return destino
        except Exception as exc:  # noqa: BLE001 - a coleta registra e tenta de novo
            ultimo_erro = exc
            time.sleep(2 ** tentativa)
    raise RuntimeError(f"Falha ao baixar {url}: {ultimo_erro}")


def baixar_federal(forcar: bool = False) -> None:
    """Baixa todas as fontes federais usadas no saldo. Reaproveita o cache."""
    PASTA_FEDERAL.mkdir(parents=True, exist_ok=True)

    print("[bronze federal] Receita Federal", flush=True)
    _baixar_bytes(URL_RFB, PASTA_FEDERAL / "rfb_arrecadacao_por_uf.csv", forcar)

    for nome, url in URLS_TESOURO.items():
        print(f"[bronze federal] Tesouro {nome}", flush=True)
        _baixar_bytes(url, PASTA_FEDERAL / "tesouro" / f"{nome}.csv", forcar)

    print("[bronze federal] IBGE PIB regional", flush=True)
    _baixar_bytes(URL_PIB, PASTA_FEDERAL / "ibge_pib_regional_2010_2024.zip", forcar)

    print("[bronze federal] IBGE população", flush=True)
    _baixar_bytes(URL_POPULACAO, PASTA_FEDERAL / "ibge_populacao_uf.json", forcar)

    for fluxo in ("export", "import"):
        print(f"[bronze federal] Comex {fluxo}", flush=True)
        corpo = json.dumps(
            {
                "flow": fluxo,
                "monthDetail": True,
                "period": {"from": "2024-01", "to": "2025-12"},
                "filters": [],
                "details": ["state"],
                "metrics": ["metricFOB"],
            }
        ).encode("utf-8")
        _baixar_bytes(
            URL_COMEX,
            PASTA_FEDERAL / f"comex_{fluxo}_2024_2025.json",
            True,
            dados=corpo,
        )
        corpo_2026 = json.dumps(
            {
                "flow": fluxo,
                "monthDetail": True,
                "period": {"from": "2026-01", "to": "2026-10"},
                "filters": [],
                "details": ["state"],
                "metrics": ["metricFOB"],
            }
        ).encode("utf-8")
        _baixar_bytes(
            URL_COMEX,
            PASTA_FEDERAL / f"comex_{fluxo}_2026.json",
            forcar,
            dados=corpo_2026,
        )

    for ano, url in URLS_FUNDEB.items():
        print(f"[bronze federal] FUNDEB {ano}", flush=True)
        _baixar_bytes(url, PASTA_FEDERAL / f"fundeb_tesouro_{ano}.xls", forcar)

    for ano, url in URLS_ROYALTIES_ESTADO.items():
        print(f"[bronze federal] royalties estados {ano}", flush=True)
        _baixar_bytes(url, PASTA_FEDERAL / f"royalties_estado_{ano}.csv", forcar)
    for ano, url in URLS_ROYALTIES_MUNICIPIO.items():
        print(f"[bronze federal] royalties municipios {ano}", flush=True)
        _baixar_bytes(url, PASTA_FEDERAL / f"royalties_municipio_{ano}.csv", forcar)

    for ano, url in URLS_AEPS.items():
        print(f"[bronze federal] AEPS {ano}", flush=True)
        _baixar_bytes(url, PASTA_FEDERAL / f"aeps_b17_{ano}.html", forcar)

    for anomes in MESES_MI_SOCIAL:
        destino = PASTA_FEDERAL / "misocial" / f"bolsa_familia_{anomes}.json"
        if destino.exists() and not forcar:
            continue
        print(f"[bronze federal] Bolsa Família {anomes}", flush=True)
        url = (
            f"{URL_MISOcial}?q=anomes:{anomes}"
            "&fl=codigo_ibge,anomes,valor_repassado_bolsa_familia_f,"
            "qtd_total_fam_benef_pbf_ae_aer_todos_i,valor_total_fam_benef_pbf_ae_aer_todos_f"
            "&rows=6000&wt=json"
        )
        _baixar_bytes(url, destino, forcar)

    print("[bronze federal] concluído", flush=True)
