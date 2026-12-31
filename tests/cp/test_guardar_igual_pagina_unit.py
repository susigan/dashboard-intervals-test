"""O Guardar da tab CP-Model grava o CP que a pagina mostra.

Antes, a pagina calculava no modo 'margem' com o Pmax da Intervals.icu e as
duracoes escolhidas, e o Guardar recalculava no modo 'coerente' sem nada
disso: na Bike dava 161 W em vez dos 235 W que estavam no ecra.
"""
import os
import sqlite3
import sys
import unittest
from unittest import mock

RAIZ = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, 'utils'))

from flask import Flask  # noqa: E402

import api_cp  # noqa: E402
import perfil_schema  # noqa: E402

SECS = [60, 180, 300, 720, 1200, 3600]


def _curva(data, season, w):
    return {'date': data, 'season': season, 'secs': SECS, 'watts': w}


# season actual fraca, anterior forte: 'margem' e 'coerente' dao CP diferentes
REGISTOS = [
    _curva('2026-11-20', 'October 2026', [380, 330, 250, 200, 185, 150]),
    _curva('2025-05-29', 'May 2025', [411, 347, 329, 270, 246, 206]),
    _curva('2025-06-02', 'May 2025', [400, 340, 320, 268, 244, 200]),
]


class _Conn:
    """sqlite em memoria que sobrevive ao close() do codigo."""
    def __init__(self, cn):
        self.cn = cn

    def __getattr__(self, k):
        return getattr(self.cn, k)

    def close(self):
        pass


class TestGuardarIgualPagina(unittest.TestCase):

    def setUp(self):
        self.cn = sqlite3.connect(':memory:')
        for ddl in perfil_schema._TABELAS:
            self.cn.execute(ddl)
        self.app = Flask(__name__)
        api_cp.registar(self.app)
        self.c = self.app.test_client()
        regs = lambda *a, **k: (list(REGISTOS), None, [])  # noqa: E731
        self.p = [mock.patch.object(api_cp, '_registos', side_effect=regs),
                  mock.patch.object(api_cp, '_pmax_icu', return_value=(1182.0, {'campo': 'p_max', 'data': '2026-12-29'})),
                  mock.patch.object(api_cp, '_refazer_sessoes', return_value=0),
                  mock.patch('drive_db_perfil.get_conn', return_value=_Conn(self.cn)),
                  mock.patch('drive_db_perfil.upload_em_fundo', return_value='em fundo'),
                  mock.patch.object(api_cp, '_acordar_wprime'),
                  mock.patch('config.season_de', return_value='October 2026')]
        for x in self.p:
            x.start()
        api_cp.limpar_cache_cp_data()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def _guardar(self, opcoes, modelo=None):
        return self.c.post('/api/perfil/guardar', json={
            'modalidade': 'Bike', 'season': 'October 2026', 'modelo_cp': modelo,
            'opcoes': opcoes, 'guardar': ['cp']})

    def test_grava_o_cp_da_pagina(self):
        q = {'min_pts': '3', 'modo': 'margem'}
        pag = self.c.get('/api/cp/modelos/Bike', query_string=q).get_json()
        self.assertEqual(pag['status'], 'ok')
        r = self._guardar(q, pag['melhor']['nome']).get_json()
        self.assertEqual(r['status'], 'ok', r)
        cp_w, wp_j = self.cn.execute('SELECT cp_w, wp_j FROM cp_resultados').fetchone()
        self.assertEqual(cp_w, pag['melhor']['cp'])
        self.assertEqual(wp_j, pag['melhor']['wp'])

    def test_duracoes_escolhidas_entram_na_gravacao(self):
        base = self.c.get('/api/cp/modelos/Bike', query_string={'modo': 'margem'}).get_json()
        q = {'min_pts': '3', 'modo': 'margem', 'classicas': '180,300,1200'}
        pag = self.c.get('/api/cp/modelos/Bike', query_string=q).get_json()
        nome = pag['melhor']['nome']
        self.assertNotEqual(pag['melhor']['cp'], base['melhor']['cp'])
        self._guardar(q, nome)
        cp_w = self.cn.execute('SELECT cp_w FROM cp_resultados').fetchone()[0]
        self.assertEqual(cp_w, pag['modelos'][nome]['cp'])

    def test_perfil_calculado_antes_de_abrir_a_base(self):
        # o perfil vem do Sheets e demora: nao pode correr com a base presa
        aberta = []
        orig = self.cn

        def perfil(*a, **k):
            aberta.append(orig.in_transaction)
            return {'status': 'sem_dados'}, 200
        fake_app = mock.MagicMock(perfil_metabolico_dados=perfil,
                                  limiares_externos_dados=lambda *a, **k: {'campos': []})
        with mock.patch.dict(sys.modules, {'app': fake_app}):
            r = self.c.post('/api/perfil/guardar', json={
                'modalidade': 'Bike', 'season': 'October 2026',
                'opcoes': {'modo': 'margem'}, 'guardar': ['cp', 'perfil', 'limiares']})
        self.assertEqual(r.get_json()['status'], 'ok', r.get_json())
        self.assertEqual(aberta, [False])
        self.assertFalse(self.cn.in_transaction)

    def test_recusa_modelo_sem_cp(self):
        r = self._guardar({'modo': 'margem'}, 'Modelo que não existe')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.cn.execute('SELECT COUNT(*) FROM cp_resultados').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
