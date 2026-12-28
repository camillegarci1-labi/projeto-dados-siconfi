# Estados que se bancam? Transferências, autonomia e dívida

Projeto de portfólio com **dados públicos reais** do SICONFI / Tesouro Nacional.

A pergunta central: **quanto da receita corrente de cada estado vem de transferências?**

O painel também mostra autonomia, dívida consolidada líquida contra os limites legais e os dez municípios com maior dívida, sempre com a cobertura de quem publicou o relatório.

Há uma segunda pergunta, em aba própria: **separar o Sul (PR, SC e RS) do restante do Brasil funcionaria economicamente?** A resposta usa um saldo fiscal parcial, com fontes federais oficiais, e deixa explícito o que essa conta não mede.

Os números **não são estimados**. Se o ente não publicou a linha, o campo fica `não informado`. Ausência nunca vira zero.

## O que já está pronto para abrir

As camadas processadas estão em:

- `data/silver/estados_fiscal_silver.csv`
- `data/silver/municipios_divida_silver.csv`
- `data/silver/balanco_federal_silver.csv`
- `data/gold/`

Com esses arquivos, o painel abre **sem baixar de novo** a API.

Os JSON brutos ficam em `data/bronze/` e não vão para o git, porque são grandes. O arquivo `data/bronze/README.md` explica como regenerá-los.

## Como rodar no Windows (VS Code + PowerShell)

1. Instale o [Python 3.11 ou superior](https://www.python.org/downloads/). Na instalação, marque **Add python.exe to PATH**.
2. Abra a pasta do projeto no VS Code.
3. Abra o terminal PowerShell (`Terminal > New Terminal`).
4. Se o PowerShell bloquear script, rode uma vez:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

5. Prepare o ambiente:

```powershell
.\scripts\setup.ps1
```

6. Abra o painel:

```powershell
.\scripts\rodar_painel.ps1
```

O navegador abre em `http://localhost:8501`.

### Se quiser refazer a coleta

Com o ambiente ativo:

```powershell
python -m src.pipeline
```

A primeira coleta completa, inclusive municípios, leva um tempo longo porque a API é consultada com pausa. Se cair no meio, rode de novo: o que já foi salvo em `data/bronze/` é reaproveitado.

Para refazer só as tabelas, sem consultar a API:

```powershell
python -m src.pipeline --pular-download
```

### Testes

```powershell
python -m pytest
```

## Recorte dos dados

| Recorte | Receita (RREO) | Dívida (RGF) |
|---|---|---|
| 2024 fechado | 6º bimestre, jan–dez | 3º quadrimestre |
| 2025 fechado | 6º bimestre, jan–dez | 3º quadrimestre |
| 2024 e 2025 parciais | 5º bimestre, jan–out | 2º quadrimestre, até ago |
| 2026 parcial | 5º bimestre, jan–out | 2º quadrimestre, até ago |

2026 **não** é ano fechado. Ele só é comparado com o mesmo pedaço de 2024 e 2025.

Municípios: RGF Anexo 02 de 2025 e, quando publicado, o período mais recente de 2026. Entram relatórios quadrimestrais e semestrais.

## Como ler o resultado

- Dependência alta descreve o lugar do estado no federalismo. Sozinha, **não prova má gestão**.
- Transferências são parte do sistema federativo.
- Bolsa Família é benefício federal, pago pela União às famílias. Não é despesa do estado neste painel.
- Não existe índice único de sustentabilidade. Autonomia, dependência e dívida ficam separadas.
- O saldo do Sul é um retrato estático. Ele não modela comércio, câmbio, dívida nem transição.
- Arrecadação federal costuma ser registrada na sede da empresa. Parte do gasto federal não tem UF.

## Documentação para apresentar

- `docs/GUIA_DO_PROJETO.md`: cada etapa em o que, como e por quê.
- `docs/ACHADOS.md`: números calculados para um post e para entrevista.

## Fonte

API oficial do SICONFI: `https://apidatalake.tesouro.gov.br/ords/siconfi/tt/`

Endpoints usados: `entes`, `rreo` e `rgf`.

O saldo do Sul também usa Receita Federal, Tesouro Transparente, MDS, AEPS, ANP, IBGE e Comex Stat. A aba de metodologia lista cada fonte e o que ficou de fora.
