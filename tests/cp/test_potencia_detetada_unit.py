"""Deteccao de esforcos maximos de 1 a 60 min e pontos juntados ao CP."""
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', '..', 'utils'))
sys.path.insert(0, os.path.join(AQUI, '..', '..'))

import potencia_detetada as pd          # noqa: E402

# curva ate' a' vespera: como a do Bike
CURVA = [{'t': 60, 'w': 411}, {'t': 300, 'w': 329}, {'t': 600, 'w': 270},
         {'t': 1200, 'w': 246}, {'t': 1800, 'w': 207}, {'t': 3600, 'w': 206}]


class TestMMP(unittest.TestCase):
    def test_melhor_media_e_inicio(self):
        w = [100] * 100 + [300] * 120 + [100] * 100
        m = dict((t, (v, i)) for t, v, i in pd.mmp_por_segundo(w, 60, 200))
        self.assertEqual(m[60], (300.0, 100))
        self.assertEqual(m[120][0], 300.0)
        self.assertAlmostEqual(m[180][0], (300 * 120 + 100 * 60) / 180)

    def test_sessao_curta_ou_sem_dados(self):
        self.assertEqual(pd.mmp_por_segundo([200] * 30), [])
        self.assertEqual(pd.mmp_por_segundo(None), [])

    def test_buracos_contam_zero(self):
        m = pd.mmp_por_segundo([200, None, float('nan')] * 40, 60, 60)
        self.assertAlmostEqual(m[0][1], 200 / 3, places=3)


class TestDetetar(unittest.TestCase):
    def test_bloco_longo_da_uma_faixa_com_pico(self):
        # 20 min a 247 W no meio de 60 min a 150 W
        w = [150] * 1200 + [247] * 1200 + [150] * 1200
        f = pd.detetar(pd.mmp_por_segundo(w), CURVA, cp=238.7, wp=21357)
        self.assertEqual(len(f), 1)
        p = f[0]['pico']
        # o pico e' onde a sessao mais passa a curva: aqui os 30 min
        # (215 W contra 207 W), por a curva antiga ser fraca ai'. Os 20 min
        # do bloco estao nas opcoes.
        self.assertEqual(p['t'], 1800)
        self.assertGreater(p['pct'], 100)
        m = {o['t']: o for o in f[0]['opcoes']}
        self.assertEqual(m[1200]['w'], 247.0)
        self.assertLess(p['pct_modelo'], 0)
        self.assertTrue(all(o['t'] % 60 == 0 for o in f[0]['opcoes']))
        self.assertTrue(f[0]['de'] <= 1200 <= f[0]['ate'])

    def test_treino_leve_nao_deteta(self):
        self.assertEqual(pd.detetar(pd.mmp_por_segundo([180] * 3600), CURVA), [])

    def test_fora_da_curva_nao_inventa(self):
        self.assertIsNone(pd._interp_log(CURVA, 30))
        self.assertAlmostEqual(pd._interp_log(CURVA, 1200), 246)


class TestPontosNoAjuste(unittest.TestCase):
    def test_juntar_aos_pontos_do_ajuste(self):
        import api_cp
        dados = {'all_mmp_pts': [(347.0, 180.0), (329.0, 300.0), (270.0, 720.0),
                                 (246.0, 1200.0)],
                 'all_mmp_pts_full': [(347.0, 180.0), (246.0, 1200.0)],
                 'seasons': {'180': 'S25'}}
        pontos = [{'activity_id': 'a', 't': 480, 'w': 285.0, 'season': 'S26', 'uso': 'ajuste'},
                  {'activity_id': 'b', 't': 300, 'w': 335.0, 'season': 'S26', 'uso': 'ajuste'},
                  {'activity_id': 'c', 't': 2400, 'w': 230.0, 'season': 'S26', 'uso': 'validacao'},
                  {'activity_id': 'd', 't': 1800, 'w': 220.0, 'season': 'S20', 'uso': 'ajuste'},
                  {'activity_id': 'e', 't': 900, 'w': 260.0, 'season': 'S26', 'uso': 'ajuste'}]
        usados = api_cp.juntar_pontos_ao_ajuste(dados, pontos, {'S26'}, excluidos={'e'},
                                                sem_dup=True)
        self.assertEqual(sorted(p['activity_id'] for p in usados), ['a', 'b'])
        pts = dict((t, w) for w, t in dados['all_mmp_pts'])
        self.assertEqual(pts[480.0], 285.0)
        self.assertEqual(pts[300.0], 335.0)          # o maior na mesma duracao
        self.assertNotIn(2400.0, pts)                # so' validacao
        self.assertNotIn(1800.0, pts)                # outra season
        self.assertNotIn(900.0, pts)                 # sessao excluida


if __name__ == '__main__':
    unittest.main()
