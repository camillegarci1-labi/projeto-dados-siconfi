# Guia do projeto

Este guia explica cada etapa em três perguntas: **o que** é, **como** foi feito e **por que** foi feito assim. A ideia é você conseguir apresentar o projeto em uma entrevista sem decorar o código.

## 1. A pergunta

**O que.** Medir a dependência de transferências dos 27 estados e olhar, à parte, autonomia e dívida.

**Como.** Usar o RREO para receita realizada e o RGF para dívida. Montar rankings separados.

**Por que.** A frase "estado que não se banca" chama atenção, mas só é honesta se o número estiver definido. Receita própria aqui não é lucro. É a receita corrente que não veio de transferência corrente.

## 2. A fonte

**O que.** SICONFI, sistema do Tesouro Nacional onde estados e municípios publicam relatórios fiscais.

**Como.** A coleta usa a API pública:

`https://apidatalake.tesouro.gov.br/ords/siconfi/tt/`

- `entes`: lista de estados e municípios
- `rreo`: Relatório Resumido da Execução Orçamentária
- `rgf`: Relatório de Gestão Fiscal

**Por que.** A API devolve o mesmo conteúdo publicado pelo ente, em formato consultável. Não há planilha montada à mão e não há valor estimado.

Detalhe que derruba coleta: o Distrito Federal precisa ser consultado com esfera `E`. Com esfera `D`, a API devolve zero linha e não dá erro.

## 3. Camada bronze

**O que.** Cópia bruta de cada resposta da API.

**Como.** `src/bronze.py` grava um JSON por consulta, com a data e os parâmetros. Se o arquivo já existe, a próxima execução não baixa de novo. A API é chamada com pausa, novas tentativas e paginação.

**Por que.** Bronze é a prova do que foi publicado. Se a regra da prata mudar, dá para reprocessar sem nova coleta. Resposta vazia é salva como "não publicado". Falha de rede não é salva como ausência.

Os JSON brutos não entram no git. Para regenerar:

```powershell
python -m src.pipeline
```

## 4. Camada prata

**O que.** Uma tabela limpa, uma linha por estado e recorte, e outra por município.

**Como.** `src/silver_estados.py` e `src/silver_municipios.py` leem o bronze e escolhem contas específicas.

Regras:

- Receita e despesa usam o valor **realizado** até o bimestre. Previsão fica de fora.
- Receita corrente própria = receita corrente − transferências correntes.
- Transferência de capital fica em coluna separada.
- Operação de crédito é financiamento e fica separada.
- Resultado primário: acima da linha, **com RPPS**. A linha sem RPPS não é somada.
- Conta-pai não é somada com as filhas.
- Linha ausente vira `não informado`, nunca zero.
- DCL / RCL ajustada é recalculada com os dois valores publicados.

**Por que.** O SICONFI publica a conta total e o detalhe. Somar os dois conta o mesmo real duas vezes. E trocar ausência por zero faria um estado parecer menos endividado ou menos dependente do que o relatório permite dizer.

Arquivos:

- `data/silver/estados_fiscal_silver.csv`
- `data/silver/municipios_divida_silver.csv`

## 5. Camada ouro

**O que.** Rankings e variações prontos para o painel.

**Como.** `src/gold.py` ordena:

- estados por autonomia
- estados por dependência de transferências
- estados por DCL
- estados por DCL / RCL ajustada
- municípios: top 10 por DCL absoluta e top 10 por DCL / RCL ajustada

Também calcula a variação entre recortes comparáveis e a cobertura municipal.

**Por que.** Um índice único misturaria coisas diferentes. Um estado pode ser pouco dependente de transferência e, ainda assim, ter dívida alta. O top 10 municipal sem cobertura enganaria: município que não publicou sumiria da conta como se não devesse nada.

## 6. Períodos

**O que.** Anos fechados e um recorte parcial de 2026.

**Como.**

- Fechado: RREO do 6º bimestre e RGF do 3º quadrimestre, para 2024 e 2025.
- Parcial: RREO do 5º bimestre e RGF do 2º quadrimestre, para 2024, 2025 e 2026.
- Município semestral: 2º semestre em 2025 e 1º semestre em 2026.

**Por que.** Comparar janeiro–outubro de 2026 com janeiro–dezembro de 2025 misturaria calendários. 2026 aparece sempre marcado como parcial.

## 7. Limites de dívida

**O que.** A Lei de Responsabilidade Fiscal e as resoluções do Senado.

**Como.**

- Estados e DF: alerta em 180% e máximo em 200% da RCL ajustada.
- Municípios: alerta em 108% e máximo em 120% da RCL ajustada.

**Por que.** O percentual sozinho não diz se o ente passou do limite. O limite do estado não é o limite do município.

## 8. Saldo do Sul versus o restante do Brasil

**O que.** Uma conta separada, para a pergunta: separar Paraná, Santa Catarina e Rio Grande do Sul do restante do país funcionaria economicamente?

**Como.** O saldo parcial de cada UF é:

arrecadação federal da Receita Federal
− transferências obrigatórias do Tesouro
− FUNDEB de origem da União
− Bolsa Família
− benefícios do INSS

O Sul soma PR, SC e RS. O restante soma as outras 24 UFs, inclusive o DF.
O resultado aparece em reais, por habitante e, só em 2024, como percentual do PIB regional.

**Por que.** A pergunta pede um ponto de partida fiscal, não uma simulação de independência.
O saldo usa só valor publicado. Se um componente falta, o saldo fica não informado.

Cuidados que mudam a leitura:

- A Receita Federal registra muito imposto na sede da empresa, não onde a venda aconteceu.
- Transferências obrigatórias do Tesouro já estão líquidas da retenção do FUNDEB. O FUNDEB de origem da União entra à parte. ICMS, IPVA e ITCMD do FUNDEB ficam de fora, porque são estaduais.
- AEPS 2026 por UF não estava publicado. Sem INSS, o saldo de 2026 não é calculado.
- Royalties da ANP aparecem fora do saldo: os arquivos de 2024 e 2025 não trazem o DF, e 2026 não foi publicado.
- Folha federal por UF não entrou, porque não havia tabela oficial compacta.
- PIB por UF de 2025 e 2026 ainda não saiu. O percentual do PIB só é calculado para 2024.
- A conta não modela comércio, câmbio, dívida nem transição.

## 9. Painel

**O que.** Aplicativo Streamlit em português.

**Como.**

```powershell
streamlit run dashboard/app.py
```

Abas:

1. Dependência de transferências
2. Rankings dos estados
3. Dívida e limites legais
4. Top 10 municipal
5. Sul e o resto do Brasil
6. Metodologia e cuidados

**Por que.** O painel lê prata e ouro. Quem for avaliar o projeto consegue abrir o resultado sem esperar a API.

## 10. O que dizer na entrevista

1. A pergunta e a definição de receita corrente própria.
2. Por que só valor realizado entra.
3. Por que ausência não vira zero.
4. Por que as contas-pai não são somadas com as filhas.
5. Por que 2026 é parcial.
6. Por que o top 10 municipal vem com cobertura.
7. Por que dependência de transferência não é prova de má gestão.
8. Por que Bolsa Família não entra como gasto do estado.
9. Por que o saldo do Sul é um retrato estático, e não uma prova de que a separação funcionaria.

## 11. Limites deste estudo

- Os dados são os publicados no SICONFI. Retificação posterior muda o número.
- Não dá para saber de qual estado saiu o imposto que financiou a transferência.
- Município sem RGF fica fora do ranking e dentro da cobertura.
- No recorte municipal de 2026, o semestral vai até junho e o quadrimestral até agosto.
- O painel não mede qualidade do gasto, fila de saúde nem resultado de política pública.
- O saldo federal por UF não inclui gasto sem UF, folha federal, participação especial nem royalties do DF.
- Sede fiscal, comércio e transição ficam fora da conta do Sul.
