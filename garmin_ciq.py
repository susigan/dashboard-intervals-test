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
