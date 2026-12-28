"""
Cliente educado da API do SICONFI.

O quê: faz GET em /entes, /rreo e /rgf, com paginação, pausa e novas tentativas.
Como: usa requests, espera entre chamadas e repete quando a rede ou o servidor falham.
Por quê: a coleta precisa ser reproduzível e não pode tratar uma falha temporária
como se o estado "não tivesse publicado" o relatório.
"""

from __future__ import annotations

import threading
import time
from typing import Any

import requests

from src.config import (
    MAX_TENTATIVAS,
    PAUSA_ENTRE_CHAMADAS,
    TAMANHO_PAGINA,
    TIMEOUT_SEGUNDOS,
    URL_BASE_SICONFI,
    USER_AGENT,
)


class ErroSiconfi(RuntimeError):
    """Falha de coleta que não deve ser confundida com relatório ausente."""


class ClienteSiconfi:
    """Cliente HTTP com limite de ritmo compartilhado entre threads."""

    def __init__(
        self,
        pausa_segundos: float = PAUSA_ENTRE_CHAMADAS,
        max_tentativas: int = MAX_TENTATIVAS,
    ) -> None:
        self.pausa_segundos = pausa_segundos
        self.max_tentativas = max_tentativas
        self._sessao = requests.Session()
        self._sessao.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            }
        )
        # O lock garante a pausa mesmo quando várias threads baixam municípios.
        self._lock = threading.Lock()
        self._proxima_chamada = 0.0

    def _esperar_vez(self) -> None:
        """Segura a thread até respeitar a pausa mínima entre requisições."""
        with self._lock:
            agora = time.monotonic()
            espera = self._proxima_chamada - agora
            if espera > 0:
                time.sleep(espera)
            self._proxima_chamada = time.monotonic() + self.pausa_segundos

    def get_json(self, caminho: str, parametros: dict[str, Any] | None = None) -> dict[str, Any]:
        """
        Faz um GET e devolve o JSON.

        Repete em erro de rede, HTTP 429 e HTTP 5xx.
        Não repete em HTTP 4xx de parâmetro inválido, porque repetir não corrige a URL.
        """
        url = f"{URL_BASE_SICONFI}/{caminho.lstrip('/')}"
        ultimo_erro: Exception | None = None

        for tentativa in range(1, self.max_tentativas + 1):
            self._esperar_vez()
            try:
                resposta = self._sessao.get(
                    url,
                    params=parametros,
                    timeout=TIMEOUT_SEGUNDOS,
                )
            except requests.RequestException as exc:
                ultimo_erro = exc
                self._dormir_backoff(tentativa)
                continue

            if resposta.status_code == 200:
                try:
                    dados = resposta.json()
                except ValueError as exc:
                    ultimo_erro = exc
                    self._dormir_backoff(tentativa)
                    continue
                if not isinstance(dados, dict) or "items" not in dados:
                    raise ErroSiconfi(
                        f"Resposta inesperada de {url}: chave 'items' ausente."
                    )
                return dados

            # 429 = muitas requisições; 5xx = falha temporária do servidor.
            if resposta.status_code == 429 or resposta.status_code >= 500:
                ultimo_erro = ErroSiconfi(
                    f"HTTP {resposta.status_code} em {resposta.url}"
                )
                self._dormir_backoff(tentativa, resposta)
                continue

            raise ErroSiconfi(
                f"HTTP {resposta.status_code} em {resposta.url}: {resposta.text[:300]}"
            )

        raise ErroSiconfi(
            f"Falha após {self.max_tentativas} tentativas em {url}: {ultimo_erro}"
        )

    def _dormir_backoff(self, tentativa: int, resposta: requests.Response | None = None) -> None:
        """Espera progressivamente mais: 2s, 4s, 8s... respeitando Retry-After se vier."""
        espera = min(32, 2 ** tentativa)
        if resposta is not None:
            retry_after = resposta.headers.get("Retry-After")
            if retry_after:
                try:
                    espera = max(espera, float(retry_after))
                except ValueError:
                    pass
        time.sleep(espera)

    def get_paginado(self, caminho: str, parametros: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """
        Percorre todas as páginas.

        A API informa hasMore. Enquanto for verdadeiro, avançamos o offset
        pelo número de linhas recebidas, até acabar.
        """
        params = dict(parametros or {})
        params.setdefault("limit", TAMANHO_PAGINA)
        offset = 0
        itens: list[dict[str, Any]] = []
        paginas = 0

        while True:
            params["offset"] = offset
            pagina = self.get_json(caminho, params)
            lote = pagina.get("items") or []
            itens.extend(lote)
            paginas += 1

            if not pagina.get("hasMore"):
                break
            if not lote:
                raise ErroSiconfi(
                    f"Paginação travou em {caminho}: hasMore=true e página vazia."
                )
            if paginas > 50:
                raise ErroSiconfi(f"Paginação excessiva em {caminho}.")
            offset += len(lote)

        return itens

    def buscar_entes(self) -> list[dict[str, Any]]:
        """Lista estados, DF, União e municípios cadastrados no SICONFI."""
        return self.get_paginado("entes")

    def buscar_rreo(
        self,
        ano: int,
        bimestre: int,
        id_ente: int,
        anexo: str,
        esfera: str = "E",
    ) -> list[dict[str, Any]]:
        """
        Busca um anexo do RREO.

        O Distrito Federal precisa de esfera E. Com esfera D a API devolve
        lista vazia, sem erro — uma armadilha conhecida do SICONFI.
        """
        return self.get_paginado(
            "rreo",
            {
                "an_exercicio": ano,
                "nr_periodo": bimestre,
                "co_tipo_demonstrativo": "RREO",
                "no_anexo": anexo,
                "co_esfera": esfera,
                "id_ente": id_ente,
            },
        )

    def buscar_rgf(
        self,
        ano: int,
        periodicidade: str,
        periodo: int,
        id_ente: int,
        anexo: str,
        tipo_demonstrativo: str,
        esfera: str,
        poder: str = "E",
    ) -> list[dict[str, Any]]:
        """Busca um anexo do RGF do Poder Executivo."""
        return self.get_paginado(
            "rgf",
            {
                "an_exercicio": ano,
                "in_periodicidade": periodicidade,
                "nr_periodo": periodo,
                "co_tipo_demonstrativo": tipo_demonstrativo,
                "co_poder": poder,
                "no_anexo": anexo,
                "co_esfera": esfera,
                "id_ente": id_ente,
            },
        )
