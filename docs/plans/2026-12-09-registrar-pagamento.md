# Plano: registrar pagamento parcial

Spec: `docs/specs/2026-12-09-registrar-pagamento-design.md`
Branch: `feat/registrar-pagamento`

Cada tarefa: teste que falha → código → `python manage.py test rachais.test_registrar_pagamento`
→ commit. Sem migração.

## Base dos testes

`rachais/test_registrar_pagamento.py`, classe `PagamentoBase(TestCase)`:

- Grupo **gerenciado** "Viagem" do `dono` (via `create_group`), com Lara e Caio
  avulsos (`add_participant`) e a `bia` (usuária) por `Participant.objects.create`.
- Despesa "Hotel" R$ 300 paga pelo dono, por valores: Lara 150, dono 150.
  "Jantar" R$ 100 paga pela Bia, por valores: Caio 100.
  Saldos: dono +150, Lara −150, Bia +100, Caio −100.

## Tarefas

### 1. Registrar (POST) com validação
- Testes: parcial 60 (Lara → dono) deixa Lara em −90; Lara → Bia (par fora da
  sugestão) aceito até 100; 151 para o dono recusado ("máximo"); Bia como pagadora
  recusada (sem dívida); mesma pessoa; valor inválido/zero; data futura; participante
  que saiu; fora do grupo 404.
- Permissões: Bia (não criadora) registra "Caio me pagou 50" (recebedora); Bia não
  registra Lara → dono.
- `views.py`: `_parse_payment_form(request, people)` → `(dados, erro)`;
  `_payment_limit(balances, payer, receiver)` → `(teto, erro)`; view
  `register_payment`; rota em `urls.py`.

### 2. Página (GET) e template
- Testes: GET mostra saldos nas opções; não-criador vem com ele como pagador; link
  "Registrar pagamento" no grupo.
- `register_payment.html` no padrão de `include_in_expenses.html` + `amount-box`.

### 3. Desfazer e "Quitadas"
- Testes: quem registrou (recebedor) desfaz; "Quitadas" mostra `paid_at` e a nota.
- `_can_undo_payment` + `created_by`; template `group_detail.html`.

### 4. Verificação
- Suíte de unidade/integração (sem E2E), checagem no navegador (claro e escuro),
  revisão com o agente code-reviewer.
