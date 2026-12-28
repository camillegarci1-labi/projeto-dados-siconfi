"""
Camada bronze: coleta e cache dos dados brutos.

O quê: baixa da API e grava o JSON exatamente como veio, com metadados da consulta.
Como: se o arquivo já existe, reutiliza. Só chama a API quando falta cache.
Por quê: a camada bronze é a prova do que foi publicado. Prata e ouro podem ser
refeitos sem nova consulta, e uma segunda execução não martela o servidor.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from src.config import PASTA_BRONZE, RECORTES_ESTADUAIS, RECORTES_MUNICIPAIS, UFS
from src.siconfi_api import ClienteSiconfi


def _agora_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def caminho_entes() -> Path:
    return PASTA_BRONZE / "entes.json"


def caminho_rreo(ano: int, bimestre: int, id_ente: int, anexo: str) -> Path:
    anexo_limpo = anexo.replace(" ", "_")
    return PASTA_BRONZE / "rreo" / str(ano) / f"bimestre_{bimestre}" / f"{id_ente}_{anexo_limpo}.json"


def caminho_rgf(
    ano: int,
    periodicidade: str,
    periodo: int,
    id_ente: int,
    tipo: str,
) -> Path:
    tipo_limpo = tipo.replace(" ", "_")
    return (
        PASTA_BRONZE
        / "rgf"
        / str(ano)
        / f"{periodicidade}_{periodo}"
        / f"{id_ente}_{tipo_limpo}.json"
    )


def salvar_bronze(caminho: Path, consulta: dict[str, Any], itens: list[dict[str, Any]]) -> None:
    """Grava a consulta e as linhas originais. Lista vazia também é um resultado."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    pacote = {
        "coletado_em_utc": _agora_utc(),
        "fonte": "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/",
        "consulta": consulta,
        "quantidade_linhas": len(itens),
        "publicado": len(itens) > 0,
        "items": itens,
    }
    caminho.write_text(json.dumps(pacote, ensure_ascii=False), encoding="utf-8")


def ler_bronze(caminho: Path) -> dict[str, Any]:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _obter_ou_baixar(
    caminho: Path,
    consulta: dict[str, Any],
    baixar: Callable[[], list[dict[str, Any]]],
    forcar: bool,
) -> dict[str, Any]:
    if caminho.exists() and not forcar:
        return ler_bronze(caminho)
    itens = baixar()
    salvar_bronze(caminho, consulta, itens)
    return ler_bronze(caminho)


def baixar_entes(cliente: ClienteSiconfi, forcar: bool = False) -> list[dict[str, Any]]:
    caminho = caminho_entes()
    pacote = _obter_ou_baixar(
        caminho,
        {"endpoint": "entes"},
        cliente.buscar_entes,
        forcar,
    )
    return pacote["items"]


def baixar_estados(cliente: ClienteSiconfi, forcar: bool = False) -> None:
    """
    Baixa, para cada UF e cada recorte:
    - RREO Anexo 01 (receitas e despesas realizadas)
    - RREO Anexo 06 (resultado primário acima da linha)
    - RGF Anexo 02 (dívida consolidada líquida)
    """
    total = len(UFS) * len(RECORTES_ESTADUAIS) * 3
    feito = 0

    for recorte in RECORTES_ESTADUAIS:
        ano = recorte["ano"]
        bimestre = recorte["bimestre_rreo"]
        quadrimestre = recorte["quadrimestre_rgf"]

        for ente in UFS:
            id_ente = ente["cod_ibge"]

            for anexo in ("RREO-Anexo 01", "RREO-Anexo 06"):
                consulta = {
                    "endpoint": "rreo",
                    "an_exercicio": ano,
                    "nr_periodo": bimestre,
                    "id_ente": id_ente,
                    "no_anexo": anexo,
                    "co_esfera": "E",
                }
                _obter_ou_baixar(
                    caminho_rreo(ano, bimestre, id_ente, anexo),
                    consulta,
                    lambda a=ano, b=bimestre, i=id_ente, n=anexo: cliente.buscar_rreo(
                        a, b, i, n, esfera="E"
                    ),
                    forcar,
                )
                feito += 1

            consulta_rgf = {
                "endpoint": "rgf",
                "an_exercicio": ano,
                "in_periodicidade": "Q",
                "nr_periodo": quadrimestre,
                "id_ente": id_ente,
                "no_anexo": "RGF-Anexo 02",
                "co_poder": "E",
                "co_esfera": "E",
            }
            _obter_ou_baixar(
                caminho_rgf(ano, "Q", quadrimestre, id_ente, "RGF"),
                consulta_rgf,
                lambda a=ano, q=quadrimestre, i=id_ente: cliente.buscar_rgf(
                    ano=a,
                    periodicidade="Q",
                    periodo=q,
                    id_ente=i,
                    anexo="RGF-Anexo 02",
                    tipo_demonstrativo="RGF",
                    esfera="E",
                ),
                forcar,
            )
            feito += 1
            print(
                f"[bronze estados] {feito}/{total} {ente['uf']} {recorte['id_recorte']}",
                flush=True,
            )


def _municipios_da_lista(entes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    municipios = [e for e in entes if e.get("esfera") == "M"]
    municipios.sort(key=lambda e: int(e["cod_ibge"]))
    return municipios


def _baixar_rgf_municipal(
    cliente: ClienteSiconfi,
    ano: int,
    id_ente: int,
    periodo_q: int,
    periodo_s: int,
    forcar: bool,
) -> dict[str, Any]:
    """
    Tenta primeiro o RGF quadrimestral.

    Se vier vazio, tenta o RGF semestral simplificado, usado por parte dos
    municípios com menos de 50 mil habitantes. Só marca ausência quando as
    duas consultas responderam vazias.
    """
    caminho_q = caminho_rgf(ano, "Q", periodo_q, id_ente, "RGF")
    pacote_q = _obter_ou_baixar(
        caminho_q,
        {
            "endpoint": "rgf",
            "an_exercicio": ano,
            "in_periodicidade": "Q",
            "nr_periodo": periodo_q,
            "id_ente": id_ente,
            "co_tipo_demonstrativo": "RGF",
            "no_anexo": "RGF-Anexo 02",
        },
        lambda: cliente.buscar_rgf(
            ano=ano,
            periodicidade="Q",
            periodo=periodo_q,
            id_ente=id_ente,
            anexo="RGF-Anexo 02",
            tipo_demonstrativo="RGF",
            esfera="M",
        ),
        forcar,
    )
    if pacote_q["publicado"]:
        return pacote_q

    caminho_s = caminho_rgf(ano, "S", periodo_s, id_ente, "RGF Simplificado")
    return _obter_ou_baixar(
        caminho_s,
        {
            "endpoint": "rgf",
            "an_exercicio": ano,
            "in_periodicidade": "S",
            "nr_periodo": periodo_s,
            "id_ente": id_ente,
            "co_tipo_demonstrativo": "RGF Simplificado",
            "no_anexo": "RGF-Anexo 02",
        },
        lambda: cliente.buscar_rgf(
            ano=ano,
            periodicidade="S",
            periodo=periodo_s,
            id_ente=id_ente,
            anexo="RGF-Anexo 02",
            tipo_demonstrativo="RGF Simplificado",
            esfera="M",
        ),
        forcar,
    )


def baixar_municipios(
    cliente: ClienteSiconfi,
    entes: list[dict[str, Any]],
    forcar: bool = False,
    trabalhadores: int = 3,
) -> None:
    """
    Baixa o RGF Anexo 02 de todos os municípios dos recortes configurados.

    Usa poucas threads porque a pausa do cliente já limita o ritmo global.
    """
    municipios = _municipios_da_lista(entes)
    tarefas: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for recorte in RECORTES_MUNICIPAIS:
        for municipio in municipios:
            tarefas.append((recorte, municipio))

    total = len(tarefas)
    concluidos = 0
    falhas: list[str] = []

    def _uma(tarefa: tuple[dict[str, Any], dict[str, Any]]) -> str:
        recorte, municipio = tarefa
        pacote = _baixar_rgf_municipal(
            cliente=cliente,
            ano=recorte["ano"],
            id_ente=int(municipio["cod_ibge"]),
            periodo_q=recorte["periodo_quadrimestral"],
            periodo_s=recorte["periodo_semestral"],
            forcar=forcar,
        )
        status = "publicado" if pacote["publicado"] else "ausente"
        return f"{municipio['cod_ibge']} {recorte['id_recorte']} {status}"

    with ThreadPoolExecutor(max_workers=trabalhadores) as pool:
        futuros = {pool.submit(_uma, tarefa): tarefa for tarefa in tarefas}
        for futuro in as_completed(futuros):
            concluidos += 1
            try:
                futuro.result()
            except Exception as exc:  # noqa: BLE001 - queremos registrar e seguir o lote
                recorte, municipio = futuros[futuro]
                falhas.append(f"{municipio['cod_ibge']} {recorte['id_recorte']}: {exc}")
            if concluidos % 100 == 0 or concluidos == total:
                print(
                    f"[bronze municipios] {concluidos}/{total} falhas={len(falhas)}",
                    flush=True,
                )

    if falhas:
        registro = PASTA_BRONZE / "falhas_municipios.txt"
        registro.write_text("\n".join(falhas), encoding="utf-8")
        raise RuntimeError(
            f"{len(falhas)} municípios falharam na coleta. Veja {registro}. "
            "Rode de novo: o cache preserva o que já baixou."
        )


def localizar_rgf_municipal(ano: int, id_ente: int, periodo_q: int, periodo_s: int) -> dict[str, Any] | None:
    """
    Devolve o pacote bronze publicado do município, se existir.

    Prefere o quadrimestral quando os dois arquivos existem e o quadrimestral
    tem linhas. Se só o semestral foi publicado, usa o semestral.
    """
    caminho_q = caminho_rgf(ano, "Q", periodo_q, id_ente, "RGF")
    if caminho_q.exists():
        pacote_q = ler_bronze(caminho_q)
        if pacote_q.get("publicado"):
            return pacote_q

    caminho_s = caminho_rgf(ano, "S", periodo_s, id_ente, "RGF Simplificado")
    if caminho_s.exists():
        pacote_s = ler_bronze(caminho_s)
        if pacote_s.get("publicado"):
            return pacote_s

    # Arquivo quadrimestral vazio e semestral ainda não consultado: coleta incompleta.
    if caminho_q.exists() and not caminho_s.exists():
        pacote_q = ler_bronze(caminho_q)
        if not pacote_q.get("publicado"):
            return None

    if caminho_q.exists() or caminho_s.exists():
        return {"publicado": False, "items": [], "consulta": {}}
    return None
