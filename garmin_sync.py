"""Horas de sono e FC de repouso do Garmin, guardadas na base de dados.

O Garmin limita os pedidos (HTTP 429 depois de umas dezenas seguidas), por
isso a app nunca lhe pergunta quando uma página abre. Um fio em segundo
plano faz, de hora a hora:

  1. relê hoje (a FC de repouso é provisória até o dia acabar) e qualquer
     dia que só foi lido no próprio dia;
  2. puxa até POR_HORA dias do passado que ainda não tem, do mais recente
     para trás, até HISTORICO_DIAS.

Um ano completa-se em cerca de um dia. Num 429 ou noutro erro pára e tenta
na hora seguinte. As páginas lêem só a tabela (ver aplicar()).
"""

import threading
import time
from datetime import date, datetime, timedelta

import db
import garmin_client as gc

HISTORICO_DIAS = 365
POR_HORA = 15
PAUSA_S = 2.0
INTERVALO_S = 3600

_estado = {'a_correr': False, 'ultimo_ciclo': None, 'ultimo_erro': None,
           'lidos_no_ultimo_ciclo': 0}
_arrancou = False


def criar_tabela():
    ts = 'TIMESTAMP' if db.DRIVER == 'postgres' else 'TEXT'
    db._exec(f"""CREATE TABLE IF NOT EXISTS garmin_wellness (
        data     TEXT PRIMARY KEY,
        sono_h   DOUBLE PRECISION,
        rhr      DOUBLE PRECISION,
        lido_em  {ts}
    )""")


def guardados():
    """{data: {'sono_h', 'rhr', 'lido_em'}} de tudo o que está na tabela."""
    linhas = db._exec('SELECT data, sono_h, rhr, lido_em FROM garmin_wellness',
                      fetch='all') or []
    return {str(d)[:10]: {'sono_h': s, 'rhr': r, 'lido_em': str(l or '')[:19]}
            for d, s, r, l in linhas}


def _gravar(r):
    db._exec("""INSERT INTO garmin_wellness (data, sono_h, rhr, lido_em)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (data) DO UPDATE SET
                  sono_h = EXCLUDED.sono_h, rhr = EXCLUDED.rhr,
                  lido_em = EXCLUDED.lido_em""",
             (r['data'], r['sono_h'], r['rhr'], _agora()))


def _agora():
    # hora local, a mesma de date.today() em a_ler (db._now() é UTC)
    agora = datetime.now().replace(microsecond=0)
    return agora if db.DRIVER == 'postgres' else agora.isoformat(sep=' ')


def a_ler(hoje, tidos):
    """Datas a pedir neste ciclo, por ordem: primeiro o que pode ter mudado,
    depois o passado que falta (até POR_HORA)."""
    rever = []
    for d, v in tidos.items():
        # lido no próprio dia (ou antes): o valor ainda era provisório
        if d < hoje.isoformat() and v['lido_em'][:10] <= d:
            rever.append(d)
    hoje_iso = hoje.isoformat()
    lido_hoje = (tidos.get(hoje_iso) or {}).get('lido_em', '')
    if not lido_hoje or (datetime.now() - datetime.fromisoformat(
            lido_hoje.replace(' ', 'T'))).total_seconds() >= INTERVALO_S - 60:
        rever.append(hoje_iso)

    falta = []
    for i in range(1, HISTORICO_DIAS + 1):
        d = (hoje - timedelta(days=i)).isoformat()
        if d not in tidos:
            falta.append(d)
            if len(falta) >= POR_HORA:
                break
    return sorted(set(rever), reverse=True) + falta


def ciclo():
    """Um ciclo. Devolve quantos dias gravou."""
    hoje = date.today()
    n = 0
    for d in a_ler(hoje, guardados()):
        r = gc.dia(d)
        if r['erros']:
            # 429, chave expirada, Garmin em baixo: fica para a hora seguinte
            _estado['ultimo_erro'] = f"{d}: {r['erros']}"
            break
        _gravar(r)       # um dia sem dados também fica, para não se repetir
        n += 1
        time.sleep(PAUSA_S)
    _estado['ultimo_ciclo'] = datetime.now().isoformat(timespec='seconds')
    _estado['lidos_no_ultimo_ciclo'] = n
    return n


def _laco():
    _estado['a_correr'] = True
    while True:
        try:
            ciclo()
        except Exception as e:
            _estado['ultimo_erro'] = f'{type(e).__name__}: {str(e)[:120]}'
        time.sleep(INTERVALO_S)


def iniciar():
    """Arranca o fio, uma vez, se houver chave e base de dados."""
    global _arrancou
    if _arrancou or not gc.tem_chave() or not db.ENABLED:
        return False
    criar_tabela()
    _arrancou = True
    threading.Thread(target=_laco, name='garmin_sync', daemon=True).start()
    return True


def aplicar(wellness):
    """Põe os valores do Garmin nas linhas da folha.

    Onde o Garmin tem valor, 'sleep_hours' e 'rhr' vêm dele; onde não tem,
    fica o da folha. Dias que só o Garmin tem ganham uma linha. Cada linha
    diz de onde veio: 'sleep_hours_origem' e 'rhr_origem'.
    """
    if not db.ENABLED:
        return wellness
    try:
        tidos = guardados()
    except Exception:
        return wellness
    if not tidos:
        return wellness
    por_dia = {r['date']: r for r in (wellness or [])}
    for d, v in tidos.items():
        if v['sono_h'] is None and v['rhr'] is None:
            continue
        r = por_dia.setdefault(d, {'date': d})
        if v['sono_h'] is not None:
            r['sleep_hours'] = v['sono_h']
            r['sleep_hours_origem'] = 'garmin'
        if v['rhr'] is not None:
            r['rhr'] = v['rhr']
            r['rhr_origem'] = 'garmin'
    return [por_dia[d] for d in sorted(por_dia)]


def horas_min(h):
    """7.9 -> '7h54'. As horas guardam-se em decimal; mostram-se assim."""
    if h is None:
        return None
    m = int(round(h * 60))
    return f'{m // 60}h{m % 60:02d}'


def estado():
    tidos = guardados() if db.ENABLED else {}
    com = sorted(d for d, v in tidos.items()
                 if v['sono_h'] is not None or v['rhr'] is not None)
    ultimos = sorted(tidos)[-7:]
    return {
        'chave': gc.tem_chave(), 'base_de_dados': db.ENABLED,
        'fio': dict(_estado),
        'dias_guardados': len(tidos), 'dias_com_valor': len(com),
        'primeiro': com[0] if com else None, 'ultimo': com[-1] if com else None,
        'historico_alvo_dias': HISTORICO_DIAS,
        'ultimos': [{'data': d, 'sono': horas_min(tidos[d]['sono_h']),
                     'rhr': tidos[d]['rhr'], 'lido_em': tidos[d]['lido_em']}
                    for d in ultimos],
    }
