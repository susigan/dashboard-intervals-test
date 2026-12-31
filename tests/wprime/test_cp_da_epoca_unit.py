"""Uma sessao antiga mede-se com o CP e o W' que valiam nesse dia.

- depois de gravada, o CP dela fica fixo (o atleta melhorar nao muda o passado);
- um instantaneo do CP deixa de valer se depois dele houve esforcos acima;
- um esforco acima do modelo da vespera, mesmo num treino, conta como melhoria.
"""
import json
import os
import sqlite3
import sys
import types
import unittest

AQUI = os.path.dirname(__file__)
RAIZ = os.path.join(AQUI, '..', '..')
sys.path[:0] = [RAIZ, os.path.join(RAIZ, 'utils')]

import api_cp                       # noqa: E402
import historico_treino as ht       # noqa: E402
import wprime_auto as wa            # noqa: E402

SECS = [180, 300, 720, 1200]


def curva(data, cp, wp, mais=0.0):
    return {'date': data, 'secs': json.dumps(SECS),
            'watts': json.dumps([(cp + wp / t) * (1 + mais) for t in SECS])}


class TestInstantaneoBatido(unittest.TestCase):

    def test_esforco_depois_acima_do_modelo(self):
        regs = [curva('2026-03-01', 200, 20000), curva('2026-05-10', 200, 20000, 0.05)]
        self.assertTrue(api_cp._batido(200, 20000, regs, '2026-04-01'))

    def test_esforcos_antes_ou_dentro_do_modelo_nao_contam(self):
        regs = [curva('2026-03-01', 200, 20000, 0.10), curva('2026-05-10', 200, 20000)]
        self.assertFalse(api_cp._batido(200, 20000, regs, '2026-04-01'))

    def test_melhores_da_sessao(self):
        c = curva('2026-05-10', 200, 20000)
        w = json.loads(c['watts'])
        w[1] *= 1.06                   # 5 min 6% acima do previsto
        out = api_cp.melhores_da_sessao('Row', '2026-05-10', c['secs'], json.dumps(w),
                                        200, 20000)
        self.assertEqual([o['t'] for o in out], [300])


class TestCpFixo(unittest.TestCase):

    def setUp(self):
        self.cn = sqlite3.connect(':memory:')
        ht.criar_tabelas(self.cn)
        fake = types.ModuleType('drive_db_perfil')
        cn = self.cn

        class _C:
            def __getattr__(s, k):
                return getattr(cn, k)

            def close(s):
                pass
        fake.get_conn = lambda: _C()
        fake.upload_em_fundo = lambda: None
        self._orig = sys.modules.get('drive_db_perfil')
        sys.modules['drive_db_perfil'] = fake
        from tabs import tab_detalhe as td
        self.td = td

    def tearDown(self):
        if self._orig is not None:
            sys.modules['drive_db_perfil'] = self._orig
        else:
            sys.modules.pop('drive_db_perfil', None)

    def _gravar(self, aid, cp, wp, origem, versao=ht.VERSAO):
        self.cn.execute("INSERT INTO wprime_sessao (activity_id, data, modalidade, cp, wp, "
                        "cp_modelo, classe_auto, versao, estado, cp_origem, atualizado) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (aid, '2026-01-10', 'Row', cp, wp, 'M1', 'HIIT', versao, 'ok',
                         origem, '2026-01-10'))

    def test_sessao_gravada_usa_o_cp_desse_dia(self):
        self._gravar('i1', 180.0, 15000.0, 'calculado à data (menor SEE%)')
        cp, wp, info = self.td._cp_da_sessao('Row', '2026-01-10T09:00:00', 'i1')
        self.assertEqual((cp, wp), (180.0, 15000.0))
        self.assertTrue(info['fixo'])

    def test_provisorio_nao_fica_fixo_e_volta_a_gravar(self):
        origem = 'calculado à data (menor SEE%) (provisório: falta sincronizar esta sessão)'
        self._gravar('i2', 170.0, 14000.0, origem)
        self.assertIsNone(self.td._cp_gravado('i2'))
        f = 'x'
        self.assertTrue(wa._pendente((ht.VERSAO, f, 'ok', origem), f))
        self.assertFalse(wa._pendente((ht.VERSAO, f, 'ok', 'calculado à data'), f))

    def test_gravada_antes_do_cp_a_data_nao_fica_fixa(self):
        self._gravar('i3', 230.0, 20000.0, None, versao=2)
        self.assertIsNone(self.td._cp_gravado('i3'))


    def test_cp_de_versao_antiga_nao_fica_fixo(self):
        # gravada com uma regra de seasons antiga: volta a calcular o CP da data
        self._gravar('i4', 282.0, 9000.0, 'calculado à data (menor SEE%)',
                     versao=ht.CP_FIXO_DESDE - 1)
        self.assertIsNone(self.td._cp_gravado('i4'))
        self.assertTrue(wa._pendente((ht.CP_FIXO_DESDE - 1, 'x', 'ok', 'calculado'), 'x'))

    def test_cp_gravado_ou_apagado_refaz_as_seguintes(self):
        self._gravar('i5', 180.0, 15000.0, 'calculado à data (menor SEE%)')
        self.cn.execute("UPDATE wprime_sessao SET data='2026-12-26T08:00:00' WHERE activity_id='i5'")
        self._gravar('i6', 175.0, 15000.0, 'calculado à data (menor SEE%)')
        self.cn.execute("UPDATE wprime_sessao SET data='2026-12-20T08:00:00' WHERE activity_id='i6'")
        n = api_cp._refazer_sessoes(self.cn, 'Row', '2026-12-24')
        self.assertEqual(n, 1)                          # so' a de depois
        self.assertIsNone(self.td._cp_gravado('i5'))
        self.assertIsNotNone(self.td._cp_gravado('i6'))
        self.assertEqual(api_cp._refazer_sessoes(self.cn, 'Bike', '2026-12-24'), 0)

    def test_excluir_esforco_recalcula_as_seguintes(self):
        self._gravar('i1', 180.0, 15000.0, 'calculado à data (menor SEE%)')
        self.cn.execute("UPDATE wprime_sessao SET data='2026-02-01' WHERE activity_id='i1'")
        self._gravar('i0', 175.0, 15000.0, 'calculado à data (menor SEE%)')
        self.cn.execute("UPDATE wprime_sessao SET data='2026-01-01' WHERE activity_id='i0'")
        import drive_db_perfil as ddp
        ddp.upload = lambda: None
        n = api_cp.marcar_excluido('i9', 'Row', '2026-01-15')
        self.assertEqual(n, 1)                         # so' a de depois
        self.assertEqual(api_cp.excluidos('Row'), {'i9'})
        self.assertIsNone(self.td._cp_gravado('i1'))   # ja' nao fica fixo
        self.assertIsNotNone(self.td._cp_gravado('i0'))
        api_cp.marcar_excluido('i9', 'Row', '2026-01-15', excluir=False)
        self.assertEqual(api_cp.excluidos('Row'), set())


if __name__ == '__main__':
    unittest.main()
