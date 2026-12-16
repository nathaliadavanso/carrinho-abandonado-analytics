# Cenário fictício

> Toda a empresa, os produtos, os clientes, os cupons e os valores deste projeto são inventados.

## A empresa

**Nimbus Learn** (nome inventado) é uma plataforma brasileira de cursos online para pessoas físicas. Ela vende:

- **Assinaturas**: plano mensal, planos anuais (básico, intermediário e premium) e plano premium bienal.
- **Cursos avulsos** e **bootcamps** de fim de semana.
- Materiais digitais de baixo valor (e-book) e vale-presente.
- Licenças corporativas (B2B), que ficam fora desta análise.

Parte das vendas é feita com **apoio do time comercial**: cupons de desconto gerados pelo vendedor, cadastro manual de alunos e renovações registradas manualmente. As demais vendas são **orgânicas**: com cupom de campanha de marketing, com cupom de convênio corporativo ou sem cupom.

## O problema

Quando uma pessoa abandona o carrinho, o time de CRM faz contato nos dias seguintes para recuperar a venda. A área comercial acompanha o resultado em duas fontes:

1. uma **planilha operacional**, usada no dia a dia;
2. um **dashboard**, usado nas reuniões de resultado.

As duas fontes foram construídas em momentos diferentes e **nunca mostram o mesmo número**. No fechamento do período, a diferença vira discussão sobre qual está certa e as lideranças perdem confiança nos dois.

## Por que os números divergem

Um mesmo lead pode criar vários carrinhos. Como a venda é ligada ao carrinho (a conversão de um carrinho é a primeira compra depois dele), **qual carrinho representa o lead** muda se a venda aparece, onde aparece e quantas vezes. Cada fonte escolhia o carrinho de um jeito.

## Pergunta de negócio

1. Quantos carrinhos únicos foram abandonados nos últimos 45 dias, quantos converteram, em quanto tempo e por qual canal (venda assistida ou orgânica)?
2. Qual regra de deduplicação entrega um número confiável e igual em todas as fontes, e qual o impacto de adotá-la?
3. Onde estão as maiores oportunidades de recuperação: por perfil do lead, motivo do abandono, origem de tráfego e forma de pagamento?

## Escopo e definições

| Termo | Definição usada no projeto |
|---|---|
| Janela | 45 dias (parâmetro em `sql/00_parametros.sql`) |
| Carrinho abandonado | Carrinho não aprovado, criado dentro da janela, com e-mail e telefone válidos, de produto B2C e de pessoa física |
| Conversão | Primeira compra válida depois do carrinho, em até 45 dias, ligada ao carrinho pelo e-mail |
| Perfil do lead | `cliente_ativo` (acesso vigente), `ex_cliente` (já comprou, sem acesso vigente) ou `novo_lead` (nunca comprou), no momento do abandono |
| Venda assistida | Venda com apoio do time comercial: assinatura mensal, desconto negociado pelo vendedor e cadastro manual. Renovação manual **não** conta, pois é renovação e não um cliente novo |
| Regra A | 1 carrinho por e-mail **por mês**, o mais recente do mês |
| Regra B | 1 carrinho por e-mail na janela, o mais **antigo** |
