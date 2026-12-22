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
                   soma_rr, rmssd, rr_medio, fc, stress, bateria, rr)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (t) DO NOTHING""",
             (t, datetime.now(timezone.utc).isoformat(timespec='seconds'),
              _num(j.get('d')), _num(j.get('n')), _num(j.get('nl')),
              _num(j.get('nd')), _num(j.get('sq')), _num(j.get('sr')),
              c['rmssd'], c['rr_medio'], c['fc'],
              _num(j.get('st')), _num(j.get('bat')),
              json.dumps(cru) if cru else None))
    return c


def resumo_janelas(horas=24, com_rr=False):
    """Janelas das últimas `horas`. com_rr=True junta os RR crus (modo
    teste) a cada ponto; sem isso só diz quantos há."""
    import time
    desde = int(time.time()) - int(horas) * 3600
    linhas = db._exec("""SELECT t, dur_s, n_rr, n_limpos, n_difs, rmssd,
                                rr_medio, fc, stress, bateria, rr
                         FROM garmin_ciq_janelas WHERE t >= ? ORDER BY t""",
                      (desde,), fetch='all') or []
    pontos = []
    for t, d, n, nl, nd, rm, rrm, fc, st, bat, cru in linhas:
        p = {'utc': datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%d %H:%M'),
             't': t, 'dur_s': d, 'n_rr': n, 'n_limpos': nl, 'n_difs': nd,
             'rmssd': rm, 'rr_medio': rrm, 'fc': fc, 'stress': st,
             'bateria': bat}
        if cru:
            lista = json.loads(cru)
            p['n_rr_cru'] = len(lista)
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
