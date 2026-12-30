"""Limiares a partir dos valores de cada bloco de trabalho.

O que mudou em relacao aos metodos antigos da tab Moxy:
  - cada bloco entra com o valor do ULTIMO MINUTO (FC, respiracao, SmO2,
    HHb), nao com a media do bloco inteiro, que mistura a subida inicial;
  - so' entram blocos de trabalho com pelo menos 2 min (fora REST e blocos
    curtos);
  - cada sinal da' BP1 e BP2 por 3 segmentos (duas quebras), Dmax e Dmax
    modificado; o RPE por interpolacao em 4 e 7; o DFA-a1 em 0,75 e 0,50;
  - num protocolo de blocos constantes (VST) le-se a DERIVA depois dos 90 s
    de cada bloco: abaixo do BP2 deve estabilizar, acima deve derivar.

Tudo aqui e' calculo puro: recebe series e blocos, devolve dicts.
"""
import numpy as np

BLOCO_MIN_S = 120        # blocos mais curtos nao entram
ULTIMO_S = 60            # valor do bloco = media do ultimo minuto
ESTAVEL_DESDE_S = 90     # deriva medida a partir daqui
A1_S = 120               # DFA-a1: media dos ultimos 2 min
# Deriva a partir da qual o bloco "nao estabiliza" (VST)
DERIVA_SMO2_PCT_MIN = -0.5   # SmO2 a descer mais do que isto
# FC a subir mais do que isto. Entre o BP1 e o BP2 (dominio pesado) a FC
# ainda sobe 2-3 bpm/min em blocos de 4-6 min; acima do BP2, 4-8. Corte de
# 3 tirado do backtest de 12/2026 nas 3 VST, a validar.
DERIVA_FC_BPM_MIN = 3.0
# fR a subir mais do que isto (resp/min por min). Backtest de 12/2026 nas 3
# VST: 0,3-1,7 nos blocos leves, 2,5-4 nos mais pesados. Corte a validar.
DERIVA_FR_POR_MIN = 2.0
RPE_BP1, RPE_BP2 = 4, 7
# Selecao automatica dos sinais, teste a teste:
#  - num teste em degraus, as quebras de 3 segmentos de um sinal so' contam
#    se o BIC preferir 1 ou 2 quebras a uma reta (precisa de 6+ degraus);
#  - na respiracao, a quebra tem de ser uma aceleracao (VT1 e VT2);
#  - numa VST, um sinal so' informa o veredicto se a sua deriva crescer com
#    a potencia dos blocos (correlacao de ordem >= RHO_INFORMA no sentido
#    esperado). O veredicto e' a maioria dos sinais que informam.
MIN_DEGRAUS_BIC = 6
RHO_INFORMA = 0.5
A1_BP1, A1_BP2 = 0.75, 0.50

# sinal -> (canal, nome, inverter): o SmO2 desce com a carga, inverte-se
# para que todos os sinais subam e as quebras se leiam da mesma maneira
SINAIS = (
    ('smo2', 'SmO2', True),
    ('hhb', 'HHb', False),
    ('heartrate', 'FC', False),
    ('respiration', 'Respiração', False),
)


def _arr(v):
    return np.array([np.nan if x is None else float(x) for x in (v or [])], float)


def _media(t, y, a, b):
    if y is None or not len(y):
        return None
    n = min(len(t), len(y))
    m = (t[:n] >= a) & (t[:n] < b)
    v = y[:n][m]
    v = v[~np.isnan(v)]
    return float(v.mean()) if len(v) else None


def _declive_por_min(t, y, a, b):
    if y is None or not len(y):
        return None
    n = min(len(t), len(y))
    tt, yy = t[:n], y[:n]
    m = (tt >= a) & (tt < b) & ~np.isnan(yy)
    if m.sum() < 10:
        return None
    return float(np.polyfit(tt[m], yy[m], 1)[0] * 60)


def valores_por_bloco(tempo, canais, blocos, rpe_por_t0=None):
    """Um dict por bloco de trabalho com >= BLOCO_MIN_S.

    blocos: [{'t0','t1','on','watts_medio'}] (como /api/moxy/dados devolve).
    rpe_por_t0: {t0: rpe} opcional.
    """
    t = _arr(tempo)
    ser = {k: _arr(canais.get(k)) if canais.get(k) else None
           for k in ('smo2', 'heartrate', 'respiration', 'dfa_a1', 'thb')}
    hhb = canais.get('hhb') or canais.get('hhb_calc')
    ser['hhb'] = _arr(hhb) if hhb else None
    rpe_por_t0 = rpe_por_t0 or {}
    out = []
    for b in blocos or []:
        if not b.get('on'):
            continue
        t0, t1 = float(b['t0']), float(b['t1'])
        if t1 - t0 < BLOCO_MIN_S:
            continue
        r = {'t0': t0, 't1': t1, 'duracao_s': round(t1 - t0),
             'watts': round(float(b.get('watts_medio') or 0), 1)}
        for k in ('smo2', 'hhb', 'heartrate', 'respiration', 'thb'):
            y = ser.get(k)
            fim = _media(t, y, t1 - ULTIMO_S, t1)
            r[k + '_fim'] = None if fim is None else round(fim, 2)
            d = _declive_por_min(t, y, t0 + ESTAVEL_DESDE_S, t1)
            r[k + '_deriva'] = None if d is None else round(d, 2)
        a1 = _media(t, ser.get('dfa_a1'), t1 - A1_S, t1)
        r['dfa_a1'] = None if a1 is None else round(a1, 2)
        rpe = rpe_por_t0.get(t0)
        if rpe is None:
            rpe = next((v for k, v in rpe_por_t0.items()
                        if abs(float(k) - t0) <= 1.0), None)
        r['rpe'] = rpe
        out.append(r)
    return out


# ── metodos sobre uma curva sinal x potencia ─────────────────────────────

def _validos(x, y):
    p = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    return np.array([a for a, _ in p], float), np.array([b for _, b in p], float)


def dmax(x, y, modificado=False):
    """Dmax (Cheng) e Dmax modificado (Bishop) sobre um polinomio de 3.o grau."""
    x, y = _validos(x, y)
    if len(x) < 4:
        return None
    c = np.polyfit(x, y, 3)
    xf = np.linspace(x[0], x[-1], 400)
    yf = np.polyval(c, xf)
    i0 = 0
    if modificado:
        d = np.diff(y)
        acima = d > d.mean()
        i0 = int(np.argmax(acima)) if acima.any() else 0
    xa, ya, xb, yb = x[i0], np.polyval(c, x[i0]), x[-1], yf[-1]
    m = xf >= xa
    dist = np.abs((yb - ya) * xf[m] - (xb - xa) * yf[m] + xb * ya - yb * xa)
    return float(xf[m][np.argmax(dist)])


def tres_segmentos(x, y, passos=80):
    """Duas quebras por regressao segmentada (3 rectas continuas)."""
    x, y = _validos(x, y)
    if len(x) < 5:
        return None
    g = np.linspace(x[1], x[-2], passos)
    melhor = None
    for a in g:
        for b in g:
            if b <= a + 10:
                continue
            X = np.c_[np.ones_like(x), x, np.maximum(0, x - a), np.maximum(0, x - b)]
            co = np.linalg.lstsq(X, y, rcond=None)[0]
            rss = float(((X @ co - y) ** 2).sum())
            if melhor is None or rss < melhor[0]:
                melhor = (rss, a, b)
    return float(melhor[1]), float(melhor[2])


def _rss_quebras(x, y, k, passos=60):
    """Menor soma dos residuos com k quebras (0, 1 ou 2), rectas continuas."""
    if k == 0:
        X = np.c_[np.ones_like(x), x]
        co = np.linalg.lstsq(X, y, rcond=None)[0]
        return float(((X @ co - y) ** 2).sum())
    g = np.linspace(x[1], x[-2], passos)
    melhor = None
    for a in g:
        for b in (g if k == 2 else (None,)):
            if b is not None and b <= a + 10:
                continue
            cols = [np.ones_like(x), x, np.maximum(0, x - a)]
            if b is not None:
                cols.append(np.maximum(0, x - b))
            X = np.column_stack(cols)
            co = np.linalg.lstsq(X, y, rcond=None)[0]
            r = float(((X @ co - y) ** 2).sum())
            if melhor is None or r < melhor:
                melhor = r
    return melhor


def quebras_bic(x, y):
    """Quantas quebras (0, 1, 2) o BIC prefere; None com poucos degraus."""
    x, y = _validos(x, y)
    n = len(x)
    if n < MIN_DEGRAUS_BIC:
        return None
    bic = {}
    for k, p in ((0, 2), (1, 4), (2, 6)):
        if n > p:
            bic[k] = n * np.log(max(_rss_quebras(x, y, k), 1e-9) / n) + p * np.log(n)
    return min(bic, key=bic.get)


def declives(x, y, a, b):
    """Declive de cada um dos 3 segmentos, com as quebras em a e b."""
    x, y = _validos(x, y)
    X = np.c_[np.ones_like(x), x, np.maximum(0, x - a), np.maximum(0, x - b)]
    co = np.linalg.lstsq(X, y, rcond=None)[0]
    return float(co[1]), float(co[1] + co[2]), float(co[1] + co[2] + co[3])


def cruzamento(x, y, alvo):
    """Potencia em que a curva passa pelo alvo (interpolacao linear)."""
    pares = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    for (a, ya), (b, yb) in zip(pares, pares[1:]):
        if (ya - alvo) * (yb - alvo) <= 0 and ya != yb:
            return a + (alvo - ya) / (yb - ya) * (b - a)
    return None


def _fc_em(blocos, w):
    x, y = _validos([b['watts'] for b in blocos], [b.get('heartrate_fim') for b in blocos])
    if w is None or len(x) < 2:
        return None
    return round(float(np.interp(w, x, y)))


def metodos_degraus(blocos):
    """Estimativas de BP1 e BP2 de cada metodo, num teste em degraus.

    Devolve [{'limiar','sinal','metodo','watts','bpm'}].
    """
    x = [b['watts'] for b in blocos]
    est = []

    def add(lim, sinal, metodo, w, fora=None):
        if w is None:
            return
        e = {'limiar': lim, 'sinal': sinal, 'metodo': metodo,
             'watts': round(w, 1), 'bpm': _fc_em(blocos, w)}
        if fora:
            e['descartado'] = fora
        est.append(e)

    for canal, nome, inv in SINAIS:
        y = [None if b.get(canal + '_fim') is None else
             (-b[canal + '_fim'] if inv else b[canal + '_fim']) for b in blocos]
        s3 = tres_segmentos(x, y)
        if s3:
            fora = [None, None]
            if quebras_bic(x, y) == 0:
                fora = ['o sinal é uma reta neste teste (o BIC prefere 0 '
                        'quebras): sem limiar a ler'] * 2
            elif canal == 'respiration':
                d = declives(x, y, *s3)
                for i in (0, 1):
                    if d[i + 1] <= d[i]:
                        fora[i] = ('a fR abranda nesta quebra (início de '
                                   'patamar); um limiar ventilatório acelera')
            add('BP1', nome, '3 segmentos (último minuto)', s3[0], fora[0])
            add('BP2', nome, '3 segmentos (último minuto)', s3[1], fora[1])
        add('BP2', nome, 'Dmax (último minuto)', dmax(x, y))
        add('BP2', nome, 'Dmax modificado (último minuto)', dmax(x, y, True))
    rpe = [b.get('rpe') for b in blocos]
    add('BP1', 'RPE', f'RPE {RPE_BP1}', cruzamento(x, rpe, RPE_BP1))
    add('BP2', 'RPE', f'RPE {RPE_BP2}', cruzamento(x, rpe, RPE_BP2))
    a1 = [b.get('dfa_a1') for b in blocos]
    add('BP1', 'DFA-α1', f'α1 = {A1_BP1}', cruzamento(x, a1, A1_BP1))
    add('BP2', 'DFA-α1', f'α1 = {A1_BP2}', cruzamento(x, a1, A1_BP2))
    return est


def _ordens(v):
    return np.argsort(np.argsort(np.asarray(v, float)))


def informa(ws, ds, sentido):
    """Correlacao de ordem (Spearman) entre a potencia e a deriva de um
    sinal, no sentido esperado (+1: sobe com a carga; -1: desce). None com
    menos de 4 blocos ou sinal constante."""
    p = [(w, d) for w, d in zip(ws, ds) if w is not None and d is not None]
    if len(p) < 4:
        return None
    a, b = _ordens([q[0] for q in p]), _ordens([q[1] for q in p])
    if a.std() == 0 or b.std() == 0:
        return None
    return round(float(sentido * np.corrcoef(a, b)[0, 1]), 2)


# sinal -> (sentido em que deriva com a carga, estavel(deriva))
DERIVA_SINAIS = {
    'smo2': (-1, lambda v: v >= DERIVA_SMO2_PCT_MIN),
    'fc': (1, lambda v: v <= DERIVA_FC_BPM_MIN),
    'fr': (1, lambda v: v < DERIVA_FR_POR_MIN),
}


def estabilidade_por_maioria(linhas):
    """linhas: [{'w', 'smo2', 'fc', 'fr'}] com a deriva de cada sinal.

    Devolve (sinais, estavel_por_linha): para cada sinal o rho e se informa;
    cada bloco estabiliza se a maioria dos sinais que informam estabiliza
    (empate = deriva). Sem sinais que informem, None.
    """
    ws = [l.get('w') for l in linhas]
    sinais = {}
    for k, (sentido, _) in DERIVA_SINAIS.items():
        r = informa(ws, [l.get(k) for l in linhas], sentido)
        sinais[k] = {'rho': r, 'informa': r is not None and r >= RHO_INFORMA}
    usar = [k for k in DERIVA_SINAIS if sinais[k]['informa']]
    out = []
    for l in linhas:
        v = [DERIVA_SINAIS[k][1](l[k]) for k in usar if l.get(k) is not None]
        out.append(None if not v else sum(v) > len(v) / 2)
    return sinais, out


def confirmacao_blocos(blocos, bp2_de=None):
    """Blocos constantes (VST): cada bloco estabiliza ou deriva?

    Abaixo do BP2 o SmO2 e a FC devem estabilizar; acima devem derivar.
    Devolve a classificacao por bloco e o MLSS por cada sinal: entre o
    ultimo bloco que estabiliza e o primeiro que deriva.
    """
    linhas = []
    for b in sorted(blocos, key=lambda z: z['watts']):
        ds, df, dr = b.get('smo2_deriva'), b.get('heartrate_deriva'), b.get('respiration_deriva')
        linhas.append({
            'watts': b['watts'], 'duracao_s': b['duracao_s'],
            'smo2_deriva': ds, 'fc_deriva': df, 'fr_deriva': dr,
            'smo2_estavel': None if ds is None else ds >= DERIVA_SMO2_PCT_MIN,
            'fc_estavel': None if df is None else df <= DERIVA_FC_BPM_MIN,
            'fr_estavel': None if dr is None else dr < DERIVA_FR_POR_MIN,
            'abaixo_do_bp2': None if bp2_de is None else b['watts'] < bp2_de,
        })

    def mlss(chave):
        est = [l for l in linhas if l[chave] is not None]
        if not est:
            return None
        ok = [l['watts'] for l in est if l[chave]]
        nao = [l['watts'] for l in est if not l[chave]]
        if not nao:
            return {'acima_de': max(ok), 'nota': 'todos os blocos estabilizam'}
        if not ok:
            return {'abaixo_de': min(nao), 'nota': 'nenhum bloco estabiliza'}
        primeiro_nao = min(nao)
        ultimo_ok = max((w for w in ok if w < primeiro_nao), default=None)
        if ultimo_ok is None:
            return {'abaixo_de': primeiro_nao,
                    'nota': 'o bloco mais leve já deriva'}
        return {'entre': [ultimo_ok, primeiro_nao],
                'watts': round((ultimo_ok + primeiro_nao) / 2, 1),
                'irregular': any(l[chave] for l in est if l['watts'] > primeiro_nao)}

    sinais, maioria = estabilidade_por_maioria(
        [{'w': l['watts'], 'smo2': l['smo2_deriva'], 'fc': l['fc_deriva'],
          'fr': l['fr_deriva']} for l in linhas])
    for l, m in zip(linhas, maioria):
        l['estavel'] = m
    conf = None
    if bp2_de is not None:
        abaixo = [l for l in linhas if l['abaixo_do_bp2'] and l['estavel'] is not None]
        acima = [l for l in linhas if l['abaixo_do_bp2'] is False and l['estavel'] is not None]
        conf = {
            'abaixo_estaveis': sum(1 for l in abaixo if l['estavel']),
            'abaixo_total': len(abaixo),
            'acima_derivam': sum(1 for l in acima if not l['estavel']),
            'acima_total': len(acima),
        }
        conf['confirma'] = bool(abaixo or acima) and \
            conf['abaixo_estaveis'] == conf['abaixo_total'] and \
            conf['acima_derivam'] == conf['acima_total']
    return {'blocos': linhas, 'mlss_smo2': mlss('smo2_estavel'),
            'mlss_fc': mlss('fc_estavel'), 'mlss_fr': mlss('fr_estavel'),
            'sinais': sinais, 'confirmacao_bp2': conf,
            'criterio': (f'estável: SmO2 a descer menos de '
                         f'{abs(DERIVA_SMO2_PCT_MIN)} %/min, FC a subir menos '
                         f'de {DERIVA_FC_BPM_MIN} bpm/min e fR a subir menos de '
                         f'{DERIVA_FR_POR_MIN} resp/min por min, a partir dos '
                         f'{ESTAVEL_DESDE_S} s do bloco; o bloco estabiliza '
                         f'se a maioria dos sinais que informam esta VST '
                         f'(rho >= {RHO_INFORMA}) estabiliza')}


def mediana(vs):
    vs = sorted(v for v in vs if v is not None)
    if not vs:
        return None
    n = len(vs)
    return vs[n // 2] if n % 2 else (vs[n // 2 - 1] + vs[n // 2]) / 2


def consenso_degraus(est, passo=0.0):
    """Mediana das estimativas de cada limiar, com a regra de ordem.

    O BP1 sai primeiro. Uma estimativa de BP2 que nao fica pelo menos um
    degrau (passo, em W) acima dele nao se distingue do BP1 -- e' a mesma
    quebra -- e sai da mediana: marca-se com 'descartado' e continua na
    tabela. Acontece quando o sinal fica plano e depois cai (SmO2 no remo):
    o Dmax classico apanha o inicio da queda, que e' o BP1.
    """
    out = {}
    bp1_w = None
    passo = float(passo or 0.0)
    for L in ('BP1', 'BP2'):
        usar = []
        for e in est:
            if e['limiar'] != L or e.get('descartado'):
                continue
            if L == 'BP2' and bp1_w is not None and e['watts'] is not None \
                    and e['watts'] < bp1_w + passo:
                e['descartado'] = (
                    'a menos de um degrau (%d W) do BP1 (%d W): é a mesma '
                    'quebra, não um 2.º limiar' % (round(passo), round(bp1_w)))
                continue
            usar.append(e)
        ws = sorted(e['watts'] for e in usar if e['watts'] is not None)
        w, bpm = mediana(ws), mediana([e['bpm'] for e in usar])
        w = None if w is None else round(w, 1)
        bpm = None if bpm is None else round(bpm)
        if L == 'BP1':
            bp1_w = w
        out[L.lower()] = {
            'watts': w, 'bpm': bpm, 'n': len(ws),
            'descartados': sum(1 for e in est if e['limiar'] == L
                               and e.get('descartado')),
            'q1': round(float(ws[len(ws) // 4]), 1) if ws else None,
            'q3': round(float(ws[(3 * len(ws)) // 4]), 1) if ws else None}
    out['ok'] = bool(out['bp1']['watts'] and out['bp2']['watts']
                     and out['bp1']['watts'] < out['bp2']['watts'])
    return out


def passo_degraus(blocos):
    """Incremento tipico entre degraus (mediana das diferencas de carga)."""
    ws = [b.get('watts') for b in blocos if b.get('watts') is not None]
    d = [b - a for a, b in zip(ws, ws[1:]) if b > a]
    return float(mediana(d)) if d else 0.0


def avaliar(valor, faixa, tolerancia=10):
    """'dentro', 'perto' (a <= tolerancia) ou 'longe' de uma faixa (de, ate)."""
    if valor is None or not faixa:
        return None
    de, ate = faixa
    if de <= valor <= ate:
        return {'estado': 'dentro', 'diferenca': 0}
    d = valor - ate if valor > ate else valor - de
    return {'estado': 'perto' if abs(d) <= tolerancia else 'longe',
            'diferenca': round(d)}
