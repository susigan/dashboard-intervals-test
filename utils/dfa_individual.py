"""DFA-a1 individual: o alfa1 do atleta no BP1 e no BP2, tirado dos treinos.

Cada bloco de trabalho dos treinos (3 min ou mais) da' um ponto: a potencia
do bloco e o alfa1 entre os 2 e os 4 min. A zona do bloco vem do teste Moxy
gravado mais recente ANTES do treino (potencia contra o BP1 e o BP2). O
corte individual e' o alfa1 que melhor separa duas zonas vizinhas.

A confianca vem de uma validacao entre fontes: o corte e' calculado com duas
fontes (aquecimento, series de sessoes com aquecimento, outros treinos) e
testado na terceira. So' quando ganha ao 0,75/0,50 fora da fonte de onde
saiu e' que conta.

Backtest de 12/2026 (97+64 sessoes, jun-2025 a dez-2026): Bike BP1 ~0,95;
Row BP1 ~0,86; o BP2 e o Ski nao batem o 0,75/0,50 de forma consistente.
No Row e no Ski o alfa1 desce depois de series, mesmo em esforco leve (Ski:
0,84 nos 4 primeiros blocos, 0,40 depois); ai' so' contam os 4 primeiros.

Tudo aqui e' calculo puro: recebe series e blocos, devolve dicts.
"""
import numpy as np

import metodos_blocos as mb

VERSAO = '2026-12-30'      # muda quando a leitura de cada bloco muda
DESDE = '2025-06-01'       # antes disto os treinos nao tem alfa1
MODALIDADES = ('Bike', 'Row', 'Ski')
DUR_MIN_S = 180
JANELA_S = (120, 240)      # alfa1 entre os 2 e os 4 min do bloco
SO_INICIO = {'Row': 4, 'Ski': 4}   # so' os N primeiros blocos da sessao
MARGEM = 0.03              # zona: <97% do BP1 abaixo; >=97% do BP2 acima
FIXO = {'BP1': 0.75, 'BP2': 0.50}
MIN_N = 5                  # blocos em cada zona para haver corte
MIN_N_ALTA = 10            # e para a confianca poder ser alta
RHO_TESTE = -0.5           # no teste, o alfa1 tem de descer com a carga
GANHA, EMPATA = 0.05, -0.02
FONTES = ('aquecimento', 'series', 'outros')


def blocos_da_sessao(tempo, watts, fc, a1, blocos, n_aquec=0):
    """Um dict por bloco de trabalho com >= 3 min.

    i: ordem do bloco na sessao (contam todos os blocos de trabalho, como na
    tab Aquecimento, para os primeiros n_aquec serem os do aquecimento).
    """
    t = mb._arr(tempo)
    w, h, a = mb._arr(watts), mb._arr(fc), mb._arr(a1)
    out = []
    ons = [b for b in (blocos or []) if b.get('on')]
    for i, b in enumerate(ons):
        t0, t1 = b['t0'], b['t1']
        if t1 - t0 < DUR_MIN_S:
            continue
        v = mb._media(t, a, t0 + JANELA_S[0], min(t0 + JANELA_S[1], t1))
        p = mb._media(t, w, t0 + 30, t1)
        if v is None or p is None:
            continue
        hf = mb._media(t, h, t1 - 60, t1)
        out.append({
            'i': i, 'w': round(p, 1), 'dur_s': int(round(t1 - t0)),
            'a1': round(v, 3), 'fc_fim': None if hf is None else round(hf, 1),
            'fonte': ('aquecimento' if i < n_aquec else
                      'series' if n_aquec else 'outros')})
    return out


def _ref(testes, mod, data):
    """Teste gravado mais recente antes da data (senao o mais antigo)."""
    c = [t for t in testes if t['mod'] == mod and t.get('bp1') and t.get('bp2')]
    if not c:
        return None
    antes = [t for t in c if t['data'] <= data]
    return max(antes, key=lambda t: t['data']) if antes else min(c, key=lambda t: t['data'])


def zona(w, bp1, bp2):
    if w < bp1 * (1 - MARGEM):
        return 1
    return 3 if w >= bp2 * (1 - MARGEM) else 2


def _acerto(lo, hi, corte):
    """Acerto equilibrado: media do acerto nas duas zonas."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    return 0.5 * ((lo >= corte).mean() + (hi < corte).mean())


def corte(lo, hi):
    """(corte, acerto) que melhor separa lo (zona de baixo) de hi."""
    if len(lo) < MIN_N or len(hi) < MIN_N:
        return None
    gs = np.round(np.arange(0.20, 1.41, 0.01), 2)
    ac = np.array([_acerto(lo, hi, g) for g in gs])
    melhores = gs[ac >= ac.max() - 1e-9]
    return round(float(np.median(melhores)), 2), round(float(ac.max()), 2)


def _veredicto(dif):
    return 'ganha' if dif >= GANHA else ('empata' if dif > EMPATA else 'perde')


def _confianca(cruz, n):
    """alta: ganha em todas as fontes (2+) com MIN_N_ALTA blocos em cada
    zona; media: ganha em pelo menos uma e nao perde em nenhuma."""
    vs = [c['veredicto'] for c in cruz]
    if len(vs) < 2 or 'perde' in vs or 'ganha' not in vs:
        return 'baixa'
    return 'alta' if vs.count('ganha') == len(vs) and min(n) >= MIN_N_ALTA else 'media'


def _faixas(pts, chave):
    """Mediana do alfa1 por faixas de 10 W em relacao ao BP (-40 a +30 W)."""
    f = {}
    for p in pts:
        k = int(np.floor((p['w'] - p[chave]) / 10.0) * 10)
        if -40 <= k <= 30:
            f.setdefault(k, []).append(p['a1'])
    return [{'de': k, 'ate': k + 10, 'a1': round(float(np.median(v)), 2), 'n': len(v)}
            for k, v in sorted(f.items())]


def calcular(blocos, testes):
    """Por modalidade: cortes, confianca, faixas de W e pontos.

    blocos: dicts com activity_id, mod, data, i, w, a1, fc_fim, fonte, rpe.
    testes: dicts com activity_id, mod, data, bp1, bp2, bp1_bpm, bp2_bpm.
    """
    ids_teste = {t['activity_id'] for t in testes}
    res = {}
    for mod in MODALIDADES:
        pts = []
        for b in blocos:
            if b['mod'] != mod or b['activity_id'] in ids_teste:
                continue
            if mod in SO_INICIO and b['i'] >= SO_INICIO[mod]:
                continue
            r = _ref(testes, mod, b['data'])
            if not r:
                continue
            p = dict(b, bp1=r['bp1'], bp2=r['bp2'], ref=r['activity_id'],
                     z=zona(b['w'], r['bp1'], r['bp2']))
            if b.get('fc_fim') and r.get('bp1_bpm') and r.get('bp2_bpm'):
                fc = b['fc_fim']
                p['zfc'] = (1 if fc < r['bp1_bpm'] - 2 else
                            3 if fc >= r['bp2_bpm'] - 2 else 2)
            pts.append(p)
        lim = {}
        for nome, a, z in (('BP1', 1, 2), ('BP2', 2, 3)):
            lo = [p['a1'] for p in pts if p['z'] == a]
            hi = [p['a1'] for p in pts if p['z'] == z]
            c = corte(lo, hi)
            lof = [p['a1'] for p in pts if p.get('zfc') == a]
            hif = [p['a1'] for p in pts if p.get('zfc') == z]
            cf = corte(lof, hif)
            cruz = []
            for fo in FONTES:
                dentro = [p for p in pts if p['fonte'] == fo]
                fora = [p for p in pts if p['fonte'] != fo]
                lo_t = [p['a1'] for p in dentro if p['z'] == a]
                hi_t = [p['a1'] for p in dentro if p['z'] == z]
                cc = corte([p['a1'] for p in fora if p['z'] == a],
                           [p['a1'] for p in fora if p['z'] == z])
                if not cc or len(lo_t) < 3 or len(hi_t) < 3:
                    continue
                ai = round(float(_acerto(lo_t, hi_t, cc[0])), 2)
                af = round(float(_acerto(lo_t, hi_t, FIXO[nome])), 2)
                cruz.append({'fonte': fo, 'corte': cc[0], 'acerto': ai,
                             'acerto_fixo': af, 'veredicto': _veredicto(ai - af)})
            conf = _confianca(cruz, [len(lo), len(hi)]) if c else None
            lim[nome] = {
                'corte': c and c[0], 'acerto': c and c[1],
                'acerto_fixo': round(float(_acerto(lo, hi, FIXO[nome])), 2) if c else None,
                'n': [len(lo), len(hi)],
                'sessoes': len({p['activity_id'] for p in pts if p['z'] in (a, z)}),
                'corte_fc': cf and cf[0], 'acerto_fc': cf and cf[1], 'n_fc': [len(lof), len(hif)],
                'cruzada': cruz, 'confianca': conf,
                'usar': c[0] if c and conf in ('alta', 'media') else FIXO[nome],
            }
        res[mod] = {
            'limiares': lim,
            'n_blocos': len(pts),
            'n_sessoes': len({p['activity_id'] for p in pts}),
            'so_inicio': SO_INICIO.get(mod),
            'faixas_bp1': _faixas(pts, 'bp1'),
            'faixas_bp2': _faixas(pts, 'bp2'),
            'pontos': [[round(100 * p['w'] / p['bp2'], 1), p['a1'], p['z'], p['data'],
                        round(p['w']), p['fonte'], p.get('rpe'), p['i'] + 1,
                        round(100 * p['bp1'] / p['bp2'], 1)]
                       for p in pts],
        }
    return res


def alfa_desce(blocos_teste):
    """Spearman entre a potencia e o alfa1 dos degraus (None se < 4)."""
    if len(blocos_teste) < 4:
        return None
    o_w = mb._ordens([b['w'] for b in blocos_teste])
    o_a = mb._ordens([b['a1'] for b in blocos_teste])
    if o_w.std() == 0 or o_a.std() == 0:
        return None
    return round(float(np.corrcoef(o_w, o_a)[0, 1]), 2)


def bp_pelo_alfa(blocos_teste, alvo):
    """Potencia em que o alfa1 (2-4 min) dos degraus de um teste cruza o
    alvo. None se nao cruza ou se o alfa1 nao desce com a carga."""
    rho = alfa_desce(blocos_teste)
    if rho is None or rho > RHO_TESTE:
        return None
    bs = sorted(blocos_teste, key=lambda b: b['w'])
    w = mb.cruzamento([b['w'] for b in bs], [b['a1'] for b in bs], alvo)
    return None if w is None else round(w)
