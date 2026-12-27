"""Pace da corrida a partir dos streams: melhores por duracao, pace ajustado
a' inclinacao (GAP), pace no recorde de potencia, custo e velocidade critica.

Tudo funcoes puras (listas in, dicionarios out) para se poderem testar sem
a Intervals.icu.

custo = (W/kg) / (m/s) = J por kg por metro. Com a potencia do Garmin no
pulso anda por 1,3-1,5; e' estavel de sessao para sessao, por isso um
recorde de potencia com um custo muito diferente do habitual quase sempre
e' erro (GPS que salta, potencia que segue o GPS).
"""
from statistics import median

V_MAX = 12.0          # m/s: acima disto num segundo e' salto do GPS
DUR_CS = (120, 180, 240, 300, 420, 600, 720, 900, 1200)   # 2 a 20 min
DESVIO_SUSPEITO = 0.12  # custo 12% fora do habitual
SALTOS_MAX = 0.025      # > 2,5% da distancia em saltos do GPS: sessao com GPS mau
DUR_GPS = 300           # abaixo de 5 min um salto do GPS pesa demais


def custo_minetti(g):
    """Custo energetico de correr (J/kg/m) num declive g (fracao), Minetti
    et al. 2002. Plano = 3,6."""
    g = max(-0.3, min(0.3, g))
    return (155.4 * g ** 5 - 30.4 * g ** 4 - 43.3 * g ** 3
            + 46.3 * g ** 2 + 19.5 * g + 3.6)


def _num(x):
    return x if isinstance(x, (int, float)) else None


def por_segundo(tempo, serie, interpolar=False):
    """Reamostra para 1 valor por segundo: o ultimo conhecido, ou a recta
    entre amostras (distancia e altitude, quando o relogio grava a cada 2-3 s)."""
    if not serie:
        return []
    if not tempo or len(tempo) != len(serie):
        return list(serie)
    pts = [((t or 0) - (tempo[0] or 0), _num(v)) for t, v in zip(tempo, serie)]
    pts = [(t, v) for t, v in pts if v is not None]
    if not pts:
        return [None] * (int((tempo[-1] or 0) - (tempo[0] or 0)) + 1)
    fim = int(pts[-1][0])
    out, j = [], 0
    for s in range(fim + 1):
        while j + 1 < len(pts) and pts[j + 1][0] <= s:
            j += 1
        t0, v0 = pts[j]
        if interpolar and j + 1 < len(pts) and pts[j + 1][0] > t0 and s > t0:
            t1, v1 = pts[j + 1]
            out.append(v0 + (v1 - v0) * (s - t0) / (t1 - t0))
        else:
            out.append(v0 if s >= t0 else None)
    return out


def distancia_limpa(dist):
    """Distancia acumulada com os saltos do GPS cortados (> V_MAX m/s)."""
    out, acc, ant = [], 0.0, None
    for d in dist:
        d = _num(d)
        if d is not None and ant is not None:
            inc = d - ant
            if 0 < inc <= V_MAX:
                acc += inc
        if d is not None:
            ant = d
        out.append(acc)
    return out


def distancia_gap(dist, alt, meia=15, g_max=0.15):
    """Distancia 'como se fosse plano': cada metro conta custo(declive)/3,6.
    O declive mede-se em ~30 s e so' com >= 20 m percorridos (a altitude do
    relogio tem ruido de 1-2 m)."""
    n = len(dist)
    if not alt or len(alt) != n:
        return list(dist)
    out, acc = [0.0] * n, 0.0
    for i in range(1, n):
        inc = dist[i] - dist[i - 1]
        a, b = max(0, i - meia), min(n - 1, i + meia)
        dd = dist[b] - dist[a]
        g = 0.0
        if dd >= 20 and _num(alt[a]) is not None and _num(alt[b]) is not None:
            g = max(-g_max, min(g_max, (alt[b] - alt[a]) / dd))
        acc += inc * custo_minetti(g) / 3.6
        out[i] = acc
    return out


def melhor_delta(acum, k):
    """(maior acum[i+k]-acum[i], i)."""
    n = len(acum)
    if n <= k:
        return None, None
    melhor, ini = None, None
    for i in range(n - k):
        d = acum[i + k] - acum[i]
        if melhor is None or d > melhor:
            melhor, ini = d, i
    return melhor, ini


def melhor_media(serie, k):
    w = [(_num(x) or 0.0) for x in serie]
    n = len(w)
    if n < k:
        return None, None
    soma = sum(w[:k])
    melhor, ini = soma, 0
    for i in range(k, n):
        soma += w[i] - w[i - k]
        if soma > melhor:
            melhor, ini = soma, i - k + 1
    return melhor / k, ini


def curvas_da_sessao(tempo, distancia, altitude, watts, peso, duracoes):
    """Para cada duracao: melhor velocidade, melhor GAP, e a velocidade e o
    declive na janela do melhor esforco de potencia. Mais o custo medio da
    sessao (so' a correr: > 1,5 m/s e potencia > 0)."""
    dist = distancia_limpa(por_segundo(tempo, distancia, interpolar=True))
    n = len(dist)
    alt = por_segundo(tempo, altitude, interpolar=True) if altitude else []
    w = por_segundo(tempo, watts) if watts else []
    gap = distancia_gap(dist, alt)
    out = {'secs': [], 'vel': [], 'gap': [], 'vel_pot': [], 'grade_pot': [],
           'watts': [], 'w_vel': []}
    for k in duracoes:
        if k >= n:
            break
        dv, iv = melhor_delta(dist, k)
        # potencia na janela do melhor pace: se o pace saltou e a potencia
        # nao (ou ao contrario), o custo denuncia o GPS
        wv = None
        if w and len(w) == n and iv is not None:
            seg = [(_num(x) or 0.0) for x in w[iv + 1:iv + k + 1]]
            wv = sum(seg) / len(seg) if seg else None
        dg, _j = melhor_delta(gap, k)
        vp = gp = wp = None
        if w and len(w) == n:
            wp, iw = melhor_media(w, k)
            if iw is not None:
                # a potencia de [iw, iw+k) corresponde a' distancia feita
                # entre o fim do segundo iw-1 e o fim do segundo iw+k-1
                a0, b0 = max(0, iw - 1), min(n - 1, iw + k - 1)
                dd = dist[b0] - (dist[a0] if iw > 0 else 0.0)
                vp = dd / k
                if alt and dd > 5 and _num(alt[a0]) is not None \
                        and _num(alt[b0]) is not None:
                    gp = (alt[b0] - alt[a0]) / dd
        out['secs'].append(k)
        out['vel'].append(round(dv / k, 3) if dv else None)
        out['gap'].append(round(dg / k, 3) if dg else None)
        out['vel_pot'].append(round(vp, 3) if vp else None)
        out['grade_pot'].append(round(gp, 4) if gp is not None else None)
        out['watts'].append(round(wp, 1) if wp else None)
        out['w_vel'].append(round(wv, 1) if wv else None)
    # custo medio a correr
    custo = None
    if w and len(w) == n and peso:
        trab = met = 0.0
        for i in range(1, n):
            # a correr: > 1,5 m/s na media de 5 s (nao parado nem a andar)
            v5 = (dist[min(n - 1, i + 2)] - dist[max(0, i - 2)]) / 4
            p = _num(w[i])
            if v5 > 1.5 and p and p > 0:
                trab += p
                met += dist[i] - dist[i - 1]
        if met > 200:
            custo = round(trab / peso / met, 3)
    out['custo'] = custo
    out['distancia'] = round(dist[-1], 1) if dist else None
    # metros que o GPS saltou (cortados acima): sessao com GPS mau
    crus = [x for x in (_num(d) for d in (distancia or [])) if x is not None]
    if crus and dist:
        out['saltos_m'] = round(max(0.0, (crus[-1] - crus[0]) - dist[-1]), 1)
    else:
        out['saltos_m'] = None
    return out


def ajustar_cs(pontos):
    """Velocidade critica: distancia = CS * t + D' (minimos quadrados).

    pontos: [(t_s, velocidade_m_s)] entre 2 e 20 min. Devolve cs (m/s),
    d_linha (m), see_pct e o previsto de cada ponto, ou None.
    """
    pts = [(t, v) for t, v in pontos if t and v and v > 0]
    if len(pts) < 3:
        return None
    xs = [t for t, _ in pts]
    ys = [t * v for t, v in pts]
    n = len(pts)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx <= 0:
        return None
    cs = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    dl = my - cs * mx
    if cs <= 0 or dl <= 0:
        return None
    prev = [(t, cs + dl / t) for t, _ in pts]
    erros = [abs((cs + dl / t) - v) / v for t, v in pts]
    see = (sum(e * e for e in erros) / max(1, n - 2)) ** 0.5 * 100
    return {'cs': round(cs, 4), 'd_linha': round(dl, 1), 'see_pct': round(see, 2),
            'n_pts': n, 'previsto': [(t, round(v, 4)) for t, v in prev]}


def custo_de(watts, peso, vel):
    if not watts or not peso or not vel:
        return None
    return round(watts / peso / vel, 3)


def gps_mau(saltos_m, distancia):
    return bool(saltos_m and distancia and saltos_m / max(1.0, distancia + saltos_m) > SALTOS_MAX)


def custo_habitual(custos):
    c = [x for x in custos if isinstance(x, (int, float)) and 0.6 < x < 3]
    return round(median(c), 3) if len(c) >= 3 else None


def estado_recorde(custo, habitual, excluido=False):
    if excluido:
        return 'excluido'
    if custo is None or habitual is None:
        return 'sem_dados'
    return 'suspeito' if abs(custo - habitual) / habitual > DESVIO_SUSPEITO else 'normal'


def pace_txt(v):
    """m/s -> 'm:ss' por km."""
    if not v or v <= 0:
        return None
    s = 1000 / v
    return f'{int(s // 60)}:{int(round(s % 60)) % 60:02d}' if round(s % 60) < 60 \
        else f'{int(s // 60) + 1}:00'
