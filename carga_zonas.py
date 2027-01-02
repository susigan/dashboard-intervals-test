"""Carga Z por semana e fase do mês, a partir do tempo em Z1/Z2/Z3.

Puro: sem base de dados nem rede. Entra a lista de atividades de
/api/atividades (date, type, z1_sec, z2_sec, z3_sec, duration_min).
Carga Z = min_Z1 × 1 + min_Z2 × 2 + min_Z3 × 4, só em treinos cíclicos.
A classe da semana é acertada pelas sessões: RPE 5–7 (moderadas) e SIT/HIIT
(campo 'sit_hiit', detetado nos intervalos por zonas_potencia).
Não tem relação com icu_training_load, TRIMP ou XSS.
"""
import re
from datetime import date, timedelta

PESOS = (1, 2, 4)          # Z1, Z2, Z3 (backtest contra o plano, 2027-01-02)
PESOS_FASE_MES = (1, 2, 3)  # a fase do mês manteve a regra validada com 1/2/3
RPE_MODERADO = (5, 7)       # sessão moderada (threshold/tempo), se não for SIT/HIIT
MIN_SESSOES_AJUSTE = 2      # sessões por semana para o ajuste da classe
# Sessão de teste pelas tags (decisão do utilizador, 2027-01-02): Moxy, VST, VT1,
# tudo com «test», ou distância/tempo (5min, 2km, 500m). SFT nunca é teste.
TAG_TESTE = re.compile(r'test|moxy|vst|vt1|^\d+(?:[.,]\d+)?\s*(?:min|km|m)$', re.I)
TAGS_NAO_TESTE = {'SFT'}
CORTE_RECUPERACAO = 0.75   # carga < 0,75 × referência → Recuperação
JANELA_BASE = 26           # semanas anteriores usadas para o corte de Base (6 meses)
QUANTIL_BASE = 0.25        # Base = carga por minuto abaixo do 1.º quartil dessas semanas
PONTOS_FASE = 5.0          # pontos percentuais acima da referência
SEMANAS_REF = 12           # janela de referência (semanas)
MIN_SEMANAS_REF = 6        # semanas válidas mínimas na janela
MIN_HIT_Z3 = 10.0          # min em Z3 num dia para contar dia HIT
MIN_MIT_Z2 = 30.0          # min em Z2 num dia para contar dia MIT
NIVEL_ALTO = 1.20          # carga média do mês > 120 % da referência
NIVEL_BAIXO = 0.80         # carga média do mês < 80 % da referência
COBERTURA_MIN = 0.80       # fração mínima de treinos cíclicos com zonas
CICLICOS_PADRAO = ('Bike', 'Row', 'Run', 'Ski')


def e_teste(tags):
    if isinstance(tags, str):
        tags = tags.split(',')
    return any(t.strip().upper() not in TAGS_NAO_TESTE and TAG_TESTE.search(t.strip())
               for t in (tags or []) if t and t.strip())


def _seg(d):
    return d - timedelta(days=d.weekday())


def _minutos(r):
    return [(float(r.get(k) or 0)) / 60.0 for k in ('z1_sec', 'z2_sec', 'z3_sec')]


def _semana_vazia(seg):
    return {'seg': seg.isoformat(), 'treinos': 0, 'com_zonas': 0, 'min': [0.0, 0.0, 0.0],
            'horas_cic_min': 0.0, 'dias': {}, 'moderadas': 0, 'sit_hiit': 0, 'testes': 0}


def _agrupar(acts, ciclicos):
    sem = {}
    for r in acts:
        if r.get('type') not in ciclicos or not r.get('date'):
            continue
        d = date.fromisoformat(r['date'][:10])
        s = sem.setdefault(_seg(d), _semana_vazia(_seg(d)))
        s['treinos'] += 1
        s['horas_cic_min'] += float(r.get('duration_min') or 0)
        rpe = r.get('rpe')
        if e_teste(r.get('tags')):
            s['testes'] += 1              # teste: não conta como SIT/HIIT nem moderada
        elif r.get('sit_hiit'):
            s['sit_hiit'] += 1
        elif isinstance(rpe, (int, float)) and RPE_MODERADO[0] <= rpe <= RPE_MODERADO[1]:
            s['moderadas'] += 1
        m = _minutos(r)
        if sum(m) <= 0:
            continue                      # sem zonas: dado em falta, não carga zero
        s['com_zonas'] += 1
        for k in range(3):
            s['min'][k] += m[k]
        dia = s['dias'].setdefault(d.isoformat(), [0.0, 0.0, 0.0])
        for k in range(3):
            dia[k] += m[k]
    return sem


def _carga(mins, p=None):
    p = p or PESOS
    return mins[0] * p[0] + mins[1] * p[1] + mins[2] * p[2]


def _dias_hit_mit(s):
    hit = sum(1 for v in s['dias'].values() if v[2] >= MIN_HIT_Z3)
    mit = sum(1 for v in s['dias'].values() if v[1] >= MIN_MIT_Z2)
    return hit, mit


def _quantil(v, q):
    v = sorted(v)
    pos = (len(v) - 1) * q
    i = int(pos)
    return v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (pos - i)


def classificar_semana(mins, referencia, corte_base, moderadas=0, sit_hiit=0):
    """Regra da semana, por ordem. Sem referência ou sem corte → sem classe."""
    c = classe_carga(mins, referencia, corte_base)
    return ajustar(c, moderadas, sit_hiit)


def ajustar(c, moderadas, sit_hiit):
    """Acerto pelas sessões. Recuperação (e sem classe) fica como está."""
    n = MIN_SESSOES_AJUSTE
    if c in ('Base', 'VO2') and moderadas >= n and sit_hiit < n:
        return 'Threshold'
    if c == 'Threshold' and sit_hiit >= n and moderadas < n:
        return 'VO2'
    return c


def classe_carga(mins, referencia, corte_base):
    """Só pela Carga Z."""
    carga = _carga(mins)
    tot = sum(mins)
    if not tot or referencia is None or corte_base is None:
        return None
    if carga < CORTE_RECUPERACAO * referencia:
        return 'Recuperação'
    if carga / tot < corte_base:
        return 'Base'
    if mins[2] * PESOS[2] >= mins[1] * PESOS[1]:
        return 'VO2'
    return 'Threshold'


def classificar_mes(pct, pct_ref, hit, hit_ref, mit, mit_ref):
    """pct e pct_ref: % de cada zona na carga (Z1, Z2, Z3)."""
    dif = [pct[k] - pct_ref[k] for k in range(3)]
    acima = [k for k in range(3) if dif[k] >= PONTOS_FASE]
    if acima:
        k = max(acima, key=lambda i: (dif[i], i))     # empate: a mais intensa
        return ('Base', 'Threshold', 'VO2')[k], 'Z%d está %s pontos acima da referência' % (k + 1, _pt(dif[k]))
    if hit > hit_ref:
        return 'VO2', 'nenhuma zona 5 pontos acima; dias HIT/sem %s > %s' % (_pt(hit), _pt(hit_ref))
    if mit > mit_ref:
        return 'Threshold', 'nenhuma zona 5 pontos acima; dias MIT/sem %s > %s' % (_pt(mit), _pt(mit_ref))
    return 'Base', 'nenhuma zona 5 pontos acima e dias HIT e MIT sem subir'


def _pt(x):
    return ('%.1f' % x).replace('.', ',')


def calcular(acts, hoje=None, ciclicos=CICLICOS_PADRAO):
    hoje = hoje or date.today()
    seg_hoje = _seg(hoje)
    sem = _agrupar(acts, set(ciclicos))
    tot_sem = _totais(acts)
    if not sem:
        return {'semanas': [], 'meses': []}
    ini = min(sem)
    todas = []
    s = ini
    while s <= seg_hoje:
        todas.append(sem.get(s) or _semana_vazia(s))
        s += timedelta(days=7)

    def estado(w):
        if date.fromisoformat(w['seg']) == seg_hoje:
            return 'em curso'
        if not w['treinos']:
            return 'sem treino'
        if w['com_zonas'] < COBERTURA_MIN * w['treinos']:
            return 'dados incompletos'
        return 'ok'

    for w in todas:
        w['estado'] = estado(w)
        w['carga'] = _carga(w['min'])
        tot = sum(w['min'])
        w['por_min'] = w['carga'] / tot if tot else None
        w['contrib'] = [w['min'][k] * PESOS[k] / w['carga'] if w['carga'] else 0 for k in range(3)]
        w['hit'], w['mit'] = _dias_hit_mit(w)

    def valida(w):
        return w['estado'] == 'ok' and w['carga'] > 0

    def ref_antes(i):
        jan = [w for w in todas[max(0, i - SEMANAS_REF):i] if valida(w)]
        return jan if len(jan) >= MIN_SEMANAS_REF else None

    def corte_antes(i):
        v = [w['por_min'] for w in todas[max(0, i - JANELA_BASE):i] if valida(w)]
        return _quantil(v, QUANTIL_BASE) if len(v) >= MIN_SEMANAS_REF else None

    out_s = []
    for i, w in enumerate(todas):
        jan = ref_antes(i)
        ref = sum(x['carga'] for x in jan) / len(jan) if jan else None
        cb = corte_antes(i)
        classe = c_carga = None
        if (w['estado'] == 'ok' and w['carga'] > 0) or (w['estado'] == 'em curso' and ref is not None and sum(w['min'])):
            c_carga = classe_carga(w['min'], ref, cb)
            if w['estado'] == 'em curso' and c_carga == 'Recuperação':
                c_carga = None                       # em curso: nunca Recuperação
            classe = ajustar(c_carga, w['moderadas'], w['sit_hiit'])
        ant = todas[i - 1] if i else None
        out_s.append({
            'seg': w['seg'], 'estado': w['estado'], 'classe': classe,
            'treinos': w['treinos'], 'com_zonas': w['com_zonas'],
            'min_z': [round(x, 1) for x in w['min']], 'horas_cic_min': round(w['horas_cic_min'], 1),
            'carga': round(w['carga']), 'por_min': round(w['por_min'], 2) if w['por_min'] else None,
            'contrib': [round(x, 3) for x in w['contrib']],
            'referencia': round(ref) if ref else None, 'semanas_ref': len(jan) if jan else 0,
            'corte_base': round(cb, 2) if cb else None,
            'var_carga_pct': round(100 * (w['carga'] / ant['carga'] - 1)) if ant and ant['carga'] and w['carga'] else None,
            'var_horas_min': round(w['horas_cic_min'] - ant['horas_cic_min']) if ant else None,
            'dias_hit': w['hit'], 'dias_mit': w['mit'],
            'classe_carga': c_carga, 'moderadas': w['moderadas'], 'sit_hiit': w['sit_hiit'],
            'testes': w['testes'],
        })

    # meses: a semana pertence ao mês da sua quinta-feira
    meses = {}
    for i, w in enumerate(todas):
        qui = date.fromisoformat(w['seg']) + timedelta(days=3)
        meses.setdefault((qui.year, qui.month), []).append(i)
    out_m = []
    for (a, m), idx in sorted(meses.items()):
        val = [todas[i] for i in idx if valida(todas[i])]
        jan = ref_antes(idx[0])
        item = {'ano': a, 'mes': m, 'semanas': len(val), 'semanas_mes': len(idx),
                'de': todas[idx[0]]['seg'], 'ate': (date.fromisoformat(todas[idx[-1]]['seg']) + timedelta(days=6)).isoformat(),
                'resumo': _resumo_mes([tot_sem.get(todas[i]['seg']) for i in idx], [todas[i] for i in idx]),
                'classes': dict(_contar(out_s[i]['classe'] for i in idx if out_s[i]['classe']))}
        if not val:
            item.update(fase=None, estado='ainda sem dados')
            out_m.append(item)
            continue
        mins = [sum(w['min'][k] for w in val) for k in range(3)]
        carga = _carga(mins, PESOS_FASE_MES)
        pct = [100 * mins[k] * PESOS_FASE_MES[k] / carga for k in range(3)]
        hit = sum(w['hit'] for w in val) / len(val)
        mit = sum(w['mit'] for w in val) / len(val)
        item.update(pct=[round(x, 1) for x in pct], dias_hit=round(hit, 2), dias_mit=round(mit, 2),
                    carga_media=round(carga / len(val)))
        if not jan:
            item.update(fase=None, estado='sem referência')
            out_m.append(item)
            continue
        mr = [sum(w['min'][k] for w in jan) for k in range(3)]
        cr = _carga(mr, PESOS_FASE_MES)
        pr = [100 * mr[k] * PESOS_FASE_MES[k] / cr for k in range(3)]
        hr = sum(w['hit'] for w in jan) / len(jan)
        tr = sum(w['mit'] for w in jan) / len(jan)
        fase, pq = classificar_mes(pct, pr, hit, hr, mit, tr)
        rel = (carga / len(val)) / (cr / len(jan))
        nivel = 'carga alta' if rel > NIVEL_ALTO else 'carga baixa' if rel < NIVEL_BAIXO else None
        item.update(fase=fase, porque=pq, nivel=nivel, rel_carga=round(rel, 2),
                    pct_ref=[round(x, 1) for x in pr], dif=[round(pct[k] - pr[k], 1) for k in range(3)],
                    hit_ref=round(hr, 2), mit_ref=round(tr, 2),
                    estado='provisória' if len(val) < 2 else 'ok')
        out_m.append(item)
    return {'semanas': out_s, 'meses': out_m}


def _totais(acts):
    """Totais por semana e modalidade (todas as atividades, força incluída)."""
    out = {}
    for r in acts:
        if not r.get('date'):
            continue
        seg = _seg(date.fromisoformat(r['date'][:10])).isoformat()
        t = out.setdefault(seg, {})
        m = t.setdefault(r.get('type') or 'Other', _mod_vazio())
        m['n'] += 1
        m['min'] += float(r.get('duration_min') or 0)
        m['km'] += float(r.get('distance_km') or 0)
        m['kj'] += float(r.get('kj') or 0)
        z = _minutos(r)
        if sum(z) > 0:
            m['nz'] += 1
            m['z'] = [m['z'][k] + z[k] for k in range(3)]
    return out


def _mod_vazio():
    return {'n': 0, 'nz': 0, 'min': 0.0, 'km': 0.0, 'kj': 0.0, 'z': [0.0, 0.0, 0.0]}


def _contar(it):
    c = {}
    for x in it:
        c[x] = c.get(x, 0) + 1
    return c


def _resumo_mes(tots, semanas):
    mods = {}
    for t in tots:
        for k, v in (t or {}).items():
            m = mods.setdefault(k, _mod_vazio())
            for c in ('n', 'nz', 'min', 'km', 'kj'):
                m[c] += v[c]
            m['z'] = [m['z'][i] + v['z'][i] for i in range(3)]
    zonas = [sum(w['min'][k] for w in semanas) for k in range(3)]
    return {'modalidades': {k: {c: ([round(x, 1) for x in v] if c == 'z' else round(v, 1)) for c, v in m.items()}
                            for k, m in mods.items()},
            'zonas_min': [round(z, 1) for z in zonas], 'carga': round(_carga(zonas))}
