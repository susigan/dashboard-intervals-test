"""Tipo de treino pela FC: 3 zonas em % da FC maxima, margem e RPE."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import fc_tipo as ft   # noqa: E402


def act(tipo, fc, rpe, data, i='a'):
    return {'id': i, 'type': tipo, 'max_heartrate': fc, 'icu_rpe': rpe,
            'start_date_local': data + 'T10:00:00'}


class TestZonas(unittest.TestCase):
    def test_zonas_sem_margem(self):
        self.assertEqual(ft.zonas_aceites(0.75, 0), [0])
        self.assertEqual(ft.zonas_aceites(0.85, 0), [1])
        self.assertEqual(ft.zonas_aceites(0.92, 0), [2])
        self.assertEqual(ft.zonas_aceites(0.50, 0), [])

    def test_fronteira_aceita_as_duas(self):
        self.assertEqual(ft.zonas_aceites(0.875), [1, 2])   # a 0,5 ponto de 88%
        self.assertEqual(ft.zonas_aceites(0.825), [0, 1])
        self.assertEqual(ft.zonas_aceites(0.855), [1])      # longe dos limites

    def test_rpe_em_3_niveis(self):
        self.assertEqual([ft.nivel_rpe(r) for r in (2, 4, 5, 6, 7, 10)], [0, 0, 1, 1, 2, 2])
        self.assertIsNone(ft.nivel_rpe(None))


class TestClassificar(unittest.TestCase):
    def test_bate_e_nao_bate(self):
        self.assertTrue(ft.classificar(162, 180, 7)['bate'])        # 90% e RPE 7
        c = ft.classificar(162, 180, 3)                              # 90% e RPE 3
        self.assertFalse(c['bate'])
        self.assertEqual(c['distancia'], 2)

    def test_fronteira_conta_como_bate(self):
        c = ft.classificar(157.5, 180, 7)                            # 87,5%
        self.assertTrue(c['fronteira'])
        self.assertTrue(c['bate'])

    def test_fcmax_e_a_maior_de_sempre_da_modalidade(self):
        acts = [act('VirtualRide', 170, 5, '2026-01-01', 'b1'),
                act('VirtualRide', 180, 8, '2025-03-01', 'b2'),
                act('Run', 185, 8, '2026-02-01', 'r1')]
        m = ft.fcmax_por_modalidade(acts)
        self.assertEqual(m['Bike']['bpm'], 180)
        self.assertEqual(m['Bike']['id'], 'b2')
        self.assertEqual(m['Run']['bpm'], 185)

    def test_tempos_pelo_histograma(self):
        hist = [{'min': 100, 'max': 104, 'secs': 50},     # abaixo de 60% de 180 (108)
                {'min': 140, 'max': 144, 'secs': 100},    # leve
                {'min': 155, 'max': 159, 'secs': 100},    # atravessa 158 (88%)
                {'min': 165, 'max': 169, 'secs': 30}]     # pesado
        t = ft.tempos(hist, 180)
        self.assertEqual(t[0], 100)
        self.assertEqual(t[1] + t[2], 130)
        self.assertGreater(t[2], 30)


class TestResumo(unittest.TestCase):
    def test_concordancia(self):
        acts = [act('VirtualRide', 140, 3, '2026-01-01', '1'),   # leve x leve
                act('VirtualRide', 165, 8, '2026-01-02', '2'),   # pesado x pesado
                act('VirtualRide', 165, 5, '2026-01-03', '3'),   # pesado x moderado
                act('VirtualRide', 140, 9, '2026-01-04', '4'),   # leve x pesado
                act('VirtualRide', 150, None, '2026-01-05', '5')]
        r = ft.resumo(acts, 'Bike', 180)
        self.assertEqual(r['n'], 4)
        self.assertEqual((r['bate'], r['um_nivel'], r['dois_niveis']), (2, 1, 1))
        self.assertEqual((r['fc_mais_pesada'], r['fc_mais_leve']), (1, 1))
        self.assertEqual(r['desde'], '2026-01-01')


if __name__ == '__main__':
    unittest.main()
