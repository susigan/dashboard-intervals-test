"""resumo_a1: a1 da sessao e por intervalo. Dados ficticios."""
import os, sys, unittest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, ROOT)
import hrv_limiares as hl  # noqa: E402


class ResumoA1(unittest.TestCase):
    def test_sem_a1(self):
        self.assertFalse(hl.resumo_a1({})['ok'])

    def test_regimes_e_artefactos(self):
        a1 = [1.0] * 10 + [0.6] * 10 + [0.4] * 10 + [None] * 5 + [1.0] * 5
        art = [0] * 35 + [20] * 5          # ultimos 5 s descartados
        r = hl.resumo_a1({'dfa_a1': a1, 'artifacts': art})['sessao']
        self.assertEqual(r['regimes_s'], {'AER': 10, 'TRN': 10, 'ANA': 10})
        self.assertEqual(r['validos_s'], 30)
        self.assertEqual(r['pct_valido'], 75.0)

    def test_intervalo_ignora_primeiros_120s(self):
        # 300 s: os primeiros 120 s com a1 do patamar anterior (1.2)
        a1 = [1.2] * 120 + [0.6] * 180
        iv = [{'start_index': 0, 'end_index': 300, 'start_time': 0}]
        lin = hl.resumo_a1({'dfa_a1': a1}, iv)['intervalos'][0]
        self.assertEqual(lin['a1_medio_pos120'], 0.6)
        self.assertEqual(lin['a1_cauda_60'], 0.6)
        self.assertEqual(lin['regime'], 'TRN')
        self.assertFalse(lin['curto'])

    def test_intervalo_curto_sem_cauda(self):
        a1 = [1.0] * 150
        iv = [{'start_index': 0, 'end_index': 150}]
        lin = hl.resumo_a1({'dfa_a1': a1}, iv)['intervalos'][0]
        self.assertIsNone(lin['a1_cauda_60'])
        self.assertIsNone(lin['regime'])
        self.assertTrue(lin['curto'])


if __name__ == '__main__':
    unittest.main()
