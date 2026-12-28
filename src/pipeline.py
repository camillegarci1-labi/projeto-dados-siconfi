"""
Orquestra o projeto: bronze, prata e ouro.

Uso no PowerShell, na pasta do projeto:

    python -m src.pipeline
    python -m src.pipeline --pular-download
    python -m src.pipeline --somente-estados

--pular-download refaz prata e ouro a partir do bronze já salvo.
--somente-estados não consulta municípios. O painel completo precisa dos dois.
"""

from __future__ import annotations

import argparse

from src.bronze import baixar_entes, baixar_estados, baixar_municipios, caminho_entes, ler_bronze
from src.bronze_federal import baixar_federal
from src.gold import construir_ouro
from src.gold_balanco import construir_ouro_balanco
from src.silver_balanco import construir_prata_balanco
from src.silver_estados import construir_prata_estados
from src.silver_municipios import construir_prata_municipios
from src.siconfi_api import ClienteSiconfi


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline SICONFI: bronze, prata e ouro.")
    parser.add_argument(
        "--pular-download",
        action="store_true",
        help="Não chama a API. Usa o bronze já gravado em data/bronze.",
    )
    parser.add_argument(
        "--somente-estados",
        action="store_true",
        help="Baixa e processa apenas os 27 estados.",
    )
    parser.add_argument(
        "--forcar-download",
        action="store_true",
        help="Ignora o cache bronze e baixa tudo de novo.",
    )
    args = parser.parse_args()

    cliente = ClienteSiconfi()

    if args.pular_download:
        if not caminho_entes().exists():
            raise SystemExit(
                "Não há data/bronze/entes.json. Rode python -m src.pipeline sem --pular-download."
            )
        entes = ler_bronze(caminho_entes())["items"]
    else:
        print("Baixando lista de entes...", flush=True)
        entes = baixar_entes(cliente, forcar=args.forcar_download)
        print(f"Entes: {len(entes)}", flush=True)
        print("Baixando estados...", flush=True)
        baixar_estados(cliente, forcar=args.forcar_download)
        if not args.somente_estados:
            print("Baixando municípios. Isso leva vários minutos e reaproveita o cache.", flush=True)
            baixar_municipios(cliente, entes, forcar=args.forcar_download)
        print("Baixando fontes federais do saldo Sul versus restante do Brasil...", flush=True)
        baixar_federal(forcar=args.forcar_download)

    print("Montando camada prata...", flush=True)
    prata_estados = construir_prata_estados()

    if args.somente_estados:
        # Sem municípios, o ouro municipal fica vazio de propósito.
        import pandas as pd

        prata_municipios = pd.DataFrame(
            columns=[
                "id_recorte",
                "rotulo_periodo",
                "parcial",
                "status_rgf_anexo_02",
                "periodicidade",
                "dcl",
                "dcl_rcl_pct",
                "status_endividamento",
                "cod_ibge",
            ]
        )
    else:
        prata_municipios = construir_prata_municipios(entes)

    print("Montando camada ouro...", flush=True)
    construir_ouro(prata_estados, prata_municipios)

    print("Montando saldo fiscal federal...", flush=True)
    _, prata_balanco = construir_prata_balanco()
    construir_ouro_balanco(prata_balanco)
    print("Pipeline concluído.", flush=True)


if __name__ == "__main__":
    main()
