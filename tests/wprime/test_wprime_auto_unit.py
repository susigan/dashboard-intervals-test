"""Gravacao automatica do historico do W': pendentes, apagadas, substitutas."""
import os
import sqlite3
import sys
import unittest

AQUI = os.path.dirname(__file__)
RAIZ = os.path.join(AQUI, '..', '..')
sys.path[:0] = [RAIZ, os.path.join(RAIZ, 'utils')]

import historico_treino as ht      # noqa: E402
import wprime_auto as wa           # noqa: E402


def ativ(aid, ini, tipo='VirtualRow', rpe=6):
    return {'id': aid, 'type': tipo, 'start_date_local': ini, 'moving_time': 1800,
            'elapsed_time': 1900, 'icu_rpe': rpe, 'interval_summary': ['5x5m']}


class TestPendentes(unittest.TestCase):

    def test_regras(self):
        f = ht.fonte_da_atividade(ativ('a', '2026-12-01T10:00:00'))
        self.assertTrue(wa._pendente(None, f))                       # nova
        self.assertFalse(wa._pendente((ht.VERSAO, f, 'ok'), f))     # feita
        self.assertTrue(wa._pendente((ht.VERSAO - 1, f, 'ok'), f))  # analise antiga
        self.assertTrue(wa._pendente((ht.VERSAO, 'outra', 'ok'), f))  # editada
        self.assertFalse(wa._pendente((ht.VERSAO, f, 'apagada'), f))
        self.assertFalse(wa._pendente((ht.VERSAO - 1, f, 'sem_potencia'), f))
        self.assertTrue(wa._pendente((ht.VERSAO, 'outra', 'sem_potencia'), f))

    def test_fonte_muda_com_a_edicao(self):
        a = ativ('a', '2026-12-01T10:00:00')
        b = dict(a, icu_rpe=8)
        self.assertNotEqual(ht.fonte_da_atividade(a), ht.fonte_da_atividade(b))
        self.assertEqual(ht.fonte_da_atividade(a), ht.fonte_da_atividade(dict(a)))


class TestApagadas(unittest.TestCase):

    def setUp(self):
        self.cn = sqlite3.connect(':memory:')
        ht.criar_tabelas(self.cn)

    def test_marcar_apagada_tira_do_resumo(self):
        self.cn.execute("INSERT INTO wprime_sessao (activity_id, data, modalidade, "
                        "classe_auto, estado, versao) VALUES "
                        "('a', '2026-12-01T10:00:00', 'Row', 'HIIT', 'ok', ?)", (ht.VERSAO,))
        self.cn.execute("INSERT INTO wprime_rep (activity_id, n) VALUES ('a', 1)")
        ht.marcar(self.cn, 'a', '2026-12-01T10:00:00', 'Row', 'apagada',
                  motivo='já não existe')
        r = self.cn.execute("SELECT estado, classe_auto, cp_origem FROM wprime_sessao").fetchone()
        self.assertEqual(r, ('apagada', 'HIIT', 'já não existe'))
        self.assertEqual(self.cn.execute('SELECT count(*) FROM wprime_rep').fetchone()[0], 0)
        self.assertEqual(ht._sessoes(self.cn, 'Row', '2026-12-10T00:00:00', 120), [])
        self.assertEqual(ht.ja_feitas(self.cn)['a'][2], 'apagada')

    def test_substituta_mesma_modalidade_e_hora(self):
        vivas = {'b': ativ('b', '2026-12-01T10:03:00'),
                 'c': ativ('c', '2026-12-01T10:01:00', tipo='VirtualRide'),
                 'd': ativ('d', '2026-12-01T12:00:00')}
        self.assertEqual(wa._substituta('2026-12-01T10:00:00', 'Row', vivas, 'a',
                                        dur=1900), 'b')
        self.assertIsNone(wa._substituta('2026-12-02T10:00:00', 'Row', vivas, 'a',
                                         dur=1900))

    def test_sessoes_seguidas_nao_sao_duplicadas(self):
        # teste de 5 min as 16:27 e remo leve de 30 min as 16:39
        self.assertFalse(wa._sobrepoem('2026-01-26T16:27:12', 302,
                                       '2026-01-26T16:39:03', 1800))
        self.assertTrue(wa._sobrepoem('2026-01-26T16:27:12', 1800,
                                      '2026-01-26T16:28:00', 1790))
        # a substituta de uma sessao curta nao pode ser a seguinte
        vivas = {'b': ativ('b', '2026-01-26T16:39:03')}
        self.assertIsNone(wa._substituta('2026-01-26T16:27:12', 'Row', vivas, 'a', dur=302))

    def test_objetivo_passa_para_a_nova(self):
        self.cn.execute("""CREATE TABLE classe_treino (activity_id TEXT PRIMARY KEY,
            modalidade TEXT, data TEXT, classe TEXT NOT NULL, classe_auto TEXT,
            data_registo TEXT)""")
        self.cn.execute("INSERT INTO classe_treino VALUES "
                        "('a', 'Row', '2026-12-01', 'VO2max', 'Limiar alto', '2026-12-01')")
        self.assertTrue(wa._passar_escolha(self.cn, 'a', 'b'))
        self.assertEqual(self.cn.execute(
            "SELECT classe FROM classe_treino WHERE activity_id = 'b'").fetchone()[0], 'VO2max')
        self.assertFalse(wa._passar_escolha(self.cn, 'a', 'b'))   # ja' tem


if __name__ == '__main__':
    unittest.main()
