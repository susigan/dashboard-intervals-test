"""Metodos por bloco: ultimo minuto, 3 segmentos, Dmax, RPE, alfa1, deriva."""
import os
import sys
import unittest

RAIZ = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, 'utils'))

import metodos_blocos as mb  # noqa: E402


def _sessao(cargas, dur=240, rec=60, fc=None, smo2=None, deriva_smo2=None):
    """Streams a 1 Hz com blocos de trabalho e recuperacao."""
    t, hr, sm, w, blocos = [], [], [], [], []
    tt = 0
    for k, c in enumerate(cargas):
        t0 = tt
        for i in range(dur):
            t.append(tt); w.append(c)
            hr.append(fc[k] - 10 + 10 * min(1, i / 60))
            ds = (deriva_smo2[k] if deriva_smo2 else 0) * max(0, i - 90) / 60
            sm.append(smo2[k] + ds)
            tt += 1
        blocos.append({'on': True, 't0': t0, 't1': tt, 'watts_medio': c})
        for i in range(rec):
            t.append(tt); w.append(50); hr.append(110); sm.append(70); tt += 1
        blocos.append({'on': False, 't0': tt - rec, 't1': tt, 'watts_medio': 50})
    return t, {'heartrate': hr, 'smo2': sm, 'watts': w}, blocos


class TestValores(unittest.TestCase):
    def test_ultimo_minuto_e_blocos_curtos(self):
        t, c, b = _sessao([150, 200], fc=[140, 160], smo2=[70, 60])
        b.append({'on': True, 't0': t[-1] - 30, 't1': t[-1], 'watts_medio': 300})
        bl = mb.valores_por_bloco(t, c, b, {0: 3})
        self.assertEqual(len(bl), 2)              # bloco de 30 s fora
        self.assertAlmostEqual(bl[0]['heartrate_fim'], 140, places=0)
        self.assertEqual(bl[0]['rpe'], 3)


class TestDegraus(unittest.TestCase):
    def test_duas_quebras_na_fc(self):
        cargas = list(range(140, 301, 20))
        # FC: declive baixo, medio, alto com quebras em 180 e 240 W
        fc = [130 + 0.2 * (c - 140) + 0.4 * max(0, c - 180) + 0.8 * max(0, c - 240)
              for c in cargas]
        t, c, b = _sessao(cargas, fc=fc, smo2=[70] * len(cargas))
        bl = mb.valores_por_bloco(t, c, b, {})
        est = mb.metodos_degraus(bl)
        fc3 = [e['watts'] for e in est if e['sinal'] == 'FC'
               and e['metodo'].startswith('3 segmentos')]
        self.assertLess(abs(fc3[0] - 180), 12)
        self.assertLess(abs(fc3[1] - 240), 12)

    def test_rpe_e_alfa(self):
        bl = [{'watts': w, 'rpe': r, 'dfa_a1': a, 'heartrate_fim': 140 + i * 5}
              for i, (w, r, a) in enumerate(zip((150, 180, 210, 240, 270),
                                                (3, 4, 5, 7, 9),
                                                (1.1, 0.9, 0.7, 0.55, 0.4)))]
        est = {(e['limiar'], e['metodo']): e['watts'] for e in mb.metodos_degraus(bl)}
        self.assertEqual(est[('BP1', 'RPE 4')], 180)
        self.assertEqual(est[('BP2', 'RPE 7')], 240)
        self.assertAlmostEqual(est[('BP1', 'α1 = 0.75')], 202.5, places=1)


class TestSeleccaoAutomatica(unittest.TestCase):
    def _bl(self, fc, fr):
        cargas = list(range(140, 301, 20))
        return [{'watts': w, 'heartrate_fim': f, 'respiration_fim': r}
                for w, f, r in zip(cargas, fc, fr)]

    def test_sinal_em_reta_nao_conta(self):
        cargas = list(range(140, 301, 20))
        fc = [120 + 0.3 * (c - 140) + (0.4 if i % 2 else -0.4)
              for i, c in enumerate(cargas)]
        fr = [30 + 0.05 * (c - 140) + 0.3 * max(0, c - 180) + 0.6 * max(0, c - 240)
              for c in cargas]
        est = mb.metodos_degraus(self._bl(fc, fr))
        fc3 = [e for e in est if e['sinal'] == 'FC' and e['metodo'].startswith('3 seg')]
        self.assertTrue(fc3 and all('reta' in e['descartado'] for e in fc3))
        fr3 = [e for e in est if e['sinal'] == 'Respiração' and e['metodo'].startswith('3 seg')]
        self.assertTrue(fr3 and not any(e.get('descartado') for e in fr3))
        # o consenso ignora as que nao contam
        c = mb.consenso_degraus(est, passo=20)
        self.assertEqual(c['bp1']['n'], sum(1 for e in est if e['limiar'] == 'BP1'
                                            and not e.get('descartado')))

    def test_fr_que_abranda_nao_e_bp1(self):
        cargas = list(range(140, 301, 20))
        # sobe, patamar de 200 a 240 W, volta a subir
        fr = [30 + 0.3 * min(c, 200) - 0.3 * 140 + 0.5 * max(0, c - 240) for c in cargas]
        fc = [120 + 0.2 * (c - 140) + 0.4 * max(0, c - 180) + 0.8 * max(0, c - 240)
              for c in cargas]
        est = mb.metodos_degraus(self._bl(fc, fr))
        e1, e2 = [e for e in est if e['sinal'] == 'Respiração'
                  and e['metodo'].startswith('3 seg')]
        self.assertIn('abranda', e1['descartado'])
        self.assertFalse(e2.get('descartado'))

    def test_vst_maioria_dos_sinais_que_informam(self):
        # SmO2 sem relacao com a carga (nao informa); FC e fR derivam acima de 220
        ws = [160, 170, 180, 200, 225, 235]
        L = [{'w': w, 'smo2': d, 'fc': f, 'fr': r} for w, d, f, r in zip(
            ws, [-1.0, -1.2, -0.9, 0.2, 0.1, 0.3],
            [1.5, 2.0, 2.4, 2.6, 6.0, 7.0], [0.5, 0.8, 1.0, 1.2, 3.0, 3.5])]
        sinais, est = mb.estabilidade_por_maioria(L)
        self.assertFalse(sinais['smo2']['informa'])
        self.assertTrue(sinais['fc']['informa'] and sinais['fr']['informa'])
        self.assertEqual(est, [True, True, True, True, False, False])


class TestConsenso(unittest.TestCase):
    def test_bp2_a_menos_de_um_degrau_sai(self):
        # remo: SmO2 plano e depois a cair -- o Dmax apanha o BP1
        est = [{'limiar': 'BP1', 'watts': w, 'bpm': 145} for w in (150, 154, 158)]
        est += [{'limiar': 'BP2', 'watts': w, 'bpm': 160}
                for w in (157, 160, 214, 220, 225)]
        c = mb.consenso_degraus(est, passo=20)
        self.assertEqual(c['bp1']['watts'], 154)
        self.assertEqual(c['bp2']['watts'], 220)
        self.assertEqual(c['bp2']['descartados'], 2)
        self.assertTrue(all(e.get('descartado') for e in est
                            if e['limiar'] == 'BP2' and e['watts'] < 174))
        self.assertTrue(c['ok'])

    def test_passo(self):
        bl = [{'watts': w} for w in (140, 160, 180, 200, 221)]
        self.assertEqual(mb.passo_degraus(bl), 20)


class TestConfirmacao(unittest.TestCase):
    def test_vst_confirma_bp2(self):
        cargas = [190, 205, 215, 240, 250]
        t, c, b = _sessao(cargas, dur=420, fc=[145, 150, 155, 160, 165],
                          smo2=[65] * 5, deriva_smo2=[0, 0.1, 0, -1.0, -1.5])
        bl = mb.valores_por_bloco(t, c, b, {})
        cf = mb.confirmacao_blocos(bl, bp2_de=232)
        self.assertEqual(cf['mlss_smo2']['entre'], [215, 240])
        self.assertTrue(cf['confirmacao_bp2']['confirma'])

    def test_fr_e_o_terceiro_sinal(self):
        # fR estável nos 3 blocos leves, a subir 3 resp/min por min nos 2 de cima
        cargas = [190, 205, 215, 240, 250]
        t, c, b = _sessao(cargas, dur=420, fc=[145, 150, 155, 160, 165],
                          smo2=[65] * 5)
        fr, k = [], 0
        for bl_ in b:
            n = int(bl_['t1'] - bl_['t0'])
            sobe = bl_['on'] and bl_['watts_medio'] >= 240
            fr += [40 + (3 * i / 60 if sobe else 0) for i in range(n)]
        c['respiration'] = fr
        cf = mb.confirmacao_blocos(mb.valores_por_bloco(t, c, b, {}), bp2_de=232)
        self.assertEqual([l['fr_estavel'] for l in cf['blocos']],
                         [True, True, True, False, False])
        self.assertEqual(cf['mlss_fr']['entre'], [215, 240])
        self.assertIn('fR', cf['criterio'])

    def test_avaliar(self):
        self.assertEqual(mb.avaliar(190, (180, 203))['estado'], 'dentro')
        self.assertEqual(mb.avaliar(210, (180, 203))['diferenca'], 7)
        self.assertEqual(mb.avaliar(230, (180, 203))['estado'], 'longe')


if __name__ == '__main__':
    unittest.main()
