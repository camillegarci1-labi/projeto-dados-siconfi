"""
Configuração central do projeto.

O quê: concentra caminhos, períodos e limites legais em um só lugar.
Como: os demais módulos importam estas constantes, sem espalhar números mágicos.
Por quê: se o Tesouro mudar um anexo ou o recorte do ano, a mudança fica óbvia
e o restante do código continua legível para quem for apresentar o projeto.
"""

from pathlib import Path

# Raiz do repositório: este arquivo está em src/, então o pai é a raiz.
RAIZ = Path(__file__).resolve().parent.parent

PASTA_BRONZE = RAIZ / "data" / "bronze"
PASTA_PRATA = RAIZ / "data" / "silver"
PASTA_OURO = RAIZ / "data" / "gold"

# API oficial de dados abertos do SICONFI / Tesouro Nacional.
URL_BASE_SICONFI = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt"

# Identificação educada nas requisições. A API é pública, mas um User-Agent
# claro ajuda o servidor a distinguir um estudo de um robô anônimo.
USER_AGENT = (
    "projeto-portfolio-financas-estaduais/1.0 "
    "(estudo educacional com dados publicos SICONFI)"
)

# Pausa mínima entre o início de duas requisições, em segundos.
# Por quê: a API é um serviço público. Espaçar as chamadas evita sobrecarga.
PAUSA_ENTRE_CHAMADAS = 0.20

# Quantas vezes repetir uma chamada que falhou por rede ou erro temporário.
MAX_TENTATIVAS = 5

# A API devolve no máximo 5.000 linhas por página.
TAMANHO_PAGINA = 5000

# Tempo máximo de espera por resposta, em segundos.
TIMEOUT_SEGUNDOS = 90

# Limites da Lei de Responsabilidade Fiscal para DCL / RCL ajustada.
# Estados e DF: Resolução do Senado nº 40/2001.
LIMITE_ALERTA_ESTADO = 180.0  # 90% do limite máximo
LIMITE_MAXIMO_ESTADO = 200.0

# Municípios: Resolução do Senado nº 43/2001.
LIMITE_ALERTA_MUNICIPIO = 108.0  # 90% do limite máximo
LIMITE_MAXIMO_MUNICIPIO = 120.0

# Texto único para valor ausente. A regra do projeto proíbe trocar ausência por zero.
NAO_INFORMADO = "não informado"

# Os 27 entes estaduais. O código IBGE de UF tem 2 dígitos.
# O campo uf da lista de entes vem como "BR" para estados; por isso a sigla
# fica nesta tabela oficial do IBGE, e não é inferida do nome.
UFS = [
    {"cod_ibge": 11, "uf": "RO", "nome": "Rondônia", "regiao": "Norte"},
    {"cod_ibge": 12, "uf": "AC", "nome": "Acre", "regiao": "Norte"},
    {"cod_ibge": 13, "uf": "AM", "nome": "Amazonas", "regiao": "Norte"},
    {"cod_ibge": 14, "uf": "RR", "nome": "Roraima", "regiao": "Norte"},
    {"cod_ibge": 15, "uf": "PA", "nome": "Pará", "regiao": "Norte"},
    {"cod_ibge": 16, "uf": "AP", "nome": "Amapá", "regiao": "Norte"},
    {"cod_ibge": 17, "uf": "TO", "nome": "Tocantins", "regiao": "Norte"},
    {"cod_ibge": 21, "uf": "MA", "nome": "Maranhão", "regiao": "Nordeste"},
    {"cod_ibge": 22, "uf": "PI", "nome": "Piauí", "regiao": "Nordeste"},
    {"cod_ibge": 23, "uf": "CE", "nome": "Ceará", "regiao": "Nordeste"},
    {"cod_ibge": 24, "uf": "RN", "nome": "Rio Grande do Norte", "regiao": "Nordeste"},
    {"cod_ibge": 25, "uf": "PB", "nome": "Paraíba", "regiao": "Nordeste"},
    {"cod_ibge": 26, "uf": "PE", "nome": "Pernambuco", "regiao": "Nordeste"},
    {"cod_ibge": 27, "uf": "AL", "nome": "Alagoas", "regiao": "Nordeste"},
    {"cod_ibge": 28, "uf": "SE", "nome": "Sergipe", "regiao": "Nordeste"},
    {"cod_ibge": 29, "uf": "BA", "nome": "Bahia", "regiao": "Nordeste"},
    {"cod_ibge": 31, "uf": "MG", "nome": "Minas Gerais", "regiao": "Sudeste"},
    {"cod_ibge": 32, "uf": "ES", "nome": "Espírito Santo", "regiao": "Sudeste"},
    {"cod_ibge": 33, "uf": "RJ", "nome": "Rio de Janeiro", "regiao": "Sudeste"},
    {"cod_ibge": 35, "uf": "SP", "nome": "São Paulo", "regiao": "Sudeste"},
    {"cod_ibge": 41, "uf": "PR", "nome": "Paraná", "regiao": "Sul"},
    {"cod_ibge": 42, "uf": "SC", "nome": "Santa Catarina", "regiao": "Sul"},
    {"cod_ibge": 43, "uf": "RS", "nome": "Rio Grande do Sul", "regiao": "Sul"},
    {"cod_ibge": 50, "uf": "MS", "nome": "Mato Grosso do Sul", "regiao": "Centro-Oeste"},
    {"cod_ibge": 51, "uf": "MT", "nome": "Mato Grosso", "regiao": "Centro-Oeste"},
    {"cod_ibge": 52, "uf": "GO", "nome": "Goiás", "regiao": "Centro-Oeste"},
    {"cod_ibge": 53, "uf": "DF", "nome": "Distrito Federal", "regiao": "Centro-Oeste"},
]

# Recortes pedidos pelo projeto.
# "fechado" = ano encerrado: RREO do 6º bimestre e RGF do 3º quadrimestre.
# "parcial" = mesmo pedaço do ano, para comparar 2026 com 2024 e 2025
# sem misturar dez meses com doze.
RECORTES_ESTADUAIS = [
    {
        "id_recorte": "fechado_2024",
        "ano": 2024,
        "bimestre_rreo": 6,
        "quadrimestre_rgf": 3,
        "tipo_periodo": "fechado",
        "rotulo": "2024 fechado (jan–dez)",
        "parcial": False,
    },
    {
        "id_recorte": "fechado_2025",
        "ano": 2025,
        "bimestre_rreo": 6,
        "quadrimestre_rgf": 3,
        "tipo_periodo": "fechado",
        "rotulo": "2025 fechado (jan–dez)",
        "parcial": False,
    },
    {
        "id_recorte": "parcial_2024",
        "ano": 2024,
        "bimestre_rreo": 5,
        "quadrimestre_rgf": 2,
        "tipo_periodo": "parcial",
        "rotulo": "2024 parcial (RREO jan–out; RGF até ago)",
        "parcial": True,
    },
    {
        "id_recorte": "parcial_2025",
        "ano": 2025,
        "bimestre_rreo": 5,
        "quadrimestre_rgf": 2,
        "tipo_periodo": "parcial",
        "rotulo": "2025 parcial (RREO jan–out; RGF até ago)",
        "parcial": True,
    },
    {
        "id_recorte": "parcial_2026",
        "ano": 2026,
        "bimestre_rreo": 5,
        "quadrimestre_rgf": 2,
        "tipo_periodo": "parcial",
        "rotulo": "2026 PARCIAL (RREO jan–out; RGF até ago)",
        "parcial": True,
    },
]

# Municípios: dívida do RGF Anexo 02.
# 2025 fechado: 3º quadrimestre ou 2º semestre.
# 2026 mais recente comparável nesta data: 2º quadrimestre ou 1º semestre.
RECORTES_MUNICIPAIS = [
    {
        "id_recorte": "fechado_2025",
        "ano": 2025,
        "periodo_quadrimestral": 3,
        "periodo_semestral": 2,
        "rotulo": "2025 fechado (3º quadrimestre ou 2º semestre)",
        "parcial": False,
    },
    {
        "id_recorte": "parcial_2026",
        "ano": 2026,
        "periodo_quadrimestral": 2,
        "periodo_semestral": 1,
        "rotulo": "2026 PARCIAL (2º quadrimestre até ago ou 1º semestre até jun)",
        "parcial": True,
    },
]

# Coluna do RREO que traz o valor realizado acumulado até o bimestre.
# Previsão inicial e previsão atualizada são orçamento, não execução.
COLUNA_RECEITA_REALIZADA = "Até o Bimestre (c)"
COLUNA_DESPESA_EMPENHADA = "DESPESAS EMPENHADAS ATÉ O BIMESTRE (f)"
COLUNA_DESPESA_LIQUIDADA = "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (h)"
COLUNA_DESPESA_PAGA = "DESPESAS PAGAS ATÉ O BIMESTRE (j)"

# No Anexo 06, o resultado primário vem na coluna VALOR.
COLUNA_RESULTADO_PRIMARIO = "VALOR"

# Coluna do RGF conforme a periodicidade e o período.
COLUNA_RGF_POR_PERIODO = {
    ("Q", 1): "Até o 1º Quadrimestre",
    ("Q", 2): "Até o 2º Quadrimestre",
    ("Q", 3): "Até o 3º Quadrimestre",
    ("S", 1): "Até o 1º Semestre",
    ("S", 2): "Até o 2º Semestre",
}
