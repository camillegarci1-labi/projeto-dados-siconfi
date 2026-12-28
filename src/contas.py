"""
Leitura pontual de uma conta do demonstrativo.

O quê: encontra o valor de uma conta e de uma coluna, sem somar filhos.
Como: filtra pelo código da conta (cod_conta) e pelo nome da coluna.
Por quê: o SICONFI publica a conta-pai e as contas-filhas. Somar as duas
contaria o mesmo dinheiro duas vezes. E linha ausente não é zero: é
'não informado'.
"""

from __future__ import annotations

from typing import Any


def valor_da_conta(
    itens: list[dict[str, Any]],
    cod_conta: str,
    coluna: str,
) -> float | None:
    """
    Devolve o valor publicado ou None quando a linha não existe.

    Se a mesma conta e coluna aparecerem mais de uma vez com valores
    diferentes, também devolve None: não escolhemos um número no chute.
    Zero publicado continua sendo zero.
    """
    encontrados: list[float] = []
    for item in itens:
        if item.get("cod_conta") != cod_conta:
            continue
        if item.get("coluna") != coluna:
            continue
        bruto = item.get("valor")
        if bruto is None or bruto == "":
            continue
        encontrados.append(float(bruto))

    if not encontrados:
        return None

    # Valores repetidos e iguais são a mesma publicação, não uma soma.
    unicos = set(encontrados)
    if len(unicos) > 1:
        return None
    return encontrados[0]


def percentual(numerador: float | None, denominador: float | None) -> float | None:
    """Calcula percentual só quando os dois lados existem e o denominador não é zero."""
    if numerador is None or denominador is None:
        return None
    if denominador == 0:
        return None
    return 100.0 * numerador / denominador


def diferenca(a: float | None, b: float | None) -> float | None:
    """Subtrai somente quando os dois valores foram informados."""
    if a is None or b is None:
        return None
    return a - b


def status_endividamento(
    dcl_rcl_pct: float | None,
    limite_alerta: float,
    limite_maximo: float,
) -> str:
    """
    Classifica a dívida em relação aos limites legais.

    DCL negativa significa que as deduções superam a dívida consolidada:
    o ente está abaixo do alerta, não 'sem informação'.
    """
    if dcl_rcl_pct is None:
        return "não informado"
    if dcl_rcl_pct > limite_maximo:
        return "acima do limite máximo"
    if dcl_rcl_pct > limite_alerta:
        return "acima do limite de alerta"
    return "dentro do limite de alerta"


def juntar_campos_ausentes(pares: list[tuple[str, object]]) -> str:
    """Monta a lista de campos sem valor, para a coluna campos_nao_informados."""
    ausentes = [nome for nome, valor in pares if valor is None]
    return "; ".join(ausentes)
