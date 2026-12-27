"""Regra das seasons ('margem') na escolha dos MMP do CP.

Caso real (Run, 24/12/2026): o 5 min da season nova (389 W) misturado com
o 12 e o 20 min da anterior (375 e 367 W) dava CP 361 W e W' 8,4 kJ.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'utils'))
import perfil_metabolico as pm  # noqa: E402

DUR = [300, 720, 1200]


def _l(data, season, w300, w720, w1200, w1=None):
    secs = [1, 300, 720, 1200]
    return {'date': data, 'season': season, 'secs': secs,
            'watts': [w1 or w300 * 2, w300, w720, w1200]}


ANTERIOR = [_l('2026-04-23', 'Jan', 412, 360, 350), _l('2026-06-14', 'Jan', 380, 375, 367)]


def _mmp(linhas, activa='Out'):
    r = pm.melhores_mmp(linhas, 'Run', season_activa=activa, modo='margem',
                        duracoes=DUR, chave=DUR)
    return r['mmp'], r['seasons'], r['season_do_conjunto']


class TestRegraSeasons(unittest.TestCase):

    def test_inicio_de_season_usa_a_anterior_inteira(self):
        mmp, sea, conj = _mmp(ANTERIOR)
        self.assertEqual(mmp, {300: 412, 720: 375, 1200: 367})
        self.assertEqual(set(sea.values()), {'Jan'})
        self.assertIsNone(conj)

    def test_valor_fraco_nao_se_mistura(self):
        # o caso de 24/12: 5 min de 389 W (abaixo de 412) nao entra
        mmp, sea, _ = _mmp(ANTERIOR + [_l('2026-12-24', 'Out', 389, 318, 309)])
        self.assertEqual(mmp, {300: 412, 720: 375, 1200: 367})

    def test_pr_acima_entra_logo(self):
        mmp, sea, conj = _mmp(ANTERIOR + [_l('2026-12-24', 'Out', 430, 300, 290)])
        self.assertEqual(mmp[300], 430)
        self.assertEqual(sea[300], 'Out')
        self.assertEqual((mmp[720], mmp[1200]), (375, 367))
        self.assertIsNone(conj)

    def test_tudo_dentro_da_margem_passa_a_valer_a_season_nova(self):
        # 5% abaixo de 412/375/367 = 391,4/356,3/348,7
        mmp, sea, conj = _mmp(ANTERIOR + [_l('2026-12-24', 'Out', 395, 360, 350)])
        self.assertEqual(mmp, {300: 395, 720: 360, 1200: 350})
        self.assertEqual(set(sea.values()), {'Out'})
        self.assertEqual(conj, 'Out')

    def test_um_fora_da_margem_mantem_a_anterior(self):
        mmp, _, conj = _mmp(ANTERIOR + [_l('2026-12-24', 'Out', 395, 360, 340)])
        self.assertEqual(mmp, {300: 412, 720: 375, 1200: 367})
        self.assertIsNone(conj)

    def test_season_sem_testes_nao_serve_de_base(self):
        # 'Mai' foi fraca: nunca valeu, por isso 'Out' compara com 'Jan'
        fraca = [_l('2026-05-20', 'Mai', 300, 250, 240)]
        jan = [_l('2026-01-10', 'Jan', 412, 375, 367)]
        mmp, _, conj = _mmp(jan + fraca + [_l('2026-12-24', 'Out', 330, 280, 270)])
        self.assertEqual(mmp, {300: 412, 720: 375, 1200: 367})
        self.assertIsNone(conj)

    def test_primeira_season_usa_o_que_tem(self):
        mmp, _, conj = _mmp([_l('2026-12-24', 'Out', 389, 318, 309)])
        self.assertEqual(mmp, {300: 389, 720: 318, 1200: 309})
        self.assertEqual(conj, 'Out')

    def test_season_passada_nao_ve_o_futuro(self):
        # pedir a season 'Jan' nao pode usar valores de 'Out'
        mmp, _, _ = _mmp(ANTERIOR + [_l('2026-12-24', 'Out', 450, 420, 410)], activa='Jan')
        self.assertEqual(mmp, {300: 412, 720: 375, 1200: 367})


if __name__ == '__main__':
    unittest.main()
