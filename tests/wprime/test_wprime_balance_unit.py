"""W' balance: gasto acima do CP, tempo com pouca reserva, sensibilidade
ao CP e comparacao de fontes."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'utils'))
import balance as b  # noqa: E402

T = list(range(600))
P = [300.0] * 120 + [100.0] * 480   # 2 min a 50 W acima de um CP de 250


def test_gasto_acima_do_cp_em_kj():
    r = b.wprime_balance(T, P, 250, 20000)
    assert r['ok']
    assert r['kj_acima_cp'] == 6.0          # 50 W x 120 s
    assert r['minimo_j'] == 14000
    assert r['tempo_abaixo_50_s'] == 0
    assert r['aviso_subestimado'] is False


def test_sensibilidade_cp_mais_e_menos_5w():
    s = b.wprime_balance(T, P, 250, 20000)['sensibilidade']
    assert s['cp_menos']['cp'] == 245.0 and s['cp_mais']['cp'] == 255.0
    assert s['cp_menos']['kj_acima_cp'] == 6.6
    assert s['cp_mais']['kj_acima_cp'] == 5.4
    assert len(s['cp_menos']['serie']) == len(T)


def test_aviso_quando_continua_acima_do_cp_com_w_a_zero():
    # W' de 6 kJ esgota aos 120 s; mais 60 s acima do CP com o W' a zero
    p = [300.0] * 180 + [100.0] * 420
    r = b.wprime_balance(T, p, 250, 6000)
    assert r['vezes_esgotado'] == 1
    assert r['zero_acima_cp_s'] >= 60
    assert r['aviso_subestimado'] is True
    assert r['tempo_abaixo_25_s'] > 0


def test_comparar_fontes_ignora_as_incompletas():
    f = b.comparar_fontes(T, P, [('a', 250, 20000), ('b', None, 9000),
                                 ('c', 200, 10000)])
    assert [x['nome'] for x in f] == ['a', 'c']
    assert f[0]['esgotou'] is False
    assert f[1]['esgotou'] is True and f[1]['minimo_pct'] == 0.0


def test_serie_igual_a_antes_da_refactorizacao():
    # referencia: o mesmo modelo escrito a direito
    bal, ref = 20000.0, []
    for p in P:
        bal += -(p - 250) if p > 250 else (20000 - bal) * (250 - p) / 20000
        bal = max(0.0, min(20000.0, bal))
        ref.append(round(bal))
    assert b.wprime_balance(T, P, 250, 20000)['serie'] == ref
