"""Incluir quem entrou depois nas despesas antigas ("dividir para todos")."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rachais.models import Group, Participant

User = get_user_model()


class IncluirBase(TestCase):
    """
    Grupo colaborativo "Casa" do dono, com a Ana desde o começo:

    - Mercado R$ 90, pago pelo dono, igual entre dono e Ana;
    - Luz R$ 60, paga pela Ana, igual entre os dois;
    - Aluguel R$ 100, pago pelo dono, por valores (50/50).

    Depois entra a Bia.
    """

    def setUp(self):
        self.dono = self._user('dono', 'Dono')
        self.ana = self._user('ana', 'Ana')
        self.bia = self._user('bia', 'Bia')

        self.client.force_login(self.dono)
        self.client.post(
            reverse('rachais:create_group'),
            {'name': 'Casa', 'mode': Group.MODE_SHARED},
        )
        self.group = Group.objects.get(name='Casa')
        self.dono_p = self.group.participants.get(user=self.dono)
        self.ana_p = Participant.objects.create(group=self.group, user=self.ana)

        self.mercado = self._add_expense('Mercado', '90,00', self.dono_p)
        self.luz = self._add_expense('Luz', '60,00', self.ana_p)
        self.aluguel = self._add_expense('Aluguel', '100,00', self.dono_p, {
            'split_method': 'UNEQUAL_VALUE',
            f'split_user_{self.dono_p.id}': '50,00',
            f'split_user_{self.ana_p.id}': '50,00',
        })

        self.bia_p = Participant.objects.create(group=self.group, user=self.bia)

    def _user(self, username, first_name):
        return User.objects.create_user(
            username=username, first_name=first_name,
            email=f'{username}@teste.com', password='senhaSuperF0rte',
        )

    def _add_expense(self, description, amount, paid_by, extra=None):
        data = {
            'description': description, 'amount': amount,
            'paid_by': paid_by.id, 'split_method': 'EQUAL',
        }
        data.update(extra or {})
        self.client.post(reverse('rachais:add_expense', args=[self.group.id]), data)
        return self.group.expenses.get(description=description)

    def _url(self, pessoa=None, group=None):
        url = reverse('rachais:include_in_expenses', args=[(group or self.group).id])
        if pessoa is not None:
            url += f'?pessoa={pessoa.id if hasattr(pessoa, "id") else pessoa}'
        return url

    def _shares(self, expense):
        return {s.participant_id: s.amount_owed for s in expense.splits.all()}


class IncluirPaginaTests(IncluirBase):
    def test_dono_ve_as_despesas_iguais_marcadas_e_a_por_valores_desabilitada(self):
        response = self.client.get(self._url(self.bia_p))

        self.assertEqual(response.status_code, 200)
        eligible = [e.id for e in response.context['eligible']]
        self.assertCountEqual(eligible, [self.mercado.id, self.luz.id])
        self.assertEqual([e.id for e in response.context['blocked']], [self.aluguel.id])
        self.assertContains(response, f'name="expenses" value="{self.mercado.id}" checked')
        self.assertContains(response, 'Edite a despesa para incluir')

    def test_previa_mostra_a_divisao_antes_e_depois(self):
        response = self.client.get(self._url(self.bia_p))
        self.assertContains(response, 'Dono e Ana · R$ 45,00 cada → com Bia · R$ 30,00 cada')

    def test_participante_comum_ve_so_o_que_pagou(self):
        self.client.force_login(self.ana)
        response = self.client.get(self._url(self.bia_p))

        self.assertEqual(response.status_code, 200)
        self.assertEqual([e.id for e in response.context['eligible']], [self.luz.id])
        self.assertEqual(response.context['blocked'], [])

    def test_sem_pessoa_escolhe_a_primeira_com_despesas(self):
        response = self.client.get(self._url())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['person'], self.bia_p)

    def test_usuario_fora_do_grupo_recebe_404(self):
        self.client.force_login(self._user('caio', 'Caio'))
        self.assertEqual(self.client.get(self._url(self.bia_p)).status_code, 404)

    def test_pessoa_removida_de_outro_grupo_ou_invalida_recebe_404(self):
        outro = Group.objects.create(name='Outro', creator=self.dono)
        de_fora = Participant.objects.create(group=outro, user=self.bia)
        self.bia_p.left_at = timezone.now()
        self.bia_p.save(update_fields=['left_at'])

        for pessoa in (self.bia_p, de_fora, 999999, 'abc'):
            with self.subTest(pessoa=pessoa):
                self.assertEqual(self.client.get(self._url(pessoa)).status_code, 404)

    def test_sem_nada_para_incluir(self):
        self.bia_p.delete()
        response = self.client.get(self._url())

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context['person'])
        self.assertContains(response, 'Não há despesas para incluir ninguém')
