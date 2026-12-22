"""garmin_ciq: os RR que a app Connect IQ manda a cada 5 min."""
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import db
import garmin_ciq as gq


def _base(monkeypatch, tmp_path):
    monkeypatch.setattr(db, 'SQLITE_PATH', str(tmp_path / 't.db'))
    monkeypatch.setattr(db, 'DATABASE_URL', '')
    monkeypatch.setattr(db, '_conn', None)
    db._connect()
    gq.criar_tabela()


def test_analisar_tira_artefactos_e_calcula_rmssd():
    rr = [1000, 1020, 990, 1010, 1000, 2500, 1005, 995, 400, 1000, 1015]
    a = gq.analisar(rr)
    # 2500 sai pelo intervalo; 400 entra (>=300) mas os saltos para ele e
    # dele para o seguinte passam de 20%, por isso não contam
    assert a['rmssd'] is not None and 10 < a['rmssd'] < 30
    assert a['n_limpos'] == 8


def test_analisar_com_poucos_rr():
    assert gq.analisar([])['rmssd'] is None
    assert gq.analisar([1000, 1010, 990])['rmssd'] is None


def test_gravar_e_resumo(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    agora = int(time.time())
    for i in range(3):
        gq.gravar({'v': 1, 't': agora - 600 + i * 300,
                   'rr': [1000, 1030, 980, 1010, 990, 1020, 1000, 985] * 2,
                   'fc': 60, 'stress': 25, 'bateria': 80, 'chamadas': 20,
                   'com_fc': 20, 'fc_agora': 58, 'app_aberta': 1})
    gq.gravar({'v': 1, 't': agora - 900, 'rr': [], 'erro': 'listener: x'})
    # o mesmo pacote outra vez (reenvio) não duplica
    gq.gravar({'v': 1, 't': agora - 600, 'rr': [1000] * 10})
    r = gq.resumo(1)
    assert r['pacotes'] == 4
    assert r['com_rr'] == 3 and r['com_rmssd'] == 3
    assert r['passo_mediano_min'] == 5
    assert r['rr_por_pacote_mediana'] == 16
    assert r['erros'] == ['listener: x']
    assert r['pontos'][-1]['stress'] == 25
    assert r['pontos'][-1]['com_fc'] == 20 and r['pontos'][-1]['fc_agora'] == 58
    assert r['pontos'][-1]['app_aberta'] == 1


def test_gravar_recusa_sem_t(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    try:
        gq.gravar({'rr': [1000]})
    except ValueError:
        return
    assert False


def test_token(monkeypatch):
    monkeypatch.setenv('GARMIN_CIQ_TOKEN', 'abc')
    assert gq.token_ok('abc') and not gq.token_ok('x')
    monkeypatch.setenv('GARMIN_CIQ_TOKEN', '')
    assert not gq.token_ok('')
