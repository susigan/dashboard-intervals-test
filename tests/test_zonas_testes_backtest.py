"""Rota de backtest das zonas Moxy x VST: lote, filtro e calculo, sem API real."""
import os, sys, tempfile, unittest
os.environ.setdefault('SQLITE_PATH', os.path.join(tempfile.mkdtemp(prefix='zt_'), 't.db'))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import limiares_testes as L   # noqa: E402

ACTS = [{'id': 'i1', 'type': 'Rowing', 'start_date_local': '2026-03-01T08:00', 'icu_rpe': 5, 'moving_time': 3600},
        {'id': 'i2', 'type': 'Run', 'start_date_local': '2026-03-02T08:00', 'icu_rpe': 4, 'moving_time': 1800},
        {'id': 'i3', 'type': 'Ride', 'start_date_local': '2025-12-31T08:00', 'icu_rpe': 3, 'moving_time': 1800}]


def falso(pedidos):
    out = {}
    for k in pedidos:
        if k.endswith('|ivs'):
            out[k] = ([{'type': 'WORK', 'elapsed_time': 300, 'average_watts': 215, 'max_heartrate': 150}], None)
        elif k.endswith('|pw'):
            out[k] = ([{'min': 100, 'max': 139, 'secs': 600}, {'min': 215, 'max': 219, 'secs': 300}], None)
        else:
            out[k] = ([{'min': 120, 'max': 129, 'secs': 900}], None)
    return out


class Backtest(unittest.TestCase):
    def test_lote(self):
        r = L.backtest(ACTS, '2026-01-01', '2026-12-31', 0, 30, falso)
        self.assertEqual((r['total'], r['n']), (1, 1))          # Run sem testes, 2025 fora
        it = r['itens'][0]
        self.assertEqual((it['type'], it['rpe'], it['duration_min']), ('Row', 5, 60.0))
        self.assertEqual(it['tempos_w'], [600, 0, 300])         # Row: BP1 149, BP2 211
        self.assertEqual(it['tempos_fc'], [900, 0, 0])
        self.assertEqual(it['classe'], {'por_watts': 2, 'por_fc': 1})
        self.assertIsNone(it['erros'])

    def test_offset(self):
        r = L.backtest(ACTS, '2026-01-01', '2026-12-31', 1, 30, falso)
        self.assertEqual((r['total'], r['n']), (1, 0))


class Bruto(unittest.TestCase):
    def test_run_sem_testes_com_histogramas(self):
        r = L.backtest(ACTS, '2026-01-01', '2026-12-31', 0, 30, falso, mods=['Run'], bruto=True)
        self.assertEqual((r['total'], r['n']), (1, 1))
        it = r['itens'][0]
        self.assertEqual(it['type'], 'Run')
        self.assertIsNone(it['tempos_w'])
        self.assertEqual(it['power_histogram'][1]['secs'], 300)
        self.assertEqual(it['work'][0]['w'], 215)
        self.assertEqual(it['intervalo']['watts'], 215)
