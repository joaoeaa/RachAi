# Comprovantes nas despesas

Data: 2026-12-01 · Branch: `feat/comprovantes-despesa`

## Objetivo

Permitir anexar até 3 imagens (print do extrato, compra aprovada, nota) a uma
despesa, para quem participa do grupo conferir o gasto.

## Decisões

| Tema | Decisão |
|---|---|
| Quantidade | Até 3 imagens por despesa |
| Quem vê | Participantes do grupo (inclusive convidados) **e** quem abre o link "só para ver" de grupo gerenciado |
| Quem anexa/remove | Quem já pode editar a despesa (`_can_edit_expense`: criador do grupo ou quem pagou) |
| Armazenamento | Postgres (Neon), em `BinaryField` — sem dependência nem serviço novo |
| Formatos | JPEG, PNG, WebP |
| Tamanho | Navegador comprime para lado maior ≤ 1600 px, JPEG ~0,8; servidor aceita no máximo 2 MB por imagem |

Motivos: a Vercel não guarda arquivos enviados e limita o corpo da requisição a
~4,5 MB; 3 × 2 MB comprimidos cabem com folga na prática. Guardar no banco mantém o
controle de acesso igual ao resto do app. Teto conhecido: ~1.500–2.000 comprovantes
no plano grátis do Neon; se encher, migrar para Cloudflare R2 sem mudar as telas.

Aviso aceito: o link "só para ver" não pede login, então expõe os comprovantes a
quem tiver o link. Gerar novo link derruba o acesso antigo, imagens inclusive.

## Dados

Modelo `ExpenseAttachment`:

- `expense` — FK `Expense`, `CASCADE`, `related_name="attachments"`
- `content` — `BinaryField`
- `content_type` — `CharField` (`image/jpeg` | `image/png` | `image/webp`)
- `size` — `PositiveIntegerField` (bytes)
- `uploaded_by` — FK `User`, `SET_NULL`, nulo permitido
- `created_at` — `auto_now_add`

Listagens sempre com `.defer("content")`; os bytes só saem do banco na rota da imagem.

## Validação (servidor)

- Total de anexos (salvos + novos) ≤ 3.
- Cada arquivo ≤ 2 MB e não vazio.
- Tipo detectado pelos bytes iniciais (assinaturas JPEG `FF D8 FF`, PNG
  `89 50 4E 47 0D 0A 1A 0A`, WebP `RIFF....WEBP`); extensão e tipo enviado pelo
  navegador são ignorados.
- Qualquer erro: nada é salvo (despesa e anexos na mesma transação) e o formulário
  volta com a mensagem, como os demais erros do formulário de despesa.

## Rotas

| Método | Caminho | Acesso |
|---|---|---|
| GET | `groups/<g>/expenses/<e>/anexos/<a>/` | participante do grupo (`_sidebar_groups_qs`) |
| GET | `ver/<token>/anexos/<a>/` | `share_token` válido e anexo de despesa daquele grupo |
| POST | `groups/<g>/expenses/<e>/anexos/<a>/remover/` | `_can_edit_expense` |

Anexar vai no POST dos formulários existentes de adicionar/editar despesa
(`enctype="multipart/form-data"`), campo `attachments` (múltiplo).

Respostas de imagem: `Cache-Control: private`, `X-Content-Type-Options: nosniff`,
`X-Robots-Tag: noindex, nofollow`. Anexo inexistente ou de outro grupo: 404.

## Telas

**Formulário de despesa** (`add_expense.html`): bloco "Comprovantes (opcional)"
após a divisão, com botão "Anexar imagem" (`<input type="file" accept="image/*" multiple>`).
Miniaturas com × para tirar antes de salvar. Na edição, miniaturas das salvas; o ×
delas usa `data-confirm` ("Remover comprovante?") e chama a rota de remover. Com 3
imagens o botão some e aparece "Máximo de 3 imagens".

**Compressão** (`app.js`, sem biblioteca): `<canvas>` com lado maior ≤ 1600 px,
export JPEG 0,8, arquivo trocado no input via `DataTransfer`. Se não conseguir
decodificar (ex.: HEIC), envia o original e o servidor decide.

**Lista de despesas** (`group_detail.html`, `shared_group.html`): ícone de clipe com
a quantidade na linha da divisão. Toque abre `<dialog>` (padrão de `openDialog`)
com as imagens, navegação entre elas e link "Abrir em tamanho real". Imagens com
`loading="lazy"`, carregadas só ao abrir. No link "só para ver", sem remover.

## Fora do escopo

PDF, recorte/rotação, OCR, comprovante em acerto (`Payment`).

## Testes

`TestCase` em `rachais/tests.py`, escritos antes do código:

- Validação: aceita JPEG/PNG/WebP; recusa texto renomeado para `.jpg`, arquivo
  > 2 MB, arquivo vazio e o 4º anexo (2 salvos + 2 novos).
- Criar despesa com 2 imagens grava 2 anexos; com imagem inválida, a despesa não é
  criada.
- Rota da imagem: 200 + `Content-Type` certo para participante; redireciona para
  login sem sessão; 404 para usuário de outro grupo.
- Rota do link: 200 com token certo; 404 com token antigo e com anexo de outro grupo.
- Remover: funciona para quem pode editar; quem não pode não remove.
- Apagar a despesa apaga os anexos.
- Página do grupo não carrega `content`.

Verificação manual: `manage.py test rachais`, `makemigrations --check`, `check`;
app local via Playwright (anexar print grande e conferir < ~500 KB, diálogo,
remover, limite de 3, link "só para ver", largura de celular). Não verificável
localmente: limite real da Vercel e uso real do Neon.
