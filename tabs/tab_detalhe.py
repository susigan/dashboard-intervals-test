"""Pagina de detalhe de uma atividade — streams, NIRS, curvas e custom fields."""

from flask import jsonify, request
import db
from api_client import (icu_get, norm_tipo, num, kj_da_atividade,
                        kj_do_stream, parse_streams)
from config import STD_FIELDS, ATHLETE_ID
from tabs.base import page

SLUG = 'atividades'


def api_full(activity_id):
    """Atividade + streams + power-vs-hr + curvas + histogramas."""
    act, err = icu_get(f"/activity/{activity_id}")
    if err:
        return jsonify({'error': err}), 502

    custom_fields = {k: v for k, v in act.items() if k not in STD_FIELDS}
    act['_type_norm'] = norm_tipo(act.get('type'))
    act['_kj'] = round(kj_da_atividade(act), 2)

    # Streams: da base de dados se ja foram carregados uma vez (lazy loading).
    streams, stream_meta = db.get_streams(activity_id)
    fonte_streams = 'db'
    if not streams:
        sdata, _ = icu_get(f"/activity/{activity_id}/streams", {"includeDefaults": "true"})
        streams, stream_meta, _w = parse_streams(sdata)
        fonte_streams = 'api'
        if db.ENABLED and streams:
            try:
                db.upsert_streams(activity_id, stream_meta, streams)
            except Exception as e:
                print(f"Nao consegui guardar streams: {e}")
    watts_raw = streams.get('watts') if streams else None

    # kJ recalculado a partir do stream, para validar icu_joules.
    # n_pontos vem dos metadados porque a serie foi reduzida para o grafico.
    dt = num(act.get('icu_median_time_delta'), 1.0) or 1.0
    n_watts = next((m.get('points') for m in (stream_meta or [])
                    if m.get('type') == 'watts'), None)
    kj_stream = kj_do_stream(watts_raw, dt, n_watts)

    pvh, _ = icu_get(f"/activity/{activity_id}/power-vs-hr")
    ivs, _ = icu_get(f"/activity/{activity_id}/intervals")
    pcurve, _ = icu_get(f"/activity/{activity_id}/power-curve")
    phist, _ = icu_get(f"/activity/{activity_id}/power-histogram")
    hhist, _ = icu_get(f"/activity/{activity_id}/hr-histogram")

    if isinstance(pcurve, dict):
        pcurve = {k: pcurve.get(k) for k in
                  ('secs', 'watts', 'values', 'watts_per_kg', 'weight',
                   'vo2max_5m', 'compound_score_5m')}

    icu_kj = num(act.get('icu_joules')) / 1000.0
    run_pace = None
    if act['_type_norm'] == 'Run':
        # para mostrar o pace ao lado de cada potencia: o equivalente em
        # plano (custo habitual x peso), a mesma conversao dos graficos
        try:
            import run_curvas
            run_pace = run_curvas.relacao_pace()
        except Exception:
            run_pace = None
    # tipo de treino pela FC (leve/moderado/pesado em % da FC maxima de
    # sempre da modalidade), para comparar com o RPE; nao grava nada
    try:
        import fc_tipo
        from api_client import fetch_activities
        tipo_fc = fc_tipo.da_atividade(act, hhist if isinstance(hhist, list) else None,
                                       fetch_activities())
    except Exception as e:
        print(f"fc_tipo: {type(e).__name__}: {e}")
        tipo_fc = None
    # zonas pelos testes Moxy x VST (faixas de BP1 e BP2 em FC e watts)
    try:
        import limiares_testes
        zonas_testes = limiares_testes.da_atividade(act, ivs, phist, hhist)
    except Exception as e:
        print(f"limiares_testes: {type(e).__name__}: {e}")
        zonas_testes = None
    return jsonify({
        'run_pace': run_pace,
        'fc_tipo': tipo_fc,
        'zonas_testes': zonas_testes,
        'status': 'OK',
        'activity': act,
        'custom_fields': custom_fields,
        'streams': streams,
        'stream_meta': stream_meta,
        'streams_fonte': fonte_streams,
        'kj_stream': kj_stream,
        'fonte_streams': fonte_streams,
        'kj_icu_joules': round(icu_kj, 2),
        'kj_delta_pct': (round((kj_stream - icu_kj) / icu_kj * 100, 2)
                         if kj_stream and icu_kj else None),
        'power_vs_hr': pvh or {},
        'intervals': ivs or {},
        'power_curve': pcurve or {},
        'power_histogram': phist or [],
        'hr_histogram': hhist or [],
        'meta': {
            'custom_field_count': len(custom_fields),
            'stream_count': len(stream_meta),
            'has_nirs': any(m['nirs'] for m in stream_meta),
            'null_fields': sorted([k for k, v in act.items() if v is None]),
        },
    })


def api_dfa(activity_id):
    """a1 da sessao e de cada intervalo, dos streams do alphaHRV."""
    import hrv_limiares as hl
    bruto, err = icu_get(f"/activity/{activity_id}/streams")
    if err:
        return jsonify({'ok': False, 'motivo': f'API: {err}'})
    lista = bruto.get('streams', []) if isinstance(bruto, dict) else (bruto or [])
    por_nome = {}
    for st in lista:
        if isinstance(st, dict) and (st.get('type') or st.get('name')):
            por_nome[st.get('type') or st.get('name')] = st.get('data') or []

    def _achar(*alvos):
        norm = lambda x: ''.join(c for c in str(x).lower() if c.isalnum())
        for a in alvos:
            for k in por_nome:
                if norm(k) == norm(a):
                    return por_nome[k]
        return None

    streams = {
        'dfa_a1': _achar('dfa_a1', 'dfaa1', 'alpha1'),
        'artifacts': _achar('artifacts', 'artifact_pct'),
        'respiration': _achar('respiration', 'RespirationRateAlphaHRV'),
    }
    ivs, _ = icu_get(f"/activity/{activity_id}/intervals")
    ivs = (ivs or {}).get('icu_intervals', []) if isinstance(ivs, dict) else (ivs or [])
    return jsonify(hl.resumo_a1(streams, ivs))


def api_debug(activity_id):
    """Sonda todos os endpoints disponiveis para esta atividade."""
    out = {'activity_id': activity_id, 'endpoints': {}}
    probes = [
        ('activity',        f"/activity/{activity_id}", {"intervals": "true"}),
        ('streams',         f"/activity/{activity_id}/streams", {"includeDefaults": "true"}),
        ('intervals',       f"/activity/{activity_id}/intervals", None),
        ('power_vs_hr',     f"/activity/{activity_id}/power-vs-hr", None),
        ('power_curve',     f"/activity/{activity_id}/power-curve", None),
        ('hr_curve',        f"/activity/{activity_id}/hr-curve", None),
        ('power_histogram', f"/activity/{activity_id}/power-histogram", None),
        ('hr_histogram',    f"/activity/{activity_id}/hr-histogram", None),
        ('time_at_hr',      f"/activity/{activity_id}/time-at-hr", None),
        ('best_efforts_w',  f"/activity/{activity_id}/best-efforts", {"stream": "watts"}),
        ('best_efforts_hr', f"/activity/{activity_id}/best-efforts", {"stream": "heartrate"}),
        ('interval_stats',  f"/activity/{activity_id}/interval-stats",
                            {"start_index": 0, "end_index": 60}),
        ('weather_summary', f"/activity/{activity_id}/weather-summary", None),
        ('segments',        f"/activity/{activity_id}/segments", None),
        ('hr_load_model',   f"/activity/{activity_id}/hr-load-model", None),
        ('power_spike',     f"/activity/{activity_id}/power-spike-model", None),
    ]
    for name, path, params in probes:
        data, err = icu_get(path, params)
        if err:
            out['endpoints'][name] = {'ok': False, 'error': err}
            continue
        info = {'ok': True, 'type': type(data).__name__}
        if isinstance(data, list):
            info['count'] = len(data)
            if name == 'streams':
                info['streams'] = [{
                    'type': s.get('type'), 'name': s.get('name'),
                    'custom': s.get('custom'), 'allNull': s.get('allNull'),
                    'points': len(s.get('data') or []) if isinstance(s.get('data'), list) else None,
                    'sample': (s.get('data') or [])[:5] if isinstance(s.get('data'), list) else None,
                } for s in data]
            else:
                info['sample'] = data[:3]
        elif isinstance(data, dict):
            info['keys'] = sorted(data.keys())
            info['null_keys'] = sorted([k for k, v in data.items() if v is None])
            if name == 'activity':
                info['custom_fields'] = {k: v for k, v in data.items()
                                         if k not in STD_FIELDS and not isinstance(v, (list, dict))}
                info['standard_fields'] = {k: v for k, v in data.items()
                                           if k in STD_FIELDS and not isinstance(v, (list, dict))}
            else:
                info['sample'] = {k: (str(v)[:120] if isinstance(v, (list, dict)) else v)
                                  for k, v in list(data.items())[:40]}
        out['endpoints'][name] = info
    return jsonify(out)


def api_debug_athlete():
    """Perfil, custom fields e definicoes do atleta."""
    out = {}
    for name, path in [
        ('athlete',        f"/athlete/{ATHLETE_ID}"),
        ('custom_item',    f"/athlete/{ATHLETE_ID}/custom-item"),
        ('activity_tags',  f"/athlete/{ATHLETE_ID}/activity-tags"),
        ('sport_settings', f"/athlete/{ATHLETE_ID}/sport-settings"),
        ('training_plan',  f"/athlete/{ATHLETE_ID}/training-plan"),
    ]:
        data, err = icu_get(path)
        if err:
            out[name] = {'ok': False, 'error': err}
        elif isinstance(data, dict):
            out[name] = {'ok': True, 'keys': sorted(data.keys()),
                         'values': {k: v for k, v in data.items()
                                    if not isinstance(v, (list, dict))}}
        elif name == 'custom_item':
            out[name] = {'ok': True, 'count': len(data), 'items': [{
                'id': it.get('id'), 'name': it.get('name'), 'type': it.get('type'),
                'code': (it.get('content') or {}).get('code'),
                'value_type': (it.get('content') or {}).get('type'),
                'units': (it.get('content') or {}).get('units'),
                'description': it.get('description'),
            } for it in data]}
        else:
            out[name] = {'ok': True, 'count': len(data), 'sample': data[:5]}
    return jsonify(out)


def _atividade_e_streams(activity_id):
    """(act, modalidade, streams {tipo: dados}, achar(nomes), erro)."""
    act, err = icu_get(f"/activity/{activity_id}")
    if err:
        return None, None, {}, None, err
    mod = norm_tipo(act.get('type'))
    raw, err2 = icu_get(f"/activity/{activity_id}/streams")
    if err2:
        return act, mod, {}, None, err2
    lista = raw
    if isinstance(lista, dict):
        lista = lista.get('streams') or lista.get('content') or []
    streams = {}
    for st in (lista or []):
        if isinstance(st, dict) and (st.get('type') or st.get('name')):
            streams[st.get('type') or st.get('name')] = st.get('data') or []

    def _achar(nomes):
        norm = lambda x: ''.join(c for c in str(x).lower() if c.isalnum())
        alvos = [norm(a) for a in nomes]
        for k in streams:
            if norm(k) in alvos:
                return k
        for k in streams:
            if any(a and a in norm(k) for a in alvos):
                return k
        return None
    return act, mod, streams, _achar, None


MODALIDADES_W = ('Bike', 'Row', 'Ski', 'Run')


def api_historico_preencher():
    """Grava no historico do W' as sessoes do ultimo ano que faltam (ou que
    mudaram), `n` de cada vez. O cliente repete ate' faltam = 0."""
    import wprime_auto
    n = max(1, min(10, int(request.args.get('n', 3))))
    dias = max(7, min(730, int(request.args.get('dias', 365))))
    return jsonify(wprime_auto.preencher(n=n, dias=dias))


def api_historico_diagnostico():
    """Debug do historico do W': o que esta' gravado, o que falta, o que
    parece errado."""
    import wprime_auto
    dias = max(7, min(730, int(request.args.get('dias', 365))))
    return jsonify(wprime_auto.diagnostico(dias=dias))


def api_historico_reconciliar():
    """Procura sessoes apagadas ou substituidas na Intervals.icu."""
    import wprime_auto
    dias = max(7, min(730, int(request.args.get('dias', 365))))
    return jsonify(wprime_auto.reconciliar(dias=dias))


def api_reservas(activity_id):
    """W' e M' balance de uma actividade.

    O W' precisa so' de potencia, CP e W' -- funciona em QUALQUER sessao.
    O M' precisa de SmO2 e so' existe onde houve Moxy.

    O CP e o W' vem do perfil metabolico da modalidade, e ficam em cache
    por modalidade: sao os mesmos para todas as actividades dessa
    modalidade, e ir busca-los a cada actividade aberta tornava a
    navegacao lenta sem necessidade.
    """
    import os as _o
    import sys as _s
    _s.path.insert(0, _o.path.join(
        _o.path.dirname(_o.path.abspath(__file__)), '..', 'utils'))
    _s.path.insert(0, _o.path.join(
        _o.path.dirname(_o.path.abspath(__file__)), 'utils'))
    try:
        import balance as _bal
    except ImportError:
        return jsonify({'status': 'erro',
                        'mensagem': 'utils/balance.py não encontrado'}), 200

    act, mod, streams, _achar, err = _atividade_e_streams(activity_id)
    if err:
        return jsonify({'status': 'erro', 'mensagem': err}), 200

    kw = _achar(['watts', 'power'])
    ks = _achar(['smo2'])
    n = len(streams.get(kw) or streams.get(ks) or [])
    tempo = streams.get('time') or list(range(n))

    cp, wp, cp_info = _cp_da_sessao(mod, act.get('start_date_local'), activity_id)
    reservas = {}

    if kw and cp and wp:
        streams, cong = _corrigir_congelado(streams, kw, _achar, mod)
        reservas['wprime'] = _bal.wprime_balance(tempo, streams[kw], cp, wp)
        if cong:
            reservas['wprime']['congelado'] = cong
        if reservas['wprime'].get('ok'):
            # a mesma sessao com o CP/W' do Intervals.icu: mostra quanto a
            # leitura depende da fonte destes dois numeros
            reservas['wprime']['fontes'] = _bal.comparar_fontes(
                tempo, streams[kw], [
                    ('Modelo CP do dashboard (tab CP-Model, à data da sessão)', cp, wp),
                    ('Intervals.icu: eFTP e W′ das definições',
                     act.get('icu_ftp'), act.get('icu_w_prime')),
                    ('Intervals.icu: modelo de potência da atividade',
                     act.get('icu_pm_cp'), act.get('icu_pm_w_prime'))])
            reservas['wprime']['classe'] = _classe_da_sessao(
                activity_id, act, mod, streams, kw, _achar(['heartrate']),
                reservas['wprime'], cp, wp, cp_info=cp_info,
                cadencia=streams.get(_achar(['cadence'])) if _achar(['cadence']) else None,
                congelado=cong)
    elif kw:
        reservas['wprime'] = {
            'ok': False,
            'motivo': (f'sem CP e W′ para {mod} — corre e grava na tab '
                       'CP-Model')}
    else:
        reservas['wprime'] = {'ok': False, 'motivo': 'sessão sem potência'}

    if ks:
        # o CER vem da analise Moxy gravada para esta modalidade. Estava a
        # ser recusado sempre sem sequer procurar.
        cer, mp, origem = _cer_da_modalidade(mod)
        if cer and mp:
            reservas['mprime'] = _bal.mprime_balance(
                tempo, streams[ks], cer, mp)
            if reservas['mprime'].get('ok'):
                reservas['mprime']['origem_do_cer'] = origem
        else:
            reservas['mprime'] = {
                'ok': False,
                'motivo': ('sem CER gravado para ' + str(mod) + '. O CER '
                           'precisa de ensaios de durações DIFERENTES até à '
                           'exaustão — com blocos todos iguais é impossível '
                           'por construção, não por falta de código'),
                'onde_gravar': 'tab Moxy → Gravar análise'}
    else:
        reservas['mprime'] = {'ok': False,
                              'motivo': 'sessão sem SmO2 — não há Moxy'}

    return jsonify({'status': 'ok', 'modalidade': mod,
                    'cp': cp, 'w_prime': wp,
                    'origem_do_cp': cp_info.get('origem'),
                    'cp_info': cp_info,
                    'reservas': reservas,
                    'nota': ("o W′ funciona em qualquer sessão com potência; "
                             "o M′ só onde houve Moxy E o CER for válido")})


# CP e W' por modalidade. Sao os mesmos para todas as actividades da
# modalidade -- ir busca-los a cada actividade aberta tornava a navegacao
# lenta. A cache dura poucos minutos: o atleta escolhe e grava o modelo na
# tab CP-Model, e essa escolha tem de chegar aqui sem reiniciar o servidor.
_CACHE_CP = {}
_CACHE_CP_VALIDADE_S = 300
_CACHE_CER = {}


def _historico_aquecimento(mod, activity_id, data):
    """{watts_alvo: [FC media do degrau, ...]} das sessoes anteriores."""
    try:
        import aquecimento_db as aq_db
        hist = {}
        for b in aq_db.listar_blocos(mod) or []:
            b = dict(b)
            if b.get('activity_id') == activity_id:
                continue
            if data and str(b.get('data') or '') >= str(data)[:10]:
                continue
            if b.get('hr_avg'):
                hist.setdefault(b.get('watts_alvo'), []).append(b['hr_avg'])
        return hist
    except Exception:
        return {}


def _classe_gravada(activity_id):
    """Classe que o atleta escolheu para esta atividade, ou None."""
    try:
        import drive_db_perfil as ddp
        cn = ddp.get_conn()
        _tabela_classe(cn)
        r = cn.execute('SELECT classe, data_registo FROM classe_treino '
                       'WHERE activity_id = ?', (str(activity_id),)).fetchone()
        cn.close()
        return {'classe': r[0], 'data_registo': r[1]} if r else None
    except Exception:
        return None


def _tabela_classe(cn):
    cn.execute("""CREATE TABLE IF NOT EXISTS classe_treino (
        activity_id   TEXT PRIMARY KEY,
        modalidade    TEXT,
        data          TEXT,
        classe        TEXT NOT NULL,
        classe_auto   TEXT,
        data_registo  TEXT)""")
    # nomes antigos -> novos ('À volta do CP' -> 'Limiar alto',
    # 'Sprints / anaeróbio' -> 'SIT', 'VO2max intermitente' -> 'Intermitente')
    for velho, novo in (('À volta do CP', 'Limiar alto'),
                        ('Sprints / anaeróbio', 'SIT'),
                        ('VO2max intermitente', 'Intermitente')):
        for col in ('classe', 'classe_auto'):
            cn.execute(f'UPDATE classe_treino SET {col} = ? WHERE {col} = ?',
                       (novo, velho))


def _classe_da_sessao(activity_id, act, mod, streams, kw, kh, wres, cp, wp,
                      upload=True, cp_info=None, cadencia=None, congelado=None):
    """Tipo de treino pelo W', sem o aquecimento padrao, com o RPE."""
    try:
        import classe_treino as _ct
        raw, _e = icu_get(f"/activity/{activity_id}/intervals")
        ivs = (raw or {}).get('icu_intervals', []) if isinstance(raw, dict) else (raw or [])
        data = act.get('start_date_local')
        res = _ct.analisar(
            streams.get(kw) or [], streams.get(kh) or [] if kh else [], ivs,
            wres.get('serie') or [], cp, wp, mod,
            fc_max=act.get('athlete_max_hr'),
            rpe=act.get('icu_rpe') or act.get('perceived_exertion'),
            sensacao=act.get('feel'),
            kj_acima_cp=wres.get('kj_acima_cp'),
            zero_acima_cp_s=wres.get('zero_acima_cp_s') or 0,
            historico_aquecimento=_historico_aquecimento(mod, activity_id, data),
            cadencia=cadencia, congelado=congelado)
        res['gravada'] = _classe_gravada(activity_id)
        # escolheste outro tipo: o RPE passa a ser lido contra esse tipo
        esc = (res.get('gravada') or {}).get('classe')
        if res.get('ok') and esc and esc != res.get('classe'):
            _ct.rpe_para_classe(res, esc, act.get('athlete_max_hr'))
        res['classes'] = list(_ct.CLASSES)
        res['modalidade'] = mod
        res['data'] = data
        if res.get('ok'):
            res['recorde'] = _recorde_da_sessao(mod, data, activity_id, cp_info,
                                                watts=streams.get(kw) or [])
            res['historico'] = _gravar_historico(activity_id, act, mod, data, cp, wp,
                                                 res, upload=upload, cp_info=cp_info)
        return res
    except Exception as e:
        return {'ok': False, 'motivo': f'{type(e).__name__}: {e}'}


def _gravar_historico(activity_id, act, mod, data, cp, wp, res, upload=True,
                      cp_info=None):
    """Grava a sessao no historico do W' e devolve o resumo das anteriores.

    Sem classe escolhida = a automatica estava certa. So' envia a base de
    dados para o Drive quando alguma coisa mudou.
    """
    try:
        import historico_treino as _ht
        import drive_db_perfil as ddp
        info = cp_info or _CACHE_CP.get(mod + '__info') or {}
        esc = (res.get('gravada') or {}).get('classe')
        sessao, reps = _ht.linha_sessao(
            activity_id, data, mod, cp, wp, info.get('modelo'), res,
            fc_max_atleta=act.get('athlete_max_hr'), classe_escolhida=esc,
            fonte=_fonte_db(activity_id), cp_origem=info.get('origem'))
        cn = ddp.get_conn()
        mudou = _ht.gravar(cn, sessao, reps)
        resumo = _ht.resumo(cn, mod, esc or res.get('classe'), data or '', sessao)
        cn.close()
        if mudou and upload:
            ddp.upload()
        resumo['gravado'] = True
        return resumo
    except Exception as e:
        return {'gravado': False, 'motivo': f'{type(e).__name__}: {e}', 'linhas': []}


def api_classe_gravar(activity_id):
    """POST {classe, classe_auto}: grava a classe escolhida pelo atleta.
    classe vazia apaga a escolha e volta a' automatica."""
    from datetime import datetime as _dt
    try:
        import classe_treino as _ct
    except ImportError:
        import os as _o, sys as _s
        _s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), '..', 'utils'))
        import classe_treino as _ct
    corpo = request.get_json(force=True, silent=True) or {}
    classe = (corpo.get('classe') or '').strip()
    if classe and classe not in _ct.CLASSES:
        return jsonify({'status': 'erro', 'mensagem': 'classe desconhecida'}), 400
    try:
        import drive_db_perfil as ddp
        cn = ddp.get_conn()
        _tabela_classe(cn)
        if classe:
            cn.execute("""INSERT INTO classe_treino
                (activity_id, modalidade, data, classe, classe_auto, data_registo)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(activity_id) DO UPDATE SET classe = excluded.classe,
                  classe_auto = excluded.classe_auto,
                  data_registo = excluded.data_registo""",
                (str(activity_id), corpo.get('modalidade'), corpo.get('data'),
                 classe, corpo.get('classe_auto'),
                 _dt.now().isoformat(timespec='seconds')))
        else:
            cn.execute('DELETE FROM classe_treino WHERE activity_id = ?',
                       (str(activity_id),))
        cn.commit()
        try:
            import historico_treino as _ht
            _ht.marcar_escolha(cn, activity_id, classe or None,
                               corpo.get('veredito'))
        except Exception:
            pass
        cn.close()
        ok_up, det = ddp.upload()
        return jsonify({'status': 'ok' if ok_up else 'gravado_sem_upload',
                        'classe': classe or None,
                        'upload_detalhe': None if ok_up else det})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': f'{type(e).__name__}: {e}'}), 500


def _cer_da_modalidade(mod):
    """CER e M' da ultima analise Moxy gravada para esta modalidade."""
    if mod in _CACHE_CER:
        return _CACHE_CER[mod]
    cer = mp = origem = None
    try:
        import json as _j
        import drive_db_perfil as ddp
        cn = ddp.get_conn()
        r = cn.execute(
            """SELECT data, json_completo FROM moxy_analises
                 WHERE modalidade = ? ORDER BY data DESC LIMIT 5""",
            (mod,)).fetchall()
        cn.close()
        for data, js in (r or []):
            try:
                d = _j.loads(js) if js else {}
            except Exception:
                continue
            ce = ((d.get('limiares') or {}).get('cer')) or {}
            if ce.get('ok') and ce.get('valido'):
                cer = ce.get('cer_pct_por_s')
                mp = abs(ce.get('m_linha') or 0) or None
                origem = f'análise Moxy de {data}'
                break
    except Exception as e:
        origem = f'{type(e).__name__}: {e}'
    _CACHE_CER[mod] = (cer, mp, origem)
    return cer, mp, origem


def _cp_wp_da_modalidade(mod):
    """CP e W' da modalidade, do endpoint /api/cp/actual.

    Estava a ler 'cp_w' e 'w_prime_j' do perfil metabolico, chaves que nao
    existem la' -- por isso vinha sempre null. O CP vive no modelo CP, com
    as chaves 'cp_w' e 'wp_j', e o endpoint /api/cp/actual devolve o
    instantaneo gravado ou calcula na hora.
    """
    import time as _t
    em_cache = _CACHE_CP.get(mod)
    if em_cache and _t.time() - _CACHE_CP.get(mod + '__t', 0) < _CACHE_CP_VALIDADE_S:
        return em_cache
    cp = wp = None
    origem = None
    info = {}
    try:
        import api_cp as _acp
        fn = getattr(_acp, 'cp_actual_dados', None)
        if fn:
            d = fn(mod) or {}
        else:
            # sem funcao exposta: ir pela rota interna
            from flask import current_app
            with current_app.test_request_context(f'/api/cp/actual/{mod}'):
                r = current_app.view_functions['api_cp_actual'](mod)
            d = r.get_json() if hasattr(r, 'get_json') else (
                r[0].get_json() if isinstance(r, tuple) else {})
        if (d or {}).get('status') == 'ok':
            cp, wp = d.get('cp_w'), d.get('wp_j')
            origem = d.get('origem')
            # o que a aba W' mostra sobre o modelo: qual, quao bem ajusta e
            # se foi o atleta que o gravou na tab CP-Model
            info = {k: d.get(k) for k in ('modelo', 'see_pct', 'n_pts',
                                          'season', 'data_referencia')}
            info['gravado'] = origem == 'instantaneo gravado'
    except Exception as e:
        origem = f'{type(e).__name__}: {e}'
    info['origem'] = origem
    _CACHE_CP[mod] = (cp, wp)
    _CACHE_CP[mod + '__origem'] = origem
    _CACHE_CP[mod + '__info'] = info
    _CACHE_CP[mod + '__t'] = _t.time()
    return cp, wp


PROVISORIO = 'provisório'


def _cp_gravado(activity_id):
    """O CP e o W' com que a sessao foi gravada a primeira vez (ou None).

    Uma sessao antiga mede-se com o atleta que eras nesse dia: se depois o CP
    subir, o treino que foi forte continua forte no historico.
    """
    if not activity_id:
        return None
    try:
        import drive_db_perfil as ddp
        import historico_treino as _ht
        cn = ddp.get_conn()
        _ht.criar_tabelas(cn)
        r = cn.execute(
            "SELECT cp, wp, cp_modelo, cp_origem, atualizado FROM wprime_sessao "
            "WHERE activity_id = ? AND COALESCE(estado, 'ok') = 'ok' "
            "AND cp IS NOT NULL AND wp IS NOT NULL AND COALESCE(versao, 0) >= ?",
            (str(activity_id), _ht.CP_FIXO_DESDE)).fetchone()
        cn.close()
    except Exception:
        return None
    if not r or PROVISORIO in str(r[3] or ''):
        return None
    return r


def _tem_curva(activity_id):
    try:
        import db as _db
        if not _db.ENABLED:
            return True
        return bool(_db._exec("SELECT 1 FROM power_curves WHERE activity_id = ?",
                              (str(activity_id),), fetch='one'))
    except Exception:
        return True       # sem base local nao ha' como saber: nao bloqueia


def _cp_da_sessao(mod, data, activity_id=None):
    """CP e W' que valiam na data da sessao: (cp, wp, info).

    1. Se a sessao ja' foi gravada com o CP da sua data, usa esse (fixo).
    2. Senao, o CP a' data: so' os esforcos ate' esse dia (incluindo os da
       propria sessao, se ja' estiverem sincronizados) e a season dessa data.
    """
    g = _cp_gravado(activity_id)
    if g:
        info = {'modelo': g[2], 'origem': g[3], 'data': str(data or '')[:10],
                'a_data': True, 'fixo': True, 'gravado_em': str(g[4] or '')[:10]}
        return g[0], g[1], info
    try:
        import api_cp as _acp
        d = _acp.cp_na_data(mod, data)
        if d.get('status') == 'ok' and d.get('cp_w') and d.get('wp_j'):
            info = {k: d.get(k) for k in ('modelo', 'see_pct', 'n_pts', 'season',
                                          'data_referencia', 'origem', 'data')}
            info['gravado'] = d.get('origem') == 'instantaneo gravado'
            info['a_data'] = True
            if activity_id and not _tem_curva(activity_id):
                # a curva desta sessao ainda nao chegou: se ela bateu um
                # recorde, o CP desta data ainda nao o sabe. Nao fica fixo.
                info['origem'] = f"{info.get('origem')} ({PROVISORIO}: falta sincronizar esta sessão)"
                info['provisorio'] = True
            return d['cp_w'], d['wp_j'], info
    except Exception:
        pass
    cp, wp = _cp_wp_da_modalidade(mod)
    return cp, wp, dict(_CACHE_CP.get(mod + '__info') or {})


def _recorde_da_sessao(mod, data, activity_id, cp_info=None, watts=None):
    """O que o cartao de recorde precisa: os esforcos acima do modelo da
    vespera, se a sessao esta' excluida do CP e se o CP desta data ja' foi
    gravado na tab CP-Model."""
    try:
        import api_cp as _acp
        excl = str(activity_id) in _acp.excluidos(mod)
        d = _acp.cp_na_data(mod, data)
        gravado = (d.get('origem') == 'instantaneo gravado'
                   and str(d.get('data_referencia') or '')[:10] == str(data or '')[:10])
    except Exception:
        excl, gravado = False, False
    out = {'novos': _novos_melhores(mod, data, activity_id), 'excluido': excl,
           'cp_gravado': gravado, 'modalidade': mod, 'data': str(data or '')[:10],
           'provisorio': bool((cp_info or {}).get('provisorio')),
           'margem': _margem_da_sessao(mod, data, activity_id)}
    if watts and not excl:
        out['detetados'] = _detetados_da_sessao(mod, data, activity_id, watts)
    if mod == 'Run':
        try:
            import run_curvas
            out['pace'] = run_curvas.pace_da_sessao(activity_id, data)
        except Exception as e:
            out['pace'] = {'erro': f'{type(e).__name__}: {e}'}
    return out


def _detetados_da_sessao(mod, data, activity_id, watts):
    """Esforcos maximos de 1 a 60 min: a melhor media de cada duracao,
    segundo a segundo, contra a curva de melhores ate' a' vespera (season
    desta data e a anterior) e o modelo da vespera. Mais os pontos desta
    sessao ja' juntados ao CP Model."""
    try:
        import os as _o
        import sys as _s
        _s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), '..', 'utils'))
        import api_cp as _acp
        import potencia_detetada as _pd
        from config import season_de
        from datetime import date as _d, timedelta as _td
        ontem = (_d.fromisoformat(str(data)[:10]) - _td(days=1)).isoformat()
        registos, _l, marcos = _acp._registos(mod, ate=ontem)
        sea = season_de(str(data)[:10], marcos)
        nomes = [n for _i, n in sorted(marcos or [])]
        seas = None
        if sea in nomes:
            i = nomes.index(sea)
            seas = set(nomes[max(0, i - 1):i + 1])
        teto, _g, ign = _acp.teto_pmax(mod)
        curva, _acima = _acp._curva_completa(registos, seas, mod, teto, ign)
        v = _acp.cp_na_data(mod, ontem)
        cp, wp = ((v.get('cp_w'), v.get('wp_j')) if v.get('status') == 'ok'
                  else (None, None))
        faixas = _pd.detetar(_pd.mmp_por_segundo(watts), curva, cp, wp)
        return {'faixas': faixas, 'juntados': _acp.pontos_atividade(mod, activity_id),
                'seasons': sorted(seas) if seas else None}
    except Exception as e:
        return {'faixas': [], 'erro': f'{type(e).__name__}: {e}'}


def _margem_da_sessao(mod, data, activity_id):
    """Esforcos a menos de 5% do valor de uma season anterior que o CP ainda usa."""
    try:
        import api_cp as _acp
        import db as _db
        r = _db._exec("SELECT secs, watts FROM power_curves WHERE activity_id = ?",
                      (str(activity_id),), fetch='one')
        if not r:
            return []
        return _acp.margem_da_sessao(mod, data, r[0], r[1])
    except Exception:
        return []


def api_recorde(activity_id):
    """POST {acao: excluir | incluir | gravar_cp, modalidade, data}."""
    from flask import jsonify, request
    corpo = request.get_json(silent=True) or {}
    acao, mod, data = corpo.get('acao'), corpo.get('modalidade'), corpo.get('data')
    if acao not in ('excluir', 'incluir', 'gravar_cp') or not mod or not data:
        return jsonify({'status': 'erro', 'mensagem': 'pedido incompleto'}), 400
    try:
        import api_cp as _acp
        if acao == 'gravar_cp':
            r = _acp.gravar_cp_da_data(mod, data, nota=f'sessão {activity_id}')
            return jsonify({'status': 'ok' if r.get('status') == 'ok' else 'erro',
                            'cp_w': r.get('cp_w'), 'wp_j': r.get('wp_j'),
                            'modelo': r.get('modelo'), 'mensagem': r.get('mensagem')})
        n = _acp.marcar_excluido(activity_id, mod, data, excluir=(acao == 'excluir'),
                                 motivo=corpo.get('motivo'))
        try:
            import wprime_auto
            wprime_auto.acordar()
        except Exception:
            pass
        return jsonify({'status': 'ok', 'sessoes_a_regravar': n})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': f'{type(e).__name__}: {e}'}), 500


def _novos_melhores(mod, data, activity_id):
    """Esforcos desta sessao acima do que o modelo da vespera previa."""
    try:
        import api_cp as _acp
        import db as _db
        from datetime import date as _d, timedelta as _td
        r = _db._exec("SELECT secs, watts FROM power_curves WHERE activity_id = ?",
                      (str(activity_id),), fetch='one')
        if not r:
            return []
        ontem = (_d.fromisoformat(str(data)[:10]) - _td(days=1)).isoformat()
        v = _acp.cp_na_data(mod, ontem)
        if v.get('status') != 'ok':
            return []
        return _acp.melhores_da_sessao(mod, data, r[0], r[1], v['cp_w'], v['wp_j'])
    except Exception:
        return []


def _corrigir_congelado(streams, kw, achar, mod):
    """Os trechos em que o monitor Concept2 congelou a potencia passam a
    0 W. Devolve (streams com a potencia corrigida, {trechos, segundos})."""
    try:
        import classe_treino as _ct
        kc = achar(['cadence']) if achar else None
        w, cong = _ct.corrigir_congelado(streams.get(kw) or [],
                                         streams.get(kc) if kc else None, mod)
        if cong:
            streams = dict(streams)
            streams[kw] = w
        return streams, cong
    except Exception:
        return streams, None


def _fonte_db(activity_id):
    """Impressao digital da atividade tal como esta' na base local (a mesma
    que a gravacao automatica compara)."""
    try:
        import json as _j
        import historico_treino as _ht
        r = db._exec('SELECT raw FROM activities WHERE id = ?', (str(activity_id),),
                     fetch='one')
        if r and r[0]:
            raw = r[0] if isinstance(r[0], dict) else _j.loads(r[0])
            return _ht.fonte_da_atividade(raw)
    except Exception:
        pass
    return None


BODY = r"""<a href="/">&larr; Voltar &agrave; lista</a>
<h1 id="title">A carregar...</h1>
<div class="sub" id="subtitle"></div>
<div class="cards prim" id="cards"></div>
<details class="expl mais"><summary>Mais m&eacute;tricas da sess&atilde;o</summary><div class="expl-corpo"><div class="cards sec" id="cards2"></div></div></details>
<div class="nav subnav" role="tablist" aria-label="Partes da atividade">
<a href="#sessao" role="tab" id="tabSessao" class="on" aria-selected="true" aria-controls="painelSessao">Sess&atilde;o</a>
<a href="#w" role="tab" id="tabW" aria-selected="false" aria-controls="painelW">Reserva W&prime;</a>
</div>
<div id="painelSessao" role="tabpanel" aria-labelledby="tabSessao">

<style>
.chip{display:inline-block;padding:1px 8px;border-radius:10px;font-size:11px;font-weight:600;
 border:1px solid currentColor;line-height:16px;white-space:nowrap}
.chip.AER{color:#4A9FD8;background:#4A9FD814}.chip.TRN{color:#E3C441;background:#E3C44114}
.chip.ANA{color:#E0524C;background:#E0524C14}
.dfa-cards .card .value small{font-size:12px;color:#8b949e;font-weight:400;margin-left:4px}
.dfa-cards .card .sub2{font-size:11px;color:#8b949e;margin-top:4px}
table.lim{width:100%;border-collapse:collapse;font-size:13px}
table.lim th{font-size:10px;text-transform:uppercase;letter-spacing:.5px;color:#8b949e;
 text-align:right;font-weight:500;padding:4px 8px;border-bottom:1px solid #30363d}
table.lim th:first-child,table.lim td:first-child{text-align:left}
table.lim td{padding:6px 8px;border-bottom:1px solid #21262d;text-align:right;
 font-variant-numeric:tabular-nums}
table.lim tr.fraco td{color:#8b949e}
.nc{text-transform:none}
table.dfa-iv th{text-transform:none;letter-spacing:0}
.zrow{display:grid;grid-template-columns:minmax(0,9.5em) minmax(0,10.5em) minmax(0,1fr) minmax(0,6.5em);gap:10px;align-items:center;padding:5px 0;font-size:13px}
.zrow .zl{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.zrow .zl i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:7px;vertical-align:-1px}
.zrow .zr{color:#8b949e;font-variant-numeric:tabular-nums;white-space:nowrap}
.zrow .zt{height:14px;background:#21262d;border-radius:3px;overflow:hidden}.zrow .zt b{display:block;height:100%}
.zrow .zv{text-align:right;font-variant-numeric:tabular-nums;color:#c9d1d9;white-space:nowrap}
.zhead{display:grid;grid-template-columns:minmax(0,9.5em) minmax(0,10.5em) minmax(0,1fr) minmax(0,6.5em);gap:10px;font-size:11px;color:#8b949e;padding-bottom:4px;border-bottom:1px solid #21262d;margin-bottom:2px}
.zhead span:last-child{text-align:right}
.znota{font-size:13px;color:#8b949e;margin:10px 0 16px}.znota b{color:#E3C441;font-weight:600}
.wk{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr));gap:10px;margin:6px 0 10px}
.wk .card .value{color:#e6edf3}.wk .card.w .value{color:#E3B341}.wk .card small{display:block;color:#8b949e;font-size:12px;margin-top:2px}
.wleg{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:12px;color:#c9d1d9;margin:8px 4px 0}
.wleg i{display:inline-block;width:12px;height:9px;border-radius:2px;margin-right:5px}
.wtab td,.wtab th{white-space:nowrap}
.pc{color:#E3B341;font-size:.92em;white-space:nowrap}
.wrec .mg{color:#8b949e;font-size:13px;margin:2px 0 8px}
.wrec{border:1px solid #2ea04366;border-radius:10px;padding:12px 16px;margin:0 0 14px;background:#0f1a13}
.wrec.fora{border-color:#F0883E66;background:#1a140f}
.wrec h3{margin:0 0 6px;font-size:15px;color:#e6edf3}
.wrec ul{margin:4px 0 10px;padding-left:18px;font-size:14px;color:#c9d1d9}
.wrec p{margin:4px 0 10px;font-size:13.5px;color:#9aa4b2}
.wrec .bts{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.wrec button{background:#21262d;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:6px 12px;font-size:13.5px;cursor:pointer}
.wrec button:hover{border-color:#8b949e}
.wrec .est{font-size:13px;color:#9aa4b2}
.wcls{border:1px solid #30363d;border-radius:10px;padding:14px 16px;margin:0 0 16px;background:#11161d}
.wcls-lab{font-size:12px;color:#8b949e;text-transform:uppercase;letter-spacing:.04em}.wcls-lab .sub{text-transform:none;letter-spacing:0}
.wcls-nome{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:baseline;margin-top:2px}
#wcNome{font-size:24px;font-weight:650;color:#E3B341}
.wtag{font-size:12px;color:#8b949e;border:1px solid #30363d;border-radius:999px;padding:1px 9px}.wtag.tua{color:#5DADE2;border-color:#2b4a63}
.wporque,.wsinais{list-style:none;margin:10px 0;padding:0;display:grid;gap:5px;font-size:14px;color:#c9d1d9}
.wporque li,.wsinais li{padding-left:16px;position:relative}
.wporque li:before,.wsinais li:before{content:"";position:absolute;left:1px;top:.55em;width:7px;height:7px;border-radius:2px;background:#E3B341}
.wsinais li.ok:before{background:#3fb950}.wsinais li.atencao:before{background:#F0883E}.wsinais li.info:before{background:#5DADE2}
.wcls-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:10px 24px;border-top:1px solid #30363d;padding-top:10px}
.wcls-grid h3{margin:0 0 6px;font-size:14px}.wcls-grid p{font-size:14px;color:#c9d1d9}
.wcls-grid p.abaixo,.wcls-grid p.acima{color:#F0B37E}
.wcls-duo{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:12px 28px}
.wcls-obj{border-left:1px solid #30363d;padding-left:20px}@media (max-width:720px){.wcls-obj{border-left:0;padding-left:0;border-top:1px solid #30363d;padding-top:10px}}
.wcls-obj .wcls-esc{border-top:0;padding-top:0;margin-top:6px}
.wassin{margin:8px 0 0;font-size:13px;color:#8b949e}.wassin b{color:#c9d1d9;font-weight:600}
.wver{display:inline-block;margin:10px 0 6px;font-size:14px;font-weight:600;border-radius:6px;padding:3px 10px;border:1px solid #30363d}
.wver.bate{color:#3fb950;border-color:#23432c}.wver.acima{color:#F0883E;border-color:#5a3a1f}.wver.abaixo{color:#5DADE2;border-color:#2b4a63}.wver.diferente{color:#E3B341;border-color:#5a4b1f}
.wint{width:100%;border-collapse:collapse;font-size:13px}.wint td{padding:3px 6px 3px 0;border-top:1px solid #21262d;color:#c9d1d9}.wint td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.wint td.e{white-space:nowrap}.wint .ok{color:#3fb950}.wint .acima{color:#F0883E}.wint .abaixo{color:#5DADE2}.wint .diferente{color:#E3B341}
.wjan{display:grid;gap:6px}.wjan div{display:grid;grid-template-columns:44px 1fr 40px;gap:8px;align-items:center;font-size:13px;color:#8b949e}
.wjan i{display:block;height:10px;border-radius:3px;background:#F0883E}.wjan span.b{background:#21262d;border-radius:3px;display:block}.wjan em{font-style:normal;color:#c9d1d9;text-align:right;font-variant-numeric:tabular-nums}
.wcls-hist{border-top:1px solid #30363d;padding-top:10px;margin-top:10px}.wcls-hist h3{margin:0 0 6px;font-size:14px}
.wcls-esc{display:flex;flex-wrap:wrap;gap:8px 10px;align-items:center;border-top:1px solid #30363d;padding-top:12px;margin-top:10px}
.wcls-esc label{font-size:14px;color:#8b949e}
.wcls-esc select,.wcls-esc button{font:inherit;font-size:16px;min-height:40px;border-radius:6px;border:1px solid #30363d;background:#161b22;color:#e6edf3;padding:0 10px;max-width:100%}
.wcls-esc button{cursor:pointer}
.wfonte{font-size:13px;color:#c9d1d9;margin:0 0 12px}.wfonte b{color:#e6edf3}.wfonte .nao{color:#F0883E}
.wgraf{position:relative}.wtip{position:absolute;top:6px;pointer-events:none;background:#0d1117;border:1px solid #30363d;border-radius:6px;padding:6px 9px;font-size:12px;color:#c9d1d9;white-space:nowrap;display:none;font-variant-numeric:tabular-nums}
.wtip b{color:#e6edf3}
.subnav{display:flex;gap:4px;margin:18px 0 4px;border-bottom:1px solid #30363d;overflow-x:auto}
.subnav a{flex:none;min-height:40px;display:flex;align-items:center}
#painelW #wSection h2{margin-top:14px}
.wbar{display:inline-block;height:8px;border-radius:2px;background:#E3B341;vertical-align:0;margin-right:6px}
.wsrc{display:grid;gap:10px;margin:8px 0}
.wsrc .t{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;font-size:13px}
.wsrc .tr{height:10px;background:#21262d;border-radius:3px;overflow:hidden;margin-top:3px}.wsrc .tr i{display:block;height:100%}
.wbox{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px;margin:12px 0}
.wbox>div{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:12px 14px;font-size:13px;color:#c9d1d9}
.wbox h3{margin:0 0 8px;color:#c9d1d9;font-size:13px;text-transform:none;letter-spacing:0}
.wesc{position:relative;display:grid;grid-template-columns:15fr 10fr 15fr;border-radius:4px;overflow:hidden;font-size:12px;margin:6px 0 10px}
.wesc div{padding:5px 6px;color:#0e1117;font-weight:600;white-space:nowrap}
.wesc .mk{position:absolute;top:0;bottom:0;width:3px;background:#e6edf3}
.waviso{border-left:3px solid #F0883E;padding:8px 12px;background:#1d1a15;border-radius:0 6px 6px 0;margin:10px 0;font-size:13px;color:#e6d8c3}
.wok{border-left:3px solid #4A9FD8;padding:8px 12px;background:#141b24;border-radius:0 6px 6px 0;margin:10px 0;font-size:13px;color:#c9d6e3}
.wcalc{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,130px),1fr));gap:10px;margin:8px 0}
.wcalc label{display:grid;gap:4px;font-size:12px;color:#8b949e;min-width:0}
.wcalc input{width:100%;min-width:0;box-sizing:border-box;min-height:40px;font-size:16px}
.wres{font-size:24px;font-weight:600;color:#E3B341;font-variant-numeric:tabular-nums;margin:6px 0 2px}
.zdot{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:6px;vertical-align:0}
@media(max-width:600px){.zrow,.zhead{grid-template-columns:minmax(0,6.2em) minmax(0,8.6em) minmax(0,1fr) minmax(0,5.6em);gap:6px;font-size:12px}}
.card .label .q{display:inline-block;width:13px;height:13px;border:1px solid #484f58;border-radius:50%;font-size:9px;line-height:11px;text-align:center;color:#8b949e;margin-left:3px;vertical-align:1px}
.cards.prim .card .value,.dfa-cards .card .value{color:#e6edf3}
.cards.prim .card .label,.dfa-cards .card .label{font-size:11px}
.tag{display:inline-block;margin-left:6px;padding:0 6px;border-radius:4px;font-size:11px;line-height:16px;border:1px solid currentColor;white-space:nowrap}
.tag.rec{color:#5DADE2}.tag.aviso{color:#8b949e;border-style:dashed}
table.lim tr.rec td{font-weight:600}table.lim tr.incoer td{color:#8b949e}table.lim tr.incoer td:nth-child(2),table.lim tr.incoer td:nth-child(3){text-decoration:line-through}
.cards.prim .card .value{font-size:26px}
.cards.sec{margin:0}.cards.sec .card .value{font-size:16px;color:#c9d1d9}
details.mais{margin:-8px 0 20px}
.erro-box{color:#F0883E;font-size:13px}.erro-box button{margin-left:8px;background:#161b22;border:1px solid #30363d;color:#c9d1d9;border-radius:6px;padding:4px 10px;cursor:pointer}
.seg{display:inline-flex;border:1px solid #30363d;border-radius:6px;overflow:hidden;margin-left:auto}
.seg button{background:#161b22;color:#8b949e;border:0;padding:3px 10px;font-size:11px;cursor:pointer}
.seg button.on{background:#1c2331;color:#5DADE2}
</style>
<div id="dfaSection" style="display:none">
<h2>DFA <span class="nc">&alpha;1</span> desta sess&atilde;o</h2>
<p class="sub" style="margin:-6px 0 12px">Stream do alphaHRV. Regimes: aer&oacute;bio (AER) &alpha;1 &ge; 0.75 &middot;
  transi&ccedil;&atilde;o (TRN) 0.50&ndash;0.75 &middot; anaer&oacute;bio (ANA) &lt; 0.50.
  Tudo nesta sec&ccedil;&atilde;o &eacute; calculado s&oacute; com os dados desta sess&atilde;o.</p>
<div class="cards dfa-cards" id="dfaCards"></div>
<div class="grid2">
  <div class="chartbox">
    <div class="legend"><span>Tempo em cada regime (s&oacute; segundos v&aacute;lidos)</span></div>
    <div id="dfaZonas"></div>
    <div class="legend" style="margin-top:14px"><span>Limiares estimados nesta sess&atilde;o</span></div>
    <table class="lim" id="dfaLim"><tr><td class="sub">a calcular&hellip;</td></tr></table>
    <p class="sub" id="dfaLimNota" style="margin:8px 0 0"></p>
  </div>
  <div class="chartbox">
    <div class="legend" id="a1xLegend"></div>
    <canvas id="a1x" height="300"></canvas>
  </div>
</div>
<div id="dfaZonasSessao"></div>
<div class="chartbox">
  <div class="legend" id="dfaLegend"></div>
  <canvas id="dfaChart" height="240"></canvas>
</div>
<div class="chartbox" id="rra1Box">
  <div class="legend" id="rra1Legend"></div>
  <canvas id="rra1" height="240"></canvas>
</div>
<h3 style="margin-top:18px"><span class="nc">&alpha;1</span> por intervalo</h3>
<div class="wrap"><table class="dfa-iv">
  <thead><tr><th>#</th><th>Tipo</th><th>In&iacute;cio</th><th>Dura&ccedil;&atilde;o</th><th>W m&eacute;d</th>
  <th>FC m&eacute;d</th><th>&alpha;1 fim (60 s)</th><th>&alpha;1 m&eacute;dio (&ge;120 s)</th>
  <th>% v&aacute;lido</th><th>Artefactos %</th><th>Resp. (rpm)</th></tr></thead>
  <tbody id="dfaIvBody"></tbody></table></div>
<p class="sub" id="dfaIvNota"></p>
</div>

<h2>S&eacute;ries temporais</h2>
<div class="toggles" id="toggles"></div>
<div class="controls" style="margin:4px 0;display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
  <span class="sub">Suaviza&ccedil;&atilde;o:</span>
  <input type="range" id="rollSlider" min="0" max="4" step="1" value="0"
         style="width:160px" oninput="setRoll()">
  <span id="rollTxt" class="sub">sem suaviza&ccedil;&atilde;o</span>
  <span class="sub">W&prime; e M&prime; n&atilde;o s&atilde;o suavizados: j&aacute; s&atilde;o um integral.</span>
</div>
<div class="chartbox">
  <div class="legend" id="legend"></div>
  <canvas id="chart" height="360"></canvas>
</div>

<div id="nirsSection" style="display:none">
<h2>NIRS &middot; SmO<sub>2</sub> / THb</h2>
<div class="toggles" id="nirsToggles"></div>
<div class="controls" style="margin:4px 0;display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
  <span class="sub">Suaviza&ccedil;&atilde;o NIRS:</span>
  <input type="range" id="rollNirs" min="0" max="4" step="1" value="0"
         style="width:160px" oninput="setRollNirs()">
  <span id="rollNirsTxt" class="sub">sem suaviza&ccedil;&atilde;o</span>
</div>
<div id="nirsAviso"></div>
<div class="chartbox">
  <div class="legend" id="nirsLegend"></div>
  <canvas id="nirs" height="260"></canvas>
</div>
<div class="cards" id="nirsCards"></div>
</div>

<h2>Pot&ecirc;ncia vs FC &middot; desacoplamento</h2>
<div class="chartbox">
  <div class="legend" id="pvhLegend"></div>
  <canvas id="pvh" height="240"></canvas>
</div>

<h2>Curva de pot&ecirc;ncia</h2>
<div class="chartbox">
  <div class="legend" id="pcLegend"></div>
  <canvas id="pc" height="240"></canvas>
</div>

<h2>Distribui&ccedil;&atilde;o</h2>
<p class="sub" style="margin:-6px 0 10px">Cor de cada barra = zona FTP do Intervals.icu. Linhas verticais = VT1 e VT2 estimados nesta sess&atilde;o (quando existem).</p>
<div class="grid2">
  <div class="chartbox"><div class="legend"><span>Tempo por pot&ecirc;ncia (W)</span></div>
    <canvas id="phist" height="200"></canvas></div>
  <div class="chartbox"><div class="legend"><span>Tempo por FC (bpm)</span></div>
    <canvas id="hhist" height="200"></canvas></div>
</div>

<h2>Tempo em zonas FTP</h2>
<p class="sub" style="margin:-6px 0 10px">Zonas configuradas no Intervals.icu (pot&ecirc;ncia em % do FTP, FC em bpm). As zonas a partir dos limiares desta sess&atilde;o est&atilde;o na sec&ccedil;&atilde;o DFA &alpha;1.</p>
<div id="zones"></div>

<h2>Intervalos
  <span style="font-size:12px;font-weight:normal;margin-left:12px">
    <button id="btnBlocosAuto" onclick="mudarModoBlocos('automatico')"
      style="background:#161b22;border:1px solid #30363d;color:#8b949e;
      padding:4px 10px;border-radius:6px;cursor:pointer;font-size:12px">
      Laps automático</button>
    <button id="btnBlocosSync" onclick="mudarModoBlocos('sincronizado')"
      style="background:#161b22;border:1px solid #30363d;color:#8b949e;
      padding:4px 10px;border-radius:6px;cursor:pointer;font-size:12px;margin-left:6px">
      Sincronizar com Intervals.icu</button>
  </span>
</h2>
<div id="modoBlocosInfo" class="sub" style="margin-bottom:6px"></div>

<!-- Botão de salvar todos os dados da atividade no DB -->
<div style="margin:6px 0 8px;display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
  <button onclick="mxSalvarAtividade()"
    style="padding:6px 16px;background:#1c2331;border:1px solid #3FB950;
    color:#3FB950;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600;">
    Guardar no hist&oacute;rico
  </button>
  <span id="mxSalvarStatus" style="font-size:11px;color:#8b949e;"></span>
</div>

<div class="wrap"><table>
  <thead><tr id="ivHead"></tr></thead><tbody id="ivBody"></tbody></table></div>

<details class="expl bruto" style="margin-top:28px"><summary>Dados brutos do Intervals.icu</summary>
<div class="expl-corpo">
<h3>Campos personalizados do atleta</h3>
<div class="sub" id="cfCount"></div>
<div class="kv" id="customkv"></div>
<h3>Streams dispon&iacute;veis</h3>
<div id="streamPills"></div>
<h3>Campos standard</h3>
<div class="kv" id="rawkv"></div>
<div class="sub" style="margin-top:16px">
  <a href="/api/activity/__AID__/full" target="_blank">JSON completo</a> &middot;
  <a href="/api/activity/__AID__/debug" target="_blank">Debug de todos os endpoints</a>
</div>
</div></details>
</div>
<div id="painelW" role="tabpanel" aria-labelledby="tabW" hidden>
<div id="wSection" style="display:none">
<h2>Reserva anaer&oacute;bia (W&prime;)</h2>
<p class="sub" style="margin:-6px 0 6px">Quanto do W&prime; gastaste acima do CP e quanto recuperaste. Modelo diferencial de Skiba (&tau; = W&prime; &divide; dist&acirc;ncia abaixo do CP).</p>
<p class="wfonte" id="wFonte"></p>
<div class="wrec" id="wRecorde" style="display:none"></div>
<div class="wrec" id="wDetetado" style="display:none"></div>
<div class="wcls" id="wClasse" style="display:none">
 <div class="wcls-duo">
  <div class="wcls-id"><div class="wcls-lab">Identificado pelo W′ <span class="sub">(sem o aquecimento padrão)</span></div>
   <div class="wcls-nome"><span id="wcNome"></span><span class="wtag" id="wcTag"></span></div>
   <p class="sub" id="wcSeg" style="margin:2px 0 0"></p>
   <p class="wassin" id="wcAssin"></p>
   <ul class="wporque" id="wcPorque"></ul></div>
  <div class="wcls-obj"><div class="wcls-lab"><label for="wcSel">O teu objetivo</label></div>
   <div class="wcls-esc"><select id="wcSel"></select><button type="button" id="wcGrav">Gravar</button><span class="sub" id="wcOk" role="status"></span></div>
   <p class="sub" style="margin:4px 0 0">Em branco = o identificado está certo. Escolhe outro se querias fazer outro tipo de treino.</p>
   <div id="wcInt"></div></div>
 </div>
 <div class="wcls-grid">
  <div><h3>O que sentiste vs. o que fizeste</h3><p id="wcRpe" style="margin:0"></p></div>
  <div><h3>Correu tudo bem?</h3><ul class="wsinais" id="wcSinais"></ul></div>
  <div><h3>O W′ está a recuperar?</h3><ul class="wsinais" id="wcRec"></ul></div>
  <div><h3>Quão depressa gastaste o W′</h3><div class="wjan" id="wcJan"></div>
   <p class="sub" style="margin:6px 0 0">O máximo de W′ gasto em cada janela. SIT esvazia-o em segundos; VO2max gasta-o devagar e aguenta.</p></div>
 </div>
 <div class="wcls-hist"><h3>Ao longo do tempo <span class="sub" id="wcHistN"></span></h3>
  <ul class="wsinais" id="wcHist"></ul>
  <div class="wrap" id="wcHistTabW" style="display:none"><table class="wtab"><thead><tr><th>Data</th><th class="num">Blocos</th><th class="num">W′ mín.</th><th class="num">Gasto 30 s</th><th class="num">Recuperou</th><th class="num">FC −60 s</th><th class="num">RPE</th></tr></thead><tbody id="wcHistTab"></tbody></table></div>
  <div class="wcls-esc"><button type="button" id="wcPre">Gravar já as sessões do último ano</button><span class="sub" id="wcPreOk" role="status"></span></div>
 </div>
</div>
<div class="wk" id="wKpis"></div>
<div class="chartbox wgraf"><div class="wtip" id="wTip"></div><svg id="wGraf" height="300" role="img" aria-label="Pot&ecirc;ncia e W&prime; restante ao longo da sess&atilde;o" style="display:block;width:100%"></svg>
<div class="wleg"><span><i style="background:#3b4450"></i>pot&ecirc;ncia</span><span><i style="background:#F0883E"></i>acima do CP</span><span><i style="background:#E3B341"></i>W&prime; restante</span><span><i style="background:rgba(227,179,65,.25)"></i>CP &plusmn; 5 W</span><span><i style="background:#1f2937"></i>repeti&ccedil;&otilde;es</span></div></div>
<p class="sub" id="wSens"></p>
<h3>Repeti&ccedil;&atilde;o a repeti&ccedil;&atilde;o</h3>
<div class="wrap"><table class="wtab"><thead><tr><th>Rep.</th><th class="num">Dura&ccedil;&atilde;o</th><th class="num">Pot&ecirc;ncia</th><th class="num">vs CP</th><th>W&prime; no fim</th><th class="num">Gasto</th><th class="num">Velocidade</th><th class="num">Recupera&ccedil;&atilde;o a seguir</th><th class="num">Recuperou</th><th class="num">FC &minus;60 s</th></tr></thead><tbody id="wReps"></tbody></table></div>
<div class="wok" id="wPrev" style="display:none"></div>
<h3>O CP e o W&prime; est&atilde;o certos?</h3>
<p class="sub" style="margin:0 0 4px">A mesma sess&atilde;o com o CP e o W&prime; de cada fonte.</p>
<div class="wsrc" id="wFontes"></div>
<div class="waviso" id="wAviso" style="display:none"></div>
<div class="wbox">
<div><h3>Tamanho do teu W&prime;</h3><div class="wesc"><div style="background:#4A9FD8">&lt; 15 kJ</div><div style="background:#45B8A0">15&ndash;25</div><div style="background:#E3C441">&ge; 25 kJ</div><span class="mk" id="wMk"></span></div><p id="wCls" style="margin:0 0 6px"></p><p class="sub" style="margin:0">Escala do Alex Welburn: baixo, m&eacute;dio, alto. Os triatletas costumam ficar entre 15 e 19 kJ. O W&prime; acompanha o peso e a massa muscular.</p></div>
<div><h3>Perfil</h3><p id="wPerfil" style="margin:0 0 6px"></p><p class="sub" style="margin:0">Depois de v&aacute;rios esfor&ccedil;os, recuperas mais devagar. O modelo atual ainda n&atilde;o inclui essa fadiga na recupera&ccedil;&atilde;o.</p></div>
<div><h3>Perto do VO2max</h3><p id="wVo2" style="margin:0 0 6px"></p><p class="sub" style="margin:0">Sem analisador de gases, usa-se a FC at&eacute; 10 bpm abaixo da FC m&aacute;xima como sinal de estar perto do VO2max, junto com o RPE.</p></div>
</div>
<h3>Que pot&ecirc;ncia usar no pr&oacute;ximo treino</h3>
<p class="sub" style="margin:0 0 4px">Em vez de uma percentagem fixa do FTP, a pot&ecirc;ncia sai do teu CP e do teu W&prime;. Escolhe o treino e quanto W&prime; queres ter no fim da &uacute;ltima repeti&ccedil;&atilde;o.</p>
<form class="wcalc" id="wCalc">
<label>Repeti&ccedil;&otilde;es<input id="wcN" type="number" min="1" max="20" value="6"></label>
<label>Dura&ccedil;&atilde;o (min)<input id="wcT" type="number" min="0.5" max="20" step="0.5" value="3"></label>
<label>Recupera&ccedil;&atilde;o (min)<input id="wcR" type="number" min="0" max="20" step="0.5" value="3"></label>
<label>Pot&ecirc;ncia na recupera&ccedil;&atilde;o (W)<input id="wcP" type="number" min="0" max="600" value="100"></label>
<label>W&prime; no fim (%)<input id="wcF" type="number" min="0" max="90" value="15"></label>
</form>
<div class="wres" id="wRes"></div>
<p class="sub" id="wRes2"></p>
<div class="wrap"><table class="wtab"><thead><tr><th>W&prime;</th><th class="num">Pot&ecirc;ncia</th><th class="num">Acima do CP</th><th class="num">% do CP</th><th class="num">Esgota numa s&oacute;</th></tr></thead><tbody id="wTri"></tbody></table></div>
<p class="sub">O mesmo treino com tr&ecirc;s tamanhos de W&prime; e o mesmo CP. &laquo;Esgota numa s&oacute;&raquo; &eacute; CP + W&prime; &divide; dura&ccedil;&atilde;o: acima disso nem a primeira repeti&ccedil;&atilde;o se completa.</p>
</div>
<div class="sub" id="wMotivo" style="display:none"></div>
</div>"""

JS = r"""
const AID="__AID__";
const COLORS={watts:'#5DADE2',heartrate:'#E74C3C',cadence:'#F4D03F',altitude:'#58D68D',
 velocity_smooth:'#AF7AC5',temp:'#E67E22',Temperature:'#D68910',smo2:'#48C9B0',smo2_2:'#1ABC9C',
 thb:'#EC7063',thb_2:'#CD6155',O2Hb:'#F39C12',HHb:'#9B59B6',DiffHb:'#E59866',torque:'#85929E',
 respiration:'#7FB3D5',dfa_a1:'#F1948A',RRa1:'#82E0AA',distance:'#566573',Speed:'#A569BD',
 RespirationRateAlphaHRV:'#D7BDE2',hrv:'#F5B041',artifacts:'#5D6D7E',
 GarminDistanceperStroke:'#7DCEA0',WorkperStrokeEstimated:'#BB8FCE',
 wprime:'#E3B341',mprime:'#F85149'};
const NIRS=['smo2','thb','O2Hb','HHb','DiffHb'];
let STREAMS={},META=[],ACTIVE={},NACTIVE={},DATA=null;
// STREAMS_ORIG guarda as series como vieram. O rolling e' sempre aplicado
// a partir daqui e nunca em cima do ja' suavizado -- suavizar duas vezes
// tira o pico duas vezes.
let STREAMS_ORIG={};
const ROLL_JANELAS=[0,10,30,60,120];
// As reservas ja' sao um integral do esforco. Suavizar um integral e'
// suavizar duas vezes, e o minimo -- que e' o numero que interessa --
// deixaria de ser o minimo real.
const ROLL_EXCEPCOES=['wprime','mprime'];

function rollingSerie(vs,janela){
 if(!janela||janela<=0) return vs.slice();
 const n=vs.length, metade=Math.floor(janela/2), out=[];
 for(let i=0;i<n;i++){
  const a=Math.max(0,i-metade), b=Math.min(n,i+metade+1);
  let soma=0,c=0;
  for(let k=a;k<b;k++){ const v=vs[k]; if(typeof v==='number'){soma+=v;c++;} }
  out.push(c?soma/c:null);
 }
 return out;
}

// O NIRS tem slider proprio: o SmO2 e' muito mais lento que a potencia, e
// a janela que serve para um raramente serve para o outro. Ligar os dois
// ao mesmo slider obrigava a escolher entre ver o detalhe da potencia ou a
// forma do SmO2.
let ROLL_NIRS = 0;

function setRollNirs(){
 const idx=parseInt(document.getElementById('rollNirs').value,10)||0;
 ROLL_NIRS=ROLL_JANELAS[idx];
 document.getElementById('rollNirsTxt').textContent =
  ROLL_NIRS ? 'media movel de '
    +(ROLL_NIRS<60?ROLL_NIRS+'s':(ROLL_NIRS/60)+'min')+' (centrada)'
    : 'sem suavização';
 drawNirs();
}

function setRoll(){
 const idx=parseInt(document.getElementById('rollSlider').value,10)||0;
 const j=ROLL_JANELAS[idx];
 document.getElementById('rollTxt').textContent =
  j ? 'media movel de '+(j<60?j+'s':(j/60)+'min')+' (centrada)'
    : 'sem suavização';
 Object.keys(STREAMS_ORIG).forEach(function(k){
  STREAMS[k] = ROLL_EXCEPCOES.indexOf(k)>=0
    ? STREAMS_ORIG[k].slice()
    : rollingSerie(STREAMS_ORIG[k], j);
 });
 drawChart();
 if(typeof drawNirs==='function') drawNirs();
}
function color(k){return COLORS[k]||'#8b949e';}
function metaOf(k){for(var i=0;i<META.length;i++)if(META[i].key===k)return META[i];return {key:k,label:k,type:k};}


// Escalas de cada gráfico, guardadas para o hover poder converter a
// posição do rato em índice de amostra. Sem isto não há tooltip possível.
const ESCALAS={};

function wpTotal(k){
 const r=k==='wprime'&&window.__RESERVAS__&&window.__RESERVAS__.wprime;
 return r&&r.ok&&r.w_prime?r.w_prime:null;
}
function drawSeries(canvasId,height,keys){
 const o=ctx(canvasId,height),g=o.g,W=o.W,H=o.H;
 const PL=46,PR=46,PT=10,PB=26,w=W-PL-PR,h=H-PT-PB;
 keys=keys.filter(k=>STREAMS[k]&&STREAMS[k].length);
 if(!keys.length){noData(g,W,H,'Seleciona pelo menos uma serie');
  ESCALAS[canvasId]=null;return;}
 const n=Math.max.apply(null,keys.map(k=>STREAMS[k].length));
 ESCALAS[canvasId]={PL:PL,PT:PT,w:w,h:h,n:n,keys:keys.slice()};
 ligarHover(canvasId);
 // repeticoes de trabalho por tras das linhas, com o numero da tabela, como
 // na aba W': o W' a descer e a subir le-se contra os intervalos
 const elS=window.__ELAPSED__||0;
 if(canvasId==='chart'&&elS){
  const clI=window.__RESERVAS__&&window.__RESERVAS__.wprime&&window.__RESERVAS__.wprime.classe;
  const ivs=(((clI&&clI.intervalos)||(DATA&&DATA.intervals&&(DATA.intervals.icu_intervals||DATA.intervals)))||[])
   .filter(v=>v&&v.type==='WORK'&&v.average_watts!=null&&v.start_index!=null&&v.end_index!=null);
  g.font='10px sans-serif';g.textAlign='center';
  // o aquecimento padrao fica mais apagado e sem numero, como na aba W'
  const cl=window.__RESERVAS__&&window.__RESERVAS__.wprime&&window.__RESERVAS__.wprime.classe;
  const aqIni=new Set(((cl&&cl.aquecimento)||[]).map(x=>x.ini_s));let nr=0;
  ivs.forEach(function(v){
   const aq=aqIni.has(v.start_index);if(!aq)nr++;
   const x0=PL+w*Math.min(1,v.start_index/elS),x1=PL+w*Math.min(1,v.end_index/elS);
   g.fillStyle=aq?'rgba(56,68,86,.18)':'rgba(56,68,86,.35)';g.fillRect(x0,PT,Math.max(0,x1-x0),h);
   if(x1-x0>=14){g.fillStyle='#8b949e';g.fillText(aq?'aq':String(nr),(x0+x1)/2,PT+10);}
  });
  g.textAlign='left';
 }
 g.strokeStyle='#21262d';g.lineWidth=1;
 for(let i=0;i<=4;i++){const y=PT+h*i/4;g.beginPath();g.moveTo(PL,y);g.lineTo(PL+w,y);g.stroke();}
 keys.forEach(function(k,idx){
  const s=STREAMS[k],vals=s.filter(v=>typeof v==='number');
  if(!vals.length)return;
  let mn=Math.min.apply(null,vals),mx=Math.max.apply(null,vals);
  // O W' fica sempre de 0 ao W' inteiro. Com a escala do minimo ao
  // maximo da sessao, descer de 100% para 73% enchia a altura toda e
  // parecia que o W' tinha esgotado.
  const wpTot=wpTotal(k);
  if(wpTot){mn=0;mx=wpTot;}
  if(mx===mn)mx=mn+1;
  g.strokeStyle=color(k);g.lineWidth=1.3;g.beginPath();let st=false;
  for(let i=0;i<s.length;i++){const v=s[i];if(typeof v!=='number'){st=false;continue;}
   const x=PL+w*i/(n-1),y=PT+h-(v-mn)/(mx-mn)*h;
   if(!st){g.moveTo(x,y);st=true;}else g.lineTo(x,y);}
  g.stroke();
  if(idx<2){const right=idx===1;g.fillStyle=color(k);g.font='10px sans-serif';
   g.textAlign=right?'left':'right';
   for(let i=0;i<=4;i++){const val=mx-(mx-mn)*i/4,y=PT+h*i/4;
    g.fillText(wpTot?Math.round(val/wpTot*100)+'%':Math.round(val*10)/10,right?PL+w+6:PL-6,y+3);}
   g.textAlign='left';}
 });
 g.fillStyle='#8b949e';g.font='10px sans-serif';g.textAlign='center';
 // minutos redondos, com o mesmo passo da aba W' (0, 5, 10 ... em vez de 0, 10, 19, 29)
 const durMin=elS/60,passos=[1,2,5,10,15,20,30,60];
 const pm=passos.find(p=>durMin&&w*p/durMin>=70)||60;
 for(let tm=0;durMin&&tm<=durMin;tm+=pm){const x=PL+w*tm*60/elS;if(x<=PL+w-14)g.fillText(tm+' min',x,H-8);}
 g.textAlign='left';
}
function ligarHover(canvasId){
 const cv=document.getElementById(canvasId);
 if(!cv||cv.__hover) return;
 cv.__hover=true;
 let tip=document.getElementById(canvasId+'Tip');
 if(!tip){
  tip=document.createElement('div');
  tip.id=canvasId+'Tip';
  tip.style.cssText='display:none;position:absolute;pointer-events:none;'
   +'background:#161b22;border:1px solid #30363d;border-radius:6px;'
   +'padding:6px 9px;font-size:11px;color:#c9d1d9;z-index:5;max-width:240px;';
  (cv.parentNode||document.body).appendChild(tip);
  if(cv.parentNode) cv.parentNode.style.position='relative';
 }
 cv.addEventListener('mousemove', function(ev){
  const e=ESCALAS[canvasId];
  if(!e){ tip.style.display='none'; return; }
  const r=cv.getBoundingClientRect();
  const esc=(cv.width/r.width)/(window.devicePixelRatio||1);
  const mx=(ev.clientX-r.left)*esc;
  if(mx<e.PL||mx>e.PL+e.w){ tip.style.display='none'; return; }
  const i=Math.round((mx-e.PL)/e.w*(e.n-1));
  const el=window.__ELAPSED__||0;
  const seg=Math.round(i/(e.n-1)*el);
  let h='<b>'+Math.floor(seg/60)+':'
   +String(seg%60).padStart(2,'0')+'</b>';
  e.keys.forEach(function(k){
   const v=STREAMS[k] && STREAMS[k][i];
   if(typeof v!=='number') return;
   const m=metaOf(k);
   const wpT=wpTotal(k);
   h+='<br><span style="color:'+color(k)+';">'+(m.sensor_name||k)+'</span> '
    +(wpT?Math.round(v/wpT*100)+'% ('+(v/1000).toFixed(1).replace('.',',')+' kJ)'
     :Math.abs(v)>=100?Math.round(v):Math.round(v*10)/10);
  });
  tip.innerHTML=h; tip.style.display='block';
  tip.style.left=Math.min(ev.clientX-r.left+14, r.width-250)+'px';
  tip.style.top=Math.max(4, ev.clientY-r.top-30)+'px';
 });
 cv.addEventListener('mouseleave', function(){ tip.style.display='none'; });
}

function drawChart(){drawSeries('chart',360,Object.keys(ACTIVE).filter(k=>ACTIVE[k]));}
// SmO2, O2Hb, HHb e DiffHb nao sao quatro medicoes: sao quatro leituras
// da MESMA. O sensor mede O2Hb e HHb; o resto sai por aritmetica:
//
//     SmO2   = O2Hb / (O2Hb + HHb) x 100  =  O2Hb / THb x 100
//     THb    = O2Hb + HHb
//     DiffHb = O2Hb - HHb                 =  2xO2Hb - THb
//
// Quando o THb quase nao varia -- o que e' comum -- o O2Hb fica
// PROPORCIONAL ao SmO2 e o DiffHb fica uma transformacao LINEAR dele. E
// como o grafico normaliza cada serie ao seu proprio min-max, as tres
// curvas ficam sobrepostas ponto por ponto.
//
// Nao e' um erro do grafico nem do sensor: e' o que a algebra obriga. O
// aviso existe para nao se tomar tres linhas iguais por tres confirmacoes
// independentes.
function avisoDerivados(keys){
 const tem = k => keys.indexOf(k)>=0 && STREAMS[k] && STREAMS[k].length;
 if(!tem('smo2')) return '';
 const dup=['O2Hb','HHb','DiffHb'].filter(tem);
 if(!dup.length) return '';
 let amp=null;
 if(STREAMS.thb){
  const v=STREAMS.thb.filter(x=>typeof x==='number');
  if(v.length) amp=(Math.max.apply(null,v)-Math.min.apply(null,v)).toFixed(2);
 }
 return '<p class="sub" style="color:#F0883E;margin:4px 0;">'
  +dup.join(', ')+' e SmO2 aparecem sobrepostos porque sao a mesma medicao: '
  +'SmO2 = O2Hb/THb, DiffHb = 2xO2Hb - THb. Com o THb quase constante'
  +(amp!==null?' (varia '+amp+' aqui)':'')
  +', as tres sao transformacoes lineares uma da outra e o grafico '
  +'normaliza cada uma ao seu proprio minimo e maximo. Nao sao tres '
  +'confirmacoes independentes.</p>';
}

function drawNirs(){
 const keys=Object.keys(NACTIVE).filter(k=>NACTIVE[k]);
 if(!keys.length){const o=ctx('nirs',260);noData(o.g,o.W,o.H,'Sem canais NIRS selecionados');return;}
 // aplica a janela do NIRS sobre os ORIGINAIS, sem mexer no STREAMS que o
 // grafico principal usa -- os dois sliders sao independentes
 const guardado={};
 keys.forEach(function(k){
  if(!STREAMS_ORIG[k]) return;
  guardado[k]=STREAMS[k];
  STREAMS[k] = ROLL_EXCEPCOES.indexOf(k)>=0
    ? STREAMS_ORIG[k].slice()
    : rollingSerie(STREAMS_ORIG[k], ROLL_NIRS);
 });
 drawSeries('nirs',260,keys);
 Object.keys(guardado).forEach(function(k){ STREAMS[k]=guardado[k]; });
 const al=document.getElementById('nirsAviso');
 if(al) al.innerHTML=avisoDerivados(keys);
}

function drawPvH(pvh){
 const o=ctx('pvh',240),g=o.g,W=o.W,H=o.H;
 const series=(pvh&&pvh.series)||[];
 if(!series.length){noData(g,W,H,'Sem power vs HR');return;}
 const PL=46,PR=46,PT=10,PB=26,w=W-PL-PR,h=H-PT-PB;
 const P=series.map(b=>b.watts),Hr=series.map(b=>b.hr);
 const pv=P.filter(v=>typeof v==='number'),hv=Hr.filter(v=>typeof v==='number');
 if(!pv.length||!hv.length){noData(g,W,H,'Sem power vs HR');return;}
 const pmn=Math.min.apply(null,pv),pmx=Math.max.apply(null,pv);
 const hmn=Math.min.apply(null,hv),hmx=Math.max.apply(null,hv);
 g.strokeStyle='#21262d';
 for(let i=0;i<=4;i++){const y=PT+h*i/4;g.beginPath();g.moveTo(PL,y);g.lineTo(PL+w,y);g.stroke();}
 function line(arr,mn,mx,col){g.strokeStyle=col;g.lineWidth=1.6;g.beginPath();let st=false;
  for(let i=0;i<arr.length;i++){const v=arr[i];if(typeof v!=='number'){st=false;continue;}
   const x=PL+w*i/(arr.length-1),y=PT+h-(v-mn)/((mx-mn)||1)*h;
   if(!st){g.moveTo(x,y);st=true;}else g.lineTo(x,y);}g.stroke();}
 line(P,pmn,pmx,'#5DADE2');line(Hr,hmn,hmx,'#E74C3C');
 g.font='10px sans-serif';g.textAlign='right';g.fillStyle='#5DADE2';
 for(let i=0;i<=4;i++)g.fillText(Math.round(pmx-(pmx-pmn)*i/4),PL-6,PT+h*i/4+3);
 g.textAlign='left';g.fillStyle='#E74C3C';
 for(let i=0;i<=4;i++)g.fillText(Math.round(hmx-(hmx-hmn)*i/4),PL+w+6,PT+h*i/4+3);
}

function drawPowerCurve(pc){
 const o=ctx('pc',240),g=o.g,W=o.W,H=o.H;
 const secs=pc&&pc.secs,watts=pc&&(pc.watts||pc.values);
 if(!secs||!watts||!secs.length){noData(g,W,H,'Sem curva de potencia');return;}
 const PL=46,PR=20,PT=10,PB=26,w=W-PL-PR,h=H-PT-PB;
 const lmin=Math.log10(Math.max(1,secs[0])),lmax=Math.log10(secs[secs.length-1]);
 const wv=watts.filter(v=>typeof v==='number');
 const mx=Math.max.apply(null,wv),mn=0;
 g.strokeStyle='#21262d';
 for(let i=0;i<=4;i++){const y=PT+h*i/4;g.beginPath();g.moveTo(PL,y);g.lineTo(PL+w,y);g.stroke();}
 g.strokeStyle='#5DADE2';g.lineWidth=1.6;g.beginPath();let st=false;
 for(let i=0;i<secs.length;i++){const v=watts[i];if(typeof v!=='number'){st=false;continue;}
  const x=PL+w*(Math.log10(Math.max(1,secs[i]))-lmin)/(lmax-lmin||1),y=PT+h-(v-mn)/(mx-mn||1)*h;
  if(!st){g.moveTo(x,y);st=true;}else g.lineTo(x,y);}
 g.stroke();
 g.fillStyle='#5DADE2';g.font='10px sans-serif';g.textAlign='right';
 for(let i=0;i<=4;i++)g.fillText(Math.round(mx-(mx-mn)*i/4)+'W',PL-6,PT+h*i/4+3);
 g.fillStyle='#8b949e';g.textAlign='center';
 [1,5,15,60,300,1200,3600].forEach(function(s){
  if(s<secs[0]||s>secs[secs.length-1])return;
  const x=PL+w*(Math.log10(s)-lmin)/(lmax-lmin||1);
  g.fillText(s<60?s+'s':(s/60)+'m',x,H-8);
  g.strokeStyle='#21262d';g.beginPath();g.moveTo(x,PT);g.lineTo(x,PT+h);g.stroke();});
 g.textAlign='left';
}

// Limites superiores das zonas FTP do Intervals.icu (W ou bpm). O ultimo e' aberto.
function limitesZonas(tipo){
 const a=(DATA&&DATA.activity)||{};
 if(tipo==='watts'){const ftp=a.icu_ftp||a.icu_pm_ftp;
  if(!ftp||!Array.isArray(a.icu_power_zones)||!a.icu_power_zones.length) return null;
  return a.icu_power_zones.map((p,i,arr)=>i===arr.length-1?Infinity:Math.round(p*ftp/100));}
 if(Array.isArray(a.icu_hr_zones)&&a.icu_hr_zones.length)
  return a.icu_hr_zones.map((b,i,arr)=>i===arr.length-1?Infinity:b);
 return null;
}
function zonaDe(v,lims){for(let i=0;i<lims.length;i++) if(v<=lims[i]) return i; return lims.length-1;}
// zona de potencia em pace (corrida): mais watts = pace mais rapido
function faixaPace(lims,i){
 const p=w=>paceDeW(w);
 if(i===0) return '≥ '+p(lims[0]);
 if(lims[i]===Infinity) return '< '+p(lims[i-1]);
 return p(lims[i])+'–'+p(lims[i-1]+1);
}
function faixa(lims,i){
 if(i===0) return '≤ '+lims[0];
 if(lims[i]===Infinity) return '> '+lims[i-1];
 return (lims[i-1]+1)+'–'+lims[i];
}
// VT1/VT2 desta sessao para desenhar nos histogramas (preenchido por renderDFA)
let VT_SESSAO=null;

function drawHist(id,bins,col,tipo){
 const o=ctx(id,200),g=o.g,W=o.W,H=o.H;
 if(!bins||!bins.length){noData(g,W,H,'Sem histograma');return;}
 const PL=44,PR=12,PT=30,PB=26,w=W-PL-PR,h=H-PT-PB;
 const mx=Math.max.apply(null,bins.map(b=>b.secs||0));
 const bw=w/bins.length, lims=tipo?limitesZonas(tipo):null;
 bins.forEach(function(b,i){
  const bh=h*(b.secs||0)/(mx||1);
  g.fillStyle=lims?ZR[zonaDe((b.min+b.max)/2,lims)]:col;g.globalAlpha=.85;
  g.fillRect(PL+i*bw+1,PT+h-bh,bw-2,bh);g.globalAlpha=1;});
 g.fillStyle='#8b949e';g.font='10px sans-serif';g.textAlign='center';
 bins.forEach(function(b,i){ if(i%Math.ceil(bins.length/8)!==0)return;
  g.fillText(b.min,PL+i*bw+bw/2,H-8);});
 g.textAlign='right';
 for(let i=0;i<=3;i++)g.fillText(Math.round((mx-mx*i/3)/60)+'m',PL-6,PT+h*i/3+3);
 g.textAlign='left';
 // VT1/VT2 da sessao: posicao pelo valor, assumindo bins de largura constante
 const v0=bins[0].min, v1=bins[bins.length-1].max+1, X=v=>PL+(v-v0)/(v1-v0)*w;
 const zt=DATA&&DATA.zonas_testes;
 if(zt&&tipo) [[tipo==='watts'?zt.bp1_w:zt.bp1_fc,'rgba(63,185,80,.18)','BP1'],[tipo==='watts'?zt.bp2_w:zt.bp2_fc,'rgba(248,81,73,.18)','BP2']].forEach(function(f){
  const a0=Math.max(v0,f[0][0]),a1=Math.min(v1,f[0][1]+1); if(a1<=a0) return;
  g.fillStyle=f[1];g.fillRect(X(a0),PT,X(a1)-X(a0),h);
  g.fillStyle=f[2]==='BP1'?'#3FB950':'#F85149';g.font='10px sans-serif';g.textAlign='center';g.fillText(f[2],(X(a0)+X(a1))/2,PT+10);g.textAlign='left';});
 if(VT_SESSAO&&tipo) [['VT1',VT_SESSAO.vt1,LV1],['VT2',VT_SESSAO.vt2,LV2]].forEach(function(x,j){
  const v=x[1]&&(tipo==='watts'?x[1].w:x[1].bpm); if(v==null||v<v0||v>v1) return;
  // linha no grafico; rotulo na faixa de cima, fora das barras
  const xx=X(v); g.strokeStyle=x[2];g.lineWidth=1.6;g.setLineDash([]);
  g.beginPath();g.moveTo(xx,PT-4);g.lineTo(xx,PT+h);g.stroke();
  g.fillStyle=x[2];g.font='11px sans-serif';g.textAlign='center';g.fillText(x[0]+' '+Math.round(v),xx,12+j*0);g.textAlign='left';});
}

function drawZones(a){
 const el=document.getElementById('zones');
 function bloco(title,lims,secs){
  const tot=secs.reduce((s,x)=>s+x,0)||1;
  return '<div class="chartbox"><div class="legend"><span>'+title+'</span></div>'
   +'<div class="zhead"><span>Zona</span><span>Faixa</span><span></span><span>Tempo</span></div>'
   +secs.map(function(s,i){const p=s/tot*100;
    return '<div class="zrow"><span class="zl"><i style="background:'+ZR[i]+'"></i>Z'+(i+1)+'</span>'
     +'<span class="zr">'+(lims?faixa(lims,i):'')+(lims&&title.indexOf('Potência')===0&&RUNPACE?' <span class="pc">'+faixaPace(lims,i)+'</span>':'')+'</span>'
     +'<span class="zt"><b style="width:'+p.toFixed(1)+'%;background:'+ZR[i]+'"></b></span>'
     +'<span class="zv">'+mmss(s)+' · '+Math.round(p)+'%</span></div>';}).join('')+'</div>';
 }
 let html='';
 if(Array.isArray(a.icu_zone_times)&&a.icu_zone_times.length)
  html+=bloco('Potência (W)',limitesZonas('watts'),a.icu_zone_times.map(z=>z.secs||z.seconds||0));
 if(Array.isArray(a.icu_hr_zone_times)&&a.icu_hr_zone_times.length)
  html+=bloco('Frequência cardíaca (bpm)',limitesZonas('heartrate'),a.icu_hr_zone_times.map(s=>s||0));
 el.innerHTML=(html?'<div class="grid2">'+html+'</div>':'<div class="sub">Esta sessão não tem tempo por zonas.</div>')+blocoZonasTestes()+blocoFcTipo();
}

// Zonas pelos testes Moxy x VST: leve abaixo do fundo do BP1, pesado a partir
// do fundo do BP2. Tempo por zona pelos histogramas; tipo da sessao pelo
// intervalo de trabalho mais duro com >= 2 min. Nao grava nada.
function blocoZonasTestes(){
 const z=DATA&&DATA.zonas_testes; if(!z) return '';
 const CZ=['#3FB950','#E3B341','#F85149'],NM=['Leve','Moderado','Pesado'];
 function tabela(tit,un,b1,b2,t){
  const tot=t.reduce((s,x)=>s+x,0);
  const fx=['< '+b1[0],b1[0]+'–'+(b2[0]-1),'≥ '+b2[0]];
  return '<div><div class="legend"><span>'+tit+'</span></div>'
   +'<div class="zhead"><span>Zona</span><span>Faixa</span><span></span><span>Tempo</span></div>'
   +t.map(function(s,i){const p=tot?s/tot*100:0;
    return '<div class="zrow"><span class="zl"><i style="background:'+CZ[i]+'"></i>'+NM[i]+'</span>'
     +'<span class="zr">'+fx[i]+' '+un+'</span>'
     +'<span class="zt"><b style="width:'+p.toFixed(1)+'%;background:'+CZ[i]+'"></b></span>'
     +'<span class="zv">'+(tot?mmss(s)+' · '+Math.round(p)+'%':'–')+'</span></div>';}).join('')
   +'<p class="sub" style="margin:4px 0 0">BP1 '+b1[0]+'–'+b1[1]+' '+un+' · BP2 '+b2[0]+'–'+b2[1]+' '+un+'</p></div>';
 }
 const iv=z.intervalo,c=z.classe;
 let h='<div class="chartbox" style="margin-top:12px"><div class="legend"><span>Zonas pelos testes Moxy × VST ('+z.modalidade+')</span></div>';
 if(iv&&c){
  const t=(k,v,un)=>v==null?'':'<b style="color:'+CZ[k]+'">'+NM[k].toLowerCase()+'</b> ('+Math.round(v)+' '+un+')';
  h+='<p style="margin:4px 0 8px">Intervalo de trabalho mais duro (≥ 2 min, '+iv.n+' na sessão): pela potência '+t(c.por_watts,iv.watts,'W')
   +(c.por_fc!=null?' · pela FC no fim do intervalo '+t(c.por_fc,iv.fc,'bpm'):'')+'.</p>';
 } else h+='<p class="sub" style="margin:4px 0 8px">Sem intervalos de trabalho de 2 min ou mais: a sessão não se classifica (descansos e tiros curtos ficam de fora).</p>';
 h+='<div class="grid2">'+tabela('Potência','W',z.bp1_w,z.bp2_w,z.tempos_w)+tabela('FC','bpm',z.bp1_fc,z.bp2_fc,z.tempos_fc)+'</div>'
  +'<p class="sub" style="margin:6px 0 0">Leve abaixo do valor mais baixo do BP1; pesado a partir do valor mais baixo do BP2. Faixas dos testes Moxy e VST de setembro de 2026'
  +(z.modalidade==='Ski'?'; no Ski sem o SmO2 do vasto lateral a decidir':'')+'.</p></div>';
 return h;
}

// Tipo de treino pela FC: 3 zonas em % da FC maxima de sempre da modalidade
// (leve 60-82%, moderado 83-87%, pesado 88-100%), pelo pico da sessao, com
// margem a volta dos limites. So' compara com o RPE; nao grava nada.
function blocoFcTipo(){
 const f=DATA&&DATA.fc_tipo; if(!f||!f.classe) return '';
 const c=f.classe, L=f.limites_bpm, fm=Math.round(f.fcmax.bpm), NM=['leve','moderado','pesado'];
 const CZ=['#3FB950','#E3B341','#F85149'];
 const dt=x=>x?x.slice(8,10)+'/'+x.slice(5,7)+'/'+x.slice(0,4):'';
 const pc=x=>String(x).replace('.',',');
 const fx=[L[0]+'–'+(L[1]-1),L[1]+'–'+(L[2]-1),L[2]+'–'+fm];
 const pct=['60–82%','83–87%','88–100%'];
 const tot=f.tempos.reduce((s,x)=>s+x,0)||1;
 const tipo=c.nomes.length?c.nomes.join(' / '):'abaixo de 60%';
 let h='<div class="chartbox" style="margin-top:12px"><div class="legend"><span>Tipo de treino pela FC (bpm · % da FC máxima)</span></div>'
  +'<p style="margin:4px 0 8px">Tipo pela FC: <b style="color:'+(c.zonas.length?CZ[Math.max(...c.zonas)]:'#8b949e')+'">'+tipo+'</b>'
  +' · pico '+Math.round(f.pico)+' bpm = '+pc(c.pct)+'% da FC máxima de '+f.modalidade+' ('+fm+' bpm, a maior de sempre, de '+dt(f.fcmax.data)+')'
  +(c.fronteira?'. Está na fronteira: a ±'+f.margem_pts+' ponto do limite, aceita as duas zonas.':'.')+'</p>'
  +'<div class="zhead"><span>Zona</span><span>Faixa</span><span></span><span>Tempo</span></div>'
  +f.tempos.map(function(s,i){const p=s/tot*100,on=c.zonas.indexOf(i)>=0;
   return '<div class="zrow"'+(on?' style="font-weight:600"':'')+'><span class="zl"><i style="background:'+CZ[i]+'"></i>'+NM[i]+'</span>'
    +'<span class="zr">'+fx[i]+' <span style="color:#6e7681">· '+pct[i]+'</span></span>'
    +'<span class="zt"><b style="width:'+p.toFixed(1)+'%;background:'+CZ[i]+'"></b></span>'
    +'<span class="zv">'+mmss(s)+' · '+Math.round(p)+'%</span></div>';}).join('');
 if(c.nivel_rpe!=null){
  h+='<p style="margin:8px 0 4px">RPE marcado: <b>'+f.rpe+'</b> ('+c.nome_rpe+'). ';
  if(c.bate) h+='<span style="color:#3FB950">Bate com a FC.</span>';
  else{
   h+='<span style="color:#E3B341">Não bate: a FC diz '+tipo+', o RPE diz '+c.nome_rpe+'.</span> ';
   h+=(Math.min(...c.zonas)>c.nivel_rpe)
    ?'A FC pode subir mais do que o esforço com calor, pouco sono, cansaço ou deriva cardíaca.'
    :'Em SIT e HIIT curtos a FC não tem tempo de subir: aí conta mais o RPE e o W′.';
  }
  h+='</p>';
 } else h+='<p class="sub" style="margin:8px 0 4px">Sem RPE marcado: não dá para comparar.</p>';
 const r=f.resumo;
 if(r&&r.n){
  const P=x=>Math.round(x/r.n*100)+'%';
  h+='<p class="sub" style="margin:4px 0 0">Nas últimas '+r.n+' sessões de '+f.modalidade+' com RPE (desde '+dt(r.desde)+'): a FC bate com o RPE em <b>'+P(r.bate)+'</b>'
   +', falha por 1 nível em '+P(r.um_nivel)+(r.dois_niveis?' e por 2 em '+P(r.dois_niveis):'')
   +((r.fc_mais_pesada+r.fc_mais_leve)?'. Quando não bate, a FC dá mais pesado '+r.fc_mais_pesada+'× e mais leve '+r.fc_mais_leve+'×':'')
   +'. '+r.fronteira+' ficaram na fronteira.</p>';
 }
 return h+'</div>';
}

// Zonas a partir dos limiares desta sessao (como no TrueAlpha1 Lab):
// 3 zonas (polarizado) e 5 zonas (recuperacao ate 90% do VT1; meio entre VT1 e VT2).
// Tempo em cada zona medido pela FC desta sessao.
const riscas=()=>'repeating-linear-gradient(135deg,'+ZR[3]+' 0 4px,#8a6d12 4px 7px)';
// Porque e' que o "tempo facil" difere entre o alpha1 e a FC
function reconcilia(t3){
 const s=DFA&&DFA.ok&&DFA.sessao; if(!s) return '';
 const r=s.regimes_s, tv=(r.AER+r.TRN+r.ANA)||1, tot=t3.reduce((a,b)=>a+b,0)||1;
 return '<p class="znota" style="margin-top:-8px">O α1 esteve em AER '+Math.round(r.AER/tv*100)+'% do tempo válido; pela FC, abaixo do VT1 foram '
  +Math.round(t3[0]/tot*100)+'%. Medem coisas diferentes: a FC reage com atraso às mudanças de potência, o α1 não.</p>';
}
function zonasSessao(vt1,vt2){
 const box=document.getElementById('dfaZonasSessao');
 if(!box) return;
 if(!(vt1&&vt2&&vt1.bpm!=null&&vt2.bpm!=null&&vt2.bpm>vt1.bpm)){box.innerHTML='';return;}
 const hr=(STREAMS_ORIG.heartrate||[]).filter(v=>typeof v==='number'&&v>0);
 const dur=window.__ELAPSED__||hr.length;
 const temW=vt1.w!=null&&vt2.w!=null&&vt2.w>vt1.w;
 function cortes(a,b){const m=(a+b)/2;return {z3:[a,b],z5:[0.9*a,a,m,b]};}
 const cb=cortes(vt1.bpm,vt2.bpm), cw=temW?cortes(vt1.w,vt2.w):null;
 function tempo(c){const n=new Array(c.length+1).fill(0);
  hr.forEach(v=>{let i=0;while(i<c.length&&v>c[i])i++;n[i]++;});
  return n.map(k=>hr.length?k/hr.length*dur:0);}
 function fx(c,i){const r=Math.round;return i===0?'≤ '+r(c[0]):i===c.length?'> '+r(c[c.length-1]):r(c[i-1])+1+'–'+r(c[i]);}
 function tabela(titulo,nomes,cores,c3b,c3w){
  const t=tempo(c3b), tot=t.reduce((s,x)=>s+x,0)||1;
  return '<div class="chartbox"><div class="legend"><span>'+titulo+'</span></div>'
   +'<div class="zhead"><span>Zona</span><span>FC'+(c3w?' · W':'')+'</span><span></span><span>Tempo</span></div>'
   +nomes.map(function(n,i){const p=t[i]/tot*100;
    return '<div class="zrow"><span class="zl" title="'+n+'"><i style="background:'+cores[i]+'"></i>'+n+'</span>'
     +'<span class="zr">'+fx(c3b,i)+(c3w?' · '+fx(c3w,i):'')+'</span>'
     +'<span class="zt"><b style="width:'+p.toFixed(1)+'%;background:'+cores[i]+'"></b></span>'
     +'<span class="zv">'+mmss(t[i])+' · '+Math.round(p)+'%</span></div>';}).join('')+'</div>';
 }
 // Comparacao com as zonas FTP: onde acaba a Z2 FTP vs onde esta o VT1 desta sessao
 const lw=limitesZonas('watts');
 const nota=(temW&&lw&&lw[1]!==Infinity)?' A Z2 das zonas FTP vai até <b>'+lw[1]+' W</b>; o VT1 desta sessão está em <b>'+Math.round(vt1.w)+' W</b>.':'';
 box.innerHTML='<h3 style="margin-top:18px">Zonas a partir dos limiares desta sessão</h3>'
  +'<div class="grid2">'
  +tabela('3 zonas · modelo polarizado',['Abaixo do VT1','Entre VT1 e VT2','Acima do VT2'],[A1C.AER,A1C.TRN,A1C.ANA],cb.z3,cw&&cw.z3)
  +tabela('5 zonas · calibração',['Recuperação','Resistência','Tempo','Limiar','Intenso'],[ZR[0],A1C.AER,A1C.TRN,riscas(),A1C.ANA],cb.z5,cw&&cw.z5)
  +'</div><p class="znota">Cortes só desta sessão: VT1 '+Math.round(vt1.bpm)+' bpm e VT2 '+Math.round(vt2.bpm)+' bpm. '
  +'Nas 5 zonas, a recuperação vai até 90% do VT1 e Tempo/Limiar dividem ao meio o intervalo entre VT1 e VT2. Não substituem um teste de FTP.'+nota+'</p>'
  +reconcilia(tempo(cb.z3));
}

function fmtv(v){
 if(v===null||v===undefined)return '<span style="color:#484f58">null</span>';
 if(typeof v==='object')return '<span style="color:#8b949e">'+JSON.stringify(v).slice(0,70)+'</span>';
 if(typeof v==='number')return (Math.round(v*1000)/1000).toLocaleString('pt-PT');
 return String(v);
}

// ── DFA a1 ──────────────────────────────────────────────────────────────
// Usa os streams do alphaHRV (dfa_a1, artifacts, RRa1). Os limiares vem de
// /api/hrv/limiares e o a1 por intervalo de /api/activity/<id>/dfa.
// Rampa de intensidade unica (Z1..Z7). AER/TRN/ANA usam Z2/Z4/Z6.
const ZR=['#7D8FA6','#4A9FD8','#45B8A0','#E3C441','#F0883E','#E0524C','#B04A9E'];
const TIPO_IV={WORK:'Trabalho',RECOVERY:'Recuperação',REST:'Descanso',WARMUP:'Aquecimento',COOLDOWN:'Arrefecimento'};
const tipoIv=v=>TIPO_IV[v]||v;
const COL_IV={pace_col:'Pace /km',label:'Volta',type:'Tipo',start_time:'Início',elapsed_time:'Duração',distance:'Distância (m)',average_watts:'W méd.',max_watts:'W máx.',weighted_average_watts:'NP',average_heartrate:'FC méd.',max_heartrate:'FC máx.',average_cadence:'Cadência',intensity:'IF %',joules:'Trabalho (J)',decoupling:'Desacopl. %'};
function celIv(c,v){
 if((c==='average_watts'||c==='average_heartrate')&&typeof v==='number'&&isFinite(v)){
  const l=limitesZonas(c==='average_watts'?'watts':'heartrate');
  if(l){const z=zonaDe(v,l);return '<span class="zdot" style="background:'+ZR[z]+'" title="Z'+(z+1)+'"></span>'+Math.round(v);}
 }
 if(v==null||v==='NaN'||(typeof v==='number'&&!isFinite(v))) return '—';
 if(c==='type') return tipoIv(v);
 if(c==='start_time'||c==='elapsed_time') return mmss(v);
 return typeof v==='number'?Math.round(v*10)/10:v;
}
const A1C={AER:ZR[1],TRN:ZR[3],ANA:ZR[5]};
// Limiares: tinta neutra. VT1 mais clara, VT2 um pouco mais escura; o traco diz o metodo.
const LV1='#e6edf3', LV2='#9aa4ae';
const A1_YMAX=1.75;
let ERRO_DFA=null, ERRO_LIM=null, DFA=null, LIM=null, A1X_EIXO='watts';
function regimeA1(v){return v==null?null:(v>=0.75?'AER':(v>=0.5?'TRN':'ANA'));}
function chipA1(v){
 if(v==null) return '<span class="sub">&mdash;</span>';
 const r=regimeA1(v); return '<span class="chip '+r+'">'+v.toFixed(2)+' '+r+'</span>';}
function mmss(s){s=Math.round(s||0);return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');}
function emIndice(serie,i,n){
 if(!serie||!serie.length) return null;
 return serie[Math.round(i*(serie.length-1)/Math.max(1,n-1))];}
// a1 valido: entre 0 e 2 e com artefactos ate' 5% (o mesmo corte do servidor)
function serieA1(){
 const a=STREAMS_ORIG.dfa_a1||[], art=STREAMS_ORIG.artifacts||[];
 return a.map(function(v,i){
  if(typeof v!=='number'||v<=0||v>2) return null;
  const x=emIndice(art,i,a.length);
  return (typeof x==='number'&&x>5)?null:v;});
}

// Linhas da tabela de limiares. Cada uma diz de que metodo vem: a quebra
// de RRa1 nao usa constante de a1; o 0.75 e' a convencao que sobrestima.
function limiaresLinhas(){
 const out=[]; if(!LIM) return out;
 const li=LIM.limiares||{}, q=LIM.rra1_quebra||{};
 function val(o,k){return (o&&o[k]&&o[k].ok)?o[k].valor:null;}
 function motivo(o){const h=o&&(o.heartrate||o.watts);return h&&!h.ok?h.motivo:null;}
 if(q.ok) out.push({k:'vt1r',nome:'VT1 · quebra RRa1 × FC',bpm:q.VT1_bpm,w:q.PT1_w,dp:q.VT1_dp,cor:LV1,dash:[],rot:'VT1'});
 if(li.HRVT1c) out.push({k:'c',nome:'HRVT1c · α1 '+(li.HRVT1c.a1_alvo||0).toFixed(2)+' (individual)',
  bpm:val(li.HRVT1c,'heartrate'),w:val(li.HRVT1c,'watts'),motivo:motivo(li.HRVT1c),cor:LV1,dash:[6,4],rot:'c'});
 if(li.HRVT1s) out.push({k:'s',nome:'HRVT1 clássico · α1 0.75',fraco:true,
  bpm:val(li.HRVT1s,'heartrate'),w:val(li.HRVT1s,'watts'),motivo:motivo(li.HRVT1s),cor:LV1,dash:[2,4],rot:'0.75'});
 if(q.ok) out.push({k:'vt2r',nome:'VT2 · quebra RRa1 × FC',bpm:q.VT2_bpm,w:q.PT2_w,dp:q.VT2_dp,cor:LV2,dash:[],rot:'VT2'});
 if(li.HRVT2) out.push({k:'2',nome:'HRVT2 · α1 0.50',
  bpm:val(li.HRVT2,'heartrate'),w:val(li.HRVT2,'watts'),motivo:motivo(li.HRVT2),cor:LV2,dash:[6,4],rot:'0.50'});
 // Recomendado: quebra de RRa1 (sem ela, HRVT1c/HRVT2). Um VT1 que fique
 // igual ou acima do VT2 da mesma sessao nao serve como limiar aerobio.
 const vt2=out.find(l=>l.k==='vt2r'&&l.w!=null)||out.find(l=>l.k==='2'&&l.w!=null);
 const rec=q.ok?['vt1r','vt2r']:['c','2'];
 out.forEach(function(l){
  l.rec=rec.indexOf(l.k)>=0;
  l.incoer=!!(vt2&&['vt1r','c','s'].indexOf(l.k)>=0&&l.w!=null&&l.w>=vt2.w-2);
 });
 return out;
}

function hrvt1cIgnorado(){const c=limiaresLinhas().find(l=>l.k==='c');return !!(c&&c.incoer);}

function vline(g,X,v,PT,h,cor,txt,lin,dash){
 const x=X(v); g.strokeStyle=cor;g.setLineDash(dash||[4,3]);g.lineWidth=dash&&!dash.length?1.6:1.2;
 g.beginPath();g.moveTo(x,PT);g.lineTo(x,PT+h);g.stroke();g.setLineDash([]);
 g.fillStyle=cor;g.font='10px sans-serif';g.textAlign='center';g.fillText(txt,x,PT+9+12*(lin||0));g.textAlign='left';}
function hlineA1(g,Y,v,PL,w,cor,txt){
 g.strokeStyle=cor;g.setLineDash([4,4]);g.lineWidth=1;
 g.beginPath();g.moveTo(PL,Y(v));g.lineTo(PL+w,Y(v));g.stroke();g.setLineDash([]);
 if(txt){g.fillStyle=cor;g.font='10px sans-serif';g.textAlign='left';g.fillText(txt,PL+w+4,Y(v)+3);}}

function drawDFA(){
 const id='dfaChart',o=ctx(id,240); if(!o) return;
 const g=o.g,W=o.W,H=o.H,s=serieA1(),n=s.length;
 if(!n){noData(g,W,H,'Sem α1');return;}
 const PL=46,PR=52,PT=10,PB=26,w=W-PL-PR,h=H-PT-PB;
 const X=i=>PL+w*i/Math.max(1,n-1), Y=v=>PT+h-Math.min(v,A1_YMAX)/A1_YMAX*h;
 [[0.75,A1_YMAX,'AER'],[0.5,0.75,'TRN'],[0,0.5,'ANA']].forEach(function(b){
  g.fillStyle=A1C[b[2]];g.globalAlpha=.07;g.fillRect(PL,Y(b[1]),w,Y(b[0])-Y(b[1]));});
 // segundos descartados por artefacto, a cinzento
 const art=STREAMS_ORIG.artifacts||[], bw=Math.max(1,w/n);
 g.fillStyle='#8b949e';g.globalAlpha=.22;
 for(let i=0;i<n;i++){const v=emIndice(art,i,n);if(typeof v==='number'&&v>5)g.fillRect(X(i)-bw/2,PT,bw,h);}
 g.globalAlpha=1;
 hlineA1(g,Y,0.75,PL,w,A1C.AER,'0.75');hlineA1(g,Y,0.5,PL,w,A1C.ANA,'0.50');
 if(LIM&&LIM.a1_alvo_hrvt1c&&!hrvt1cIgnorado()) hlineA1(g,Y,LIM.a1_alvo_hrvt1c,PL,w,LV1,'c '+LIM.a1_alvo_hrvt1c.toFixed(2));
 g.lineWidth=1.5;
 for(let i=1;i<n;i++){const a=s[i-1],b=s[i];if(a==null||b==null)continue;
  g.strokeStyle=A1C[regimeA1((a+b)/2)];g.beginPath();g.moveTo(X(i-1),Y(a));g.lineTo(X(i),Y(b));g.stroke();}
 g.fillStyle='#8b949e';g.font='10px sans-serif';g.textAlign='right';
 [0,0.5,1,1.5].forEach(v=>g.fillText(v.toFixed(1),PL-6,Y(v)+3));
 g.textAlign='center';const el=window.__ELAPSED__||0;
 for(let i=0;i<=6;i++)g.fillText(Math.round(i/6*el/60)+'m',PL+w*i/6,H-8);
 g.textAlign='left';
 ESCALAS[id]={PL:PL,PT:PT,w:w,h:h,n:n,
  keys:['dfa_a1','heartrate','watts','artifacts'].filter(k=>STREAMS[k])};
 ligarHover(id);
}

function drawA1x(){
 const id='a1x',o=ctx(id,300); if(!o) return;
 const g=o.g,W=o.W,H=o.H,k=A1X_EIXO,xs=STREAMS_ORIG[k]||[],s=serieA1(),n=s.length;
 const pts=[];
 for(let i=0;i<n;i++){const xv=emIndice(xs,i,n);
  if(s[i]!=null&&typeof xv==='number'&&xv>0) pts.push([xv,s[i]]);}
 if(pts.length<10){noData(g,W,H,'Sem pares α1 × '+(k==='watts'?'potência':'FC'));return;}
 const PL=40,PR=14,PT=10,PB=28,w=W-PL-PR,h=H-PT-PB;
 let mn=Infinity,mx=-Infinity; pts.forEach(p=>{if(p[0]<mn)mn=p[0];if(p[0]>mx)mx=p[0];});
 const pad=(mx-mn)*.04||1; mn=Math.max(0,mn-pad); mx+=pad;
 const X=v=>PL+(v-mn)/(mx-mn)*w, Y=v=>PT+h-Math.min(v,A1_YMAX)/A1_YMAX*h;
 g.strokeStyle='#21262d';
 for(let i=0;i<=4;i++){const y=PT+h*i/4;g.beginPath();g.moveTo(PL,y);g.lineTo(PL+w,y);g.stroke();}
 hlineA1(g,Y,0.75,PL,w,A1C.AER,null);hlineA1(g,Y,0.5,PL,w,A1C.ANA,null);
 g.globalAlpha=.35;
 pts.forEach(function(p){g.fillStyle=A1C[regimeA1(p[1])];g.beginPath();g.arc(X(p[0]),Y(p[1]),2,0,6.283);g.fill();});
 g.globalAlpha=1;
 // curva monotona por escaloes, a mesma que o servidor usa para os limiares
 const li=(LIM&&LIM.limiares)||{};
 const fonte=['HRVT1c','HRVT1s','HRVT2'].map(c=>li[c]&&li[c][k]).find(o=>o&&o.bins);
 if(fonte){g.strokeStyle='#e6e6e6';g.lineWidth=2;g.beginPath();
  fonte.bins.forEach(function(b,i){const y=Y(b.a1_iso!=null?b.a1_iso:b.a1);
   if(i)g.lineTo(X(b.centro),y);else g.moveTo(X(b.centro),y);});g.stroke();}
 limiaresLinhas().filter(l=>!l.incoer).forEach(function(l,j){const v=k==='watts'?l.w:l.bpm;
  if(v!=null&&v>=mn&&v<=mx) vline(g,X,v,PT,h,l.cor,l.rot+' '+Math.round(v),j,l.dash);});
 g.fillStyle='#8b949e';g.font='10px sans-serif';g.textAlign='right';
 [0,0.5,1,1.5].forEach(v=>g.fillText(v.toFixed(1),PL-6,Y(v)+3));
 g.textAlign='center';
 for(let i=0;i<=5;i++){const v=mn+(mx-mn)*i/5;g.fillText(Math.round(v)+(i===5?(k==='watts'?' W':' bpm'):''),PL+w*i/5,H-8);}
 g.textAlign='left';
}

function drawRRa1(){
 const id='rra1',o=ctx(id,240); if(!o) return;
 const g=o.g,W=o.W,H=o.H,r=STREAMS_ORIG.RRa1||[],hr=STREAMS_ORIG.heartrate||[],n=r.length;
 const pts=[];
 for(let i=0;i<n;i++){const hv=emIndice(hr,i,n);
  if(typeof r[i]==='number'&&r[i]>0&&typeof hv==='number'&&hv>0) pts.push([hv,r[i]]);}
 if(pts.length<10){noData(g,W,H,'Sem RRa1');return;}
 const PL=46,PR=14,PT=14,PB=28,w=W-PL-PR,h=H-PT-PB;
 const ys=pts.map(p=>p[1]).sort((a,b)=>a-b), ymx=ys[Math.floor(ys.length*.98)]||ys[ys.length-1];
 let mn=Infinity,mx=-Infinity; pts.forEach(p=>{if(p[0]<mn)mn=p[0];if(p[0]>mx)mx=p[0];});
 mn-=2; mx+=2;
 const X=v=>PL+(v-mn)/(mx-mn)*w, Y=v=>PT+h-Math.min(v,ymx)/ymx*h;
 g.strokeStyle='#21262d';
 for(let i=0;i<=4;i++){const y=PT+h*i/4;g.beginPath();g.moveTo(PL,y);g.lineTo(PL+w,y);g.stroke();}
 g.fillStyle='#82E0AA';g.globalAlpha=.35;
 pts.forEach(p=>{g.beginPath();g.arc(X(p[0]),Y(p[1]),2,0,6.283);g.fill();});
 g.globalAlpha=1;
 const q=(LIM&&LIM.rra1_quebra)||{};
 if(q.ok){vline(g,X,q.VT1_bpm,PT,h,LV1,'VT1 '+Math.round(q.VT1_bpm));
  vline(g,X,q.VT2_bpm,PT,h,LV2,'VT2 '+Math.round(q.VT2_bpm));}
 g.fillStyle='#8b949e';g.font='10px sans-serif';g.textAlign='right';
 for(let i=0;i<=4;i++)g.fillText((ymx*(1-i/4)).toFixed(ymx<5?2:0),PL-6,PT+h*i/4+3);
 g.textAlign='center';
 for(let i=0;i<=5;i++){const v=mn+(mx-mn)*i/5;g.fillText(Math.round(v)+(i===5?' bpm':''),PL+w*i/5,H-8);}
 g.textAlign='left';
}

function renderDFA(){
 const s=(DFA&&DFA.ok&&DFA.sessao)||null, linhas=limiaresLinhas();
 const usa=l=>l.bpm!=null&&!l.incoer;
 const vt1=linhas.find(l=>l.k==='vt1r'&&usa(l))||linhas.find(l=>l.k==='c'&&usa(l));
 const vt2=linhas.find(l=>l.k==='vt2r'&&usa(l))||linhas.find(l=>l.k==='2'&&usa(l));
 const metodo=l=>({vt1r:'quebra RRa1 × FC',vt2r:'quebra RRa1 × FC',c:'HRVT1c (sem RRa1)',2:'α1 0.50 (sem RRa1)'})[l.k]
  +(l.dp?' · ±'+l.dp:'');
 function card(lab,val,sub){return '<div class="card"><div class="label">'+lab+'</div><div class="value">'
  +val+'</div>'+(sub?'<div class="sub2">'+sub+'</div>':'')+'</div>';}
 function lim(l){return l?Math.round(l.bpm)+'<small>bpm</small>'+(l.w!=null?' '+Math.round(l.w)+'<small>W</small>'+pW(l.w):''):'&mdash;';}
 let h='';
 if(s){
  h+=card('<span class="nc">α1</span> médio',s.a1_medio!=null?s.a1_medio.toFixed(2):'&mdash;',s.a1_medio!=null?'<span class="chip '+regimeA1(s.a1_medio)+'">'+regimeA1(s.a1_medio)+'</span>':'');
  h+=card('<span class="nc">α1</span> válido',s.pct_valido+'<small>%</small>',s.validos_s+' de '+s.n_s+' s');
  h+=card('Artefactos',(s.artefactos_medio_pct!=null?s.artefactos_medio_pct:'&mdash;')+'<small>%</small>',
   'segundos acima de '+DFA.artefacto_max+'% ficam de fora');
  if(s.resp_media!=null) h+=card('Respiração',s.resp_media+'<small>rpm</small>','do alphaHRV · derivada do HRV, tende a sobrestimar');
 }
 const semLim=ERRO_LIM?'não foi possível calcular':'sem estimativa nesta sessão';
 h+=card('VT1 desta sessão',lim(vt1),vt1?metodo(vt1):semLim);
 h+=card('VT2 desta sessão',lim(vt2),vt2?metodo(vt2):semLim);
 document.getElementById('dfaCards').innerHTML=h;
 VT_SESSAO={vt1:vt1||null,vt2:vt2||null}; zonasSessao(vt1,vt2);
 if(DATA){drawHist('phist',DATA.power_histogram,'#5DADE2','watts');drawHist('hhist',DATA.hr_histogram,'#E74C3C','heartrate');}

 if(s){const r=s.regimes_s,t=(r.AER+r.TRN+r.ANA)||1;
  document.getElementById('dfaZonas').innerHTML='<div class="zbar">'+['AER','TRN','ANA'].map(function(k){
   const p=r[k]/t*100;return '<div style="width:'+p+'%;background:'+A1C[k]+'">'+(p>7?k+' '+Math.round(p)+'%':'')+'</div>';}).join('')
   +'</div><div class="sub" style="margin:0">'+['AER','TRN','ANA'].map(k=>k+' '+mmss(r[k])).join(' · ')+'</div>';}

 const tb=document.getElementById('dfaLim');
 if(ERRO_LIM){tb.innerHTML='<tr><td class="erro-box">Não foi possível obter os limiares ('+ERRO_LIM+').'
  +'<button onclick="carregarDFA()">Tentar de novo</button></td></tr>';}
 else if(!LIM){tb.innerHTML='<tr><td class="sub">Esta sessão não tem dados suficientes para estimar limiares.</td></tr>';}
 else tb.innerHTML='<tr><th>Método</th><th>FC</th><th>Potência</th><th>±</th></tr>'+linhas.map(function(l){
  const vazio='<span title="'+(l.motivo||'')+'">&mdash;</span>';
  const ok=l.rec&&!l.incoer;
  const tags=(ok?'<span class="tag rec">recomendado</span>':'')
   +(l.incoer?'<span class="tag aviso" title="Fica igual ou acima do VT2 desta sessão: não serve como limiar aeróbio.">⚠ ≥ VT2, ignorar</span>':'');
  return '<tr class="'+(l.fraco?'fraco ':'')+(ok?'rec ':'')+(l.incoer?'incoer':'')+'"><td><i style="display:inline-block;width:18px;margin:0 8px 3px 0;border-top:2px '+(!l.dash||!l.dash.length?'solid':(l.dash[0]>3?'dashed':'dotted'))+' '+l.cor+'"></i>'+l.nome+tags+'</td>'
   +'<td>'+(l.bpm!=null?Math.round(l.bpm)+' bpm':vazio)+'</td><td>'+(l.w!=null?Math.round(l.w)+' W'+pW(l.w):vazio)+'</td>'
   +'<td>'+(l.dp?'±'+l.dp:'')+'</td></tr>';}).join('');
 document.getElementById('dfaLimNota').textContent=LIM?
  ((LIM.sessao_adequada?'':'Sessão pouco adequada para limiares ('+(LIM.nota_qualidade||'')+'). ')
   +'Estimativas só desta sessão: mudam com o estado do dia e o tipo de treino. Compara-as entre várias sessões antes de ajustar zonas. '
   +'O 0.75 clássico sobrestima o limiar aeróbio. A quebra de RRa1 não usa constante de α1; o ± é a distância entre o ajuste de 2 e de 3 rectas.'):'';

 const body=document.getElementById('dfaIvBody'), ivs=(DFA&&DFA.intervalos)||[];
 body.innerHTML=ivs.length?ivs.map(function(r,i){
  const f=v=>v==null?'&mdash;':v;
  return '<tr'+(r.curto?' style="opacity:.55"':'')+'><td>'+(i+1)+'</td><td>'+f(tipoIv(r.type))+'</td><td class="num">'+mmss(r.start_time)+'</td>'
   +'<td class="num">'+mmss(r.duracao_s)+'</td><td class="num">'+f(r.average_watts!=null?Math.round(r.average_watts):null)+'</td>'
   +'<td class="num">'+f(r.average_heartrate!=null?Math.round(r.average_heartrate):null)+'</td>'
   +'<td>'+chipA1(r.a1_cauda_60)+'</td><td class="num">'+f(r.a1_medio_pos120!=null?r.a1_medio_pos120.toFixed(2):null)+'</td>'
   +'<td class="num">'+f(r.pct_valido)+'</td><td class="num">'+f(r.artefactos_pct)+'</td><td class="num">'+f(r.resp_media)+'</td></tr>';
 }).join(''):(ERRO_DFA?'<tr><td class="erro-box" colspan="11">Não foi possível calcular o α1 por intervalo ('+ERRO_DFA+').'
   +'<button onclick="carregarDFA()">Tentar de novo</button></td></tr>'
   :'<tr><td class="loading" colspan="11">Esta sessão não tem intervalos.</td></tr>');
 document.getElementById('dfaIvNota').textContent=(DFA&&DFA.nota)||'';
 desenharDFA();
}

function desenharDFA(){
 drawDFA(); drawA1x(); if(STREAMS_ORIG.RRa1) drawRRa1();
 const seg='<span class="seg">'+[['watts','Potência'],['heartrate','FC']].filter(p=>STREAMS_ORIG[p[0]])
  .map(p=>'<button class="'+(A1X_EIXO===p[0]?'on':'')+'" onclick="A1X_EIXO=\''+p[0]+'\';desenharDFA()">'+p[1]+'</button>').join('')+'</span>';
 document.getElementById('a1xLegend').innerHTML='<span>α1 × '+(A1X_EIXO==='watts'?'potência':'FC')
  +' · linha branca = curva por escalões</span>'+seg;
 document.getElementById('dfaLegend').innerHTML='<span>α1 ao longo da sessão</span>'
  +[['AER','aeróbio'],['TRN','transição'],['ANA','anaeróbio']].map(k=>'<span><i style="background:'+A1C[k[0]]+'"></i>'+k[0]+' '+k[1]+'</span>').join('')
  +'<span><i style="background:#8b949e;opacity:.5"></i>artefactos &gt; 5%</span>'
  +(LIM&&LIM.a1_alvo_hrvt1c&&!hrvt1cIgnorado()?'<span><i style="background:'+LV1+'"></i>alvo HRVT1c</span>':'');
 document.getElementById('rra1Legend').innerHTML='<span>RRa1 × FC · respiração / α1 · a quebra de declive marca VT1 e VT2</span>';
}

async function carregarDFA(){
 const a=STREAMS_ORIG.dfa_a1;
 if(!(a&&a.some(v=>typeof v==='number'))) return;
 document.getElementById('dfaSection').style.display='';
 A1X_EIXO=STREAMS_ORIG.watts?'watts':'heartrate';
 if(!STREAMS_ORIG.RRa1) document.getElementById('rra1Box').style.display='none';
 desenharDFA();
 // Falha de rede/servidor e' diferente de "sem dados": guarda-se o motivo
 // para mostrar "Tentar de novo" em vez de uma tabela vazia.
 const pede=u=>fetch(u).then(x=>x.ok?x.json():Promise.reject(new Error('erro '+x.status)))
  .then(j=>({j:j}),e=>({erro:e.message==='Failed to fetch'?'sem ligação':e.message}));
 const r=await Promise.all([pede('/api/activity/'+AID+'/dfa'),pede('/api/hrv/limiares/'+AID)]);
 DFA=r[0].j||null; ERRO_DFA=r[0].erro||null;
 LIM=(r[1].j&&r[1].j.status==='ok')?r[1].j:null; ERRO_LIM=r[1].erro||null;
 renderDFA();
}

// "2026-11-23T16:42:01" -> "seg., 23/11/2026, 16:42" (hora local da atividade, sem fuso)
function dataLegivel(s){
 const m=/^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(s||''); if(!m) return s||'';
 const d=new Date(+m[1],m[2]-1,+m[3],+m[4],+m[5]);
 return d.toLocaleString('pt-PT',{weekday:'short',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'});
}

// ── Reserva anaerobia (W′) ─────────────────────────────────────────────
// Leituras do W′ balance que o Alex Welburn usa: gasto acima do CP,
// gasto e recuperacao por repeticao, sensibilidade ao CP (± 5 W),
// comparacao de fontes de CP/W′, tamanho do W′ e potencia para o
// proximo treino. A serie vem de /api/activity/<id>/reservas, com o
// mesmo indice (1 amostra por segundo) dos icu_intervals.
// Corrida: o pace ao lado de cada potencia. RUNPACE vem de /full
// (run_curvas.relacao_pace): velocidade = W / (peso x custo habitual), em
// plano. Para uma volta ou repeticao feita, o pace real (average_speed).
let RUNPACE=null;
function paceTxt(v){if(!v||v<=0.5)return '';const s=Math.round(1000/v);return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');}
function paceDeW(w){return RUNPACE&&w>0?paceTxt(w*RUNPACE.declive_ms_por_w):'';}
// " 412 W · 4:51/km" (a cinzento, equivalente) so' na corrida
function pW(w){const p=paceDeW(w);return p?' <span class="pc" title="pace equivalente em plano (custo habitual × peso)">· '+p+'/km</span>':'';}
function pReal(v){const p=paceTxt(v);return p?' <span class="pc" title="pace real">· '+p+'/km</span>':'';}
const W_ESC=[15000,25000];
function wKj(v){return (v/1000).toFixed(1).replace('.',',');}
function wMmss(s){s=Math.round(s);return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');}
function wSim(P,n,t,r,pr,cp,w){let b=w,lo=w;
 for(let i=0;i<n;i++){
  for(let s=0;s<t;s++){b+=P>cp?-(P-cp):(w-b)*(cp-P)/w;if(b<=0)return -1;}
  lo=Math.min(lo,b);
  if(i<n-1)for(let s=0;s<r;s++){b+=pr>cp?-(pr-cp):(w-b)*(cp-pr)/w;b=Math.min(w,b);if(b<=0)return -1;}}
 return lo;}
function wAlvo(n,t,r,pr,f,cp,w){let lo=cp,hi=cp+w/t+1;
 for(let j=0;j<40;j++){const m=(lo+hi)/2;if(wSim(m,n,t,r,pr,cp,w)>=f*w)lo=m;else hi=m;}
 return lo;}
// Esforcos maximos de 1 a 60 min (melhor media de cada duracao, segundo a
// segundo, a >= 97% da curva de melhores ate' a' vespera). O atleta escolhe
// a duracao e junta-a ao CP Model como ponto de validacao.
function desenharDetetado(r){
 const box=document.getElementById('wDetetado'),dt=(r&&r.detetados)||{};
 const fx=dt.faixas||[],jt=dt.juntados||[];
 if(r.excluido||(!fx.length&&!jt.length)){box.style.display='none';return;}
 const mm=t=>Math.floor(t/60)+':'+String(t%60).padStart(2,'0');
 const nf=x=>String(x).replace('.',',');
 const dd=s=>(s||'').split('-').reverse().join('/');
 const ja=new Set(jt.map(p=>p.t));
 let h='<h3>Esforço máximo detetado (1 a 60 min)</h3>';
 if(fx.length){
  h+='<ul>'+fx.map(function(f,i){const p=f.pico;
   const ops=[{t:p.t,w:p.w,pct:p.pct,pico:1}].concat(f.opcoes||[]).sort((a,b)=>a.t-b.t);
   return '<li><b>'+mm(p.t)+'</b> a <b>'+Math.round(p.w)+' W</b>'+pW(p.w)+': '+nf(p.pct)+' % do melhor até à véspera ('+Math.round(p.ref)+' W)'
    +(p.modelo?' · o modelo da véspera dava '+Math.round(p.modelo)+' W ('+(p.pct_modelo>0?'+':'')+nf(p.pct_modelo)+' %)':'')
    +'<br><span class="mg">a ≥ 97 % do melhor de '+mm(f.de)+' a '+mm(f.ate)+' · o pico começa aos '+mm(p.inicio)+' da sessão</span>'
    +'<div class="bts" style="margin-top:4px"><select data-f="'+i+'">'+ops.map(o=>'<option value="'+o.t+'" data-w="'+o.w+'"'+(o.pico?' selected':'')+'>'
      +mm(o.t)+' · '+Math.round(o.w)+' W'+(o.pico?' (pico)':' ('+nf(o.pct)+' %)')+(ja.has(o.t)?' ✓':'')+'</option>').join('')+'</select>'
    +'<button data-a="juntar" data-f="'+i+'">Juntar ao CP Model</button></div></li>';}).join('')+'</ul>'
   +'<p>Fica como ponto de validação; no CP Model decides se entra no ajuste.</p>';
 }
 if(jt.length) h+='<p style="margin-bottom:4px">No CP Model: '+jt.map(p=>'<b>'+mm(p.t)+'</b> '+Math.round(p.w)+' W ('
   +(p.uso==='ajuste'?'no ajuste':'validação')+') <button data-a="tirar" data-t="'+p.t+'">Tirar</button>').join(' · ')+'</p>';
 h+='<div class="bts"><span class="est"></span></div>';
 box.innerHTML=h;box.style.display='';
 const est=box.querySelector('.est');
 box.querySelectorAll('button').forEach(b=>b.onclick=function(){
  const a=b.dataset.a;let t,w;
  if(a==='juntar'){const sel=box.querySelector('select[data-f="'+b.dataset.f+'"]');t=Number(sel.value);w=Number(sel.selectedOptions[0].dataset.w);}
  else t=Number(b.dataset.t);
  b.disabled=true;est.textContent='A gravar…';
  fetch('/api/cp/pontos_atividade/'+r.modalidade,{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({acao:a,activity_id:AID,t:t,w:w,data:r.data})}).then(x=>x.json()).then(function(d){
   if(d.status!=='ok'){est.textContent='Erro: '+(d.mensagem||'');b.disabled=false;return;}
   dt.juntados=d.pontos||[];desenharDetetado(r);
   box.querySelector('.est').textContent=a==='juntar'?'Juntado ao CP Model ✓ ('+mm(t)+' · '+Math.round(w)+' W)':'Tirado do CP Model';
  }).catch(e=>{est.textContent='Erro: '+e.message;b.disabled=false;});
 });
}
function desenharRecorde(c){
 const box=document.getElementById('wRecorde'),r=(c&&c.recorde)||{};
 try{desenharDetetado(r);}catch(e){console.error('detetado',e);}
 const novos=r.novos||[],mg=r.margem||[],pc=r.pace||{},np=pc.novos||[],mp=pc.margem||[];
 if(!novos.length&&!np.length&&!mg.length&&!mp.length&&!r.excluido){box.style.display='none';return;}
 const NOME={120:'2 min',180:'3 min',240:'4 min',300:'5 min',420:'7 min',600:'10 min',720:'12 min',900:'15 min',1200:'20 min'};
 const nf=x=>String(x).replace('.',',');
 const dd=(r.data||'').split('-').reverse().join('/');
 let h='';
 if(r.excluido){
  box.className='wrec fora';
  h='<h3>Esta sessão não conta para o CP</h3><p>Marcaste os esforços desta sessão como erro. O CP e o W′ a partir de '+dd+' são calculados sem eles.</p>'
   +'<div class="bts"><button data-a="incluir">Voltar a contar</button><span class="est"></span></div>';
 }else{
  box.className='wrec';
  const novo=novos.length||np.length;
  h='<h3>'+(novo?'Novo melhor nesta sessão':'Dentro da margem da season anterior')+'</h3>';
  if(novos.length) h+='<ul>'+novos.map(n=>'<li><b>'+NOME[n.t]+'</b>: '+n.watts+' W'+pW(n.watts)+' (o modelo da véspera dava '+n.previsto+' W'+pW(n.previsto)+')</li>').join('')+'</ul>';
  if(np.length) h+='<ul>'+np.map(n=>'<li><b>'+NOME[n.t]+'</b>: pace <b>'+n.pace+'/km</b> ('+nf(n.kmh)+' km/h). O melhor até à véspera era '+n.antes+'/km, de '+n.antes_data.split('-').reverse().join('/')+'.</li>').join('')+'</ul>';
  const mgs=mg.map(n=>'<b>'+NOME[n.t]+'</b> '+n.watts+' W'+pW(n.watts)+' ('+(n.pct>0?'+':'')+nf(n.pct)+'% do '+n.ref+' W da '+n.ref_season+')')
   .concat(mp.map(n=>'<b>'+NOME[n.t]+'</b> '+n.pace+'/km ('+(n.pct>0?'+':'')+nf(n.pct)+'% da velocidade de '+n.ref+'/km da '+n.ref_season+')'));
  if(mgs.length){const sa=(mg[0]||mp[0]).season,sr=(mg[0]||mp[0]).ref_season;
   h+='<p class="mg">Dentro da margem: '+mgs.join(' · ')+'. A '+sa+' ainda usa os valores da '+sr
    +'; quando todas as durações-chave ficarem a menos de 5%, os desta season passam a valer. Conta sozinho.</p>';}
  if(np.length&&!novos.length) h+='<p>Já conta sozinho: a velocidade crítica a partir de '+dd+' inclui este pace. Se foi um erro (GPS), carrega em «Não conta».</p>';
  if(!novos.length){h+='<div class="bts"><button data-a="excluir">Não conta (foi um erro)</button><span class="est"></span></div>';}
  else h+='<p>'+(r.provisorio?'Esta sessão ainda não foi sincronizada: depois disso o CP de '+dd+' passa a contar com este esforço.'
      :'Já conta sozinho: o CP e o W′ a partir de '+dd+' incluem este esforço. Não precisas de fazer nada.')
   +' Se foi um erro (pico do monitor, sensor), tira-o do CP.</p>'
   +'<div class="bts">'+(r.cp_gravado?'<span class="est">CP desta data gravado na tab CP-Model ✓</span>'
      :'<button data-a="gravar_cp">Gravar como novo CP</button>')
   +'<button data-a="excluir">Não conta (foi um erro)</button><span class="est"></span></div>';
 }
 box.innerHTML=h;box.style.display='';
 const est=box.querySelector('.est:last-child');
 box.querySelectorAll('button').forEach(b=>b.onclick=()=>{
  const a=b.dataset.a;
  if(a==='excluir'&&!confirm('Tirar os esforços desta sessão do CP? As sessões gravadas a partir de '+dd+' voltam a ser analisadas.'))return;
  box.querySelectorAll('button').forEach(x=>x.disabled=true);est.textContent='A gravar…';
  fetch('/api/activity/'+AID+'/recorde',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({acao:a,modalidade:r.modalidade,data:r.data})}).then(x=>x.json()).then(d=>{
   if(d.status!=='ok'){est.textContent='Erro: '+(d.mensagem||'');box.querySelectorAll('button').forEach(x=>x.disabled=false);return;}
   if(a==='gravar_cp'){est.textContent='Gravado: CP '+Math.round(d.cp_w)+' W, W′ '+(d.wp_j/1000).toFixed(1).replace('.',',')+' kJ ('+d.modelo+')';return;}
   est.textContent='Feito. A recalcular…';setTimeout(()=>location.reload(),900);
  }).catch(e=>{est.textContent='Erro: '+e.message;box.querySelectorAll('button').forEach(x=>x.disabled=false);});
 });
}
function desenharClasse(c,a){
 desenharRecorde(c);
 const box=document.getElementById('wClasse');
 if(!c||!c.ok){box.style.display='none';return;}
 box.style.display='';
 const esc=s=>String(s).replace(/[&<>"]/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[x]));
 const VER={bate:'Bate certo com o objetivo',acima:'Mais forte do que o objetivo',abaixo:'Mais leve do que o objetivo',diferente:'Formato diferente do objetivo'};
 const EST={ok:'✓ dentro',acima:'▲ mais forte',abaixo:'▼ mais leve',diferente:'◆ diferente'};
 const m=c.medidas||{};
 const nf=x=>String(x).replace('.',',');
 document.getElementById('wcAssin').innerHTML=m.dur?('Blocos de <b>~'+wMmss(m.dur)+'</b> a <b>'+Math.round(m.pct)+'% do CP</b>'
  +(m.taxa?' · gastam <b>'+nf(Math.round(m.taxa))+'% do W′ por minuto</b>':'')
  +(m.gasto_rep?' · <b>'+Math.round(m.gasto_rep)+'%</b> do W′ por bloco':'')):'';
 function intencao(k){
  const el=document.getElementById('wcInt'),it=(c.intencao||{})[k];
  if(!it){el.innerHTML='';return;}
  const rp=it.rpe;
  const rpeFora=rp&&rp.estado!=='ok';
  el.innerHTML='<span class="wver '+it.veredito+'">'+(k===c.classe&&it.veredito==='bate'?'O identificado bate com '+esc(k):VER[it.veredito]+' ('+esc(k)+')')+'</span>'
   +(rpeFora?' <span class="wver '+rp.estado+'">'+(rp.estado==='acima'?'▲ o RPE foi mais duro do que o esperado':'▼ o RPE foi mais leve do que o esperado')+'</span>':'')
   +((it.linhas||[]).length||rp?'<table class="wint"><tbody>'
   +(it.linhas||[]).map(l=>'<tr><td>'+esc(l.medida)+'</td><td class="num">'+esc(l.valor)+'</td><td class="num sub">alvo '+esc(l.alvo)+'</td><td class="e '+l.estado+'">'+EST[l.estado]+'</td></tr>').join('')
   +(rp?'<tr><td>RPE que marcaste</td><td class="num">'+rp.rpe+'</td><td class="num sub">alvo '+rp.alvo+'</td><td class="e '+rp.estado+'">'
     +({ok:'✓ dentro',abaixo:'▼ sentiste mais leve',acima:'▲ sentiste mais duro'})[rp.estado]+'</td></tr>':'')
   +'</tbody></table>':'<p class="sub">Sem critério de W′ para este tipo.</p>');
 }
 function mostra(grav){
  const nome=c.classe;
  document.getElementById('wcNome').textContent=nome;
  const tag=document.getElementById('wcTag');
  tag.textContent='automático';tag.className='wtag';
  document.getElementById('wcSeg').textContent=c.segunda?'Também podia ser: '+c.segunda:'';
  const sel=document.getElementById('wcSel');
  sel.innerHTML='<option value="">= '+esc(c.classe)+' (o identificado)</option>'+(c.classes||[]).filter(k=>k!==c.classe).map(k=>'<option'+(grav&&grav.classe===k?' selected':'')+'>'+esc(k)+'</option>').join('');
  intencao((grav&&grav.classe)||c.classe);
 }
 mostra(c.gravada);
 document.getElementById('wcSel').onchange=function(){intencao(this.value||c.classe);document.getElementById('wcOk').textContent=this.value?'Ainda não gravado.':'';};
 document.getElementById('wcPorque').innerHTML=(c.motivos||[]).map(m=>'<li>'+esc(m)+'</li>').join('')
  +((c.aquecimento||[]).length?'<li style="color:#8b949e">Aquecimento padrão fora da classe: '+c.aquecimento.map(x=>x.alvo+' W'+pW(x.alvo)).join(' · ')+'</li>':'')
  +(c.notas_intervalos||[]).map(m=>'<li style="color:#8b949e">'+esc(m)+'</li>').join('');
 const rp=document.getElementById('wcRpe');rp.textContent=(c.rpe||{}).texto||'';rp.className=(c.rpe||{}).estado||'';
 const li=xs=>(xs||[]).map(s=>'<li class="'+s.nivel+'">'+esc(s.texto)+'</li>').join('');
 document.getElementById('wcSinais').innerHTML=li(c.sinais);
 const rc=c.recuperacao||{};
 document.getElementById('wcRec').innerHTML=(rc.linhas||[]).length?li(rc.linhas):'<li class="info">Sem descansos entre blocos acima do CP nesta sessão.</li>';
 const J=c.gasto_janelas||{};
 document.getElementById('wcJan').innerHTML=[['10','10 s'],['30','30 s'],['60','1 min'],['180','3 min']].map(([k,t])=>{const v=J[k];
  return '<div><span>'+t+'</span><span class="b"><i style="width:'+Math.min(100,v||0)+'%"></i></span><em>'+(v==null?'—':v+'%')+'</em></div>';}).join('');
 const H=c.historico||{};
 document.getElementById('wcHistN').textContent=H.n_total!=null?'('+H.n_total+' sessões de '+(c.modalidade||'')+' gravadas nos últimos 120 dias)':'';
 document.getElementById('wcHist').innerHTML=(H.linhas||[]).length?li(H.linhas):'<li class="info">'+(H.gravado===false?'O histórico não gravou: '+esc(H.motivo||''):'Ainda sem sessões anteriores gravadas. As sessões do último ano são gravadas sozinhas em segundo plano; o botão grava-as já.')+'</li>';
 const T=H.mesma_classe||[];
 document.getElementById('wcHistTabW').style.display=T.length?'':'none';
 document.getElementById('wcHistTab').innerHTML=T.slice().reverse().map(s=>'<tr><td>'+String(s.data||'').slice(0,10)+'</td><td class="num">'+(s.dur_med_s?'~'+wMmss(s.dur_med_s)+' a '+Math.round(s.pct_cp_med)+'%':'—')+'</td><td class="num">'+(s.minimo_pct!=null?Math.round(s.minimo_pct)+'%':'—')+'</td><td class="num">'+(s.gasto_30s!=null?s.gasto_30s+'%':'—')+'</td><td class="num">'+(s.rec_pct_med!=null?s.rec_pct_med+'%':'—')+'</td><td class="num">'+(s.fcr60_med!=null?s.fcr60_med+' bpm':'—')+'</td><td class="num">'+(s.rpe!=null?s.rpe:'—')+'</td></tr>').join('');
 document.getElementById('wcPre').onclick=async function(){
  const ok=document.getElementById('wcPreOk'),bt=this;bt.disabled=true;let tot=0;
  try{for(let i=0;i<200;i++){ok.textContent='A gravar… '+tot+' feitas';
    const j=await (await fetch('/api/wprime/historico/preencher?n=3&dias=365')).json();
    if(j.status==='ocupado'){ok.textContent='Já está a gravar em segundo plano'+(j.faltam!=null?' (faltam '+j.faltam+')':'')+'. Volta daqui a uns minutos.';break;}
    if(j.status!=='ok'){ok.textContent='Parou: '+(j.mensagem||'erro');break;}
    tot+=(j.feitas||[]).length;
    if(!j.faltam){ok.textContent='Feito: '+tot+' sessões gravadas. Recarrega a página para ver o histórico.';break;}}}
  catch(e){ok.textContent='Parou: '+e;}
  bt.disabled=false;
 };
 document.getElementById('wcGrav').onclick=async function(){
  const ok=document.getElementById('wcOk'),v=document.getElementById('wcSel').value;ok.textContent='A gravar…';
  const ver=((c.intencao||{})[v||c.classe]||{}).veredito||null;
  try{const rr=await fetch('/api/activity/'+AID+'/classe',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({classe:v,classe_auto:c.classe,veredito:ver,modalidade:c.modalidade||(a&&a.type),data:c.data||(a&&a.start_date_local)})});
   const j=await rr.json();
   if(j.status==='ok'||j.status==='gravado_sem_upload'){c.gravada=v?{classe:v}:null;mostra(c.gravada);
    ok.textContent=v?'Gravado: o objetivo era '+v+'.':'Gravado: o identificado está certo.';}
   else ok.textContent='Não gravou: '+(j.mensagem||rr.status);}
  catch(e){ok.textContent='Não gravou: '+e;}
 };
}

function desenharWprime(r,a,d,ci){
 const sec=document.getElementById('wSection'),mot=document.getElementById('wMotivo');
 if(!r||!r.ok||!(r.serie||[]).length){
  if(r&&r.motivo){mot.style.display='';mot.textContent='Reserva anaeróbia (W′): '+r.motivo+'.';}
  return;}
 sec.style.display='';
 const cp=r.cp,wp=r.w_prime,ser=r.serie,n=ser.length;
 const watts=STREAMS.watts||[],hr=STREAMS.heartrate||[];
 const fo=document.getElementById('wFonte');ci=ci||{};
 const det=[ci.see_pct!=null?'SEE '+String(ci.see_pct).replace('.',',')+'%':'',ci.n_pts?ci.n_pts+' pontos':'',ci.season?'temporada '+ci.season:''].filter(Boolean).join(' · ');
 const hojeIso=new Date().toISOString().slice(0,10);
 const antigo=ci.a_data&&ci.data&&ci.data<hojeIso;
 fo.innerHTML=(antigo?'CP e W′ que valiam a '+ci.data.split('-').reverse().join('/')+' (só com os esforços até esse dia), pela regra da <a href="/cp-model">tab CP-Model</a>':'CP e W′ da <a href="/cp-model">tab CP-Model</a>')+(ci.modelo?': <b>'+ci.modelo+'</b>':'')+(det?' · '+det:'')
  +(ci.gravado?' · o modelo que gravaste'+(ci.data_referencia?' em '+String(ci.data_referencia).slice(0,10):'')+'.'
   :'. <span class="nao">Ainda não gravaste um modelo para esta modalidade</span>: este é o de menor SEE dos 3 e pode mudar. Grava o que escolheres na tab CP-Model.');
 const hrMax=a.athlete_max_hr||null,kg=a.icu_weight||null,rpe=a.icu_rpe||a.perceived_exertion||null;
 const hrTop=hr.reduce((m,v)=>(v!=null&&v>m)?v:m,0);
 const cls=wp<W_ESC[0]?'baixo':wp<W_ESC[1]?'médio':'alto';
 const jkg=kg?Math.round(wp/kg):null;
 const iMin=r.instante_do_minimo_s;
 const pctMax=(hrMax&&hrTop)?Math.round(hrTop/hrMax*100):null;
 const K=[
  ['CP',Math.round(cp)+' W'+pW(cp),(ci&&ci.modelo)?ci.modelo:'tab CP-Model'],
  ['W′',wKj(wp)+' kJ',(jkg?jkg+' J/kg · ':'')+cls,1],
  ['Mínimo do W′',Math.round(r.minimo_pct)+'%',(iMin!=null?'aos '+wMmss(iMin)+' · ':'')+wKj(r.minimo_j)+' kJ'],
  ['Gasto acima do CP',String(r.kj_acima_cp.toFixed(1)).replace('.',',')+' kJ','= '+(r.kj_acima_cp*1000/wp).toFixed(1).replace('.',',')+'× o teu W′'],
  ['Abaixo de 50%',r.tempo_abaixo_50_s?wMmss(r.tempo_abaixo_50_s):'0 s','abaixo de 25%: '+(r.tempo_abaixo_25_s?wMmss(r.tempo_abaixo_25_s):'0 s')],
  ['FC máxima',hrTop?hrTop+' bpm':'—',pctMax?pctMax+'% da tua máxima':'']];
 document.getElementById('wKpis').innerHTML=K.map(k=>'<div class="card'+(k[3]?' w':'')+'"><div class="label">'+k[0]+'</div><div class="value">'+k[1]+'</div><small>'+k[2]+'</small></div>').join('');

 const sm5=(r.sensibilidade||{}).cp_menos,sp5=(r.sensibilidade||{}).cp_mais;
 document.getElementById('wSens').textContent=(sm5&&sp5)
  ?'Um erro de 5 W no CP muda o gasto desta sessão de '+sp5.kj_acima_cp.toFixed(1).replace('.',',')+' kJ (CP '+Math.round(sp5.cp)+' W) para '+sm5.kj_acima_cp.toFixed(1).replace('.',',')+' kJ (CP '+Math.round(sm5.cp)+' W), e o mínimo de '+Math.round(sp5.minimo_pct)+'% para '+Math.round(sm5.minimo_pct)+'%.':'';

 // intervalos corrigidos pela classe (voltas paradas como descanso, 30/15
 // juntos separados); senao, os da Intervals.icu
 const ivs=(((r.classe&&r.classe.intervalos)||(d.intervals&&(d.intervals.icu_intervals||d.intervals)))||[]).filter(x=>x&&x.start_index!=null&&x.end_index!=null);
 // Grafico: potencia em area (media de 5 amostras, para tirar o ruido e
 // os zeros de roda livre), com a parte acima do CP a laranja; por baixo
 // o W' restante com a faixa CP +- 5 W. As repeticoes de trabalho levam o
 // numero da tabela. Passar o dedo/rato mostra tempo, potencia e W'.
 const svg=document.getElementById('wGraf'),tip=document.getElementById('wTip');
 const aqIni=new Set(((r.classe&&r.classe.aquecimento)||[]).map(x=>x.ini_s));
 const repNum=[];let kr=0;
 ivs.forEach(v=>{if(v.type==='WORK'&&v.average_watts!=null){const aq=aqIni.has(v.start_index);if(!aq)kr++;repNum.push({s:v.start_index,e:v.end_index,k:aq?'aq':kr,aq});}});
 const m=watts.length,sm=new Array(m);
 for(let i=0;i<m;i++){let s=0,c=0;for(let j=Math.max(0,i-2);j<=Math.min(m-1,i+2);j++){if(watts[j]!=null){s+=watts[j];c++;}}sm[i]=c?s/c:0;}
 const pVals=sm.filter(v=>v>0),pmax=Math.max(cp*1.3,pVals.reduce((a,v)=>v>a?v:a,0));
 let geo=null;
 function graf(){
  const W=svg.clientWidth||800,H=300,L=50,R=14,T1=20,H1=118,T2=164,H2=104,B=T2+H2;
  const PW=W-L-R,x=i=>L+PW*i/Math.max(1,n-1),xs=i=>L+PW*i/Math.max(1,m-1);
  const yp=v=>T1+H1-H1*Math.min(v,pmax)/pmax,yb=v=>T2+H2-H2*v/wp;
  let s='<defs><clipPath id="wAcima"><rect x="'+L+'" y="0" width="'+PW+'" height="'+yp(cp).toFixed(1)+'"/></clipPath></defs>';
  repNum.forEach(o=>{const x0=x(o.s),x1=x(Math.min(n-1,o.e));
   s+='<rect x="'+x0.toFixed(1)+'" y="'+T1+'" width="'+Math.max(0,x1-x0).toFixed(1)+'" height="'+(B-T1)+'" fill="'+(o.aq?'#151b23':'#1c2430')+'"/>';
   if(x1-x0>=14)s+='<text x="'+((x0+x1)/2).toFixed(1)+'" y="'+(T1-6)+'" text-anchor="middle" fill="#8b949e" font-size="11">'+o.k+'</text>';});
  // area de potencia, um ponto por pixel (media do balde)
  const passo=Math.max(1,Math.floor(m/PW));let d='M'+L+','+(T1+H1);
  for(let i=0;i<m;i+=passo){let a=0,c=0;for(let j=i;j<Math.min(m,i+passo);j++){a+=sm[j];c++;}d+=' L'+xs(i).toFixed(1)+','+yp(a/c).toFixed(1);}
  d+=' L'+(L+PW)+','+(T1+H1)+' Z';
  s+='<path d="'+d+'" fill="#3b4450"/><path d="'+d+'" fill="#F0883E" clip-path="url(#wAcima)"/>';
  s+='<line x1="'+L+'" x2="'+(L+PW)+'" y1="'+yp(cp).toFixed(1)+'" y2="'+yp(cp).toFixed(1)+'" stroke="#e6edf3" stroke-dasharray="5 4"/>'
   +'<text x="'+(L-6)+'" y="'+(yp(cp)+4).toFixed(1)+'" text-anchor="end" fill="#e6edf3" font-size="11">CP</text>'
   +'<text x="'+(L-6)+'" y="'+(T1+H1+4)+'" text-anchor="end" fill="#8b949e" font-size="11">0 W</text>'
   +'<text x="'+(L-6)+'" y="'+(T1+9)+'" text-anchor="end" fill="#8b949e" font-size="11">'+Math.round(pmax)+' W</text>';
  // W' restante
  const st=Math.max(1,Math.ceil(n/PW));
  const pts=a=>{const o=[];for(let i=0;i<a.length;i+=st)o.push(x(i).toFixed(1)+','+yb(a[i]).toFixed(1));o.push(x(a.length-1).toFixed(1)+','+yb(a[a.length-1]).toFixed(1));return o;};
  [0,50,100].forEach(p=>{const y=yb(wp*p/100);s+='<line x1="'+L+'" x2="'+(L+PW)+'" y1="'+y+'" y2="'+y+'" stroke="#30363d"/><text x="'+(L-6)+'" y="'+(y+4)+'" text-anchor="end" fill="#8b949e" font-size="11">'+p+'%</text>';});
  const lp=pts(ser);
  s+='<polygon points="'+L+','+B+' '+lp.join(' ')+' '+(L+PW)+','+B+'" fill="rgba(227,179,65,.08)"/>';
  if(sm5&&sp5)s+='<polygon points="'+pts(sp5.serie).concat(pts(sm5.serie).reverse()).join(' ')+'" fill="rgba(227,179,65,.25)"/>';
  s+='<polyline points="'+lp.join(' ')+'" fill="none" stroke="#E3B341" stroke-width="2"/>';
  const im=ser.indexOf(Math.min(...ser)),mx=x(im),my=yb(ser[im]),dir=mx>L+PW-80;
  s+='<circle cx="'+mx.toFixed(1)+'" cy="'+my.toFixed(1)+'" r="4" fill="#E3B341"/><text x="'+(dir?mx-8:mx+8).toFixed(1)+'" y="'+(my+16).toFixed(1)+'" text-anchor="'+(dir?'end':'start')+'" fill="#E3B341" font-size="11">mín. '+Math.round(r.minimo_pct)+'%</text>';
  // eixo do tempo com um passo que nao encavalita etiquetas
  const durMin=n/60,passos=[1,2,5,10,15,20,30,60];
  const pm=passos.find(p=>PW*p/durMin>=70)||60;
  for(let t=0;t<=durMin;t+=pm){const xt=x(t*60);if(xt<=L+PW-16)s+='<text x="'+xt.toFixed(1)+'" y="'+(H-4)+'" text-anchor="middle" fill="#8b949e" font-size="11">'+t+' min</text>';}
  s+='<line id="wCur" x1="0" x2="0" y1="'+T1+'" y2="'+B+'" stroke="#e6edf3" stroke-opacity=".5" visibility="hidden"/>';
  s+='<rect id="wHit" x="'+L+'" y="'+T1+'" width="'+PW+'" height="'+(B-T1)+'" fill="transparent"/>';
  svg.setAttribute('viewBox','0 0 '+W+' '+H);svg.innerHTML=s;geo={L,PW,W,yTip:T2+H2*0.62};}
 function mover(ev){if(!geo)return;const bb=svg.getBoundingClientRect(),px=(ev.clientX-bb.left)*geo.W/bb.width;
  const f=Math.max(0,Math.min(1,(px-geo.L)/geo.PW)),i=Math.round(f*(n-1)),j=Math.round(f*(m-1));
  const cur=document.getElementById('wCur');cur.setAttribute('x1',px);cur.setAttribute('x2',px);cur.setAttribute('visibility','visible');
  const pw=watts[j]!=null?Math.round(sm[j])+' W':'—';
  tip.innerHTML=wMmss(i)+' · <b>'+pw+'</b> · W′ <b>'+Math.round(ser[i]/wp*100)+'%</b> ('+wKj(ser[i])+' kJ)';
  tip.style.display='block';const tw=tip.offsetWidth,lx=px*bb.width/geo.W;
  const pb=tip.parentNode.getBoundingClientRect(),ox=bb.left-pb.left,oy=bb.top-pb.top; // SVG nao tem offsetLeft
  tip.style.left=(ox+Math.max(4,Math.min(bb.width-tw-4,lx+12)))+'px';
  // na parte de baixo do painel do W', que fica vazia: nao tapa os numeros das repeticoes
  tip.style.top=(oy+(geo.yTip*bb.height/300))+'px';}
 svg.onpointermove=mover;svg.onpointerdown=mover;
 svg.onpointerleave=()=>{tip.style.display='none';const c=document.getElementById('wCur');if(c)c.setAttribute('visibility','hidden');};
 if(window.__wRO)window.__wRO.disconnect();
 window.__wRO=new ResizeObserver(graf);window.__wRO.observe(svg);

 const rows=[];let k=0;
 ivs.forEach((v,i)=>{if(v.type!=='WORK'||v.average_watts==null)return;const aq=aqIni.has(v.start_index);if(!aq)k++;
  const s0=Math.min(n-1,v.start_index),e0=Math.min(n-1,v.end_index);
  const b0=ser[s0],b1=ser[e0],mn=Math.min(...ser.slice(s0,e0+1));
  const rec=ivs[i+1]&&ivs[i+1].type==='RECOVERY'?ivs[i+1]:null;
  const got=rec?ser[Math.min(n-1,rec.end_index)]-ser[Math.min(n-1,rec.start_index)]:null;
  rows.push({k:aq?'aquec.':k,aq,v,b1,gasto:Math.max(0,b0-mn),rec,got});});
 const fcr={};((r.classe&&r.classe.reps)||[]).forEach(x=>{if(x.fcr60!=null)fcr[x.ini_s]=x.fcr60;});
 document.getElementById('wReps').innerHTML=rows.map(o=>{const v=o.v,dd=v.average_watts-cp,fim=o.b1/wp*100;
  return '<tr'+(o.aq?' style="color:#8b949e"':'')+'><td>'+o.k+'</td><td class="num">'+wMmss(v.elapsed_time||v.moving_time||0)+'</td><td class="num">'+v.average_watts+' W'+(RUNPACE?pReal(v.average_speed||(v.distance&&v.moving_time?v.distance/v.moving_time:0)):'')+'</td>'
  +'<td class="num" style="color:'+(dd>0?'#F0883E':'#8b949e')+'">'+(dd>0?'+':'')+Math.round(dd)+' W</td>'
  +'<td><span class="wbar" style="width:'+(fim*0.8).toFixed(0)+'px"></span>'+Math.round(fim)+'%</td>'
  +'<td class="num">'+(o.gasto>50?wKj(o.gasto)+' kJ':'—')+'</td>'
  +'<td class="num">'+(dd>0?Math.round(dd*60/wp*100)+'%/min':'—')+'</td>'
  +'<td class="num">'+(o.rec?wMmss(o.rec.elapsed_time||0)+(o.rec.average_watts!=null?' a '+o.rec.average_watts+' W'+(RUNPACE?pReal(o.rec.average_speed):''):''):'—')+'</td>'
  +'<td class="num">'+(o.gasto>50&&o.got!=null?Math.round(o.got/o.gasto*100)+'% do gasto':'—')+'</td>'
  +'<td class="num">'+(fcr[v.start_index]!=null?fcr[v.start_index]+' bpm':'—')+'</td></tr>';}).join('')
  ||'<tr><td colspan="10" class="sub">Sem intervalos de trabalho nesta atividade.</td></tr>';
 const hot=rows.filter(o=>!o.aq&&o.gasto>50&&o.got!=null),pv=document.getElementById('wPrev');
 if(hot.length){const g=hot.reduce((s,o)=>s+o.gasto,0)/hot.length,rc=hot.reduce((s,o)=>s+o.got,0)/hot.length,net=g-rc,left=ser[n-1];
  const mais=net>0?Math.floor(left/net):null;
  pv.style.display='';
  pv.innerHTML=(hot.length===1?'Na única repetição acima do CP gastaste <b>'+wKj(g)+' kJ</b> e recuperaste <b>'+wKj(rc)+' kJ</b> antes da seguinte.'
    :'Nas '+hot.length+' repetições acima do CP gastaste em média <b>'+wKj(g)+' kJ</b> e recuperaste <b>'+wKj(rc)+' kJ</b> antes da seguinte.')
   +(mais==null?'':mais>50?' Ao mesmo ritmo, ficarias muito longe de esgotar o W′.'
    :' Ao mesmo ritmo, aguentarias mais <b>~'+mais+' repetiç'+(mais===1?'ão':'ões')+'</b> antes de esgotar o W′.')
   +(r.minimo_pct>=50?' Este treino ficou longe do limite: para trabalho perto do VO2max, a potência pode subir (ver a calculadora em baixo).':'');}

 const F=r.fontes||[];
 document.getElementById('wFontes').innerHTML=F.map(f=>{const g=100-f.minimo_pct,esg=f.esgotou,cor=esg?'#E0524C':'#E3B341';
  return '<div><div class="t"><span>'+f.nome+' · <b>'+Math.round(f.cp)+' W</b>'+pW(f.cp)+', '+wKj(f.w_prime)+' kJ</span><span style="color:'+(esg?'#E0524C':'#c9d1d9')+'">'
  +(esg?'esgota o W′':'gasta '+Math.round(g)+'%')+' · '+f.kj_acima_cp.toFixed(1).replace('.',',')+' kJ acima</span></div><div class="tr"><i style="width:'+Math.max(1,g).toFixed(1)+'%;background:'+cor+'"></i></div></div>';}).join('')
  ||'<p class="sub">Sem outras fontes de CP e W′ nesta atividade.</p>';
 const av=[];
 if(r.aviso_subestimado)av.push('O modelo chegou a 0 e continuaste acima do CP durante <b>'+wMmss(r.zero_acima_cp_s)+'</b>: o CP ou o W′ estão subestimados.');
 if(F.length>1){const cps=F.map(f=>f.cp),dif=Math.max(...cps)-Math.min(...cps);
  if(dif>=10)av.push('Há <b>'+Math.round(dif)+' W</b> entre o CP mais baixo e o mais alto destas fontes.');
  const esg=F.filter(f=>f.esgotou);
  if(esg.length&&pctMax&&pctMax<90)av.push('Com FC máxima de '+hrTop+' bpm ('+pctMax+'% da tua máxima)'+(rpe?' e RPE '+rpe+'/10':'')+', a sessão não foi exaustiva: '+esg.map(f=>'o CP de '+Math.round(f.cp)+' W').join(' e ')+' não é plausível, porque o W′ teria esgotado.');}
 if(wp>=W_ESC[1])av.push('Um W′ de '+wKj(wp)+' kJ é alto. Um teste de 3 e 12 minutos, feito sempre da mesma forma, confirma o CP e o W′.');
 const ae=document.getElementById('wAviso');
 if(av.length){ae.style.display='';ae.innerHTML=av.join(' ');}

 document.getElementById('wMk').style.left='calc('+(Math.min(40000,wp)/40000*100).toFixed(1)+'% - 2px)';
 document.getElementById('wCls').innerHTML='O teu W′ é <b>'+cls+'</b>: '+wKj(wp)+' kJ'+(jkg?', '+jkg+' J/kg com '+String(kg).replace('.',',')+' kg':'')+'.';
 document.getElementById('wPerfil').innerHTML=wp>=W_ESC[1]
  ?'Com um W′ alto para um CP de '+Math.round(cp)+' W'+pW(cp)+', o teu perfil é de <b>fósforos grandes</b>: aguentas esforços fortes acima do CP, mas cada um custa mais a recuperar e, depois de 3 a 5 esforços máximos, a recuperação fica muito mais lenta.'
  :wp<W_ESC[0]?'Com um W′ pequeno, o teu perfil é de <b>muitos fósforos pequenos</b>: recarregas depressa e repetes muitas vezes, mas cada esforço acima do CP tem pouca margem.'
  :'O teu W′ é <b>intermédio</b>: nem os fósforos grandes de um sprinter, nem os fósforos pequenos de um perfil muito aeróbio.';
 const vo=document.getElementById('wVo2');
 if(hrMax&&hr.length){const dt=n/hr.length,perto=hr.filter(v=>v!=null&&v>=hrMax-10).length*dt;
  vo.innerHTML='<b>'+(perto?wMmss(perto):'0 s')+'</b> com FC acima de '+(hrMax-10)+' bpm. A FC máxima foi '+hrTop+' bpm ('+pctMax+'% da tua máxima)'+(rpe?' e o RPE foi '+rpe+'/10':'')+'.';}
 else vo.textContent='Sem FC ou sem FC máxima nas definições do Intervals.icu.';

 const $=id=>document.getElementById(id);
 function calc(){
  const nn=Math.max(1,Math.min(20,+$('wcN').value||1)),t=Math.max(30,(+$('wcT').value||1)*60),rr=Math.max(0,(+$('wcR').value||0)*60),
   pr=Math.max(0,+$('wcP').value||0),f=Math.max(0,Math.min(.9,(+$('wcF').value||0)/100));
  const P=wAlvo(nn,t,rr,pr,f,cp,wp);
  $('wRes').innerHTML=Math.round(P)+' W'+(paceDeW(P)?' <span class="pc" style="font-size:.6em" title="pace equivalente em plano">'+paceDeW(P)+'/km</span>':'');
  $('wRes2').innerHTML='+'+Math.round(P-cp)+' W acima do CP ('+Math.round(P/cp*100)+'% do CP'+(paceDeW(cp)?', CP '+paceDeW(cp)+'/km':'')+'). Uma só repetição de '+wMmss(t)+' esgota o W′ a '+Math.round(cp+wp/t)+' W'+pW(cp+wp/t)+'.'
   +(RUNPACE?' Pace equivalente em plano: numa subida, para a mesma potência, o pace é mais lento.':'');
  $('wTri').innerHTML=[W_ESC[0],W_ESC[1],wp].map(w=>{const p=wAlvo(nn,t,rr,pr,f,cp,w);
   return '<tr><td>'+wKj(w)+' kJ'+(w===wp?' (o teu)':'')+'</td><td class="num">'+Math.round(p)+' W'+pW(p)+'</td><td class="num">+'+Math.round(p-cp)+' W</td><td class="num">'+Math.round(p/cp*100)+'%</td><td class="num">'+Math.round(cp+w/t)+' W'+pW(cp+w/t)+'</td></tr>';}).join('');}
 $('wCalc').oninput=calc;$('wCalc').onsubmit=e=>e.preventDefault();calc();
}

// Abas da atividade: Sessao (tudo o resto) e Reserva W'. O hash guarda a
// aba, por isso /activity/<id>#w abre logo no W' e o voltar do browser
// funciona. Ao mostrar uma aba dispara-se resize: os graficos que foram
// desenhados escondidos (largura 0) voltam a ser desenhados a largura certa.
function mostrarAba(){
 const w=location.hash==='#w';
 document.getElementById('painelSessao').hidden=w;
 document.getElementById('painelW').hidden=!w;
 [['tabSessao',!w],['tabW',w]].forEach(function(x){const el=document.getElementById(x[0]);
  el.className=x[1]?'on':'';el.setAttribute('aria-selected',x[1]?'true':'false');});
 window.dispatchEvent(new Event('resize'));
}
window.addEventListener('hashchange',mostrarAba);
mostrarAba();

async function load(){
 let d;
 try{d=await fetch('/api/activity/'+AID+'/full').then(r=>r.ok?r.json():Promise.reject(new Error('erro '+r.status)));}
 catch(e){
  document.getElementById('title').textContent='Não foi possível carregar a atividade';
  document.getElementById('subtitle').innerHTML='<span class="erro-box">O Intervals.icu ou o servidor não respondeu ('
   +(e.message==='Failed to fetch'?'sem ligação':e.message)+').<button onclick="location.reload()">Tentar de novo</button></span>';
  return;}
 if(d.error){document.getElementById('title').textContent='Não foi possível carregar a atividade';
  document.getElementById('subtitle').textContent='Resposta do Intervals.icu: '+d.error;return;}
 DATA=d;
 RUNPACE=d.run_pace&&d.run_pace.suficiente?d.run_pace:null;
 const a=d.activity||{},cf=d.custom_fields||{};
 window.__ELAPSED__=a.elapsed_time||a.moving_time||0;
 document.getElementById('title').textContent=a.name||AID;
 document.getElementById('subtitle').textContent=
  dataLegivel(a.start_date_local)+'  ·  '+(a.type||'')+'  ·  '+(a.device_name||a.source||'');

 const cards=[['Duração',Math.round((a.elapsed_time||0)/60)+' min'],
  ['Distância',((a.icu_distance||a.distance||0)/1000).toFixed(1)+' km'],
  ['TL',a.icu_training_load,'Carga de treino (training load) do Intervals.icu'],['NP',(a.icu_weighted_avg_watts||0)+' W'+(paceDeW(a.icu_weighted_avg_watts)?' · '+paceDeW(a.icu_weighted_avg_watts)+'/km eq.':''),'Potência normalizada'],
  ['eFTP da atividade',a.icu_pm_ftp>0?a.icu_pm_ftp+' W':'—'],
  ['FTP configurado',a.icu_ftp>0?a.icu_ftp+' W':'—'],
  ['IF',a.icu_intensity!=null?(a.icu_intensity>3?a.icu_intensity.toFixed(0)+'%':a.icu_intensity.toFixed(2)):'-','Fator de intensidade: NP ÷ FTP'],
  ['FC média',(a.average_heartrate||0)+' bpm'],['FC máx.',(a.max_heartrate||0)+' bpm'],
  ['kJ',Math.round((a.icu_joules||0)/1000)],
  ['kJ do stream',d.kj_stream!=null?Math.round(d.kj_stream):'-'],['W′ (J)',a.icu_pm_w_prime||0],
  ['W′bal mín. (J)',a.icu_max_wbal_depletion||0],
  ['Desacoplamento',(a.decoupling!=null?a.decoupling.toFixed(2):'-')+'%','Variação da relação potência/FC entre a 1.ª e a 2.ª metade. Pouco útil em treinos intervalados.'],
  ['PI',a.polarization_index!=null?a.polarization_index.toFixed(2):'-','Índice de polarização'],
  ['VI',a.icu_variability_index!=null?a.icu_variability_index.toFixed(2):'-','Índice de variabilidade: NP ÷ potência média'],
  ['EF',a.icu_efficiency_factor!=null?a.icu_efficiency_factor.toFixed(2):'-','Fator de eficiência: NP ÷ FC média'],
  ['kJ acima do FTP',((a.icu_joules_above_ftp||0)/1000).toFixed(1),'Valor do Intervals.icu, ainda não confirmado']];
 // Os 5 que respondem a "como correu" ficam à vista; o resto fica em "Mais métricas".
 const PRIM=['Duração','NP','TL','IF','FC média'];
 const tile=c=>'<div class="card"'+(c[2]?' title="'+c[2]+'"':'')+'><div class="label">'+c[0]+(c[2]?' <span class="q" aria-hidden="true">?</span>':'')+'</div><div class="value">'+(c[1]==null?'-':c[1])+'</div></div>';
 document.getElementById('cards').innerHTML=PRIM.map(n=>cards.find(c=>c[0]===n)).filter(Boolean).map(tile).join('');
 document.getElementById('cards2').innerHTML=cards.filter(c=>PRIM.indexOf(c[0])<0).map(tile).join('');

 STREAMS=d.streams||{};
 META=d.stream_meta||[];
 // reservas W' e M': o W' precisa so' de potencia, CP e W'; o M' precisa
 // de SmO2 e so' existe nas sessoes com Moxy
 try{
  const rb=await fetch('/api/activity/'+AID+'/reservas').then(r=>r.json());
  if(rb && rb.status==='ok'){
   // O drawSeries estica CADA serie por i/(n-1) sobre a mesma largura.
   // Se a reserva tiver comprimento diferente do stream de potencia, fica
   // deslocada no tempo -- e' isso que faz o W' entrar errado no grafico.
   // Ajusta-se ao comprimento de referencia antes de entrar.
   const nRef = Math.max.apply(null,
     Object.keys(STREAMS).map(k=>STREAMS[k].length).concat([0]));
   function ajustar(v, n){
    if(!n || v.length===n) return v.slice();
    const out=[];
    for(let i=0;i<n;i++){
     const p=(v.length-1)*i/(n-1);
     const a=Math.floor(p), b=Math.min(v.length-1, a+1), f=p-a;
     const va=v[a], vb=v[b];
     out.push((typeof va==='number' && typeof vb==='number')
              ? va+(vb-va)*f : (typeof va==='number'?va:null));
    }
    return out;
   }
   ['wprime','mprime'].forEach(function(k){
    const r=(rb.reservas||{})[k];
    if(r && r.ok && (r.serie||[]).length){
     STREAMS[k]=ajustar(r.serie, nRef);
     META.push({key:k, label:k, type:k, plotted:true,
                sensor_name:(k==='wprime'?"W′ restante":"M' restante"),
                points:r.serie.length});
    }
   });
   window.__RESERVAS__=rb.reservas||{};
   try{desenharWprime(rb.reservas&&rb.reservas.wprime,a,d,rb.cp_info);}catch(e){console.error('W′',e);}
   try{desenharClasse(rb.reservas&&rb.reservas.wprime&&rb.reservas.wprime.classe,a);}catch(e){console.error('classe',e);}
  }
 }catch(e){ window.__RESERVAS_ERRO__=String(e); }
 STREAMS_ORIG={};
 Object.keys(STREAMS).forEach(k=>{STREAMS_ORIG[k]=STREAMS[k].slice();});
 carregarDFA();
 const names=Object.keys(STREAMS);
 const nirsKeys=META.filter(m=>NIRS.indexOf(m.type)!==-1&&m.plotted).map(m=>m.key);
 // Os canais NIRS deixam de ser excluídos do gráfico principal: têm
 // secção própria, mas poder pô-los ao lado dos watts e da FC é
 // precisamente o que permite ver a resposta ao esforço no mesmo eixo
 // de tempo. Continuam a aparecer também na secção NIRS.
 const mainKeys=names.slice();

 document.getElementById('streamPills').innerHTML=META.map(function(m){
  const t=m.sensor_name?(m.type+' - '+m.sensor_name):m.key;
  return '<span class="pill'+(m.custom?' custom':'')+'"'+(m.plotted?'':' style="opacity:.45"')+
   ' title="'+(m.points||0)+' pontos">'+t+'</span>';}).join('')||'<span class="sub">nenhum</span>';

 // grafico principal
 mainKeys.forEach(k=>{ACTIVE[k]=(k==='watts'||k==='heartrate');});
 document.getElementById('toggles').innerHTML=mainKeys.map(function(k){
  const m=metaOf(k);
  return '<label class="'+(m.custom?'custom':'')+'"><input type="checkbox" data-k="'+k+'" '+
   (ACTIVE[k]?'checked':'')+'> '+(m.sensor_name||k)+'</label>';}).join('');
 document.querySelectorAll('#toggles input').forEach(cb=>cb.onchange=function(){
  ACTIVE[cb.dataset.k]=cb.checked;updLegend();drawChart();});
 function updLegend(){document.getElementById('legend').innerHTML=mainKeys.filter(k=>ACTIVE[k])
  .map(k=>'<span><i style="background:'+color(k)+'"></i>'+(metaOf(k).sensor_name||k)+'</span>').join('');}
 updLegend();drawChart();

 // grafico NIRS
 if(nirsKeys.length){
  document.getElementById('nirsSection').style.display='';
  nirsKeys.forEach(k=>{NACTIVE[k]=(metaOf(k).type==='smo2'||metaOf(k).type==='thb');});
  document.getElementById('nirsToggles').innerHTML=nirsKeys.map(function(k){
   const m=metaOf(k);
   return '<label class="'+(m.custom?'custom':'')+'"><input type="checkbox" data-k="'+k+'" '+
    (NACTIVE[k]?'checked':'')+'> '+(m.sensor_name||k)+'</label>';}).join('');
  document.querySelectorAll('#nirsToggles input').forEach(cb=>cb.onchange=function(){
   NACTIVE[cb.dataset.k]=cb.checked;updNirsLegend();drawNirs();});
  function updNirsLegend(){document.getElementById('nirsLegend').innerHTML=nirsKeys.filter(k=>NACTIVE[k])
   .map(k=>'<span><i style="background:'+color(k)+'"></i>'+(metaOf(k).sensor_name||k)+'</span>').join('');}
  updNirsLegend();drawNirs();
  // estatisticas por canal
  document.getElementById('nirsCards').innerHTML=nirsKeys.map(function(k){
   const v=STREAMS[k].filter(x=>typeof x==='number');
   if(!v.length)return '';
   const mn=Math.min.apply(null,v),mx=Math.max.apply(null,v);
   const avg=v.reduce((s,x)=>s+x,0)/v.length;
   const m=metaOf(k);
   return '<div class="card"><div class="label">'+(m.sensor_name||k)+'</div>'+
    '<div class="value">'+avg.toFixed(1)+'</div>'+
    '<div class="label" style="margin-top:4px">min '+mn.toFixed(1)+' · max '+mx.toFixed(1)+
    ' · amp '+(mx-mn).toFixed(1)+'</div></div>';}).join('');
 }

 const pvh=d.power_vs_hr||{};
 document.getElementById('pvhLegend').innerHTML=
  '<span><i style="background:#5DADE2"></i>Potência</span><span><i style="background:#E74C3C"></i>FC</span>'+
  (pvh.decoupling!=null?'<span title="Variação da relação potência/FC entre a 1.ª e a 2.ª metade">Desacoplamento '+pvh.decoupling.toFixed(2)+'%</span>':'')+
  (pvh.powerHr!=null?'<span>Potência/FC '+pvh.powerHr.toFixed(3)+'</span>':'')+
  (pvh.powerHrFirst!=null?'<span>1.ª metade '+pvh.powerHrFirst.toFixed(3)+'</span>':'')+
  (pvh.powerHrSecond!=null?'<span>2.ª metade '+pvh.powerHrSecond.toFixed(3)+'</span>':'')+
  (pvh.hrLag!=null?'<span title="Quanto tempo a FC demora a acompanhar a potência">Atraso da FC '+pvh.hrLag+' s</span>':'');
 drawPvH(pvh);

 const pc=d.power_curve||{};
 document.getElementById('pcLegend').innerHTML='<span><i style="background:#5DADE2"></i>MMP (escala log)</span>'+
  (pc.vo2max_5m!=null?'<span>VO2max 5m '+pc.vo2max_5m.toFixed(1)+'</span>':'')+
  (pc.compound_score_5m!=null?'<span>Compound score '+Math.round(pc.compound_score_5m)+'</span>':'');
 drawPowerCurve(pc);

 drawHist('phist',d.power_histogram,'#5DADE2','watts');
 drawHist('hhist',d.hr_histogram,'#E74C3C','heartrate');
 drawZones(a);

 const cfKeys=Object.keys(cf).sort();
 document.getElementById('cfCount').textContent=cfKeys.length+' campos definidos por ti';
 document.getElementById('customkv').innerHTML=cfKeys.map(k=>
  '<div><span class="k">'+k+'</span><span class="v cf">'+fmtv(cf[k])+'</span></div>').join('');

 const ivs=(d.intervals&&(d.intervals.icu_intervals||d.intervals))||[];
 // corrida: pace real de cada volta ao lado da potencia
 const eCorrida=(d.activity||{})._type_norm==='Run';
 if(eCorrida&&Array.isArray(ivs))ivs.forEach(iv=>{const v=iv.average_speed||(iv.distance&&iv.moving_time?iv.distance/iv.moving_time:0);iv.pace_col=paceTxt(v)||null;});
 if(Array.isArray(ivs)&&ivs.length){
  // Carregar RPE existentes antes de renderizar a tabela
  fetch('/api/activity/'+AID+'/interval_rpe').then(r=>r.json()).then(function(rpeData){
   const rpeMap={};
   ((rpeData||{}).intervals||[]).forEach(function(iv){
    rpeMap[String(iv.start_time)]=iv.rpe; // 0=apagado, 1-10=valor
   });
   // Aviso quando RPE vem de snapshot de ID anterior (atividade reimportada)
   if((rpeData||{}).fonte==='snapshot_legado'){
    const box=document.getElementById('mxSalvarStatus');
    if(box) box.innerHTML='<span style="color:#F0883E;">⚠ '+(rpeData.aviso||'RPE recuperado de snapshot anterior.')
     +' <a href="#" onclick="mxSalvarAtividade();return false;" style="color:#5DADE2;">Guardar agora</a></span>';
   }

   const cols=['label','type','rpe_col','start_time','elapsed_time','distance','average_watts','max_watts',
    'weighted_average_watts','average_heartrate','max_heartrate','average_cadence','intensity','joules','decoupling'].filter(c=>c!=='pace_col');
   if(eCorrida)cols.splice(cols.indexOf('distance')+1,0,'pace_col');
   document.getElementById('ivHead').innerHTML=cols.map(function(c){
    if(c==='rpe_col') return '<th style="color:#5DADE2;" title="Esforço percebido, 1 a 10. Grava ao sair do campo.">RPE</th>';
    return '<th>'+(COL_IV[c]||c)+'</th>';
   }).join('');
   document.getElementById('ivBody').innerHTML=ivs.map(function(iv,idx){
    return '<tr>'+cols.map(function(c){
     if(c==='rpe_col'){
      const st=String(iv.start_time);
      const rpeStored=rpeMap[st]; // undefined=sem linha; 0=apagado; 1-10=valor
      const rpeVal=(rpeStored===undefined||rpeStored===0)?'':(rpeStored);
      return '<td style="text-align:center;padding:2px;">'
       +'<input type="number" min="0" max="10" step="any" '
       +'value="'+rpeVal+'" '
       +'style="width:44px;background:#0d1117;border:1px solid #30363d;'
       +'color:#c9d1d9;border-radius:4px;padding:2px 4px;text-align:center;" '
       +'data-start="'+iv.start_time+'" '
       +'data-type="'+(iv.type||'')+'" '
       +'data-elapsed="'+(iv.elapsed_time||'')+'" '
       +'oninput="this.dataset.dirty=\'1\'" '
       +'onblur="mxSalvarRpe(this)" '
       +'onkeydown="if(event.key===\'Enter\'){event.preventDefault();this.blur();}" '
       +'/></td>';
     }
     return '<td class="num">'+celIv(c,iv[c])+'</td>';
    }).join('')+'</tr>';
   }).join('');
  }).catch(function(){
   // fallback sem RPE se o endpoint falhar
   const cols=['label','type','start_time','elapsed_time','distance','average_watts','max_watts',
    'weighted_average_watts','average_heartrate','max_heartrate','average_cadence','intensity','joules','decoupling'].filter(c=>c!=='pace_col');
   if(eCorrida)cols.splice(cols.indexOf('distance')+1,0,'pace_col');
   document.getElementById('ivHead').innerHTML=cols.map(c=>'<th>'+(COL_IV[c]||c)+'</th>').join('');
   document.getElementById('ivBody').innerHTML=ivs.map(iv=>'<tr>'+cols.map(function(c){
    return '<td class="num">'+celIv(c,iv[c])+'</td>';
   }).join('')+'</tr>').join('');
  });
 } else document.getElementById('ivBody').innerHTML='<tr><td class="loading">Esta sessão não tem intervalos.</td></tr>';


 document.getElementById('rawkv').innerHTML=Object.keys(a).sort()
  .filter(k=>!(k in cf)&&a[k]!=null).map(k=>'<div><span class="k">'+k+'</span><span class="v">'+fmtv(a[k])+'</span></div>').join('');
}
window.addEventListener('resize',function(){
 if(!DATA)return;drawChart();
 if(Object.keys(NACTIVE).length)drawNirs();
 drawPvH(DATA.power_vs_hr||{});drawPowerCurve(DATA.power_curve||{});
 if(document.getElementById('dfaSection').style.display!=='none') desenharDFA();
 drawHist('phist',DATA.power_histogram,'#5DADE2','watts');drawHist('hhist',DATA.hr_histogram,'#E74C3C','heartrate');});

// Escolha do atleta entre laps automaticos (deteccao do stream de
// potencia) ou sincronizados com a Intervals.icu (icu_intervals). Fica
// gravado por actividade ate' o atleta escolher o outro.
function _pintarBotoesModo(modoActivo){
 const btns={automatico:'btnBlocosAuto', sincronizado:'btnBlocosSync'};
 Object.keys(btns).forEach(function(k){
  const b=document.getElementById(btns[k]);
  if(!b) return;
  if(k===modoActivo){
   b.style.background='#1c2331'; b.style.borderColor='#5DADE2'; b.style.color='#5DADE2';
  } else {
   b.style.background='#161b22'; b.style.borderColor='#30363d'; b.style.color='#8b949e';
  }
 });
}

// Salva o RPE de um intervalo ao sair do campo (blur/Enter).
// Usa activity_interval_rpe como fonte de verdade.
// rpe vazio → grava 0 (apagado explicitamente, impede fallback para moxy_rpe legado).
// rpe 1-10  → grava o valor.
function mxSalvarRpe(input){
 if(!input.dataset.dirty) return; // campo não foi editado — ignorar
 input.dataset.dirty='';
 const st=parseFloat(input.dataset.start);
 if(isNaN(st)) return;
 const raw=input.value.trim();
 // Campo vazio = no-op: nao apaga RPE existente (nao ha exclusao nesta etapa).
 if(raw===''){ input.style.borderColor='#30363d'; return; }
 let rpe=0;
 if(raw!==''){
  rpe=parseFloat(raw);
  if(isNaN(rpe)||rpe<1||rpe>10){
   input.style.borderColor='#E74C3C';
   setTimeout(function(){input.style.borderColor='#30363d';},1500);
   return;
  }
 }
 input.style.borderColor='#F4D03F'; // a gravar
 fetch('/api/activity/'+AID+'/interval_rpe',{
  method:'POST',
  headers:{'Content-Type':'application/json'},
  body:JSON.stringify({intervals:[{
   start_time:st,
   interval_type:input.dataset.type||null,
   elapsed_time:input.dataset.elapsed?parseFloat(input.dataset.elapsed):null,
   rpe:rpe
  }]})
 }).then(r=>r.json()).then(function(d){
  if(d.status==='ok'||d.status==='gravado_sem_upload'){
   input.style.borderColor='#3FB950';
   input.value=rpe===0?'':String(rpe);
   // Se o upload para o Drive falhou, mostrar botão de download do DB
   if(d.status==='gravado_sem_upload'){
    dbDownloadMostrarBadge('RPE gravado localmente — Drive indisponível. Baixe o DB e faça upload manual para o Google Drive.');
   }
   setTimeout(function(){input.style.borderColor='#30363d';},1800);
  } else {
   input.style.borderColor='#E74C3C';
   console.error('[mxSalvarRpe]',d.mensagem);
   setTimeout(function(){input.style.borderColor='#30363d';},2500);
  }
 }).catch(function(e){
  input.style.borderColor='#E74C3C';
  console.error('[mxSalvarRpe] rede:',e.message);
  setTimeout(function(){input.style.borderColor='#30363d';},2500);
 });
}

// ── Badge de download do DB ───────────────────────────────────────────────
// Aparece sempre que um dado é gravado localmente mas o upload Drive falhou.
// Persiste na página até ser descartado ou o utilizador fizer o download.

// ── Salvar snapshot completo da atividade no DB ───────────────────────────
// Grava: metadados + icu_intervals + RPE por intervalo em activity_snapshot.
// Chama /api/activity/<AID>/salvar-snapshot (POST).
function mxSalvarAtividade(){
 const st=document.getElementById('mxSalvarStatus');
 if(st) st.textContent='a recolher dados…';

 // 1. Recolher RPE actuais da tabela (inputs na página)
 const rpeIntervalos={};
 document.querySelectorAll('#ivBody input[data-start]').forEach(function(inp){
  const v=inp.value.trim();
  if(v&&v!=='') rpeIntervalos[inp.dataset.start]=parseFloat(v);
 });

 // 2. Recolher icu_intervals da variável DATA (carregada por load())
 const ivs=(DATA&&DATA.intervals&&(DATA.intervals.icu_intervals||DATA.intervals))||[];
 const ivsLimpo=(ivs||[]).map(function(iv){
  return {
   label:iv.label, type:iv.type, start_time:iv.start_time,
   elapsed_time:iv.elapsed_time, distance:iv.distance,
   average_watts:iv.average_watts, max_watts:iv.max_watts,
   average_heartrate:iv.average_heartrate, max_heartrate:iv.max_heartrate,
   average_cadence:iv.average_cadence, intensity:iv.intensity,
  };
 });

 // 3. Metadados da actividade
 const a=(DATA&&DATA.activity)||{};
 const payload={
  nome: a.name||'',
  data: (a.start_date_local||a.start_date||'').slice(0,10),
  modalidade: a._type_norm||a.type||'',
  elapsed_time: a.elapsed_time||a.moving_time||null,
  avg_watts: a.average_watts||a.icu_weighted_avg_watts||null,
  avg_hr: a.average_heartrate||null,
  rpe_sessao: a.perceived_exertion||null,
  z1_sec: a.z1_sec||null,
  z2_sec: a.z2_sec||null,
  z3_sec: a.z3_sec||null,
  icu_intervals: ivsLimpo,
  rpe_intervalos: rpeIntervalos,
 };

 if(st) st.textContent='a gravar…';
 fetch('/api/activity/'+AID+'/salvar-snapshot',{
  method:'POST',
  headers:{'Content-Type':'application/json'},
  body:JSON.stringify(payload)
 }).then(r=>r.json()).then(function(d){
  if(d.status==='ok'){
   if(st) st.textContent='✓ Dados gravados e sincronizados com o Drive.';
   setTimeout(function(){if(st) st.textContent='';},4000);
  } else if(d.status==='gravado_sem_upload'){
   if(st) st.textContent='✓ Dados gravados localmente (Drive indisponível).';
   dbDownloadMostrarBadge('Dados da atividade gravados no DB local. Baixe o DB e faça upload para o Google Drive.');
  } else {
   if(st) st.textContent='Erro: '+(d.mensagem||'?');
  }
 }).catch(function(e){
  if(st) st.textContent='Erro de rede: '+e.message;
 });
}

function dbDownloadFechar(){
 const b=document.getElementById('_dbDownloadBadge');
 if(b) b.remove();
}

function dbDownloadMostrarBadge(msg){
 let badge = document.getElementById('_dbDownloadBadge');
 if(!badge){
  badge = document.createElement('div');
  badge.id = '_dbDownloadBadge';
  badge.style.cssText = [
   'position:fixed;bottom:18px;right:18px;z-index:9999',
   'background:#1c2331;border:1px solid #F0883E;border-radius:8px',
   'padding:12px 16px;max-width:360px;font-size:12px;color:#c9d1d9',
   'box-shadow:0 4px 20px #0008'
  ].join(';');
  document.body.appendChild(badge);
 }
 badge.innerHTML = '<div style="color:#F0883E;font-weight:600;margin-bottom:6px;">⚠ Dados gravados localmente</div>'
  +'<div style="font-size:11px;color:#8b949e;margin-bottom:10px;">'+(msg||'O DB está em /tmp — efémero. Faça download e upload manual para o Google Drive.')+'</div>'
  +'<div style="display:flex;gap:8px;flex-wrap:wrap;">'
  +'<a href="/api/admin/download-db" download="perfil_historico.db" '
  +'style="padding:6px 14px;background:#1c2331;border:1px solid #F0883E;color:#F0883E;'
  +'border-radius:6px;font-size:12px;text-decoration:none;font-weight:600;">'
  +'⬇ Baixar perfil_historico.db</a>'
  +'<a href="/admin/db" target="_blank" '
  +'style="padding:6px 12px;background:#1c2331;border:1px solid #30363d;color:#8b949e;'
  +'border-radius:6px;font-size:11px;text-decoration:none;">'
  +'📊 Ver estado</a>'
  +'<button onclick="dbDownloadFechar()" '
  +'style="padding:6px 10px;background:none;border:1px solid #30363d;color:#8b949e;'
  +'border-radius:6px;font-size:11px;cursor:pointer;">Fechar</button>'
  +'</div>';
}

function carregarModoBlocos(){
 fetch('/api/moxy/modo_blocos/'+AID).then(r=>r.json()).then(function(d){
  if(d.status!=='ok') return;
  _pintarBotoesModo(d.modo);
  const info=document.getElementById('modoBlocosInfo');
  if(!info) return;
  info.textContent = d.explicito
   ? (d.modo==='sincronizado'
      ? 'A usar os intervalos da Intervals.icu (escolha gravada em '+d.gravado_em+').'
      : 'A usar deteção automática do stream de potência (escolha gravada em '+d.gravado_em+').')
   : 'Automático por omissão — tenta os intervalos da Intervals.icu primeiro, só deteta do stream se aqueles falharem.';
 }).catch(function(){});
}

function mudarModoBlocos(modo){
 fetch('/api/moxy/modo_blocos/'+AID, {
  method:'POST', headers:{'Content-Type':'application/json'},
  body: JSON.stringify({modo: modo})
 }).then(r=>r.json()).then(function(d){
  if(d.status!=='ok'){
   const i0=document.getElementById('modoBlocosInfo');
   if(i0) i0.innerHTML='<span class="erro-box">Não foi possível guardar a escolha'+(d.mensagem?' ('+d.mensagem+')':'')+'. Tenta de novo.</span>';
   return;
  }
  _pintarBotoesModo(d.modo);
  const info=document.getElementById('modoBlocosInfo');
  if(info) info.textContent = 'Escolha gravada — a recarregar os intervalos…';
  // recarrega a pagina para os intervalos e qualquer analise Moxy
  // reflectirem a escolha nova
  setTimeout(function(){ location.reload(); }, 400);
 }).catch(function(){
  const i0=document.getElementById('modoBlocosInfo');
  if(i0) i0.innerHTML='<span class="erro-box">Sem ligação ao servidor: a escolha não foi guardada. Tenta de novo.</span>';
 });
}

carregarModoBlocos();
load();
"""


def render(activity_id):
    return page(f'Atividade {activity_id}', SLUG,
                BODY.replace('__AID__', activity_id),
                JS.replace('__AID__', activity_id))
