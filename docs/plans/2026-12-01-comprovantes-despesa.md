# Plano: comprovantes nas despesas

Spec: `docs/specs/2026-12-01-comprovantes-despesa-design.md`
Branch: `feat/comprovantes-despesa`

Cada tarefa: teste que falha → código → `python manage.py test rachais.tests.<Classe>` → commit.
Testes de imagem usam bytes crus com a assinatura certa (sem Pillow): o servidor só
lê o cabeçalho, não decodifica.

## Desvio proposto do spec

Remover uma imagem já salva **dentro do formulário de edição** com POST imediato
exige um `<form>` fora do formulário principal e descarta o que a pessoa já tinha
editado. Proposta: o × da imagem salva marca um checkbox `remove_attachments` e a
remoção acontece ao clicar em "Salvar despesa", na mesma transação. Com isso a
rota `POST .../anexos/<a>/remover/` deixa de existir (menos uma rota para proteger).
A permissão continua a mesma: só quem pode editar a despesa chega nesse formulário.

## Tarefas

### 1. Modelo e migração — `chore`/`feat`
- Teste `AttachmentModelTests`: apagar a despesa apaga os anexos; `related_name="attachments"`.
- `ExpenseAttachment` em `rachais/models.py` (campos do spec), constantes
  `MAX_ATTACHMENTS = 3`, `MAX_ATTACHMENT_BYTES = 2 * 1024 * 1024`.
- `python manage.py makemigrations rachais` → `0014_expenseattachment.py`.
- Registrar no admin sem o campo `content` na listagem.
- Commit: `feat: modelo de comprovante da despesa`

### 2. Validação dos arquivos
- Teste `AttachmentValidationTests` sobre uma função pura
  `_read_attachments(files, already_saved)` em `views.py` → `(lista, erro)`:
  aceita JPEG/PNG/WebP; recusa texto com nome `.jpg`, vazio, > 2 MB, e quando
  `already_saved + len(files) > 3`. Mensagens em português no tom do app.
- `_sniff_image_type(head_bytes)` devolve o `content_type` ou `None`.
- Commit: `feat: validação dos comprovantes`

### 3. Salvar junto com a despesa
- Teste `ExpenseAttachmentFormTests` (via `self.client.post`, multipart):
  - criar despesa com 2 imagens → 2 anexos, `uploaded_by` = usuário;
  - imagem inválida → despesa não criada, mensagem de erro, status 200;
  - editar com 2 salvos + 2 novos → erro, nada muda;
  - editar marcando `remove_attachments` de 1 salvo + 1 novo → fica com 2;
  - `remove_attachments` com id de anexo de outra despesa é ignorado.
- `_parse_expense_form` passa a ler `request.FILES.getlist("attachments")` e
  `remove_attachments` (só ids da própria despesa); `_save_expense` grava/remove
  dentro do `transaction.atomic()` existente.
- `add_expense.html`: `enctype="multipart/form-data"`. Como o navegador não
  repreenche `<input type=file>` depois de um erro, a mensagem de erro de anexo diz
  para escolher as imagens de novo.
- Commit: `feat: anexar comprovantes ao salvar a despesa`

### 4. Rotas de leitura
- Teste `AttachmentViewTests`:
  - participante → 200, `Content-Type` certo, cabeçalhos `Cache-Control: private`,
    `nosniff`, `noindex`;
  - sem login → redireciona para login;
  - usuário de outro grupo → 404; anexo de outra despesa/grupo na URL → 404;
  - link: token certo → 200; token trocado com `regenerate_share_token` → 404;
    anexo de outro grupo → 404.
- Views `expense_attachment` (`@login_required`, grupo via `_sidebar_groups_qs`) e
  `shared_attachment` (sem login, `share_token`), helper comum
  `_attachment_response(att)`.
- URLs `groups/<int:group_id>/expenses/<int:expense_id>/anexos/<int:attachment_id>/`
  e `ver/<str:token>/anexos/<int:attachment_id>/`.
- Commit: `feat: rotas para abrir os comprovantes`

### 5. Lista de despesas sem carregar bytes
- Teste: `group_detail` e `shared_group` mostram o contador de anexos; a query de
  anexos não seleciona a coluna `content` (checar `connection.queries` com
  `CaptureQueriesContext`).
- `_group_board` busca `ExpenseAttachment.objects.filter(expense__in=expenses)
  .defer("content").order_by("id")` e pendura `e.attachment_list`.
- Templates: clipe + quantidade em `.expense-foot`; botão abre `<dialog>` com as
  imagens em `data-src` (URL de membro em `group_detail`, URL do link em
  `shared_group`).
- Commit: `feat: mostrar comprovantes na lista de despesas`

### 6. Formulário: escolher, prévia e compressão (JS + CSS)
- `add_expense.html`: bloco "Comprovantes (opcional)", input `attachments`
  (`accept="image/jpeg,image/png,image/webp,image/*" multiple`), miniaturas das
  salvas com × (checkbox `remove_attachments`).
- `app.js`: lista própria de arquivos escolhidos (o input substitui a seleção a cada
  escolha), compressão por `<canvas>` (lado ≤ 1600 px, JPEG 0,8) e reconstrução do
  input com `DataTransfer`; miniaturas com `URL.createObjectURL`; esconde o botão ao
  chegar a 3. Sem JS o input simples continua funcionando (o servidor valida).
- `app.js`: diálogo de comprovantes da lista (troca `data-src` → `src` ao abrir,
  setas anterior/próxima).
- `app.css`: estilos de miniatura, clipe e diálogo, nos tokens existentes,
  claro e escuro.
- Commit: `feat: prévia e compressão dos comprovantes no navegador`

### 7. Verificação final
- `python manage.py test rachais` (os E2E com Selenium precisam do chromedriver;
  se não rodarem aqui, digo isso), `makemigrations --check --dry-run`,
  `manage.py check`.
- App local + Playwright: anexar print grande (conferir tamanho enviado < ~500 KB),
  limite de 3, remover na edição, diálogo na lista, link "só para ver", 390 px de
  largura, modo escuro.
- Agente code-reviewer e security-reviewer (rotas novas + upload), corrigir o que
  for real, rebase na `main`.
- Registrar o que não deu para verificar: limite da Vercel e uso do Neon.
