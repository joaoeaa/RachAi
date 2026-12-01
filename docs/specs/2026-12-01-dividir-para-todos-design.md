# Dividir para todos (incluir quem entrou depois)

Data: 2026-12-01 · Branch: `feat/dividir-para-todos`

## Objetivo

A divisão é gravada na hora em `ExpenseSplit`, então quem entra no grupo depois não
entra nas despesas já lançadas. Hoje dá para corrigir editando despesa por despesa.
Esta feature faz isso em lote: escolher uma pessoa e incluí-la de uma vez nas
despesas antigas divididas igualmente.

## Decisões

| Tema | Decisão |
|---|---|
| Onde | Página própria do grupo, aberta por um link na seção "Despesas" |
| Quais despesas | Só as divididas igualmente (`split_method == "EQUAL"`); as por valor ou porcentagem aparecem desabilitadas, com "edite a despesa para incluir" |
| Quem pode | Quem pode editar cada despesa (`_can_edit_expense`): o criador vê todas, os demais só as que pagaram |
| Seleção | Despesas elegíveis vêm todas marcadas; desmarca-se o que foi exclusão de propósito |
| Acertos | Igual à edição: aviso antes de confirmar; ao salvar, roda `_prune_orphan_payments` e avisa quantos foram desfeitos |

Sem `joined_at`: o app não sabe quando a pessoa entrou, então a lista mostra toda
despesa elegível sem ela, com data e divisão atual para quem decide.

## Elegibilidade

Despesa elegível para a pessoa `P` e o usuário `U`:

- é do grupo e `split_method == "EQUAL"`;
- `_can_edit_expense(group, expense, U)`;
- `P` não está em `expense.splits`.

`P` precisa ser participante ativo (`left_at` nulo) do grupo.

Despesa por valor/porcentagem que `U` pode editar e onde `P` falta: listada
desabilitada, não processada.

Despesa igual com alguém que já saiu do grupo (`left_at`) na divisão: também
desabilitada ("Caio já saiu do grupo. Edite a despesa para incluir."). Redividir
daria saldo a quem saiu com saldo zero, e em grupo colaborativo essa pessoa nem vê
mais o grupo. Decisão tomada na revisão de código.

## Rota

| Método | Caminho | Nome | Acesso |
|---|---|---|---|
| GET/POST | `groups/<g>/incluir-nas-antigas/` | `include_in_expenses` | `@login_required`, grupo via `_sidebar_groups_qs` |

- GET `?pessoa=<id>`: mostra a lista dessa pessoa. Sem `pessoa`, pré-seleciona a
  primeira pessoa com despesas elegíveis. `pessoa` inválida, inativa ou de outro
  grupo: 404.
- Nenhuma pessoa com despesa elegível: a página diz que não há nada a incluir.
- POST: `pessoa` + `expenses` (múltiplo, ids).

## Ao salvar (POST)

1. `transaction.atomic()`; despesas do grupo com ids enviados, travadas com
   `select_for_update()`.
2. Mantém só as que continuam elegíveis (regra acima, conferida de novo dentro da
   transação). Ids de outro grupo ou inelegíveis são ignorados.
3. Nenhuma sobrou: erro "Marque pelo menos uma despesa." e a tela volta (status 200).
4. Para cada uma: `pessoas = participantes atuais da divisão + P`, ordenados por id;
   `_splits_equal(expense.amount, pessoas)`; apaga e regrava os `ExpenseSplit`.
   Pagadores (`paid_by`, `ExpensePayer`) não mudam.
5. `_prune_orphan_payments(group)`.
6. Mensagens: "Bia entrou em 4 despesas." (singular para 1) e
   `_warn_about_pruned_payments`. Redireciona para a página do grupo.

## Telas

**Página do grupo** (`group_detail.html`): no `section-head` de "Despesas", link
"Incluir quem entrou depois" ao lado de "Adicionar", só quando o usuário tem ao menos
uma despesa elegível para algum participante ativo. Calculado em `group_detail` a
partir das divisões que `_group_board` já carrega (sem query por despesa).

**Página nova** (`include_in_expenses.html`, mesmo layout de `add_expense.html`):

- Formulário GET com `select` "Quem entrou depois?" (participantes ativos com
  despesas elegíveis) e botão "Ver despesas"; com JS, troca ao mudar o select.
- Lista de despesas com checkbox: descrição, data, valor e
  "Ana e Caio · R$ 45,00 cada → com Bia · R$ 30,00 cada".
- Desabilitadas (valor/porcentagem): sem checkbox ativo, com
  "Dividida por valores. Edite a despesa para incluir." e link para editar.
- Aviso: "Acertos já registrados podem ser desfeitos se ficarem sem dívida."
- Botão "Incluir nas despesas marcadas" e "Cancelar" (volta ao grupo).
- Celular (390 px), claro e escuro, só tokens de `:root`.

O link "só para ver" (`shared_group`) não muda.

## Fora do escopo

Despesas por valor/porcentagem, data de entrada (`joined_at`), oferecer a inclusão
automaticamente quando alguém entra, acertos (`Payment`).

## Testes

Arquivo `rachais/test_dividir_para_todos.py`, no padrão de `rachais/tests.py`
(`create_user` + `force_login` + posts nas rotas reais), escritos antes do código:

- R$ 90 de 3 pessoas passa a 4 (R$ 22,50 cada); R$ 100 entre 3 → centavos somam o
  total.
- Despesa não marcada e despesa por valor ficam intactas mesmo se o id for enviado.
- Participante comum só vê e altera despesas que pagou; criador vê todas.
- Usuário de fora do grupo: 404. Pessoa removida (`left_at`) ou de outro grupo: 404.
- Id de despesa de outro grupo é ignorado.
- POST sem despesas válidas: erro, nada muda.
- Acerto que fica sem dívida é desfeito e a mensagem aparece.
- Link na página do grupo: aparece só quando há algo elegível.

Verificação manual: `manage.py check`, `makemigrations --check` (não deve haver
migração), app local via Playwright (fluxo completo, 390 px, modo escuro).
