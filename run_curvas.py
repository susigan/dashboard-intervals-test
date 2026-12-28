"""Corrida: curvas de pace por sessao, velocidade critica e o pace dos
recordes de potencia.

A Intervals.icu da' as curvas de potencia de todas as sessoes numa so'
chamada (power_curves); o pace calcula-se aqui a partir dos streams de cada
corrida, uma vez por sessao, e fica na tabela run_curvas:

  vel        melhor velocidade (m/s) por duracao
  gap        melhor velocidade ajustada a' inclinacao (Minetti)
  vel_pot    velocidade na janela do melhor esforco de potencia
  grade_pot  declive nessa janela
  watts      melhor potencia por duracao (para conferir com power_curves)
  custo      (W/kg)/(m/s) medio da sessao a correr

Grava-se sozinho em segundo plano (wprime_auto) e com
POST /api/run/curvas/atualizar.
"""
import json
import os
import sys
import time
from datetime import date, datetime, timedelta

AQUI = os.path.dirname(os.path.abspath(__file__))
if os.path.join(AQUI, 'utils') not in sys.path:
    sys.path.insert(0, os.path.join(AQUI, 'utils'))

import db                     # noqa: E402
import pace_run as pr         # noqa: E402

# so' corrida a serio: caminhadas e trilhos a andar estragam o pace
TIPOS_CORRIDA = ('Run', 'VirtualRun', 'TrailRun', 'Treadmill', 'Running')
DIAS = 1100
ESTADO = {'ultimo': None, 'feitas': 0, 'erro': None}


def criar_tabela():
    if not db.ENABLED:
        return
    db._exec("""CREATE TABLE IF NOT EXISTS run_curvas (
        activity_id TEXT PRIMARY KEY, date TEXT, type TEXT, weight DOUBLE PRECISION,
        secs TEXT, vel TEXT, gap TEXT, vel_pot TEXT, grade_pot TEXT, watts TEXT,
        w_vel TEXT, custo DOUBLE PRECISION, distancia DOUBLE PRECISION,
        saltos_m DOUBLE PRECISION, estado TEXT,
        updated_at TEXT)""")


def _ja_feitas():
    r = db._exec("SELECT activity_id FROM run_curvas", fetch='all') or []
    return {str(x[0]) for x in r}


def pendentes(dias=DIAS):
    desde = (date.today() - timedelta(days=dias)).isoformat()
    feitas = _ja_feitas()
    out = [a for a in (db.load_activities(desde) or [])
           if a.get('type') in TIPOS_CORRIDA and str(a.get('id')) not in feitas
           and (a.get('distance') or 0) > 400]
    out.sort(key=lambda a: a.get('start_date_local') or '')
    return out


def _streams(aid):
    from api_client import icu_get
    raw, err = icu_get(f"/activity/{aid}/streams")
    if err:
        return None, err
    lista = raw.get('streams') if isinstance(raw, dict) else raw
    st = {}
    for s in (lista or []):
        if isinstance(s, dict) and (s.get('type') or s.get('name')):
            st[s.get('type') or s.get('name')] = s.get('data') or []
    return st, None


def gravar_uma(a):
    aid = str(a['id'])
    st, err = _streams(aid)
    linha = {'activity_id': aid, 'date': (a.get('start_date_local') or '')[:10],
             'type': a.get('type'), 'weight': a.get('icu_weight')}
    if err or not st or not st.get('distance'):
        linha['estado'] = 'erro' if err and '404' not in str(err) else 'sem_distancia'
        _upsert(linha, {})
        return linha['estado']
    c = pr.curvas_da_sessao(st.get('time'), st.get('distance'),
                            st.get('fixed_altitude') or st.get('altitude'),
                            st.get('watts'), a.get('icu_weight'), db.DURACOES)
    linha['estado'] = 'ok'
    _upsert(linha, c)
    return 'ok'


def _upsert(linha, c):
    j = lambda k: json.dumps(c.get(k) or [])
    db._exec("""INSERT INTO run_curvas (activity_id, date, type, weight, secs, vel, gap,
                vel_pot, grade_pot, watts, w_vel, custo, distancia, saltos_m, estado,
                updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT (activity_id) DO UPDATE SET
                date=EXCLUDED.date, type=EXCLUDED.type, weight=EXCLUDED.weight,
                secs=EXCLUDED.secs, vel=EXCLUDED.vel, gap=EXCLUDED.gap,
                vel_pot=EXCLUDED.vel_pot, grade_pot=EXCLUDED.grade_pot,
                watts=EXCLUDED.watts, w_vel=EXCLUDED.w_vel, custo=EXCLUDED.custo,
                distancia=EXCLUDED.distancia, saltos_m=EXCLUDED.saltos_m,
                estado=EXCLUDED.estado,
                updated_at=EXCLUDED.updated_at""",
             (linha['activity_id'], linha['date'], linha.get('type'), linha.get('weight'),
              j('secs'), j('vel'), j('gap'), j('vel_pot'), j('grade_pot'), j('watts'),
              j('w_vel'), c.get('custo'), c.get('distancia'), c.get('saltos_m'),
              linha.get('estado'),
              datetime.now().strftime('%Y-%m-%d %H:%M:%S')))


def preencher(n=10, dias=DIAS, pausa=1.0):
    if not db.ENABLED:
        return {'status': 'sem_bd'}
    criar_tabela()
    falta = pendentes(dias)
    feitas = []
    for a in falta[:n]:
        try:
            feitas.append((str(a['id']), gravar_uma(a)))
        except Exception as e:
            ESTADO['erro'] = f'{a.get("id")}: {type(e).__name__}: {e}'
            feitas.append((str(a['id']), 'erro'))
        if pausa:
            time.sleep(pausa)
    ESTADO.update(ultimo=datetime.now().isoformat(timespec='seconds'),
                  feitas=ESTADO['feitas'] + len(feitas))
    return {'status': 'ok', 'feitas': feitas, 'faltam': max(0, len(falta) - len(feitas))}


def carregar(desde=None, ate=None):
    """Linhas de run_curvas com estado ok, por data."""
    if not db.ENABLED:
        return []
    criar_tabela()
    cond, args = ["estado = 'ok'"], []
    if desde:
        cond.append('date >= ?')
        args.append(desde)
    if ate:
        cond.append('date <= ?')
        args.append(ate)
    rows = db._exec(f"""SELECT activity_id, date, weight, secs, vel, gap, vel_pot,
                        grade_pot, watts, custo, w_vel, distancia, saltos_m FROM run_curvas
                        WHERE {' AND '.join(cond)} ORDER BY date""",
                    tuple(args), fetch='all') or []
    out = []
    for r in rows:
        try:
            out.append({'activity_id': str(r[0]), 'date': str(r[1])[:10],
                        'weight': r[2], 'secs': json.loads(r[3] or '[]'),
                        'vel': json.loads(r[4] or '[]'), 'gap': json.loads(r[5] or '[]'),
                        'vel_pot': json.loads(r[6] or '[]'),
                        'grade_pot': json.loads(r[7] or '[]'),
                        'watts': json.loads(r[8] or '[]'), 'custo': r[9],
                        'w_vel': json.loads(r[10] or '[]'),
                        'gps_mau': pr.gps_mau(r[12], r[11])})
        except Exception:
            pass
    return out


def relacao_pace():
    """Relacao potencia -> velocidade no formato de
    perfil_metabolico.regressao_pace_watts (pace_de_watts usa-a tal como
    esta): velocidade = watts / (peso x custo habitual), em plano. E' a
    mesma conversao do eixo de pace dos graficos. None sem custo calculado."""
    curvas = carregar()
    custos = [c['custo'] for c in curvas]
    hab = pr.custo_habitual(custos)
    pesos = [c['weight'] for c in curvas if c.get('weight')]
    peso = pesos[-1] if pesos else None
    if not (hab and peso):
        return None
    return {'suficiente': True, 'metodo': 'custo', 'declive_ms_por_w': 1.0 / (peso * hab),
            'intercepto_ms': 0.0, 'custo_habitual': hab, 'peso': peso,
            'n': sum(1 for c in custos if c)}


def paces_dos_pontos(pontos, datas=None):
    """Pace de cada ponto de potencia do CP-Model.

    pontos: [{'t', 'w'}]; datas: {str(t): 'AAAA-MM-DD'} (datas_dos_mmp).
    Procura a corrida desse dia com essa potencia nessa duracao e devolve o
    pace REAL nessa janela (com a inclinacao media); sem ela, o pace
    equivalente em plano (custo habitual e peso). Antes usava-se uma recta
    das medias de sessoes inteiras (r2 ~0,3), que dava 6:03/km a 412 W.
    -> ({str(t): {...}}, {'custo_habitual', 'peso'})"""
    curvas = carregar()
    hab = pr.custo_habitual([c['custo'] for c in curvas])
    pesos = [c['weight'] for c in curvas if c.get('weight')]
    peso = pesos[-1] if pesos else None
    datas = datas or {}
    out = {}
    for p in pontos or []:
        t, w = int(p['t']), float(p['w'])
        real, dmin = None, None
        for c in curvas:
            if datas.get(str(t)) and c['date'] != datas[str(t)]:
                continue
            wc = _por_secs(c, 'watts').get(t)
            v = _por_secs(c, 'vel_pot').get(t)
            if not wc or not v or abs(wc - w) > max(2.0, 0.01 * w):
                continue
            if dmin is None or abs(wc - w) < dmin:
                g = _por_secs(c, 'grade_pot').get(t) if c.get('grade_pot') else None
                dmin = abs(wc - w)
                real = {'seg_km': round(1000 / v, 1), 'texto': pr.pace_txt(v) + '/km',
                        'origem': 'real', 'activity_id': c['activity_id'],
                        'grade_pct': round(g * 100, 1) if g else None}
        if real:
            out[str(t)] = real
        elif hab and peso and t >= 120:
            # abaixo de 2 min a potencia inclui a aceleracao: o equivalente
            # em plano daria paces que ninguem correu
            v = w / (peso * hab)
            out[str(t)] = {'seg_km': round(1000 / v, 1), 'texto': pr.pace_txt(v) + '/km',
                           'origem': 'equivalente'}
    return out, {'custo_habitual': hab, 'peso': peso}


def _por_secs(c, chave):
    return {int(s): v for s, v in zip(c['secs'], c[chave] or []) if v}


def _plausivel(c, s, hab):
    """O melhor pace desta duracao bate com a potencia nessa janela? Sem
    potencia (ou sem custo habitual) nao ha' como saber: conta."""
    if c.get('gps_mau') and s < pr.DUR_GPS:
        return False
    if s < 120:
        return True       # nos sprints a aceleracao mexe no custo: so' conta o GPS
    v = _por_secs(c, 'vel').get(s)
    w = _por_secs(c, 'w_vel').get(s) if c.get('w_vel') else None
    cu = pr.custo_de(w, c.get('weight'), v)
    # so' o lado baixo: pace rapido demais para a potencia = salto do GPS.
    # Custo alto (potencia acima do pace) e' erro da potencia, o pace vale.
    return not (cu and hab and cu < hab * (1 - pr.DESVIO_SUSPEITO))


def _excluidos():
    try:
        import api_cp
        return api_cp.excluidos('Run')
    except Exception:
        return set()


def _nomes(ids):
    try:
        return db._nomes_actividades(list(ids))
    except Exception:
        return {}


def recordes(desde=None, ate=None):
    """O pace de cada recorde de potencia + os melhores por pace e por GAP."""
    curvas = carregar(desde, ate)
    excl = _excluidos()
    hab = pr.custo_habitual([c['custo'] for c in curvas if c['activity_id'] not in excl])
    por_aid = {c['activity_id']: c for c in curvas}
    try:
        rp = db.calcular_recordes('Run', desde, ate)
    except Exception:
        rp = {'melhores': {}}
    potencia = []
    for s, m in sorted((rp.get('melhores') or {}).items(), key=lambda x: int(x[0])):
        c = por_aid.get(str(m['activity_id']))
        v = g = None
        if c:
            v = _por_secs(c, 'vel_pot').get(int(s))
            g = _por_secs(c, 'grade_pot').get(int(s))
        peso = (c or {}).get('weight') or m.get('weight')
        custo = round(m['watts'] / peso / v, 3) if v and peso else None
        potencia.append({
            'secs': int(s), 'watts': round(m['watts']), 'date': m['date'],
            'activity_id': m['activity_id'], 'name': m.get('name'),
            'vel': v, 'kmh': round(v * 3.6, 1) if v else None, 'pace': pr.pace_txt(v),
            'grade_pct': round(g * 100, 1) if g is not None else None,
            'custo': custo,
            'estado': ('sem_pace' if not c else
                       'excluido' if str(m['activity_id']) in excl else
                       'gps' if c.get('gps_mau') and int(s) < pr.DUR_GPS else
                       pr.estado_recorde(custo, hab))})
    melhores = {}
    suspeitos = 0
    for chave in ('vel', 'gap'):
        best = {}
        for c in curvas:
            if c['activity_id'] in excl:
                continue
            for s, v in _por_secs(c, chave).items():
                if not v or v > pr.V_MAX or not _plausivel(c, s, hab):
                    suspeitos += chave == 'vel' and not _plausivel(c, s, hab)
                    continue
                if s not in best or v > best[s]['vel']:
                    best[s] = {'vel': v, 'date': c['date'], 'activity_id': c['activity_id']}
        melhores[chave] = best
    nomes = _nomes({b['activity_id'] for ch in melhores.values() for b in ch.values()})
    pace = []
    # abaixo de 30 s o GPS (1 ponto por segundo, +-3 m) nao mede pace
    for s in sorted(x for x in set(melhores['vel']) | set(melhores['gap']) if x >= 30):
        b, gg = melhores['vel'].get(s), melhores['gap'].get(s)
        pace.append({'secs': s,
                     'vel': b and b['vel'], 'kmh': b and round(b['vel'] * 3.6, 1),
                     'pace': b and pr.pace_txt(b['vel']), 'date': b and b['date'],
                     'activity_id': b and b['activity_id'],
                     'name': b and (nomes.get(b['activity_id']) or {}).get('name'),
                     # GAP em menos de 2 min depende demais do ruido da altitude
                     'gap_pace': gg and s >= 120 and pr.pace_txt(gg['vel']) or None,
                     'gap_kmh': gg and s >= 120 and round(gg['vel'] * 3.6, 1) or None})
    pesos = [c['weight'] for c in sorted(curvas, key=lambda c: c['date']) if c.get('weight')]
    return {'custo_habitual': hab, 'peso': pesos[-1] if pesos else None,
            'n_sessoes': len(curvas), 'potencia': potencia,
            'pace': pace, 'excluidos': sorted(excl), 'pace_suspeitos': suspeitos,
            'faltam': len(pendentes()) if db.ENABLED else None}


def velocidade_critica(desde=None, ate=None, season=None):
    out = _velocidade_critica(desde, ate, season)
    if not (desde or season or ate) and not (out.get('vel') or {}).get('modelo'):
        # a season actual (desde a ultima off-season) ainda nao tem esforcos
        # de 2 a 20 min: usa o ultimo ano, e diz isso
        um_ano = (date.today() - timedelta(days=365)).isoformat()
        alt = _velocidade_critica(um_ano, None, None)
        if (alt.get('vel') or {}).get('modelo'):
            alt['ambito'] = f"últimos 365 dias ({out.get('ambito')} ainda sem esforços de 2 a 20 min)"
            return alt
    return out


CHAVE_CS = (300, 720, 1200)     # as duracoes classicas do CP da corrida


def _melhores_por_season(curvas, chave, season, marcos, hab):
    """Melhores de 2 a 20 min da season pela regra das seasons do CP
    (perfil_metabolico._por_margem). -> ({s: (vel, data, aid)}, {s: season})"""
    import sys as _s
    import os as _o
    _s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), 'utils'))
    import perfil_metabolico as pmet
    from config import season_de
    por, aids, primeira = {d: {} for d in pr.DUR_CS}, {}, {}
    for c in curvas:
        sea = season_de(c['date'], marcos)
        if sea not in primeira or c['date'] < primeira[sea]:
            primeira[sea] = c['date']
        for s, v in _por_secs(c, chave).items():
            if s not in por or v > pr.V_MAX or not _plausivel(c, s, hab):
                continue
            if sea not in por[s] or v > por[s][sea][0]:
                por[s][sea] = (v, c['date'])
                aids[(s, sea)] = c['activity_id']
    ef, _p, _completa = pmet._por_margem(por, {}, primeira, season, list(pr.DUR_CS),
                                         list(CHAVE_CS), pmet.MARGEM_SEASON)
    best = {s: (v[0], v[1], aids.get((s, v[2]))) for s, v in ef.items() if v}
    return best, {s: v[2] for s, v in ef.items() if v}


def pace_da_sessao(activity_id, data):
    """Para o cartao de recorde da sessao: os melhores paces de 2 a 20 min
    desta corrida contra o que valia na vespera, pela regra das seasons.
    -> {'novos': [{t, pace, antes, antes_data}], 'margem': [{t, pace, ref,
    ref_season, season, pct}], 'pendente': bool}"""
    from config import season_de
    try:
        from api_client import seasons_do_atleta
        marcos = seasons_do_atleta() or []
    except Exception:
        marcos = []
    excl = _excluidos()
    curvas = [x for x in carregar() if x['activity_id'] not in excl
              or x['activity_id'] == str(activity_id)]
    c = next((x for x in curvas if x['activity_id'] == str(activity_id)), None)
    out = {'novos': [], 'margem': [], 'pendente': c is None}
    if c is None:
        return out
    d = str(data)[:10]
    antes = [x for x in curvas if x['date'] < d]
    if not antes:
        return out
    hab = pr.custo_habitual([x['custo'] for x in curvas])
    sea = season_de(d, marcos)
    best, seas = _melhores_por_season(antes, 'vel', sea, marcos, hab)
    import perfil_metabolico as pmet
    mg = pmet.MARGEM_SEASON
    for s, v in sorted(_por_secs(c, 'vel').items()):
        if s not in pr.DUR_CS or v > pr.V_MAX or not _plausivel(c, s, hab):
            continue
        ref = best.get(s)
        if not ref:
            continue
        if v > ref[0] * 1.005:
            out['novos'].append({'t': s, 'pace': pr.pace_txt(v), 'kmh': round(v * 3.6, 1),
                                 'antes': pr.pace_txt(ref[0]), 'antes_data': ref[1]})
        elif seas.get(s) and seas[s] != sea and v >= ref[0] * (1 - mg):
            out['margem'].append({'t': s, 'pace': pr.pace_txt(v), 'ref': pr.pace_txt(ref[0]),
                                  'ref_season': seas[s], 'season': sea,
                                  'pct': round((v / ref[0] - 1) * 100, 1)})
    return out


def _velocidade_critica(desde=None, ate=None, season=None):
    """CS e D' com os melhores de 2 a 20 min (pace e GAP), a relacao com a
    potencia e a serie do custo ao longo do tempo."""
    from config import season_de
    try:
        from api_client import seasons_do_atleta
        marcos = seasons_do_atleta() or []
    except Exception:
        marcos = []
    curvas = carregar(None, ate)
    excl = _excluidos()
    curvas = [c for c in curvas if c['activity_id'] not in excl]
    por_season = False
    if desde and not season:
        sel = [c for c in curvas if c['date'] >= desde]
        ambito = f'desde {desde}'
    else:
        season = season or season_de(date.today().isoformat(), marcos)
        por_season = True
        ambito = f'season {season}'
        sel = [c for c in curvas if season_de(c['date'], marcos) == season]
    out = {'status': 'ok', 'ambito': ambito, 'n_sessoes': len(sel)}
    hab_todos = pr.custo_habitual([c['custo'] for c in curvas])
    fora = 0
    for chave in ('vel', 'gap'):
        if por_season:
            # a mesma regra das seasons do CP: enquanto a season nao chega a
            # menos de 5% da anterior nas duracoes-chave, valem os paces da
            # anterior; um pace mais rapido (PR) entra logo
            best, seas = _melhores_por_season(curvas, chave, season, marcos, hab_todos)
            if chave == 'vel':
                out['seasons_dos_pontos'] = seas
        else:
            best = {}
            for c in sel:
                for s, v in _por_secs(c, chave).items():
                    if s not in pr.DUR_CS or v > pr.V_MAX:
                        continue
                    if not _plausivel(c, s, hab_todos):
                        fora += chave == 'vel'
                        continue
                    if s not in best or v > best[s][0]:
                        best[s] = (v, c['date'], c['activity_id'])
        fit = pr.ajustar_cs([(s, best[s][0]) for s in sorted(best)])
        pontos = [{'secs': s, 'vel': best[s][0], 'pace': pr.pace_txt(best[s][0]),
                   'kmh': round(best[s][0] * 3.6, 1), 'date': best[s][1],
                   'activity_id': best[s][2]} for s in sorted(best)]
        if fit:
            fit['pace'] = pr.pace_txt(fit['cs'])
            fit['kmh'] = round(fit['cs'] * 3.6, 2)
            prev = dict(fit.pop('previsto'))
            for p in pontos:
                p['previsto_pace'] = pr.pace_txt(prev.get(p['secs']))
        out[chave] = {'pontos': pontos, 'modelo': fit}
    # potencia e pace: custo habitual e o CP que o pace preve
    # sem corridas no periodo (inicio de season): o custo e o peso de todas
    hab = pr.custo_habitual([c['custo'] for c in sel]) or hab_todos
    pesos = [c['weight'] for c in (sel or curvas) if c.get('weight')] or \
        [c['weight'] for c in curvas if c.get('weight')]
    peso = pesos[-1] if pesos else None
    out['custo_habitual'] = hab
    out['peso'] = peso
    out['pontos_fora'] = fora
    m = (out.get('vel') or {}).get('modelo')
    if m and hab and peso:
        out['cp_pelo_pace_w'] = round(m['cs'] * hab * peso)
    try:
        import api_cp
        cpd = api_cp.cp_na_data('Run', ate or date.today().isoformat())
        if cpd.get('status') == 'ok':
            out['cp_potencia'] = {'cp_w': cpd.get('cp_w'), 'wp_j': cpd.get('wp_j'),
                                  'modelo': cpd.get('modelo'), 'origem': cpd.get('origem'),
                                  'data_referencia': cpd.get('data_referencia')}
            if m and peso and cpd.get('cp_w'):
                out['custo_no_cs'] = round(cpd['cp_w'] / peso / m['cs'], 3)
    except Exception:
        pass
    out['serie_custo'] = [{'date': c['date'], 'custo': c['custo'],
                           'activity_id': c['activity_id']}
                          for c in curvas if c.get('custo')][-120:]
    out['faltam'] = len(pendentes()) if db.ENABLED else None
    return out


def registar(app):
    from flask import jsonify, request

    @app.route('/api/run/recordes')
    def api_run_recordes():
        try:
            return jsonify(recordes(request.args.get('desde') or None,
                                    request.args.get('ate') or None))
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': f'{type(e).__name__}: {e}'}), 500

    @app.route('/api/run/relacao')
    def api_run_relacao():
        # potencia -> pace equivalente em plano, para as paginas mostrarem o
        # pace ao lado dos watts da corrida
        try:
            return jsonify(relacao_pace() or {'suficiente': False})
        except Exception as e:
            return jsonify({'suficiente': False, 'erro': f'{type(e).__name__}: {e}'})

    @app.route('/api/run/velocidade_critica')
    def api_run_cs():
        try:
            return jsonify(velocidade_critica(request.args.get('desde') or None,
                                              request.args.get('ate') or None,
                                              request.args.get('season') or None))
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': f'{type(e).__name__}: {e}'}), 500

    @app.route('/api/run/curvas/atualizar', methods=['GET', 'POST'])
    def api_run_atualizar():
        try:
            n = max(1, min(20, int(request.args.get('n') or 5)))
            return jsonify(preencher(n=n, pausa=0.5))
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': f'{type(e).__name__}: {e}'}), 500
