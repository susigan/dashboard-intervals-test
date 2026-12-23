"""Testes da classe de treino pelo W' (utils/classe_treino.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'utils'))

import balance as bal          # noqa: E402
import classe_treino as ct     # noqa: E402

CP, WP = 200.0, 20000.0


def sessao(blocos, fc_base=120):
    """blocos: lista de (dur_s, watts, rec_s, watts_rec). Devolve
    watts, fc, intervalos e o resultado do W'."""
    watts, ivs, t = [], [], 0
    for dur, w, rec, wr in blocos:
        ivs.append({'type': 'WORK', 'start_index': t, 'end_index': t + dur,
                    'average_watts': w, 'elapsed_time': dur})
        watts += [w] * dur
        t += dur
        if rec:
            ivs.append({'type': 'RECOVERY', 'start_index': t, 'end_index': t + rec,
                        'average_watts': wr, 'elapsed_time': rec})
            watts += [wr + (j % 2) for j in range(rec)]
            t += rec
    fc = [fc_base + max(0, w - 100) * 0.2 for w in watts]
    tempo = list(range(len(watts)))
    r = bal.wprime_balance(tempo, watts, CP, WP)
    return watts, fc, ivs, r


def analisar(blocos, mod='Bike', **kw):
    watts, fc, ivs, r = sessao(blocos, kw.pop('fc_base', 120))
    return ct.analisar(watts, fc, ivs, r['serie'], CP, WP, mod,
                       kj_acima_cp=r['kj_acima_cp'],
                       zero_acima_cp_s=r.get('zero_acima_cp_s') or 0, **kw)


AQ_BIKE = [(300, 80, 60, 50), (300, 100, 60, 50), (300, 120, 60, 50),
           (300, 140, 60, 50), (300, 160, 120, 50)]


class TestClasse(unittest.TestCase):

    def test_aquecimento_fica_fora_da_classe(self):
        out = analisar(AQ_BIKE + [(1800, 130, 0, 0)])
        self.assertEqual(len(out['aquecimento']), 5)
        self.assertEqual(out['classe'], 'Resistência')
        self.assertTrue(all('n' in r for r in out['reps']))

    def test_blocos_pouco_acima_do_cp(self):
        out = analisar(AQ_BIKE + [(300, 215, 180, 60)] * 5)
        self.assertEqual(out['classe'], 'Limiar alto')
        self.assertEqual([r['n'] for r in out['reps']], [1, 2, 3, 4, 5])

    def test_vo2max_com_descanso_longo(self):
        # descanso de 5 min nao impede a classe de VO2max
        out = analisar([(240, 260, 300, 60)] * 5)
        self.assertEqual(out['classe'], 'VO2max')

    def test_intermitente(self):
        out = analisar([(30, 320, 15, 80)] * 12)
        self.assertEqual(out['classe'], 'VO2max intermitente')

    def test_30_15_forte_nao_e_sprint(self):
        # 30 s a 150% do CP com 15 s de descanso: intermitente, nao sprint
        out = analisar([(30, 300, 15, 100)] * 8)
        self.assertEqual(out['classe'], 'VO2max intermitente')

    def test_sit_com_descanso_longo_e_sprint(self):
        out = analisar([(20, 600, 240, 80)] * 6)
        self.assertEqual(out['classe'], 'Sprints / anaeróbio')

    def test_tempo(self):
        out = analisar([(1200, 165, 180, 80)] * 2)
        self.assertEqual(out['classe'], 'Tempo')

    def test_sit_de_30s_com_descanso_longo(self):
        out = analisar([(31, 520, 240, 80)] * 4)
        self.assertEqual(out['classe'], 'Sprints / anaeróbio')

    def test_voltas_paradas_passam_a_descanso(self):
        # erg Concept2: no descanso a potencia fica parada no ultimo valor
        watts, ivs, t = [], [], 0
        for k in range(10):
            ws = [230 + (j % 3) for j in range(45)]
            ivs.append({'type': 'WORK', 'start_index': t, 'end_index': t + 45,
                        'average_watts': 231})
            watts += ws
            t += 45
            ivs.append({'type': 'WORK', 'start_index': t, 'end_index': t + 15,
                        'average_watts': 232})
            watts += [232] * 15
            t += 15
        novos, notas = ct.normalizar_intervalos(watts, ivs, CP, 'Row')
        self.assertEqual(sum(1 for v in novos if v['type'] == 'RECOVERY'), 10)
        self.assertTrue(notas)

    def test_bloco_com_30_15_juntas_e_separado(self):
        watts = ([300] * 30 + [0] * 15) * 8
        ivs = [{'type': 'WORK', 'start_index': 0, 'end_index': len(watts),
                'average_watts': 200}]
        novos, notas = ct.normalizar_intervalos(watts, ivs, CP, 'Bike')
        self.assertEqual(sum(1 for v in novos if v['type'] == 'WORK'), 8)

    def test_limiar(self):
        out = analisar([(720, 190, 180, 80)] * 3)
        self.assertEqual(out['classe'], 'Limiar')


class TestRpe(unittest.TestCase):

    def test_rpe_leve_com_w_gasto(self):
        out = analisar([(240, 260, 300, 60)] * 5, rpe=3)
        self.assertEqual(out['rpe']['estado'], 'abaixo')

    def test_rpe_duro_sem_w(self):
        out = analisar([(1800, 150, 0, 0)], rpe=9)
        self.assertEqual(out['rpe']['estado'], 'acima')

    def test_sem_rpe(self):
        out = analisar([(1800, 150, 0, 0)])
        self.assertEqual(out['rpe']['estado'], 'sem_rpe')


class TestSinais(unittest.TestCase):

    def test_tudo_ok(self):
        out = analisar([(300, 215, 180, 60)] * 5)
        self.assertEqual(out['sinais'][0]['nivel'], 'ok')

    def test_queda_de_potencia_e_bloco_curto(self):
        out = analisar([(300, 230, 180, 60), (300, 228, 180, 60),
                        (300, 205, 180, 60), (180, 200, 0, 0)])
        textos = ' '.join(s['texto'] for s in out['sinais'])
        self.assertIn('caiu', textos)
        self.assertIn('mais curto', textos)

    def test_aquecimento_com_fc_alta(self):
        hist = {160: [140, 141, 139, 140, 142, 140]}
        out = analisar(AQ_BIKE + [(1800, 150, 0, 0)], fc_base=135,
                       historico_aquecimento=hist)
        textos = ' '.join(s['texto'] for s in out['sinais'])
        self.assertIn('acima do habitual', textos)


if __name__ == '__main__':
    unittest.main()
