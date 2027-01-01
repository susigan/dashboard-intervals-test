"""Proximo teste para validar a curva: so' 1-20 min, prioridade e alvo."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'utils'))
import cp_model as cpm  # noqa: E402


def _res():
    cp, wp = 239.0, 21287.0
    usados = [{'t': 180, 'w': 347.0}, {'t': 300, 'w': 329.0},
              {'t': 720, 'w': 270.0}, {'t': 1209, 'w': 246.4}]
    return {
        'melhor': {'nome': 'M1 (WLS-P)', 'cp': cp, 'wp': wp, 'see_pct': 5.68,
                   'pontos_usados': usados},
        'modelos': {'M1 (WLS-P)': {'classico': True, 'cp': cp, 'wp': wp},
                    'M2 (WLS-1/t)': {'classico': True, 'cp': 226.2, 'wp': 27109.0},
                    '2p hiperbolico': {'classico': False, 'cp': 239.0, 'wp': 21287.0}},
    }


CURVA = [{'t': 60, 'w': 411, 'data': '2026-10-06'}, {'t': 120, 'w': 368, 'data': '2025-05-29'},
         {'t': 180, 'w': 347, 'data': '2025-05-29'}, {'t': 1200, 'w': 246, 'data': '2026-09-01'},
         {'t': 3600, 'w': 206, 'data': '2024-11-25'}]
DATAS = {'60': '2026-10-06', '180': '2025-05-29', '300': '2025-05-29',
         '720': '2025-06-02', '1200': '2026-09-01', '3600': '2024-11-25'}
SEAS = {'60': 'October 2026', '180': 'May 2025', '300': 'May 2025',
        '720': 'May 2025', '1200': 'January 2026', '3600': 'January 2023'}


def _sug():
    return cpm.sugerir_testes(_res(), CURVA, DATAS, SEAS, 'October 2026', '2027-01-01',
                              [60, 180, 300, 720, 1200, 3600])


def test_nada_acima_de_20_min():
    r = _sug()
    assert max(l['t'] for l in r['linhas']) <= 1260
    assert all(l['t'] != 3600 for l in r['linhas'])


def test_uma_curta_e_uma_longa_pela_prioridade():
    r = _sug()
    ts = [s['t'] for s in r['sugestoes']]
    assert ts == [180, 1209]
    tres = r['sugestoes'][0]
    assert tres['alvo_w'] == [357, 377]          # entre o M1 e o M2
    assert tres['cp_sem'] < 230                  # sem os 3 min o CP cai
    assert 'Sem ele o CP passa de 239' in tres['motivo']


def test_um_minuto_sem_alvo_do_modelo_e_sem_duplicar_os_20_min():
    r = _sug()
    um = next(l for l in r['linhas'] if l['t'] == 60)
    assert um['alvo_w'] is None and um['prioridade'] is None
    assert [l['t'] for l in r['linhas']].count(1200) == 0   # fica o 1209 do ajuste
    assert all(s['t'] != 60 for s in r['sugestoes'])          # 87 dias: ainda nao


def test_um_minuto_velho_e_sugerido_acima_do_melhor():
    curva = [dict(c, data='2025-01-01') if c['t'] == 60 else c for c in CURVA]
    datas = dict(DATAS, **{'60': '2025-01-01'})
    r = cpm.sugerir_testes(_res(), curva, datas, SEAS, 'October 2026', '2027-01-01', [60])
    um = [s for s in r['sugestoes'] if s['t'] == 60]
    assert um and um[0]['alvo_acima_de'] == 411
