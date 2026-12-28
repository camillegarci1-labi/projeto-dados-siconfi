"""
Painel interativo das finanças estaduais e da dívida municipal.

O painel lê somente as camadas prata e ouro já processadas.
Assim ele abre mesmo sem baixar de novo a API do SICONFI.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

RAIZ = Path(__file__).resolve().parent.parent
PASTA_PRATA = RAIZ / "data" / "silver"
PASTA_OURO = RAIZ / "data" / "gold"

st.set_page_config(
    page_title="Estados e transferências | SICONFI",
    page_icon="📊",
    layout="wide",
)


def ler_csv(caminho: Path) -> pd.DataFrame:
    return pd.read_csv(caminho, sep=";", encoding="utf-8-sig")


@st.cache_data
def carregar() -> dict[str, pd.DataFrame]:
    arquivos = {
        "estados": PASTA_PRATA / "estados_fiscal_silver.csv",
        "municipios": PASTA_PRATA / "municipios_divida_silver.csv",
        "rankings": PASTA_OURO / "rankings_estados.csv",
        "variacao": PASTA_OURO / "variacao_estados.csv",
        "cobertura_estados": PASTA_OURO / "cobertura_estados.csv",
        "cobertura_municipios": PASTA_OURO / "cobertura_municipios.csv",
        "top_dcl": PASTA_OURO / "top10_municipios_dcl.csv",
        "top_pct": PASTA_OURO / "top10_municipios_dcl_rcl.csv",
        "balanco_ufs": PASTA_OURO / "balanco_ufs.csv",
        "balanco_blocos": PASTA_OURO / "balanco_blocos.csv",
        "balanco_participacao": PASTA_OURO / "balanco_participacao_sul.csv",
    }
    faltando = [str(c) for c in arquivos.values() if not c.exists()]
    if faltando:
        st.error(
            "Faltam arquivos processados. Rode `python -m src.pipeline` "
            "ou use os CSV já versionados em data/silver e data/gold."
        )
        st.stop()
    return {nome: ler_csv(caminho) for nome, caminho in arquivos.items()}


def reais(valor) -> str:
    if pd.isna(valor):
        return "não informado"
    return f"R$ {valor:,.0f}".replace(",", "X").replace(".", ",").replace("X", ".")


def reais_bi(valor) -> str:
    """Valor grande em bilhões, para o cartão não cortar o número."""
    if pd.isna(valor):
        return "não informado"
    texto = f"{valor / 1_000_000_000:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto} bi"


def pct(valor) -> str:
    if pd.isna(valor):
        return "não informado"
    return f"{valor:,.1f}%".replace(",", "X").replace(".", ",").replace("X", ".")


def numero(valor) -> str:
    if pd.isna(valor):
        return "não informado"
    return f"{valor:,.0f}".replace(",", ".")


dados = carregar()
estados = dados["estados"]

st.title("Quem banca o estado: receita própria ou transferência?")
st.caption(
    "Dados realizados do SICONFI / Tesouro Nacional. "
    "2026 aparece só como recorte parcial e nunca é comparado com ano fechado."
)

recortes = (
    estados[["id_recorte", "rotulo_periodo", "parcial", "ano"]]
    .drop_duplicates()
    .sort_values(["ano", "parcial"], ascending=[False, True])
)
rotulo_para_id = dict(zip(recortes["rotulo_periodo"], recortes["id_recorte"]))

aba_dep, aba_rank, aba_divida, aba_mun, aba_sul, aba_metodo = st.tabs(
    [
        "Dependência de transferências",
        "Rankings dos estados",
        "Dívida e limites legais",
        "Municípios: top 10",
        "Sul e o resto do Brasil",
        "Metodologia e cuidados",
    ]
)

with aba_dep:
    escolha = st.selectbox(
        "Recorte",
        options=list(rotulo_para_id.keys()),
        index=list(rotulo_para_id.keys()).index("2025 fechado (jan–dez)")
        if "2025 fechado (jan–dez)" in rotulo_para_id
        else 0,
        key="recorte_dep",
    )
    id_recorte = rotulo_para_id[escolha]
    base = estados[estados["id_recorte"] == id_recorte].copy()
    parcial = bool(base["parcial"].iloc[0])

    if parcial:
        st.warning(
            "Este recorte é PARCIAL. A receita vai até o 5º bimestre (janeiro a outubro) "
            "e a dívida até o 2º quadrimestre (agosto). Não leia estes números como ano fechado."
        )

    informados = base[base["dependencia_transferencias_pct"].notna()].copy()
    if informados.empty:
        st.info("Nenhum estado tem dependência calculável neste recorte.")
    else:
        mediana = informados["dependencia_transferencias_pct"].median()
        acima_metade = int((informados["dependencia_transferencias_pct"] > 50).sum())
        mais_dep = informados.sort_values("dependencia_transferencias_pct", ascending=False).iloc[0]
        menos_dep = informados.sort_values("dependencia_transferencias_pct", ascending=True).iloc[0]

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Estados com dado", f"{len(informados)} de {len(base)}")
        c2.metric("Mediana da dependência", pct(mediana))
        c3.metric("Estados acima de 50%", str(acima_metade))
        c4.metric(
            "Maior dependência",
            f"{mais_dep['uf']} · {pct(mais_dep['dependencia_transferencias_pct'])}",
        )

        st.markdown(
            f"**{mais_dep['nome']}** é o estado em que a maior fatia da receita corrente "
            f"veio de transferências correntes: **{pct(mais_dep['dependencia_transferencias_pct'])}**. "
            f"No outro extremo, **{menos_dep['nome']}** ficou em "
            f"**{pct(menos_dep['dependencia_transferencias_pct'])}**. "
            "Transferência alta descreve o desenho federativo daquele ente. "
            "Sozinha, ela não prova má gestão."
        )

        grafico = informados.sort_values("dependencia_transferencias_pct", ascending=True)
        fig = px.bar(
            grafico,
            x="dependencia_transferencias_pct",
            y="uf",
            orientation="h",
            color="dependencia_transferencias_pct",
            color_continuous_scale="YlOrRd",
            labels={
                "dependencia_transferencias_pct": "Transferências correntes / receita corrente (%)",
                "uf": "UF",
            },
            hover_data={
                "nome": True,
                "autonomia_pct": ":.1f",
                "dependencia_uniao_pct": ":.1f",
                "dependencia_transferencias_pct": ":.1f",
            },
        )
        fig.update_layout(height=720, coloraxis_showscale=False, margin=dict(l=10, r=10, t=30, b=10))
        fig.add_vline(x=50, line_dash="dot", line_color="#444")
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Receita corrente própria e transferências")
        st.caption(
            "Receita corrente própria = receita corrente − transferências correntes. "
            "Transferências de capital e operações de crédito ficam fora desta conta."
        )
        composicao = informados.sort_values("dependencia_transferencias_pct", ascending=False)
        fig2 = go.Figure()
        fig2.add_bar(
            name="Receita corrente própria",
            y=composicao["uf"],
            x=composicao["receita_corrente_propria"],
            orientation="h",
            marker_color="#1f4e79",
        )
        fig2.add_bar(
            name="Transferências correntes",
            y=composicao["uf"],
            x=composicao["transferencias_correntes"],
            orientation="h",
            marker_color="#c47b2b",
        )
        fig2.update_layout(
            barmode="stack",
            height=720,
            xaxis_title="R$ realizados",
            yaxis_title="",
            legend_title="",
            margin=dict(l=10, r=10, t=30, b=10),
        )
        st.plotly_chart(fig2, use_container_width=True)

        tabela = informados.sort_values("dependencia_transferencias_pct", ascending=False)[
            [
                "uf",
                "nome",
                "receita_corrente",
                "receita_corrente_propria",
                "transferencias_correntes",
                "dependencia_transferencias_pct",
                "autonomia_pct",
                "dependencia_uniao_pct",
                "transferencias_capital",
            ]
        ].copy()
        for coluna in [
            "receita_corrente",
            "receita_corrente_propria",
            "transferencias_correntes",
            "transferencias_capital",
        ]:
            tabela[coluna] = tabela[coluna].map(reais)
        for coluna in [
            "dependencia_transferencias_pct",
            "autonomia_pct",
            "dependencia_uniao_pct",
        ]:
            tabela[coluna] = tabela[coluna].map(pct)
        st.dataframe(tabela, use_container_width=True, hide_index=True)

        faltantes = base[base["dependencia_transferencias_pct"].isna()]
        if not faltantes.empty:
            st.info(
                "Sem dependência calculável: "
                + ", ".join(faltantes["uf"].tolist())
                + ". O valor ficou como não informado."
            )

with aba_rank:
    escolha_rank = st.selectbox(
        "Recorte",
        options=list(rotulo_para_id.keys()),
        key="recorte_rank",
    )
    id_rank = rotulo_para_id[escolha_rank]
    rankings = dados["rankings"]
    rankings = rankings[rankings["id_recorte"] == id_rank]

    tipo = st.radio(
        "Ranking",
        options=[
            "autonomia",
            "dependencia_transferencias",
            "divida_dcl_rcl",
            "divida_dcl_absoluta",
        ],
        format_func=lambda x: {
            "autonomia": "Maior autonomia (receita corrente própria / receita corrente)",
            "dependencia_transferencias": "Maior dependência de transferências correntes",
            "divida_dcl_rcl": "Maior DCL / RCL ajustada",
            "divida_dcl_absoluta": "Maior DCL em reais",
        }[x],
        horizontal=False,
    )
    visao = rankings[rankings["ranking"] == tipo].sort_values("posicao")
    st.dataframe(
        visao[
            [
                "posicao",
                "uf",
                "nome",
                "autonomia_pct",
                "dependencia_transferencias_pct",
                "dcl",
                "dcl_rcl_pct",
                "status_endividamento",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("Variação entre recortes comparáveis")
    st.caption(
        "Ano fechado só é comparado com ano fechado. "
        "2026 parcial só é comparado com o mesmo pedaço de 2024 e 2025."
    )
    variacao = dados["variacao"]
    comparacoes = list(variacao["comparacao"].drop_duplicates())
    escolha_var = st.selectbox("Comparação", comparacoes)
    var = variacao[variacao["comparacao"] == escolha_var].copy()
    var = var.sort_values("delta_dependencia_transferencias_pct", ascending=False)
    st.dataframe(
        var[
            [
                "uf",
                "nome",
                "dependencia_transferencias_pct_base",
                "dependencia_transferencias_pct_atual",
                "delta_dependencia_transferencias_pct",
                "delta_autonomia_pct",
                "delta_dcl_rcl_pct",
                "delta_dcl",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

with aba_divida:
    escolha_div = st.selectbox(
        "Recorte",
        options=list(rotulo_para_id.keys()),
        index=list(rotulo_para_id.keys()).index("2025 fechado (jan–dez)")
        if "2025 fechado (jan–dez)" in rotulo_para_id
        else 0,
        key="recorte_div",
    )
    id_div = rotulo_para_id[escolha_div]
    base = estados[estados["id_recorte"] == id_div].copy()
    if bool(base["parcial"].iloc[0]):
        st.warning(
            "Dívida parcial: RGF do 2º quadrimestre, posição até agosto. "
            "Não é o fechamento do ano."
        )

    com_divida = base[base["dcl_rcl_pct"].notna()].sort_values("dcl_rcl_pct", ascending=True)
    st.markdown(
        "Limites dos estados e do DF: **alerta em 180%** e **máximo em 200%** "
        "da receita corrente líquida ajustada. Cada estado é lido contra esses limites. "
        "Não há índice único de sustentabilidade."
    )

    if not com_divida.empty:
        cores = com_divida["status_endividamento"].map(
            {
                "dentro do limite de alerta": "#2e7d4f",
                "acima do limite de alerta": "#c47b2b",
                "acima do limite máximo": "#a33b32",
                "não informado": "#888888",
            }
        )
        fig = go.Figure()
        fig.add_bar(
            x=com_divida["dcl_rcl_pct"],
            y=com_divida["uf"],
            orientation="h",
            marker_color=cores,
            name="DCL / RCL ajustada",
        )
        fig.add_vline(x=180, line_dash="dash", line_color="#c47b2b", annotation_text="alerta 180%")
        fig.add_vline(x=200, line_dash="dash", line_color="#a33b32", annotation_text="máximo 200%")
        fig.update_layout(height=720, xaxis_title="% da RCL ajustada", margin=dict(l=10, r=10, t=30, b=10))
        st.plotly_chart(fig, use_container_width=True)

    tabela = base.sort_values("dcl_rcl_pct", ascending=False)[
        [
            "uf",
            "nome",
            "dcl",
            "rcl_ajustada",
            "dcl_rcl_pct",
            "status_endividamento",
            "resultado_primario_com_rpps",
            "operacoes_credito",
            "status_rgf_anexo_02",
        ]
    ].copy()
    for coluna in ["dcl", "rcl_ajustada", "resultado_primario_com_rpps", "operacoes_credito"]:
        tabela[coluna] = tabela[coluna].map(reais)
    tabela["dcl_rcl_pct"] = tabela["dcl_rcl_pct"].map(pct)
    st.dataframe(tabela, use_container_width=True, hide_index=True)
    st.caption(
        "Operação de crédito é financiamento e não entra na receita corrente própria. "
        "Quando a linha não foi publicada, o painel mostra não informado."
    )

with aba_mun:
    cobertura = dados["cobertura_municipios"]
    st.subheader("Cobertura antes do ranking")
    cobertura_mostra = cobertura.rename(
        columns={
            "id_recorte": "recorte",
            "rotulo_periodo": "período",
            "parcial": "parcial",
            "municipios_na_lista_siconfi": "municípios na lista",
            "rgf_publicado": "publicaram o RGF",
            "rgf_quadrimestral": "quadrimestral",
            "rgf_semestral": "semestral",
            "com_dcl": "com DCL",
            "com_dcl_rcl": "com DCL e RCL",
            "cobertura_publicacao_pct": "cobertura da publicação (%)",
            "cobertura_ranking_absoluto_pct": "cobertura do ranking absoluto (%)",
            "cobertura_ranking_relativo_pct": "cobertura do ranking relativo (%)",
            "acima_limite_maximo": "acima do máximo",
            "acima_limite_alerta": "acima do alerta",
        }
    )
    st.dataframe(cobertura_mostra, use_container_width=True, hide_index=True)
    st.warning(
        "O top 10 municipal vale só para os municípios que publicaram o RGF Anexo 02 "
        "com DCL e, no ranking relativo, com RCL ajustada. "
        "Quem não publicou não foi tratado como dívida zero. "
        "Há relatório quadrimestral e semestral; os dois entram, cada um no seu período de fechamento."
    )

    recorte_mun = st.radio(
        "Recorte municipal",
        options=list(cobertura["id_recorte"]),
        format_func=lambda x: cobertura.loc[cobertura["id_recorte"] == x, "rotulo_periodo"].iloc[0],
        horizontal=True,
    )
    linha_cob = cobertura[cobertura["id_recorte"] == recorte_mun].iloc[0]
    if bool(linha_cob["parcial"]):
        st.warning(
            "2026 é parcial. O quadrimestral vai até agosto e o semestral até junho. "
            "Os dois não cobrem o mesmo número de meses."
        )

    c1, c2, c3 = st.columns(3)
    c1.metric("Municípios na lista do SICONFI", numero(linha_cob["municipios_na_lista_siconfi"]))
    c2.metric("Publicaram o RGF Anexo 02", numero(linha_cob["rgf_publicado"]))
    c3.metric("Cobertura da publicação", pct(linha_cob["cobertura_publicacao_pct"]))

    top_abs = dados["top_dcl"]
    top_abs = top_abs[top_abs["id_recorte"] == recorte_mun]
    top_pct = dados["top_pct"]
    top_pct = top_pct[top_pct["id_recorte"] == recorte_mun]

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**Top 10 por DCL absoluta**")
        mostra = top_abs[
            ["posicao", "municipio", "uf", "periodicidade", "dcl", "dcl_rcl_pct", "status_endividamento"]
        ].copy()
        mostra["dcl"] = mostra["dcl"].map(reais)
        mostra["dcl_rcl_pct"] = mostra["dcl_rcl_pct"].map(pct)
        mostra = mostra.rename(
            columns={
                "posicao": "posição",
                "municipio": "município",
                "periodicidade": "periodicidade",
                "dcl": "DCL",
                "dcl_rcl_pct": "DCL / RCL",
                "status_endividamento": "situação",
            }
        )
        st.dataframe(mostra, use_container_width=True, hide_index=True)
    with col_b:
        st.markdown("**Top 10 por DCL / RCL ajustada**")
        mostra = top_pct[
            ["posicao", "municipio", "uf", "periodicidade", "dcl", "dcl_rcl_pct", "status_endividamento"]
        ].copy()
        mostra["dcl"] = mostra["dcl"].map(reais)
        mostra["dcl_rcl_pct"] = mostra["dcl_rcl_pct"].map(pct)
        mostra = mostra.rename(
            columns={
                "posicao": "posição",
                "municipio": "município",
                "dcl": "DCL",
                "dcl_rcl_pct": "DCL / RCL",
                "status_endividamento": "situação",
            }
        )
        st.dataframe(mostra, use_container_width=True, hide_index=True)

    st.caption(
        "Limites municipais: alerta em 108% e máximo em 120% da RCL ajustada. "
        "Um município pode liderar a dívida em reais sem liderar o percentual, e o contrário também ocorre."
    )

with aba_sul:
    st.subheader("Separar o Sul do restante do Brasil funcionaria economicamente?")
    st.caption(
        "Sul = Paraná, Santa Catarina e Rio Grande do Sul. "
        "Restante = as outras 24 unidades da federação, inclusive o Distrito Federal."
    )

    ufs_balanco = dados["balanco_ufs"]
    blocos = dados["balanco_blocos"]
    participacao = dados["balanco_participacao"]

    recortes_balanco = (
        ufs_balanco[["id_recorte", "rotulo_periodo", "parcial", "ano"]]
        .drop_duplicates()
        .sort_values(["ano", "parcial"], ascending=[False, True])
    )
    rotulo_balanco = dict(zip(recortes_balanco["rotulo_periodo"], recortes_balanco["id_recorte"]))
    escolha_sul = st.selectbox(
        "Recorte do saldo federal",
        options=list(rotulo_balanco.keys()),
        index=list(rotulo_balanco.keys()).index("2025 fechado (jan–dez)")
        if "2025 fechado (jan–dez)" in rotulo_balanco
        else 0,
        key="recorte_sul",
    )
    id_sul = rotulo_balanco[escolha_sul]
    base_sul = ufs_balanco[ufs_balanco["id_recorte"] == id_sul].copy()
    blocos_sul = blocos[blocos["id_recorte"] == id_sul].copy()
    part_sul = participacao[participacao["id_recorte"] == id_sul].iloc[0]
    parcial_sul = bool(base_sul["parcial"].iloc[0])

    if parcial_sul:
        st.warning(
            "Este recorte é PARCIAL: janeiro a outubro. "
            "Ele só deve ser comparado com o mesmo pedaço de outro ano."
        )

    st.markdown(
        """
O saldo abaixo é um **retrato estático**. Ele compara a arrecadação federal registrada
em cada estado com os fluxos federais que foi possível atribuir a esse estado.
Saldo positivo significa que a arrecadação registrada superou esses fluxos.
Saldo negativo significa o contrário. Isso **não** responde sozinho se uma separação
funcionaria: o cálculo não reparte dívida, não cria moeda, não mede custo de transição
e não simula perda de comércio.
        """
    )

    sul = blocos_sul[blocos_sul["bloco"] == "Sul"].iloc[0]
    resto = blocos_sul[blocos_sul["bloco"] == "Restante do Brasil"].iloc[0]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Saldo do Sul", reais_bi(sul["saldo_fiscal_parcial"]))
    c2.metric("Saldo do restante", reais_bi(resto["saldo_fiscal_parcial"]))
    c3.metric("Saldo do Sul por habitante", reais(sul["saldo_per_capita"]))
    c4.metric(
        "Saldo do Sul / PIB 2024",
        pct(sul["saldo_pct_pib"]) if pd.notna(sul["saldo_pct_pib"]) else "não informado",
    )

    if pd.isna(sul["saldo_fiscal_parcial"]) or pd.isna(resto["saldo_fiscal_parcial"]):
        st.info(
            "O saldo deste recorte ficou não informado porque algum componente não foi publicado. "
            "Em 2026, o Anuário Estatístico da Previdência Social ainda não traz benefícios do INSS por UF. "
            "Sem esse valor, o saldo não é calculado."
        )
    else:
        lado_sul = "positivo" if sul["saldo_fiscal_parcial"] > 0 else "negativo"
        lado_resto = "positivo" if resto["saldo_fiscal_parcial"] > 0 else "negativo"
        st.markdown(
            f"No recorte **{escolha_sul}**, o Sul teve saldo **{lado_sul}** de "
            f"**{reais(sul['saldo_fiscal_parcial'])}** "
            f"({reais(sul['saldo_per_capita'])} por habitante). "
            f"O restante do Brasil teve saldo **{lado_resto}** de "
            f"**{reais(resto['saldo_fiscal_parcial'])}** "
            f"({reais(resto['saldo_per_capita'])} por habitante). "
            "Os dois saldos podem ser positivos ao mesmo tempo, porque parte do gasto federal "
            "não foi atribuída a nenhuma UF. O sinal do saldo, sozinho, não diz se a separação funcionaria."
        )
        if sul["saldo_per_capita"] < resto["saldo_per_capita"]:
            st.markdown(
                "Neste recorte, o saldo por habitante do Sul ficou abaixo do saldo por habitante do restante. "
                "A conta estática não sustenta a ideia de que o Sul banca o restante do país."
            )
        else:
            st.markdown(
                "Neste recorte, o saldo por habitante do Sul ficou acima do saldo por habitante do restante. "
                "Isso descreve só este retrato fiscal. Não demonstra que a separação funcionaria."
            )
        if pd.notna(part_sul["participacao_sul_arrecadacao_federal_pct"]):
            st.markdown(
                f"O Sul concentrou **{pct(part_sul['participacao_sul_arrecadacao_federal_pct'])}** "
                f"da arrecadação federal e **{pct(part_sul['participacao_sul_populacao_pct'])}** "
                f"da população. "
                f"A participação do Sul nos fluxos federais alocados foi "
                f"**{pct(part_sul['participacao_sul_fluxos_federais_alocados_pct'])}**."
            )

    st.subheader("Saldo parcial por estado")
    st.caption(
        "Saldo = arrecadação federal da Receita Federal − "
        "(transferências obrigatórias do Tesouro + FUNDEB de origem da União + "
        "Bolsa Família + benefícios do INSS). "
        "Royalties aparecem à parte e não entram neste saldo."
    )
    com_saldo = base_sul[base_sul["saldo_fiscal_parcial"].notna()].sort_values(
        "saldo_fiscal_parcial", ascending=True
    )
    if not com_saldo.empty:
        cores = com_saldo["bloco"].map({"Sul": "#1f4e79", "Restante do Brasil": "#8aa0b8"})
        fig = go.Figure()
        fig.add_bar(
            x=com_saldo["saldo_fiscal_parcial"] / 1_000_000_000,
            y=com_saldo["uf"],
            orientation="h",
            marker_color=cores,
        )
        fig.update_layout(
            height=720,
            xaxis_title="Saldo fiscal parcial (R$ bilhões)",
            margin=dict(l=10, r=10, t=30, b=10),
        )
        fig.add_vline(x=0, line_color="#444")
        st.plotly_chart(fig, use_container_width=True)

    tabela = base_sul.sort_values(["bloco", "saldo_fiscal_parcial"], ascending=[True, False])[
        [
            "uf",
            "nome",
            "bloco",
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
            "saldo_per_capita",
            "saldo_pct_pib",
        ]
    ].copy()
    for coluna in [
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
        "saldo_per_capita",
    ]:
        tabela[coluna] = tabela[coluna].map(reais)
    tabela["saldo_pct_pib"] = tabela["saldo_pct_pib"].map(pct)
    tabela = tabela.rename(
        columns={
            "nome": "estado",
            "bloco": "bloco",
            "arrecadacao_federal": "arrecadação federal",
            "transferencias_obrigatorias": "transferências obrigatórias",
            "fundeb_uniao": "FUNDEB da União",
            "bolsa_familia": "Bolsa Família",
            "beneficios_inss": "benefícios INSS",
            "royalties": "royalties",
            "fluxos_federais_alocados": "fluxos alocados",
            "saldo_fiscal_parcial": "saldo parcial",
            "saldo_per_capita": "saldo por habitante",
            "saldo_pct_pib": "saldo / PIB 2024",
        }
    )
    st.dataframe(tabela, use_container_width=True, hide_index=True)

    st.subheader("Contexto econômico")
    st.caption(
        "PIB por UF: Contas Regionais do IBGE, último ano publicado = 2024. "
        "Por isso o saldo de 2025 e de 2026 não é dividido pelo PIB de 2024. "
        "População: estimativa IBGE do próprio ano. "
        "Exportação e importação: Comex Stat, valor FOB em dólares."
    )
    def _usd(valor) -> str:
        if pd.isna(valor):
            return "não informado"
        return f"US$ {valor:,.0f}".replace(",", "X").replace(".", ",").replace("X", ".")

    contexto_bloco = blocos_sul[
        [
            "bloco",
            "populacao",
            "pib",
            "pib_per_capita",
            "exportacoes_fob_usd",
            "importacoes_fob_usd",
            "arrecadacao_federal",
        ]
    ].copy()
    contexto_bloco["populacao"] = contexto_bloco["populacao"].map(numero)
    for coluna in ["pib", "pib_per_capita", "arrecadacao_federal"]:
        contexto_bloco[coluna] = contexto_bloco[coluna].map(reais)
    for coluna in ["exportacoes_fob_usd", "importacoes_fob_usd"]:
        contexto_bloco[coluna] = contexto_bloco[coluna].map(_usd)
    st.dataframe(
        contexto_bloco.rename(
            columns={
                "populacao": "população",
                "pib_per_capita": "PIB por habitante",
                "exportacoes_fob_usd": "exportações",
                "importacoes_fob_usd": "importações",
                "arrecadacao_federal": "arrecadação federal",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )

    contexto = base_sul[
        [
            "uf",
            "bloco",
            "populacao",
            "pib",
            "pib_per_capita",
            "arrecadacao_per_capita",
            "exportacoes_fob_usd",
            "importacoes_fob_usd",
        ]
    ].sort_values(["bloco", "uf"]).copy()
    contexto["populacao"] = contexto["populacao"].map(numero)
    for coluna in ["pib", "pib_per_capita", "arrecadacao_per_capita"]:
        contexto[coluna] = contexto[coluna].map(reais)
    for coluna in ["exportacoes_fob_usd", "importacoes_fob_usd"]:
        contexto[coluna] = contexto[coluna].map(_usd)
    st.dataframe(
        contexto.rename(
            columns={
                "populacao": "população",
                "pib_per_capita": "PIB por habitante",
                "arrecadacao_per_capita": "arrecadação por habitante",
                "exportacoes_fob_usd": "exportações",
                "importacoes_fob_usd": "importações",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("Como ler este resultado")
    st.markdown(
        """
- A arrecadação da Receita Federal costuma ser registrada onde a empresa tem sede ou domicílio fiscal. Um imposto gerado no Sul pode aparecer em São Paulo, e o contrário também acontece.
- Parte do gasto federal não tem UF: defesa, dívida, órgãos centrais e várias despesas nacionais. O saldo daqui não é o resultado fiscal completo da União.
- As transferências obrigatórias do Tesouro já vêm líquidas da retenção do FUNDEB. Por isso o FUNDEB de origem da União entra à parte. A fatia do FUNDEB que veio de ICMS, IPVA e ITCMD fica de fora, porque é dinheiro estadual.
- Os benefícios do INSS vêm da tabela B.17 do AEPS, em valor líquido, e já incluem benefícios assistenciais. O BPC não é somado de novo.
- A folha de pagamento federal por UF não entrou: o Painel Estatístico de Pessoal é interativo e a API do Portal da Transparência exige chave. Não havia tabela oficial compacta para baixar.
- Royalties da ANP estão no painel, mas fora do saldo. Os arquivos de 2024 e 2025 não trazem o Distrito Federal, e 2026 ainda não foi publicado. A participação especial também ficou de fora: o arquivo aberto de estados não cobre 2025.
- PIB de 2025 e 2026 por UF ainda não foi publicado pelo IBGE.
- Este é um ponto de partida estático. Ele não modela ruptura de comércio, câmbio, divisão da dívida nem custo de transição.
        """
    )

with aba_metodo:
    st.markdown(
        """
### O que este painel mede

O painel mostra, para cada estado, quanto da **receita corrente realizada** veio de
**transferências correntes**. A conta é:

**dependência = transferências correntes ÷ receita corrente**

**autonomia = (receita corrente − transferências correntes) ÷ receita corrente**

Os dois números descrevem a mesma relação por lados opostos. Eles não são uma nota de governo.

### O que transferência não significa

Transferências fazem parte do sistema federativo brasileiro. Fundo de Participação,
FUNDEB, SUS e outras repartições existem porque a arrecadação e a despesa não nascem
no mesmo lugar. Dependência alta, sozinha, **não prova má gestão**.

O Bolsa Família é um benefício **federal**, pago pela União às famílias. Ele não é
despesa do governo estadual e não entra como transferência corrente do estado neste painel.

Não é possível, com estes anexos, dizer de qual estado saiu o imposto que financiou
a transferência recebida por outro.

### Regras de leitura

- Só entram valores **realizados**. Previsão inicial e previsão atualizada ficam de fora.
- Receita corrente própria = receita corrente − transferências correntes.
- Transferências de capital aparecem em coluna separada.
- Operações de crédito são financiamento e ficam separadas. Se a linha não foi publicada, o campo fica **não informado**, nunca zero.
- O resultado primário usado é o **acima da linha, com RPPS**. A linha sem RPPS não é somada a ele.
- Contas hierárquicas não são somadas com suas filhas.
- 2024 e 2025 fechados usam RREO do 6º bimestre e RGF do 3º quadrimestre.
- 2026 é parcial: RREO até o 5º bimestre e RGF até o 2º quadrimestre. O mesmo pedaço de 2024 e 2025 foi coletado para a comparação.
- Estado ou município sem publicação fica marcado como ausente.

### Limites de dívida

- Estados e DF: alerta em 180% e máximo em 200% da RCL ajustada.
- Municípios: alerta em 108% e máximo em 120% da RCL ajustada.

Os indicadores permanecem separados: autonomia, dependência, dívida em reais e dívida sobre a RCL.

### Fonte

API de dados abertos do SICONFI, Tesouro Nacional:
`https://apidatalake.tesouro.gov.br/ords/siconfi/tt/`
endpoints `entes`, `rreo` e `rgf`.

### Saldo Sul versus restante do Brasil

A aba do Sul usa outras fontes oficiais, todas realizadas:

- Receita Federal: arrecadação por UF.
- Tesouro Transparente: transferências obrigatórias, já líquidas da retenção do FUNDEB.
- Tesouro Transparente: FUNDEB de origem da União, distribuído a estados e municípios.
- Ministério do Desenvolvimento: Bolsa Família por município, somado por UF.
- AEPS / Ministério da Previdência: benefícios emitidos por UF em 2024 e 2025.
- ANP: royalties, mostrados fora do saldo.
- IBGE: PIB regional de 2024 e população estimada.
- Comex Stat / MDIC: exportações e importações.

O saldo é arrecadação menos esses fluxos alocados. Ele não prova que separar o Sul funcionaria.
        """
    )
    st.subheader("Cobertura estadual")
    st.dataframe(dados["cobertura_estados"], use_container_width=True, hide_index=True)
