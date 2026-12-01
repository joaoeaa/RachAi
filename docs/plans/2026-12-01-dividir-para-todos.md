# Plano: incluir quem entrou depois nas despesas antigas

Spec: `docs/specs/2026-12-01-dividir-para-todos-design.md`
Branch: `feat/dividir-para-todos`

Cada tarefa: teste que falha → código → `python manage.py test rachais.test_dividir_para_todos`
→ commit. Sem migração.

## Base dos testes

`rachais/test_dividir_para_todos.py`, classe `IncluirBase(TestCase)`:

- Grupo **colaborativo** "Casa" criado pelo `dono` (via `create_group`), com a `ana`
  (usuária) entrando por `Participant.objects.create`.
- Despesas criadas por `add_expense` (rota real): "Mercado" R$ 90 paga pelo dono,
  dividida igual entre dono e Ana; "Luz" R$ 60 paga pela Ana, igual entre os dois;
  "Aluguel" R$ 100 por valores (`UNEQUAL_VALUE`) paga pelo dono.
- Depois entra a `bia` (usuária). Helper `_url(pessoa=None)` monta a rota com
  `?pessoa=`.

## Tarefas

### 1. Elegibilidade e página (GET)
- Testes `IncluirPaginaTests`:
  - dono abre `?pessoa=bia`: lista "Mercado" e "Luz" marcadas; "Aluguel" aparece
    desabilitada com "Edite a despesa para incluir";
  - Ana (não dona) vê só "Luz" (a que pagou);
  - sem `pessoa`: pré-seleciona a Bia;
  - usuário fora do grupo: 404; `pessoa` removida (`left_at`), de outro grupo ou
    inexistente: 404;
  - todos já em todas as despesas: "Não há despesas para incluir ninguém".
- Em `views.py`:
  - `_includable(group, expenses, splits_by_expense, user)` → dict
    `{participant_id: {"eligible": [...], "blocked": [...]}}` para participantes
    ativos que faltam em despesas que `user` pode editar (`_can_edit_expense`);
    `eligible` = `EQUAL`, `blocked` = valor/porcentagem. Função pura sobre dados já
    carregados (reusada na tarefa 3).
  - `_inclusion_preview(expense, splits, person)` → "Ana e Caio · R$ 45,00 cada → com
    Bia · R$ 30,00 cada" (usa `_join_names`, `brl`, `_splits_equal`).
  - View `include_in_expenses` (`@login_required`, grupo via `_sidebar_groups_qs`).
- URL `groups/<int:group_id>/incluir-nas-antigas/`, nome `include_in_expenses`.
- Template `include_in_expenses.html` no layout de `add_expense.html`: formulário GET
  com `select name="pessoa"` + "Ver despesas"; formulário POST com checkboxes
  `expenses`, aviso de acertos, "Incluir nas despesas marcadas" e "Cancelar".
- Commit: `feat: página para incluir quem entrou depois nas despesas antigas`

### 2. Incluir (POST)
- Testes `IncluirSalvarTests`:
  - dono inclui Bia em "Mercado" e "Luz": Mercado vira 3 × R$ 30, Luz 3 × R$ 20;
    pagadores não mudam; mensagem "Bia entrou em 2 despesas.";
  - R$ 100 entre 2 → 3: soma dos `amount_owed` = 100,00 (centavo com o primeiro);
  - só "Mercado" marcada: "Luz" intacta; mensagem no singular;
  - id do "Aluguel" (por valores), de despesa onde a Bia já está e de despesa de
    outro grupo: ignorados;
  - Ana tenta incluir na "Mercado" (paga pelo dono): ignorada;
  - nada válido marcado: status 200, "Marque pelo menos uma despesa.", nada muda;
  - acerto sem lastro: na base a Ana deve R$ 65 ao dono (−45 + 30 − 50) e quita;
    incluir a Bia em "Mercado" e "Luz" baixa a dívida dela para R$ 40 → o
    pagamento é desfeito e aparece a mensagem de `_warn_about_pruned_payments`.
- View: no POST, `transaction.atomic()`, `group.expenses.select_for_update()
  .filter(pk__in=ids)`, recalcula elegibilidade com as divisões atuais, para cada
  uma `_splits_equal(amount, sorted(pessoas + [P], key=id))`, apaga e regrava os
  `ExpenseSplit`; depois `_prune_orphan_payments(group)`. Ids não numéricos
  ignorados.
- Commit: `feat: incluir quem entrou depois nas despesas marcadas`

### 3. Link na página do grupo
- Testes `IncluirLinkTests`: com a Bia fora de despesas que o usuário edita, o link
  `include_in_expenses` aparece; quando todos estão em tudo (ou só faltam em
  despesas que o usuário não pode editar), não aparece. Sem queries extras por
  despesa (`assertNumQueries` não; basta reusar `board.all_splits`).
- `group_detail` usa `_includable` com as divisões de `board.all_splits` e o
  `can_edit` já calculado; contexto `can_include_late`.
- `group_detail.html`: link "Incluir quem entrou depois" no `section-head` de
  "Despesas", ao lado de "Adicionar".
- Commit: `feat: link para incluir quem entrou depois na página do grupo`

### 4. Acabamento (JS + CSS)
- `app.js`: `select[data-autosubmit]` envia o formulário GET ao mudar (o botão "Ver
  despesas" continua para quem está sem JS).
- `app.css`: lista de despesas com checkbox, item desabilitado e prévia "→", só com
  tokens de `:root`, conferindo `[data-theme="dark"]`.
- Commit: `feat: acabamento da tela de incluir nas despesas antigas`

### 5. Verificação final
- Classes `TestCase` de `rachais/tests.py` + `rachais.test_*`, `makemigrations --check
  --dry-run`, `manage.py check` (suíte completa com Selenium em segundo plano, se o
  chromedriver rodar).
- App local + Playwright: fluxo completo como dono e como participante comum,
  390 px, modo escuro, sem JS no select. Apagar `.playwright-mcp/` ao terminar.
- Agente code-reviewer e security-reviewer (rota nova que altera dados), corrigir o
  que for real, rebase na `main`.
