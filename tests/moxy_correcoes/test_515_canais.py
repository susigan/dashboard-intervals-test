"""5-1-5: canais inválidos ficam fora e o intervalo é o mesmo dos Limiares."""
import math
import os
import sys
import unittest

RAIZ = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, 'utils'))

import api_moxy as am                    # noqa: E402
import interpretacao_515 as it           # noqa: E402


def _sessao():
    """8 degraus de 4 min com 1 min de pausa, 1 Hz: SmO2 desce, THb desce,
    FC sobe. O THb é o que puxa o eixo P/C para cardíaco."""
    t, smo2, thb, hr, blocos = [], [], [], [], []
    s = 0
    for i in range(8):
        for on, dur in ((True, 240), (False, 60)):
            t0 = s
            for k in range(dur):
                t.append(float(s))
                smo2.append(70 - 4 * i - (k / dur) * (6 if on else -6) + math.sin(s / 7))
                thb.append(12.5 - 0.08 * s / 60)
                hr.append(110 + 8 * i + (10 * k / dur if on else -5 * k / dur))
                s += 1
            blocos.append({'t0': float(t0), 't1': float(s - 1), 'on': on,
                           'watts_medio': 150 + 20 * i if on else 80})
    return t, {'smo2': smo2, 'thb': thb, 'heartrate': hr}, blocos


class TestCanais515(unittest.TestCase):
    def test_inval_fica_fora(self):
        t, canais, blocos = _sessao()
        dados = {'canais': canais, 'canais_invalidos': ['thb', 'velocity_smooth']}
        validos, excl = am._canais_validos(dados)
        self.assertNotIn('thb', validos)
        self.assertEqual(excl, ['thb'])        # só os que existem na sessão
        com = it.avaliar(t, canais, [b for b in blocos if b['on']])
        sem = it.avaliar(t, validos, [b for b in blocos if b['on']])
        q = lambda r: {d['pergunta']: d['pontos'] for d in r['pontuacao']['pc']['detalhe']}
        # com THb as perguntas do THb pontuam; sem THb saem da conta
        self.assertTrue(any(q(com).get(k) is not None for k in ('6A', '7A', '9')))
        for k in ('6A', '7A', '8A', '9'):
            self.assertIsNone(q(sem).get(k))
        # o máximo do eixo P/C também encolhe: o score é sobre o que se mediu
        self.assertLess(sem['pontuacao']['pc']['max'], com['pontuacao']['pc']['max'])

    def test_sem_invalidos_nada_muda(self):
        _, canais, _ = _sessao()
        validos, excl = am._canais_validos({'canais': canais})
        self.assertEqual(set(validos), set(canais))
        self.assertEqual(excl, [])

    def test_corte_por_omissao(self):
        p = {'ok': True, 'inicio_s': 60, 'fim_s': 900}
        g = {'inicio_s': 120, 'fim_s': 800}
        f = am._corte_por_omissao
        self.assertEqual(f({'corte_proposto': p}), (60, 900, 'proposto'))
        self.assertEqual(f({'corte_proposto': p, 'corte_guardado': g}), (120, 800, 'guardado'))
        self.assertEqual(f({'corte_guardado': {'inicio_s': None}, 'corte_proposto': p}), (60, 900, 'proposto'))
        # proposta inválida: sessão inteira, como nos Limiares
        self.assertEqual(f({'corte_proposto': dict(p, ok=False)}), (None, None, None))
        self.assertEqual(f({}), (None, None, None))


class TestMecanicosNaoSaoInvalidos(unittest.TestCase):
    def test_potencia_parada_nas_pausas_conta(self):
        import mnirs
        res = {'congelados': {'canais_congelados': {
            'watts': {'pct_da_serie': 25.9, 'valor_preso': 0},
            'cadence': {'pct_da_serie': 26.3, 'valor_preso': 0},
            'thb': {'pct_da_serie': 34.0, 'valor_preso': 12.1}}}}
        self.assertEqual(sorted(mnirs.canais_invalidos(res)['canais']), ['thb'])


if __name__ == '__main__':
    unittest.main()
