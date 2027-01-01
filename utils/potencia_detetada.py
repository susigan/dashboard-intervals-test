"""Esforcos maximos de uma sessao em qualquer duracao de 1 a 60 min.

A curva gravada (power_curves) so' tem umas 13 duracoes entre 1 e 40 min.
Aqui calcula-se a melhor media de CADA duracao, segundo a segundo, a
partir do stream de potencia, e compara-se com a curva de melhores ate' a'
vespera. Uma faixa de duracoes seguidas a >= LIMIAR do melhor e' um esforco
maximo; devolve-se o pico (a duracao com a maior percentagem) e opcoes de
minuto a minuto dentro da faixa, para o atleta escolher qual juntar ao CP
Model.
"""

import math

import numpy as np

LIMIAR = 0.97
T_MIN, T_MAX = 60, 3600


def mmp_por_segundo(watts, t_min=T_MIN, t_max=T_MAX):
    """[(t, melhor media, inicio em s)] para t de t_min a t_max (limitado
    pela duracao da sessao). Buracos (None, NaN) contam como 0 W."""
    w = np.array([x if isinstance(x, (int, float)) and x == x and x > 0 else 0.0
                  for x in (watts or [])], dtype=float)
    n = len(w)
    if n < t_min:
        return []
    cs = np.concatenate(([0.0], np.cumsum(w)))
    out = []
    for t in range(t_min, min(t_max, n) + 1):
        soma = cs[t:] - cs[:-t]
        i = int(soma.argmax())
        out.append((t, float(soma[i]) / t, i))
    return out


def _interp_log(curva, t):
    """Valor da curva [{t, w}] na duracao t, interpolado em escala log."""
    pts = sorted((p['t'], p['w']) for p in curva if p.get('t') and p.get('w'))
    if not pts or t < pts[0][0] or t > pts[-1][0]:
        return None
    for (t0, w0), (t1, w1) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            if t1 == t0:
                return float(w0)
            f = math.log(t / t0) / math.log(t1 / t0)
            return w0 + (w1 - w0) * f
    return float(pts[-1][1])


def detetar(mmp, curva, cp=None, wp=None, limiar=LIMIAR):
    """Faixas de duracoes seguidas a >= limiar da curva de melhores.

    mmp: saida de mmp_por_segundo. curva: [{t, w, data}] ate' a' vespera.
    -> [{de, ate, pico: {t, w, ref, pct, inicio, modelo, pct_modelo},
         opcoes: [{t, w, pct}]}]"""
    faixas, atual = [], []
    for t, w, ini in mmp:
        ref = _interp_log(curva, t)
        if ref and w >= limiar * ref:
            atual.append((t, w, ini, ref))
        elif atual:
            faixas.append(atual)
            atual = []
    if atual:
        faixas.append(atual)
    out = []
    for f in faixas:
        t, w, ini, ref = max(f, key=lambda x: x[1] / x[3])
        mod = (cp + wp / t) if cp and wp else None
        pico = {'t': t, 'w': round(w, 1), 'ref': round(ref, 1),
                'pct': round(w / ref * 100, 1), 'inicio': ini,
                'modelo': round(mod, 1) if mod else None,
                'pct_modelo': round((w / mod - 1) * 100, 1) if mod else None}
        opcoes = [{'t': x[0], 'w': round(x[1], 1), 'pct': round(x[1] / x[3] * 100, 1)}
                  for x in f if x[0] % 60 == 0 and x[0] != t]
        out.append({'de': f[0][0], 'ate': f[-1][0], 'pico': pico, 'opcoes': opcoes})
    return out
