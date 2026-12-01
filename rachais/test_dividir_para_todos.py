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


class IncluirSalvarTests(IncluirBase):
    def _post(self, pessoa, expenses, **kwargs):
        return self.client.post(
            self._url(),
            {'pessoa': pessoa.id, 'expenses': [e if isinstance(e, (int, str)) else e.id for e in expenses]},
            follow=True,
            **kwargs,
        )

    def _messages(self, response):
        return [str(m) for m in response.context['messages']]

    def test_inclui_e_redivide_igualmente(self):
        response = self._post(self.bia_p, [self.mercado, self.luz])

        self.assertRedirects(response, reverse('rachais:group_detail', args=[self.group.id]))
        tres = {self.dono_p.id: Decimal('30.00'), self.ana_p.id: Decimal('30.00'), self.bia_p.id: Decimal('30.00')}
        self.assertEqual(self._shares(self.mercado), tres)
        self.assertEqual(set(self._shares(self.luz).values()), {Decimal('20.00')})
        self.assertEqual(len(self._shares(self.luz)), 3)
        self.mercado.refresh_from_db()
        self.luz.refresh_from_db()
        self.assertEqual(self.mercado.paid_by, self.dono_p)
        self.assertEqual(self.luz.paid_by, self.ana_p)
        self.assertIn('Bia entrou em 2 despesas.', self._messages(response))

    def test_centavos_fecham_o_total(self):
        gas = self._add_expense('Gás', '100,00', self.dono_p, {
            'split_select': '1', 'split_include': [self.dono_p.id, self.ana_p.id],
        })
        self._post(self.bia_p, [gas])

        shares = self._shares(gas)
        self.assertEqual(len(shares), 3)
        self.assertEqual(sum(shares.values()), Decimal('100.00'))
        self.assertEqual(shares[self.dono_p.id], Decimal('33.34'))

    def test_so_a_marcada_muda_e_mensagem_no_singular(self):
        response = self._post(self.bia_p, [self.mercado])

        self.assertNotIn(self.bia_p.id, self._shares(self.luz))
        self.assertIn('Bia entrou em 1 despesa.', self._messages(response))

    def test_ignora_por_valores_ja_incluida_de_outro_grupo_e_lixo(self):
        outro = Group.objects.create(name='Outro', creator=self.dono)
        outro_dono = Participant.objects.create(group=outro, user=self.dono)
        de_fora = outro.expenses.create(description='Fora', amount=Decimal('10'), paid_by=outro_dono)
        de_fora.splits.create(participant=outro_dono, amount_owed=Decimal('10'))
        aluguel_antes = self._shares(self.aluguel)

        self._post(self.bia_p, [self.mercado])
        mercado_antes = self._shares(self.mercado)
        self._post(self.bia_p, [self.aluguel, self.mercado, de_fora, 'abc', self.luz])

        self.assertEqual(self._shares(self.aluguel), aluguel_antes)
        self.assertEqual(self._shares(self.mercado), mercado_antes)
        self.assertEqual(self._shares(de_fora), {outro_dono.id: Decimal('10.00')})
        self.assertIn(self.bia_p.id, self._shares(self.luz))

    def test_participante_comum_nao_mexe_no_que_nao_pagou(self):
        self.client.force_login(self.ana)
        self._post(self.bia_p, [self.mercado, self.luz])

        self.assertNotIn(self.bia_p.id, self._shares(self.mercado))
        self.assertIn(self.bia_p.id, self._shares(self.luz))

    def test_nada_valido_marcado_mostra_erro(self):
        response = self._post(self.bia_p, [self.aluguel])

        self.assertEqual(response.status_code, 200)
        self.assertIn('Marque pelo menos uma despesa.', self._messages(response))
        self.assertNotIn(self.bia_p.id, self._shares(self.aluguel))
        self.assertCountEqual([e.id for e in response.context['eligible']], [self.mercado.id, self.luz.id])

    def test_pessoa_removida_recebe_404_no_post(self):
        self.bia_p.left_at = timezone.now()
        self.bia_p.save(update_fields=['left_at'])

        response = self._post(self.bia_p, [self.mercado])

        self.assertEqual(response.status_code, 404)
        self.assertNotIn(self.bia_p.id, self._shares(self.mercado))

    def test_acerto_sem_lastro_e_desfeito(self):
        # Ana pagou 60 e deve 45 + 30 + 50: deve R$ 65 ao dono e quita.
        self.client.force_login(self.ana)
        self.client.post(reverse('rachais:pay_debt'), {
            'group_id': self.group.id, 'payer_id': self.ana_p.id,
            'receiver_id': self.dono_p.id, 'amount': '65.00',
        })
        self.assertEqual(self.group.payments.count(), 1)

        # Com a Bia nas duas, a Ana passa a dever só R$ 40: o acerto de 65 perde o lastro.
        self.client.force_login(self.dono)
        response = self._post(self.bia_p, [self.mercado, self.luz])

        self.assertEqual(self.group.payments.count(), 0)
        self.assertIn(
            '1 pagamento foi desfeito por ter ficado sem dívida correspondente.',
            self._messages(response),
        )


class IncluirLinkTests(IncluirBase):
    def _page(self):
        return self.client.get(reverse('rachais:group_detail', args=[self.group.id]))

    def test_link_aparece_quando_ha_despesa_para_incluir(self):
        self.assertContains(self._page(), self._url())

    def test_link_some_quando_todos_ja_estao_nas_despesas_iguais(self):
        self.client.post(self._url(), {'pessoa': self.bia_p.id, 'expenses': [self.mercado.id, self.luz.id]})
        # O Aluguel (por valores) continua sem a Bia, mas não conta para o link.
        self.assertNotContains(self._page(), self._url())

    def test_link_some_quando_so_falta_em_despesas_que_nao_pode_editar(self):
        self.client.post(self._url(), {'pessoa': self.bia_p.id, 'expenses': [self.luz.id]})
        self.client.force_login(self.ana)
        self.assertNotContains(self._page(), self._url())


class IncluirRevisaoTests(IncluirBase):
    """Regressões apontadas na revisão de código."""

    def test_digito_unicode_no_post_nao_quebra(self):
        response = self.client.post(self._url(), {'pessoa': self.bia_p.id, 'expenses': ['²', '٣']})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Marque pelo menos uma despesa.')

    def test_select_mostra_a_pessoa_pedida_mesmo_sem_despesa_igual(self):
        # Com a Bia nas duas iguais, ela só falta no Aluguel (por valores).
        self.client.post(self._url(), {'pessoa': self.bia_p.id, 'expenses': [self.mercado.id, self.luz.id]})
        caio = Participant.objects.create(group=self.group, user=self._user('caio', 'Caio'))

        response = self.client.get(self._url(self.bia_p))

        self.assertEqual(response.context['person'], self.bia_p)
        self.assertContains(response, f'<option value="{self.bia_p.id}" selected>')
        self.assertNotContains(response, f'<option value="{caio.id}" selected>')
        self.assertEqual([e.id for e in response.context['blocked']], [self.aluguel.id])

    def test_erro_no_post_mantem_o_que_foi_desmarcado(self):
        response = self.client.post(self._url(), {'pessoa': self.bia_p.id, 'expenses': [self.aluguel.id]})

        self.assertContains(response, 'Marque pelo menos uma despesa.')
        self.assertNotContains(response, f'name="expenses" value="{self.mercado.id}" checked')
        self.assertContains(response, f'name="expenses" value="{self.mercado.id}" aria-label')


class IncluirComQuemSaiuTests(IncluirBase):
    """Despesa com alguém que já saiu do grupo não é redividida em lote."""

    def setUp(self):
        super().setUp()
        self.caio_p = Participant.objects.create(group=self.group, user=self._user('caio', 'Caio'))
        self.pizza = self._add_expense('Pizza', '90,00', self.dono_p, {
            'split_select': '1',
            'split_include': [self.dono_p.id, self.ana_p.id, self.caio_p.id],
        })
        self.caio_p.left_at = timezone.now()
        self.caio_p.save(update_fields=['left_at'])

    def test_aparece_bloqueada_com_o_motivo(self):
        response = self.client.get(self._url(self.bia_p))

        self.assertNotIn(self.pizza.id, [e.id for e in response.context['eligible']])
        self.assertIn(self.pizza.id, [e.id for e in response.context['blocked']])
        self.assertContains(response, 'Caio já saiu do grupo. Edite a despesa para incluir.')

    def test_post_nao_mexe_na_parte_de_quem_saiu(self):
        antes = self._shares(self.pizza)
        response = self.client.post(self._url(), {'pessoa': self.bia_p.id, 'expenses': [self.pizza.id]})

        self.assertContains(response, 'Marque pelo menos uma despesa.')
        self.assertEqual(self._shares(self.pizza), antes)
