"""Comprovantes (imagens) anexados às despesas."""
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from rachais.models import MAX_ATTACHMENT_BYTES, ExpenseAttachment, Group
from rachais.views import _read_attachments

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

    def test_sem_arquivos_nao_e_erro(self):
        self.assertEqual(_read_attachments([], already_saved=3), ([], None))
