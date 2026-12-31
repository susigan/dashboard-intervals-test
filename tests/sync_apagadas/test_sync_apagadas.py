"""Actividades apagadas na Intervals.icu saem da base na sincronizacao.

    python -m pytest tests/sync_apagadas

Offline: SQLite temporario e sync.icu_get substituido por mock.
"""
import importlib
import os
import sys
import unittest
from datetime import date, timedelta
from unittest import mock

PMC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'pmc')
if PMC not in sys.path:
    sys.path.insert(0, PMC)

import fase1_util as U  # noqa: E402


def _ativ(aid, dia):
    return {'id': aid, 'start_date_local': f'{dia}T07:30:00', 'type': 'VirtualRide'}


def _dia(n):
    return (date.today() - timedelta(days=n)).isoformat()


class Apagadas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.app = U.importar_app()
        except BaseException as e:
            raise unittest.SkipTest(f'app nao importa: {type(e).__name__}: {e}')
        cls.db = cls.app.db
        cls.sync = importlib.import_module('sync')

    def setUp(self):
        self._ctx = U.base_temporaria(self.db)
        self._ctx.__enter__()
        self.addCleanup(self._ctx.__exit__, None, None, None)
        # na base: a original (i1, apagada na Intervals) e a corrigida (i2), mais uma antiga
        base = [_ativ('i1', _dia(5)), _ativ('i2', _dia(5)), _ativ('i0', _dia(200))]
        self.db.upsert_activities([self.sync.to_row(a) for a in base])
        self.db.upsert_power_curves([{'activity_id': 'i1', 'type': 'Bike', 'date': _dia(5),
                                      'weight': None, 'secs': [1], 'watts': [100]}])

    def _ids(self):
        return self.db.ids_existentes()

    def _sync(self, resposta):
        with mock.patch.object(self.sync, 'icu_get', return_value=(resposta, None)):
            return self.sync.sync_activities('incremental')

    def test_apagada_sai_da_base_e_das_curvas(self):
        res = self._sync([_ativ('i2', _dia(5))])
        self.assertEqual(res['remocao']['apagadas'], ['i1'])
        self.assertEqual(self._ids(), {'i0', 'i2'})
        self.assertEqual(res['remocao']['derivadas'].get('power_curves'), 1)

    def test_fora_da_janela_nao_e_tocada(self):
        self._sync([_ativ('i1', _dia(5)), _ativ('i2', _dia(5))])
        self.assertIn('i0', self._ids())

    def test_resposta_vazia_nao_apaga(self):
        res = self._sync([])
        self.assertEqual(res['remocao']['apagadas'], [])
        self.assertEqual(self._ids(), {'i0', 'i1', 'i2'})

    def test_erro_da_api_nao_apaga(self):
        with mock.patch.object(self.sync, 'icu_get', return_value=(None, 'HTTP 500')):
            self.sync.sync_activities('incremental')
        self.assertEqual(self._ids(), {'i0', 'i1', 'i2'})

    def test_muitas_em_falta_nao_apaga(self):
        extra = [_ativ(f'x{i}', _dia(4)) for i in range(self.sync.LIMITE_APAGAR + 1)]
        self.db.upsert_activities([self.sync.to_row(a) for a in extra])
        res = self._sync([_ativ('i2', _dia(5))])
        self.assertEqual(res['remocao']['apagadas'], [])
        self.assertIn('aviso', res['remocao'])
        self.assertIn('i1', self._ids())

    def test_dia_da_fronteira_nao_e_apagado(self):
        # a janela incremental comeca 21 dias antes da ultima data; esse dia fica de fora
        self.db.upsert_activities([self.sync.to_row(_ativ('f1', _dia(26)))])
        res = self._sync([_ativ('i2', _dia(5)), _ativ('i1', _dia(5))])
        self.assertEqual(res['remocao']['apagadas'], [])
        self.assertIn('f1', self._ids())

    def test_repetido_inclui_e_depois_apaga(self):
        # nova sessao chega, e mais tarde e apagada e substituida na Intervals.icu
        r1 = self._sync([_ativ('i2', _dia(5)), _ativ('i1', _dia(5)), _ativ('n1', _dia(2))])
        self.assertEqual(r1['inseridas'], 1)
        self.assertIn('n1', self._ids())
        r2 = self._sync([_ativ('i2', _dia(5)), _ativ('i1', _dia(5)), _ativ('n2', _dia(2))])
        self.assertEqual(r2['remocao']['apagadas'], ['n1'])
        self.assertEqual(self._ids(), {'i0', 'i1', 'i2', 'n2'})

    def test_botao_actualizar_apaga_e_grava_streams(self):
        """A rota /api/sync (botao Actualizar): apaga, e grava os streams em falta."""
        self.db.upsert_activities([self.sync.to_row(dict(_ativ('i2', _dia(5)), icu_average_watts=120))])
        streams = [{'type': 'watts', 'data': [100, 110, 120]}, {'type': 'heartrate', 'data': [120, 121, 122]}]
        c = self.app.app.test_client()
        with mock.patch.object(self.sync, 'icu_get', return_value=([dict(_ativ('i2', _dia(5)), icu_average_watts=120)], None)), \
                mock.patch.object(self.sync, 'icu_get_many', side_effect=lambda ped, **k: {a: (streams, None) for a in ped}), \
                mock.patch.object(self.sync, 'sync_power_curves', return_value={'ok': True}):
            r = c.get('/api/sync').get_json()
        self.assertEqual(r['remocao']['apagadas'], ['i1'])
        self.assertEqual(r['streams']['guardadas'], 1)
        st, _m = self.db.get_streams('i2')
        self.assertTrue(st and st.get('watts'))
        self.assertNotIn('i1', self._ids())


if __name__ == '__main__':
    unittest.main()
