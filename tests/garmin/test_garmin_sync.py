"""garmin_sync: o que se pede ao Garmin, o que se grava e como entra na folha."""
import os
import sys
import tempfile
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import db
import garmin_sync as gs


def _base(monkeypatch, tmp_path):
    monkeypatch.setattr(db, 'SQLITE_PATH', str(tmp_path / 't.db'))
    monkeypatch.setattr(db, 'DATABASE_URL', '')
    monkeypatch.setattr(db, '_conn', None)
    db._connect()
    gs.criar_tabela()
    monkeypatch.setattr(gs.time, 'sleep', lambda s: None)


def test_a_ler_pede_hoje_provisorios_e_o_passado_em_falta():
    hoje = date(2026, 12, 15)
    v = gs.VERSAO
    tidos = {
        # lido antes do meio-dia seguinte: o relógio podia não ter sincronizado
        '2026-12-14': {'versao': v, 'lido_em': '2026-12-15 00:45:00'},
        '2026-12-13': {'versao': v, 'lido_em': '2026-12-14 13:00:00'},   # fechado
        '2026-12-12': {'versao': 1, 'lido_em': '2026-12-14 13:00:00'},   # versão antiga
    }
    pedir = gs.a_ler(hoje, tidos)
    assert pedir[:2] == ['2026-12-15', '2026-12-14']
    assert '2026-12-13' not in pedir
    assert pedir[2] == '2026-12-12'                 # versão antiga volta a ler-se
    assert len(pedir) == 2 + gs.POR_HORA and len(set(pedir)) == len(pedir)


def test_ciclo_grava_e_para_no_primeiro_erro(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    pedidos = []

    def dia(d):
        pedidos.append(d)
        if len(pedidos) == 4:
            return {'data': d, 'sono_h': None, 'rhr': None,
                    'erros': {'sono_h': 'HTTP 429'}}
        return {'data': d, 'sono_h': 7.65, 'rhr': 47, 'erros': {}}

    monkeypatch.setattr(gs.gc, 'dia', dia)
    assert gs.ciclo() == 3
    assert len(pedidos) == 4
    assert len(gs.guardados()) == 3
    assert '429' in gs._estado['ultimo_erro']


def test_aplicar_poe_o_garmin_por_cima_da_folha(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    for d, s, r in (('2026-12-13', 6.8, 50), ('2026-12-14', 7.65, None),
                    ('2026-12-15', None, None)):
        gs._gravar({'data': d, 'sono_h': s, 'rhr': r})
    folha = [{'date': '2026-12-12', 'sleep_hours': 8.0, 'rhr': 44.0, 'humor': 3},
             {'date': '2026-12-14', 'sleep_hours': 7.0, 'rhr': 47.0, 'humor': 4}]
    out = {r['date']: r for r in gs.aplicar(folha)}
    assert out['2026-12-12']['sleep_hours'] == 8.0          # só folha
    assert 'sleep_hours_origem' not in out['2026-12-12']
    assert out['2026-12-14']['sleep_hours'] == 7.65         # Garmin ganha
    assert out['2026-12-14']['rhr'] == 47.0                 # Garmin sem rhr: fica a folha
    assert out['2026-12-14']['humor'] == 4                  # o resto da folha fica
    assert out['2026-12-13'] == {'date': '2026-12-13', 'sleep_hours': 6.8,
                                 'sleep_hours_origem': 'garmin', 'rhr': 50,
                                 'rhr_origem': 'garmin'}
    assert '2026-12-15' not in out                          # dia vazio não cria linha
    assert list(out) == sorted(out)


def test_horas_em_horas_e_minutos():
    assert gs.horas_min(7.9) == '7h54'
    assert gs.horas_min(7.65) == '7h39'
    assert gs.horas_min(8.0) == '8h00'
    assert gs.horas_min(None) is None


def test_aplicar_corporal_net_e_calorias_do_garmin_macros_da_folha(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    for d, g, c in (('2026-08-31', 3190, 2230), ('2026-12-13', 2419, None),
                    ('2026-12-15', 1200, None)):
        gs._gravar({'data': d, 'sono_h': None, 'rhr': None, 'gasto': g, 'consumidas': c})
    folha = [{'date': '2026-08-31', 'calorias': 2231, 'carb': 272, 'ptn': 190,
              'fat': 37, 'net': 3190, 'peso': 86.6},
             {'date': '2026-12-13', 'calorias': 1800, 'peso': 85.0}]
    out = {r['date']: r for r in gs.aplicar_corporal(folha, hoje=date(2026, 12, 15))}
    assert out['2026-08-31']['calorias'] == 2230 and out['2026-08-31']['calorias_origem'] == 'garmin'
    assert (out['2026-08-31']['carb'], out['2026-08-31']['ptn'], out['2026-08-31']['fat']) == (272, 190, 37)
    assert out['2026-08-31']['peso'] == 86.6
    assert out['2026-12-13']['net'] == 2419
    assert out['2026-12-13']['calorias'] == 1800     # sem MFP nesse dia: fica a folha
    assert '2026-12-15' not in out                   # hoje ainda vai a meio


def test_tabela_antiga_ganha_as_colunas_novas(monkeypatch, tmp_path):
    monkeypatch.setattr(db, 'SQLITE_PATH', str(tmp_path / 'v1.db'))
    monkeypatch.setattr(db, 'DATABASE_URL', '')
    monkeypatch.setattr(db, '_conn', None)
    db._connect()
    db._exec("""CREATE TABLE garmin_wellness (data TEXT PRIMARY KEY,
                sono_h DOUBLE PRECISION, rhr DOUBLE PRECISION, lido_em TEXT)""")
    db._exec("INSERT INTO garmin_wellness VALUES ('2026-12-01', 7.5, 46, '2026-12-02 13:00:00')")
    gs.criar_tabela()
    gs.criar_tabela()                                # a segunda vez não faz nada
    v = gs.guardados()['2026-12-01']
    assert (v['sono_h'], v['gasto'], v['versao']) == (7.5, None, 1)
