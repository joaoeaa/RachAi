"""Comprovantes (imagens) anexados às despesas."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from rachais.models import ExpenseAttachment, Group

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
