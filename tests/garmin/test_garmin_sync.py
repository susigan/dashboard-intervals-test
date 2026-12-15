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
    tidos = {
        '2026-12-14': {'sono_h': 7, 'rhr': 47, 'lido_em': '2026-12-14 09:00:00'},  # provisório
        '2026-12-13': {'sono_h': 7, 'rhr': 47, 'lido_em': '2026-12-14 09:00:00'},  # final
    }
    pedir = gs.a_ler(hoje, tidos)
    assert pedir[:2] == ['2026-12-15', '2026-12-14']
    assert '2026-12-13' not in pedir
    assert pedir[2] == '2026-12-12' and len(pedir) == 2 + gs.POR_HORA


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
