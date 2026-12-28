"""
Gera o texto de achados a partir das tabelas ouro e prata.

O quê: escreve docs/ACHADOS.md com os números já calculados.
Como: lê os CSV e formata os destaques. Não estima nada.
Por quê: o post e a entrevista precisam dos mesmos números que o painel mostra.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.config import PASTA_OURO, PASTA_PRATA, RAIZ
from src.io_tabelas import ler_csv


def _pct(valor) -> str:
    if pd.isna(valor):
        return "não informado"
    return f"{valor:.1f}%".replace(".", ",")


def _reais_bi(valor) -> str:
    if pd.isna(valor):
        return "não informado"
    texto = f"{valor / 1_000_000_000:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto} bilhões"


def _linha_estado(df: pd.DataFrame, uf: str) -> pd.Series:
    return df[df["uf"] == uf].iloc[0]


def _bloco(blocos: pd.DataFrame, id_recorte: str, nome: str) -> pd.Series:
    return blocos[(blocos["id_recorte"] == id_recorte) & (blocos["bloco"] == nome)].iloc[0]


def _texto_saldo_sul() -> str:
    caminho = PASTA_OURO / "balanco_blocos.csv"
    if not caminho.exists():
        return ""
    blocos = ler_csv(caminho)
    participacao = ler_csv(PASTA_OURO / "balanco_participacao_sul.csv")
    ufs = ler_csv(PASTA_OURO / "balanco_ufs.csv")

    sul_2024 = _bloco(blocos, "fechado_2024", "Sul")
    resto_2024 = _bloco(blocos, "fechado_2024", "Restante do Brasil")
    sul_2025 = _bloco(blocos, "fechado_2025", "Sul")
    resto_2025 = _bloco(blocos, "fechado_2025", "Restante do Brasil")
    part_2025 = participacao[participacao["id_recorte"] == "fechado_2025"].iloc[0]
    sul_2026 = _bloco(blocos, "parcial_2026", "Sul")

    ufs_2025 = ufs[ufs["id_recorte"] == "fechado_2025"]
    sul_ufs = ufs_2025[ufs_2025["uf"].isin(["PR", "SC", "RS"])].sort_values("saldo_fiscal_parcial", ascending=False)

    linhas_ufs = []
    for _, linha in sul_ufs.iterrows():
        linhas_ufs.append(
            f"- {linha['uf']}: saldo {_reais_bi(linha['saldo_fiscal_parcial'])}, "
            f"{_reais_mil(linha['saldo_per_capita'])} por habitante"
        )

    saldo_2026 = (
        "não informado, porque o AEPS 2026 com benefícios do INSS por UF não estava publicado"
        if pd.isna(sul_2026["saldo_fiscal_parcial"])
        else _reais_bi(sul_2026["saldo_fiscal_parcial"])
    )

    return f"""
## Sul versus restante do Brasil

A pergunta é se separar Paraná, Santa Catarina e Rio Grande do Sul funcionaria economicamente.
A conta abaixo é um retrato estático de 2024 e 2025. Ela não modela comércio, câmbio, dívida nem transição.

Saldo parcial = arrecadação federal registrada na UF
− transferências obrigatórias
− FUNDEB de origem da União
− Bolsa Família
− benefícios do INSS.

### 2025 fechado

Saldo do Sul: **{_reais_bi(sul_2025['saldo_fiscal_parcial'])}** ({_reais_mil(sul_2025['saldo_per_capita'])} por habitante).
Saldo do restante: **{_reais_bi(resto_2025['saldo_fiscal_parcial'])}** ({_reais_mil(resto_2025['saldo_per_capita'])} por habitante).

Participação do Sul na arrecadação federal: {_pct(part_2025['participacao_sul_arrecadacao_federal_pct'])}.
Participação do Sul na população: {_pct(part_2025['participacao_sul_populacao_pct'])}.
Participação do Sul nos fluxos federais alocados: {_pct(part_2025['participacao_sul_fluxos_federais_alocados_pct'])}.

Por estado do Sul em 2025:
{chr(10).join(linhas_ufs)}

### 2024 fechado

Saldo do Sul: **{_reais_bi(sul_2024['saldo_fiscal_parcial'])}** ({_pct(sul_2024['saldo_pct_pib'])} do PIB de 2024).
Saldo do restante: **{_reais_bi(resto_2024['saldo_fiscal_parcial'])}** ({_pct(resto_2024['saldo_pct_pib'])} do PIB de 2024).
PIB por habitante do Sul em 2024: {_reais_mil(sul_2024['pib_per_capita'])}.
PIB por habitante do restante em 2024: {_reais_mil(resto_2024['pib_per_capita'])}.

### 2026 parcial

Saldo do Sul em janeiro–outubro de 2026: {saldo_2026}.
Arrecadação federal do Sul no mesmo pedaço: {_reais_bi(sul_2026['arrecadacao_federal'])}.

### Resposta curta, com o limite da conta

No retrato estático de 2025, o Sul teve saldo parcial positivo de {_reais_bi(sul_2025['saldo_fiscal_parcial'])}.
O restante do Brasil também teve saldo positivo, de {_reais_bi(resto_2025['saldo_fiscal_parcial'])}.
Por habitante, o saldo do Sul foi {_reais_mil(sul_2025['saldo_per_capita'])} e o do restante foi {_reais_mil(resto_2025['saldo_per_capita'])}.
O Sul ficou com {_pct(part_2025['participacao_sul_arrecadacao_federal_pct'])} da arrecadação federal e {_pct(part_2025['participacao_sul_populacao_pct'])} da população.

Esses números não mostram o Sul como a região que banca o restante.
Os dois blocos ficam positivos porque parte do gasto federal não foi atribuída a nenhuma UF.
Dentro do Sul, o saldo de 2025 se concentra em Santa Catarina. Rio Grande do Sul fica bem mais perto do equilíbrio.

Em 2024, o PIB por habitante do Sul foi maior que o do restante.
Mesmo assim, o saldo parcial do Sul foi {_pct(sul_2024['saldo_pct_pib'])} do PIB, abaixo dos {_pct(resto_2024['saldo_pct_pib'])} do restante.

A conta não demonstra que separar o Sul funcionaria economicamente.
Ela não reparte dívida, não cria regra de comércio, não trata câmbio e não mede custo de transição.
A arrecadação pode estar na sede da empresa. Royalties ficaram fora do saldo porque o arquivo da ANP não informa o DF.
Folha federal por estado não entrou. PIB de 2025 e 2026 por UF ainda não foi publicado.
"""


def _reais_mil(valor) -> str:
    if pd.isna(valor):
        return "não informado"
    return f"R$ {valor:,.0f}".replace(",", "X").replace(".", ",").replace("X", ".")


def gerar_achados() -> Path:
    estados = ler_csv(PASTA_PRATA / "estados_fiscal_silver.csv")
    cobertura_mun = ler_csv(PASTA_OURO / "cobertura_municipios.csv")
    top_dcl = ler_csv(PASTA_OURO / "top10_municipios_dcl.csv")
    top_pct = ler_csv(PASTA_OURO / "top10_municipios_dcl_rcl.csv")
    variacao = ler_csv(PASTA_OURO / "variacao_estados.csv")

    fechado = estados[estados["id_recorte"] == "fechado_2025"].copy()
    fechado_2024 = estados[estados["id_recorte"] == "fechado_2024"].copy()
    parcial_2026 = estados[estados["id_recorte"] == "parcial_2026"].copy()
    parcial_2025 = estados[estados["id_recorte"] == "parcial_2025"].copy()

    dep = fechado.dropna(subset=["dependencia_transferencias_pct"]).sort_values(
        "dependencia_transferencias_pct", ascending=False
    )
    aut = fechado.dropna(subset=["autonomia_pct"]).sort_values("autonomia_pct", ascending=False)
    div = fechado.dropna(subset=["dcl_rcl_pct"]).sort_values("dcl_rcl_pct", ascending=False)
    dcl_abs = fechado.dropna(subset=["dcl"]).sort_values("dcl", ascending=False)

    acima_50 = dep[dep["dependencia_transferencias_pct"] > 50]
    acima_alerta = div[div["dcl_rcl_pct"] > 180]
    acima_max = div[div["dcl_rcl_pct"] > 200]

    var = variacao[variacao["comparacao"] == "2025 fechado menos 2024 fechado"].dropna(
        subset=["delta_dependencia_transferencias_pct"]
    )
    maior_alta = var.sort_values("delta_dependencia_transferencias_pct", ascending=False).iloc[0]
    maior_queda = var.sort_values("delta_dependencia_transferencias_pct", ascending=True).iloc[0]

    cob_2025 = cobertura_mun[cobertura_mun["id_recorte"] == "fechado_2025"].iloc[0]
    cob_2026 = cobertura_mun[cobertura_mun["id_recorte"] == "parcial_2026"].iloc[0]

    top_abs_2025 = top_dcl[top_dcl["id_recorte"] == "fechado_2025"].sort_values("posicao")
    top_pct_2025 = top_pct[top_pct["id_recorte"] == "fechado_2025"].sort_values("posicao")

    credito_ausente = fechado[fechado["operacoes_credito"].isna()]["uf"].tolist()

    def lista_top(df: pd.DataFrame, coluna: str, n: int = 5) -> str:
        partes = []
        for _, linha in df.head(n).iterrows():
            partes.append(f"{linha['uf']} ({_pct(linha[coluna])})")
        return ", ".join(partes)

    texto = f"""# Achados para post e entrevista

Números calculados a partir do SICONFI. Nada aqui foi estimado.
2025 fechado usa RREO do 6º bimestre e RGF do 3º quadrimestre.
2026 é parcial e aparece só no fim, comparado com o mesmo pedaço de 2025.

## Frase de abertura

Em 2025, a mediana da dependência de transferências correntes nos estados foi **{_pct(dep['dependencia_transferencias_pct'].median())}**.
**{len(acima_50)} dos {len(dep)}** estados com dado tiraram mais da metade da receita corrente de transferências correntes.

O mais dependente foi **{dep.iloc[0]['nome']} ({dep.iloc[0]['uf']})**, com **{_pct(dep.iloc[0]['dependencia_transferencias_pct'])}**.
O menos dependente foi **{dep.iloc[-1]['nome']} ({dep.iloc[-1]['uf']})**, com **{_pct(dep.iloc[-1]['dependencia_transferencias_pct'])}**.

## Autonomia em 2025

Maior autonomia: {lista_top(aut, 'autonomia_pct')}.

Receita corrente própria de {aut.iloc[0]['uf']}: {_reais_bi(aut.iloc[0]['receita_corrente_propria'])}.
Receita corrente própria de {dep.iloc[0]['uf']}: {_reais_bi(dep.iloc[0]['receita_corrente_propria'])}.

## Dependência em 2025

Maior dependência: {lista_top(dep, 'dependencia_transferencias_pct')}.

Estados acima de 50%: {", ".join(acima_50['uf'].tolist()) if len(acima_50) else "nenhum"}.

## Dívida estadual em 2025

Maior DCL em reais: **{dcl_abs.iloc[0]['uf']}**, {_reais_bi(dcl_abs.iloc[0]['dcl'])}.
Maior DCL / RCL ajustada: **{div.iloc[0]['uf']}**, {_pct(div.iloc[0]['dcl_rcl_pct'])}.

Estados acima do alerta de 180%: {", ".join(acima_alerta['uf'].tolist()) if len(acima_alerta) else "nenhum"}.
Estados acima do máximo de 200%: {", ".join(acima_max['uf'].tolist()) if len(acima_max) else "nenhum"}.

## Variação 2024–2025, anos fechados

Maior alta de dependência: **{maior_alta['uf']}**, {_pct(maior_alta['delta_dependencia_transferencias_pct']).replace('%', '')} ponto(s) percentual(is).
Maior queda de dependência: **{maior_queda['uf']}**, {_pct(maior_queda['delta_dependencia_transferencias_pct']).replace('%', '')} ponto(s) percentual(is).

Mediana da dependência em 2024: {_pct(fechado_2024['dependencia_transferencias_pct'].median())}.
Mediana da dependência em 2025: {_pct(fechado['dependencia_transferencias_pct'].median())}.

## Municípios

Em 2025, **{int(cob_2025['rgf_publicado'])} de {int(cob_2025['municipios_na_lista_siconfi'])}** municípios publicaram o RGF Anexo 02
({_pct(cob_2025['cobertura_publicacao_pct'])}).
Desses, {int(cob_2025['rgf_quadrimestral'])} foram quadrimestrais e {int(cob_2025['rgf_semestral'])} semestrais.
O ranking absoluto usa {int(cob_2025['com_dcl'])} municípios com DCL informada.
O ranking relativo usa {int(cob_2025['com_dcl_rcl'])} municípios com DCL e RCL ajustada.

Top 3 por DCL absoluta em 2025:
"""

    for _, linha in top_abs_2025.head(3).iterrows():
        texto += (
            f"- {linha['municipio']}/{linha['uf']}: {_reais_bi(linha['dcl'])} "
            f"({_pct(linha['dcl_rcl_pct'])} da RCL ajustada)\n"
        )

    texto += "\nTop 3 por DCL / RCL ajustada em 2025:\n"
    for _, linha in top_pct_2025.head(3).iterrows():
        texto += (
            f"- {linha['municipio']}/{linha['uf']}: {_pct(linha['dcl_rcl_pct'])} "
            f"({_reais_bi(linha['dcl'])})\n"
        )

    texto += f"""
Em 2026 parcial, a cobertura municipal foi **{int(cob_2026['rgf_publicado'])} de {int(cob_2026['municipios_na_lista_siconfi'])}**
({_pct(cob_2026['cobertura_publicacao_pct'])}).

## 2026 parcial, comparado com o mesmo pedaço de 2025

Mediana da dependência no 5º bimestre de 2025: {_pct(parcial_2025['dependencia_transferencias_pct'].median())}.
Mediana da dependência no 5º bimestre de 2026: {_pct(parcial_2026['dependencia_transferencias_pct'].median())}.
Estados com dependência calculável em 2026: {int(parcial_2026['dependencia_transferencias_pct'].notna().sum())} de 27.
Estados com DCL / RCL calculável em 2026: {int(parcial_2026['dcl_rcl_pct'].notna().sum())} de 27.

## Lacunas

Operações de crédito não informadas no RREO realizado de 2025: {", ".join(credito_ausente) if credito_ausente else "nenhuma UF"}.
Esses casos ficaram como não informado, não como zero.

## Cuidados para o post

- Transferência alta não prova má gestão. Ela faz parte do federalismo.
- Bolsa Família é federal e não entra como despesa do estado neste cálculo.
- Não há índice único juntando autonomia e dívida.
- O top 10 municipal não representa os municípios que não publicaram o relatório.
"""
    texto += _texto_saldo_sul()
    texto += """
## Cuidados do saldo do Sul

- Arrecadação federal costuma seguir a sede da empresa.
- O saldo não inclui gasto federal sem UF nem folha de pagamento federal por estado.
- Royalties aparecem no painel, mas fora do saldo, porque o arquivo da ANP não traz o DF.
- 2026 parcial não tem saldo enquanto o INSS por UF não for publicado.
- A conta não diz o que aconteceria com comércio, moeda, dívida ou custo de transição.
"""

    caminho = RAIZ / "docs" / "ACHADOS.md"
    caminho.write_text(texto, encoding="utf-8")
    return caminho


if __name__ == "__main__":
    print(gerar_achados())
