"""Fases propostas: gravadas na base de dados, sem cache, com verificação de conflitos. SQLite temporário."""
import os, sys, tempfile, unittest
from datetime import date
os.environ['SQLITE_PATH'] = os.path.join(tempfile.mkdtemp(prefix='fp_'), 't.db')
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import db                        # noqa: E402
import fases_propostas as fp     # noqa: E402

HOJE = date(2027, 1, 6)          # quarta; a semana começa a 2027-01-04


class Fases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db._conn = None
        db._connect()
        fp.init_schema()

    def setUp(self):
        db._exec("DELETE FROM fases_propostas")

    def test_atual_vale_desde_a_segunda_desta_semana(self):
        e = fp.definir_atual('Threshold', HOJE)
        self.assertEqual(e['atual'], {'seg': '2027-01-04', 'fase': 'Threshold'})
        self.assertEqual(fp.estado(date(2027, 3, 1))['atual']['fase'], 'Threshold')   # continua a valer
        e = fp.definir_atual(None, HOJE)
        self.assertIsNone(e['atual'])

    def test_lido_da_base_de_dados_sem_cache(self):
        fp.definir_atual('VO2', HOJE)
        db._conn = None                                   # como reabrir a app
        db._connect()
        self.assertEqual(fp.estado(HOJE)['atual']['fase'], 'VO2')

    def test_gravar_acerta_a_segunda_e_recusa_conflito(self):
        v = fp.estado(HOJE)['versao']
        e = fp.gravar([{'seg': '2026-11-04', 'fase': 'Base'}, {'seg': '2026-12-01', 'fase': 'VO2'}], v, HOJE)
        self.assertEqual([x['seg'] for x in e['fases']], ['2026-11-02', '2026-11-30'])
        fp.definir_atual('Threshold', HOJE)              # mudança no Calendário entretanto
        with self.assertRaises(fp.Conflito):
            fp.gravar([], e['versao'], HOJE)
        self.assertEqual(len(fp.listar()), 3)             # nada se perdeu

    def test_gravar_so_muda_o_que_muda(self):
        e = fp.gravar([{'seg': '2026-11-02', 'fase': 'Base'}, {'seg': '2026-11-30', 'fase': 'VO2'}],
                      fp.estado(HOJE)['versao'], HOJE)
        e = fp.gravar([{'seg': '2026-11-09', 'fase': 'Base'}, {'seg': '2026-11-30', 'fase': 'Recuperação'}],
                      e['versao'], HOJE)
        self.assertEqual(e['fases'], [{'seg': '2026-11-09', 'fase': 'Base'}, {'seg': '2026-11-30', 'fase': 'Recuperação'}])

    def test_recusa_dados_invalidos(self):
        v = fp.estado(HOJE)['versao']
        for mau in ([{'seg': '2026-11-02', 'fase': 'SIT'}], [{'seg': 'x', 'fase': 'Base'}],
                    [{'seg': '2026-11-02', 'fase': 'Base'}, {'seg': '2026-11-04', 'fase': 'VO2'}], ['Base']):
            with self.assertRaises(ValueError):
                fp.gravar(mau, v, HOJE)

    def test_importar_so_com_lista_vazia(self):
        e = fp.importar_plano(HOJE)
        self.assertEqual(len(e['fases']), len(fp.PLANO))
        self.assertTrue(all(date.fromisoformat(x['seg']).weekday() == 0 for x in e['fases']))
        with self.assertRaises(fp.Conflito):
            fp.importar_plano(HOJE)


class Rotas(unittest.TestCase):
    def test_rotas(self):
        os.environ.setdefault('INTERVALS_ICU_API_KEY', 'x'); os.environ.setdefault('ATHLETE_ID', 'i0')
        import config
        if not config.API_KEY:                  # config já lido por outro teste, sem chave
            config.API_KEY = 'x'
        import app as A
        db._exec("DELETE FROM fases_propostas")
        c = A.app.test_client()
        j = c.get('/api/fases_propostas').get_json()
        self.assertEqual(j['fases'], [])
        r = c.post('/api/fases_propostas/gravar', json={'fases': [{'seg': '2026-11-02', 'fase': 'Base'}], 'versao': 'velha'})
        self.assertEqual(r.status_code, 409)
        r = c.post('/api/fases_propostas/gravar', json={'fases': [{'seg': '2026-11-02', 'fase': 'Nada'}], 'versao': j['versao']})
        self.assertEqual(r.status_code, 400)
        r = c.post('/api/fases_propostas/atual', json={'fase': 'Base'})
        self.assertEqual(r.get_json()['atual']['fase'], 'Base')
        self.assertEqual(c.post('/api/fases_propostas/importar').status_code, 409)


if __name__ == '__main__':
    unittest.main()
