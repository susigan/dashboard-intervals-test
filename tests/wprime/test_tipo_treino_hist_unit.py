"""HIIT, HIIT longo, comparacao com o objetivo e historico do W'."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'utils'))
sys.path.insert(0, os.path.dirname(__file__))

import historico_treino as ht                   # noqa: E402
from test_classe_treino_unit import analisar, CP, WP    # noqa: E402


class TestClassesNovas(unittest.TestCase):

    def test_hiit_1_30_a_140(self):
        out = analisar([(90, 280, 180, 60)] * 5)
        self.assertEqual(out['classe'], 'HIIT')
        self.assertGreater(out['medidas']['taxa'], 20)

    def test_hiit_longo_2_30(self):
        out = analisar([(150, 260, 180, 60)] * 4)
        self.assertEqual(out['classe'], 'HIIT longo')

    def test_blocos_curtos_a_102_nao_sao_hiit(self):
        out = analisar([(90, 204, 90, 60)] * 6)
        self.assertNotIn(out['classe'], ('HIIT', 'HIIT longo'))

    def test_um_bloco_longo_ate_ao_limite_e_teste(self):
        out = analisar([(1200, 212, 0, 0)])
        self.assertEqual(out['classe'], 'Máximo / teste')

    def test_janelas_de_gasto(self):
        out = analisar([(30, 500, 240, 60)] * 4)
        j = out['gasto_janelas']
        self.assertGreater(j['30'], j['10'])
        self.assertGreaterEqual(j['30'], 40)


class TestObjetivo(unittest.TestCase):

    def test_objetivo_vo2max_numa_sessao_leve(self):
        out = analisar([(300, 206, 180, 60)] * 4)
        it = out['intencao']['VO2max']
        self.assertEqual(it['veredito'], 'abaixo')
        self.assertTrue(any(l['estado'] == 'abaixo' for l in it['linhas']))

    def test_objetivo_resistencia_numa_sessao_forte(self):
        out = analisar([(150, 260, 180, 60)] * 4)
        self.assertEqual(out['intencao']['Resistência']['veredito'], 'acima')

    def test_identificado_bate(self):
        out = analisar([(150, 260, 180, 60)] * 4, rpe=8)
        it = out['intencao'][out['classe']]
        self.assertEqual(it['veredito'], 'bate')
        self.assertEqual(it['rpe']['estado'], 'ok')

    def test_limiar_rpe_7_bate(self):
        # no limiar o W' quase nao desce, mas RPE 7 e' o esperado
        out = analisar([(300, 200, 150, 60)] * 5, rpe=7)
        self.assertEqual(out['classe'], 'Limiar')
        self.assertEqual(out['rpe']['estado'], 'coerente')
        self.assertEqual(out['intencao']['Limiar']['rpe']['estado'], 'ok')
        self.assertFalse(any('RPE' in x['texto'] for x in out['sinais']))

    def test_limiar_nao_bate_com_resistencia(self):
        out = analisar([(300, 200, 150, 60)] * 5, rpe=7)
        it = out['intencao']['Resistência']
        self.assertEqual(it['veredito'], 'acima')
        self.assertEqual(it['rpe']['estado'], 'acima')

    def test_rpe_relido_contra_a_classe_escolhida(self):
        import classe_treino as ct
        out = analisar([(300, 200, 150, 60)] * 5, rpe=7)
        ct.rpe_para_classe(out, 'Resistência')
        self.assertEqual(out['rpe']['estado'], 'acima')
        self.assertTrue(any(x['texto'] == ct.SINAL_RPE for x in out['sinais']))

    def test_recuperacao_tem_leitura(self):
        out = analisar([(90, 280, 180, 60)] * 5)
        self.assertGreater(out['recuperacao']['rec_pct_med'], 50)
        self.assertTrue(out['recuperacao']['linhas'])


class TestPotenciaCongelada(unittest.TestCase):

    def test_pm5_parado_conta_como_zero(self):
        import classe_treino as ct
        # tiro de 20 s a variar, depois o monitor fica parado em 340 W 70 s
        w = [300 + (i % 3) * 20 for i in range(20)] + [340] * 70 + [120 + i % 4 for i in range(60)]
        c = [34 + i % 2 for i in range(20)] + [34] * 70 + [22 + i % 2 for i in range(60)]
        w2, cong = ct.corrigir_congelado(w, c, 'Row')
        self.assertEqual(cong['trechos'], 1)
        self.assertEqual(cong['segundos'], 68)
        self.assertEqual(w2[20:22], [340, 340])
        self.assertTrue(all(x == 0 for x in w2[22:90]))
        # na bike (modo ERG) nao se mexe
        self.assertIsNone(ct.corrigir_congelado(w, c, 'Bike')[1])

    def test_teste_com_potencia_igual_e_cadencia_a_mudar_nao_e_parado(self):
        import classe_treino as ct
        w = [300] * 10 + [310] * 10
        c = [30 + i % 3 for i in range(20)]
        self.assertEqual(ct.trechos_congelados(w, c), [])

    def test_teste_sem_blocos_marcados(self):
        # 20 min a 108% do CP numa so' volta de "recuperacao"
        watts = [100] * 300 + [216] * 1200 + [100] * 300
        ivs = [{'type': 'RECOVERY', 'start_index': 0, 'end_index': len(watts),
                'average_watts': 160, 'elapsed_time': len(watts)}]
        import balance as bal
        import classe_treino as ct
        r = bal.wprime_balance(list(range(len(watts))), watts, CP, WP)
        out = ct.analisar(watts, [150] * len(watts), ivs, r['serie'], CP, WP, 'Ski',
                          kj_acima_cp=r['kj_acima_cp'],
                          zero_acima_cp_s=r.get('zero_acima_cp_s') or 0)
        self.assertEqual(out['classe'], 'Máximo / teste')
        self.assertIn('contínuo', out['motivos'][0])


class TestHistorico(unittest.TestCase):

    def _gravar(self, cn, aid, data, blocos, **kw):
        out = analisar(blocos, **kw)
        s, reps = ht.linha_sessao(aid, data, 'Bike', 200, 20000, 'M1', out)
        return out, s, reps, ht.gravar(cn, s, reps)

    def test_grava_uma_vez_e_resume(self):
        cn = sqlite3.connect(':memory:')
        _, s, reps, mudou = self._gravar(cn, 'a1', '2026-12-01T10:00:00',
                                         [(90, 280, 180, 60)] * 5, rpe=8)
        self.assertTrue(mudou)
        self.assertFalse(ht.gravar(cn, s, reps))
        self.assertEqual(cn.execute('SELECT count(*) FROM wprime_rep').fetchone()[0], 5)
        out, s2, _, _ = self._gravar(cn, 'a2', '2026-12-08T10:00:00',
                                     [(90, 290, 180, 60)] * 5, rpe=8)
        h = ht.resumo(cn, 'Bike', out['classe'], '2026-12-08T10:00:00', s2)
        self.assertEqual(h['n_total'], 1)
        self.assertEqual(len(h['mesma_classe']), 1)
        self.assertTrue(any('30 s' in l['texto'] for l in h['linhas']))

    def test_rpe_abaixo_repetido_e_avisado(self):
        cn = sqlite3.connect(':memory:')
        for i in range(6):
            out, s, _, _ = self._gravar(cn, f'b{i}', f'2026-11-{10 + i}T10:00:00',
                                        [(150, 260, 180, 60)] * 4, rpe=2)
        self.assertEqual(s['estado_rpe'], 'abaixo')
        h = ht.resumo(cn, 'Bike', out['classe'], '2026-11-16T10:00:00', s)
        self.assertTrue(any('abaixo do esperado' in l['texto'] for l in h['linhas']))

    def test_escolha_marca_veredito(self):
        cn = sqlite3.connect(':memory:')
        self._gravar(cn, 'c1', '2026-12-01T10:00:00', [(300, 206, 180, 60)] * 4)
        ht.marcar_escolha(cn, 'c1', 'VO2max', 'abaixo')
        r = cn.execute("SELECT classe_escolhida, veredito FROM wprime_sessao").fetchone()
        self.assertEqual(r, ('VO2max', 'abaixo'))


if __name__ == '__main__':
    unittest.main()
