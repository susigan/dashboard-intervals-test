"""Formulas dos modelos de 3 parametros: Pmax em t->0 e CP em t->inf, e um
ajuste travado no limite nao aparece como solucao."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'utils'))
import cp_model as c  # noqa: E402

CP, WP, PMAX = 250.0, 20000.0, 1000.0


def morton(t):
    return CP + WP * (PMAX - CP) / (WP + (PMAX - CP) * t)


def ward_smith(t):
    import math
    return WP / t * (1 - math.exp(-t * (PMAX - CP) / WP)) + CP


class TestFormulas(unittest.TestCase):

    def _recupera(self, fit, gerador):
        pts = [(gerador(t), t) for t in (60, 180, 300, 720, 1200)]
        cp, wp, pmax, pp = fit(pts, pmax_ext=PMAX)[:4]
        self.assertAlmostEqual(cp, CP, delta=1.0)
        self.assertAlmostEqual(wp, WP, delta=300)
        for (p, _), q in zip(pts, pp):
            self.assertAlmostEqual(p, q, delta=0.5)

    def test_3p_morton_recupera_cp_e_wprime(self):
        self.assertAlmostEqual(morton(1e7), CP, delta=1)
        self._recupera(c.fit_3p_hyperbolic, morton)

    def test_ward_smith_recupera_cp_e_wprime(self):
        self._recupera(c.fit_ward_smith, ward_smith)

    def test_om3cp_sem_pontos_longos_e_o_3p(self):
        self._recupera(c.fit_om3cp, morton)

    def test_ajuste_preso_ao_limite_nao_conta(self):
        # Pmax de sprint muito acima do que a curva aguenta: os de 3
        # parametros encostam o CP ao tecto
        pts = [(411.0, 60), (347.0, 180), (329.0, 300), (270.0, 720), (246.0, 1200)]
        dados = {'all_mmp_pts': pts[1:], 'all_mmp_pts_full': pts, 'pmax': 1182.0}
        r = c.calcular_cp_completo(dados, 'Bike')
        self.assertIn('3p hiperbolico', r['modelos_no_limite'])
        self.assertNotIn('3p hiperbolico', r['modelos'])
        self.assertEqual(r['melhor']['nome'], 'M1 (WLS-P)')
        self.assertAlmostEqual(r['melhor']['cp'], 238.7, delta=0.1)  # as 4 duracoes


if __name__ == '__main__':
    unittest.main()
