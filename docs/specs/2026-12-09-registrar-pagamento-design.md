# Registrar pagamento (parcial, entre quaisquer participantes)

Data: 2026-12-09 · Branch: `feat/registrar-pagamento`

## Objetivo

Hoje só dá para quitar uma dívida sugerida pelo app, e pelo valor exato
(`pay_debt`). Quando alguém já pagou parte do que deve ("Lara deve 150 a João, mas
já tinha pago 60"), não há como registrar. Esta feature permite registrar um
pagamento de qualquer valor, entre quaisquer dois participantes, dentro do que a
pessoa deve.

Sem migração: `Payment` já tem `note` e `paid_at`, e os saldos já descontam os
pagamentos.

## Decisões

| Tema | Decisão |
|---|---|
| Pares | Quaisquer dois participantes ativos, não só os pares sugeridos pela simplificação |
| Limite | Não pode pagar mais do que deve: teto = menor entre a dívida de quem paga e o crédito de quem recebe (saldos atuais, já com pagamentos) |
| Quem registra | Criador: qualquer par. Demais participantes ativos: só pagamentos em que são quem pagou ou quem recebeu |
| Desfazer | `_can_undo_payment` passa a aceitar também quem registrou (`created_by`). Quem só recebeu continua sem desfazer o que outro registrou (decisão anterior, coberta por `UndoPaymentTests`) |
| Onde | Página própria, aberta por "Registrar pagamento" na seção "Minhas dívidas" |

O teto pelo crédito de quem recebe segue a mesma regra de `_prune_orphan_payments`:
um acerto só empurra cada pessoa em direção ao zero, nunca para o outro lado.

## Rota

| Método | Caminho | Nome | Acesso |
|---|---|---|---|
| GET/POST | `groups/<g>/pagamentos/novo/` | `register_payment` | `@login_required`, grupo via `_sidebar_groups_qs` (fora: 404) |

Criador do grupo ou participante ativo (`_my_participant`). Criador que saiu e não é
mais participante continua podendo, como no resto do app.

## Formulário

- **Quem pagou** / **Quem recebeu**: `select` com participantes ativos; cada opção
  mostra o saldo ("Lara · deve R$ 150,00", "João · recebe R$ 200,00",
  "Bia · em dia"). Quem não é o criador vem com "quem pagou" = ele mesmo.
- **Valor**: com vírgula, o ponto é milhar (`1.234,56`). Sem vírgula, o ponto só é
  milhar em grupos de três (`1.000`); senão é decimal (`10.50` = R$ 10,50, teclado do
  celular). Até 8 dígitos inteiros; expoente, sinal, NaN e Infinity recusados.
- **Data** (`paid_at`): padrão hoje; não aceita data futura.
- **Observação** (`note`): opcional, até 255 caracteres.

## Validação (POST)

Dentro de `transaction.atomic()`, com o `Group` travado (`select_for_update`) para
dois registros simultâneos não estourarem o teto:

1. pagador e recebedor ativos no grupo e diferentes;
2. quem não é o criador é um dos dois;
3. valor válido, > 0, com no máximo 2 casas;
4. data válida e não futura;
5. pagador com dívida (`saldo < -0,01`), recebedor com crédito (`saldo > 0,01`),
   a mesma régua de `_calculate_settlements`;
6. valor ≤ `min(-saldo_pagador, saldo_recebedor)`.

Erro: a página volta com os valores digitados e a mensagem ("O máximo para esse
pagamento é R$ 90,00.", "João não tem nada a receber no momento.").

Sucesso: cria `Payment(created_by=user, paid_at, note)`, mensagem
"Pagamento de R$ 60,00 de Lara para João registrado." e volta para o grupo.

## Ajustes no que existe

- `_can_undo_payment`: + `payment.created_by_id == user.id`.
- Aba "Quitadas": data passa a ser `paid_at` (antigos têm `paid_at` = criação),
  ordenada por ela, e mostra a observação, se houver.
- Link "só para ver": data e ordem por `paid_at`; a observação não aparece.
- `pay_debt` e o cálculo de saldos ficam como estão.

## Testes (`rachais/test_registrar_pagamento.py`)

- parcial reduz a dívida (150 → 90) e grava `created_by`, `paid_at`, `note`;
- pagamento para alguém fora do par sugerido;
- acima do teto recusado (pela dívida de quem paga e pelo crédito de quem recebe);
- pagador sem dívida recusado;
- não-criador registra como pagador e como recebedor; entre outros dois, recusado;
- fora do grupo: 404; participante que saiu, mesma pessoa, valor inválido, data
  futura: recusados;
- quem registrou desfaz; a página mostra os saldos.
