"""
Camada prata do saldo fiscal federal por UF.

O quê: junta arrecadação federal, fluxos federais alocáveis, PIB, população e comércio.
Como: cada fonte é lida do bronze e agregada por UF e mês. O saldo só é calculado
quando todos os componentes daquele recorte existem.
Por quê: um saldo com pedaço faltando pareceria mais completo do que a fonte permite.
"""

from __future__ import annotations

import csv
import json
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from html.parser import HTMLParser
from io import BytesIO

import pandas as pd
import xlrd

from src.bronze_federal import MESES_MI_SOCIAL, PASTA_FEDERAL, URLS_TESOURO
from src.config import PASTA_PRATA, UFS
from src.io_tabelas import salvar_csv

SUL = {"PR", "SC", "RS"}

# Colunas ativas em 2024-2026, conforme o dicionário da Receita Federal.
# COFINS, PIS e CSLL entram pelas partes. O total antigo ficou em branco depois de 2003.
# RECEITA PREVIDENCIÁRIA entra uma vez. As aberturas própria/demais não são somadas de novo.
COLUNAS_RFB_ATIVAS = [
    "IMPOSTO SOBRE IMPORTAÇÃO",
    "IMPOSTO SOBRE EXPORTAÇÃO",
    "IPI - FUMO",
    "IPI - BEBIDAS",
    "IPI - AUTOMÓVEIS",
    "IPI - VINCULADO À IMPORTACAO",
    "IPI - OUTROS",
    "IRPF",
    "IRPJ - ENTIDADES FINANCEIRAS",
    "IRPJ - DEMAIS EMPRESAS",
    "IRRF - RENDIMENTOS DO TRABALHO",
    "IRRF - RENDIMENTOS DO CAPITAL",
    "IRRF - REMESSAS P/ EXTERIOR",
    "IRRF - OUTROS RENDIMENTOS",
    "IMPOSTO S/ OPERAÇÕES FINANCEIRAS",
    "IMPOSTO TERRITORIAL RURAL",
    "COFINS - FINANCEIRAS",
    "COFINS - DEMAIS",
    "CONTRIBUIÇÃO PARA O PIS/PASEP - FINANCEIRAS",
    "CONTRIBUIÇÃO PARA O PIS/PASEP - DEMAIS",
    "CSLL - FINANCEIRAS",
    "CSLL - DEMAIS",
    "CIDE-COMBUSTÍVEIS",
    "CPSSS - Contrib. p/ o Plano de Segurid. Social Serv. Público",
    "OUTRAS RECEITAS ADMINISTRADAS",
    "RECEITA PREVIDENCIÁRIA",
    "ADMINISTRADAS POR OUTROS ÓRGÃOS",
]

MESES_NOME = {
    "janeiro": 1,
    "fevereiro": 2,
    "março": 3,
    "marco": 3,
    "abril": 4,
    "maio": 5,
    "junho": 6,
    "julho": 7,
    "agosto": 8,
    "setembro": 9,
    "outubro": 10,
    "novembro": 11,
    "dezembro": 12,
}

NOME_PARA_UF = {item["nome"]: item["uf"] for item in UFS}
UF_POR_CODIGO = {item["cod_ibge"]: item["uf"] for item in UFS}

# Nomes sem acento usados nos arquivos da ANP.
NOME_ANP_PARA_UF = {
    "rondonia": "RO",
    "acre": "AC",
    "amazonas": "AM",
    "roraima": "RR",
    "para": "PA",
    "amapa": "AP",
    "tocantins": "TO",
    "maranhao": "MA",
    "piaui": "PI",
    "ceara": "CE",
    "rio grande do norte": "RN",
    "paraiba": "PB",
    "pernambuco": "PE",
    "alagoas": "AL",
    "sergipe": "SE",
    "bahia": "BA",
    "minas gerais": "MG",
    "espirito santo": "ES",
    "rio de janeiro": "RJ",
    "sao paulo": "SP",
    "parana": "PR",
    "santa catarina": "SC",
    "rio grande do sul": "RS",
    "mato grosso do sul": "MS",
    "mato grosso": "MT",
    "goias": "GO",
    "distrito federal": "DF",
}

SIGLA_ANP_PARA_UF = {uf.lower(): uf for uf in UF_POR_CODIGO.values()}


def _numero_br(texto) -> float | None:
    if texto is None:
        return None
    limpo = str(texto).strip()
    if limpo == "" or limpo == "-":
        return None
    limpo = limpo.replace(".", "").replace(",", ".")
    return float(limpo)


def _numero_tesouro(texto) -> float | None:
    """
    No CSV do Tesouro, o traço aparece em mês já publicado quando não houve repasse.
    O metadado diz que descontinuidades seguem o cronograma do repasse ou a lei.
    Por isso o traço vira zero. Célula vazia continua ausente.
    """
    if texto is None:
        return None
    limpo = str(texto).strip()
    if limpo == "-":
        return 0.0
    return _numero_br(limpo)


def _ler_rfb() -> pd.DataFrame:
    caminho = PASTA_FEDERAL / "rfb_arrecadacao_por_uf.csv"
    linhas = []
    with caminho.open(encoding="latin-1", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";")
        for row in leitor:
            ano = int(row["Ano"])
            if ano not in (2024, 2025, 2026):
                continue
            mes = MESES_NOME[row["Mês"].strip().lower()]
            total = 0.0
            faltou = False
            for coluna in COLUNAS_RFB_ATIVAS:
                bruto = (row.get(coluna) or "").strip()
                if bruto == "":
                    faltou = True
                    break
                total += _numero_br(bruto)
            linhas.append(
                {
                    "ano": ano,
                    "mes": mes,
                    "uf": row["UF"].strip(),
                    "arrecadacao_federal": None if faltou else total,
                }
            )
    return pd.DataFrame(linhas)


def _ler_tesouro_arquivo(caminho, componente: str) -> pd.DataFrame:
    """Lê o CSV largo do Tesouro: uma linha por UF e uma coluna por mês."""
    with caminho.open(encoding="latin-1", newline="") as arquivo:
        linhas = list(csv.reader(arquivo, delimiter=";"))

    indice_cabecalho = None
    for i, linha in enumerate(linhas):
        if len(linha) >= 2 and linha[0].strip().upper() == "ESTADOS" and linha[1].strip().upper() == "UF":
            indice_cabecalho = i
            break
    if indice_cabecalho is None:
        raise RuntimeError(f"Cabeçalho não encontrado em {caminho}")

    cabecalho = linhas[indice_cabecalho]
    ufs = set(UF_POR_CODIGO.values())
    registros = []
    for linha in linhas[indice_cabecalho + 1 :]:
        if len(linha) < 3:
            continue
        uf = linha[1].strip()
        if uf not in ufs:
            continue
        for coluna, titulo in enumerate(cabecalho):
            if coluna < 2 or "/" not in titulo:
                continue
            nome_mes, ano_txt = titulo.split("/")
            mes = MESES_NOME.get(nome_mes.strip().lower())
            if mes is None:
                continue
            ano = int(ano_txt)
            if ano < 100:
                ano += 2000
            if ano not in (2024, 2025, 2026):
                continue
            valor = _numero_tesouro(linha[coluna] if coluna < len(linha) else "")
            registros.append(
                {
                    "ano": ano,
                    "mes": mes,
                    "uf": uf,
                    "componente": componente,
                    "valor": valor,
                }
            )
    return pd.DataFrame(registros)


def _ler_tesouro() -> pd.DataFrame:
    partes = []
    for nome in URLS_TESOURO:
        caminho = PASTA_FEDERAL / "tesouro" / f"{nome}.csv"
        partes.append(_ler_tesouro_arquivo(caminho, nome))
    bruto = pd.concat(partes, ignore_index=True)
    bruto = bruto.dropna(subset=["ano", "mes", "uf"])

    # Mês sem nenhum valor diferente de zero ainda não foi publicado.
    # Dezembro/26 veio assim na coleta: não tratar como repasse zero.
    publicado = (
        bruto.groupby(["ano", "mes"])["valor"]
        .apply(lambda s: bool((s.fillna(0) != 0).any()))
        .rename("mes_publicado")
        .reset_index()
    )
    bruto = bruto.merge(publicado, on=["ano", "mes"], how="left")
    bruto.loc[~bruto["mes_publicado"], "valor"] = pd.NA

    # Não usar pivot_table com soma: no pandas, grupo só com vazio vira zero.
    largo = (
        bruto.groupby(["ano", "mes", "uf", "componente"], as_index=False)["valor"]
        .sum(min_count=1)
        .pivot(index=["ano", "mes", "uf"], columns="componente", values="valor")
        .reset_index()
    )

    # Série sem coluna no ano não entra na soma daquele ano.
    # LC 87 e TCP terminam em 2018. FEX termina em 2025 e, em 2024-2025, só traz traço.
    componentes_por_ano = {
        int(ano): sorted(grupo["componente"].unique())
        for ano, grupo in bruto.groupby("ano")
    }
    totais = []
    for _, linha in largo.iterrows():
        componentes = componentes_por_ano.get(int(linha["ano"]), [])
        valores = [linha[c] if c in linha.index else pd.NA for c in componentes]
        if componentes and all(pd.notna(v) for v in valores):
            total = float(sum(valores))
        else:
            total = pd.NA
        totais.append(total)
    largo["transferencias_obrigatorias"] = totais
    return largo


def _ler_bolsa() -> pd.DataFrame:
    linhas = []
    for anomes in MESES_MI_SOCIAL:
        caminho = PASTA_FEDERAL / "misocial" / f"bolsa_familia_{anomes}.json"
        pacote = json.loads(caminho.read_text(encoding="utf-8"))
        docs = pacote.get("response", {}).get("docs", [])
        if len(docs) < 5500:
            # Cobertura incompleta: não somar como se o mês estivesse fechado.
            continue
        por_uf: dict[str, float] = {}
        faltou = False
        for doc in docs:
            codigo = str(doc.get("codigo_ibge", ""))
            if len(codigo) < 2:
                faltou = True
                break
            uf = UF_POR_CODIGO.get(int(codigo[:2]))
            if uf is None:
                continue
            valor = doc.get("valor_repassado_bolsa_familia_f")
            if valor is None:
                # Boa Esperança do Norte/MT veio sem o campo de repasse em parte dos meses.
                # Só aceitamos zero quando o próprio registro publica zero família e zero valor.
                familias = doc.get("qtd_total_fam_benef_pbf_ae_aer_todos_i")
                valor_publicado = doc.get("valor_total_fam_benef_pbf_ae_aer_todos_f")
                if familias == 0 and valor_publicado == 0:
                    valor = 0.0
                else:
                    faltou = True
                    break
            por_uf[uf] = por_uf.get(uf, 0.0) + float(valor)
        if faltou or len(por_uf) < 27:
            continue
        ano = int(anomes[:4])
        mes = int(anomes[4:])
        for uf, valor in por_uf.items():
            linhas.append({"ano": ano, "mes": mes, "uf": uf, "bolsa_familia": valor})
    return pd.DataFrame(linhas)


class _TabelasHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tabelas: list[list[list[str]]] = []
        self._tabela: list[list[str]] | None = None
        self._linha: list[str] | None = None
        self._celula: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._tabela = []
        elif tag == "tr" and self._tabela is not None:
            self._linha = []
        elif tag in ("td", "th") and self._linha is not None:
            self._celula = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._celula is not None and self._linha is not None:
            self._linha.append("".join(self._celula).strip())
            self._celula = None
        elif tag == "tr" and self._linha is not None and self._tabela is not None:
            if any(self._linha):
                self._tabela.append(self._linha)
            self._linha = None
        elif tag == "table" and self._tabela is not None:
            self.tabelas.append(self._tabela)
            self._tabela = None

    def handle_data(self, data):
        if self._celula is not None:
            self._celula.append(data)


def _mes_do_cabecalho(texto: str) -> int | None:
    limpo = texto.strip().lower().replace("(1)", "").strip()
    return MESES_NOME.get(limpo)


def _ler_aeps(ano: int) -> pd.DataFrame:
    caminho = PASTA_FEDERAL / f"aeps_b17_{ano}.html"
    parser = _TabelasHTML()
    parser.feed(caminho.read_text(encoding="utf-8", errors="replace"))

    registros = []
    for tabela in parser.tabelas:
        meses = None
        for linha in tabela:
            meses_linha = [_mes_do_cabecalho(c) for c in linha]
            if meses_linha and all(m is not None for m in meses_linha) and len(meses_linha) == 6:
                meses = meses_linha
                continue
            if meses is None or len(linha) < 7:
                continue
            uf = NOME_PARA_UF.get(linha[0].strip())
            if uf is None:
                continue
            for i, mes in enumerate(meses):
                # AEPS publica em R$ mil, com ponto de milhar. A conversão só muda a unidade.
                valor_mil = float(linha[i + 1].replace(".", "").replace(",", "."))
                registros.append(
                    {
                        "ano": ano,
                        "mes": mes,
                        "uf": uf,
                        "beneficios_inss": valor_mil * 1000.0,
                    }
                )
    df = pd.DataFrame(registros)
    if df.empty or df["uf"].nunique() != 27 or df["mes"].nunique() != 12:
        raise RuntimeError(
            f"AEPS {ano}: esperava 27 UFs e 12 meses, veio "
            f"{0 if df.empty else df['uf'].nunique()} UFs e "
            f"{0 if df.empty else df['mes'].nunique()} meses"
        )
    return df


def _ler_fundeb_aba(livro, nome_aba: str, ano: int) -> pd.DataFrame:
    aba = livro.sheet_by_name(nome_aba)
    cabecalho = None
    registros = []
    for i in range(aba.nrows):
        valores = [aba.cell_value(i, j) for j in range(aba.ncols)]
        if len(valores) >= 2 and str(valores[0]).strip().upper() == "ESTADOS" and str(valores[1]).strip().upper() == "UF":
            cabecalho = valores
            continue
        if cabecalho is None:
            continue
        uf = str(valores[1]).strip()
        if uf not in UF_POR_CODIGO.values():
            continue
        for coluna, titulo in enumerate(cabecalho):
            mes = _mes_do_cabecalho(str(titulo))
            if mes is None:
                continue
            bruto = valores[coluna]
            if bruto == "" or bruto is None:
                valor = None
            else:
                valor = float(bruto)
            registros.append({"ano": ano, "mes": mes, "uf": uf, "valor": valor})
    return pd.DataFrame(registros)


def _ler_fundeb() -> pd.DataFrame:
    partes = []
    for ano in (2024, 2025, 2026):
        livro = xlrd.open_workbook(PASTA_FEDERAL / f"fundeb_tesouro_{ano}.xls")
        estados = _ler_fundeb_aba(livro, "E_Tot1_U", ano).rename(columns={"valor": "fundeb_estado"})
        municipios = _ler_fundeb_aba(livro, "M_Tot1_U", ano).rename(columns={"valor": "fundeb_municipio"})
        junto = estados.merge(municipios, on=["ano", "mes", "uf"], how="outer")
        partes.append(junto)
    fundeb = pd.concat(partes, ignore_index=True)

    # No arquivo de 2026, novembro e dezembro vieram zerados em todas as UFs.
    # Isso é mês ainda não publicado, não repasse zero.
    publicado = (
        fundeb.groupby(["ano", "mes"])[["fundeb_estado", "fundeb_municipio"]]
        .apply(lambda g: bool(((g.fillna(0) != 0).any()).any()))
        .rename("mes_publicado")
        .reset_index()
    )
    fundeb = fundeb.merge(publicado, on=["ano", "mes"], how="left")
    fundeb.loc[~fundeb["mes_publicado"], ["fundeb_estado", "fundeb_municipio"]] = pd.NA
    fundeb["fundeb_uniao"] = fundeb[["fundeb_estado", "fundeb_municipio"]].sum(axis=1, min_count=2)
    return fundeb


def _data_excel(serial) -> datetime:
    return datetime(1899, 12, 30) + timedelta(days=int(float(serial)))


def _ler_royalties() -> pd.DataFrame:
    """
    Royalties da ANP pelo mês de caixa, que é o mês do repasse.

    O arquivo de estados de 2024 e 2025 não traz coluna do Distrito Federal,
    embora o metadado da ANP cite essa coluna. Sem a coluna, o DF fica sem valor.
    Município ausente da lista de beneficiários não recebe linha: a soma municipal
    usa só o que foi publicado. Estado sem nenhum município na lista fica com
    royalties municipais iguais a zero somente se o arquivo do ano foi lido.
    """
    linhas_estado = []
    linhas_municipio = []
    meses_publicados: set[tuple[int, int]] = set()

    for ano in (2024, 2025):
        with (PASTA_FEDERAL / f"royalties_estado_{ano}.csv").open(encoding="latin-1", newline="") as arquivo:
            leitor = csv.DictReader(arquivo, delimiter=";")
            colunas = leitor.fieldnames or []
            for row in leitor:
                if not (row.get("caixa") or "").strip():
                    continue
                data = _data_excel(row["caixa"])
                meses_publicados.add((data.year, data.month))
                for coluna in colunas:
                    uf = NOME_ANP_PARA_UF.get(coluna.strip().lower())
                    if uf is None:
                        continue
                    bruto = (row.get(coluna) or "").strip()
                    if bruto == "":
                        continue
                    linhas_estado.append(
                        {
                            "ano": data.year,
                            "mes": data.month,
                            "uf": uf,
                            "royalties_estado": _numero_br(bruto),
                        }
                    )

        with (PASTA_FEDERAL / f"royalties_municipio_{ano}.csv").open(encoding="latin-1", newline="") as arquivo:
            leitor = csv.DictReader(arquivo, delimiter=";")
            for row in leitor:
                if not (row.get("caixa") or "").strip():
                    continue
                data = _data_excel(row["caixa"])
                uf = SIGLA_ANP_PARA_UF.get((row.get("estado") or "").strip().lower())
                if uf is None:
                    continue
                minimo = _numero_br(row.get("royalties minimos")) or 0.0
                excedente = _numero_br(row.get("royalties excedentes")) or 0.0
                # Zero publicado em uma das parcelas continua zero. As duas parcelas somam o repasse.
                if (row.get("royalties minimos") or "").strip() == "" and (row.get("royalties excedentes") or "").strip() == "":
                    continue
                linhas_municipio.append(
                    {
                        "ano": data.year,
                        "mes": data.month,
                        "uf": uf,
                        "royalties_municipio": minimo + excedente,
                    }
                )

    estado = pd.DataFrame(linhas_estado)
    municipio = (
        pd.DataFrame(linhas_municipio)
        .groupby(["ano", "mes", "uf"], as_index=False)["royalties_municipio"]
        .sum()
        if linhas_municipio
        else pd.DataFrame(columns=["ano", "mes", "uf", "royalties_municipio"])
    )

    # Grade completa dos meses publicados, para distinguir zero de ausência.
    grade = []
    for ano, mes in sorted(meses_publicados):
        if ano not in (2024, 2025):
            continue
        for uf in UF_POR_CODIGO.values():
            grade.append({"ano": ano, "mes": mes, "uf": uf})
    base = pd.DataFrame(grade)
    base = base.merge(estado, on=["ano", "mes", "uf"], how="left")
    base = base.merge(municipio, on=["ano", "mes", "uf"], how="left")
    # Estado presente no arquivo e sem município listado: repasse municipal publicado como ausência de beneficiário.
    # O DF não está no arquivo de estados, então royalties_estado permanece vazio.
    base.loc[base["royalties_estado"].notna() & base["royalties_municipio"].isna(), "royalties_municipio"] = 0.0
    base["royalties"] = base[["royalties_estado", "royalties_municipio"]].sum(axis=1, min_count=2)
    return base


def _ler_pib() -> pd.DataFrame:
    caminho = PASTA_FEDERAL / "ibge_pib_regional_2010_2024.zip"
    with zipfile.ZipFile(caminho) as zip_externo:
        with zipfile.ZipFile(BytesIO(zip_externo.read("tab01.ods"))) as ods:
            raiz = ET.fromstring(ods.read("content.xml"))

    ns = {
        "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
        "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
        "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    }
    anos = None
    linhas = []
    for row in raiz.findall(".//table:table-row", ns):
        valores = []
        for cell in row.findall("table:table-cell", ns):
            repeticoes = int(
                cell.attrib.get(
                    "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}number-columns-repeated",
                    "1",
                )
            )
            if repeticoes > 20:
                break
            numero = cell.attrib.get("{urn:oasis:names:tc:opendocument:xmlns:office:1.0}value")
            texto = "".join(t.text or "" for t in cell.findall(".//text:p", ns))
            valores.extend([numero if numero is not None else texto] * repeticoes)
        if valores and str(valores[0]).startswith("2010"):
            anos = [int(float(v)) for v in valores if str(v).replace(".", "", 1).isdigit()]
            continue
        if not anos or not valores:
            continue
        uf = NOME_PARA_UF.get(str(valores[0]).strip())
        if uf is None:
            continue
        for ano, bruto in zip(anos, valores[1:]):
            if ano != 2024:
                continue
            # A tabela está em milhões de reais.
            linhas.append({"uf": uf, "pib_2024": float(bruto) * 1_000_000.0})
    df = pd.DataFrame(linhas)
    if len(df) != 27:
        raise RuntimeError(f"PIB regional 2024: esperava 27 UFs, veio {len(df)}")
    return df


def _ler_populacao() -> pd.DataFrame:
    pacote = json.loads((PASTA_FEDERAL / "ibge_populacao_uf.json").read_text(encoding="utf-8"))
    linhas = []
    for serie in pacote[0]["resultados"][0]["series"]:
        cod = int(serie["localidade"]["id"])
        uf = UF_POR_CODIGO[cod]
        for ano, valor in serie["serie"].items():
            if valor in (None, "", "-"):
                continue
            linhas.append({"ano": int(ano), "uf": uf, "populacao": int(valor)})
    return pd.DataFrame(linhas)


def _ler_comex(fluxo: str) -> pd.DataFrame:
    linhas = []
    itens = []
    for sufixo in ("2024_2025", "2026"):
        pacote = json.loads((PASTA_FEDERAL / f"comex_{fluxo}_{sufixo}.json").read_text(encoding="utf-8"))
        itens.extend(pacote.get("data", {}).get("list", []))
    for item in itens:
        uf = NOME_PARA_UF.get(item.get("state", ""))
        if uf is None:
            continue
        linhas.append(
            {
                "ano": int(item["year"]),
                "mes": int(item["monthNumber"]),
                "uf": uf,
                f"{fluxo}_fob_usd": float(item["metricFOB"]),
            }
        )
    df = pd.DataFrame(linhas)
    if df["uf"].nunique() != 27:
        raise RuntimeError(f"Comex {fluxo}: esperava 27 UFs, veio {df['uf'].nunique()}")
    return df


def _agregar_periodo(
    mensal: pd.DataFrame,
    ano: int,
    meses: list[int],
    id_recorte: str,
    rotulo: str,
    parcial: bool,
) -> pd.DataFrame:
    fatia = mensal[(mensal["ano"] == ano) & (mensal["mes"].isin(meses))].copy()
    agrupado = fatia.groupby("uf", as_index=False).agg(
        arrecadacao_federal=("arrecadacao_federal", "sum"),
        transferencias_obrigatorias=("transferencias_obrigatorias", "sum"),
        fpe=("fpe", "sum"),
        fpm=("fpm", "sum"),
        fundeb_uniao=("fundeb_uniao", "sum"),
        bolsa_familia=("bolsa_familia", "sum"),
        beneficios_inss=("beneficios_inss", "sum"),
        royalties=("royalties", "sum"),
        meses_arrecadacao=("arrecadacao_federal", "count"),
        meses_transferencias=("transferencias_obrigatorias", "count"),
        meses_fundeb=("fundeb_uniao", "count"),
        meses_bolsa=("bolsa_familia", "count"),
        meses_inss=("beneficios_inss", "count"),
        meses_royalties=("royalties", "count"),
        exportacoes_fob_usd=("export_fob_usd", "sum"),
        importacoes_fob_usd=("import_fob_usd", "sum"),
        meses_exportacao=("export_fob_usd", "count"),
        meses_importacao=("import_fob_usd", "count"),
    )
    esperado = len(meses)
    regras = [
        ("arrecadacao_federal", "meses_arrecadacao"),
        ("transferencias_obrigatorias", "meses_transferencias"),
        ("fpe", "meses_transferencias"),
        ("fpm", "meses_transferencias"),
        ("fundeb_uniao", "meses_fundeb"),
        ("bolsa_familia", "meses_bolsa"),
        ("beneficios_inss", "meses_inss"),
        ("royalties", "meses_royalties"),
        ("exportacoes_fob_usd", "meses_exportacao"),
        ("importacoes_fob_usd", "meses_importacao"),
    ]
    for coluna, contagem in regras:
        agrupado.loc[agrupado[contagem] != esperado, coluna] = pd.NA

    agrupado["id_recorte"] = id_recorte
    agrupado["ano"] = ano
    agrupado["rotulo_periodo"] = rotulo
    agrupado["parcial"] = parcial
    agrupado["meses_esperados"] = esperado
    return agrupado


def construir_prata_balanco() -> tuple[pd.DataFrame, pd.DataFrame]:
    rfb = _ler_rfb()
    tesouro = _ler_tesouro()
    bolsa = _ler_bolsa()
    inss = pd.concat([_ler_aeps(2024), _ler_aeps(2025)], ignore_index=True)
    fundeb = _ler_fundeb()
    royalties = _ler_royalties()
    exportacao = _ler_comex("export")
    importacao = _ler_comex("import")
    pib = _ler_pib()
    populacao = _ler_populacao()

    mensal = rfb.merge(tesouro, on=["ano", "mes", "uf"], how="outer")
    mensal = mensal.merge(bolsa, on=["ano", "mes", "uf"], how="outer")
    mensal = mensal.merge(inss, on=["ano", "mes", "uf"], how="outer")
    mensal = mensal.merge(
        fundeb[["ano", "mes", "uf", "fundeb_uniao"]],
        on=["ano", "mes", "uf"],
        how="outer",
    )
    mensal = mensal.merge(
        royalties[["ano", "mes", "uf", "royalties"]],
        on=["ano", "mes", "uf"],
        how="outer",
    )
    mensal = mensal.merge(exportacao, on=["ano", "mes", "uf"], how="outer")
    mensal = mensal.merge(importacao, on=["ano", "mes", "uf"], how="outer")

    recortes = [
        (2024, list(range(1, 13)), "fechado_2024", "2024 fechado (jan–dez)", False),
        (2025, list(range(1, 13)), "fechado_2025", "2025 fechado (jan–dez)", False),
        (2024, list(range(1, 11)), "parcial_2024", "2024 parcial (jan–out)", True),
        (2025, list(range(1, 11)), "parcial_2025", "2025 parcial (jan–out)", True),
        (2026, list(range(1, 11)), "parcial_2026", "2026 PARCIAL (jan–out)", True),
    ]
    partes = [_agregar_periodo(mensal, *recorte) for recorte in recortes]
    anual = pd.concat(partes, ignore_index=True)

    anual = anual.merge(populacao, on=["ano", "uf"], how="left")
    # PIB regional oficial mais recente: 2024. 2025 e 2026 ainda não têm PIB por UF.
    anual = anual.merge(pib, on="uf", how="left")
    anual["pib"] = anual.apply(lambda r: r["pib_2024"] if r["ano"] == 2024 else pd.NA, axis=1)

    # Saldo parcial: o que a União arrecadou na UF menos os fluxos federais
    # que conseguimos atribuir à UF. Royalties ficam de fora do saldo porque
    # o arquivo da ANP não informa o Distrito Federal.
    componentes_saldo = [
        "transferencias_obrigatorias",
        "fundeb_uniao",
        "bolsa_familia",
        "beneficios_inss",
    ]
    anual["fluxos_federais_alocados"] = anual[componentes_saldo].sum(axis=1, min_count=len(componentes_saldo))
    anual["saldo_fiscal_parcial"] = anual["arrecadacao_federal"] - anual["fluxos_federais_alocados"]
    anual["saldo_per_capita"] = anual["saldo_fiscal_parcial"] / anual["populacao"]
    anual["saldo_pct_pib"] = 100.0 * anual["saldo_fiscal_parcial"] / anual["pib"]
    anual["arrecadacao_per_capita"] = anual["arrecadacao_federal"] / anual["populacao"]
    anual["pib_per_capita"] = anual["pib"] / anual["populacao"]
    anual["regiao_sul"] = anual["uf"].isin(SUL)
    anual["bloco"] = anual["regiao_sul"].map({True: "Sul", False: "Restante do Brasil"})

    nomes = {item["uf"]: item["nome"] for item in UFS}
    anual["nome"] = anual["uf"].map(nomes)

    caminho_mensal = PASTA_PRATA / "balanco_federal_mensal_silver.csv"
    caminho_anual = PASTA_PRATA / "balanco_federal_silver.csv"
    salvar_csv(mensal, caminho_mensal)
    salvar_csv(anual, caminho_anual)
    print(f"[prata] balanço mensal: {len(mensal)} -> {caminho_mensal}", flush=True)
    print(f"[prata] balanço recorte: {len(anual)} -> {caminho_anual}", flush=True)
    return mensal, anual
