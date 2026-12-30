"""DFA-a1 individual: leitura de cada bloco, zonas, cortes e confianca."""
import os
import sys
import unittest

RAIZ = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, 'utils'))

import dfa_individual as di  # noqa: E402


class TestBlocos(unittest.TestCase):
    def test_janela_acaba_no_fim_do_bloco(self):
        # bloco de 180 s com a1=1,0, depois pausa com a1=2,0: a janela dos
        # 2-4 min nao pode apanhar a pausa
        t = list(range(400))
        a1 = [1.0] * 180 + [2.0] * 220
        w = [200] * 180 + [50] * 220
        bl = [{'on': True, 't0': 0, 't1': 180}, {'on': False, 't0': 180, 't1': 400}]
        r = di.blocos_da_sessao(t, w, [150] * 400, a1, bl)
        self.assertEqual(len(r), 1)
        self.assertAlmostEqual(r[0]['a1'], 1.0)
        self.assertEqual(r[0]['fonte'], 'outros')

    def test_curtos_fora_e_fonte_do_aquecimento(self):
        t = list(range(1000))
        bl = [{'on': True, 't0': 0, 't1': 300}, {'on': True, 't0': 300, 't1': 400},
              {'on': True, 't0': 400, 't1': 700}]
        r = di.blocos_da_sessao(t, [150] * 1000, [140] * 1000, [0.9] * 1000, bl, n_aquec=1)
        # o de 100 s fica fora mas conta na ordem
        self.assertEqual([x['i'] for x in r], [0, 2])
        self.assertEqual([x['fonte'] for x in r], ['aquecimento', 'series'])


def _bloco(aid, w, a1, fonte, i=0, data='2026-03-01', mod='Bike'):
    return {'activity_id': aid, 'mod': mod, 'data': data, 'i': i, 'w': w,
            'a1': a1, 'fc_fim': None, 'fonte': fonte, 'rpe': None}


TESTE = {'activity_id': 'T', 'mod': 'Bike', 'data': '2026-01-01',
         'bp1': 200, 'bp2': 250, 'bp1_bpm': None, 'bp2_bpm': None}


class TestCalcular(unittest.TestCase):
    def _dados(self, a1_z1, a1_z2):
        bs = []
        for k, fo in enumerate(di.FONTES):
            for j in range(8):
                bs.append(_bloco(f'{fo}{j}', 150, a1_z1 + 0.01 * j, fo))
                bs.append(_bloco(f'{fo}{j}', 225, a1_z2 + 0.01 * j, fo))
        return bs

    def test_corte_individual_ganha_em_todas_as_fontes(self):
        # z1 em 1,1 e z2 em 0,85: o 0,75 nao separa, o individual sim
        r = di.calcular(self._dados(1.10, 0.85), [TESTE])['Bike']['limiares']['BP1']
        self.assertTrue(0.9 <= r['corte'] <= 1.1)
        self.assertEqual(r['confianca'], 'alta')
        self.assertEqual(r['usar'], r['corte'])

    def test_sem_ganho_fica_o_fixo(self):
        # z1 em 0,9 e z2 em 0,6: o 0,75 ja separa tudo, o individual empata
        r = di.calcular(self._dados(0.90, 0.60), [TESTE])['Bike']['limiares']['BP1']
        self.assertEqual(r['confianca'], 'baixa')
        self.assertEqual(r['usar'], 0.75)

    def test_poucos_blocos_sem_corte(self):
        bs = [_bloco('a', 150, 1.1, 'outros'), _bloco('a', 225, 0.8, 'outros')]
        r = di.calcular(bs, [TESTE])['Bike']['limiares']['BP1']
        self.assertIsNone(r['corte'])
        self.assertEqual(r['usar'], 0.75)

    def test_teste_fora_e_referencia_anterior(self):
        antigo = dict(TESTE, activity_id='T0', data='2025-01-01', bp1=100, bp2=120)
        bs = [_bloco('T', 150, 1.0, 'outros'), _bloco('x', 150, 1.0, 'outros'),
              _bloco('y', 150, 1.0, 'outros', data='2025-06-01')]
        r = di.calcular(bs, [TESTE, antigo])['Bike']
        self.assertEqual(r['n_blocos'], 2)          # o teste T nao entra
        zonas = sorted(p[2] for p in r['pontos'])
        self.assertEqual(zonas, [1, 3])             # 150 W: z1 com T, z3 com T0

    def test_row_so_blocos_do_inicio(self):
        t = dict(TESTE, mod='Row')
        bs = [_bloco('a', 150, 1.0, 'outros', i=i, mod='Row') for i in range(6)]
        self.assertEqual(di.calcular(bs, [t])['Row']['n_blocos'], di.SO_INICIO['Row'])


class TestConfianca(unittest.TestCase):
    def _c(self, *vs, n=(20, 20)):
        return di._confianca([{'veredicto': v} for v in vs], n)

    def test_regras(self):
        self.assertEqual(self._c('ganha', 'ganha'), 'alta')
        self.assertEqual(self._c('ganha', 'ganha', n=(20, 9)), 'media')
        self.assertEqual(self._c('ganha', 'empata'), 'media')
        self.assertEqual(self._c('ganha', 'perde', 'ganha'), 'baixa')
        self.assertEqual(self._c('empata', 'empata'), 'baixa')
        self.assertEqual(self._c('ganha'), 'baixa')


class TestBpPeloAlfa(unittest.TestCase):
    def test_cruza_entre_degraus(self):
        bs = [{'w': 200, 'a1': 1.0}, {'w': 150, 'a1': 1.2}, {'w': 250, 'a1': 0.6},
              {'w': 300, 'a1': 0.4}]
        self.assertEqual(di.bp_pelo_alfa(bs, 0.8), 225)
        self.assertIsNone(di.bp_pelo_alfa(bs, 0.3))

    def test_alfa_que_nao_desce_nao_da_bp(self):
        # alfa1 a subir com a carga (teste de Row de 09/2026): nao se le
        bs = [{'w': 160, 'a1': 0.7}, {'w': 180, 'a1': 1.0}, {'w': 200, 'a1': 1.0},
              {'w': 220, 'a1': 0.95}]
        self.assertIsNone(di.bp_pelo_alfa(bs, 0.9))


if __name__ == '__main__':
    unittest.main()
