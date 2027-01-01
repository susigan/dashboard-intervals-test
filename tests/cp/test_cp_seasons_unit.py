"""CP de cada season: so' com os esforcos ate' ao fim dela, gravado numa so'
escrita, sem duplicar e sem refazer o W' das sessoes quando nada muda."""
import os
import sqlite3
import sys
import unittest
from unittest import mock

RAIZ = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, 'utils'))
sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask  # noqa: E402

import api_cp  # noqa: E402
import perfil_schema  # noqa: E402
from test_guardar_igual_pagina_unit import _Conn, _curva  # noqa: E402

MARCOS = [('2025-05-01', 'May 2025'), ('2026-10-01', 'October 2026')]
MAI = [_curva('2025-05-29', 'May 2025', [411, 347, 329, 270, 246, 206]),
       _curva('2025-06-02', 'May 2025', [400, 340, 320, 268, 244, 200])]
# a season nova e' mais forte: nao pode entrar no CP da anterior
OUT = [_curva('2026-11-20', 'October 2026', [430, 365, 345, 285, 262, 215])]


def _registos(modalidade, janela_dias=None, ate=None):
    regs = [r for r in MAI + OUT if not ate or r['date'] <= ate]
    return regs, None, MARCOS


class TestCpSeasons(unittest.TestCase):

    def setUp(self):
        self.cn = sqlite3.connect(':memory:')
        for ddl in perfil_schema._TABELAS:
            self.cn.execute(ddl)
        self.app = Flask(__name__)
        api_cp.registar(self.app)
        self.c = self.app.test_client()
        self.refazer = mock.MagicMock(return_value=7)
        self.p = [mock.patch.object(api_cp, '_registos', side_effect=_registos),
                  mock.patch.object(api_cp, '_pmax_icu', return_value=(1182.0, None)),
                  mock.patch.object(api_cp, '_refazer_sessoes', self.refazer),
                  mock.patch.object(api_cp, '_acordar_wprime'),
                  mock.patch('drive_db_perfil.get_conn', return_value=_Conn(self.cn)),
                  mock.patch('drive_db_perfil.upload_em_fundo', return_value='em fundo')]
        for x in self.p:
            x.start()
        api_cp.limpar_cache_cp_data()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def test_segunda_leitura_vem_da_cache_e_o_estado_nao(self):
        self.c.get('/api/cp/seasons/Bike')
        n = api_cp._registos.call_count
        d = self.c.get('/api/cp/seasons/Bike').get_json()
        self.assertEqual(api_cp._registos.call_count, n)   # sem recalcular
        self.assertIn('_gravar', api_cp._CACHE_CP_DATA[('seasons', 'Bike')][0])
        self.assertTrue(all('_gravar' not in l for l in d['seasons']))
        # gravar muda o estado e limpa a cache
        self.c.post('/api/cp/seasons/Bike/gravar', json={})
        d = self.c.get('/api/cp/seasons/Bike').get_json()
        self.assertGreater(api_cp._registos.call_count, n)
        self.assertTrue(all(l['estado'] in ('gravado', 'sem_dados') for l in d['seasons']), d)

    def test_cada_season_so_com_os_seus_esforcos(self):
        d = self.c.get('/api/cp/seasons/Bike').get_json()
        self.assertEqual(d['status'], 'ok', d)
        por = {l['season']: l for l in d['seasons']}
        self.assertEqual(por['May 2025']['data_referencia'], '2026-09-30')
        # o CP de May 2025 e' o mesmo que sem a curva de Outubro
        with mock.patch.object(api_cp, '_registos',
                               side_effect=lambda *a, **k: (list(MAI), None, MARCOS)):
            so_mai = self.c.get('/api/cp/modelos/Bike?modo=margem&season=May%202025').get_json()
        self.assertEqual(por['May 2025']['cp_w'], so_mai['melhor']['cp'])
        self.assertGreater(por['October 2026']['cp_w'], por['May 2025']['cp_w'])
        self.assertEqual({l['estado'] for l in d['seasons']}, {'novo'})

    def test_grava_uma_vez_e_nao_duplica(self):
        r = self.c.post('/api/cp/seasons/Bike/gravar', json={}).get_json()
        self.assertEqual(r['gravadas'], 2, r)
        self.assertEqual(self.cn.execute('SELECT COUNT(*) FROM cp_resultados').fetchone()[0], 2)
        r2 = self.c.post('/api/cp/seasons/Bike/gravar', json={}).get_json()
        self.assertEqual(r2['gravadas'], 0)
        self.assertEqual({l['estado'] for l in r2['seasons']}, {'gravado'})
        self.assertEqual(self.cn.execute('SELECT COUNT(*) FROM cp_resultados').fetchone()[0], 2)

    def test_nao_refaz_sessoes_quando_o_cp_nao_muda(self):
        # sem nada gravado, as sessoes ja' usam o CP calculado a' data: igual
        r = self.c.post('/api/cp/seasons/Bike/gravar', json={}).get_json()
        self.assertIsNone(r['refazer_desde'])
        self.refazer.assert_not_called()

    def test_refaz_desde_a_season_que_mudou(self):
        # um CP antigo gravado a' mao, diferente do da season
        self.cn.execute("INSERT INTO cp_resultados (data_referencia, data_gravacao, modalidade, "
                        "season, modelo_escolhido, cp_w, wp_j) VALUES "
                        "('2026-09-30', 'x', 'Bike', 'May 2025', 'M2', 200, 25000)")
        d = self.c.get('/api/cp/seasons/Bike').get_json()
        por = {l['season']: l for l in d['seasons']}
        self.assertEqual(por['May 2025']['estado'], 'diferente')
        r = self.c.post('/api/cp/seasons/Bike/gravar', json={'seasons': ['May 2025']}).get_json()
        self.assertEqual(r['gravadas'], 1)
        self.assertEqual(r['refazer_desde'], '2026-09-30')
        self.refazer.assert_called_once()


if __name__ == '__main__':
    unittest.main()
