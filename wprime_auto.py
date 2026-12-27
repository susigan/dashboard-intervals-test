"""wprime_auto.py — grava sozinho o historico do W' (utils/historico_treino.py).

Tres coisas:

1. preencher(n, dias): grava as sessoes com potencia (Bike, Row, Ski, Run)
   que ainda nao estao no historico, ou que mudaram desde a ultima vez:
   versao da analise mais antiga, ou atividade editada na Intervals.icu
   (outra impressao digital). Cada sessao usa o CP que valia na sua data.

2. reconciliar(dias): pede a lista de atividades a' Intervals.icu (1 pedido)
   e marca como 'apagada' o que ja' la' nao esta'. Uma atividade apagada e
   carregada de novo tem outro id: a nova e' gravada como sessao nova, e o
   objetivo que tinhas escolhido para a antiga passa para a nova (mesma
   modalidade, inicio a menos de 15 min).

3. Um fio em segundo plano (iniciar()) que faz as duas coisas sozinho:
   ao arrancar o servidor, a cada 30 min, e logo a seguir a uma
   sincronizacao (acordar()). Desliga-se com WPRIME_AUTO=0.

O Drive so' recebe a base de dados quando alguma coisa foi gravada, e uma
vez por lote, nao uma vez por sessao.
"""

import os
import sys
import threading
import time
import traceback
from datetime import date, datetime, timedelta

_AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_AQUI, 'utils'))

import db                                     # noqa: E402
import historico_treino as ht                 # noqa: E402

MODALIDADES = ('Bike', 'Row', 'Ski', 'Run')
DIAS = 365
LOTE = 10                 # sessoes por volta do fio
PAUSA_S = 2.0             # entre sessoes: 3 pedidos a' Intervals.icu cada
INTERVALO_S = 30 * 60
RECONCILIAR_S = 6 * 3600
JANELA_SUBSTITUTA_S = 15 * 60

_lock = threading.Lock()  # uma gravacao de cada vez (fio e botao)
_acordar = threading.Event()
_arrancou = False
ESTADO = {'ligado': False, 'ultima_volta': None, 'ultima_reconciliacao': None,
          'feitas_total': 0, 'falhas_total': 0, 'ultimo_erro': None,
          'faltam': None, 'a_correr': False}


def _norm_tipo(t):
    try:
        from config import TYPE_MAP
        return TYPE_MAP.get(t) or t
    except Exception:
        return t


def _data(a):
    return str(a.get('start_date_local') or a.get('date') or '')[:19]


def _atividades(dias):
    desde = (date.today() - timedelta(days=dias)).isoformat()
    return [a for a in (db.load_activities(desde) or [])
            if a.get('id') and _norm_tipo(a.get('type')) in MODALIDADES
            and _data(a)[:10] >= desde]


def _ligar():
    import drive_db_perfil as ddp
    cn = ddp.get_conn()
    ht.criar_tabelas(cn)
    return cn


def _pendente(feita, fonte):
    """feita = (versao, fonte, estado) gravados, ou None."""
    if feita is None:
        return True
    versao, fonte_ant, estado = feita[:3]
    if estado == 'apagada':
        return False
    if fonte_ant and fonte and fonte_ant != fonte:
        return True           # editada na Intervals.icu
    if estado in ('sem_potencia',):
        return False          # so' volta se a atividade mudar
    if len(feita) > 3 and 'provisório' in str(feita[3] or ''):
        return True           # gravada antes de a curva da sessao chegar
    return (versao or 0) < ht.VERSAO


def pendentes(dias=DIAS):
    ativ = _atividades(dias)
    cn = _ligar()
    feitas = ht.ja_feitas(cn)
    cn.close()
    out = [a for a in ativ
           if _pendente(feitas.get(str(a['id'])), ht.fonte_da_atividade(a))]
    # das mais antigas para as mais recentes: o resumo de cada uma ve as anteriores
    out.sort(key=_data)
    return out, len(ativ)


def gravar_uma(a):
    """Analisa e grava uma sessao. Devolve (estado, detalhe)."""
    from tabs import tab_detalhe as td
    import balance as bal
    aid = str(a['id'])
    fonte = ht.fonte_da_atividade(a)
    act, mod, streams, achar, err = td._atividade_e_streams(aid)
    mod = mod or _norm_tipo(a.get('type'))
    if err:
        cn = _ligar()
        apagada = '404' in str(err) or 'not found' in str(err).lower()
        ht.marcar(cn, aid, _data(a), mod, 'apagada' if apagada else 'erro', fonte,
                  motivo=str(err)[:200])
        cn.close()
        return ('apagada' if apagada else 'erro'), str(err)[:200]
    kw = achar(['watts', 'power']) if achar else None
    if not kw or not any(isinstance(x, (int, float)) and x > 0 for x in streams.get(kw) or []):
        cn = _ligar()
        ht.marcar(cn, aid, _data(a), mod, 'sem_potencia', fonte)
        cn.close()
        return 'sem_potencia', None
    cp, wp, info = td._cp_da_sessao(mod, act.get('start_date_local'), aid)
    if not cp or not wp:
        cn = _ligar()
        ht.marcar(cn, aid, _data(a), mod, 'sem_cp', fonte,
                  motivo=(info or {}).get('origem'))
        cn.close()
        return 'sem_cp', None
    streams, cong = td._corrigir_congelado(streams, kw, achar, mod)
    tempo = streams.get('time') or list(range(len(streams[kw])))
    wres = bal.wprime_balance(tempo, streams[kw], cp, wp)
    if not wres.get('ok'):
        cn = _ligar()
        ht.marcar(cn, aid, _data(a), mod, 'erro', fonte, motivo=wres.get('motivo'))
        cn.close()
        return 'erro', wres.get('motivo')
    kc = achar(['cadence'])
    res = td._classe_da_sessao(aid, act, mod, streams, kw, achar(['heartrate']),
                               wres, cp, wp, upload=False, cp_info=info,
                               cadencia=streams.get(kc) if kc else None,
                               congelado=cong)
    if not res.get('ok'):
        cn = _ligar()
        ht.marcar(cn, aid, _data(a), mod, 'erro', fonte, motivo=res.get('motivo'))
        cn.close()
        return 'erro', res.get('motivo')
    h = res.get('historico') or {}
    if not h.get('gravado'):
        return 'erro', h.get('motivo')
    return 'ok', {'modalidade': mod, 'classe': res.get('classe'), 'cp': cp}


def preencher(n=3, dias=DIAS, pausa=0.0):
    """Grava ate' n sessoes pendentes. Para o botao e para o fio."""
    if not db.ENABLED:
        return {'status': 'erro', 'mensagem': 'sem base de dados local'}
    if not _lock.acquire(timeout=1):
        return {'status': 'ocupado', 'mensagem': 'já está a gravar (em segundo plano)',
                'feitas': [], 'falhas': [], 'faltam': ESTADO.get('faltam')}
    try:
        pend, total = pendentes(dias)
        feitas, falhas = [], []
        for a in pend[:n]:
            aid = str(a['id'])
            try:
                estado, det = gravar_uma(a)
            except Exception as e:
                estado, det = 'erro', f'{type(e).__name__}: {e}'
            linha = {'id': aid, 'data': _data(a), 'estado': estado}
            if isinstance(det, dict):
                linha.update(det)
            elif det:
                linha['motivo'] = det
            (feitas if estado in ('ok', 'sem_potencia') else falhas).append(linha)
            if pausa:
                time.sleep(pausa)
        if feitas or falhas:
            import drive_db_perfil as ddp
            ddp.upload()
        ESTADO['faltam'] = max(0, len(pend) - len(feitas) - len(falhas))
        return {'status': 'ok', 'feitas': feitas, 'falhas': falhas,
                'faltam': ESTADO['faltam'], 'total': total}
    finally:
        _lock.release()


def reconciliar(dias=DIAS):
    """Sessoes gravadas que ja' nao existem na Intervals.icu -> 'apagada'.
    O objetivo escolhido passa para a atividade que a substituiu."""
    if not db.ENABLED:
        return {'status': 'erro', 'mensagem': 'sem base de dados local'}
    from api_client import icu_get
    from config import ATHLETE_ID
    desde = (date.today() - timedelta(days=dias)).isoformat()
    data, err = icu_get(f"/athlete/{ATHLETE_ID}/activities", {"oldest": desde},
                        timeout=120)
    if err or not isinstance(data, list):
        return {'status': 'erro', 'mensagem': str(err or 'resposta inesperada')}
    vivas = {}
    for a in data:
        if a.get('id') and _norm_tipo(a.get('type')) in MODALIDADES:
            vivas[str(a['id'])] = a
    cn = _ligar()
    gravadas = cn.execute(
        "SELECT activity_id, data, modalidade FROM wprime_sessao "
        "WHERE data >= ? AND COALESCE(estado, 'ok') != 'apagada'", (desde,)).fetchall()
    # salvaguarda: se a lista vier quase vazia (API com problemas), nao apagar
    if gravadas and len(vivas) < 0.5 * len(gravadas):
        cn.close()
        return {'status': 'erro', 'mensagem': (
            f'a Intervals.icu devolveu {len(vivas)} atividades para {len(gravadas)} '
            'gravadas: não marquei nada como apagado')}
    apagadas, passadas = [], []
    durs = _duracoes_db(dias)
    # editadas na Intervals.icu (descansos marcados, cortes, RPE): a base
    # local so' as apanha na sincronizacao dos ultimos dias; aqui atualiza-se
    # o JSON guardado e a sessao volta a ser gravada
    fontes = {r[0]: r[1] for r in cn.execute(
        "SELECT activity_id, fonte FROM wprime_sessao WHERE data >= ? "
        "AND COALESCE(estado, 'ok') != 'apagada'", (desde,))}
    editadas = [a for aid, a in vivas.items()
                if fontes.get(aid) and fontes[aid] != ht.fonte_da_atividade(a)]
    if editadas:
        try:
            import sync
            db.upsert_activities([r for r in (sync.to_row(a) for a in editadas) if r])
        except Exception as e:
            ESTADO['ultimo_erro'] = f'atualizar editadas: {type(e).__name__}: {e}'
    for aid, d, mod in gravadas:
        if aid in vivas:
            continue
        ht.marcar(cn, aid, d, mod, 'apagada', motivo='já não existe na Intervals.icu')
        apagadas.append(aid)
        nova = _substituta(d, mod, vivas, exceto=aid, dur=durs.get(aid, 0.0))
        if nova and _passar_escolha(cn, aid, nova):
            passadas.append({'de': aid, 'para': nova})
    cn.close()
    if apagadas:
        import drive_db_perfil as ddp
        ddp.upload()
    ESTADO['ultima_reconciliacao'] = datetime.now().isoformat(timespec='seconds')
    return {'status': 'ok', 'na_intervals': len(vivas), 'gravadas': len(gravadas),
            'apagadas': apagadas, 'objetivo_passado': passadas,
            'editadas': [str(a['id']) for a in editadas]}


def _duracao(a):
    for k in ('elapsed_time', 'moving_time'):
        v = (a or {}).get(k)
        if isinstance(v, (int, float)) and v > 0:
            return float(v)
    return 0.0


def _duracoes_db(dias):
    return {str(a['id']): _duracao(a) for a in _atividades(dias + 2)}


def _sobrepoem(ini1, dur1, ini2, dur2):
    """Duas sessoes sao a mesma se se sobrepoem no tempo (ou, sem duracao,
    se comecam a menos de 2 min uma da outra)."""
    try:
        t1 = datetime.fromisoformat(str(ini1)[:19])
        t2 = datetime.fromisoformat(str(ini2)[:19])
    except Exception:
        return False
    if not dur1 or not dur2:
        return abs((t2 - t1).total_seconds()) <= 120
    f1, f2 = t1 + timedelta(seconds=dur1), t2 + timedelta(seconds=dur2)
    sobre = (min(f1, f2) - max(t1, t2)).total_seconds()
    return sobre >= 0.5 * min(dur1, dur2)


def _substituta(d, mod, vivas, exceto, dur=0.0):
    try:
        t0 = datetime.fromisoformat(str(d)[:19])
    except Exception:
        return None
    melhor, dif = None, None
    for aid, a in vivas.items():
        if aid == exceto or _norm_tipo(a.get('type')) != mod:
            continue
        try:
            t = datetime.fromisoformat(_data(a))
        except Exception:
            continue
        s = abs((t - t0).total_seconds())
        if s <= JANELA_SUBSTITUTA_S and _sobrepoem(d, dur, _data(a), _duracao(a)) \
                and (dif is None or s < dif):
            melhor, dif = aid, s
    return melhor


def _passar_escolha(cn, de, para):
    """Copia o objetivo escolhido (classe_treino) da sessao apagada para a nova,
    se a nova ainda nao tiver um."""
    try:
        r = cn.execute('SELECT modalidade, data, classe, classe_auto, data_registo '
                       'FROM classe_treino WHERE activity_id = ?', (de,)).fetchone()
        if not r or cn.execute('SELECT 1 FROM classe_treino WHERE activity_id = ?',
                               (para,)).fetchone():
            return False
        cn.execute('INSERT INTO classe_treino (activity_id, modalidade, data, classe, '
                   'classe_auto, data_registo) VALUES (?, ?, ?, ?, ?, ?)', (para,) + tuple(r))
        # a nova volta a ser gravada com esta escolha
        cn.execute('UPDATE wprime_sessao SET assinatura = NULL, versao = 0 '
                   'WHERE activity_id = ?', (para,))
        cn.commit()
        return True
    except Exception:
        return False


def diagnostico(dias=DIAS):
    """Debug: o que esta' gravado, o que falta, o que parece errado."""
    if not db.ENABLED:
        return {'status': 'erro', 'mensagem': 'sem base de dados local'}
    pend, total = pendentes(dias)
    desde = (date.today() - timedelta(days=dias)).isoformat()
    cn = _ligar()
    q = lambda sql, a=(): cn.execute(sql, a).fetchall()
    por_estado = q("SELECT modalidade, COALESCE(estado, 'ok'), count(*) FROM wprime_sessao "
                   "WHERE data >= ? GROUP BY 1, 2 ORDER BY 1, 2", (desde,))
    por_classe = q("SELECT modalidade, classe_auto, count(*) FROM wprime_sessao "
                   "WHERE data >= ? AND COALESCE(estado, 'ok') = 'ok' "
                   "GROUP BY 1, 2 ORDER BY 1, 3 DESC", (desde,))
    cps = q("SELECT modalidade, cp_origem, min(cp), max(cp), min(wp), max(wp), count(*) "
            "FROM wprime_sessao WHERE data >= ? AND COALESCE(estado, 'ok') = 'ok' "
            "GROUP BY 1, 2", (desde,))
    versoes = q("SELECT COALESCE(versao, 0), count(*) FROM wprime_sessao GROUP BY 1")
    reps_orfas = q("SELECT count(*) FROM wprime_rep r LEFT JOIN wprime_sessao s "
                   "USING (activity_id) WHERE s.activity_id IS NULL "
                   "OR COALESCE(s.estado, 'ok') != 'ok'")[0][0]
    # o W' chegou a 0 numa sessao que nao era um teste maximo: o CP ou o W'
    # podem estar baixos para essa data
    w_zero = q("SELECT activity_id, data, modalidade, classe_auto, cp, minimo_pct "
               "FROM wprime_sessao WHERE data >= ? AND COALESCE(estado, 'ok') = 'ok' "
               "AND minimo_pct <= 0 AND classe_auto != 'Máximo / teste' "
               "ORDER BY data DESC LIMIT 20", (desde,))
    # duas sessoes vivas da mesma modalidade a comecar quase a' mesma hora
    vivas = q("SELECT activity_id, data, modalidade FROM wprime_sessao "
              "WHERE data >= ? AND COALESCE(estado, 'ok') != 'apagada' ORDER BY modalidade, data",
              (desde,))
    durs = _duracoes_db(dias)
    duplicadas = []
    for (a1, d1, m1), (a2, d2, m2) in zip(vivas, vivas[1:]):
        if m1 == m2 and _sobrepoem(d1, durs.get(a1), d2, durs.get(a2)):
            duplicadas.append([a1, a2, d1, d2, m1])
    lista = lambda est: [list(r) for r in q(
        "SELECT activity_id, data, modalidade, cp_origem FROM wprime_sessao "
        "WHERE data >= ? AND estado = ? ORDER BY data DESC", (desde, est))]
    ids_db = {str(a['id']) for a in _atividades(dias)}
    so_no_historico = [r[0] for r in q(
        "SELECT activity_id FROM wprime_sessao WHERE data >= ? "
        "AND COALESCE(estado, 'ok') != 'apagada'", (desde,)) if r[0] not in ids_db]
    erros = q("SELECT activity_id, data, modalidade, estado, cp_origem FROM wprime_sessao "
              "WHERE data >= ? AND estado IN ('erro', 'sem_cp') ORDER BY data DESC LIMIT 20",
              (desde,))
    sem_pot, apagadas = lista('sem_potencia'), lista('apagada')
    cn.close()
    problemas = []
    if pend:
        problemas.append(f'{len(pend)} sessões por gravar')
    if erros:
        problemas.append(f'{len(erros)} sessões com erro ou sem CP')
    if duplicadas:
        problemas.append(f'{len(duplicadas)} pares de sessões duplicadas')
    if reps_orfas:
        problemas.append(f'{reps_orfas} repetições sem sessão válida')
    if w_zero:
        problemas.append(f'{len(w_zero)} sessões (sem ser teste máximo) em que o W′ chegou a 0: '
                         'o CP dessa data pode estar baixo')
    if so_no_historico:
        problemas.append(f'{len(so_no_historico)} sessões no histórico que já não estão na base local')
    return {
        'status': 'ok', 'desde': desde, 'atividades_com_potencia_possivel': total,
        'por_gravar': len(pend),
        'por_gravar_exemplos': [{'id': str(a['id']), 'data': _data(a),
                                 'tipo': a.get('type')} for a in pend[:10]],
        'por_estado': [list(r) for r in por_estado],
        'por_classe': [list(r) for r in por_classe],
        'cp_usado': [{'modalidade': r[0], 'origem': r[1], 'cp_min': r[2], 'cp_max': r[3],
                      'wp_min': r[4], 'wp_max': r[5], 'n': r[6]} for r in cps],
        'versoes': [list(r) for r in versoes], 'versao_atual': ht.VERSAO,
        'w_a_zero': [list(r) for r in w_zero],
        'duplicadas': duplicadas, 'so_no_historico': so_no_historico[:20],
        'erros': [list(r) for r in erros], 'reps_orfas': reps_orfas,
        'sem_potencia': sem_pot, 'apagadas': apagadas,
        'fio': dict(ESTADO),
        'problemas': problemas or ['nada a assinalar'],
    }


# ── fio em segundo plano ─────────────────────────────────────────────────

def acordar():
    """Chamar depois de uma sincronizacao: grava ja' as sessoes novas."""
    _acordar.set()


def _volta():
    ESTADO['a_correr'] = True
    try:
        agora = time.time()
        ult = ESTADO.get('_t_rec') or 0
        if agora - ult >= RECONCILIAR_S:
            ESTADO['_t_rec'] = agora
            r = reconciliar()
            if r.get('status') != 'ok':
                ESTADO['ultimo_erro'] = r.get('mensagem')
        # varios lotes seguidos ate' nao faltar nada (com pausas entre sessoes)
        ocupado = 0
        for _ in range(60):
            r = preencher(n=LOTE, pausa=PAUSA_S)
            if r.get('status') == 'ocupado' and ocupado < 15:
                # o botao esta' a gravar: espera e continua, em vez de
                # desistir ate' a' volta seguinte (30 min)
                ocupado += 1
                time.sleep(60)
                continue
            if r.get('status') != 'ok':
                break
            ESTADO['feitas_total'] += len(r.get('feitas') or [])
            ESTADO['falhas_total'] += len(r.get('falhas') or [])
            if not r.get('faltam') or not (r.get('feitas') or r.get('falhas')):
                break
        # corrida: o pace de cada sessao (curvas de pace e velocidade critica)
        try:
            import run_curvas
            for _ in range(30):
                rr = run_curvas.preencher(n=10, pausa=PAUSA_S)
                if rr.get('status') != 'ok' or not rr.get('faltam') or not rr.get('feitas'):
                    break
        except Exception as e:
            ESTADO['ultimo_erro'] = f'run_curvas: {type(e).__name__}: {e}'
    except Exception as e:
        ESTADO['ultimo_erro'] = f'{type(e).__name__}: {e}'
        traceback.print_exc()
    finally:
        ESTADO['a_correr'] = False
        ESTADO['ultima_volta'] = datetime.now().isoformat(timespec='seconds')


def _laco():
    time.sleep(90)            # deixa o servidor arrancar primeiro
    while True:
        _volta()
        _acordar.wait(INTERVALO_S)
        _acordar.clear()


def iniciar():
    """Arranca o fio uma vez, se houver base de dados e nao estiver desligado."""
    global _arrancou
    if _arrancou or not db.ENABLED or os.environ.get('WPRIME_AUTO', '1') == '0':
        return False
    _arrancou = True
    ESTADO['ligado'] = True
    threading.Thread(target=_laco, name='wprime_auto', daemon=True).start()
    return True
