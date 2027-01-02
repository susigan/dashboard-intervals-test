"""Zonas por potência com faixas datadas: uma por teste Moxy, estabilidade e aplicação. SQLite temporário."""
import os, sys, tempfile, unittest
from unittest import mock
os.environ['SQLITE_PATH'] = os.path.join(tempfile.mkdtemp(prefix='zp_'), 't.db')
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import db                      # noqa: E402
import zonas_potencia as zp    # noqa: E402

TESTES = [  # como /api/moxy/limiares_gravados
    {'modalidade': 'Row', 'data': '2026-09-10', 'activity_id': 'r3', 'bp1_w': 162.7, 'bp2_w': 222.7, 'fc_valida': 1},
    {'modalidade': 'Row', 'data': '2025-05-22', 'activity_id': 'r2', 'bp1_w': 196.2, 'bp2_w': 233.3,
     'bp1_bpm': 161, 'bp2_bpm': 170, 'fc_valida': 1},
    {'modalidade': 'Row', 'data': '2024-05-31', 'activity_id': 'r1', 'bp1_w': 160.0, 'bp2_w': 205.7,
     'bp1_bpm': 144, 'bp2_bpm': 166, 'fc_valida': 0},
    {'modalidade': 'Row', 'data': '2023-12-13', 'activity_id': 'r0', 'bp1_w': None, 'bp2_w': None},
]


def act(i, dia, tipo='Rowing'):
    return {'id': i, 'type': tipo, 'start_date_local': dia + 'T08:00'}


def falso(pedidos):
    # 10 min a 150 W, 10 min a 200 W, 5 min a 230 W; FC toda a 130 bpm
    return {k: ([{'min': 150, 'max': 150, 'secs': 600}, {'min': 200, 'max': 200, 'secs': 600},
                 {'min': 230, 'max': 230, 'secs': 300}] if k.endswith('|pw')
                else [{'min': 130, 'max': 130, 'secs': 1500}], None) for k in pedidos}


class Faixas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db._conn = None
        db._connect()

    def setUp(self):
        p = mock.patch.object(zp, '_testes_moxy', lambda: TESTES)
        p.start()
        self.addCleanup(p.stop)
        zp.init_schema()
        db._exec("DELETE FROM zonas_atividade")
        db._exec("DELETE FROM faixas_zonas")
        zp.init_schema()

    def row(self, desde):
        return [f for f in zp.faixas() if f['modalidade'] == 'Row' and f['desde'] == desde]

    def test_uma_faixa_por_teste(self):
        zp.init_schema()                                               # não duplica
        self.assertEqual([f['desde'] for f in zp.faixas() if f['modalidade'] == 'Row'],
                         ['2024-05-31', '2025-05-22', '2026-09-10'])   # teste sem BP fica de fora
        self.assertEqual(self.row('2026-09-10')[0]['bp1_w_de'], 149)   # Moxy x VST corrigido
        self.assertEqual((self.row('2025-05-22')[0]['bp1_w_de'], self.row('2025-05-22')[0]['bp1_fc_de']), (196.2, 161))
        self.assertIsNone(self.row('2024-05-31')[0]['bp1_fc_de'])      # FC não válida
        run = [x for x in zp.faixas() if x['modalidade'] == 'Run'][0]
        self.assertEqual((run['bp1_w_de'], run['bp2_w_de'], run['desde']), (340, 405, '2026-01-01'))

    def test_cada_treino_usa_o_teste_em_vigor(self):
        acts = [act('a', '2024-01-10'), act('b', '2024-08-01'), act('c', '2025-07-01'), act('d', '2026-10-01')]
        r = zp.calcular_lote(acts, falso)
        self.assertEqual((r['calculados'], r['faltam']), (4, 0))        # antes do 1.º teste: só repetições
        self.assertEqual(zp.gravados()['a'], {'w': [None, None, None], 'faixa_id': self.row('2024-05-31')[0]['id'],
                                              'reps': [0, 0, 0]})
        g = zp.gravados()
        self.assertEqual(g['b']['w'], [600, 600, 300])                 # 160/205,7
        self.assertEqual(g['c']['w'], [600, 900, 0])                   # 196,2/233,3
        self.assertEqual(g['d']['w'], [0, 1200, 300])                  # 149/211
        rows = [{'id': 'a', 'date': '2024-01-10', 'type': 'Row', 'z1_sec': 7, 'z2_sec': 8, 'z3_sec': 9},
                {'id': 'c', 'date': '2025-07-01', 'type': 'Row', 'z1_sec': 1, 'z2_sec': 1, 'z3_sec': 1},
                {'id': 'x', 'date': '2025-07-02', 'type': 'Row', 'z1_sec': 5, 'z2_sec': 5, 'z3_sec': 5}]
        self.assertEqual(zp.aplicar(rows), 1)
        self.assertEqual(rows[0]['z3_sec'], 9)                         # Intervals.icu intacto
        self.assertFalse(rows[0]['sit_hiit'])                          # mas com SIT/HIIT pela faixa do 1.º teste
        self.assertEqual(rows[1]['z2_sec'], 900)
        self.assertIsNone(rows[2]['z1_sec'])                           # por calcular

    def test_teste_novo_so_afeta_daqui_para_a_frente(self):
        acts = [act('c', '2025-07-01'), act('d', '2026-10-01'), act('e', '2027-02-01')]
        zp.calcular_lote(acts, falso)
        antes = zp.gravados()
        novo = TESTES + [{'modalidade': 'Row', 'data': '2027-01-20', 'activity_id': 'r4',
                          'bp1_w': 175, 'bp2_w': 235}]
        self.assertEqual(zp.sincronizar_testes(novo), 1)
        g = zp.gravados()
        self.assertEqual((g['c'], g['d']), (antes['c'], antes['d']))   # antigos não mudam
        self.assertNotIn('e', g)
        zp.calcular_lote(acts, falso)
        self.assertEqual(zp.gravados()['e']['w'], [600, 900, 0])
        self.assertEqual(self.row('2026-09-10')[0]['bp1_w_de'], 149)   # faixa antiga intacta

    def test_repeticoes_sit_hiit(self):
        ivs = {'icu_intervals': [{'type': 'WORK', 'elapsed_time': 20, 'average_watts': 300}] * 4 +
               [{'type': 'WORK', 'elapsed_time': 60, 'average_watts': 215}] * 2 +
               [{'type': 'WORK', 'elapsed_time': 240, 'average_watts': 205}] * 2 +
               [{'type': 'RECOVERY', 'elapsed_time': 20, 'average_watts': 400}]}
        self.assertEqual(zp.reps_sit_hiit(ivs, 211), [4, 2, 2])
        self.assertTrue(zp.e_sit_hiit([4, 0, 0]))
        self.assertTrue(zp.e_sit_hiit([0, 0, 2]))
        self.assertFalse(zp.e_sit_hiit([2, 2, 1]))

    def test_juntar_repeticoes_sem_mexer_nas_zonas(self):
        acts = [act('d', '2026-10-01')]
        zp.calcular_lote(acts, falso)
        db._exec("UPDATE zonas_atividade SET sit = NULL, hiit_curto = NULL, hiit_longo = NULL")
        zonas = zp.gravados()['d']['w']
        rows = [{'id': 'd', 'date': '2026-10-01', 'type': 'Row'}]
        self.assertEqual(zp.aplicar(rows), 1)                          # falta a leitura dos intervalos
        self.assertNotIn('sit_hiit', rows[0])
        pedidos = []
        def so_intervalos(p):
            pedidos.extend(p)
            return {k: ({'icu_intervals': [{'type': 'WORK', 'elapsed_time': 60, 'average_watts': 250}] * 4}, None)
                    for k in p}
        r = zp.calcular_lote(acts, so_intervalos)
        self.assertEqual(pedidos, ['d|ivs'])                           # sem voltar a pedir os histogramas
        self.assertEqual((r['calculados'], r['faltam']), (1, 0))
        g = zp.gravados()['d']
        self.assertEqual((g['w'], g['reps']), (zonas, [0, 4, 0]))
        rows = [{'id': 'd', 'date': '2026-10-01', 'type': 'Row'}]
        self.assertEqual(zp.aplicar(rows), 0)
        self.assertTrue(rows[0]['sit_hiit'])

    def test_antes_do_primeiro_teste_usa_a_faixa_do_primeiro(self):
        pedidos = []
        def so_intervalos(p):
            pedidos.extend(p)
            return {k: ({'icu_intervals': [{'type': 'WORK', 'elapsed_time': 30, 'average_watts': 250}] * 5}, None)
                    for k in p}
        r = zp.calcular_lote([act('a', '2024-01-10')], so_intervalos)
        self.assertEqual(pedidos, ['a|ivs'])                           # sem histogramas: zonas ficam da Intervals.icu
        self.assertEqual((r['calculados'], r['faltam']), (1, 0))
        self.assertEqual(zp.gravados()['a']['reps'], [5, 0, 0])        # 250 ≥ 1,2 × 205,7 (BP2 de 2024-05-31)
        rows = [{'id': 'a', 'date': '2024-01-10', 'type': 'Row', 'z1_sec': 7, 'z2_sec': 8, 'z3_sec': 9}]
        self.assertEqual(zp.aplicar(rows), 0)
        self.assertEqual((rows[0]['z1_sec'], rows[0]['sit_hiit']), (7, True))

    def test_migra_versao_1(self):
        zp._inserir_faixa('Row', '2026-01-01', (149, 162), (211, 223), (None, None), (None, None), zp._ORIGEM_V1)
        db._exec("INSERT INTO zonas_atividade (activity_id, modalidade, data) VALUES ('v1', 'Row', '2026-03-01')")
        zp.init_schema()
        self.assertEqual(self.row('2026-01-01'), [])
        self.assertNotIn('v1', zp.gravados())

    def test_teste_ignorado_usa_o_seguinte(self):
        ski = [{'modalidade': 'Ski', 'data': '2024-01-10', 'activity_id': 's1', 'bp1_w': 150, 'bp2_w': 210},
               {'modalidade': 'Ski', 'data': '2024-06-03', 'activity_id': 's2', 'bp1_w': 194.8, 'bp2_w': 203.2},
               {'modalidade': 'Ski', 'data': '2024-11-20', 'activity_id': 's3', 'bp1_w': 188.1, 'bp2_w': 215.4}]
        f = {x[1]: x for x in zp.faixas_dos_testes(ski)}
        self.assertEqual((f['2024-06-03'][2], f['2024-06-03'][3]), ((188.1, 188.1), (215.4, 215.4)))
        self.assertIn('ignorado', f['2024-06-03'][6])
        self.assertEqual(f['2024-01-10'][2], (150, 150))

    def test_troca_faixa_ja_gravada_do_ignorado(self):
        ski = [{'modalidade': 'Ski', 'data': '2025-05-24', 'activity_id': 's4', 'bp1_w': 202.8, 'bp2_w': 206.9},
               {'modalidade': 'Ski', 'data': '2026-01-13', 'activity_id': 's5', 'bp1_w': 156.7, 'bp2_w': 203.9}]
        zp._inserir_faixa('Ski', '2025-05-24', (202.8, 202.8), (206.9, 206.9), (None, None), (None, None),
                          'Teste Moxy 2025-05-24 (s4)')
        zp.calcular_lote([act('k', '2025-07-01', 'NordicSki'), act('m', '2025-04-01', 'NordicSki')], falso)
        self.assertIn('k', zp.gravados())
        zp.sincronizar_testes(ski)
        nova = [x for x in zp.faixas() if x['modalidade'] == 'Ski' and x['desde'] == '2025-05-24'][0]
        self.assertEqual(nova['bp1_w_de'], 156.7)
        self.assertNotIn('k', zp.gravados())                           # volta a calcular

    def test_recusa(self):
        with self.assertRaises(ValueError):
            zp.adicionar_faixa('Row', '2025-05-22', (1, 2), (3, 4))     # mesma data
        with self.assertRaises(ValueError):
            zp.adicionar_faixa('Row', '2026-05-01', (300, 300), (200, 200))
