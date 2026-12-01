# RachAi

App Django para rachar despesas em grupo. Complementa o `~/.claude/CLAUDE.md` global.

## Stack e hospedagem
- Django 5.2, um app só (`rachais/`), templates server-side, JS em `assets/js/app.js`
  (um IIFE, melhoria progressiva: tudo funciona sem JS) e CSS em `assets/css/app.css`.
- Produção: Vercel (`gru1`) + Postgres no Neon. Local: `db.sqlite3`.
- A Vercel **não guarda arquivos enviados** e recusa corpo de requisição acima de
  ~4,5 MB antes de chegar no Django. Upload de arquivo: guardar no banco
  (`BinaryField`, como `ExpenseAttachment`) e manter cada envio abaixo de
  `MAX_UPLOAD_BYTES` (4 MB).
- Migração nova precisa rodar no banco do Neon no deploy; o `vercel.json` não faz isso.

## Testes
- `python manage.py test rachais` inclui E2E com Selenium (precisa do chromedriver).
  Para só os de unidade/integração, rode as classes `TestCase` de `rachais/tests.py`
  mais `rachais.test_*`. A suíte leva ~3 min: rode em segundo plano.
- Feature nova ganha arquivo próprio `rachais/test_<feature>.py`, seguindo o setup
  de `rachais/tests.py` (`create_user` + `force_login` + posts nas rotas reais).
- Bytes de imagem nos testes: só o cabeçalho (`b"\xff\xd8\xff..."`); o servidor não
  decodifica, só confere a assinatura. Não há Pillow nas dependências.

## Regras do domínio
- A divisão é gravada na hora em `ExpenseSplit`: quem entra no grupo depois **não**
  entra nas despesas antigas (há uma feature planejada para "dividir para todos").
- Permissões: `_sidebar_groups_qs(user)` = quem pode ver o grupo (participante ativo
  ou criador); `_can_manage` = criador; `_can_edit_expense` = criador ou quem pagou.
  Reaproveite esses helpers em rota nova.
- Link "só para ver" (`share_token`): o próprio código é a autorização das rotas
  públicas `ver/<token>/...` (decisão tomada em 2026-12-01). Trocar o código
  derruba o acesso antigo.
- Listagem de comprovantes sempre com `.only(...)`/`.defer("content")`; os bytes só
  saem do banco na rota da imagem.

## Convenções
- Textos de tela, mensagens, docstrings e nomes de teste em português.
- Helpers internos de view com `_` (`_parse_expense_form`, `_save_expense`).
- Cores só pelos tokens de `:root`; conferir também `[data-theme="dark"]`.
- Specs em `docs/specs/AAAA-MM-DD-<tema>-design.md`, planos em `docs/plans/`.

## Verificação local
- `python manage.py runserver` e login em `/accounts/login/` (não `/login/`).
- O Playwright MCP só lê arquivos dentro do projeto e grava em `.playwright-mcp/`,
  que não está no `.gitignore`: não commitar e apagar ao terminar.
