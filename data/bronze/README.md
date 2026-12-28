# Camada bronze (dados brutos)

Esta pasta guarda a resposta original da API do SICONFI, em JSON.

Os arquivos brutos **não entram no git**: são grandes e podem ser baixados de novo.
O painel não depende deles, porque as camadas prata e ouro já estão versionadas.

## Como regenerar

Na raiz do projeto, com o ambiente virtual ativo:

```powershell
python -m src.pipeline
```

O comando:

1. baixa a lista de entes;
2. baixa RREO Anexos 01 e 06 e RGF Anexo 02 dos 27 estados;
3. baixa RGF Anexo 02 dos municípios;
4. baixa as fontes federais do saldo Sul versus restante do Brasil, em `data/bronze/federal/`;
5. reaproveita o que já estiver salvo aqui, para não repetir chamada à API.

Cada JSON traz os parâmetros da consulta, a data da coleta e as linhas originais.
Resposta vazia também é salva: significa que o ente não publicou aquele período.
Falha de rede **não** é salva como ausência.
