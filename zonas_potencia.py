"""Zonas por potencia com faixas datadas (Carga Z de 2026 em diante).

faixas_zonas     uma linha por modalidade e data de inicio (BP1/BP2 em W e
                 bpm). Um teste novo acrescenta uma linha; as antigas nunca
                 se alteram.
zonas_atividade  por treino, os segundos em leve/moderado/pesado pela
                 potencia (e pela FC, so' para referencia), com a faixa usada.
                 Calcula-se uma vez; nunca se recalcula, excepto os treinos a
                 partir da data de uma faixa nova dessa modalidade.

Leve abaixo do valor mais baixo do BP1; pesado a partir do valor mais baixo
do BP2. Ate' 2025 a Carga Z continua com os campos Z1sec/Z2sec/Z3sec da
Intervals.icu (tambem por potencia, com outros cortes).
"""
from datetime import datetime

import db
import limiares_testes
from api_client import norm_tipo, num

DESDE = '2026-01-01'
MODALIDADES = ('Bike', 'Row', 'Run', 'Ski')

# Primeiras faixas: testes Moxy x VST de setembro de 2026 (Bike, Row, Ski) e,
# na Corrida, provisorio pelo RPE de 44 corridas (kappa 0,73) ate' haver teste.
INICIAIS = [(m, DESDE, L['bp1_w'], L['bp2_w'], L['bp1_fc'], L['bp2_fc'],
             'Testes Moxy x VST, setembro de 2026')
            for m, L in limiares_testes.LIMIARES.items()] + [
    ('Run', DESDE, (340, 340), (405, 405), (None, None), (None, None),
     'Provisorio: RPE de 44 corridas (kappa 0,73), ate haver teste')]

_COLS_F = ('id', 'modalidade', 'desde', 'bp1_w_de', 'bp1_w_ate', 'bp2_w_de', 'bp2_w_ate',
           'bp1_fc_de', 'bp1_fc_ate', 'bp2_fc_de', 'bp2_fc_ate', 'origem', 'criado_em')


def init_schema():
    """Cria as tabelas e as primeiras faixas (nunca substitui linhas)."""
    if not db.ENABLED:
        return False
    pg = db.DRIVER == 'postgres'
    serial = 'SERIAL PRIMARY KEY' if pg else 'INTEGER PRIMARY KEY AUTOINCREMENT'
    db._exec(f"""CREATE TABLE IF NOT EXISTS faixas_zonas (
        id {serial}, modalidade TEXT NOT NULL, desde TEXT NOT NULL,
        bp1_w_de REAL NOT NULL, bp1_w_ate REAL, bp2_w_de REAL NOT NULL, bp2_w_ate REAL,
        bp1_fc_de REAL, bp1_fc_ate REAL, bp2_fc_de REAL, bp2_fc_ate REAL,
        origem TEXT, criado_em TEXT, UNIQUE (modalidade, desde))""")
    db._exec("""CREATE TABLE IF NOT EXISTS zonas_atividade (
        activity_id TEXT PRIMARY KEY, modalidade TEXT, data TEXT, faixa_id INTEGER,
        w1 REAL, w2 REAL, w3 REAL, fc1 REAL, fc2 REAL, fc3 REAL, calculado_em TEXT)""")
    for f in INICIAIS:
        _inserir_faixa(*f)
    return True


def _inserir_faixa(mod, desde, bp1_w, bp2_w, bp1_fc, bp2_fc, origem):
    db._exec("""INSERT INTO faixas_zonas (modalidade, desde, bp1_w_de, bp1_w_ate, bp2_w_de, bp2_w_ate,
                bp1_fc_de, bp1_fc_ate, bp2_fc_de, bp2_fc_ate, origem, criado_em)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT (modalidade, desde) DO NOTHING""",
             (mod, desde, bp1_w[0], bp1_w[1], bp2_w[0], bp2_w[1], bp1_fc[0], bp1_fc[1],
              bp2_fc[0], bp2_fc[1], origem, datetime.utcnow().isoformat(timespec='seconds')))


def faixas():
    rows = db._exec(f"SELECT {', '.join(_COLS_F)} FROM faixas_zonas ORDER BY modalidade, desde",
                    fetch='all') or []
    return [dict(zip(_COLS_F, r)) for r in rows]


def faixa_de(lista, mod, data):
    """A faixa em vigor nesta data: a de maior 'desde' que nao passa da data."""
    c = [f for f in lista if f['modalidade'] == mod and f['desde'] <= data]
    return max(c, key=lambda f: f['desde']) if c else None


def adicionar_faixa(mod, desde, bp1_w, bp2_w, bp1_fc=(None, None), bp2_fc=(None, None), origem=''):
    """Faixa nova (teste novo). So' os treinos desta modalidade a partir de
    'desde' voltam a ser calculados; os anteriores ficam como estavam."""
    if mod not in MODALIDADES:
        raise ValueError('modalidade desconhecida')
    if desde < DESDE:
        raise ValueError(f'a data tem de ser {DESDE} ou depois')
    if any(f['modalidade'] == mod and f['desde'] == desde for f in faixas()):
        raise ValueError('ja ha uma faixa desta modalidade com esta data')
    if not (0 < bp1_w[0] < bp2_w[0]):
        raise ValueError('BP1 tem de ser menor do que BP2')
    _inserir_faixa(mod, desde, bp1_w, bp2_w, bp1_fc, bp2_fc, origem)
    db._exec("DELETE FROM zonas_atividade WHERE modalidade = ? AND data >= ?", (mod, desde))


def gravados(desde=DESDE):
    rows = db._exec("SELECT activity_id, w1, w2, w3, faixa_id FROM zonas_atividade WHERE data >= ?",
                    (desde,), fetch='all') or []
    return {r[0]: {'w': [r[1], r[2], r[3]], 'faixa_id': r[4]} for r in rows}


def _candidatas(acts, desde=DESDE):
    out = []
    for a in acts:
        d = (a.get('start_date_local') or '')[:10]
        if d >= desde and norm_tipo(a.get('type')) in MODALIDADES and a.get('id'):
            out.append(a)
    return sorted(out, key=lambda a: a.get('start_date_local') or '')


def em_falta(acts, desde=DESDE):
    g = gravados(desde)
    return [a for a in _candidatas(acts, desde) if a['id'] not in g]


def calcular_lote(acts, get_many, n=30, desde=DESDE):
    """Calcula e grava as zonas de ate' n treinos em falta. Nunca substitui."""
    lista = faixas()
    lote = em_falta(acts, desde)[:n]
    pedidos = {}
    for a in lote:
        pedidos[a['id'] + '|pw'] = (f"/activity/{a['id']}/power-histogram", None)
        pedidos[a['id'] + '|hr'] = (f"/activity/{a['id']}/hr-histogram", None)
    res = get_many(pedidos) if pedidos else {}
    feitos, erros = 0, []
    for a in lote:
        mod, data = norm_tipo(a.get('type')), a['start_date_local'][:10]
        f = faixa_de(lista, mod, data)
        pw, e1 = res.get(a['id'] + '|pw', (None, 'sem resposta'))
        hr, _ = res.get(a['id'] + '|hr', (None, None))
        if f is None:
            continue
        if e1:
            erros.append({'id': a['id'], 'erro': e1})
            continue
        w = limiares_testes.tempos(pw if isinstance(pw, list) else [], (f['bp1_w_de'],), (f['bp2_w_de'],))
        fc = [None, None, None]
        if f['bp1_fc_de'] and f['bp2_fc_de'] and isinstance(hr, list):
            fc = limiares_testes.tempos(hr, (f['bp1_fc_de'],), (f['bp2_fc_de'],))
        db._exec("""INSERT INTO zonas_atividade (activity_id, modalidade, data, faixa_id,
                    w1, w2, w3, fc1, fc2, fc3, calculado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT (activity_id) DO NOTHING""",
                 (a['id'], mod, data, f['id'], *w, *fc, datetime.utcnow().isoformat(timespec='seconds')))
        feitos += 1
    return {'calculados': feitos, 'erros': erros, 'faltam': len(em_falta(acts, desde))}


def aplicar(rows, desde=DESDE):
    """Troca z1_sec/z2_sec/z3_sec dos treinos cíclicos de 'desde' em diante
    pelos segundos gravados. Sem calculo ainda: fica sem zonas (e conta em
    'faltam'). Devolve quantos faltam."""
    if not db.ENABLED:
        return 0
    try:
        g = gravados(desde)
    except Exception as e:      # tabelas ainda nao criadas: fica como estava
        print(f"Zonas por potencia: sem leitura ({e})")
        return 0
    faltam = 0
    for r in rows:
        if (r.get('date') or '') < desde or r.get('type') not in MODALIDADES:
            continue
        z = g.get(r.get('id'))
        if z:
            r['z1_sec'], r['z2_sec'], r['z3_sec'] = z['w']
            r['zonas_fonte'] = 'testes'
        else:
            r['z1_sec'] = r['z2_sec'] = r['z3_sec'] = None
            r['zonas_fonte'] = 'por calcular'
            faltam += 1
    return faltam
