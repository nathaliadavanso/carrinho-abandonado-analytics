# Funil de carrinho abandonado: uma regra única para números que batem

> **Aviso: todos os dados deste repositório são fictícios.** A empresa, os produtos, os clientes, os cupons e os valores foram inventados e gerados por código com seed fixa. Nenhum número aqui representa uma empresa real.

## Contexto

A **Nimbus Learn** (empresa inventada) é uma plataforma de cursos online. Quando alguém abandona o carrinho, o time de CRM tenta recuperar a venda. O resultado é acompanhado em duas fontes, uma planilha operacional e um dashboard, que **nunca mostravam o mesmo número**.

A causa estava na forma de lidar com leads que têm mais de um carrinho. Como a venda é ligada ao carrinho (a conversão de um carrinho é a primeira compra depois dele), escolher qual carrinho representa o lead muda se a venda aparece, onde aparece e quantas vezes.

Mais detalhes do cenário em [`docs/cenario.md`](docs/cenario.md).

## Pergunta de negócio

1. Quantos carrinhos únicos foram abandonados nos últimos 45 dias, quantos converteram, em quanto tempo e por qual canal?
2. Qual regra de deduplicação dá um número confiável e igual em todas as fontes, e qual o impacto de adotá-la?
3. Onde estão as maiores oportunidades de recuperação (perfil do lead, motivo do abandono, origem de tráfego, forma de pagamento)?

## Dados

Dados **100% fictícios**, gerados por [`src/generate_fake_data.py`](src/generate_fake_data.py) (pandas e numpy, `seed = 42`). Cinco tabelas: clientes, produtos, carrinhos, pedidos e parcelas de assinatura mensal. A estrutura lógica imita um e-commerce de cursos (clientes com vários carrinhos, vendas ligadas a carrinhos, perfis de cliente, cupons e vendas assistidas).

O gerador injeta **problemas de qualidade de propósito** (duplicatas, nulos, variações de texto, e-mails de teste, telefones inválidos) para demonstrar o tratamento. Dicionário completo em [`docs/dicionario_de_dados.md`](docs/dicionario_de_dados.md).

## Metodologia

O modelo segue camadas em SQL padrão BigQuery, todas em CTEs comentadas:

| Camada | Arquivo | O que faz |
|---|---|---|
| Parâmetros | `sql/00_parametros.sql` | Data de referência e janela (45 dias) em um só lugar |
| Staging | `sql/01_staging.sql` | Limpeza e padronização, sem regra de negócio |
| Histórico de pedidos | `sql/02_historico_pedidos.sql` | Compras válidas e classificação da origem da venda |
| Base de carrinhos | `sql/03_base_carrinhos.sql` | Escopo, perfil do lead, conversão e as duas regras de deduplicação |
| Comparação de regras | `sql/04_comparacao_regras_dedup.sql` | Impacto de cada regra e decomposição da diferença |
| KPIs | `sql/05_kpis_funil.sql` | Views agregadas para o dashboard |
| Qualidade e testes | `sql/06_qualidade_e_testes.sql` | Relatório de qualidade e testes de consistência |

**Decisões de modelagem**

- **Perfil do lead no momento do abandono**: cliente ativo, ex-cliente ou novo lead, calculado com a data do carrinho (e não com o status de hoje).
- **Conversão**: primeira compra válida depois do carrinho, em até 45 dias, ligada pelo e-mail.
- **Origem da venda**: o campo de cupom fica vazio em assinatura mensal, cadastro manual e renovação manual. Classificar só por ele joga tudo isso em "sem cupom". A classificação usa também a observação do pedido, o vínculo com a assinatura mensal e o pedido anterior.
- **Renovação manual** não conta como venda assistida, porque é renovação e não cliente novo.
- **Duas regras de deduplicação em competição**:
  - Regra A: 1 carrinho por e-mail por mês (o mais recente do mês).
  - Regra B: 1 carrinho por e-mail na janela (o mais antigo). É a regra adotada.

**Validação**

1. Um pipeline independente em pandas ([`src/reference_pipeline.py`](src/reference_pipeline.py)) reimplementa a mesma lógica.
2. [`tests/validate_sql_duckdb.py`](tests/validate_sql_duckdb.py) transpila as queries de BigQuery para DuckDB, executa e compara cada número com o pandas. Também roda 8 testes de consistência (todos com zero linhas com falha).
3. Prática de deploy: toda mudança de view é testada antes como `SELECT`, e só publicada depois de conferir os números.

## Tratamento de dados

Relatório gerado por `mart_data_quality_report` nos dados fictícios:

| Problema | Ocorrências | Tratamento |
|---|---|---|
| Carrinhos com `cart_id` duplicado | 147 de 16.447 linhas (0,9%) | `ROW_NUMBER` por `cart_id` |
| E-mail do carrinho com maiúscula ou espaço | 569 | `LOWER(TRIM())` |
| E-mail do carrinho nulo | 73 | Fora da base (sem como ligar à compra) |
| E-mails internos e de teste | 161 | Flag e exclusão |
| Telefone nulo, truncado ou fora do padrão | 1.609 (9,8%) | Só dígitos, remoção do DDI, validação por tamanho |
| Forma de pagamento escrita de várias formas | 2.772 | Mapeamento para 3 valores padrão e `unknown` |
| Pedidos duplicados | 98 | `ROW_NUMBER` por `order_id` |
| Pedidos sem e-mail | 69 | Recuperados pelo cadastro do cliente |
| Plano mensal sem vínculo de assinatura | 90 | Limitação documentada: cai em "Sem cupom" |

## Principais insights

> Baseados nos **dados fictícios**. Servem para mostrar como a análise é lida, não para tirar conclusões sobre o mundo real. Valores em R$ fictícios, janela de 45 dias até a data de referência.

1. **A regra de deduplicação muda o número.** A regra A mostra 620 conversões, mas só 615 vendas distintas (5 contadas duas vezes). Além disso, **78 vendas não aparecem em nenhuma linha**: são leads que compraram e depois criaram outro carrinho no mesmo mês, e a regra A guarda só o último carrinho, que vem depois da compra. A regra B chega a 693 conversões e R$ 327.910,51, contra R$ 293.117,15 na regra A (+11,9% de receita). Nos dados fictícios, o efeito de "venda que some" é bem maior que o de duplicidade.
2. **Funil geral (regra B):** 4.759 carrinhos únicos, 693 conversões, taxa de 14,6%, ticket médio de R$ 473,18.
3. **Perfil importa:** ex-clientes convertem 21,2%, novos leads 14,0% e clientes ativos 6,7%.
4. **A janela de contato é curta:** 51,7% das conversões acontecem em até 1 dia, 80,4% em até 7 dias e só 1,4% depois de 30 dias.
5. **Falha de pagamento recupera mais que desistência:** 18,3% contra 13,7%. Entre os códigos de falha com mais volume, Pix expirado recupera 23,0% (165 carrinhos) e saldo insuficiente só 8,3% (96 carrinhos). Os grupos são pequenos, então vale tratar como direção e não como conclusão.
6. **Mídia paga converte menos:** carrinhos de mídia social paga convertem 11,7% e os de busca paga 12,5%, contra 16,4% do e-mail e 16,3% da busca orgânica.
7. **Vendas assistidas pesam em volume, não em receita:** 23,4% das vendas, mas 12,9% da receita, porque o plano mensal (85 das 162 vendas assistidas) tem ticket baixo.
8. **Renovação manual fora das assistidas:** 7 vendas, que ficariam infladas se contadas como venda de cliente novo.

## Ferramentas

SQL padrão BigQuery, Python (pandas, numpy), DuckDB e sqlglot (validação), Data Studio (antigo Looker Studio) ou Power BI (dashboard, especificado em [`dashboard/especificacao_painel.md`](dashboard/especificacao_painel.md)).

## Como reproduzir

```bash
# 1) Ambiente
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2) Dados fictícios (data/raw) e pipeline de referência (data/processed e reports/summary.json)
python src/generate_fake_data.py
python src/reference_pipeline.py

# 3) Conferir que o SQL gera os mesmos números do pandas (sem BigQuery)
python tests/validate_sql_duckdb.py
```

Para rodar no BigQuery:

```bash
# Cria o dataset ecommerce_demo e carrega os CSVs como tabelas raw_*
PROJECT_ID=seu-projeto ./scripts/load_to_bigquery.sh
```

Depois execute os arquivos de `sql/` na ordem (`00` a `06`). Antes de publicar cada view, rode o `SELECT` interno e confira os números.

## Estrutura do repositório

```
carrinho-abandonado-analytics/
├── README.md
├── requirements.txt
├── .gitignore
├── data/
│   ├── raw/                  # gerado por src/generate_fake_data.py
│   └── processed/            # gerado por src/reference_pipeline.py
├── docs/
│   ├── cenario.md
│   └── dicionario_de_dados.md
├── dashboard/
│   └── especificacao_painel.md
├── reports/
│   └── summary.json          # métricas do pipeline de referência
├── scripts/
│   └── load_to_bigquery.sh
├── sql/
│   ├── 00_parametros.sql
│   ├── 01_staging.sql
│   ├── 02_historico_pedidos.sql
│   ├── 03_base_carrinhos.sql
│   ├── 04_comparacao_regras_dedup.sql
│   ├── 05_kpis_funil.sql
│   └── 06_qualidade_e_testes.sql
├── src/
│   ├── generate_fake_data.py
│   └── reference_pipeline.py
└── tests/
    └── validate_sql_duckdb.py
```

## Limitações e próximos passos

- As queries foram validadas em DuckDB (transpiladas de BigQuery). Antes de uso em produção, execute-as no BigQuery.
- A janela móvel faz o carrinho mais antigo de um lead sair da janela com o tempo, e o lead passa a aparecer pelo carrinho seguinte. Uma versão com snapshots mensais fechados daria números estáveis para fechamento.
- A regra B atribui a venda ao primeiro carrinho. Uma alternativa a testar é partir da venda e ligá-la ao primeiro carrinho dos dias anteriores à compra.
