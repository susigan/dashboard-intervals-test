"""Propostas da auditoria do CP-Model: VO2max pelos 5 min, residuos de todos
os modelos com o ponto de 60 min, as 4 duracoes sempre, e a curva completa."""
import os
import sys
import unittest

RAIZ = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, 'utils'))
sys.path.insert(0, os.path.dirname(__file__))

import cp_model as c  # noqa: E402
import perfil_metabolico as pm  # noqa: E402

BIKE = [(411.0, 60), (347.0, 180), (329.0, 300), (270.0, 720), (246.0, 1200)]


class TestVo2max(unittest.TestCase):

    def test_hawley_e_sitko_pelos_5_min(self):
        h, s = pm.vo2max_5min(329.0, 84.7)
        self.assertAlmostEqual(h, 329 / 84.7 * 10.8 + 7, places=6)
        self.assertAlmostEqual(s, 16.6 + 8.87 * 329 / 84.7, places=6)

    def test_row_nao_usa_o_minuto(self):
        # com o 1 min (600 W) na media o VO2max saia ~64; so' com 5 min, ~45
        r = pm.calcular('Row', {60: 600.0, 300: 302.0, 720: 236.0},
                        peso=84.7, altura_cm=180, idade=45, pmax=772)
        self.assertLess(r['vo2max'], 50)
        self.assertIsNotNone(r['vo2max_sitko'])


class TestCpCompleto(unittest.TestCase):

    def setUp(self):
        dados = {'all_mmp_pts': BIKE[1:], 'all_mmp_pts_full': BIKE,
                 'pmax': 1182.0, 'mmp60_val': 206.0}
        self.r = c.calcular_cp_completo(dados, 'Bike')

    def test_usa_as_4_duracoes(self):
        self.assertEqual([p['t'] for p in self.r['melhor']['pontos_usados']],
                         [180, 300, 720, 1200])

    def test_residuos_de_cada_modelo_com_validacao(self):
        for nome, m in self.r['modelos'].items():
            ts = [x['t'] for x in m['residuos']]
            self.assertIn(3600, ts, nome)
            val = [x for x in m['residuos'] if x['validacao']][0]
            self.assertAlmostEqual(val['previsto'], m['cp'] + m['wp'] / 3600, delta=0.2)

    def test_ponto_acima_da_curva(self):
        self.assertEqual(self.r['pontos_acima_da_curva'], [300])


class TestCurvaCompleta(unittest.TestCase):

    def test_nunca_sobe_com_a_duracao(self):
        import api_cp
        regs = [{'date': '2026-11-01', 'season': 'S', 'secs': [1, 5, 60, 300],
                 'watts': [900, 950, 400, 320]},
                {'date': '2026-11-02', 'season': 'S', 'secs': [1, 60, 300, 1200],
                 'watts': [1000, 380, 330, 250]},
                {'date': '2025-11-02', 'season': 'X', 'secs': [300], 'watts': [500]}]
        cur = api_cp._curva_completa(regs, 'S')[0]
        ws = [p['w'] for p in cur]
        self.assertEqual(ws, sorted(ws, reverse=True))
        self.assertEqual({p['t']: p['w'] for p in cur}[300], 330)   # a season X fica de fora
        self.assertEqual(cur[0], {'t': 1, 'w': 1000, 'data': '2026-11-02'})

    def test_usa_todas_as_duracoes_sem_cortes_e_com_data(self):
        import api_cp
        regs = [{'date': '2026-05-01', 'season': 'S',
                 'secs': [1, 5, 10, 45, 90, 240, 420],
                 'watts': [1500, 700, 650, 500, 420, 330, 300]}]
        cur = {p['t']: p for p in api_cp._curva_completa(regs, None, 'Run')[0]}
        self.assertEqual(sorted(cur), [1, 5, 10, 45, 90, 240, 420])
        self.assertEqual(cur[1]['w'], 1500)            # o valor da Intervals.icu
        self.assertEqual(cur[1]['data'], '2026-05-01')

    def test_teto_corta_e_aponta_a_sessao(self):
        import api_cp
        regs = [{'date': '2026-05-17', 'season': 'S', 'activity_id': 'i1',
                 'secs': [1, 5, 60], 'watts': [1501, 1372, 775]},
                {'date': '2026-05-01', 'season': 'S', 'activity_id': 'i2',
                 'secs': [1, 5, 60], 'watts': [770, 700, 500]}]
        cur, acima = api_cp._curva_completa(regs, None, 'Run', 900)
        cur = {p['t']: p['w'] for p in cur}
        self.assertEqual(cur, {1: 770, 5: 700, 60: 500})   # a sessao i1 sai toda
        self.assertEqual(acima, [{'activity_id': 'i1', 'data': '2026-05-17',
                                  't': 1, 'w': 1501}])
        # marcada como pico: continua cortada, mas deixa de ser apontada
        cur2, acima2 = api_cp._curva_completa(regs, None, 'Run', 900, {'i1'})
        self.assertEqual(acima2, [])
        self.assertEqual({p['t']: p['w'] for p in cur2}[1], 770)
        # teto actualizado para 1501: o valor entra
        cur3, acima3 = api_cp._curva_completa(regs, None, 'Run', 1501)
        self.assertEqual({p['t']: p['w'] for p in cur3}[1], 1501)
        self.assertEqual(acima3, [])

    def test_inclui_as_seasons_de_onde_vem_os_mmp(self):
        import api_cp
        regs = [{'date': '2026-11-01', 'season': 'S', 'secs': [300], 'watts': [250]},
                {'date': '2025-06-01', 'season': 'X', 'secs': [300], 'watts': [330]},
                {'date': '2024-06-01', 'season': 'Y', 'secs': [300], 'watts': [999]}]
        cur = api_cp._curva_completa(regs, {'S', 'X'})[0]
        self.assertEqual(cur, [{'t': 300, 'w': 330, 'data': '2025-06-01'}])


if __name__ == '__main__':
    unittest.main()
