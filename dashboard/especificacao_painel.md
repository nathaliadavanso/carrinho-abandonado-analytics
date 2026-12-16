# Especificação do painel: Funil de Carrinho Abandonado

Ferramenta sugerida: **Data Studio (antigo Looker Studio)** ou **Power BI**. A especificação vale para as duas.

## Fontes de dados

| Fonte | Uso |
|---|---|
| `mart_cart_funnel` | Fonte principal (uma linha por lead, regra B). Os filtros da página atuam nela |
| `mart_dedup_rule_summary` e `mart_dedup_rule_decomposition` | Página de comparação das regras |
| `mart_data_quality_report` | Página de qualidade de dados |
| `mart_kpi_*` | Alternativa já agregada, caso queira um painel mais leve |

Dica: use `mart_cart_funnel` como fonte única da página de funil e calcule as taxas no próprio BI. Assim os filtros mudam KPIs e gráficos de forma consistente. As views `mart_kpi_*` não reagem a filtros de linha.

## Campos calculados

| Campo | Fórmula (conceito) |
|---|---|
| `converted_flag` | 1 se `is_converted` for verdadeiro, senão 0 |
| Taxa de conversão | soma de `converted_flag` ÷ contagem de `cart_id` |
| Receita recuperada | soma de `amount` onde `is_converted` for verdadeiro |
| Ticket médio | Receita recuperada ÷ soma de `converted_flag` |
| Dias médios até converter | média de `days_to_convert` onde `is_converted` for verdadeiro |
| % de vendas assistidas | vendas com `conversion_channel = 'assistida'` ÷ soma de `converted_flag` |

## Filtros (valem para a página 1)

Mês do carrinho (`cart_month`), perfil do lead, categoria do produto do carrinho, forma de pagamento, tipo de abandono, origem de tráfego, canal de conversão (assistida ou orgânica) e país.

## Página 1: Visão geral do funil

| Visual | Tipo | Campos | Pergunta que responde |
|---|---|---|---|
| Carrinhos únicos | Scorecard | contagem de `cart_id` | Quantos leads abandonaram o carrinho na janela? |
| Conversões | Scorecard | soma de `converted_flag` | Quantos voltaram e compraram? |
| Taxa de conversão | Scorecard | Taxa de conversão | Quanto do abandono se recupera? |
| Receita recuperada | Scorecard | Receita recuperada | Quanto isso vale em receita? |
| Ticket médio | Scorecard | Ticket médio | As vendas recuperadas são grandes ou pequenas? |
| Dias médios até converter | Scorecard | Dias médios | Em quanto tempo o lead decide? |
| Conversão por perfil do lead | Barras | `lead_profile` e Taxa de conversão | Qual perfil responde melhor? |
| Carrinhos e conversão por mês do carrinho | Colunas (carrinhos) e linha (taxa) | `cart_month` | A recuperação muda de um mês para outro? |
| Tempo até converter | Colunas | `days_bucket` e conversões | Em quantos dias a maioria compra? Define o ritmo do contato |
| Vendas por categoria de cupom | Barras empilhadas ou treemap | `coupon_category`, receita e conversões | Como as vendas recuperadas foram feitas? |
| % de vendas assistidas e receita assistida | Scorecards | campos calculados | O time comercial pesa mais em volume ou em receita? |

## Página 2: Motivos do abandono e oportunidades

| Visual | Tipo | Campos | Pergunta que responde |
|---|---|---|---|
| Recuperação: falha de pagamento x voluntário | Barras | `abandonment_type` e Taxa de conversão | Falha de pagamento recupera mais ou menos que desistência? |
| Recuperação por código de falha | Barras ordenadas | `payment_failure_code`, carrinhos e Taxa de conversão | Qual erro de pagamento vale priorizar? |
| Conversão por origem de tráfego | Barras ordenadas | `traffic_source` e Taxa de conversão | Quais canais trazem carrinhos que voltam? |
| Conversão por forma de pagamento | Barras | `payment_method` | Algum meio de pagamento perde mais leads? |
| Tabela de detalhe | Tabela com busca | `cart_created_at`, `lead_profile`, `cart_product`, `purchased_product`, `amount`, `coupon_category`, `days_to_convert` | Quais carrinhos e vendas compõem os números? (sem e-mail na tabela, para evitar expor dados pessoais) |

## Página 3: Regra de deduplicação (comparação A x B)

| Visual | Tipo | Campos | Pergunta que responde |
|---|---|---|---|
| Resumo das regras | Tabela com 2 linhas | `mart_dedup_rule_summary` | Quanto o número muda entre as regras? |
| Da regra A para a regra B | Cascata (waterfall) | `mart_dedup_rule_decomposition` | De onde vem a diferença: duplicidade removida ou vendas que apareciam? |
| Texto explicativo | Caixa de texto | Exemplos de datas dos dois efeitos | Por que um lead com vários carrinhos distorce a conta? |

Sugestão de cascata: conversões da regra A, menos vendas contadas mais de uma vez, mais vendas que só aparecem na regra B, menos vendas que só aparecem na regra A, igual às conversões da regra B.

## Página 4: Qualidade de dados

| Visual | Tipo | Campos | Pergunta que responde |
|---|---|---|---|
| Relatório de qualidade | Tabela | `mart_data_quality_report` | Quais problemas existiam nos dados brutos e quantos foram tratados? |
| Testes de consistência | Tabela com formatação condicional (verde para 0, vermelho para maior que 0) | resultado de `06_qualidade_e_testes.sql` | Os dados finais passam nas verificações? |

## Boas práticas de design

- Um título e uma pergunta de negócio por página.
- Cores consistentes por perfil do lead em todos os gráficos.
- Rodapé com a data de referência dos dados e o aviso de que são fictícios.
- Percentuais com uma casa decimal e valores monetários com separador de milhar.
