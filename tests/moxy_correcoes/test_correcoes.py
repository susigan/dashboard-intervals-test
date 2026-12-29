"""Correcoes da tab Moxy: HHb, CER, plato, MLSS, rede causal e coerencia."""
import math
import os
import random
import sys
import unittest

RAIZ = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, 'utils'))

import api_moxy as am            # noqa: E402
import nirs_breakpoints as nbk   # noqa: E402
import rede_causal as rc         # noqa: E402


class TestHHb(unittest.TestCase):
    def test_diffhb_nao_e_hhb(self):
        self.assertNotIn('DiffHb', am.CANAIS['hhb'])
        self.assertIn('DiffHb', am.CANAIS['diffhb'])


class TestCER(unittest.TestCase):
    def test_duracoes_quase_iguais_sao_uma(self):
        self.assertEqual(nbk.duracoes_distintas([239, 240, 241, 242]), [240])
        self.assertEqual(nbk.duracoes_distintas([180, 300, 301, 720]), [180, 300, 720])

    def test_recusa_sem_tres_duracoes(self):
        r = nbk.cer([(-0.02, 239), (-0.03, 240), (-0.05, 242)], ate_exaustao=True)
        self.assertFalse(r['ok'])
        self.assertEqual(r['duracoes_distintas'], [240])

    def test_ajusta_com_tres_duracoes(self):
        # delta = CER + M/t com CER=-0.01 e M=-6
        pts = [(-0.01 - 6 / t, t) for t in (180, 300, 720)]
        r = nbk.cer(pts, ate_exaustao=True)
        self.assertTrue(r['ok'])
        self.assertAlmostEqual(r['cer_pct_por_s'], -0.01, places=3)

    def test_taxa_no_melhor_esforco(self):
        watts = [100] * 100 + [300] * 200 + [100] * 100
        smo2 = [60.0] * 100 + [60 - 0.1 * i for i in range(200)] + [50.0] * 100
        r = nbk.taxa_no_melhor_esforco(watts, smo2, 200)
        self.assertEqual(r['inicio_s'], 100)
        self.assertEqual(r['watts'], 300)
        self.assertLess(r['delta_smo2_por_s'], -0.08)

    def test_taxa_sem_smo2_suficiente(self):
        self.assertIsNone(nbk.taxa_no_melhor_esforco([200] * 300, [None] * 300, 200))


class TestPlato(unittest.TestCase):
    def test_ignora_buracos(self):
        ys = [None] * 40 + [50.0] * 200
        r = nbk.plato(list(range(len(ys))), ys)
        self.assertTrue(r['ok'])


class TestMLSS(unittest.TestCase):
    def _sessao(self, declives, dur=480):
        t, s, blocos = [], [], []
        for k, d in enumerate(declives):
            t0 = k * dur
            for i in range(dur):
                t.append(t0 + i)
                s.append(60 + d * i / 60 + random.gauss(0, 0.3))
            blocos.append({'on': True, 't0': t0, 't1': t0 + dur - 1,
                           'watts_medio': 200 + 10 * k})
        return t, s, blocos

    def test_decide_pelo_bloco_inteiro(self):
        random.seed(1)
        t, s, b = self._sessao([0.0, 0.1, -0.1, -1.5, -2.0])
        r = nbk.mlss_por_dessaturacao(t, s, b)
        self.assertTrue(r['ok'])
        self.assertEqual(r['mlss_entre'], [220, 230])

    def test_bloco_curto_nao_entra_no_aviso(self):
        random.seed(2)
        t, s, b = self._sessao([0.0, -2.0])
        b.append({'on': True, 't0': t[-1] + 1, 't1': t[-1] + 2, 'watts_medio': 260})
        r = nbk.mlss_por_dessaturacao(t, s, b)
        self.assertIsNone(r.get('aviso_duracao'))


class TestRede(unittest.TestCase):
    def _canais(self):
        random.seed(3)
        n = 400
        w = [150 + 50 * math.sin(i / 40) for i in range(n)]
        hr = [100 + 0.3 * w[max(0, i - 5)] + random.gauss(0, 1) for i in range(n)]
        sm = [80 - 0.1 * hr[max(0, i - 5)] + random.gauss(0, 0.5) for i in range(n)]
        return {'watts': w, 'heartrate': hr, 'smo2': sm,
                'smo2_sem_filtro': [x + random.gauss(0, 0.2) for x in sm]}

    def test_copia_do_smo2_nao_entra(self):
        r = rc.rede(self._canais())
        nos = {a.get('de') for a in r.get('arestas', [])} | \
              {a.get('para') for a in r.get('arestas', [])}
        self.assertNotIn('smo2_sem_filtro', nos)

    def test_percentagem_e_saldo_concordam(self):
        r = rc.rede(self._canais())
        lim = r.get('limitador') or {}
        if lim.get('sistema'):
            pct = lim['controlo_pct']
            self.assertEqual(lim['sistema'], max(pct, key=pct.get))


class TestCoerencia(unittest.TestCase):
    def _cons(self, p1, p2, bpm1=150, bpm2=162):
        r = lambda a, b, bpm: {'ok': True, 'de': a, 'ate': b,
                               'estimativas': [{'watts': a, 'bpm': bpm}]}
        return {'primeiro': r(*p1, bpm1), 'segundo': r(*p2, bpm2)}

    def test_coerente(self):
        c = am._coerencia_com_testes(self._cons((185, 200), (235, 245)), 'Bike')
        self.assertTrue(c['ok'])
        self.assertEqual(c['n_passou'], c['n_testes'])

    def test_bp1_acima(self):
        c = am._coerencia_com_testes(self._cons((207, 212), (232, 245), 161, 164), 'Ski')
        self.assertIn('48 W acima', c['testes'][0]['detalhe'])
        self.assertEqual(c['veredicto'], 'parcialmente coerente')

    def test_sem_referencia(self):
        self.assertFalse(am._coerencia_com_testes(self._cons((1, 2), (3, 4)), 'Run')['ok'])


if __name__ == '__main__':
    unittest.main()


class TestEsforcosCP(unittest.TestCase):
    """No Postgres a coluna secs vem como texto; o filtro e' em Python."""

    def test_secs_em_texto_e_excluidos(self):
        from unittest import mock
        import api_cp
        import db
        # uma linha por actividade, com as listas em JSON (texto no Postgres)
        linhas = [('2026-10-18', '[120, 720, 721]', '[300, 280, 400]', 'i1'),  # 720 s a 96%
                  ('2026-10-01', '[300]', '[300]', 'i2'),                      # marcado como erro
                  ('2026-10-01', [480], [150], 'i3')]                          # longe do modelo
        with mock.patch.object(api_cp, 'cp_na_data',
                               return_value={'cp_w': 250.0, 'wp_j': 18000.0}), \
             mock.patch.object(api_cp, '_variantes', return_value=['Rowing']), \
             mock.patch.object(api_cp, 'excluidos', return_value=['i2']), \
             mock.patch.object(db, '_exec', return_value=linhas), \
             mock.patch.object(db, 'get_streams', return_value=(None, None), create=True), \
             mock.patch('api_client.icu_get', return_value=(None, 'sem rede')):
            r = am._esforcos_maximos_com_smo2('Row')
        self.assertNotIn('erro', r)
        self.assertEqual(r['candidatos'], 1)


class TestLimiaresGravados(unittest.TestCase):
    def _conn(self):
        import sqlite3
        import moxy_vst_schema
        c = sqlite3.connect(':memory:')
        moxy_vst_schema.aplicar_schema(c)
        return c

    def test_grava_le_e_guarda_historico(self):
        import drive_db_moxy_vst as mv
        c = self._conn()
        base = {'activity_id': 'i1', 'modalidade': 'Bike', 'data': '2026-09-24',
                'bp1_w': 200.0, 'bp1_de': 198.0, 'bp1_ate': 210.0,
                'bp2_w': 240.0, 'coerencia': 'coerente com os testes'}
        mv.upsert_moxy_limiares(c, dict(base, versao_analise='2026-08-30', bp1_w=190.0))
        mv.upsert_moxy_limiares(c, dict(base, versao_analise='2026-12-29'))
        mv.upsert_moxy_limiares(c, dict(base, versao_analise='2026-12-29', bp2_w=238.0))
        atual = mv.listar_moxy_limiares(c, 'Bike')
        self.assertEqual(len(atual), 1)
        self.assertEqual(atual[0]['versao_analise'], '2026-12-29')
        self.assertEqual(atual[0]['bp2_w'], 238.0)
        self.assertEqual(len(mv.listar_moxy_limiares(c, 'Bike', todas_versoes=True)), 2)
        self.assertEqual(mv.listar_moxy_limiares(c, 'Row'), [])

    def test_bp_do_consenso(self):
        r = {'ok': True, 'mediana': 200.0, 'dispersao_pct': 10,
             'estimativas': [{'watts': 195, 'bpm': 144}, {'watts': 200, 'bpm': 146},
                             {'watts': 205, 'bpm': 190, 'implausivel': True}]}
        self.assertEqual(am._bp_do_consenso(r), (200.0, 146))
        self.assertIsNone(am._bp_do_consenso(dict(r, dispersao_pct=25)))
        self.assertIsNone(am._bp_do_consenso({'ok': False}))

    def test_linha_limiares(self):
        lim = {'modalidade': 'Ski', 'tipo_sessao': {'tipo': 'escada (teste de degraus)'},
               'limiares_consenso': {'primeiro': {'de': 140, 'ate': 160, 'n': 3},
                                     'segundo': {'de': 185, 'ate': 205, 'n': 2},
                                     'avisos': []},
               'mlss_dessaturacao': {'ok': True, 'mlss_estimado': 190, 'mlss_entre': [180, 200]},
               'bp_hhb': {'bp1_w': 150, 'independente': False, 'thb_variacao_pct': 0.5},
               'cer': {'ok': False}, 'coerencia': {'ok': True, 'veredicto': 'coerente com os testes',
                                                   'n_passou': 5, 'n_testes': 5, 'avisos': []}}
        l = am._linha_limiares('i9', lim, '2026-10-07', 'consenso', (150, 145, 195, 163),
                               {'sistema': 'cardiaco'}, {}, '2026-12-29')
        self.assertEqual((l['bp1_de'], l['bp2_ate'], l['mlss_w']), (140, 205, 190))
        self.assertEqual((l['hhb_independente'], l['cer_ok']), (0, 0))
        import drive_db_moxy_vst as mv
        self.assertEqual(set(l), set(mv.MOXY_LIMIARES_COLS))


class TestRpeLigacaoEmprestada(unittest.TestCase):
    """No Salvar da VST a base Moxy/VST esta' com uma escrita aberta: o RPE
    tem de se ler por essa ligacao, nao por uma nova (database is locked)."""

    def test_le_pela_ligacao_aberta_e_nao_a_fecha(self):
        import sqlite3
        import drive_db_perfil as ddp
        cn = sqlite3.connect(':memory:')
        cn.execute("CREATE TABLE activity_interval_rpe (activity_id TEXT, "
                   "start_time REAL, rpe REAL)")
        cn.execute("INSERT INTO activity_interval_rpe VALUES ('i1', 901, 3), "
                   "('i1', 1201, 4), ('i1', 1501, 0)")
        orig = ddp.get_conn
        ddp.get_conn = lambda: (_ for _ in ()).throw(RuntimeError('sem perfil'))
        am._RPE_CONN.cn = cn
        try:
            self.assertEqual(am._rpe_por_t0('i1'), {901.0: 3, 1201.0: 4})
        finally:
            am._RPE_CONN.cn = None
            ddp.get_conn = orig
        cn.execute("SELECT 1")     # continua aberta


class TestCerAjuste(unittest.TestCase):
    def test_r2_baixo_nao_e_valido(self):
        # Row em producao: 4 ensaios, r2 0,29
        r = nbk.cer([(-0.135, 180), (-0.142, 182), (-0.069, 720), (-0.182, 300)],
                    ate_exaustao=True)
        self.assertTrue(r['ok'])
        self.assertLess(r['r2'], nbk.CER_R2_MIN)
        self.assertFalse(r['valido'])
        self.assertIn('ajuste fraco', r['aviso'])

    def test_bom_ajuste_e_valido(self):
        cer_v, m = -0.03, -30.0
        r = nbk.cer([(cer_v + m / t, t) for t in (180, 300, 720)],
                    ate_exaustao=True)
        self.assertTrue(r['valido'])
        self.assertIsNone(r['aviso'])
