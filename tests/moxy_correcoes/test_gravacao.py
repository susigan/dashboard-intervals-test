"""Gravar, apagar e gravar de novo na tab Moxy, sem linhas duplicadas.

Usa bancos SQLite temporários: nada toca no Drive nem nos bancos reais.
"""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, 'utils'))

from flask import Flask                  # noqa: E402
import api_moxy as am                    # noqa: E402
import drive_db_moxy_vst as mv           # noqa: E402
import drive_db_perfil as ddp            # noqa: E402
import moxy_vst_schema                   # noqa: E402
import perfil_schema                     # noqa: E402
import intervencoes                      # noqa: E402


class _Bancos(unittest.TestCase):
    """Dois ficheiros SQLite temporários no lugar do perfil e do canónico."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.p_perfil = os.path.join(self.dir, 'perfil.db')
        self.p_canon = os.path.join(self.dir, 'canon.db')
        for p, sch in ((self.p_perfil, perfil_schema), (self.p_canon, moxy_vst_schema)):
            c = sqlite3.connect(p)
            sch.aplicar_schema(c)
            c.commit()
            c.close()

    def perfil(self):
        return sqlite3.connect(self.p_perfil)

    def canon(self):
        return sqlite3.connect(self.p_canon)

    def conta(self, abrir, sql, args=()):
        c = abrir()
        n = c.execute(sql, args).fetchone()[0]
        c.close()
        return n


class TestVersoesVst(_Bancos):
    def test_salvar_igual_nao_cria_versao(self):
        c = self.canon()
        cid = mv.upsert_conjunto(c, 'm1', 'v1')
        r = {'bp2': 'confirma', 'run_id': 'a'}
        self.assertEqual(mv.insert_resultado(c, cid, resultado_json=r, bp2_w=240), 1)
        # o run_id muda a cada Salvar e não conta
        r2 = {'bp2': 'confirma', 'run_id': 'b'}
        self.assertEqual(mv.insert_resultado(c, cid, resultado_json=r2, bp2_w=240), 1)
        self.assertEqual(c.execute('SELECT COUNT(*) FROM vst_results').fetchone()[0], 1)
        # resultado diferente: versão nova, a antiga fica
        self.assertEqual(mv.insert_resultado(c, cid, resultado_json={'bp2': 'nao'}, bp2_w=230), 2)
        self.assertEqual(c.execute('SELECT COUNT(*) FROM vst_results').fetchone()[0], 2)
        c.close()

    def test_conjunto_e_unico_por_par(self):
        c = self.canon()
        a = mv.upsert_conjunto(c, 'm1', 'v1')
        b = mv.upsert_conjunto(c, 'm1', 'v1')
        self.assertEqual(a, b)
        self.assertEqual(c.execute('SELECT COUNT(*) FROM vst_conjuntos').fetchone()[0], 1)
        c.close()


class TestLimiaresMoxy(_Bancos):
    def _linha(self, bp2):
        return {'activity_id': 'i1', 'versao_analise': 'v-x', 'modalidade': 'Bike',
                'bp1_w': 190, 'bp2_w': bp2}

    def test_gravar_duas_vezes_substitui(self):
        c = self.canon()
        mv.upsert_moxy_limiares(c, self._linha(240))
        mv.upsert_moxy_limiares(c, self._linha(238))
        rows = c.execute('SELECT bp2_w FROM moxy_limiares').fetchall()
        self.assertEqual(rows, [(238,)])
        c.close()

    def test_analise_igual_nao_cria_versao(self):
        c = self.canon()
        v1, nova1 = mv.upsert_moxy_analysis(c, 'i1', bp1_w=190, bp2_w=240,
                                            json_completo={'a': 1}, analysis_version='v-x')
        v2, nova2 = mv.upsert_moxy_analysis(c, 'i1', bp1_w=190, bp2_w=240,
                                            json_completo={'a': 1}, analysis_version='v-x')
        self.assertEqual((v1, nova1, v2, nova2), (1, True, 1, False))
        c.close()


class TestParVst(_Bancos):
    def test_nao_grava_em_vst_ligada_a_outra_moxy(self):
        c = self.perfil()
        c.execute("INSERT INTO vst_conjuntos (vst_activity_id, moxy_activity_id) VALUES ('v1','m1')")
        ok, det = am._vst_persistir(c, 'v1', 'm2', {}, {}, {}, {}, None, None, None, None)
        self.assertFalse(ok)
        self.assertIn('Trocar par', det)
        n = c.execute("SELECT COUNT(*) FROM vst_conjuntos WHERE vst_activity_id='v1'").fetchone()[0]
        self.assertEqual(n, 1)
        c.close()


class _Rotas(_Bancos):
    """App Flask com as rotas Moxy e os dois bancos temporários."""

    def setUp(self):
        super().setUp()
        app = Flask(__name__)
        am.registar(app)
        self.cli = app.test_client()
        self.uploads = []
        self._p = [
            mock.patch.object(ddp, 'get_conn', self.perfil),
            mock.patch.object(mv, 'get_moxy_vst_conn', self.canon),
            mock.patch.object(ddp, 'upload', lambda: (self.uploads.append('perfil'), (True, None))[1]),
            mock.patch.object(mv, 'upload', lambda: (self.uploads.append('canon'), (True, None))[1]),
        ]
        for p in self._p:
            p.start()

    def tearDown(self):
        for p in self._p:
            p.stop()

    def post(self, url, corpo):
        return self.cli.post(url, data=json.dumps(corpo), content_type='application/json')

    def versao(self):
        """VERSAO_ANALISE é local a registar(); lê-se da resposta da rota."""
        return self.post('/api/moxy/apagar_analise/nada', {'confirmar': True}).get_json()['versao']


class TestApagarAnalise(_Rotas):
    def _gravar(self, ver, bp2=240):
        c = self.canon()
        mv.upsert_moxy_limiares(c, {'activity_id': 'i1', 'versao_analise': ver, 'bp2_w': bp2})
        mv.upsert_moxy_analysis(c, 'i1', bp2_w=bp2, analysis_version=ver)
        c.commit()
        c.close()
        p = self.perfil()
        p.execute("INSERT OR REPLACE INTO moxy_analises (activity_id) VALUES ('i1')")
        p.commit()
        p.close()

    def test_pede_confirmacao(self):
        r = self.post('/api/moxy/apagar_analise/i1', {})
        self.assertEqual(r.status_code, 400)

    def test_apaga_so_a_versao_actual_e_regrava_sem_duplicar(self):
        ver = self.versao()
        self._gravar('versao-antiga', 230)
        self._gravar(ver, 240)
        r = self.post('/api/moxy/apagar_analise/i1', {'confirmar': True}).get_json()
        self.assertEqual(r['status'], 'ok')
        self.assertEqual(r['apagados'], {'moxy_analises': 1, 'moxy_limiares': 1, 'moxy_analyses': 1})
        # a versão antiga fica no histórico
        self.assertEqual(self.conta(self.canon, 'SELECT COUNT(*) FROM moxy_limiares'), 1)
        # recalcular e gravar de novo: uma linha da versão actual, não duas
        self._gravar(ver, 241)
        self._gravar(ver, 241)
        self.assertEqual(self.conta(
            self.canon, 'SELECT COUNT(*) FROM moxy_limiares WHERE versao_analise=?', (ver,)), 1)
        self.assertEqual(self.conta(self.perfil, 'SELECT COUNT(*) FROM moxy_analises'), 1)


class TestApagarVst(_Rotas):
    def _par(self, mid='m1', vid='v1'):
        p = self.perfil()
        p.execute("INSERT INTO vst_conjuntos (vst_activity_id, moxy_activity_id, bp2_status) "
                  "VALUES (?,?,'CONSISTENTE')", (vid, mid))
        p.commit()
        p.close()
        c = self.canon()
        cid = mv.upsert_conjunto(c, mid, vid)
        mv.insert_resultado(c, cid, resultado_json={'x': 1})
        mv.insert_resultado(c, cid, resultado_json={'x': 2})
        c.commit()
        c.close()

    def test_pede_confirmacao(self):
        self.assertEqual(self.post('/api/moxy/apagar_vst/v1', {'confirmar': False}).status_code, 400)

    def test_apaga_par_e_versoes_e_volta_a_comecar(self):
        self._par()
        self._par(mid='m9', vid='v9')   # outra VST: não é tocada
        r = self.post('/api/moxy/apagar_vst/v1', {'confirmar': True}).get_json()
        self.assertEqual(r['apagados'], {'vst_conjuntos_legado': 1, 'vst_conjuntos': 1, 'vst_results': 2})
        self.assertEqual(self.conta(self.perfil, 'SELECT COUNT(*) FROM vst_conjuntos'), 1)
        self.assertEqual(self.conta(self.canon, 'SELECT COUNT(*) FROM vst_results'), 2)
        # emparelhar e salvar de novo: um par, a começar na versão 1
        self._par()
        self.assertEqual(self.conta(
            self.perfil, "SELECT COUNT(*) FROM vst_conjuntos WHERE vst_activity_id='v1'"), 1)
        c = self.canon()
        cid = c.execute("SELECT id FROM vst_conjuntos WHERE vst_activity_id='v1'").fetchone()[0]
        self.assertEqual(c.execute('SELECT MIN(version) FROM vst_results WHERE vst_conjunto_id=?',
                                   (cid,)).fetchone()[0], 1)
        c.close()
        self.assertIn('perfil', self.uploads)
        self.assertIn('canon', self.uploads)

    def test_nada_para_apagar_nao_envia(self):
        r = self.post('/api/moxy/apagar_vst/vX', {'confirmar': True}).get_json()
        self.assertEqual(r['status'], 'ok')
        self.assertEqual(self.uploads, [])


class TestTrocarPar(_Rotas):
    def test_trocar_limpa_o_resultado_antigo(self):
        p = self.perfil()
        p.execute("INSERT INTO vst_conjuntos (vst_activity_id, moxy_activity_id, bp1_status, bp2_status, "
                  "resultado_json, analisado_em) VALUES ('v1','m1','CONSISTENTE','CONSISTENTE','{}','2026-10-08')")
        p.commit()
        p.close()
        r = self.post('/api/moxy/vst/conjunto',
                      {'vst_activity_id': 'v1', 'moxy_activity_id': 'm2'}).get_json()
        self.assertEqual(r['status'], 'vinculo_existente')
        r = self.post('/api/moxy/vst/conjunto',
                      {'vst_activity_id': 'v1', 'moxy_activity_id': 'm2',
                       'forcar_vinculo': True}).get_json()
        self.assertIn(r['status'], ('ok', 'gravado_sem_upload'))
        p = self.perfil()
        rows = p.execute("SELECT moxy_activity_id, bp2_status, resultado_json, analisado_em "
                         "FROM vst_conjuntos WHERE vst_activity_id='v1'").fetchall()
        p.close()
        self.assertEqual(rows, [('m2', None, None, None)])


class TestRespiratorio(unittest.TestCase):
    def test_rede_respiratorio_da_limitador(self):
        r = intervencoes.sintetizar(rede='respiratorio')
        self.assertNotIn('Sem limitador', json.dumps(r, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main()
