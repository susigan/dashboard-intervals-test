"""Zonas por potencia com faixas datadas (Carga Z de 2026 em diante).

faixas_zonas     uma linha por modalidade e data de inicio (BP1/BP2 em W e
                 bpm). Um teste novo acrescenta uma linha; as antigas nunca
                 se alteram.
zonas_atividade  por treino, os segundos em leve/moderado/pesado pela
                 potencia (e pela FC, so' para referencia), com a faixa usada.
                 Calcula-se uma vez; nunca se recalcula, excepto os treinos a
                 partir da data de uma faixa nova dessa modalidade. Guarda
                 tambem as repeticoes SIT / HIIT curto / HIIT longo dos
                 intervalos WORK (para a classe da semana na Carga Z).

Faixas: uma por cada teste Moxy gravado (moxy_limiares), a valer desde a
data do teste; nos testes de setembro de 2026 usam-se as faixas corrigidas
Moxy x VST (limiares_testes.LIMIARES). Corrida: provisoria pelo RPE desde
2026-01-01. Antes do primeiro teste de cada modalidade a Carga Z continua com
os campos Z1sec/Z2sec/Z3sec da Intervals.icu (tambem por potencia); so' as
repeticoes SIT/HIIT usam a faixa do 1.o teste.

Leve abaixo do BP1; pesado a partir do BP2 (nos testes Moxy x VST, o valor
mais baixo de cada faixa).
"""
from datetime import datetime

import db
import limiares_testes
from api_client import norm_tipo, num

MODALIDADES = ('Bike', 'Row', 'Run', 'Ski')

# Corrida: provisorio pelo RPE de 44 corridas (kappa 0,73) ate' haver teste.
INICIAIS = [('Run', '2026-01-01', (340, 340), (405, 405), (None, None), (None, None),
             'Provisorio: RPE de 44 corridas (kappa 0,73), ate haver teste')]

# Testes de setembro de 2026: faixas corrigidas Moxy x VST em vez das do Moxy so'.
MOXY_VST = {'Bike': '2026-09-14', 'Row': '2026-09-10', 'Ski': '2026-09-07'}
# Testes com BP1 e BP2 quase iguais: o periodo usa os valores do teste seguinte
# da mesma modalidade (decisao do utilizador, 2027-01-02).
IGNORAR = {('Ski', '2024-06-03'), ('Ski', '2025-05-24')}
_ORIGEM_V1 = 'Testes Moxy x VST, setembro de 2026'   # 1.a versao: valia desde 2026-01-01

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
    tem = {c['nome'] for c in db.colunas_de('zonas_atividade')}
    for col in ('sit', 'hiit_curto', 'hiit_longo'):
        if col not in tem:
            db._exec(f'ALTER TABLE zonas_atividade ADD COLUMN {col} INTEGER')
    # 1.a versao punha as faixas de setembro de 2026 desde 2026-01-01: sai, com
    # as zonas que calculou (voltam a ser calculadas com as faixas de cada teste).
    if db._exec("SELECT 1 FROM faixas_zonas WHERE origem = ? AND desde = '2026-01-01'",
                (_ORIGEM_V1,), fetch='one'):
        db._exec("DELETE FROM faixas_zonas WHERE origem = ? AND desde = '2026-01-01'", (_ORIGEM_V1,))
        db._exec("DELETE FROM zonas_atividade WHERE modalidade IN ('Bike', 'Row', 'Ski')")
    for f in INICIAIS:
        _inserir_faixa(*f)
    try:
        sincronizar_testes()
    except Exception as e:      # BD Moxy ainda nao disponivel: tenta-se no calculo
        print(f"Zonas por potencia: testes Moxy nao lidos ({e})")
    return True


def _testes_moxy():
    import drive_db_moxy_vst as mv
    cn = mv.get_moxy_vst_conn()
    try:
        return mv.listar_moxy_limiares(cn)
    finally:
        cn.close()


def faixas_dos_testes(linhas):
    """(mod, desde, bp1_w, bp2_w, bp1_fc, bp2_fc, origem) de cada teste valido."""
    out = []
    for t in linhas:
        mod, d = t.get('modalidade'), (t.get('data') or '')[:10]
        if mod not in MODALIDADES or not d:
            continue
        if MOXY_VST.get(mod) == d:
            L = limiares_testes.LIMIARES[mod]
            out.append((mod, d, L['bp1_w'], L['bp2_w'], L['bp1_fc'], L['bp2_fc'],
                        f"Teste Moxy x VST {d} ({t.get('activity_id')})"))
            continue
        b1, b2 = num(t.get('bp1_w')), num(t.get('bp2_w'))
        if not (b1 and b2 and b1 < b2):
            continue
        fc = bool(t.get('fc_valida'))
        f1, f2 = (num(t.get('bp1_bpm')) or None, num(t.get('bp2_bpm')) or None) if fc else (None, None)
        out.append((mod, d, (b1, b1), (b2, b2), (f1, f1), (f2, f2),
                    f"Teste Moxy {d} ({t.get('activity_id')})"))
    return _ignorados(out)


def _ignorados(out):
    """Cada teste em IGNORAR fica com os valores do teste seguinte valido da
    mesma modalidade (sem seguinte: sai, e continua a faixa anterior)."""
    out = sorted(out)
    res = []
    for i, f in enumerate(out):
        if (f[0], f[1]) not in IGNORAR:
            res.append(f)
            continue
        seg = next((g for g in out[i + 1:] if g[0] == f[0] and (g[0], g[1]) not in IGNORAR), None)
        if seg:
            res.append((f[0], f[1]) + seg[2:6] +
                       (f"Teste Moxy {f[1]} ignorado (BP1 e BP2 quase iguais): valores do teste {seg[1]}",))
    return res


def sincronizar_testes(linhas=None):
    """Acrescenta uma faixa por cada teste Moxy ainda sem faixa. Nunca altera
    as que ja' existem; devolve quantas entraram."""
    atuais = {(f['modalidade'], f['desde']): f for f in faixas()}
    existentes = set(atuais)
    novas = 0
    for f in faixas_dos_testes(_testes_moxy() if linhas is None else linhas):
        velha = atuais.get((f[0], f[1]))
        if velha and (f[0], f[1]) in IGNORAR and velha['origem'] != f[6]:
            # faixa gravada antes de o teste ser ignorado: sai, com as zonas que deu
            db._exec("DELETE FROM zonas_atividade WHERE faixa_id = ?", (velha['id'],))
            db._exec("DELETE FROM faixas_zonas WHERE id = ?", (velha['id'],))
            _inserir_faixa(*f)
            novas += 1
            continue
        if (f[0], f[1]) not in existentes:
            adicionar_faixa(f[0], f[1], f[2], f[3], f[4], f[5], f[6])
            existentes.add((f[0], f[1]))
            novas += 1
    return novas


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


def faixa_deteccao(lista, mod, data):
    """Faixa para detetar SIT/HIIT: a em vigor ou, antes do 1.o teste, a do
    1.o teste (decisao do utilizador, 2027-01-02). As zonas desses treinos
    continuam a vir da Intervals.icu."""
    f = faixa_de(lista, mod, data)
    if f:
        return f
    c = [f for f in lista if f['modalidade'] == mod]
    return min(c, key=lambda f: f['desde']) if c else None


def adicionar_faixa(mod, desde, bp1_w, bp2_w, bp1_fc=(None, None), bp2_fc=(None, None), origem=''):
    """Faixa nova (teste novo). So' os treinos desta modalidade a partir de
    'desde' voltam a ser calculados; os anteriores ficam como estavam."""
    if mod not in MODALIDADES:
        raise ValueError('modalidade desconhecida')
    if any(f['modalidade'] == mod and f['desde'] == desde for f in faixas()):
        raise ValueError('ja ha uma faixa desta modalidade com esta data')
    if not (0 < bp1_w[0] < bp2_w[0]):
        raise ValueError('BP1 tem de ser menor do que BP2')
    _inserir_faixa(mod, desde, bp1_w, bp2_w, bp1_fc, bp2_fc, origem)
    db._exec("DELETE FROM zonas_atividade WHERE modalidade = ? AND data >= ?", (mod, desde))


def gravados():
    rows = db._exec("SELECT activity_id, w1, w2, w3, faixa_id, sit, hiit_curto, hiit_longo "
                    "FROM zonas_atividade", fetch='all') or []
    return {r[0]: {'w': [r[1], r[2], r[3]], 'faixa_id': r[4],
                   'reps': None if r[5] is None else [r[5], r[6], r[7]]} for r in rows}


def reps_sit_hiit(ivs, bp2):
    """Repeticoes (SIT, HIIT curto, HIIT longo) nos intervalos WORK.

    Backtest de 2027-01-02: 72 % de acordo com o tipo escrito no plano."""
    lst = ivs.get('icu_intervals') if isinstance(ivs, dict) else ivs
    w = [(num(x.get('elapsed_time')), num(x.get('average_watts'), None))
         for x in (lst or []) if isinstance(x, dict) and x.get('type') == 'WORK']
    w = [(s, p) for s, p in w if p and s >= 5]
    return [sum(1 for s, p in w if s <= 45 and p >= 1.2 * bp2),
            sum(1 for s, p in w if 45 < s <= 150 and p >= bp2),
            sum(1 for s, p in w if 150 < s <= 480 and p >= 0.95 * bp2)]


def e_sit_hiit(reps):
    sit, curto, longo = reps
    return sit >= 3 or curto >= 3 or longo >= 2


def _candidatas(acts, lista):
    """Treinos cíclicos com faixa para a deteção de SIT/HIIT."""
    out = []
    for a in acts:
        d = (a.get('start_date_local') or '')[:10]
        if a.get('id') and faixa_deteccao(lista, norm_tipo(a.get('type')), d):
            out.append(a)
    return sorted(out, key=lambda a: a.get('start_date_local') or '')


def em_falta(acts, lista=None, g=None):
    """Sem zonas, ou com zonas mas sem as repeticoes SIT/HIIT."""
    g = gravados() if g is None else g
    return [a for a in _candidatas(acts, faixas() if lista is None else lista)
            if a['id'] not in g or g[a['id']]['reps'] is None]


def calcular_lote(acts, get_many, n=40):
    """Calcula e grava as zonas (e as repeticoes SIT/HIIT) de ate' n treinos
    em falta. Zonas ja' gravadas nunca se substituem: so' se lhes juntam as
    repeticoes."""
    try:
        sincronizar_testes()
    except Exception as e:
        print(f"Zonas por potencia: testes Moxy nao lidos ({e})")
    lista = faixas()
    g = gravados()
    lote = em_falta(acts, lista, g)[:n]
    pedidos = {}
    for a in lote:
        pedidos[a['id'] + '|ivs'] = (f"/activity/{a['id']}/intervals", None)
        if a['id'] not in g and faixa_de(lista, norm_tipo(a.get('type')), a['start_date_local'][:10]):
            pedidos[a['id'] + '|pw'] = (f"/activity/{a['id']}/power-histogram", None)
            pedidos[a['id'] + '|hr'] = (f"/activity/{a['id']}/hr-histogram", None)
    res = get_many(pedidos) if pedidos else {}
    feitos, erros = 0, []
    for a in lote:
        mod, data = norm_tipo(a.get('type')), a['start_date_local'][:10]
        f = faixa_de(lista, mod, data)
        fd = f or faixa_deteccao(lista, mod, data)
        ivs, e_ivs = res.get(a['id'] + '|ivs', (None, 'sem resposta'))
        reps = None if e_ivs else reps_sit_hiit(ivs, fd['bp2_w_de'])
        if f is None:                     # antes do 1.o teste: so' as repeticoes
            if e_ivs:
                erros.append({'id': a['id'], 'erro': e_ivs})
                continue
            db._exec("""INSERT INTO zonas_atividade (activity_id, modalidade, data, faixa_id,
                        calculado_em, sit, hiit_curto, hiit_longo) VALUES (?,?,?,?,?,?,?,?)
                        ON CONFLICT (activity_id) DO NOTHING""",
                     (a['id'], mod, data, fd['id'], datetime.utcnow().isoformat(timespec='seconds'), *reps))
            feitos += 1
            continue
        if a['id'] in g:
            if e_ivs:
                erros.append({'id': a['id'], 'erro': e_ivs})
                continue
            db._exec("UPDATE zonas_atividade SET sit = ?, hiit_curto = ?, hiit_longo = ? "
                     "WHERE activity_id = ?", (*reps, a['id']))
            feitos += 1
            continue
        pw, e1 = res.get(a['id'] + '|pw', (None, 'sem resposta'))
        hr, _ = res.get(a['id'] + '|hr', (None, None))
        if e1:
            erros.append({'id': a['id'], 'erro': e1})
            continue
        w = limiares_testes.tempos(pw if isinstance(pw, list) else [], (f['bp1_w_de'],), (f['bp2_w_de'],))
        fc = [None, None, None]
        if f['bp1_fc_de'] and f['bp2_fc_de'] and isinstance(hr, list):
            fc = limiares_testes.tempos(hr, (f['bp1_fc_de'],), (f['bp2_fc_de'],))
        db._exec("""INSERT INTO zonas_atividade (activity_id, modalidade, data, faixa_id,
                    w1, w2, w3, fc1, fc2, fc3, calculado_em, sit, hiit_curto, hiit_longo)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT (activity_id) DO NOTHING""",
                 (a['id'], mod, data, f['id'], *w, *fc, datetime.utcnow().isoformat(timespec='seconds'),
                  *(reps or (None, None, None))))
        feitos += 1
    return {'calculados': feitos, 'erros': erros, 'faltam': len(em_falta(acts, lista))}


def aplicar(rows):
    """Troca z1_sec/z2_sec/z3_sec dos treinos com faixa em vigor na sua data
    pelos segundos gravados. Sem calculo ainda: fica sem zonas (e conta em
    'faltam'). Sem faixa (antes do 1.o teste): fica com os campos da
    Intervals.icu, mas recebe 'sit_hiit' pela faixa do 1.o teste. Marca
    'sit_hiit' (True/False) quando as repeticoes estao gravadas. Devolve
    quantos faltam (zonas ou repeticoes)."""
    if not db.ENABLED:
        return 0
    try:
        g = gravados()
        lista = faixas()
    except Exception as e:      # tabelas ainda nao criadas: fica como estava
        print(f"Zonas por potencia: sem leitura ({e})")
        return 0
    faltam = 0
    for r in rows:
        if r.get('type') not in MODALIDADES or not faixa_deteccao(lista, r['type'], r.get('date') or ''):
            continue
        z = g.get(r.get('id'))
        if not faixa_de(lista, r['type'], r.get('date') or ''):   # antes do 1.o teste
            if z and z['reps'] is not None:
                r['sit_hiit'] = e_sit_hiit(z['reps'])
            else:
                faltam += 1
            continue
        if z:
            r['z1_sec'], r['z2_sec'], r['z3_sec'] = z['w']
            r['zonas_fonte'] = 'testes'
            if z['reps'] is None:
                faltam += 1
            else:
                r['sit_hiit'] = e_sit_hiit(z['reps'])
        else:
            r['z1_sec'] = r['z2_sec'] = r['z3_sec'] = None
            r['zonas_fonte'] = 'por calcular'
            faltam += 1
    return faltam
