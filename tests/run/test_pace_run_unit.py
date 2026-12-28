"""Pace da corrida: melhores por duracao, GAP, custo e velocidade critica."""
import os
import sys
import unittest

AQUI = os.path.dirname(__file__)
sys.path[:0] = [os.path.join(AQUI, '..', '..', 'utils')]

import pace_run as pr   # noqa: E402

DUR = [1, 5, 10, 15, 20, 30, 60, 120, 180, 300]


class TestBasico(unittest.TestCase):

    def test_pace_txt(self):
        self.assertEqual(pr.pace_txt(1000 / 300), '5:00')
        self.assertEqual(pr.pace_txt(1000 / 239.8), '4:00')
        self.assertIsNone(pr.pace_txt(0))

    def test_minetti_plano(self):
        self.assertAlmostEqual(pr.custo_minetti(0), 3.6)
        self.assertGreater(pr.custo_minetti(0.1), 3.6)

    def test_salto_do_gps_e_cortado(self):
        d = [0, 4, 8, 60, 64]            # salto de 52 m num segundo
        self.assertEqual(pr.distancia_limpa(d), [0, 4, 8, 8, 12])

    def test_interpola_amostras_de_3_s(self):
        self.assertEqual(pr.por_segundo([0, 3], [0, 12], interpolar=True), [0, 4, 8, 12])
        self.assertEqual(pr.por_segundo([0, 3], [100, 200]), [100, 100, 100, 200])


class TestSessao(unittest.TestCase):

    def test_curvas_e_custo(self):
        # 10 min a 3,5 m/s com um tiro de 60 s a 5 m/s; potencia = 1,4*85*v
        v = [3.5] * 300 + [5.0] * 60 + [3.5] * 240
        dist, acc = [], 0.0
        for x in v:
            acc += x
            dist.append(acc)
        w = [round(1.4 * 85 * x) for x in v]
        t = list(range(len(v)))
        c = pr.curvas_da_sessao(t, dist, [10.0] * len(v), w, 85, DUR)
        i60 = c['secs'].index(60)
        self.assertAlmostEqual(c['vel'][i60], 5.0, places=2)
        self.assertAlmostEqual(c['vel_pot'][i60], 5.0, places=2)
        self.assertAlmostEqual(c['gap'][i60], 5.0, places=2)    # plano: GAP = pace
        self.assertAlmostEqual(c['custo'], 1.4, places=2)

    def test_subida_conta_mais_no_gap(self):
        v = [3.0] * 300
        dist = [3.0 * (i + 1) for i in range(300)]
        alt = [0.06 * d for d in dist]                   # 6% a subir
        c = pr.curvas_da_sessao(list(range(300)), dist, alt, None, None, [120])
        self.assertGreater(c['gap'][0], c['vel'][0] * 1.2)


class TestVelocidadeCritica(unittest.TestCase):

    def test_recupera_cs_e_d_linha(self):
        cs, dl = 4.0, 220.0
        pts = [(t, cs + dl / t) for t in (180, 300, 600, 1200)]
        m = pr.ajustar_cs(pts)
        self.assertAlmostEqual(m['cs'], 4.0, places=3)
        self.assertAlmostEqual(m['d_linha'], 220.0, places=0)
        self.assertLess(m['see_pct'], 0.01)

    def test_poucos_pontos(self):
        self.assertIsNone(pr.ajustar_cs([(180, 4.5), (300, 4.3)]))


class TestEstado(unittest.TestCase):

    def test_suspeito_e_excluido(self):
        hab = pr.custo_habitual([1.38, 1.40, 1.42, 1.41])
        self.assertEqual(pr.estado_recorde(1.41, hab), 'normal')
        self.assertEqual(pr.estado_recorde(1.66, hab), 'suspeito')
        self.assertEqual(pr.estado_recorde(1.66, hab, excluido=True), 'excluido')
        self.assertEqual(pr.estado_recorde(None, hab), 'sem_dados')


if __name__ == '__main__':
    unittest.main()


class TestCSPorSeason(unittest.TestCase):
    """A velocidade critica segue a regra das seasons do CP."""

    def _curva(self, aid, data, vel):
        return {'activity_id': aid, 'date': data, 'weight': 85, 'secs': list(pr.DUR_CS),
                'vel': [vel] * len(pr.DUR_CS), 'gap': None, 'w_vel': None, 'custo': 1.35,
                'saltos_m': 0, 'distancia': 10000, 'gps_mau': False}

    def _melhores(self, curvas):
        import run_curvas as rc
        marcos = [('2026-01-01', 'Jan'), ('2026-10-01', 'Out')]
        return rc._melhores_por_season(curvas, 'vel', 'Out', marcos, 1.35)

    def test_season_nova_lenta_usa_a_anterior(self):
        best, seas = self._melhores([self._curva('a', '2026-04-23', 3.5),
                                     self._curva('b', '2026-12-03', 3.0)])
        self.assertEqual(best[300][0], 3.5)
        self.assertEqual(set(seas.values()), {'Jan'})

    def test_season_nova_dentro_da_margem_passa_a_valer(self):
        best, seas = self._melhores([self._curva('a', '2026-04-23', 3.5),
                                     self._curva('b', '2026-12-03', 3.4)])
        self.assertEqual(best[300][0], 3.4)
        self.assertEqual(best[300][2], 'b')
        self.assertEqual(set(seas.values()), {'Out'})


class TestPaceDosPontosCP(unittest.TestCase):
    """O pace de um ponto do CP e' o real da corrida de onde veio."""

    def test_real_e_equivalente(self):
        import run_curvas as rc
        c = {'activity_id': 'a', 'date': '2026-04-23', 'weight': 85.0, 'custo': 1.4,
             'secs': [60, 300], 'watts': [700, 412], 'vel_pot': [5.0, 3.5],
             'grade_pot': [0, -0.006], 'vel': [], 'gap': [], 'w_vel': []}
        orig = rc.carregar
        outras = [dict(c, activity_id=f'x{i}', date=f'2026-03-0{i}') for i in range(1, 6)]
        rc.carregar = lambda *a, **k: [c] + outras
        try:
            out, eq = rc.paces_dos_pontos([{'t': 300, 'w': 412}, {'t': 720, 'w': 375},
                                           {'t': 60, 'w': 999}],
                                          {'300': '2026-04-23', '720': '2026-06-14'})
        finally:
            rc.carregar = orig
        self.assertEqual(out['300']['origem'], 'real')
        self.assertEqual(out['300']['texto'], pr.pace_txt(3.5) + '/km')
        self.assertEqual(out['720']['origem'], 'equivalente')
        self.assertNotIn('60', out)        # abaixo de 2 min, sem equivalente
        self.assertEqual(eq['peso'], 85.0)


class TestPaceDaSessao(unittest.TestCase):
    """Cartao de recorde: novo melhor pace e pace dentro da margem."""

    def _c(self, aid, data, vel):
        return {'activity_id': aid, 'date': data, 'weight': 85, 'secs': list(pr.DUR_CS),
                'vel': [vel] * len(pr.DUR_CS), 'gap': [], 'w_vel': [], 'custo': 1.35,
                'vel_pot': [], 'grade_pot': [], 'watts': [], 'gps_mau': False}

    def _correr(self, curvas, aid, data):
        import run_curvas as rc
        import api_client
        orig = (rc.carregar, rc._excluidos, getattr(api_client, 'seasons_do_atleta', None))
        rc.carregar = lambda *a, **k: curvas
        rc._excluidos = lambda: set()
        api_client.seasons_do_atleta = lambda: [('2026-01-01', 'Jan'), ('2026-10-01', 'Out')]
        try:
            return rc.pace_da_sessao(aid, data)
        finally:
            rc.carregar, rc._excluidos = orig[0], orig[1]
            if orig[2]:
                api_client.seasons_do_atleta = orig[2]

    def test_novo_melhor(self):
        cs = [self._c('a', '2026-04-23', 3.4), self._c('b', '2026-05-10', 3.5)]
        out = self._correr(cs, 'b', '2026-05-10')
        self.assertTrue(out['novos'])
        self.assertEqual(out['novos'][0]['antes'], pr.pace_txt(3.4))

    def test_dentro_da_margem_da_season_anterior(self):
        cs = [self._c('a', '2026-04-23', 3.5), self._c('b', '2026-12-03', 3.4)]
        out = self._correr(cs, 'b', '2026-12-03')
        self.assertFalse(out['novos'])
        self.assertTrue(out['margem'])
        self.assertEqual(out['margem'][0]['ref_season'], 'Jan')
