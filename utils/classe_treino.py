"""
CLASSE_TREINO.PY — Que tipo de treino foi, pelo W', pela estrutura e pelo RPE

Criterios tirados da conversa com Alex Welburn (That Triathlon Show 728):

  - o objetivo da sessao decide quanto do W' se gasta: quase nada, um
    pouco varias vezes, ate perto do fim, ou tudo;
  - esvaziar o W' leva ao VO2max; sem analisador de gases usa-se a FC a
    5-10 bpm da maxima;
  - uma saida "de resistencia" em que se gasta acima do CP varias vezes o
    W' ja' foi intensidade mista;
  - o RPE conta tanto como os watts, e serve para ver se o modelo descreve
    o atleta naquele dia;
  - quando as repeticoes nao saem, ver a recuperacao, a fadiga e o
    aquecimento antes de baixar os watts.

O aquecimento padrao (a escada fixa de aquecimento_analyzer.PROTOCOLOS)
nunca conta para a classe: e' igual em todas as sessoes e diria sempre
"treino leve".

A duracao do descanso NAO entra na classe. Descansos longos antes de
blocos fortes de VO2max sao uma escolha valida; o que decide e' o que o
bloco fez ao W' e a' FC.
"""

from statistics import median, pstdev

CLASSES = (
    'Resistência',
    'Resistência com picos',
    'Tempo',
    'Limiar',
    'Limiar alto',
    'VO2max',
    'VO2max intermitente',
    'Sprints / anaeróbio',
    'Máximo / teste',
    'Técnica / cadência',
    'Recuperação',
)

# FC "perto da maxima" (Welburn: 5-10 bpm)
FC_PERTO_DA_MAX_BPM = 10


def _escada_do_aquecimento(work, modalidade):
    """Indices (em `work`) dos blocos do aquecimento padrao, ou []."""
    try:
        import aquecimento_analyzer as aq
    except ImportError:
        return [], None
    proto = aq.PROTOCOLOS.get(modalidade)
    if not proto or not work:
        return [], None
    linhas = []
    for i, w in enumerate(work):
        rec = w.get('_rec')
        linhas.append({'watts_medio': w.get('average_watts'),
                       'dur_work_s': w['_dur'],
                       'dur_rec_s': rec['_dur'] if rec else None})
    an = aq.AquecimentoAnalyzer()
    achado = an._procurar_escada(linhas, proto['watts'], proto['tol'],
                                 proto.get('min_blocos', len(proto['watts'])))
    if not achado:
        return [], None
    idx, alvos = achado
    return idx, alvos


# Parado: a mesma potencia repetida >= PARADO_S segundos. O PM5 (Row,
# Ski) mantem o ultimo valor quando se para de puxar; na Bike conta a
# potencia abaixo de 30% do CP (roda livre).
PARADO_S = 6


def _mascara_parado(watts, cp, segura=True):
    n = len(watts)
    par = [False] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and watts[j + 1] == watts[i]:
            j += 1
        v = watts[i]
        if (segura and j - i + 1 >= PARADO_S) or (isinstance(v, (int, float)) and v < 0.3 * cp
                                     and j - i + 1 >= 3) or v is None:
            for k in range(i, j + 1):
                par[k] = True
        i = j + 1
    return par


def normalizar_intervalos(watts, intervalos, cp, modalidade=None):
    """Corrige os intervalos da Intervals.icu antes de classificar.

    1. Voltas todas marcadas como WORK (sem RECOVERY): uma volta em que se
       esteve parado mais de metade do tempo passa a RECOVERY.
    2. Varias repeticoes curtas juntas num so' bloco (30/15 lido como um
       bloco de 6 min): parte-se o bloco pelos momentos parado.
    Devolve (intervalos, [notas]).
    """
    ivs = [dict(v) for v in (intervalos or []) if isinstance(v, dict)]
    if not watts or not ivs or not cp:
        return ivs, []
    # so' os ergometros Concept2 seguram o ultimo valor; na Bike em modo
    # ERG a potencia pode repetir-se a pedalar, por isso la' conta so' a
    # potencia baixa (roda livre)
    par = _mascara_parado(watts, cp, segura=modalidade in ('Row', 'Ski'))
    n = len(watts)
    notas = []

    def frac(s, e):
        e = min(n, e)
        return sum(par[s:e]) / max(1, e - s)

    # uma volta "de trabalho" em que se esteve parado mais de 60% do tempo
    # e' descanso, haja ou nao outras voltas marcadas como RECOVERY
    if True:
        k = 0
        for v in ivs:
            s, e = v.get('start_index'), v.get('end_index')
            if v.get('type') == 'WORK' and s is not None and e is not None \
                    and frac(s, e) >= 0.6:
                v['type'] = 'RECOVERY'
                k += 1
        if k:
            notas.append(f'{k} voltas marcadas como trabalho eram descanso '
                         '(potência parada): contadas como recuperação')

    out = []
    for v in ivs:
        s, e = v.get('start_index'), v.get('end_index')
        if v.get('type') != 'WORK' or s is None or e is None or e - s < 120:
            out.append(v)
            continue
        e = min(n, e)
        segs, i = [], s
        while i < e:
            j = i
            while j < e and par[j] == par[i]:
                j += 1
            segs.append((par[i], i, j))
            i = j
        on = [(a, b) for p, a, b in segs if not p and b - a >= 5]
        off = [(a, b) for p, a, b in segs if p and b - a >= PARADO_S]
        if len(on) >= 4 and len(off) >= 3:
            durs = sorted(b - a for a, b in on)
            med = durs[len(durs) // 2]
            if med <= 90 and all(0.5 * med <= d <= 1.6 * med for d in durs[1:-1]):
                for k, (a, b) in enumerate(on):
                    ws = [x for x in watts[a:b] if isinstance(x, (int, float))]
                    out.append({'type': 'WORK', 'start_index': a, 'end_index': b,
                                'average_watts': round(sum(ws) / len(ws)) if ws else None,
                                'elapsed_time': b - a})
                    fim = on[k + 1][0] if k + 1 < len(on) else e
                    if fim > b:
                        wr = [x for x in watts[b:fim] if isinstance(x, (int, float))]
                        out.append({'type': 'RECOVERY', 'start_index': b, 'end_index': fim,
                                    'average_watts': round(sum(wr) / len(wr)) if wr else None,
                                    'elapsed_time': fim - b})
                notas.append(f'Um bloco de {_mmss(e - s)} tinha {len(on)} repetições '
                             f'de ~{_mmss(med)} juntas: separadas pela potência')
                continue
        out.append(v)
    return out, notas


def _dur(iv):
    s, e = iv.get('start_index'), iv.get('end_index')
    if s is not None and e is not None and e > s:
        return float(e - s)
    return float(iv.get('elapsed_time') or iv.get('moving_time') or 0)


def _media(vs):
    vs = [v for v in vs if isinstance(v, (int, float))]
    return sum(vs) / len(vs) if vs else None


def _nivel_rpe(rpe):
    if rpe is None:
        return None
    if rpe <= 4:
        return 0      # leve
    if rpe <= 6:
        return 1      # moderado
    if rpe <= 8:
        return 2      # duro
    return 3          # maximo


NOMES_NIVEL = ('leve', 'moderado', 'duro', 'máximo')


def _nivel_wprime(minimo_pct, kj_rel, perto_max_s):
    """Quanto a sessao pesou pelo W' (e pela FC perto da maxima)."""
    if minimo_pct is None:
        return None
    if minimo_pct <= 30:
        n = 3
    elif minimo_pct <= 70:
        n = 2
    elif minimo_pct <= 90 or kj_rel >= 0.5:
        n = 1
    else:
        n = 0
    # gastar acima do CP varias vezes o W' e' pesado mesmo sem descer muito
    if kj_rel >= 1.0:
        n = max(n, 2)
    if perto_max_s and perto_max_s >= 60:
        n = max(n, 2)
    return n


def analisar(watts, hr, intervalos, serie_wprime, cp, wp, modalidade,
             fc_max=None, rpe=None, sensacao=None, kj_acima_cp=None,
             zero_acima_cp_s=0, historico_aquecimento=None):
    """Classe da sessao, leitura do RPE e sinais de que algo correu mal.

    watts, hr          streams a 1 amostra por segundo (indices dos intervalos)
    intervalos         icu_intervals da atividade
    serie_wprime       W' restante (J), mesmo indice
    historico_aquecimento  {watts_alvo: [fc_media, ...]} de sessoes anteriores
    """
    n = len(serie_wprime or [])
    if not n or not cp or not wp:
        return {'ok': False, 'motivo': 'sem W′'}
    ser = serie_wprime

    intervalos, notas_iv = normalizar_intervalos(watts, intervalos, cp, modalidade)
    ivs = [dict(v) for v in (intervalos or [])
           if isinstance(v, dict) and v.get('start_index') is not None
           and v.get('end_index') is not None]
    for v in ivs:
        v['_dur'] = _dur(v)
    work = []
    for i, v in enumerate(ivs):
        if v.get('type') == 'WORK' and v.get('average_watts') is not None:
            nxt = ivs[i + 1] if i + 1 < len(ivs) else None
            v['_rec'] = nxt if nxt and nxt.get('type') == 'RECOVERY' else None
            work.append(v)

    idx_aq, alvos_aq = _escada_do_aquecimento(work, modalidade)
    aq_set = set(idx_aq)

    def _fc(s, e):
        return [x for x in (hr or [])[s:e] if isinstance(x, (int, float)) and x > 0]

    reps, aquec = [], []
    k = 0
    for i, v in enumerate(work):
        s, e = min(n - 1, v['start_index']), min(n - 1, v['end_index'])
        fcs = _fc(s, e + 1)
        rec = v.get('_rec')
        d = {
            'ini_s': v['start_index'], 'fim_s': v['end_index'],
            'dur_s': int(v['_dur']), 'watts': v['average_watts'],
            'pct_cp': round(v['average_watts'] / cp * 100),
            'fc_max': max(fcs) if fcs else None,
            'fc_media': round(_media(fcs)) if fcs else None,
            'wp_ini_pct': round(ser[s] / wp * 100),
            'wp_fim_pct': round(ser[e] / wp * 100),
            'wp_min_pct': round(min(ser[s:e + 1]) / wp * 100),
            'rec_s': int(rec['_dur']) if rec else None,
            'rec_w': rec.get('average_watts') if rec else None,
        }
        if i in aq_set:
            d['aquecimento'] = True
            d['alvo'] = alvos_aq[idx_aq.index(i)]
            aquec.append(d)
        else:
            k += 1
            d['n'] = k
            reps.append(d)

    minimo_pct = round(min(ser) / wp * 100, 1)
    kj = kj_acima_cp if kj_acima_cp is not None else 0.0
    kj_rel = kj * 1000 / wp
    fcs_all = [x for x in (hr or []) if isinstance(x, (int, float)) and x > 0]
    fc_top = max(fcs_all) if fcs_all else None
    perto_max_s = (sum(1 for x in fcs_all if x >= fc_max - FC_PERTO_DA_MAX_BPM)
                   if fc_max and fcs_all else 0)

    classe, segunda, motivos = _classificar(reps, cp, wp, minimo_pct, kj,
                                            kj_rel, fc_max, perto_max_s)
    rpe_txt = _ler_rpe(rpe, sensacao, minimo_pct, kj_rel, perto_max_s,
                       classe, fc_max, fc_top)
    sinais = _sinais(reps, aquec, cp, wp, minimo_pct, zero_acima_cp_s,
                     historico_aquecimento, rpe_txt)

    return {
        'ok': True,
        'classe': classe, 'segunda': segunda, 'motivos': motivos,
        'reps': reps, 'aquecimento': aquec,
        'minimo_pct': minimo_pct, 'kj_acima_cp': round(kj, 2),
        'kj_relativo': round(kj_rel, 2),
        'fc_perto_max_s': perto_max_s, 'fc_max_sessao': fc_top,
        'rpe': rpe_txt, 'sinais': sinais, 'notas_intervalos': notas_iv,
        # os intervalos ja' corrigidos, para o grafico e a tabela usarem os
        # mesmos blocos que a classe (so' quando houve correcao)
        'intervalos': ([{k: v.get(k) for k in ('type', 'start_index', 'end_index',
                                              'average_watts')}
                        | {'elapsed_time': int(_dur(v))} for v in ivs]
                       if notas_iv else None),
    }


def _mmss(s):
    s = int(round(s or 0))
    return f'{s // 60}:{s % 60:02d}'


def _kj(x):
    return f'{x:.1f}'.replace('.', ',')


def _classificar(reps, cp, wp, minimo_pct, kj, kj_rel, fc_max, perto_max_s):
    """(classe, segunda classe ou None, [motivos])."""
    fortes = [r for r in reps if r['pct_cp'] >= 88]
    motivos = []

    tempo = [r for r in reps if 75 <= r['pct_cp'] < 88 and r['dur_s'] >= 480]
    if not fortes and tempo:
        motivos.append(f'{len(tempo)} bloco{"s" if len(tempo) > 1 else ""} de '
                       f'~{_mmss(median(r["dur_s"] for r in tempo))} a '
                       f'{min(r["pct_cp"] for r in tempo)}–{max(r["pct_cp"] for r in tempo)}% '
                       f'do CP ({round(cp)} W): abaixo do limiar, acima da resistência')
        motivos.append(f'O W′ ficou em {round(minimo_pct)}%')
        return 'Tempo', ('Limiar' if max(r['pct_cp'] for r in tempo) >= 85 else None), motivos
    if not fortes:
        if kj_rel >= 1.0:
            motivos.append(f'Sem blocos estruturados, mas gastaste {_kj(kj)} kJ '
                           f'acima do CP, {_kj(kj_rel)}× o teu W′: foi '
                           'intensidade mista, não só resistência')
            return 'Resistência com picos', 'Resistência', motivos
        if kj_rel >= 0.3:
            motivos.append(f'Sem blocos estruturados; {_kj(kj)} kJ acima do CP '
                           f'({_kj(kj_rel)}× o W′) em picos')
            return 'Resistência', 'Resistência com picos', motivos
        motivos.append(f'Sem blocos acima de ~90% do CP e o W′ ficou em '
                       f'{round(minimo_pct)}%')
        return 'Resistência', None, motivos

    dur = median(r['dur_s'] for r in fortes)
    pct = median(r['pct_cp'] for r in fortes)
    nf = len(fortes)
    perto = [r['n'] for r in fortes
             if fc_max and r['fc_max'] and r['fc_max'] >= fc_max - FC_PERTO_DA_MAX_BPM]
    descr = (f'{nf} bloco{"s" if nf > 1 else ""} de ~{_mmss(dur)} a '
             f'{min(r["pct_cp"] for r in fortes)}–{max(r["pct_cp"] for r in fortes)}% '
             f'do CP ({round(cp)} W)')
    motivos.append(descr)
    motivos.append(f'O W′ desceu até {round(minimo_pct)}%: gastaste {_kj(kj)} kJ '
                   f'acima do CP, {_kj(kj_rel)}× o teu W′')
    if perto:
        motivos.append(f'FC a ≤ {FC_PERTO_DA_MAX_BPM} bpm da tua máxima ({fc_max}) '
                       f'no{"s" if len(perto) > 1 else ""} bloco{"s" if len(perto) > 1 else ""} '
                       + ', '.join(str(x) for x in perto))

    if minimo_pct <= 5:
        if dur <= 75 and nf >= 6:
            return 'VO2max intermitente', 'Máximo / teste', motivos
        return 'Máximo / teste', ('VO2max' if 120 <= dur <= 480 else None), motivos
    # sprints so' com descanso longo: 30/15 a 150% do CP e' trabalho
    # intermitente de VO2max, nao sprint
    recs = [r['rec_s'] for r in fortes if r.get('rec_s')]
    rec_med = median(recs) if recs else None
    if dur <= 40 and pct >= 150 and (rec_med is None or rec_med >= max(60, 3 * dur)):
        return 'Sprints / anaeróbio', None, motivos
    if dur <= 75 and nf >= 4 and pct > 100:
        return 'VO2max intermitente', ('VO2max' if perto else None), motivos
    if pct <= 100:
        if dur >= 480 or nf >= 2:
            return 'Limiar', ('Limiar alto' if pct >= 97 else None), motivos
    # acima do CP, blocos de 2-15 min
    vo2 = minimo_pct < 50 or (len(perto) >= max(1, nf // 2) and minimo_pct < 80)
    if vo2:
        return 'VO2max', ('Limiar alto' if minimo_pct >= 40 else None), motivos
    return 'Limiar alto', ('VO2max' if perto else ('Limiar' if pct < 103 else None)), motivos


def _ler_rpe(rpe, sensacao, minimo_pct, kj_rel, perto_max_s, classe, fc_max, fc_top):
    """O RPE marcado contra o que o W' e a FC dizem."""
    nw = _nivel_wprime(minimo_pct, kj_rel, perto_max_s)
    if rpe is None:
        return {'tem': False, 'nivel_w': NOMES_NIVEL[nw] if nw is not None else None,
                'estado': 'sem_rpe',
                'texto': ('Sem RPE marcado nesta atividade. Marca-o na Intervals.icu '
                          '(0–10) para comparar o que sentiste com o que fizeste.')}
    nr = _nivel_rpe(rpe)
    base = {'tem': True, 'rpe': rpe, 'sensacao': sensacao,
            'nivel_rpe': NOMES_NIVEL[nr], 'nivel_w': NOMES_NIVEL[nw]}
    dif = nr - nw
    fc = (f' A FC chegou a {round(fc_top)} bpm' + (f' ({round(fc_top / fc_max * 100)}% da máxima).'
          if fc_max else '.')) if fc_top else ''
    if dif <= -2 or (nr == 0 and nw >= 2):
        base.update(estado='abaixo', texto=(
            f'Marcaste RPE {rpe} ({NOMES_NIVEL[nr]}), mas pelo W′ o esforço foi '
            f'{NOMES_NIVEL[nw]}: o W′ desceu até {round(minimo_pct)}% e gastaste '
            f'{str(round(kj_rel, 1)).replace(".", ",")}× o W′ acima do CP.{fc} '
            'Se isto se repete, podes estar a fazer os treinos "leves" mais fortes '
            'do que pensas, ou o CP está baixo demais no modelo.'))
    elif dif >= 2:
        base.update(estado='acima', texto=(
            f'Marcaste RPE {rpe} ({NOMES_NIVEL[nr]}), mas pelo W′ o esforço foi '
            f'{NOMES_NIVEL[nw]}: o W′ só desceu até {round(minimo_pct)}%.{fc} '
            'Pode ser fadiga acumulada, sono, calor ou um mau dia, ou o CP está '
            'alto demais para ti hoje. Numa sessão longa, o RPE também sobe '
            'pela duração.'))
    else:
        pelo_w = (NOMES_NIVEL[nw] if nw == nr else
                  f'entre {NOMES_NIVEL[min(nr, nw)]} e {NOMES_NIVEL[max(nr, nw)]}')
        base.update(estado='coerente', texto=(
            f'Marcaste RPE {rpe} ({NOMES_NIVEL[nr]}) e pelo W′ o esforço foi '
            f'{NOMES_NIVEL[nw]} (o W′ desceu até {round(minimo_pct)}%). Os dois '
            f'batem certo: esforço {pelo_w}. O modelo descreve bem o que sentiste.'))
    return base


def _sinais(reps, aquec, cp, wp, minimo_pct, zero_acima_cp_s,
            historico_aquecimento, rpe_txt):
    """Correu tudo bem? Lista de {nivel: ok|atencao|info, texto}."""
    out = []
    fortes = [r for r in reps if r['pct_cp'] >= 88]

    if zero_acima_cp_s and zero_acima_cp_s >= 30:
        out.append({'nivel': 'atencao', 'texto': (
            f'O W′ chegou a 0 e continuaste acima do CP durante '
            f'{_mmss(zero_acima_cp_s)}: o CP ou o W′ estão subestimados.')})

    if len(fortes) >= 3:
        semelhantes = [r for r in fortes
                       if abs(r['dur_s'] - median(x['dur_s'] for x in fortes)) <= 30]
        if len(semelhantes) >= 3:
            w0 = _media([r['watts'] for r in semelhantes[:2]])
            w1 = _media([r['watts'] for r in semelhantes[-2:]])
            queda = (w0 - w1) / w0 * 100 if w0 else 0
            if queda >= 5:
                out.append({'nivel': 'atencao', 'texto': (
                    f'A potência caiu {round(queda)}% dos primeiros para os últimos '
                    f'blocos ({round(w0)} → {round(w1)} W): fadiga ou ritmo inicial '
                    'forte demais.')})
            # FC por watt: deriva cardiaca entre blocos iguais
            r0 = [r for r in semelhantes[:2] if r['fc_media']]
            r1 = [r for r in semelhantes[-2:] if r['fc_media']]
            if r0 and r1:
                e0 = _media([r['fc_media'] / r['watts'] for r in r0])
                e1 = _media([r['fc_media'] / r['watts'] for r in r1])
                if e0 and (e1 - e0) / e0 * 100 >= 8:
                    out.append({'nivel': 'info', 'texto': (
                        f'A FC por watt subiu {round((e1 - e0) / e0 * 100)}% do '
                        'início para o fim dos blocos: normal em blocos acima do '
                        'CP, mas compara com a última sessão do mesmo tipo.')})

        dmed = median(r['dur_s'] for r in fortes)
        curtos = [r for r in fortes if r['dur_s'] < 0.85 * dmed]
        # muitos blocos curtos = e' o formato da sessao, nao um bloco cortado
        if len(curtos) > 2:
            curtos = []
        for r in curtos:
            out.append({'nivel': 'atencao', 'texto': (
                f'O bloco {r["n"]} foi mais curto ({_mmss(r["dur_s"])} contra '
                f'~{_mmss(dmed)} dos outros): paraste antes do fim?')})

    for i, r in enumerate(fortes[1:], start=1):
        if r['wp_ini_pct'] < 85 and r['pct_cp'] > 100:
            ant = fortes[i - 1]
            txt = (f'Começaste o bloco {r["n"]} com só {r["wp_ini_pct"]}% do W′')
            if ant.get('rec_s'):
                txt += (f': a recuperação antes dele foi de {_mmss(ant["rec_s"])}'
                        + (f' a {round(ant["rec_w"])} W' if ant.get('rec_w') is not None else '')
                        + '. Mais tempo ou mais leve deixava-te começar mais cheio.')
            out.append({'nivel': 'info', 'texto': txt})
            break

    for r in reps:
        if r.get('rec_w') is not None and r.get('rec_s') and r['rec_s'] >= 60 \
                and r['rec_w'] > 0.6 * cp and r['pct_cp'] > 100:
            out.append({'nivel': 'info', 'texto': (
                f'Recuperação depois do bloco {r["n"]} a {round(r["rec_w"])} W '
                f'({round(r["rec_w"] / cp * 100)}% do CP): quanto mais perto do CP, '
                'mais devagar o W′ recupera.')})
            break

    # aquecimento: FC no degrau mais alto contra as sessoes anteriores
    if aquec and historico_aquecimento:
        topo = aquec[-1]
        hist = [x for x in historico_aquecimento.get(topo['alvo'], []) if x]
        if topo.get('fc_media') and len(hist) >= 5:
            ultimas = hist[-10:]
            ref = median(ultimas)
            dif = topo['fc_media'] - ref
            # a FC do aquecimento varia de sessao para sessao: so' conta como
            # diferente se sair da variacao normal (1,5 desvios-padrao, min. 5 bpm)
            lim = max(5, round(1.5 * pstdev(ultimas)))
            if dif >= lim:
                out.append({'nivel': 'atencao', 'texto': (
                    f'No aquecimento, a {topo["alvo"]} W a FC média foi de '
                    f'{topo["fc_media"]} bpm, {round(dif)} bpm acima do habitual '
                    f'({round(ref)} bpm nas últimas sessões): sinal de fadiga, '
                    'calor ou pouco descanso.')})
            elif dif <= -lim:
                out.append({'nivel': 'info', 'texto': (
                    f'No aquecimento, a {topo["alvo"]} W a FC ficou {round(-dif)} bpm '
                    f'abaixo do habitual ({topo["fc_media"]} contra {round(ref)} '
                    'bpm): bom sinal de forma, ou de frescura.')})
            else:
                out.append({'nivel': 'ok', 'texto': (
                    f'Aquecimento normal: a {topo["alvo"]} W a FC ficou em '
                    f'{topo["fc_media"]} bpm, perto do habitual ({round(ref)} bpm).')})

    if rpe_txt.get('estado') in ('abaixo', 'acima'):
        out.append({'nivel': 'atencao', 'texto': 'O RPE não bate com o W′ (ver em cima).'})

    if not any(s['nivel'] == 'atencao' for s in out):
        partes = []
        if fortes:
            partes.append('blocos completos')
            if len(fortes) >= 3:
                partes.append('potência estável')
        if minimo_pct > 0:
            partes.append('o W′ nunca esgotou')
        out.insert(0, {'nivel': 'ok', 'texto': 'Tudo dentro do esperado: '
                       + (', '.join(partes) if partes else 'nada fora do normal') + '.'})
    return out
