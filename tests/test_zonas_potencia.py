"""Zonas por potência com faixas datadas: estabilidade, faixa nova e aplicação. SQLite temporário."""
import os, sys, tempfile, unittest
os.environ['SQLITE_PATH'] = os.path.join(tempfile.mkdtemp(prefix='zp_'), 't.db')
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import db                      # noqa: E402
import zonas_potencia as zp    # noqa: E402


def act(i, dia, tipo='Rowing'):
    return {'id': i, 'type': tipo, 'start_date_local': dia + 'T08:00'}


def falso(pedidos):
    # 10 min a 140 W, 10 min a 180 W, 5 min a 230 W; FC toda a 130 bpm
    return {k: ([{'min': 140, 'max': 140, 'secs': 600}, {'min': 180, 'max': 180, 'secs': 600},
                 {'min': 230, 'max': 230, 'secs': 300}] if k.endswith('|pw')
                else [{'min': 130, 'max': 130, 'secs': 1500}], None) for k in pedidos}


class Faixas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db._conn = None
        db._connect()
        zp.init_schema()

    def setUp(self):
        db._exec("DELETE FROM zonas_atividade")
        db._exec("DELETE FROM faixas_zonas")
        zp.init_schema()

    def test_iniciais_e_nao_duplica(self):
        zp.init_schema()
        f = zp.faixas()
        self.assertEqual(sorted(x['modalidade'] for x in f), ['Bike', 'Row', 'Run', 'Ski'])
        run = [x for x in f if x['modalidade'] == 'Run'][0]
        self.assertEqual((run['bp1_w_de'], run['bp2_w_de'], run['desde']), (340, 405, '2026-01-01'))

    def test_calculo_e_aplicacao(self):
        acts = [act('a', '2026-03-01'), act('b', '2025-12-30')]
        r = zp.calcular_lote(acts, falso)
        self.assertEqual((r['calculados'], r['faltam']), (1, 0))        # 2025 fica de fora
        rows = [{'id': 'a', 'date': '2026-03-01', 'type': 'Row', 'z1_sec': 1, 'z2_sec': 1, 'z3_sec': 1},
                {'id': 'x', 'date': '2026-03-02', 'type': 'Bike', 'z1_sec': 5, 'z2_sec': 5, 'z3_sec': 5},
                {'id': 'b', 'date': '2025-12-30', 'type': 'Row', 'z1_sec': 7, 'z2_sec': 8, 'z3_sec': 9}]
        self.assertEqual(zp.aplicar(rows), 1)
        self.assertEqual([rows[0][k] for k in ('z1_sec', 'z2_sec', 'z3_sec')], [600, 600, 300])  # Row 149/211
        self.assertIsNone(rows[1]['z1_sec'])                           # por calcular
        self.assertEqual(rows[2]['z3_sec'], 9)                         # 2025 intacto

    def test_teste_novo_so_afeta_daqui_para_a_frente(self):
        acts = [act('a', '2026-03-01'), act('c', '2026-10-01')]
        zp.calcular_lote(acts, falso)
        antes = zp.gravados()
        zp.adicionar_faixa('Row', '2026-09-15', (175, 185), (235, 240), origem='teste novo')
        g = zp.gravados()
        self.assertEqual(g['a'], antes['a'])                           # antigo não muda
        self.assertNotIn('c', g)                                       # volta a calcular
        zp.calcular_lote(acts, falso)
        g = zp.gravados()
        self.assertEqual(g['c']['w'], [600, 900, 0])                   # cortes novos 175/235
        self.assertEqual(g['a'], antes['a'])
        velha = [f for f in zp.faixas() if f['modalidade'] == 'Row' and f['desde'] == '2026-01-01'][0]
        self.assertEqual(velha['bp1_w_de'], 149)                       # faixa antiga intacta

    def test_recusa(self):
        with self.assertRaises(ValueError):
            zp.adicionar_faixa('Row', '2026-01-01', (1, 2), (3, 4))     # mesma data
        with self.assertRaises(ValueError):
            zp.adicionar_faixa('Row', '2025-05-01', (1, 2), (3, 4))     # antes de 2026
        with self.assertRaises(ValueError):
            zp.adicionar_faixa('Row', '2026-05-01', (300, 300), (200, 200))
