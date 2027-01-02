"""RR do relógio a cada 5 min, enviados pela app Connect IQ "HRV 24h".

A app (connectiq/hrv_bg) acorda a cada 5 min em segundo plano, junta ~20 s
de intervalos entre batimentos e manda-os para POST /api/garmin-ciq/rr.
Aqui guarda-se o pacote cru e calcula-se o rMSSD com os mesmos filtros
para todos os pontos, para se poder mudar o filtro depois sem perder nada.

  GARMIN_CIQ_TOKEN   o token que a app manda (variável no Railway)

É um protótipo: serve para saber se o Fenix 7S dá RR do pulso em segundo
plano e com que qualidade, antes de montar o Beta Model em cima disto.
"""

import json
import math
import os
from datetime import datetime, timezone

import db

RR_MIN, RR_MAX = 300, 2000      # ms: 30 a 200 bpm
SALTO_MAX = 0.20                # diferença de >20% para o anterior = artefacto


def token_ok(t):
    esperado = os.getenv('GARMIN_CIQ_TOKEN', '').strip()
    return bool(esperado) and t == esperado


def criar_tabela():
    db._exec("""CREATE TABLE IF NOT EXISTS garmin_ciq_rr (
        t           BIGINT PRIMARY KEY,
        recebido_em TEXT,
        rr          TEXT,
        n_rr        INTEGER,
        n_limpos    INTEGER,
        rmssd       DOUBLE PRECISION,
        fc_rr       DOUBLE PRECISION,
        fc          DOUBLE PRECISION,
        stress      DOUBLE PRECISION,
        bateria     DOUBLE PRECISION,
        chamadas    INTEGER,
        erro        TEXT
    )""")
    tem = {c['nome'] for c in db.colunas_de('garmin_ciq_rr')}
    if 'extra' not in tem:
        db._exec('ALTER TABLE garmin_ciq_rr ADD COLUMN extra TEXT')


def analisar(rr):
    """rMSSD dos RR depois de tirar valores fora de 300–2000 ms e
    diferenças sucessivas de mais de 20%. Devolve n limpos, rMSSD e FC."""
    rr = [int(v) for v in rr if isinstance(v, (int, float))
          and RR_MIN <= v <= RR_MAX]
    if len(rr) < 2:
        return {'n_limpos': len(rr), 'rmssd': None,
                'fc_rr': round(60000 / rr[0], 1) if rr else None}
    dif = [b - a for a, b in zip(rr, rr[1:]) if abs(b - a) <= SALTO_MAX * a]
    limpos = len(dif) + 1
    return {'n_limpos': limpos,
            'rmssd': round(math.sqrt(sum(d * d for d in dif) / len(dif)), 1)
            if len(dif) >= 5 else None,
            'fc_rr': round(60000 / (sum(rr) / len(rr)), 1)}


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def gravar(corpo):
    """Guarda um pacote da app. Devolve o que foi calculado."""
    t = corpo.get('t')
    if not isinstance(t, int) or t < 1_600_000_000:
        raise ValueError('t (segundos Unix) em falta')
    rr = corpo.get('rr') if isinstance(corpo.get('rr'), list) else []
    rr = [int(v) for v in rr if _num(v) is not None][:400]
    a = analisar(rr)
    erro = corpo.get('erro')
    # diagnóstico: leituras com FC, a FC instantânea no fim da medição e se a
    # app estava aberta no ecrã (1) ou o relógio no mostrador (0)
    extra = {k: _num(corpo.get(k)) for k in ('com_fc', 'fc_agora', 'app_aberta')
             if _num(corpo.get(k)) is not None}
    db._exec("""INSERT INTO garmin_ciq_rr
                  (t, recebido_em, rr, n_rr, n_limpos, rmssd, fc_rr, fc,
                   stress, bateria, chamadas, erro, extra)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (t) DO NOTHING""",
             (t, datetime.now(timezone.utc).isoformat(timespec='seconds'),
              json.dumps(rr), len(rr), a['n_limpos'], a['rmssd'], a['fc_rr'],
              _num(corpo.get('fc')), _num(corpo.get('stress')),
              _num(corpo.get('bateria')), _num(corpo.get('chamadas')),
              str(erro)[:200] if erro else None,
              json.dumps(extra) if extra else None))
    return {'n_rr': len(rr), **a}


def resumo(horas=24):
    """Os pontos das últimas `horas` e um resumo por hora (hora local do
    servidor não interessa: vai em UTC, como o relógio manda)."""
    import time
    desde = int(time.time()) - int(horas) * 3600
    linhas = db._exec("""SELECT t, n_rr, n_limpos, rmssd, fc_rr, fc, stress,
                                bateria, chamadas, erro, extra
                         FROM garmin_ciq_rr WHERE t >= ? ORDER BY t""",
                      (desde,), fetch='all') or []
    pontos = []
    for t, n, nl, rm, fcr, fc, st, bat, ch, err, ex in linhas:
        pontos.append({'utc': datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%d %H:%M'),
                       'n_rr': n, 'n_limpos': nl, 'rmssd': rm, 'fc_rr': fcr,
                       'fc': fc, 'stress': st, 'bateria': bat,
                       'chamadas': ch, 'erro': err,
                       **(json.loads(ex) if ex else {})})
    com_rr = [p for p in pontos if p['n_rr']]
    com_rmssd = [p for p in pontos if p['rmssd'] is not None]
    passos = [(b - a) / 60 for a, b in zip([r[0] for r in linhas],
                                           [r[0] for r in linhas][1:])]
    return {
        'horas': horas,
        'pacotes': len(pontos),
        'com_rr': len(com_rr),
        'com_rmssd': len(com_rmssd),
        'passo_mediano_min': sorted(passos)[len(passos) // 2] if passos else None,
        'rr_por_pacote_mediana': sorted(p['n_rr'] for p in com_rr)[len(com_rr) // 2]
        if com_rr else 0,
        'erros': sorted({p['erro'] for p in pontos if p['erro']}),
        'pontos': pontos[-300:],
    }


# ---------------------------------------------------------------------------
# v3: janelas de 3 min calculadas no relógio
#
# Com a app aberta no ecrã o relógio entrega todos os batimentos (em segundo
# plano só entrega com a app aberta, e aos bocados). A app passou a gravar o
# RR contínuo e a resumir cada janela de 3 min alinhada ao relógio (a grade
# do Beta Model: 480 janelas por dia). Não manda os RR: manda as somas, e o
# rMSSD calcula-se aqui, para o limiar poder mudar sem mexer no relógio.
#   t   início da janela (s Unix)     d   duração gravada (s)
#   n   batimentos recebidos          nl  batimentos limpos (300–2000 ms)
#   nd  diferenças sucessivas válidas (salto <= 20%)
#   sq  soma dos quadrados dessas diferenças (ms²)
#   sr  soma dos RR limpos (ms)       st  stress do relógio   bat  bateria
MIN_DIFS_JANELA = 30            # ~1/6 de uma janela em repouso


def criar_tabela_janelas():
    db._exec("""CREATE TABLE IF NOT EXISTS garmin_ciq_janelas (
        t           BIGINT PRIMARY KEY,
        recebido_em TEXT,
        dur_s       INTEGER,
        n_rr        INTEGER,
        n_limpos    INTEGER,
        n_difs      INTEGER,
        soma_q      DOUBLE PRECISION,
        soma_rr     DOUBLE PRECISION,
        rmssd       DOUBLE PRECISION,
        rr_medio    DOUBLE PRECISION,
        fc          DOUBLE PRECISION,
        stress      DOUBLE PRECISION,
        bateria     DOUBLE PRECISION
    )""")
    tem = {c['nome'] for c in db.colunas_de('garmin_ciq_janelas')}
    if 'rr' not in tem:
        # RR crus da janela, só no modo teste da app (lista JSON, em ms)
        db._exec('ALTER TABLE garmin_ciq_janelas ADD COLUMN rr TEXT')
    if 'passos' not in tem:
        # passos dados na janela (contador do relógio): separa andar de parado
        db._exec('ALTER TABLE garmin_ciq_janelas ADD COLUMN passos INTEGER')


def calcular_janela(j):
    """rMSSD, RR médio e FC de uma janela a partir das somas."""
    nd, sq = _num(j.get('nd')), _num(j.get('sq'))
    nl, sr = _num(j.get('nl')), _num(j.get('sr'))
    rmssd = (round(math.sqrt(sq / nd), 1)
             if nd and sq is not None and nd >= MIN_DIFS_JANELA else None)
    rr_medio = round(sr / nl, 1) if nl and sr else None
    fc = round(60000 / rr_medio, 1) if rr_medio else None
    return {'rmssd': rmssd, 'rr_medio': rr_medio, 'fc': fc}


def gravar_janela(j):
    t = j.get('t')
    if not isinstance(t, int) or t < 1_600_000_000:
        raise ValueError('t (segundos Unix) em falta')
    c = calcular_janela(j)
    cru = j.get('rr') if isinstance(j.get('rr'), list) else None
    cru = [int(v) for v in cru if _num(v) is not None][:800] if cru else None
    db._exec("""INSERT INTO garmin_ciq_janelas
                  (t, recebido_em, dur_s, n_rr, n_limpos, n_difs, soma_q,
                   soma_rr, rmssd, rr_medio, fc, stress, bateria, rr, passos)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (t) DO NOTHING""",
             (t, datetime.now(timezone.utc).isoformat(timespec='seconds'),
              _num(j.get('d')), _num(j.get('n')), _num(j.get('nl')),
              _num(j.get('nd')), _num(j.get('sq')), _num(j.get('sr')),
              c['rmssd'], c['rr_medio'], c['fc'],
              _num(j.get('st')), _num(j.get('bat')),
              json.dumps(cru) if cru else None, _inteiro(j.get('ps'))))
    return c


def _inteiro(v):
    v = _num(v)
    return int(v) if v is not None and v >= 0 else None


# ── Segundo plano (24 h, sem a app aberta) ──────────────────────────────
# A cada 5 min o serviço lê o histórico do relógio (stress, FC, Body Battery)
# e a respiração do momento, e junta-os em caixas de 3 min (a mesma grade das
# janelas). Manda blocos de 1 h: {"k": "bg", "t": início, "st": [...],
# "fc": [...], "bb": [...], "rs": [...]}, uma posição por caixa, null se vazia.

def criar_tabela_fundo():
    db._exec("""CREATE TABLE IF NOT EXISTS garmin_ciq_fundo (
        t           BIGINT PRIMARY KEY,
        recebido_em TEXT,
        stress      DOUBLE PRECISION,
        fc          DOUBLE PRECISION,
        bb          DOUBLE PRECISION,
        resp        DOUBLE PRECISION
    )""")
    if 'passos' not in {c['nome'] for c in db.colunas_de('garmin_ciq_fundo')}:
        # passos desde a leitura anterior do segundo plano (na última caixa)
        db._exec('ALTER TABLE garmin_ciq_fundo ADD COLUMN passos INTEGER')


def gravar_fundo(bloco):
    """Um bloco do segundo plano -> uma linha por caixa de 3 min com dados.
    Devolve quantas caixas gravou."""
    t0 = bloco.get('t')
    if not isinstance(t0, int) or t0 < 1_600_000_000:
        raise ValueError('t (segundos Unix) em falta')
    series = {c: bloco.get(c) if isinstance(bloco.get(c), list) else []
              for c in ('st', 'fc', 'bb', 'rs', 'pa')}
    n = min(max((len(v) for v in series.values()), default=0), 480)
    agora = datetime.now(timezone.utc).isoformat(timespec='seconds')
    gravadas = 0
    for i in range(n):
        vals = [(_num(series[c][i]) if i < len(series[c]) else None)
                for c in ('st', 'fc', 'bb', 'rs', 'pa')]
        if vals[4] is not None:
            vals[4] = int(vals[4]) if vals[4] >= 0 else None
        # o relógio marca stress inválido (actividade, movimento) com < 0
        if vals[0] is not None and vals[0] < 0:
            vals[0] = None
        if all(v is None for v in vals):
            continue
        db._exec("""INSERT INTO garmin_ciq_fundo
                      (t, recebido_em, stress, fc, bb, resp, passos)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (t) DO NOTHING""",
                 (t0 + 180 * i, agora, *vals))
        gravadas += 1
    return gravadas


def resumo_fundo(horas=24):
    import time
    desde = int(time.time()) - int(horas) * 3600
    linhas = db._exec("""SELECT t, stress, fc, bb, resp, passos FROM garmin_ciq_fundo
                         WHERE t >= ? ORDER BY t""", (desde,), fetch='all') or []
    pontos = [{'utc': datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%d %H:%M'),
               't': t, 'stress': st, 'fc': fc, 'bb': bb, 'resp': rs, 'passos': ps}
              for t, st, fc, bb, rs, ps in linhas]
    com_stress = sum(1 for p in pontos if p['stress'] is not None)
    return {'horas': horas, 'caixas': len(pontos), 'com_stress': com_stress,
            'cobertura_stress_pct': round(100 * com_stress / (horas * 20), 1),
            'pontos': pontos}


def separar_pacotes(cru):
    """RR crus do modo teste -> [(ms desde o início da janela ou None, [rr])].
    A app põe antes de cada leitura do sensor (~4 s) uma marca negativa
    -(1 + ms); listas antigas sem marcas dão um só pacote sem tempo."""
    pacotes = []
    for v in cru:
        if v < 0:
            pacotes.append((-v - 1, []))
        else:
            if not pacotes:
                pacotes.append((None, []))
            pacotes[-1][1].append(v)
    return [p for p in pacotes if p[1]]


def _rmssd(difs):
    if len(difs) < MIN_DIFS_JANELA:
        return {'rmssd': None, 'n_difs': len(difs)}
    return {'rmssd': round(math.sqrt(sum(d * d for d in difs) / len(difs)), 1),
            'n_difs': len(difs)}


def rmssd_filtros(cru):
    """rMSSD da mesma janela com vários filtros de artefacto, para comparar
    o pulso com a cinta sem ter de repetir o teste:
      bruto     só 300-2000 ms
      salto20   o que a app faz (salto <= 20% do RR anterior)
      salto10   salto <= 10%
      mediana   tira RR a mais de 20% da mediana dos 11 vizinhos; depois salto20
      contiguo  mediana, e só diferenças entre batimentos seguidos de verdade:
                corta onde a soma dos RR de uma leitura não bate com o tempo
                desde a anterior (o relógio perdeu batimentos ali)"""
    pacotes = separar_pacotes(cru)
    # cada batimento: (rr, segmento contíguo)
    batidas, seg, t_ant = [], 0, None
    rr_todos = [v for _, l in pacotes for v in l if RR_MIN <= v <= RR_MAX]
    med_g = sorted(rr_todos)[len(rr_todos) // 2] if rr_todos else 800
    for t, lista in pacotes:
        if t is None or t_ant is None or abs((t - t_ant) - sum(lista)) > med_g:
            seg += 1
        t_ant = t
        for v in lista:
            batidas.append((v, seg))
    n = len(batidas)

    def difs(ok, lim, mesmo_seg):
        out = []
        for i in range(1, n):
            a, b = batidas[i - 1], batidas[i]
            if not (ok[i - 1] and ok[i]):
                continue
            if mesmo_seg and a[1] != b[1]:
                continue
            d = b[0] - a[0]
            if lim is None or abs(d) <= lim * a[0]:
                out.append(d)
        return out

    faixa = [RR_MIN <= v <= RR_MAX for v, _ in batidas]
    med = []
    for i in range(n):
        viz = sorted(batidas[j][0] for j in range(max(0, i - 5), min(n, i + 6))
                     if faixa[j])
        m = viz[len(viz) // 2] if viz else 0
        med.append(faixa[i] and m > 0 and abs(batidas[i][0] - m) <= 0.2 * m)
    limpos = [v for (v, _), ok in zip(batidas, faixa) if ok]
    dur_ms = None
    tempos = [t for t, _ in pacotes if t is not None]
    if len(tempos) >= 2:
        dur_ms = tempos[-1] - tempos[0] + sum(pacotes[0][1])
    return {
        'n_batidas': n,
        'n_pacotes': len(pacotes),
        'segmentos': seg,
        'cobertura_pct': round(100 * sum(limpos) / dur_ms) if dur_ms else None,
        'bruto': _rmssd(difs(faixa, None, False)),
        'salto20': _rmssd(difs(faixa, 0.2, False)),
        'salto10': _rmssd(difs(faixa, 0.1, False)),
        'mediana': _rmssd(difs(med, 0.2, False)),
        'contiguo': _rmssd(difs(med, 0.2, True)),
    }


def resumo_janelas(horas=24, com_rr=False):
    """Janelas das últimas `horas`. com_rr=True junta os RR crus (modo
    teste) a cada ponto; sem isso só diz quantos há."""
    import time
    desde = int(time.time()) - int(horas) * 3600
    linhas = db._exec("""SELECT t, dur_s, n_rr, n_limpos, n_difs, rmssd,
                                rr_medio, fc, stress, bateria, rr, passos
                         FROM garmin_ciq_janelas WHERE t >= ? ORDER BY t""",
                      (desde,), fetch='all') or []
    pontos = []
    for t, d, n, nl, nd, rm, rrm, fc, st, bat, cru, ps in linhas:
        p = {'utc': datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%d %H:%M'),
             't': t, 'dur_s': d, 'n_rr': n, 'n_limpos': nl, 'n_difs': nd,
             'rmssd': rm, 'rr_medio': rrm, 'fc': fc, 'stress': st,
             'bateria': bat, 'passos': ps}
        if cru:
            lista = json.loads(cru)
            p['n_rr_cru'] = sum(1 for v in lista if v >= 0)
            p['filtros'] = rmssd_filtros(lista)
            if com_rr:
                p['rr'] = lista
        pontos.append(p)
    com = [p for p in pontos if p['rmssd'] is not None]
    possiveis = int(horas) * 20
    return {
        'horas': horas,
        'janelas': len(pontos),
        'com_rmssd': len(com),
        'cobertura_pct': round(100 * len(com) / possiveis, 1) if possiveis else 0,
        'limpos_pct_mediana': sorted(round(100 * p['n_limpos'] / p['n_rr'])
                                     for p in pontos if p['n_rr'])[len(pontos) // 2]
        if any(p['n_rr'] for p in pontos) else None,
        'pontos': pontos[-500:],
    }
