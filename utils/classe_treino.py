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
    'HIIT longo',
    'HIIT',
    'Intermitente',
    'SIT',
    'Máximo / teste',
    'Técnica / cadência',
    'Recuperação',
)

# nomes antigos gravados na base de dados
RENOMEAR = {'À volta do CP': 'Limiar alto', 'Sprints / anaeróbio': 'SIT',
            'VO2max intermitente': 'Intermitente'}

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


CONGELADO_S = 8           # potencia (e cadencia) exatamente iguais: monitor parado
ERGOMETROS_PM5 = ('Row', 'Ski')
ESFORCO_CONTINUO_S = 480  # teste sem blocos marcados: >= 8 min acima do CP


def trechos_congelados(watts, cadencia=None, min_s=CONGELADO_S):
    """[(inicio, fim)] em que a potencia (e a cadencia, se houver) ficou
    exatamente igual e acima de 0 durante pelo menos min_s amostras.

    O monitor Concept2 (PM5) repete o ultimo valor quando se para: a
    potencia, a cadencia e o ritmo ficam parados enquanto a FC desce. A
    remar ou no SkiErg a potencia muda de remada para remada.
    """
    n = len(watts or [])
    cad = cadencia if cadencia and len(cadencia) == n else None
    out, i = [], 0
    while i < n:
        v = watts[i]
        j = i
        while j + 1 < n and watts[j + 1] == v and (cad is None or cad[j + 1] == cad[i]):
            j += 1
        if isinstance(v, (int, float)) and v > 0 and j - i + 1 >= min_s:
            out.append((i, j + 1))
        i = j + 1
    return out


def corrigir_congelado(watts, cadencia, modalidade):
    """Potencia para o W': os trechos congelados do PM5 passam a 0 W (o
    atleta estava parado). Devolve (watts, {'trechos', 'segundos'}) ou
    (watts, None) se nao houve nada a corrigir."""
    if modalidade not in ERGOMETROS_PM5 or not watts:
        return watts, None
    tr = trechos_congelados(watts, cadencia)
    if not tr:
        return watts, None
    w = list(watts)
    seg = 0
    for a, b in tr:
        # as 2 primeiras amostras sao a ultima remada a serio
        for k in range(a + 2, b):
            w[k] = 0
        seg += max(0, b - a - 2)
    return w, {'trechos': len(tr), 'segundos': seg}


def _mascara_parado(watts, cp, segura=True, cadencia=None):
    n = len(watts)
    par = [False] * n
    if segura:
        # com cadencia so' conta se tambem ela parou: num teste a potencia
        # pode repetir-se uns segundos com a remada a mudar
        for a, b in trechos_congelados(watts, cadencia,
                                       CONGELADO_S if cadencia else PARADO_S):
            for k in range(a, b):
                par[k] = True
    i = 0
    while i < n:
        j = i
        while j + 1 < n and watts[j + 1] == watts[i]:
            j += 1
        v = watts[i]
        if (isinstance(v, (int, float)) and v < 0.3 * cp and j - i + 1 >= 3) or v is None:
            for k in range(i, j + 1):
                par[k] = True
        i = j + 1
    return par


def normalizar_intervalos(watts, intervalos, cp, modalidade=None, cadencia=None):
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
    par = _mascara_parado(watts, cp, segura=modalidade in ERGOMETROS_PM5,
                          cadencia=cadencia)
    n = len(watts)
    notas = []

    def frac(s, e):
        e = min(n, e)
        return sum(par[s:e]) / max(1, e - s)

    # uma volta "de trabalho" em que se esteve parado mais de 60% do tempo
    # e' descanso, haja ou nao outras voltas marcadas como RECOVERY
    if True:
        k, tiros, novos = 0, 0, []
        for v in ivs:
            s, e = v.get('start_index'), v.get('end_index')
            if v.get('type') == 'WORK' and s is not None and e is not None \
                    and frac(s, e) >= 0.6:
                # o tiro a serio e' o inicio da volta, antes de o monitor
                # congelar: se foi forte, fica como repeticao curta
                # a volta costuma comecar no instante em que congela: o tiro
                # esta' nos segundos antes (ate' 40 s, acima do CP)
                a, b = s, s
                while a > 0 and s - a < 40 and not par[a - 1] \
                        and isinstance(watts[a - 1], (int, float)) and watts[a - 1] >= cp:
                    a -= 1
                while b < min(n, e) and not par[b]:
                    b += 1
                ws = [x for x in watts[a:b] if isinstance(x, (int, float))]
                if b - a >= 5 and ws and sum(ws) / len(ws) >= 1.2 * cp:
                    if a < s and novos and novos[-1].get('end_index') == s:
                        # o descanso anterior acaba onde o tiro comeca
                        p0 = novos[-1]
                        if p0.get('start_index', 0) < a:
                            p0['end_index'] = a
                            p0['elapsed_time'] = a - p0['start_index']
                            wp0 = [x for x in watts[p0['start_index']:a]
                                   if isinstance(x, (int, float))]
                            p0['average_watts'] = round(sum(wp0) / len(wp0)) if wp0 else None
                    novos.append({'type': 'WORK', 'start_index': a, 'end_index': b,
                                  'average_watts': round(sum(ws) / len(ws)),
                                  'elapsed_time': b - a})
                    wr = [x for x in watts[b:e] if isinstance(x, (int, float))]
                    novos.append({'type': 'RECOVERY', 'start_index': b, 'end_index': e,
                                  'average_watts': round(sum(wr) / len(wr)) if wr else None,
                                  'elapsed_time': e - b})
                    tiros += 1
                    continue
                v['type'] = 'RECOVERY'
                k += 1
            novos.append(v)
        # descansos seguidos juntam-se num so' (o tiro fica com o descanso a seguir)
        ivs = []
        for v in novos:
            if ivs and v.get('type') == 'RECOVERY' and ivs[-1].get('type') == 'RECOVERY' \
                    and ivs[-1].get('end_index') == v.get('start_index'):
                p0 = ivs[-1]
                d0, d1 = _dur(p0), _dur(v)
                aw = [x for x in (p0.get('average_watts'), v.get('average_watts')) if x is not None]
                p0['end_index'] = v['end_index']
                p0['elapsed_time'] = d0 + d1
                if len(aw) == 2 and d0 + d1:
                    p0['average_watts'] = round((p0['average_watts'] * d0 + v['average_watts'] * d1) / (d0 + d1))
                continue
            ivs.append(v)
        if tiros:
            notas.append((f'{tiros} voltas tinham' if tiros > 1 else '1 volta tinha')
                         + ' um tiro no início e depois o monitor congelou a potência: '
                         'o tiro conta como repetição, o resto como descanso')
        if k:
            notas.append((f'{k} voltas marcadas como trabalho eram descanso '
                          if k > 1 else '1 volta marcada como trabalho era descanso ')
                         + '(potência parada): contada' + ('s' if k > 1 else '')
                         + ' como recuperação')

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
             zero_acima_cp_s=0, historico_aquecimento=None, cadencia=None,
             congelado=None):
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

    intervalos, notas_iv = normalizar_intervalos(watts, intervalos, cp, modalidade,
                                                 cadencia=cadencia)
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
        # quao depressa o bloco gastou o W': % do W' por minuto acima do CP
        d['taxa_pct_min'] = (round(max(0, v['average_watts'] - cp) * 60 / wp * 100, 1))
        d['gasto_pct'] = max(0, d['wp_ini_pct'] - d['wp_min_pct'])
        # FC no fim do bloco e 60 s depois (recuperacao da FC)
        if rec and rec['_dur'] >= 55 and hr:
            # a FC continua a subir uns segundos depois de blocos curtos
            f0 = _fc(max(s, e - 5), e + 21)
            f1 = _fc(e + 55, e + 66)
            if f0 and f1:
                d['fc_fim'] = max(f0)
                d['fcr60'] = round(max(f0) - _media(f1))
        if rec:
            rs, re_ = min(n - 1, rec['start_index']), min(n - 1, rec['end_index'])
            d['rec_pct_cp'] = (round(rec['average_watts'] / cp * 100)
                               if rec.get('average_watts') is not None else None)
            fim, depois = ser[e], ser[re_]
            d['wp_pos_rec_pct'] = round(depois / wp * 100)
            # parte do que faltava no W' que voltou durante o descanso
            d['rec_pct'] = (max(0, round((depois - fim) / (wp - fim) * 100))
                            if wp - fim > wp * 0.03 else None)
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
    # um teste sem blocos marcados (5 km, 20 min): a Intervals.icu nao
    # marcou trabalho, mas houve um esforco continuo acima do CP ate'
    # esvaziar o W'
    if classe in ('Resistência', 'Resistência com picos') and minimo_pct <= 10:
        p_cont, s_cont = _melhor_media(watts, ESFORCO_CONTINUO_S)
        if p_cont and p_cont >= cp:
            dur_c = _esforco_continuo(watts, s_cont, cp)
            classe, segunda = 'Máximo / teste', 'Limiar alto'
            motivos = [f'Sem blocos marcados, mas um esforço contínuo de ~{_mmss(dur_c)} '
                       f'a {round(p_cont / cp * 100)}% do CP ({round(cp)} W)',
                       f'O W′ desceu até {round(minimo_pct)}%: foi um teste ou um esforço máximo']
    janelas = gasto_em_janelas(ser, wp)
    recup = _recuperacao(reps, cp, minimo_pct, zero_acima_cp_s)
    medidas = _medidas(reps, cp, minimo_pct, kj_rel, fc_max, janelas)
    intencao = {c: avaliar_intencao(c, medidas, rpe) for c in CLASSES}
    rpe_txt = _ler_rpe(rpe, sensacao, minimo_pct, kj_rel, perto_max_s,
                       classe, fc_max, fc_top)
    sinais = _sinais(reps, aquec, cp, wp, minimo_pct, zero_acima_cp_s,
                     historico_aquecimento, rpe_txt)
    if congelado:
        sinais.insert(0, {'nivel': 'info', 'texto': (
            f'O monitor congelou a potência em {congelado["trechos"]} '
            f'trecho{"s" if congelado["trechos"] > 1 else ""} '
            f'({_mmss(congelado["segundos"])} no total): potência e cadência '
            'paradas enquanto descansavas. No W′ contam como paragem (0 W).')})

    return {
        'ok': True,
        'classe': classe, 'segunda': segunda, 'motivos': motivos,
        'reps': reps, 'aquecimento': aquec,
        'minimo_pct': minimo_pct, 'kj_acima_cp': round(kj, 2),
        'kj_relativo': round(kj_rel, 2),
        'fc_perto_max_s': perto_max_s, 'fc_max_sessao': fc_top,
        'rpe': rpe_txt, 'sinais': sinais, 'notas_intervalos': notas_iv,
        'gasto_janelas': janelas, 'recuperacao': recup, 'medidas': medidas,
        'intencao': intencao,
        # os intervalos ja' corrigidos, para o grafico e a tabela usarem os
        # mesmos blocos que a classe (so' quando houve correcao)
        'intervalos': ([{k: v.get(k) for k in ('type', 'start_index', 'end_index',
                                              'average_watts')}
                        | {'elapsed_time': int(_dur(v))} for v in ivs]
                       if notas_iv else None),
    }


def _melhor_media(watts, janela):
    """(maior media de potencia em `janela` amostras seguidas, inicio)."""
    w = [x if isinstance(x, (int, float)) else 0 for x in (watts or [])]
    if len(w) < janela:
        return None, None
    soma = sum(w[:janela])
    melhor, ini = soma, 0
    for i in range(janela, len(w)):
        soma += w[i] - w[i - janela]
        if soma > melhor:
            melhor, ini = soma, i - janela + 1
    return melhor / janela, ini


def _esforco_continuo(watts, ini, cp):
    """Duracao do esforco a' volta da melhor janela: estende-se enquanto a
    media de 30 s ficar acima de 90% do CP."""
    w = [x if isinstance(x, (int, float)) else 0 for x in (watts or [])]
    n = len(w)

    def m30(i):
        seg = w[max(0, i - 15):min(n, i + 15)]
        return sum(seg) / max(1, len(seg))
    a = ini
    while a > 0 and m30(a - 1) >= 0.9 * cp:
        a -= 1
    b = min(n, ini + ESFORCO_CONTINUO_S)
    while b < n and m30(b) >= 0.9 * cp:
        b += 1
    return b - a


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

    recs = [r['rec_s'] for r in fortes if r.get('rec_s')]
    rec_med = median(recs) if recs else None
    curto_desc = rec_med is not None and rec_med <= 1.5 * dur
    if minimo_pct <= 5:
        if dur <= 60 and nf >= 6 and curto_desc:
            return 'Intermitente', 'Máximo / teste', motivos
        return 'Máximo / teste', (_por_duracao(dur) if dur <= 480 else None), motivos
    # SIT: sprints curtos e muito acima do CP, com descanso longo para
    # recuperar o W' antes do seguinte. 30/15 a 150% e' Intermitente.
    # (no remo e no SkiErg um tiro de 15-20 s fica a ~130-150% do CP: a
    # potencia demora umas remadas a subir)
    if dur <= 40 and pct >= 130 and (rec_med is None or rec_med >= max(60, 3 * dur)):
        return 'SIT', ('HIIT' if pct < 150 else None), motivos
    if dur <= 60 and nf >= 4 and pct > 100 and curto_desc:
        return 'Intermitente', ('VO2max' if perto else None), motivos
    if pct <= 100:
        if dur >= 480 or nf >= 2:
            return 'Limiar', ('Limiar alto' if pct >= 97 else None), motivos
    # um so' bloco longo acima do CP que leva o W' a menos de metade:
    # teste ou contra-relogio (ex.: 20 min a 104% do CP)
    if nf <= 2 and dur >= 480 and pct > 100 and minimo_pct < 50:
        return 'Máximo / teste', 'Limiar alto', motivos
    if pct >= 110 and dur <= 120:
        return 'HIIT', ('SIT' if dur <= 45 and pct >= 130 else None), motivos
    if pct >= 110 and dur <= 210:
        return 'HIIT longo', ('VO2max' if perto else 'HIIT'), motivos
    # acima do CP, blocos de mais de 3:30
    vo2 = minimo_pct < 50 or (len(perto) >= max(1, nf // 2) and minimo_pct < 80)
    if vo2:
        return 'VO2max', ('Limiar alto' if minimo_pct >= 40 else None), motivos
    return 'Limiar alto', ('VO2max' if perto else ('Limiar' if pct < 103 else None)), motivos


def _por_duracao(dur):
    if dur <= 40:
        return 'SIT'
    if dur <= 120:
        return 'HIIT'
    if dur <= 210:
        return 'HIIT longo'
    return 'VO2max'


def gasto_em_janelas(ser, wp, janelas=(10, 30, 60, 180)):
    """O maximo de W' (em %) gasto em 10 s, 30 s, 1 min e 3 min.

    Mostra quao depressa consegues esvaziar o W' (Welburn: perfil do W').
    """
    out = {}
    n = len(ser)
    for w in janelas:
        if n <= w:
            out[str(w)] = None
            continue
        m = max(ser[t] - ser[t + w] for t in range(n - w))
        out[str(w)] = round(max(0, m) / wp * 100)
    return out


def _recuperacao(reps, cp, minimo_pct, zero_acima_cp_s):
    """Esta' o W' a recuperar? O modelo, a FC e o que fizeste a seguir."""
    fortes = [r for r in reps if r['pct_cp'] > 100]
    com_rec = [r for r in fortes[:-1] if r.get('rec_pct') is not None]
    out = {'n': len(com_rec), 'linhas': []}
    if not com_rec:
        return out
    out['rec_pct_med'] = round(median(r['rec_pct'] for r in com_rec))
    out['rec_s_med'] = round(median(r['rec_s'] for r in com_rec))
    pcts = [r['rec_pct_cp'] for r in com_rec if r.get('rec_pct_cp') is not None]
    out['rec_pct_cp_med'] = round(median(pcts)) if pcts else None
    fcr = [r['fcr60'] for r in fortes if r.get('fcr60') is not None]
    out['fcr60_med'] = round(median(fcr)) if fcr else None
    L = out['linhas']
    if out['rec_s_med'] < 30:
        L.append({'nivel': 'info', 'texto': (
            f'Descansos curtos (~{_mmss(out["rec_s_med"])}): o W′ quase não '
            f'recupera entre blocos (~{out["rec_pct_med"]}% do que gastaste). '
            'No intermitente é isso que se quer: o W′ desce aos poucos.')})
    else:
        L.append({'nivel': 'info', 'texto': (
            f'Pelo modelo, cada descanso (~{_mmss(out["rec_s_med"])}'
            + (f' a {out["rec_pct_cp_med"]}% do CP' if out['rec_pct_cp_med'] is not None else '')
            + f') devolveu ~{out["rec_pct_med"]}% do W′ que tinhas gasto.')})
    # FC: recupera menos nas ultimas repeticoes?
    if len(fcr) >= 4:
        a, b = _media(fcr[:2]), _media(fcr[-2:])
        if a and b < a * 0.8:
            L.append({'nivel': 'atencao', 'texto': (
                f'A FC desceu {round(a)} bpm no 1.º minuto de descanso nas '
                f'primeiras repetições e só {round(b)} bpm nas últimas: estás a '
                'recuperar menos ao longo da sessão.')})
        else:
            L.append({'nivel': 'ok', 'texto': (
                f'A FC desceu ~{out["fcr60_med"]} bpm no 1.º minuto de cada descanso '
                'e manteve-se do início ao fim.')})
    # o que fizeste a seguir confirma o modelo?
    semelhantes = [r for r in fortes
                   if abs(r['dur_s'] - median(x['dur_s'] for x in fortes)) <= 0.2 * median(x['dur_s'] for x in fortes) + 5]
    lento = None
    for i in range(1, len(semelhantes)):
        r, ref = semelhantes[i], semelhantes[0]
        if r['wp_ini_pct'] >= 90 and r['watts'] < ref['watts'] * 0.95:
            lento = r
            break
    if zero_acima_cp_s and zero_acima_cp_s >= 30:
        L.append({'nivel': 'atencao', 'texto': (
            'O W′ chegou a 0 e continuaste acima do CP: recuperaste mais depressa '
            'do que o modelo diz, ou o W′/CP estão baixos.')})
    elif lento:
        L.append({'nivel': 'atencao', 'texto': (
            f'No bloco {lento["n"]} o modelo dizia que tinhas {lento["wp_ini_pct"]}% '
            f'do W′, mas a potência caiu para {round(lento["watts"])} W '
            f'({round((1 - lento["watts"] / semelhantes[0]["watts"]) * 100)}% abaixo do 1.º): '
            'recuperaste menos do que o modelo prevê. Welburn: a recuperação '
            'abranda depois de várias repetições.')})
    elif len(semelhantes) >= 3:
        L.append({'nivel': 'ok', 'texto': (
            'Repetiste a mesma potência depois de cada descanso: a recuperação '
            'real bate com a do modelo.')})
    return out


def _medidas(reps, cp, minimo_pct, kj_rel, fc_max, janelas):
    """Numeros da sessao usados para comparar com o objetivo e gravar."""
    fortes = [r for r in reps if r['pct_cp'] >= 88] or reps
    m = {'minimo': minimo_pct, 'kj_rel': round(kj_rel, 2), 'n': len(fortes),
         'gasto_30s': janelas.get('30'), 'gasto_10s': janelas.get('10')}
    if not fortes:
        return m
    m['dur'] = median(r['dur_s'] for r in fortes)
    m['pct'] = median(r['pct_cp'] for r in fortes)
    m['pct_max'] = max(r['pct_cp'] for r in reps) if reps else None
    m['taxa'] = median(r['taxa_pct_min'] for r in fortes)
    m['gasto_rep'] = median(r['gasto_pct'] for r in fortes)
    recs = [r['rec_s'] for r in fortes if r.get('rec_s')]
    m['rec_rel'] = round(median(recs) / m['dur'], 1) if recs and m['dur'] else None
    m['ini_min'] = min(r['wp_ini_pct'] for r in fortes)
    if fc_max:
        perto = [r for r in fortes if r['fc_max'] and r['fc_max'] >= fc_max - FC_PERTO_DA_MAX_BPM]
        m['perto_frac'] = round(len(perto) / len(fortes), 2)
    return m


# O que cada tipo de treino pede. Para cada medida: (rotulo, min, max,
# sentido). sentido +1: mais alto = mais forte; -1: mais alto = mais leve;
# 0: formato da sessao (nem mais forte nem mais leve, so' diferente).
ALVOS = {
    'Recuperação': [('pct_max', 'potência máxima (% CP)', None, 75, 1),
                    ('minimo', 'W′ mínimo (%)', 95, None, -1)],
    'Resistência': [('pct', 'potência dos blocos (% CP)', None, 85, 1),
                    ('kj_rel', 'acima do CP (× W′)', None, 0.3, 1),
                    ('minimo', 'W′ mínimo (%)', 85, None, -1)],
    'Resistência com picos': [('kj_rel', 'acima do CP (× W′)', 0.3, None, 1),
                              ('minimo', 'W′ mínimo (%)', 30, None, -1)],
    'Tempo': [('pct', 'potência dos blocos (% CP)', 75, 88, 1),
              ('dur', 'duração dos blocos', 480, None, 0),
              ('minimo', 'W′ mínimo (%)', 85, None, -1)],
    'Limiar': [('pct', 'potência dos blocos (% CP)', 88, 100, 1),
               ('dur', 'duração dos blocos', 240, None, 0),
               ('minimo', 'W′ mínimo (%)', 60, None, -1)],
    'Limiar alto': [('pct', 'potência dos blocos (% CP)', 100, 112, 1),
                    ('minimo', 'W′ mínimo (%)', 40, 85, -1)],
    'VO2max': [('dur', 'duração dos blocos', 210, 480, 0),
               ('pct', 'potência dos blocos (% CP)', 103, 125, 1),
               ('minimo', 'W′ mínimo (%)', None, 50, -1),
               ('perto_frac', 'blocos com FC perto da máxima', 0.5, None, 1)],
    'HIIT longo': [('dur', 'duração dos blocos', 120, 210, 0),
                   ('pct', 'potência dos blocos (% CP)', 110, 150, 1),
                   ('gasto_rep', 'W′ gasto por bloco (%)', 25, None, 1),
                   ('minimo', 'W′ mínimo (%)', None, 40, -1)],
    'HIIT': [('dur', 'duração dos blocos', 40, 120, 0),
             ('pct', 'potência dos blocos (% CP)', 115, 170, 1),
             ('gasto_rep', 'W′ gasto por bloco (%)', 15, None, 1),
             ('minimo', 'W′ mínimo (%)', None, 50, -1)],
    'Intermitente': [('dur', 'duração dos blocos', None, 60, 0),
                     ('rec_rel', 'descanso / bloco', None, 1.5, 0),
                     ('minimo', 'W′ mínimo (%)', None, 50, -1)],
    'SIT': [('dur', 'duração dos blocos', None, 40, 0),
            ('taxa', 'velocidade de gasto (% W′/min)', 20, None, 1),
            ('ini_min', 'W′ no início de cada sprint (%)', 85, None, 0)],
    'Máximo / teste': [('minimo', 'W′ mínimo (%)', None, 5, -1)],
    'Técnica / cadência': [],
}

# RPE esperado (0-10) por tipo de treino
RPE_ESPERADO = {
    'Recuperação': (0, 2), 'Resistência': (1, 4), 'Resistência com picos': (3, 6),
    'Tempo': (4, 6), 'Limiar': (5, 7), 'Limiar alto': (6, 8), 'VO2max': (7, 9),
    'HIIT longo': (7, 9), 'HIIT': (7, 9), 'Intermitente': (7, 9), 'SIT': (7, 10),
    'Máximo / teste': (9, 10),
}


def _fmt(chave, v):
    if v is None:
        return '—'
    if chave == 'dur':
        return _mmss(v)
    if chave in ('kj_rel', 'rec_rel'):
        return f'{v:.1f}'.replace('.', ',')
    if chave == 'perto_frac':
        return f'{round(v * 100)}%'
    return str(round(v))


def avaliar_intencao(classe, medidas, rpe=None):
    """O que fizeste contra o que esse tipo de treino pede.

    veredito: bate | acima (mais forte do que o objetivo) | abaixo (mais leve)
    | diferente (o formato nao e' o desse treino).
    """
    linhas = []
    forte = leve = formato = 0
    for chave, rot, lo, hi, sentido in ALVOS.get(classe, []):
        v = medidas.get(chave)
        if v is None:
            continue
        if lo is not None and v < lo:
            pos = 'baixo'
        elif hi is not None and v > hi:
            pos = 'alto'
        else:
            pos = 'ok'
        alvo = (f'{_fmt(chave, lo)}–{_fmt(chave, hi)}' if lo is not None and hi is not None
                else (f'≥ {_fmt(chave, lo)}' if lo is not None else f'≤ {_fmt(chave, hi)}'))
        if pos == 'ok':
            estado = 'ok'
        elif sentido == 0:
            estado, formato = 'diferente', formato + 1
        elif (pos == 'alto') == (sentido > 0):
            estado, forte = 'acima', forte + 1
        else:
            estado, leve = 'abaixo', leve + 1
        linhas.append({'medida': rot, 'valor': _fmt(chave, v), 'alvo': alvo,
                       'estado': estado})
    if formato:
        veredito = 'diferente'
    elif forte and not leve:
        veredito = 'acima'
    elif leve and not forte:
        veredito = 'abaixo'
    elif forte and leve:
        veredito = 'diferente'
    else:
        veredito = 'bate'
    rpe_out = None
    if rpe is not None and classe in RPE_ESPERADO:
        lo, hi = RPE_ESPERADO[classe]
        rpe_out = {'rpe': rpe, 'alvo': f'{lo}–{hi}',
                   'estado': 'abaixo' if rpe < lo else ('acima' if rpe > hi else 'ok')}
    return {'veredito': veredito, 'linhas': linhas, 'rpe': rpe_out}


SINAL_RPE = 'O RPE não bate com o tipo de treino (ver em cima).'


def _ler_rpe(rpe, sensacao, minimo_pct, kj_rel, perto_max_s, classe, fc_max, fc_top):
    """O RPE marcado contra o RPE esperado para este tipo de treino.

    O W' sozinho nao chega: no Limiar (blocos longos perto do CP) o W' quase
    nao desce e o esforco e' duro. Por isso a referencia e' o tipo de treino,
    a mesma da comparacao com o objetivo.
    """
    nw = _nivel_wprime(minimo_pct, kj_rel, perto_max_s)
    if rpe is None:
        return {'tem': False, 'nivel_w': NOMES_NIVEL[nw] if nw is not None else None,
                'estado': 'sem_rpe',
                'texto': ('Sem RPE marcado nesta atividade. Marca-o na Intervals.icu '
                          '(0–10) para comparar o que sentiste com o que fizeste.')}
    nr = _nivel_rpe(rpe)
    base = {'tem': True, 'rpe': rpe, 'sensacao': sensacao, 'classe': classe,
            'nivel_rpe': NOMES_NIVEL[nr], 'nivel_w': NOMES_NIVEL[nw]}
    fc = (f' A FC chegou a {round(fc_top)} bpm' + (f' ({round(fc_top / fc_max * 100)}% da máxima).'
          if fc_max else '.')) if fc_top else ''
    w = f' O W′ desceu até {round(minimo_pct)}%.'
    if classe not in RPE_ESPERADO:
        base.update(estado='sem_ref', texto=(
            f'Marcaste RPE {rpe} ({NOMES_NIVEL[nr]}). Para {classe} não há um RPE '
            'esperado.' + w + fc))
        return base
    lo, hi = RPE_ESPERADO[classe]
    base['alvo'] = f'{lo}–{hi}'
    if rpe < lo:
        base.update(estado='abaixo', texto=(
            f'Marcaste RPE {rpe} ({NOMES_NIVEL[nr]}), mas um treino de {classe} '
            f'costuma ser RPE {lo}–{hi}: sentiste-o mais leve do que é.' + w + fc
            + ' Se isto se repete, podes estar a fazer os treinos mais fortes do que '
            'pensas, ou o CP está baixo demais no modelo.'))
    elif rpe > hi:
        base.update(estado='acima', texto=(
            f'Marcaste RPE {rpe} ({NOMES_NIVEL[nr]}), mas um treino de {classe} '
            f'costuma ser RPE {lo}–{hi}: sentiste-o mais duro do que é.' + w + fc
            + ' Pode ser fadiga acumulada, sono, calor ou um mau dia, ou o CP está '
            'alto demais para ti hoje.'))
    else:
        base.update(estado='coerente', texto=(
            f'Marcaste RPE {rpe} ({NOMES_NIVEL[nr]}) e um treino de {classe} '
            f'costuma ser RPE {lo}–{hi}: bate certo.' + w + fc))
    return base


def rpe_para_classe(res, classe, fc_max=None):
    """Volta a ler o RPE contra outra classe (a que o atleta escolheu)."""
    r = res.get('rpe') or {}
    novo = _ler_rpe(r.get('rpe'), r.get('sensacao'), res.get('minimo_pct') or 0,
                    res.get('kj_relativo') or 0, res.get('fc_perto_max_s') or 0,
                    classe, fc_max, res.get('fc_max_sessao'))
    res['rpe'] = novo
    sinais = [x for x in res.get('sinais') or [] if x.get('texto') != SINAL_RPE]
    if novo.get('estado') in ('abaixo', 'acima'):
        sinais.append({'nivel': 'atencao', 'texto': SINAL_RPE})
    res['sinais'] = sinais
    return res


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
        out.append({'nivel': 'atencao', 'texto': SINAL_RPE})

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
