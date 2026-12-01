"""Comprovantes (imagens) anexados às despesas."""
from decimal import Decimal
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from rachais.models import MAX_ATTACHMENT_BYTES, MAX_UPLOAD_BYTES, ExpenseAttachment, Group
from rachais.views import _read_attachments, _save_expense

User = get_user_model()

# Bytes mínimos com a assinatura de cada formato. O servidor só confere o
# cabeçalho, não decodifica a imagem.
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 60
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 60
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 60


class AttachmentBase(TestCase):
    """Grupo gerenciado com o dono, a Ana (avulsa) e uma despesa paga pelo dono."""

    def setUp(self):
        self.owner = User.objects.create_user(
            username='dono', first_name='Dono',
            email='dono@teste.com', password='senhaSuperF0rte'
        )
        self.client.force_login(self.owner)
        self.client.post(
            reverse('rachais:create_group'),
            {'name': 'Viagem', 'mode': Group.MODE_MANAGED},
        )
        self.group = Group.objects.get(name='Viagem')
        self.client.post(
            reverse('rachais:add_participant', args=[self.group.id]),
            {'guest_name': 'Ana'},
        )
        self.owner_p = self.group.participants.get(user=self.owner)
        self.client.post(reverse('rachais:add_expense', args=[self.group.id]), {
            'description': 'Mercado', 'amount': '90,00',
            'paid_by': self.owner_p.id, 'split_method': 'EQUAL',
        })
        self.expense = self.group.expenses.get()

    def _attach(self, expense=None, content=JPEG, content_type='image/jpeg'):
        return ExpenseAttachment.objects.create(
            expense=expense or self.expense,
            content=content,
            content_type=content_type,
            size=len(content),
            uploaded_by=self.owner,
        )


class AttachmentModelTests(AttachmentBase):

    def test_anexo_fica_ligado_a_despesa(self):
        att = self._attach()

        self.assertEqual(list(self.expense.attachments.all()), [att])
        self.assertEqual(bytes(ExpenseAttachment.objects.get().content), JPEG)

    def test_apagar_a_despesa_apaga_os_anexos(self):
        self._attach()
        self._attach(content=PNG, content_type='image/png')

        self.client.post(reverse('rachais:delete_expense', args=[self.group.id, self.expense.id]))

        self.assertFalse(ExpenseAttachment.objects.exists())


def _upload(content=JPEG, name='comprovante.jpg', content_type='image/jpeg'):
    return SimpleUploadedFile(name, content, content_type=content_type)


class AttachmentValidationTests(SimpleTestCase):
    """``_read_attachments`` confere tipo, tamanho e quantidade antes de salvar."""

    def test_aceita_jpeg_png_e_webp_pelo_conteudo(self):
        files = [_upload(JPEG), _upload(PNG, 'a.png'), _upload(WEBP, 'b.webp')]

        images, error = _read_attachments(files, already_saved=0)

        self.assertIsNone(error)
        self.assertEqual(
            [(img.content_type, img.content) for img in images],
            [('image/jpeg', JPEG), ('image/png', PNG), ('image/webp', WEBP)],
        )

    def test_tipo_vem_dos_bytes_e_nao_do_nome_ou_do_navegador(self):
        images, error = _read_attachments(
            [_upload(PNG, 'foto.jpg', 'image/jpeg')], already_saved=0,
        )

        self.assertIsNone(error)
        self.assertEqual(images[0].content_type, 'image/png')

    def test_recusa_texto_com_nome_de_imagem(self):
        images, error = _read_attachments(
            [_upload(b'<script>alert(1)</script>', 'foto.jpg')], already_saved=0,
        )

        self.assertIsNone(images)
        self.assertIn('JPG, PNG ou WebP', error)

    def test_recusa_arquivo_vazio(self):
        images, error = _read_attachments([_upload(b'', 'foto.jpg')], already_saved=0)

        self.assertIsNone(images)
        self.assertIn('vazia', error)

    def test_recusa_imagem_maior_que_o_limite(self):
        big = JPEG + b'\x00' * MAX_ATTACHMENT_BYTES

        images, error = _read_attachments([_upload(big)], already_saved=0)

        self.assertIsNone(images)
        self.assertIn('2 MB', error)

    def test_aceita_imagem_no_limite_exato(self):
        exact = JPEG + b'\x00' * (MAX_ATTACHMENT_BYTES - len(JPEG))

        images, error = _read_attachments([_upload(exact)], already_saved=0)

        self.assertIsNone(error)
        self.assertEqual(len(images), 1)

    def test_recusa_passar_de_tres_somando_as_ja_salvas(self):
        images, error = _read_attachments([_upload(), _upload()], already_saved=2)

        self.assertIsNone(images)
        self.assertIn('3 imagens', error)

    def test_completa_ate_tres(self):
        images, error = _read_attachments([_upload()], already_saved=2)

        self.assertIsNone(error)
        self.assertEqual(len(images), 1)

    def test_recusa_envio_que_passa_do_limite_da_hospedagem(self):
        # cada uma cabe no limite por imagem, mas as três juntas não cabem num envio
        each = JPEG + b'\x00' * (MAX_UPLOAD_BYTES // 3 + 1024)
        self.assertLessEqual(len(each), MAX_ATTACHMENT_BYTES)

        images, error = _read_attachments([_upload(each), _upload(each), _upload(each)], already_saved=0)

        self.assertIsNone(images)
        self.assertIn('juntas', error)

    def test_sem_arquivos_nao_e_erro(self):
        self.assertEqual(_read_attachments([], already_saved=3), ([], None))


class ExpenseAttachmentFormTests(AttachmentBase):
    """Anexar e remover comprovantes pelo formulário de despesa."""

    def _add(self, **extra):
        data = {
            'description': 'Gasolina', 'amount': '200,00',
            'paid_by': self.owner_p.id, 'split_method': 'EQUAL',
        }
        data.update(extra)
        return self.client.post(reverse('rachais:add_expense', args=[self.group.id]), data)

    def _edit(self, **extra):
        data = {
            'description': 'Mercado', 'amount': '90,00',
            'paid_by': self.owner_p.id, 'split_method': 'EQUAL',
        }
        data.update(extra)
        return self.client.post(
            reverse('rachais:edit_expense', args=[self.group.id, self.expense.id]), data,
        )

    def test_formulario_envia_arquivos(self):
        page = self.client.get(reverse('rachais:add_expense', args=[self.group.id])).content.decode()

        self.assertIn('enctype="multipart/form-data"', page)
        self.assertIn('name="attachments"', page)

    def test_nova_despesa_com_duas_imagens(self):
        response = self._add(attachments=[_upload(JPEG), _upload(PNG, 'b.png')])

        self.assertEqual(response.status_code, 302)
        expense = self.group.expenses.get(description='Gasolina')
        saved = list(expense.attachments.all())
        self.assertEqual([a.content_type for a in saved], ['image/jpeg', 'image/png'])
        self.assertEqual([a.size for a in saved], [len(JPEG), len(PNG)])
        self.assertEqual({a.uploaded_by for a in saved}, {self.owner})

    def test_imagem_invalida_nao_salva_a_despesa(self):
        response = self._add(attachments=[_upload(JPEG), _upload(b'texto', 'x.jpg')])

        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.group.expenses.filter(description='Gasolina').exists())
        self.assertFalse(ExpenseAttachment.objects.exists())
        page = response.content.decode()
        self.assertIn('JPG, PNG ou WebP', page)
        self.assertIn('Escolha as imagens de novo', page)

    def test_erro_em_outro_campo_avisa_que_as_imagens_se_perderam(self):
        response = self._add(description='', attachments=[_upload()])

        self.assertIn('Escolha as imagens de novo', response.content.decode())

    def test_edicao_nao_passa_de_tres(self):
        self._attach()
        self._attach()

        response = self._edit(amount='120,00', attachments=[_upload(), _upload()])

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.expense.attachments.count(), 2)
        self.expense.refresh_from_db()
        self.assertEqual(str(self.expense.amount), '90.00')

    def test_edicao_remove_e_adiciona_na_mesma_vez(self):
        keep = self._attach()
        drop = self._attach()
        self._attach()

        response = self._edit(remove_attachments=[drop.id], attachments=[_upload(WEBP, 'c.webp')])

        self.assertEqual(response.status_code, 302)
        saved = list(self.expense.attachments.all())
        self.assertEqual(len(saved), 3)
        self.assertIn(keep, saved)
        self.assertNotIn(drop, saved)
        self.assertEqual(saved[-1].content_type, 'image/webp')

    def test_edicao_sem_mexer_nos_anexos_mantem_todos(self):
        self._attach()
        self._attach()

        self._edit(amount='100,00')

        self.assertEqual(self.expense.attachments.count(), 2)

    def test_remover_ignora_anexo_de_outra_despesa(self):
        self._add()
        other = self.group.expenses.get(description='Gasolina')
        foreign = self._attach(expense=other)

        response = self._edit(remove_attachments=[foreign.id, 'abc'])

        self.assertEqual(response.status_code, 302)
        self.assertTrue(ExpenseAttachment.objects.filter(pk=foreign.pk).exists())

    def test_salvar_confere_o_limite_de_novo_dentro_da_transacao(self):
        # Simula duas abas: a validação viu 1 salva, mas outra aba já completou 3.
        self._attach()
        self._attach()
        self._attach()
        image = SimpleNamespace(content=JPEG, content_type='image/jpeg')
        data = {
            'description': 'Mercado', 'amount': Decimal('90.00'), 'payer': self.owner_p,
            'payers': [], 'pay_method': 'EQUAL', 'split_method': 'EQUAL',
            'splits': [(self.owner_p, Decimal('90.00'))],
            'attachments': [image], 'remove_attachments': set(), 'uploaded_by': self.owner,
        }

        with self.assertRaisesMessage(ValueError, '3 imagens'):
            _save_expense(self.group, data, expense=self.expense)

        self.assertEqual(self.expense.attachments.count(), 3)

    def test_formulario_de_edicao_mostra_as_salvas(self):
        att = self._attach()

        page = self.client.get(
            reverse('rachais:edit_expense', args=[self.group.id, self.expense.id])
        ).content.decode()

        self.assertIn(f'name="remove_attachments" value="{att.id}"', page)


class AttachmentViewTests(AttachmentBase):
    """Quem pode abrir um comprovante, por dentro do app e pelo link só para ver."""

    def setUp(self):
        super().setUp()
        self.att = self._attach(content=PNG, content_type='image/png')

    def _url(self, att=None, group=None, expense=None):
        att = att or self.att
        return reverse('rachais:expense_attachment', args=[
            (group or self.group).id, (expense or att.expense).id, att.id,
        ])

    def _other_group(self, name='Outro'):
        stranger = User.objects.create_user(
            username=f'estranho-{name}', email=f'{name}@teste.com', password='senhaSuperF0rte',
        )
        self.client.force_login(stranger)
        self.client.post(reverse('rachais:create_group'), {'name': name, 'mode': Group.MODE_MANAGED})
        group = Group.objects.get(name=name)
        payer = group.participants.get(user=stranger)
        self.client.post(reverse('rachais:add_expense', args=[group.id]), {
            'description': 'Lanche', 'amount': '10,00',
            'paid_by': payer.id, 'split_method': 'EQUAL',
        })
        expense = group.expenses.get()
        return stranger, group, expense

    def _assert_image(self, response, content, content_type):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], content_type)
        self.assertEqual(response.content, content)
        # sem guardar no navegador: quem perde o acesso não continua vendo pelo cache
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertIn('noindex', response['X-Robots-Tag'])

    def test_participante_abre_a_imagem(self):
        self._assert_image(self.client.get(self._url()), PNG, 'image/png')

    def test_sem_login_vai_para_o_login(self):
        self.client.logout()

        response = self.client.get(self._url())

        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response['Location'])

    def test_usuario_de_outro_grupo_recebe_404(self):
        self._other_group()  # deixa logado alguém que não está na Viagem

        self.assertEqual(self.client.get(self._url()).status_code, 404)

    def test_anexo_de_outra_despesa_na_url_recebe_404(self):
        self.client.post(reverse('rachais:add_expense', args=[self.group.id]), {
            'description': 'Pedágio', 'amount': '20,00',
            'paid_by': self.owner_p.id, 'split_method': 'EQUAL',
        })
        other_expense = self.group.expenses.get(description='Pedágio')

        response = self.client.get(self._url(expense=other_expense))

        self.assertEqual(response.status_code, 404)

    def test_nao_da_para_abrir_anexo_alheio_pelo_proprio_grupo(self):
        stranger, group, expense = self._other_group()
        # o estranho tenta o anexo da Viagem usando o grupo e a despesa dele
        response = self.client.get(self._url(group=group, expense=expense))

        self.assertEqual(response.status_code, 404)

    def _shared_url(self, att=None):
        token = self.group.ensure_share_token()
        return reverse('rachais:shared_attachment', args=[token, (att or self.att).id])

    def test_link_so_para_ver_abre_sem_login(self):
        url = self._shared_url()
        self.client.logout()

        self._assert_image(self.client.get(url), PNG, 'image/png')

    def test_link_antigo_para_de_abrir(self):
        url = self._shared_url()
        self.group.regenerate_share_token()
        self.client.logout()

        self.assertEqual(self.client.get(url).status_code, 404)

    def test_link_nao_abre_anexo_de_outro_grupo(self):
        token = self.group.ensure_share_token()
        _, _, expense = self._other_group()
        foreign = self._attach(expense=expense)
        self.client.logout()

        response = self.client.get(reverse('rachais:shared_attachment', args=[token, foreign.id]))

        self.assertEqual(response.status_code, 404)

    def test_formulario_de_edicao_mostra_a_miniatura(self):
        page = self.client.get(
            reverse('rachais:edit_expense', args=[self.group.id, self.expense.id])
        ).content.decode()

        self.assertIn(f'src="{self._url()}"', page)


class ExpenseListAttachmentTests(AttachmentBase):
    """A lista de despesas avisa que há comprovante sem puxar as imagens do banco."""

    def setUp(self):
        super().setUp()
        self.a1 = self._attach()
        self.a2 = self._attach(content=PNG, content_type='image/png')

    def test_grupo_mostra_quantidade_e_imagens_sob_demanda(self):
        page = self.client.get(reverse('rachais:group_detail', args=[self.group.id])).content.decode()

        self.assertIn('Ver 2 comprovantes de Mercado', page)
        for att in (self.a1, self.a2):
            url = reverse('rachais:expense_attachment', args=[self.group.id, self.expense.id, att.id])
            # data-src: o navegador só busca a imagem quando o diálogo abre
            self.assertIn(f'data-src="{url}"', page)
            self.assertNotIn(f' src="{url}"', page)

    def test_despesa_sem_comprovante_nao_mostra_o_botao(self):
        self.expense.attachments.all().delete()

        page = self.client.get(reverse('rachais:group_detail', args=[self.group.id])).content.decode()

        self.assertNotIn('data-attach-open', page)

    def test_link_so_para_ver_usa_a_rota_do_link(self):
        token = self.group.ensure_share_token()
        self.client.logout()

        page = self.client.get(reverse('rachais:shared_group', args=[token])).content.decode()

        self.assertIn('Ver 2 comprovantes de Mercado', page)
        url = reverse('rachais:shared_attachment', args=[token, self.a1.id])
        self.assertIn(f'data-src="{url}"', page)
        self.assertNotIn('/expenses/', page.split('Ver 2 comprovantes')[1])

    def test_pagina_do_grupo_nao_carrega_os_bytes(self):
        with CaptureQueriesContext(connection) as ctx:
            self.client.get(reverse('rachais:group_detail', args=[self.group.id]))

        attachment_queries = [q['sql'] for q in ctx.captured_queries if 'expenseattachment' in q['sql']]
        self.assertTrue(attachment_queries)
        for sql in attachment_queries:
            self.assertNotIn('"content"', sql)
