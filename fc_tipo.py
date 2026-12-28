"""Tipo de treino pela FC: leve / moderado / pesado, em % da FC maxima.

A FC maxima e' a maior FC ja registada na modalidade (todo o historico
sincronizado). As 3 zonas:
    leve      60-82% da FCmax
    moderado  83-87%
    pesado    88-100%
O tipo da sessao e' a zona do pico de FC da sessao. A volta de cada limite ha
uma margem de MARGEM pontos: ai a sessao fica "na fronteira" e aceita as duas
zonas. Na analise do ultimo ano (294 sessoes com RPE) o pico bateu com o RPE
em 73% das sessoes sem margem e em 78% com +-1 ponto.

So' classifica, nao grava nada: serve para comparar com o RPE e ir
acompanhando a concordancia (resumo das ultimas sessoes da modalidade).
"""

from api_client import norm_tipo, num

LIMITES = (0.60, 0.83, 0.88)          # inicio de cada zona, fracao da FCmax
MARGEM = 0.01                          # +-1 ponto percentual a volta de 83% e 88%
NOMES = ('leve', 'moderado', 'pesado')
N_RESUMO = 60                          # sessoes recentes para a concordancia


def _zona(p):
    if p is None or p < LIMITES[0]:
        return None
    return 2 if p >= LIMITES[2] else 1 if p >= LIMITES[1] else 0


def zonas_aceites(p, margem=MARGEM):
    """Zona do pico e, se estiver na fronteira, tambem a vizinha."""
    s = {z for z in (_zona(p - margem), _zona(p), _zona(p + margem)) if z is not None}
    return sorted(s)


def nivel_rpe(rpe):
    """RPE em 3 niveis, os mesmos do W': <=4 leve, 5-6 moderado, >=7 pesado."""
    rpe = num(rpe)
    if not rpe:
        return None
    return 0 if rpe <= 4 else 1 if rpe <= 6 else 2


def fcmax_por_modalidade(acts):
    """{modalidade: {'bpm', 'data', 'id'}} com a maior FC de sempre."""
    out = {}
    for a in acts or []:
        m, fc = norm_tipo(a.get('type')), num(a.get('max_heartrate'))
        if fc and fc > (out.get(m) or {}).get('bpm', 0):
            out[m] = {'bpm': fc, 'data': (a.get('start_date_local') or '')[:10],
                      'id': a.get('id')}
    return out


def tempos(hist, fcmax):
    """Segundos em cada uma das 3 zonas, a partir do histograma de FC
    (faixas de bpm; uma faixa que atravessa um limite e' repartida)."""
    t = [0.0, 0.0, 0.0]
    for b in hist or []:
        lo, hi, s = num(b.get('min')), num(b.get('max')) + 1, num(b.get('secs'))
        if hi <= lo:
            continue
        for k in range(3):
            a = fcmax * LIMITES[k]
            c = fcmax * LIMITES[k + 1] if k < 2 else float('inf')
            t[k] += s * max(0.0, min(hi, c) - max(lo, a)) / (hi - lo)
    return [round(x) for x in t]


def classificar(pico, fcmax, rpe):
    if not pico or not fcmax:
        return None
    p = pico / fcmax
    zs = zonas_aceites(p)
    nr = nivel_rpe(rpe)
    return {'pct': round(p * 100, 1), 'zonas': zs,
            'nomes': [NOMES[z] for z in zs],
            'fronteira': len(zs) > 1,
            'nivel_rpe': nr, 'nome_rpe': NOMES[nr] if nr is not None else None,
            'bate': (nr in zs) if (nr is not None and zs) else None,
            'distancia': (min(abs(nr - z) for z in zs) if (nr is not None and zs) else None)}


def resumo(acts, modalidade, fcmax, n=N_RESUMO):
    """Concordancia FC x RPE nas ultimas n sessoes da modalidade com FC e RPE."""
    sess = [a for a in acts or []
            if norm_tipo(a.get('type')) == modalidade
            and num(a.get('max_heartrate')) and nivel_rpe(a.get('icu_rpe')) is not None]
    sess.sort(key=lambda a: a.get('start_date_local') or '', reverse=True)
    sess = sess[:n]
    cont = {'bate': 0, 'um_nivel': 0, 'dois_niveis': 0, 'fronteira': 0,
            'fc_mais_pesada': 0, 'fc_mais_leve': 0}
    for a in sess:
        c = classificar(num(a.get('max_heartrate')), fcmax, a.get('icu_rpe'))
        if not c or c['bate'] is None:
            continue
        cont['fronteira'] += c['fronteira']
        if c['bate']:
            cont['bate'] += 1
            continue
        cont['um_nivel' if c['distancia'] == 1 else 'dois_niveis'] += 1
        if min(c['zonas']) > c['nivel_rpe']:
            cont['fc_mais_pesada'] += 1
        else:
            cont['fc_mais_leve'] += 1
    total = sum(cont[k] for k in ('bate', 'um_nivel', 'dois_niveis'))
    return {'n': total, **cont,
            'desde': (sess[-1].get('start_date_local') or '')[:10] if sess else None}


def da_atividade(act, hist, acts):
    """Tudo o que a pagina da atividade mostra."""
    mod = norm_tipo(act.get('type'))
    ref = fcmax_por_modalidade(acts).get(mod)
    pico = num(act.get('max_heartrate'))
    if not pico:
        return None
    fcmax = max(ref['bpm'] if ref else 0, pico)
    if not ref or pico > ref['bpm']:
        ref = {'bpm': pico, 'data': (act.get('start_date_local') or '')[:10], 'id': act.get('id')}
    c = classificar(pico, fcmax, act.get('icu_rpe'))
    return {'modalidade': mod, 'fcmax': ref, 'pico': pico,
            'limites_bpm': [round(fcmax * x) for x in LIMITES],
            'margem_pts': round(MARGEM * 100),
            'tempos': tempos(hist, fcmax),
            'classe': c, 'rpe': num(act.get('icu_rpe')) or None,
            'resumo': resumo(acts, mod, fcmax)}
