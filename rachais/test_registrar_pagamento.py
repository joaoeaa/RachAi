"""Registrar pagamento de qualquer valor entre dois participantes."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rachais.models import Group, Participant, Payment
from rachais.views import _calculate_balances

User = get_user_model()


class PagamentoBase(TestCase):
    """
    Grupo gerenciado "Viagem" do dono, com Lara e Caio avulsos e a Bia com conta:

    - Hotel R$ 300, pago pelo dono: Lara 150, dono 150;
    - Jantar R$ 100, pago pela Bia: Caio 100.

    Saldos: dono +150, Lara −150, Bia +100, Caio −100.
    """

    def setUp(self):
        self.dono = self._user('dono', 'Dono')
        self.bia = self._user('bia', 'Bia')

        self.client.force_login(self.dono)
        self.client.post(
            reverse('rachais:create_group'),
            {'name': 'Viagem', 'mode': Group.MODE_MANAGED},
        )
        self.group = Group.objects.get(name='Viagem')
        self.dono_p = self.group.participants.get(user=self.dono)
        self.lara = Participant.objects.create(group=self.group, guest_name='Lara')
        self.caio = Participant.objects.create(group=self.group, guest_name='Caio')
        self.bia_p = Participant.objects.create(group=self.group, user=self.bia)

        self._add_expense('Hotel', '300,00', self.dono_p, {self.lara: '150,00', self.dono_p: '150,00'})
        self._add_expense('Jantar', '100,00', self.bia_p, {self.caio: '100,00'})

    def _user(self, username, first_name):
        return User.objects.create_user(
            username=username, first_name=first_name,
            email=f'{username}@teste.com', password='senhaSuperF0rte',
        )

    def _add_expense(self, description, amount, paid_by, shares):
        data = {
            'description': description, 'amount': amount,
            'paid_by': paid_by.id, 'split_method': 'UNEQUAL_VALUE',
        }
        for participant, value in shares.items():
            data[f'split_user_{participant.id}'] = value
        self.client.post(reverse('rachais:add_expense', args=[self.group.id]), data)

    def _url(self, group=None):
        return reverse('rachais:register_payment', args=[(group or self.group).id])

    def _post(self, payer, receiver, amount, **extra):
        data = {
            'payer': payer.id, 'receiver': receiver.id, 'amount': amount,
            'paid_at': timezone.localdate().isoformat(), 'note': '',
        }
        data.update(extra)
        return self.client.post(self._url(), data)

    def _balance(self, participant):
        return _calculate_balances(self.group).get(participant.id, Decimal('0'))

    def _errors(self, response):
        return [str(m) for m in response.context['messages'] if m.level_tag == 'error']


class RegistrarPagamentoTests(PagamentoBase):
    def test_pagamento_parcial_reduz_a_divida(self):
        dia = timezone.localdate() - timedelta(days=3)

        response = self._post(self.lara, self.dono_p, '60,00', paid_at=dia.isoformat(), note='Pix')

        self.assertRedirects(response, reverse('rachais:group_detail', args=[self.group.id]))
        self.assertEqual(self._balance(self.lara), Decimal('-90.00'))
        self.assertEqual(self._balance(self.dono_p), Decimal('90.00'))
        payment = Payment.objects.get()
        self.assertEqual(payment.created_by, self.dono)
        self.assertEqual(payment.note, 'Pix')
        self.assertEqual(timezone.localtime(payment.paid_at).date(), dia)

    def test_pagamento_de_hoje_aceita_valor_com_milhar(self):
        self._add_expense('Carro', '1.200,00', self.dono_p, {self.lara: '1.200,00'})

        self._post(self.lara, self.dono_p, '1.000,50')

        self.assertEqual(Payment.objects.get().amount, Decimal('1000.50'))

    def test_ponto_sozinho_vale_como_separador_decimal(self):
        # Teclado numérico do celular costuma ter só o ponto: 10.50 não pode virar 1050.
        for raw, esperado in [('10.50', Decimal('10.50')), ('60.5', Decimal('60.50'))]:
            with self.subTest(valor=raw):
                Payment.objects.all().delete()

                self._post(self.lara, self.dono_p, raw)

                self.assertEqual(Payment.objects.get().amount, esperado)

    def test_ponto_de_milhar_continua_valendo(self):
        self._add_expense('Carro', '1.200,00', self.dono_p, {self.lara: '1.200,00'})

        self._post(self.lara, self.dono_p, '1.000')

        self.assertEqual(Payment.objects.get().amount, Decimal('1000.00'))

    def test_saldo_de_um_centavo_conta_como_em_dia(self):
        self._post(self.lara, self.dono_p, '149,99')

        response = self._post(self.lara, self.dono_p, '0,01')

        self.assertIn('Lara não deve nada no momento.', self._errors(response))
        self.assertEqual(Payment.objects.count(), 1)

    def test_aceita_pagamento_para_quem_nao_e_o_par_sugerido(self):
        self._post(self.lara, self.bia_p, '100,00')

        self.assertEqual(self._balance(self.lara), Decimal('-50.00'))
        self.assertEqual(self._balance(self.bia_p), Decimal('0.00'))

    def test_recusa_valor_acima_da_divida_de_quem_paga(self):
        response = self._post(self.lara, self.dono_p, '150,01')

        self.assertEqual(response.status_code, 200)
        self.assertIn('O máximo para esse pagamento é R$ 150,00.', self._errors(response))
        self.assertFalse(Payment.objects.exists())

    def test_recusa_valor_acima_do_credito_de_quem_recebe(self):
        response = self._post(self.lara, self.bia_p, '120,00')

        self.assertIn('O máximo para esse pagamento é R$ 100,00.', self._errors(response))
        self.assertFalse(Payment.objects.exists())

    def test_teto_considera_pagamentos_ja_registrados(self):
        self._post(self.lara, self.dono_p, '100,00')

        response = self._post(self.lara, self.dono_p, '60,00')

        self.assertIn('O máximo para esse pagamento é R$ 50,00.', self._errors(response))
        self.assertEqual(Payment.objects.count(), 1)

    def test_recusa_quem_nao_deve_nada(self):
        response = self._post(self.bia_p, self.dono_p, '10,00')

        self.assertIn('Bia não deve nada no momento.', self._errors(response))
        self.assertFalse(Payment.objects.exists())

    def test_recusa_quem_nao_tem_nada_a_receber(self):
        response = self._post(self.lara, self.caio, '10,00')

        self.assertIn('Caio não tem nada a receber no momento.', self._errors(response))
        self.assertFalse(Payment.objects.exists())

    def test_recusa_a_mesma_pessoa_nas_duas_pontas(self):
        response = self._post(self.lara, self.lara, '10,00')

        self.assertIn(
            'Quem pagou e quem recebeu precisam ser pessoas diferentes.',
            self._errors(response),
        )
        self.assertFalse(Payment.objects.exists())

    def test_recusa_valores_invalidos(self):
        for raw in ['', 'abc', '0', '-5,00', '10,999', 'NaN', 'Infinity', '1e2', '1e30', '9' * 30, '1,2,3']:
            with self.subTest(valor=raw):
                response = self._post(self.lara, self.dono_p, raw)

                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(self._errors(response)), 1)
        self.assertFalse(Payment.objects.exists())

    def test_recusa_data_futura_e_data_invalida(self):
        amanha = (timezone.localdate() + timedelta(days=1)).isoformat()
        for raw, erro in [
            (amanha, 'A data do pagamento não pode ser no futuro.'),
            ('31/02/2026', 'Informe uma data válida.'),
        ]:
            with self.subTest(data=raw):
                response = self._post(self.lara, self.dono_p, '10,00', paid_at=raw)

                self.assertIn(erro, self._errors(response))
        self.assertFalse(Payment.objects.exists())

    def test_recusa_observacao_longa(self):
        response = self._post(self.lara, self.dono_p, '10,00', note='x' * 256)

        self.assertIn('A observação deve ter no máximo 255 caracteres.', self._errors(response))
        self.assertFalse(Payment.objects.exists())

    def test_recusa_participante_que_saiu_do_grupo(self):
        self.caio.left_at = timezone.now()
        self.caio.save()

        response = self._post(self.caio, self.bia_p, '10,00')

        self.assertIn('Escolha quem pagou entre os participantes do grupo.', self._errors(response))
        self.assertFalse(Payment.objects.exists())

    def test_recusa_participante_de_outro_grupo(self):
        outro = Group.objects.create(name='Outro', creator=self.dono)
        intruso = Participant.objects.create(group=outro, guest_name='Intruso')

        response = self._post(self.lara, intruso, '10,00')

        self.assertIn('Escolha quem recebeu entre os participantes do grupo.', self._errors(response))
        self.assertFalse(Payment.objects.exists())

    def test_quem_nao_participa_recebe_404(self):
        self.client.force_login(self._user('zeca', 'Zeca'))

        self.assertEqual(self.client.get(self._url()).status_code, 404)
        self.assertEqual(self._post(self.lara, self.dono_p, '10,00').status_code, 404)
        self.assertFalse(Payment.objects.exists())


class PermissaoPagamentoTests(PagamentoBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.bia)

    def test_participante_registra_o_que_recebeu(self):
        response = self._post(self.caio, self.bia_p, '50,00')

        self.assertRedirects(response, reverse('rachais:group_detail', args=[self.group.id]))
        payment = Payment.objects.get()
        self.assertEqual(payment.created_by, self.bia)
        self.assertEqual(self._balance(self.caio), Decimal('-50.00'))

    def test_participante_registra_o_que_pagou(self):
        # Táxi de R$ 200 do dono só para a Bia: ela passa a dever R$ 100.
        self.client.force_login(self.dono)
        self._add_expense('Taxi', '200,00', self.dono_p, {self.bia_p: '200,00'})
        self.client.force_login(self.bia)

        self._post(self.bia_p, self.dono_p, '40,00')

        self.assertEqual(Payment.objects.get().payer, self.bia_p)

    def test_participante_nao_registra_pagamento_entre_outros(self):
        response = self._post(self.lara, self.dono_p, '10,00')

        self.assertIn(
            'Você só pode registrar pagamentos em que você pagou ou recebeu.',
            self._errors(response),
        )
        self.assertFalse(Payment.objects.exists())

    def test_quem_registrou_pode_desfazer(self):
        self._post(self.caio, self.bia_p, '50,00')
        payment = Payment.objects.get()

        self.client.post(reverse('rachais:undo_payment', args=[self.group.id, payment.id]))

        self.assertFalse(Payment.objects.exists())

    def test_participante_que_saiu_recebe_404(self):
        self.bia_p.left_at = timezone.now()
        self.bia_p.save()

        self.assertEqual(self.client.get(self._url()).status_code, 404)


class PaginaPagamentoTests(PagamentoBase):
    def test_mostra_o_saldo_de_cada_pessoa(self):
        response = self.client.get(self._url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Lara · deve R$ 150,00')
        self.assertContains(response, 'Dono · recebe R$ 150,00')
        self.assertContains(response, 'Bia · recebe R$ 100,00')

    def test_criador_comeca_sem_ninguem_escolhido(self):
        response = self.client.get(self._url())

        self.assertEqual(response.context['initial']['payer'], '')

    def test_participante_comeca_como_quem_pagou(self):
        self.client.force_login(self.bia)

        response = self.client.get(self._url())

        self.assertEqual(response.context['initial']['payer'], str(self.bia_p.id))

    def test_erro_mantem_o_que_foi_digitado(self):
        response = self._post(self.lara, self.dono_p, '999,00', note='Pix')

        self.assertEqual(response.context['initial']['amount'], '999,00')
        self.assertEqual(response.context['initial']['payer'], str(self.lara.id))
        self.assertContains(response, 'value="Pix"')

    def test_grupo_tem_link_para_registrar_pagamento(self):
        response = self.client.get(reverse('rachais:group_detail', args=[self.group.id]))

        self.assertContains(response, self._url())

    def test_quitadas_mostra_data_do_pagamento_e_observacao(self):
        dia = timezone.localdate() - timedelta(days=10)
        self._post(self.lara, self.dono_p, '60,00', paid_at=dia.isoformat(), note='Pix do almoço')

        response = self.client.get(reverse('rachais:group_detail', args=[self.group.id]))

        self.assertContains(response, dia.strftime('%d/%m/%Y'))
        self.assertContains(response, 'Pix do almoço')

    def test_quitadas_ordena_pela_data_do_pagamento(self):
        hoje = timezone.localdate()
        self._post(self.lara, self.dono_p, '10,00', note='Pago hoje')
        self._post(
            self.lara, self.dono_p, '10,00',
            paid_at=(hoje - timedelta(days=30)).isoformat(), note='Pago mês passado',
        )

        response = self.client.get(reverse('rachais:group_detail', args=[self.group.id]))

        content = response.content.decode()
        self.assertLess(content.index('Pago hoje'), content.index('Pago mês passado'))

    def test_link_so_para_ver_mostra_a_data_do_pagamento(self):
        self.group.share_token = 'codigo-de-teste'
        self.group.save()
        dia = timezone.localdate() - timedelta(days=10)
        self._post(self.lara, self.dono_p, '60,00', paid_at=dia.isoformat(), note='Nota privada')
        self.client.logout()

        response = self.client.get(reverse('rachais:shared_group', args=['codigo-de-teste']))

        self.assertContains(response, dia.strftime('%d/%m/%Y'))
        self.assertNotContains(response, 'Nota privada')
