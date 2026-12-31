"""/api/training/perfil: le os limiares gravados na Moxy. Dados ficticios."""
import json
import os
import sqlite3
import sys
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, ROOT)
os.environ.setdefault('INTERVALS_ICU_API_KEY', 'valor-ficticio-de-teste')

import app as app_mod  # noqa: E402
import drive_db_moxy_vst as mv  # noqa: E402


def _conn():
    cn = sqlite3.connect(':memory:')
    mv.aplicar_schema(cn)
    blocos = [{'watts': 160, 'heartrate_fim': 140, 'respiration_fim': 36.8, 'dfa_a1': 1.0, 'rpe': 3},
              {'watts': 200, 'heartrate_fim': 151, 'respiration_fim': 43.1, 'dfa_a1': 0.8, 'rpe': 5}]
    for v, bp1 in ((1, 150.0), (2, 188.1)):   # a versao mais recente ganha
        mv.upsert_moxy_limiares(cn, {
            'activity_id': 'i1', 'versao_analise': v, 'modalidade': 'Bike', 'data': '2026-09-14',
            'bp1_w': bp1, 'bp1_bpm': 147, 'bp2_w': 240.1, 'bp2_bpm': 162,
            'coerencia': 'coerente', 'rede_limitador': 'cardiaco',
            'metodos_json': json.dumps({'blocos': blocos})})
    return cn


class _Cn:
    """Ligacao que nao fecha, para o teste ler a mesma base em memoria."""
    def __init__(self, cn): self.cn = cn
    def __getattr__(self, k): return getattr(self.cn, k)
    def close(self): pass


class PerfilTreino(unittest.TestCase):
    def setUp(self):
        self.cn = _Cn(_conn())
        ctx = {'modalidades': {'bike': {'vst_id': 'i2', 'pontos_observados': [
            {'watts': 189, 'rpe': 4, 'fc': 146}]}}}
        dfa = {'fixo': {'BP1': 0.75, 'BP2': 0.5}, 'modalidades': {}}
        self.p = [mock.patch.object(mv, 'get_moxy_vst_conn', return_value=self.cn),
                  mock.patch.object(app_mod, '_json_de_rota',
                                    side_effect=lambda e: ctx if e == 'api_training_contexto' else dfa),
                  mock.patch('api_cp.cp_na_data', return_value={'cp_w': 235.1, 'wp_j': 20293,
                                                               'origem': 'menor SEE'})]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()

    def test_le_limiar_gravado_mais_recente(self):
        d = app_mod.app.test_client().get('/api/training/perfil').get_json()
        b = d['modalidades']['Bike']
        self.assertEqual((b['bp1_w'], b['bp1_bpm'], b['bp2_w'], b['bp2_bpm']), (188.1, 147, 240.1, 162))
        self.assertEqual(b['blocos'][1], [200, 151, 43.1, 0.8, 5])
        self.assertEqual(b['vst']['pontos'], [[189, 4, 146]])
        self.assertEqual(b['a1'], {'bp1': 0.75, 'bp2': 0.5, 'confianca': [None, None], 'padrao': True})
        self.assertFalse(b['cp']['gravado'])
        self.assertEqual(len(d['classes']), 13)
        # o catálogo anterior continua disponível
        self.assertEqual(len(d['regras']), 10)
        self.assertEqual({t['training_type_code'] for t in d['auxiliares']}, {'IMT', 'ISO'})

    def test_sem_limiar_so_cp(self):
        r = app_mod.app.test_client().get('/api/training/perfil').get_json()['modalidades']
        self.assertNotIn('bp1_w', r['Row'])
        self.assertEqual(r['Run']['cp']['cp_w'], 235.1)

    def test_pagina_renderiza(self):
        h = app_mod.app.test_client().get('/training').get_data(as_text=True)
        self.assertIn('Tipos de treino por zona', h)
        self.assertIn('/api/training/perfil', h)


if __name__ == '__main__':
    unittest.main()
