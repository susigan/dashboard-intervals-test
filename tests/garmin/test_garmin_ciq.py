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


def test_janela_calcula_rmssd_das_somas(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    gq.criar_tabela_janelas()
    agora = (int(time.time()) // 180) * 180
    # 170 batimentos de ~1000 ms, 150 diferenças com |d| = 40 ms -> rMSSD 40
    gq.gravar_janela({'t': agora - 360, 'd': 180, 'n': 175, 'nl': 170,
                      'nd': 150, 'sq': 150 * 1600, 'sr': 170 * 1000,
                      'st': 20, 'bat': 80})
    # poucas diferenças: guarda, mas sem rMSSD
    gq.gravar_janela({'t': agora - 180, 'd': 180, 'n': 40, 'nl': 20,
                      'nd': 10, 'sq': 10 * 900, 'sr': 20 * 800})
    r = gq.resumo_janelas(1)
    assert r['janelas'] == 2 and r['com_rmssd'] == 1
    p0, p1 = r['pontos']
    assert p0['rmssd'] == 40.0 and p0['rr_medio'] == 1000.0 and p0['fc'] == 60.0
    assert p1['rmssd'] is None and p1['fc'] == 75.0
    # repetir a mesma janela não duplica
    gq.gravar_janela({'t': agora - 360, 'nd': 150, 'sq': 1, 'nl': 1, 'sr': 1})
    assert gq.resumo_janelas(1)['janelas'] == 2


def test_janela_sem_t_e_recusada(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    gq.criar_tabela_janelas()
    import pytest
    with pytest.raises(ValueError):
        gq.gravar_janela({'nd': 40, 'sq': 100})


def test_janela_modo_teste_guarda_rr_crus(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    gq.criar_tabela_janelas()
    agora = (int(time.time()) // 180) * 180
    cru = [800, 810, 790, 2500, 805, 795] * 30
    gq.gravar_janela({'t': agora - 180, 'd': 180, 'n': 180, 'nl': 150,
                      'nd': 120, 'sq': 120 * 100, 'sr': 150 * 800, 'rr': cru})
    sem = gq.resumo_janelas(1)['pontos'][0]
    assert sem['n_rr_cru'] == 180 and 'rr' not in sem
    com = gq.resumo_janelas(1, com_rr=True)['pontos'][0]
    assert com['rr'] == cru


def test_filtros_cortam_onde_o_relogio_perdeu_batimentos():
    # 3 leituras de 4 s com batimentos de 800/810 alternados; na do meio o
    # relógio perdeu metade: a diferença entre batimentos que não são
    # seguidos (800 -> 1000) não pode entrar no "contiguo".
    def leitura(t, rr):
        return [-(1 + t)] + rr
    cru = (leitura(4000, [800, 810] * 2 + [800])
           + leitura(8000, [810, 800, 810, 800, 810])
           + leitura(12000, [1000, 800])           # 1,8 s em 4 s: falhas
           + leitura(16000, [810, 800, 810, 800, 810]))
    f = gq.rmssd_filtros(cru * 4)
    assert f['n_pacotes'] == 16
    assert f['salto20']['n_difs'] > f['contiguo']['n_difs']
    assert f['segmentos'] > 1


def test_filtros_lista_sem_marcas():
    f = gq.rmssd_filtros([800, 840] * 40)
    assert f['n_pacotes'] == 1 and f['segmentos'] == 1
    assert f['bruto']['rmssd'] == 40.0
    assert f['salto10']['rmssd'] == 40.0


def test_fundo_grava_uma_linha_por_caixa(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    gq.criar_tabela_fundo()
    t0 = (int(time.time()) // 180) * 180 - 3600
    n = gq.gravar_fundo({'k': 'bg', 't': t0, 'st': [25, None, -1, 40],
                         'fc': [60, 62, None, 70], 'bb': [80, None, None, None],
                         'rs': [None, None, None, 14.5]})
    assert n == 3                       # a caixa 2 (stress -1, resto vazio) cai
    r = gq.resumo_fundo(2)
    assert r['caixas'] == 3 and r['com_stress'] == 2
    assert r['pontos'][-1]['resp'] == 14.5
    assert gq.gravar_fundo({'k': 'bg', 't': t0, 'st': [99]}) == 1   # repetido
    assert gq.resumo_fundo(2)['pontos'][0]['stress'] == 25          # não muda


def test_passos_por_janela_e_no_fundo(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    gq.criar_tabela_janelas()
    gq.criar_tabela_janelas()           # segunda vez: a coluna já existe
    agora = (int(time.time()) // 180) * 180
    gq.gravar_janela({'t': agora - 360, 'd': 180, 'n': 180, 'nl': 180,
                      'nd': 170, 'sq': 170 * 100, 'sr': 180 * 800, 'ps': 42})
    gq.gravar_janela({'t': agora - 180, 'd': 180, 'n': 180, 'nl': 180,
                      'nd': 170, 'sq': 170 * 100, 'sr': 180 * 800})
    p = gq.resumo_janelas(1)['pontos']
    assert [x['passos'] for x in p] == [42, None]
    gq.criar_tabela_fundo()
    gq.criar_tabela_fundo()
    t0 = agora - 3600
    assert gq.gravar_fundo({'k': 'bg', 't': t0, 'st': [20, 30], 'fc': [60, 61],
                            'pa': [None, 130]}) == 2
    f = gq.resumo_fundo(2)['pontos']
    assert [x['passos'] for x in f] == [None, 130]
    # bloco antigo, sem "pa": continua a gravar
    assert gq.gravar_fundo({'k': 'bg', 't': t0 + 360, 'st': [25]}) == 1
