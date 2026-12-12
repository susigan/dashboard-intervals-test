"""utils/hrv_recovery.py — prescrição a partir do HRV diário.

Reescrito a partir do dashboard antigo (utils/hrv_guided.py), com quatro
mudanças que estão marcadas no sítio onde acontecem. O que ficou igual
ficou igual porque estava certo, não por inércia.

O QUE MEDE O QUÊ — e porque isto importa antes de qualquer cálculo
──────────────────────────────────────────────────────────────────
    LnRMSSD  →  Modelo β · Altini/Plews · Javaloyes · PSlope
    HF power →  Kiviniemi
    folha    →  sono, RHR, stress, soreness

Os quatro primeiros saem TODOS do mesmo número: o rMSSD da manhã.
Concordarem entre si não confirma nada — é o mesmo sinal contado quatro
vezes, com janelas diferentes. Só o Kiviniemi (banda HF) e o wellness
subjectivo trazem informação que o LnRMSSD não tem.

É o mesmo problema do AeT no perfil metabólico: dois cálculos alimentados
pela mesma fonte não se validam um ao outro. Por isso o consenso conta
FAMÍLIAS, não modelos.
"""

import math

# Dias mínimos de dados reais para cada cálculo ter sentido. O código
# antigo usava min_periods=4 ou 5 — com 5 pontos um desvio-padrão não
# significa nada, mas o número saía na mesma e parecia uma prescrição.
MINIMOS = {
    'lnrmssd': 14,      # baseline de 7d precisa de história atrás
    'swc': 21,          # média e SD de 28d, com alguma folga
    'javaloyes': 28,
    'kiviniemi': 15,    # janela de 10d + margem
    'pslope': 21,
    'beta': 28,
}


def _ln(v):
    try:
        v = float(v)
        return math.log(v) if v > 0 else None
    except (TypeError, ValueError):
        return None


def _media(vs):
    vs = [v for v in vs if v is not None]
    return sum(vs) / len(vs) if vs else None


def _sd(vs):
    vs = [v for v in vs if v is not None]
    if len(vs) < 2:
        return None
    m = sum(vs) / len(vs)
    return (sum((v - m) ** 2 for v in vs) / (len(vs) - 1)) ** 0.5


def _rolling(serie, janela, fn, minimo=None):
    """Aplica fn à janela dos últimos `janela` valores, terminando em cada i."""
    minimo = minimo or max(2, janela // 2)
    fora = []
    for i in range(len(serie)):
        jan = [v for v in serie[max(0, i - janela + 1):i + 1] if v is not None]
        fora.append(fn(jan) if len(jan) >= minimo else None)
    return fora


def _declive(vs):
    """Declive de uma regressão simples sobre a janela."""
    pts = [(i, v) for i, v in enumerate(vs) if v is not None]
    if len(pts) < 3:
        return None
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    den = sum((p[0] - mx) ** 2 for p in pts)
    if den <= 0:
        return None
    return sum((p[0] - mx) * (p[1] - my) for p in pts) / den


def _cdf_normal(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def preparar(dias):
    """dias: [{'data': 'YYYY-MM-DD', 'hrv':…, 'hf_power':…, 'rhr':…, …}]

    Devolve a série ordenada e com os dias em falta preenchidos a None —
    sem isso, uma janela de "7 dias" podia abranger três semanas.
    """
    if not dias:
        return {'ok': False, 'motivo': 'sem dados'}
    from datetime import date, timedelta

    por_data = {}
    for d in dias:
        s = str(d.get('data') or d.get('date') or '')[:10]
        if len(s) == 10:
            por_data[s] = d

    if not por_data:
        return {'ok': False, 'motivo': 'nenhuma data válida'}

    datas = sorted(por_data)
    d0 = date.fromisoformat(datas[0])
    d1 = date.fromisoformat(datas[-1])
    seq, n = [], (d1 - d0).days + 1
    for k in range(n):
        dia = (d0 + timedelta(days=k)).isoformat()
        seq.append({'data': dia, **(por_data.get(dia) or {})})

    hrv = [d.get('hrv') for d in seq]
    ln = [_ln(v) for v in hrv]
    n_reais = sum(1 for v in ln if v is not None)
    return {
        'ok': True, 'dias': seq, 'lnrmssd': ln,
        'n_dias': n, 'n_com_hrv': n_reais,
        'cobertura_pct': round(n_reais / n * 100, 1) if n else 0,
        'de': datas[0], 'ate': datas[-1],
    }


# ══════════════════════════════════════════════════════════════════════════
# PLEWS e ALTINI — DOIS métodos, não um
#
# Estavam fundidos numa função só chamada "Altini/Plews", o que escondia
# que fazem perguntas diferentes:
#
#   PLEWS   compara a MÉDIA DE 7 DIAS com a banda de 28 dias.
#           Saídas: dentro / acima / abaixo.
#           Pergunta: "a minha tendência mudou?"
#
#   ALTINI  compara o valor de HOJE com a baseline de 7 dias.
#           Saídas: normal / supressão / supressão multi-dia / pico.
#           Pergunta: "hoje está fora do normal?"
#
# Na prática: o Plews só muda quando a tendência semanal se desloca; o
# Altini reage a um único dia mau. Mostrar só o primeiro com o nome dos
# dois dava a entender que concordavam sempre.
# ══════════════════════════════════════════════════════════════════════════

def baseline_swc(ln, janela_base=7, janela_swc=28, k_swc=0.5):
    ln7 = _rolling(ln, janela_base, _media, minimo=4)
    m28 = _rolling(ln, janela_swc, _media, minimo=14)
    s28 = _rolling(ln, janela_swc, _sd, minimo=14)
    sup = [(m + k_swc * s) if (m is not None and s is not None) else None
           for m, s in zip(m28, s28)]
    inf = [(m - k_swc * s) if (m is not None and s is not None) else None
           for m, s in zip(m28, s28)]
    estado = []
    for v, lo, hi in zip(ln7, inf, sup):
        if v is None or lo is None:
            estado.append(None)
        elif v > hi:
            estado.append('acima')
        elif v < lo:
            estado.append('abaixo')
        else:
            estado.append('dentro')
    return {'ln7': ln7, 'media28': m28, 'sd28': s28,
            'swc_sup': sup, 'swc_inf': inf, 'estado': estado,
            'k_swc': k_swc,
            'metodo': ('Plews — média de 7 dias do LnRMSSD contra a banda '
                       'de 28 dias (±0.5 SD). Responde a "a tendência '
                       'mudou?", e por isso só muda quando a semana muda')}


def altini(ln, janela_base=7, k=1.0, dias_multi=2):
    """O valor de HOJE contra a baseline de 7 dias.

    Altini publica isto como o critério prático da app HRV4Training: o
    dia é "normal" se cair dentro de baseline ± k·SD, e a supressão só
    conta como sinal quando se repete.

    Um dia isolado abaixo acontece por dormir mal, por álcool, por medir
    mais tarde. Dois ou mais seguidos é outra coisa — por isso a saída
    distingue 'supressão' de 'supressão multi-dia'.
    """
    n = len(ln)
    base = [None] * n
    sd = [None] * n
    for i in range(n):
        # baseline dos dias ANTERIORES: o dia não entra no seu limiar
        jan = [v for v in ln[max(0, i - janela_base):i] if v is not None]
        if len(jan) >= 4:
            base[i] = _media(jan)
            sd[i] = _sd(jan)

    estados, seguidos = [], 0
    for i in range(n):
        v, b, s = ln[i], base[i], sd[i]
        if v is None or b is None or not s:
            estados.append(None)
            continue
        if v < b - k * s:
            seguidos += 1
            estados.append('supressão multi-dia' if seguidos >= dias_multi
                           else 'supressão')
        elif v > b + k * s:
            seguidos = 0
            estados.append('pico')
        else:
            seguidos = 0
            estados.append('normal')

    hoje = next((e for e in reversed(estados) if e), None)
    reais = sum(1 for e in estados if e)
    if reais < 7:
        return {'ok': False,
                'motivo': f'só {reais} dias classificáveis; são precisos 7'}
    return {
        'ok': True, 'estado': estados, 'baseline': base, 'sd': sd,
        'sup': [(b + k * x) if b is not None and x else None
                for b, x in zip(base, sd)],
        'inf': [(b - k * x) if b is not None and x else None
                for b, x in zip(base, sd)],
        'estado_hoje': hoje,
        'dias_seguidos_suprimido': seguidos,
        'k': k,
        'metodo': (f'Altini — LnRMSSD de hoje contra a baseline de '
                   f'{janela_base} dias ±{k}·SD'),
        'leitura': {
            'normal': 'o dia está dentro da tua variação habitual',
            'supressão': ('hoje abaixo do normal. Um dia isolado acontece '
                          'por dormir mal, álcool ou medir mais tarde'),
            'supressão multi-dia': (
                f'{seguidos} dias seguidos abaixo do normal. É a repetição '
                'que faz disto um sinal, não o valor de um dia'),
            'pico': ('hoje acima do normal. Pode ser recuperação, mas '
                     'também aparece depois de dias muito fáceis ou de '
                     'medições em condições diferentes'),
        }.get(hoje),
        'diferenca_do_plews': (
            'o Plews olha para a média da semana e só muda quando a '
            'tendência muda; este olha para hoje e reage a um dia. '
            'Discordarem é normal e informativo — significa que o dia se '
            'afastou sem a semana ainda ter mexido'),
    }


# ══════════════════════════════════════════════════════════════════════════
# MÁQUINA DE ESTADOS (Fig. 1, comum a Javaloyes e Kiviniemi)
#
# Os dois artigos usam a MESMA máquina. O que muda é a métrica e a regra
# do sinal — por isso há uma só implementação, e não duas a divergir.
#
#   max_high        tecto de HIGH consecutivos   (Javaloyes 2, Kiviniemi —)
#   max_dias_treino dias seguidos até REST forçado (Kiviniemi 9)
# ══════════════════════════════════════════════════════════════════════════

def maquina_de_estados(valores, sinal_fn, max_high=2, max_dias_treino=None):
    pres, sinais = [], []
    estado, n_high, n_rest, n_treino = 'START', 0, 0, 0
    ant = ant2 = None
    for i, v in enumerate(valores):
        s = sinal_fn(i, v, ant, ant2)
        if v is None or s == '·':
            p, estado, n_high, n_rest, n_treino = 'LOW', 'LOW', 0, 0, 0
        elif estado == 'START':
            p, estado, n_high, n_rest, n_treino = 'LOW', 'LOW', 0, 0, 1
        elif max_dias_treino is not None and n_treino >= max_dias_treino:
            p, estado, n_rest, n_high, n_treino = 'REST', 'REST', 1, 0, 0
        elif estado == 'HIGH':
            if s.endswith('+'):
                if max_high is not None and n_high >= max_high:
                    p, estado, n_high = 'LOW', 'LOW', 0
                    n_treino += 1
                else:
                    p, estado = 'HIGH', 'HIGH'
                    n_high += 1
                    n_treino += 1
            else:
                p, estado, n_high = 'LOW', 'LOW', 0
                n_treino += 1
            n_rest = 0
        elif estado == 'LOW':
            if s.endswith('+'):
                p, estado, n_high, n_rest = 'HIGH', 'HIGH', 1, 0
                n_treino += 1
            else:
                p, estado, n_rest, n_treino = 'REST', 'REST', 1, 0
        elif estado == 'REST':
            if n_rest >= 2 or s.endswith('+'):
                p, estado, n_rest, n_treino = 'LOW', 'LOW', 0, 1
            else:
                p, estado, n_treino = 'REST', 'REST', 0
                n_rest += 1
            n_high = 0
        else:
            p, estado, n_treino = 'LOW', 'LOW', 1
        pres.append(p)
        sinais.append(s)
        if v is not None:
            ant2, ant = ant, v
    return pres, sinais


def javaloyes(ln, dias_baseline=60, k_swc=0.5):
    """LnRMSSD 7d contra a banda SWC, com tecto de 2 HIGH.

    dias_baseline=60 e não os 14 do artigo: com 14 dias o SD tem muito
    ruído de amostragem, e a largura da banda variava cerca de 3× mais de
    semana para semana. É uma escolha nossa, registada aqui para não
    passar por fidelidade ao artigo.

    A baseline de cada dia usa só dias ANTERIORES — o dia avaliado nunca
    contribui para o seu próprio limiar.
    """
    ln7 = _rolling(ln, 7, _media, minimo=4)
    # baseline com atraso de um dia: exclui o próprio dia
    m = [None] * len(ln)
    s = [None] * len(ln)
    for i in range(len(ln)):
        jan = [v for v in ln[max(0, i - dias_baseline):i] if v is not None]
        if len(jan) >= 14:
            m[i] = _media(jan)
            s[i] = _sd(jan)
    sup = [(a + k_swc * b) if a is not None and b else None
           for a, b in zip(m, s)]
    inf = [(a - k_swc * b) if a is not None and b else None
           for a, b in zip(m, s)]

    def _sinal(i, v, ant, ant2):
        if v is None or inf[i] is None:
            return '·'
        return 'HRV+' if inf[i] <= v <= sup[i] else 'HRV−'

    pres, sinais = maquina_de_estados(ln7, _sinal, max_high=2,
                                      max_dias_treino=None)
    return {'ln7': ln7, 'swc_sup': sup, 'swc_inf': inf,
            'prescricao': pres, 'sinal': sinais,
            'dias_baseline': dias_baseline,
            'metodo': ('Javaloyes — LnRMSSD 7d vs banda SWC, máquina de '
                       'estados com tecto de 2 HIGH'),
            'nota_baseline': (
                f'baseline de {dias_baseline} dias anteriores (o artigo usa '
                '14; com 14 a banda oscila cerca de 3× mais). O dia '
                'avaliado nunca entra na sua própria baseline')}


def kiviniemi(hf, usar_log=True):
    """HF power contra média de 10d menos 1 SD, sem tecto de HIGH.

    usar_log: o artigo NÃO descreve transformação logarítmica — trabalha
    na escala original. Fica como parâmetro explícito, com o valor por
    omissão a True porque o HF em ms² é muito assimétrico; mas isso é
    escolha nossa e não do Kiviniemi et al. 2007.
    """
    vs = [(_ln(v) if usar_log else (float(v) if v is not None else None))
          for v in hf]
    n_reais = sum(1 for v in vs if v is not None)
    if n_reais < MINIMOS['kiviniemi']:
        return {'ok': False,
                'motivo': (f'só {n_reais} dias com HF power; são precisos '
                           f"{MINIMOS['kiviniemi']}"),
                'n_dias': n_reais}
    m10 = _rolling(vs, 10, _media, minimo=5)
    s10 = _rolling(vs, 10, _sd, minimo=5)
    ref = [(a - b) if a is not None and b is not None else None
           for a, b in zip(m10, s10)]

    def _sinal(i, v, ant, ant2):
        if v is None or ref[i] is None:
            return '·'
        abaixo = v < ref[i]
        # tendência decrescente de dois dias, na escala transformada
        desce = (ant is not None and ant2 is not None
                 and (ant2 - ant) > 0.1 and (ant - v) > 0.1)
        return 'HF−' if (abaixo or desce) else 'HF+'

    pres, sinais = maquina_de_estados(vs, _sinal, max_high=None,
                                      max_dias_treino=9)
    return {'ok': True, 'hf': vs, 'referencia': ref,
            'prescricao': pres, 'sinal': sinais, 'usou_log': usar_log,
            'metodo': ('Kiviniemi — HF power vs média de 10d − 1 SD, sem '
                       'tecto de HIGH, REST forçado ao 9.º dia de treino'),
            'nota_log': ('o artigo não descreve log nenhum. Aplicámo-lo '
                         'porque o HF em ms² é muito assimétrico, mas é '
                         'escolha nossa' if usar_log else
                         'escala original, como no artigo')}


# ══════════════════════════════════════════════════════════════════════════
# PSLOPE — declive de 7 dias e PERSISTÊNCIA do estado
#
# É o único que responde a "há quanto tempo estou assim", e isso muda a
# leitura de tudo o resto: fadiga há um dia é o efeito de um treino;
# fadiga há cinco dias é outra coisa.
# ══════════════════════════════════════════════════════════════════════════

ZONAS_SLOPE = [
    ('Supercompensação', 1.0, None),
    ('Recuperação', 0.5, 1.0),
    ('Estável', -0.5, 0.5),
    ('Declínio leve', -1.0, -0.5),
    ('Fadiga', -2.0, -1.0),
    ('NFOR crítico', None, -2.0),
]


def pslope(ln, janela=7):
    """Declive do LnRMSSD e há quantos dias se está na mesma zona."""
    dec = _rolling(ln, janela, _declive, minimo=4)
    reais = [v for v in dec if v is not None]
    if len(reais) < MINIMOS['pslope']:
        return {'ok': False,
                'motivo': (f'só {len(reais)} dias com declive; são precisos '
                           f"{MINIMOS['pslope']}")}
    m, s = _media(reais), _sd(reais)
    if not s:
        return {'ok': False, 'motivo': 'declive sem variação'}

    def _zona(v):
        if v is None:
            return None
        z = (v - m) / s
        for nome, lo, hi in ZONAS_SLOPE:
            if (lo is None or z >= lo) and (hi is None or z < hi):
                return nome
        return 'Estável'

    zonas = [_zona(v) for v in dec]
    actual = next((z for z in reversed(zonas) if z), None)

    # há quantos dias na zona actual
    dias_na_zona = 0
    for z in reversed(zonas):
        if z is None:
            continue
        if z == actual:
            dias_na_zona += 1
        else:
            break

    # histórico de permanência em cada zona
    seqs, ant, n = [], None, 0
    for z in zonas:
        if z is None:
            continue
        if z == ant:
            n += 1
        else:
            if ant:
                seqs.append((ant, n))
            ant, n = z, 1
    if ant:
        seqs.append((ant, n))

    hist = {}
    for nome, dur in seqs:
        hist.setdefault(nome, []).append(dur)
    stats = {k: {'media': round(sum(v) / len(v), 1), 'max': max(v),
                 'n_vezes': len(v)} for k, v in hist.items()}

    st = stats.get(actual) or {}
    razao = (round(dias_na_zona / st['media'], 1)
             if st.get('media') else None)
    return {
        'ok': True, 'declive': dec, 'zonas': zonas,
        'zona_actual': actual, 'dias_na_zona': dias_na_zona,
        'declive_actual': round(reais[-1], 5),
        'media': round(m, 5), 'sd': round(s, 5),
        'historico': stats,
        'vs_media_historica': razao,
        'metodo': f'declive do LnRMSSD em {janela} dias, zonas por z-score',
        'leitura': _ler_pslope(actual, dias_na_zona, st, razao),
    }


def _ler_pslope(zona, dias, st, razao):
    """O que o estado significa. A decisão fica para quem treina."""
    if not zona:
        return None
    base = {
        'Supercompensação': 'o HRV está a subir mais do que é habitual em ti',
        'Recuperação': 'o HRV está a subir',
        'Estável': 'o HRV está dentro da tua variação normal',
        'Declínio leve': 'o HRV está a descer, ainda dentro do comum',
        'Fadiga': 'o HRV está a descer de forma acentuada',
        'NFOR crítico': ('o HRV está a descer muito abaixo do que é normal '
                         'em ti'),
    }.get(zona, '')
    ctx = f'{dias} dia(s) nesta zona'
    if st.get('media'):
        ctx += f", contra uma média histórica de {st['media']}"
    if st.get('max'):
        ctx += f" e um máximo de {st['max']}"
    aviso = None
    if razao and razao >= 2 and zona in ('Fadiga', 'NFOR crítico',
                                         'Declínio leve'):
        aviso = (f'está nesta zona há {razao}× o habitual. A duração é o '
                 'que distingue o efeito de um treino de uma tendência')
    return {'significa': base, 'contexto': ctx, 'aviso': aviso}


# ══════════════════════════════════════════════════════════════════════════
# MODELO β — três horizontes do mesmo sinal
#
# MUDANÇA face ao dashboard antigo: o modo 'multi' fundia HRV, sono, RHR e
# carga com pesos 40/20/20/20. Esses pesos não vêm de nenhum artigo, e a
# fusão esconde qual dos quatro mudou — um β a cair podia ser HRV, sono ou
# treino de ontem, e o número não distinguia.
#
# Aqui o β é só do LnRMSSD, e os outros canais aparecem SEPARADOS.
# ══════════════════════════════════════════════════════════════════════════

def modelo_beta(ln):
    m28 = _rolling(ln, 28, _media, minimo=14)
    s28 = _rolling(ln, 28, _sd, minimo=14)
    beta = []
    for v, m, s in zip(ln, m28, s28):
        if v is None or m is None or not s:
            beta.append(None)
        else:
            beta.append(round(_cdf_normal((v - m) / s) * 100, 1))
    b3 = _rolling(beta, 3, _media, minimo=2)
    b7 = _rolling(beta, 7, _media, minimo=4)
    b28 = _rolling(beta, 28, _media, minimo=14)
    agudo = [(a - b) if a is not None and b is not None else None
             for a, b in zip(b3, b7)]
    cronico = [(a - b) if a is not None and b is not None else None
               for a, b in zip(b7, b28)]
    reais = [v for v in beta if v is not None]
    if len(reais) < MINIMOS['beta']:
        return {'ok': False,
                'motivo': f'só {len(reais)} dias; são precisos '
                          f"{MINIMOS['beta']}"}
    return {
        'ok': True, 'beta': beta, 'agudo': agudo, 'cronico': cronico,
        'beta_hoje': next((v for v in reversed(beta) if v is not None), None),
        'agudo_hoje': next((v for v in reversed(agudo) if v is not None),
                           None),
        'cronico_hoje': next((v for v in reversed(cronico)
                              if v is not None), None),
        'metodo': ('β = percentil do LnRMSSD de hoje na distribuição dos '
                   '28 dias. Agudo = 3d − 7d; crónico = 7d − 28d'),
        'nota': ('só do LnRMSSD. O dashboard antigo tinha um modo que '
                 'fundia HRV, sono, RHR e carga com pesos fixos — os pesos '
                 'não vinham de nenhum artigo, e a fusão escondia qual dos '
                 'quatro tinha mudado'),
    }


# ══════════════════════════════════════════════════════════════════════════
# SÍNTESE — por FAMÍLIAS, não por modelos
#
# Ver a nota do topo: quatro dos cinco modelos saem do mesmo LnRMSSD. Se
# cada um votasse por si, a família do LnRMSSD teria quatro votos contra um
# do HF — e o "consenso" seria simplesmente o LnRMSSD a repetir-se.
#
# Por isso a família do LnRMSSD vota UMA vez, com o seu próprio consenso
# interno, e a divergência DENTRO da família é informação à parte: quando
# o β e o Javaloyes discordam olhando para o mesmo número, o que discorda
# é a janela temporal, não a fisiologia.
# ══════════════════════════════════════════════════════════════════════════

FAMILIAS = {
    'lnrmssd': {'nome': 'LnRMSSD (rMSSD da manhã)',
                'modelos': ['swc', 'javaloyes', 'pslope', 'beta']},
    'hf': {'nome': 'HF power', 'modelos': ['kiviniemi']},
    'subjectivo': {'nome': 'Wellness (folha)', 'modelos': ['wellness']},
}

# Voto de cada estado: +1 pronto para carga, 0 neutro, −1 recuar.
_VOTO = {
    'HIGH': 1, 'LOW': 0, 'REST': -1,
    'acima': 1, 'dentro': 0, 'abaixo': -1,
    'Supercompensação': 1, 'Recuperação': 1, 'Estável': 0,
    'Declínio leve': 0, 'Fadiga': -1, 'NFOR crítico': -1,
    # Altini: a supressão de um dia não é sinal; a repetida é
    'normal': 0, 'pico': 1, 'supressão': 0, 'supressão multi-dia': -1,
}


def _voto_beta(b, agudo, cronico):
    """Regra de convergência do β: ≥2 dos 3 na mesma direcção."""
    if b is None:
        return None
    sinais = []
    sinais.append(1 if b >= 60 else (-1 if b <= 40 else 0))
    if agudo is not None:
        sinais.append(1 if agudo > 2 else (-1 if agudo < -2 else 0))
    if cronico is not None:
        sinais.append(1 if cronico > 2 else (-1 if cronico < -2 else 0))
    pos = sum(1 for s in sinais if s > 0)
    neg = sum(1 for s in sinais if s < 0)
    if pos >= 2:
        return 1
    if neg >= 2:
        return -1
    return 0


def sintetizar(swc=None, jav=None, kiv=None, ps=None, beta=None,
               wellness=None, pesos=None, qualidade=None, altini=None):
    """Junta tudo por famílias e devolve uma leitura, não uma ordem."""
    pesos = pesos or PESOS_POR_OMISSAO

    # Sem dados recentes não há prescrição. Os modelos continuam a
    # devolver estados — a máquina de estados cai em LOW quando o sinal é
    # indefinido — mas um LOW por falta de dados não é o mesmo que um LOW
    # medido, e apresentá-los da mesma forma seria enganador.
    if qualidade is not None and not qualidade.get('pode_prescrever'):
        return {
            'ok': True,
            'sem_dados': True,
            'estado': 'indeterminado',
            'score': None,
            'leitura': ('não há medições recentes que cheguem para '
                        'prescrever hoje'),
            'motivos': qualidade.get('motivos'),
            'o_que_fazer': qualidade.get('o_que_fazer'),
            'qualidade': qualidade,
            'nota': ('os modelos abaixo continuam a mostrar o que se passou '
                     'no histórico — mas o estado de hoje não é '
                     'determinável sem medição de hoje'),
        }
    votos_ln, detalhe = [], []

    if swc:
        v = _VOTO.get(swc)
        votos_ln.append(v)
        detalhe.append({'modelo': 'Plews', 'familia': 'lnrmssd',
                        'estado': swc, 'voto': v})
    if altini:
        v = _VOTO.get(altini)
        if v is not None:
            votos_ln.append(v)
            detalhe.append({'modelo': 'Altini', 'familia': 'lnrmssd',
                            'estado': altini, 'voto': v})
    if jav:
        v = _VOTO.get(jav)
        votos_ln.append(v)
        detalhe.append({'modelo': 'Javaloyes', 'familia': 'lnrmssd',
                        'estado': jav, 'voto': v})
    if ps:
        v = _VOTO.get(ps)
        votos_ln.append(v)
        detalhe.append({'modelo': 'PSlope', 'familia': 'lnrmssd',
                        'estado': ps, 'voto': v})
    if beta:
        v = _voto_beta(beta.get('beta'), beta.get('agudo'),
                       beta.get('cronico'))
        votos_ln.append(v)
        detalhe.append({'modelo': 'Modelo β', 'familia': 'lnrmssd',
                        'estado': f"β={beta.get('beta')}", 'voto': v})

    votos_ln = [v for v in votos_ln if v is not None]
    fam = {}
    if votos_ln:
        m = sum(votos_ln) / len(votos_ln)
        fam['lnrmssd'] = {
            'voto': m, 'n_modelos': len(votos_ln),
            'unanime': len(set(votos_ln)) == 1,
            'dispersao': (max(votos_ln) - min(votos_ln)),
        }
    if kiv:
        v = _VOTO.get(kiv)
        if v is not None:
            fam['hf'] = {'voto': v, 'n_modelos': 1, 'unanime': True,
                         'dispersao': 0}
            detalhe.append({'modelo': 'Kiviniemi', 'familia': 'hf',
                            'estado': kiv, 'voto': v})
    if wellness is not None:
        fam['subjectivo'] = {'voto': wellness, 'n_modelos': 1,
                             'unanime': True, 'dispersao': 0}
        detalhe.append({'modelo': 'Wellness', 'familia': 'subjectivo',
                        'estado': f'{wellness:+.2f}', 'voto': wellness})

    if not fam:
        return {'ok': False, 'motivo': 'nenhuma família com dados'}

    num = sum(fam[k]['voto'] * pesos.get(k, 0) for k in fam)
    den = sum(pesos.get(k, 0) for k in fam)
    score = num / den if den else 0

    avisos = []
    f_ln = fam.get('lnrmssd')
    if f_ln and f_ln['dispersao'] >= 2:
        avisos.append(
            'os modelos do LnRMSSD discordam entre si. Como olham todos '
            'para o mesmo número, o que difere é a JANELA: um vê os '
            'últimos 3 dias, outro os últimos 28. Discordarem costuma '
            'significar que a tendência mudou há pouco')
    if 'hf' in fam and f_ln and (fam['hf']['voto'] - _sinal_de(f_ln['voto'])) \
            not in (0,):
        if abs(fam['hf']['voto'] - f_ln['voto']) >= 1.5:
            avisos.append(
                'o HF power e o LnRMSSD discordam. Estes SÃO independentes, '
                'por isso a discordância é real e não redundância — vale '
                'mais do que dois modelos do LnRMSSD a concordar')

    estado = ('carga' if score >= 0.5 else
              'moderado' if score >= -0.2 else 'recuar')
    return {
        'ok': True,
        'score': round(score, 2),
        'estado': estado,
        'leitura': {
            'carga': 'os sinais estão a favor de treino intenso hoje',
            'moderado': ('sem sinal claro em nenhuma direcção: treino '
                         'moderado, e reavaliar amanhã'),
            'recuar': 'os sinais apontam para recuar hoje',
        }[estado],
        'familias': fam,
        'detalhe': detalhe,
        'pesos_usados': {k: pesos.get(k) for k in fam},
        'avisos': avisos,
        'nota': (
            'o peso é por FAMÍLIA e não por modelo. Quatro modelos do '
            'LnRMSSD a concordar não são quatro confirmações — são o mesmo '
            'número visto com quatro janelas'),
    }


def _sinal_de(v):
    return 1 if v > 0.3 else (-1 if v < -0.3 else 0)


# Ver a discussão dos pesos no fim do ficheiro.
PESOS_POR_OMISSAO = {
    'lnrmssd': 0.55,
    'hf': 0.25,
    'subjectivo': 0.20,
}


# ══════════════════════════════════════════════════════════════════════════
# PESOS AJUSTADOS AOS DADOS
#
# Os 0.55/0.25/0.20 são uma escolha sem base — nenhum artigo compara estes
# métodos entre si. Em vez de os arbitrar para sempre, medem-se.
#
# O PROBLEMA: não há rótulo. Não sabemos se o dia correu bem, portanto não
# se pode medir "acerto".
#
# O QUE SE PODE MEDIR: se cada família antecipa o LnRMSSD de AMANHÃ. Uma
# família que diga "recuar" hoje e veja o HRV cair amanhã antecipou
# alguma coisa; uma que diga "recuar" e o HRV suba, não.
#
# ISTO É CIRCULAR PARA A FAMÍLIA DO LnRMSSD — está a prever-se a si
# própria, e ganharia sempre. Por isso o peso do LnRMSSD fica FIXO, como
# referência, e só o HF e o wellness são ajustados: são precisamente
# aqueles cujo valor não conhecemos.
#
# Janela móvel de 180 dias, recalculada a cada dia: os pesos acompanham
# mudanças de forma e de hábitos de medição.
# ══════════════════════════════════════════════════════════════════════════

PESO_FIXO_LNRMSSD = 0.55   # referência, não se auto-avalia
PESO_MIN = 0.05            # nenhuma família desaparece por completo
PESO_MAX = 0.45


def _correlacao(xs, ys):
    pares = [(a, b) for a, b in zip(xs, ys)
             if a is not None and b is not None]
    if len(pares) < 20:
        return None, len(pares)
    n = len(pares)
    mx = sum(p[0] for p in pares) / n
    my = sum(p[1] for p in pares) / n
    sx = sum((p[0] - mx) ** 2 for p in pares) ** 0.5
    sy = sum((p[1] - my) ** 2 for p in pares) ** 0.5
    if sx <= 0 or sy <= 0:
        return None, n
    r = sum((p[0] - mx) * (p[1] - my) for p in pares) / (sx * sy)
    return r, n


def pesos_ajustados(ln, votos_hf=None, votos_wellness=None, janela=180):
    """Peso de cada família pelo que antecipa da variação de amanhã.

    ln            série de LnRMSSD
    votos_hf      voto diário da família HF (−1..+1), alinhado com ln
    votos_wellness idem para o wellness
    """
    n = len(ln)
    ini = max(0, n - janela)
    # variação do LnRMSSD de amanhã face a hoje
    delta = [None] * n
    for i in range(n - 1):
        if ln[i] is not None and ln[i + 1] is not None:
            delta[i] = ln[i + 1] - ln[i]

    fora = {'lnrmssd': {'peso': PESO_FIXO_LNRMSSD, 'fixo': True,
                        'porque': ('é a referência contra a qual as outras '
                                   'são medidas — avaliá-la contra si '
                                   'própria seria circular')}}
    brutos = {}
    for nome, votos in (('hf', votos_hf), ('subjectivo', votos_wellness)):
        if not votos:
            continue
        r, n_pares = _correlacao(votos[ini:n], delta[ini:n])
        if r is None:
            fora[nome] = {'peso': PESO_MIN, 'r': None, 'n': n_pares,
                          'porque': f'só {n_pares} dias em comum; são '
                                    'precisos 20 para medir'}
            continue
        # só a correlação POSITIVA conta: prever ao contrário não é mérito
        brutos[nome] = max(0.0, r)
        fora[nome] = {'r': round(r, 3), 'n': n_pares}

    # repartir o que sobra (1 − peso do LnRMSSD) na proporção do r
    resto = 1.0 - PESO_FIXO_LNRMSSD
    soma = sum(brutos.values())
    for nome in ('hf', 'subjectivo'):
        if nome not in fora:
            continue
        if 'peso' in fora[nome]:
            continue
        if soma <= 0:
            p = resto / max(1, len(brutos)) if brutos else PESO_MIN
        else:
            p = resto * brutos[nome] / soma
        fora[nome]['peso'] = round(max(PESO_MIN, min(PESO_MAX, p)), 3)
        r = fora[nome]['r']
        fora[nome]['porque'] = (
            f'r={r} entre o voto de hoje e a variação do LnRMSSD de amanhã, '
            f"em {fora[nome]['n']} dias"
            + ('. Correlação negativa não conta — prever ao contrário não é '
               'mérito' if r is not None and r < 0 else ''))

    return {
        'pesos': {k: v['peso'] for k, v in fora.items()},
        'detalhe': fora,
        'janela_dias': janela,
        'metodo': ('cada família é medida pelo que antecipa da variação do '
                   'LnRMSSD do dia seguinte; o peso é proporcional a essa '
                   'correlação'),
        'limite': (
            'isto mede antecipação, não acerto. Sem saber se o dia correu '
            'bem, não há forma de medir acerto — e antecipar o HRV de '
            'amanhã não é o mesmo que prescrever bem hoje. É melhor do que '
            'pesos inventados, e menos do que uma validação a sério'),
    }


# ══════════════════════════════════════════════════════════════════════════
# DADOS EM FALTA — o que cada modelo faz, e o que DEVE fazer
#
# O teste com buracos artificiais mostrou um comportamento perigoso: com
# 70% dos dias em falta, o SWC devolvia None (honesto) mas o Javaloyes
# devolvia 'LOW' — que é uma prescrição, indistinguível de uma calculada
# com dados a sério.
#
# A máquina de estados trata "sem dados" como sinal indefinido e cai em
# LOW. Isso é razoável DENTRO da máquina (não se pode prescrever HIGH sem
# saber), mas para fora parece uma decisão fundamentada.
#
# A regra que se aplica aqui é a mesma do Moxy: quando a medição não
# chega, o resultado tem de dizer "não sei", não devolver o valor mais
# conservador com ar de certeza.
# ══════════════════════════════════════════════════════════════════════════

# Dias reais que a JANELA RECENTE precisa de ter. Diferente dos MINIMOS,
# que olham para o total: 200 dias com HRV e nenhum na última semana não
# permitem prescrever hoje, por muito histórico que exista.
JANELA_RECENTE = 14
MINIMO_RECENTE = 7


def qualidade_dos_dados(ln, hf=None, janela=JANELA_RECENTE):
    """Há dados suficientes para prescrever HOJE?"""
    n = len(ln)
    recentes = ln[max(0, n - janela):]
    n_rec = sum(1 for v in recentes if v is not None)
    total = sum(1 for v in ln if v is not None)

    # dias desde a última medição
    desde = None
    for i, v in enumerate(reversed(ln)):
        if v is not None:
            desde = i
            break

    hf_rec = None
    if hf:
        hf_recentes = hf[max(0, len(hf) - janela):]
        hf_rec = sum(1 for v in hf_recentes if v is not None)

    pode = (n_rec >= MINIMO_RECENTE and desde is not None and desde <= 3)
    motivos = []
    if n_rec < MINIMO_RECENTE:
        motivos.append(
            f'só {n_rec} medições nos últimos {janela} dias; são precisas '
            f'{MINIMO_RECENTE}. As janelas de 7 e 28 dias contam dias de '
            'calendário — com buracos, uma "média de 7 dias" pode assentar '
            'em dois pontos')
    if desde is None:
        motivos.append('nenhuma medição de HRV')
    elif desde > 3:
        motivos.append(
            f'a última medição foi há {desde} dias. O HRV descreve o estado '
            'de HOJE; um valor de há uma semana não o substitui')

    return {
        'pode_prescrever': pode,
        'n_recentes': n_rec, 'janela': janela,
        'n_total': total,
        'dias_desde_ultima': desde,
        'hf_recentes': hf_rec,
        'motivos': motivos,
        'cobertura_recente_pct': round(n_rec / janela * 100),
        'o_que_fazer': (
            None if pode else
            'medir HRV nos próximos dias antes de usar esta tab para '
            'decidir. Com este histórico, os modelos ainda mostram '
            'tendências passadas, mas não uma prescrição para hoje'),
    }


# ══════════════════════════════════════════════════════════════════════════
# CORRELAÇÕES — só entre fontes INDEPENDENTES
#
# A tentação é correlacionar tudo com tudo. Mas o Plews, o Altini, o
# Javaloyes, o PSlope e o β saem todos do mesmo LnRMSSD: correlacioná-los
# entre si dá r alto sempre, e esse r mede quanto as JANELAS se sobrepõem,
# não quanto os métodos concordam. Seria o erro do AeT outra vez.
#
# O que se correlaciona aqui:
#
#   HRV × wellness      sensor contra percepção
#   HRV × RHR           mesma medição, relação que muda com a adaptação
#   HRV × carga         causa e efeito, separados no tempo
#   HRV × CTL/ATL/TSB   o PMC vem da carga, o HRV da resposta
#
# COM DESFASAMENTO. A carga de hoje afecta o HRV de amanhã, não o de hoje.
# Sem testar lags de 0 a 3 dias, a relação mais importante fica invisível.
# ══════════════════════════════════════════════════════════════════════════

# Lags curtos E longos.
#
# 0-3 dias apanha o efeito directo de um treino. Mas a adaptação a uma
# carga crónica leva semanas: um bloco de base de três semanas só se vê
# no HRV muito depois, e com lags de 3 dias essa relação fica invisível.
#
# Não se testam todos os dias de 0 a 28 — seriam 29 testes por série, e a
# correcção para comparações múltiplas comeria qualquer achado. Testam-se
# pontos espaçados, que é o suficiente para localizar a escala temporal
# da relação; se houver sinal aos 15 dias, também há aos 14 e aos 16.
LAGS = (0, 1, 2, 3, 7, 15, 21, 28)
MIN_PARES_CORR = 30

# Pares que NÃO se testam, e porquê. Fica escrito para não voltar a
# aparecer a ideia de os incluir.
# As chaves são ordenadas alfabeticamente, porque a procura faz
# tuple(sorted(...)). Escrevê-las por outra ordem faz a regra não pegar —
# e um par circular passa com rho=1.0 sem ninguém dar por isso.
CIRCULARES = {
    ('beta', 'lnrmssd'): 'o β é uma transformação do LnRMSSD',
    ('lnrmssd', 'plews'): 'o Plews é a média de 7 dias do LnRMSSD',
    ('altini', 'lnrmssd'): 'o Altini é o LnRMSSD contra a sua baseline',
    ('lnrmssd', 'pslope'): 'o PSlope é o declive do LnRMSSD',
    ('beta', 'plews'): 'ambos usam média₂₈ e SD₂₈ do mesmo sinal',
    ('altini', 'beta'): 'ambos comparam o dia com a sua própria baseline',
    ('altini', 'plews'): 'mesma banda, janelas diferentes',
    ('javaloyes', 'lnrmssd'): 'o Javaloyes parte da média de 7d do LnRMSSD',
    ('javaloyes', 'plews'): 'mesma banda SWC, tecto de HIGH à parte',
}

# Famílias: qualquer par DENTRO da mesma família é circular, mesmo que não
# esteja listado acima. É mais seguro do que enumerar todos os pares.
FAMILIA_DE = {
    'lnrmssd': 'ln', 'beta': 'ln', 'plews': 'ln', 'altini': 'ln',
    'pslope': 'ln', 'javaloyes': 'ln',
    'kiviniemi': 'hf', 'hf_power': 'hf',
}


def _spearman(a, b):
    pares = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(pares) < MIN_PARES_CORR:
        return None, len(pares)

    def _postos(vs):
        ordem = sorted(range(len(vs)), key=lambda i: vs[i])
        r = [0.0] * len(vs)
        i = 0
        while i < len(ordem):
            j = i
            while j + 1 < len(ordem) and vs[ordem[j + 1]] == vs[ordem[i]]:
                j += 1
            med = (i + j) / 2.0 + 1
            for k in range(i, j + 1):
                r[ordem[k]] = med
            i = j + 1
        return r

    n = len(pares)
    ra = _postos([p[0] for p in pares])
    rb = _postos([p[1] for p in pares])
    ma, mb = sum(ra) / n, sum(rb) / n
    sa = sum((v - ma) ** 2 for v in ra) ** 0.5
    sb = sum((v - mb) ** 2 for v in rb) ** 0.5
    if sa <= 0 or sb <= 0:
        return None, n
    r = sum((ra[i] - ma) * (rb[i] - mb) for i in range(n)) / (sa * sb)
    return max(-1.0, min(1.0, r)), n


def _p_de_r(r, n):
    if r is None or n < 4 or abs(r) >= 1:
        return 0.0 if r is not None and abs(r) >= 1 else None
    t = abs(r) * math.sqrt((n - 2) / (1 - r * r))
    try:
        from scipy.stats import t as _td
        return float(2 * (1 - _td.cdf(t, n - 2)))
    except ImportError:
        z = t
        return 2 * (1 - 0.5 * (1 + math.erf(z / math.sqrt(2))))


def _bh(ps, alfa=0.05):
    vs = sorted((p, i) for i, p in enumerate(ps) if p is not None)
    m = len(vs)
    corte = None
    for pos, (p, _i) in enumerate(vs, start=1):
        if p <= alfa * pos / m:
            corte = p
    return corte


def correlacoes(series, alvo='lnrmssd', lags=LAGS, alfa=0.05):
    """series: {'lnrmssd': [...], 'wellness': [...], 'kj': [...], ...}

    Testa cada série contra o alvo, com desfasamento. Lag positivo
    significa: a série X de HÁ n DIAS contra o alvo de hoje.
    """
    base = series.get(alvo)
    if not base:
        return {'ok': False, 'motivo': f'sem série "{alvo}"'}

    resultados, ps = [], []
    saltados = []
    for nome, vs in series.items():
        if nome == alvo or not vs:
            continue
        chave = tuple(sorted((alvo, nome)))
        fa, fb = FAMILIA_DE.get(alvo), FAMILIA_DE.get(nome)
        if chave in CIRCULARES:
            saltados.append({'par': f'{alvo} × {nome}',
                             'motivo': CIRCULARES[chave]})
            continue
        if fa and fa == fb:
            saltados.append({
                'par': f'{alvo} × {nome}',
                'motivo': (f'ambos vêm da família "{fa}" — o r mediria '
                           'quanto as janelas se sobrepõem, não quanto os '
                           'métodos concordam')})
            continue
        for lag in lags:
            # X de há `lag` dias contra o alvo de hoje
            a = vs[:len(vs) - lag] if lag else vs
            b = base[lag:] if lag else base
            m = min(len(a), len(b))
            r, n = _spearman(a[:m], b[:m])
            if r is None:
                continue
            p = _p_de_r(r, n)
            resultados.append({
                'serie': nome, 'lag': lag, 'rho': round(r, 3),
                'n': n, 'p': round(p, 5) if p else 0.0,
                'escala': ('imediato' if lag <= 1
                           else 'dias' if lag <= 3
                           else 'semana' if lag <= 7
                           else 'bloco' if lag <= 21 else 'mesociclo')})
            ps.append(p)

    corte = _bh(ps, alfa)
    for e in resultados:
        e['significativa'] = (corte is not None and e['p'] <= corte)

    # por série, o lag com maior |rho| entre os significativos
    melhores = {}
    for e in resultados:
        if not e['significativa']:
            continue
        m = melhores.get(e['serie'])
        if not m or abs(e['rho']) > abs(m['rho']):
            melhores[e['serie']] = e

    notas = []
    for nome, e in sorted(melhores.items(),
                          key=lambda kv: -abs(kv[1]['rho'])):
        sentido = 'sobem juntos' if e['rho'] > 0 else 'movem-se ao contrário'
        quando = ('no mesmo dia' if e['lag'] == 0
                  else f"com {e['lag']} dia(s) de atraso")
        contexto = {
            'imediato': 'é o efeito directo, do próprio dia ou do seguinte',
            'dias': 'é o efeito de um treino, que passa em poucos dias',
            'semana': ('é a escala de uma semana de carga, não de uma '
                       'sessão'),
            'bloco': ('é a escala de um bloco de treino. Relações a este '
                      'prazo não se veem no dia-a-dia'),
            'mesociclo': ('é a escala de um mesociclo. A esta distância a '
                          'relação pode ser real ou pode ser sazonalidade '
                          '— vale a pena olhar para o gráfico antes de '
                          'concluir'),
        }.get(e['escala'], '')
        notas.append(
            f"{nome} e {alvo} {sentido} {quando} (rho={e['rho']}, "
            f"n={e['n']}). {contexto}")

    # a que escala temporal cada série se relaciona
    por_escala = {}
    for e in resultados:
        if e['significativa']:
            por_escala.setdefault(e['escala'], []).append(e['serie'])

    return {
        'ok': True, 'alvo': alvo,
        'lags_testados': list(lags),
        'por_escala': {k: sorted(set(v)) for k, v in por_escala.items()},
        'pares': sorted(resultados,
                        key=lambda e: (e['serie'], e['lag'])),
        'melhores': melhores,
        'saltados_por_circularidade': saltados,
        'p_corte_bh': corte,
        'n_testes': len(resultados),
        'notas': notas,
        'metodo': ('Spearman com desfasamento de 0 a 3 dias, corrigido por '
                   'Benjamini-Hochberg. Mínimo de '
                   f'{MIN_PARES_CORR} dias em comum por par'),
        'aviso': (
            'os modelos que saem do LnRMSSD não são testados uns contra os '
            'outros: correlacioná-los mede quanto as janelas se sobrepõem, '
            'não quanto concordam. Só entram aqui fontes independentes'),
    }


# ══════════════════════════════════════════════════════════════════════════
# OS MODELOS COMO ALVO, não só o HRV em bruto
#
# Correlacionar a carga com o LnRMSSD responde a "a carga mexe no HRV?".
# Mas a pergunta prática é outra: "a carga mexe no que o modelo DIZ?" — e
# não é a mesma coisa.
#
# O Altini só reage quando o dia sai da banda; o Javaloyes tem memória de
# estado; o PSlope depende do declive. São transformações não-lineares do
# mesmo sinal, e uma delas pode alinhar-se melhor com a carga do que o
# valor contínuo. Se assim for, é essa que vale a pena seguir.
#
# Os estados têm de virar números ORDENADOS para se poder correlacionar.
# A escala é a mesma do voto (−1 pior, +1 melhor), mas com mais degraus
# onde o modelo os tem — o Spearman usa as ordens, portanto o que importa
# é a sequência e não a distância entre valores.
# ══════════════════════════════════════════════════════════════════════════

ESCALA_ORDINAL = {
    # Plews
    'abaixo': -1, 'dentro': 0, 'acima': 1,
    # Altini
    'supressão multi-dia': -2, 'supressão': -1, 'normal': 0, 'pico': 1,
    # Javaloyes e Kiviniemi
    'REST': -1, 'LOW': 0, 'HIGH': 1,
    # PSlope
    'NFOR crítico': -3, 'Fadiga': -2, 'Declínio leve': -1,
    'Estável': 0, 'Recuperação': 1, 'Supercompensação': 2,
}


def ordinal(estados):
    """Estados -> números ordenados, para o Spearman poder trabalhar."""
    return [ESCALA_ORDINAL.get(e) if e is not None else None
            for e in (estados or [])]


def correlacoes_multi_alvo(series_alvo, series_preditoras, lags=LAGS,
                           alfa=0.05):
    """Cada modelo contra cada série de carga, volume e PMC.

    series_alvo       {'lnrmssd': [...], 'plews': [...], 'altini': [...]}
                      já em escala numérica
    series_preditoras {'kj': [...], 'ctl': [...], 'horas': [...]}

    A correcção de Benjamini-Hochberg corre sobre TODOS os testes de
    todos os alvos ao mesmo tempo — não por alvo. Com 6 alvos × 15 séries
    × 8 lags são 720 testes, e corrigir por alvo deixaria passar 36
    falsos positivos.
    """
    todos, ps = [], []
    saltados = []
    testados_por_alvo = {}

    for alvo, base in series_alvo.items():
        if not base:
            continue
        testados_por_alvo.setdefault(alvo, 0)
        for nome, vs in series_preditoras.items():
            if not vs or nome == alvo:
                continue
            chave = tuple(sorted((alvo, nome)))
            fa, fb = FAMILIA_DE.get(alvo), FAMILIA_DE.get(nome)
            if chave in CIRCULARES or (fa and fa == fb):
                saltados.append({
                    'alvo': alvo, 'serie': nome,
                    'motivo': CIRCULARES.get(
                        chave, f'ambos da família "{fa}"')})
                continue
            for lag in lags:
                a = vs[:len(vs) - lag] if lag else vs
                b = base[lag:] if lag else base
                m = min(len(a), len(b))
                r, n = _spearman(a[:m], b[:m])
                if r is None:
                    continue
                p = _p_de_r(r, n)
                todos.append({
                    'alvo': alvo, 'serie': nome, 'lag': lag,
                    'rho': round(r, 3), 'n': n,
                    'p': round(p, 6) if p else 0.0,
                    'escala': ('imediato' if lag <= 1 else
                               'dias' if lag <= 3 else
                               'semana' if lag <= 7 else
                               'bloco' if lag <= 21 else 'mesociclo')})
                ps.append(p)
                testados_por_alvo[alvo] = testados_por_alvo.get(alvo, 0) + 1

    corte = _bh(ps, alfa)
    for e in todos:
        e['significativa'] = (corte is not None and e['p'] <= corte)

    # melhor par (alvo, série) — o lag com maior |rho| significativo
    melhores = {}
    for e in todos:
        if not e['significativa']:
            continue
        k = (e['alvo'], e['serie'])
        if k not in melhores or abs(e['rho']) > abs(melhores[k]['rho']):
            melhores[k] = e

    # que alvo responde melhor à carga? é a pergunta que isto resolve.
    #
    # TODOS os alvos passados entram aqui, mesmo sem relação
    # significativa — sem isto, um modelo sem relação desaparecia da
    # tabela exactamente como um modelo nunca testado, e as duas coisas
    # são informação diferente.
    por_alvo = {}
    for alvo in series_alvo:
        por_alvo[alvo] = {'n_relacoes': 0, 'melhor_rho': 0,
                          'melhor_serie': None, 'melhor_lag': None,
                          'n_testado': testados_por_alvo.get(alvo, 0)}
    for (alvo, _s), e in melhores.items():
        d = por_alvo[alvo]
        d['n_relacoes'] += 1
        if abs(e['rho']) > abs(d['melhor_rho']):
            d['melhor_rho'] = e['rho']
            d['melhor_serie'] = e['serie']
            d['melhor_lag'] = e['lag']

    ranking = sorted(por_alvo.items(),
                     key=lambda kv: (-abs(kv[1]['melhor_rho']),
                                     -kv[1]['n_testado']))
    conclusao = None
    if ranking:
        top, d = ranking[0]
        conclusao = (
            f'de todos os modelos, o {top} é o que mais se relaciona com o '
            f'treino: {d["n_relacoes"]} relações, a mais forte com '
            f'{d["melhor_serie"]} '
            + ('no mesmo dia' if d.get('melhor_lag') == 0
               else f'com {d.get("melhor_lag")} dia(s) de atraso')
            + f' (rho={d["melhor_rho"]}). Isso não o torna o modelo certo — '
              'torna-o o que melhor acompanha a carga, que é uma pergunta '
              'diferente de qual prescreve melhor')

    return {
        'ok': True,
        'testes': todos,
        'melhores': [{'alvo': k[0], **v} for k, v in melhores.items()],
        'por_alvo': por_alvo,
        'ranking': [k for k, _v in ranking],
        'alvos_sem_relacao': [k for k, v in por_alvo.items()
                              if v['n_relacoes'] == 0 and v['n_testado']],
        'alvos_nao_testados': [k for k in series_alvo
                               if not testados_por_alvo.get(k)],
        'conclusao': conclusao,
        'saltados': saltados,
        'p_corte_bh': corte,
        'n_testes': len(todos),
        'metodo': (
            'Spearman com atrasos de 0 a 28 dias. A correcção de '
            'Benjamini-Hochberg corre sobre todos os testes de todos os '
            'alvos em conjunto — corrigir por alvo deixaria passar falsos '
            'positivos proporcionais ao número de alvos'),
        'nota_ordinal': (
            'os estados (fadiga, normal, supressão…) foram convertidos '
            'numa escala ordenada. O Spearman usa as ordens, portanto o '
            'que conta é a sequência e não a distância entre os valores'),
    }


# ══════════════════════════════════════════════════════════════════════════
# PAINEL DE 7 DIAS (método do HRV4Training, guia do Altini)
#
# O conselho sai da MÉDIA DE 7 DIAS contra a faixa normal de 60 dias
# (± 1 SD), e não do valor de um dia. HRV, FC de repouso e CV do HRV são
# lidos juntos: o CV sozinho é ambíguo (estável pode ser bom ou suprimido).
# Os modelos acima continuam todos; isto é uma leitura a mais, ao lado.
# ══════════════════════════════════════════════════════════════════════════

def _janela(serie, i, n):
    """Valores não nulos de serie[i-n+1 .. i] (vazio se i < 0)."""
    if i < 0:
        return []
    return [v for v in serie[max(0, i - n + 1):i + 1] if v is not None]


def _dir(a, b, s):
    if a is None or b is None or not s:
        return 0
    return 1 if a - b > 0.5 * s else (-1 if a - b < -0.5 * s else 0)


TENDENCIA = {
    'estavel': 'Estável',
    'bem': 'A lidar bem com o treino',
    'ma': 'Má adaptação',
    'fadiga': 'Fadiga acumulada',
    'sat': 'Saturação (experimental)',
}

CLASSE_CV = {
    'bom': 'Estável, HRV na faixa: boa resposta',
    'instavel': 'Instável, HRV na faixa: atenção',
    'mau': 'Instável e HRV baixo: má resposta',
    'suprimido': 'Estável mas suprimido: longe do ideal',
    'normal': 'CV habitual',
}


def _voto_altini_7d(b7, m60, s60):
    """Média de 7 dias contra a faixa de 60 dias. Acima de 1,5 SD é atenção
    (o corpo ainda a recuperar), não prontidão: vota 0."""
    if b7 is None or m60 is None or s60 is None:
        return None
    if b7 < m60 - s60:
        return -1
    if b7 > m60 + 1.5 * s60:
        return 0
    if b7 > m60 + s60:
        return 1
    return 0


def _juntar_familias(votos_ln, voto_hf, voto_wl, pesos):
    fam = []
    vl = [v for v in votos_ln if v is not None]
    if vl:
        fam.append((sum(vl) / len(vl), pesos.get('lnrmssd', 0)))
    if voto_hf is not None:
        fam.append((voto_hf, pesos.get('hf', 0)))
    if voto_wl is not None:
        fam.append((voto_wl, pesos.get('subjectivo', 0)))
    den = sum(p for _v, p in fam)
    if not fam or not den:
        return None
    return sum(v * p for v, p in fam) / den


def _estado_score(s):
    if s is None:
        return None
    return 'carga' if s >= 0.5 else ('moderado' if s >= -0.2 else 'recuar')


def sintese_series(ln, swc=None, altini=None, jav=None, kiv=None, ps=None,
                   beta=None, wellness=None, pesos=None):
    """Score da síntese dia a dia: a do dia (a de sempre) e a de 7 dias.

    A de 7 dias troca o Altini do dia pelo Altini da média de 7 dias, o β
    do dia pela média de 7 dias do β, e o HF e o wellness pela média dos
    votos dos últimos 7 dias. Plews, Javaloyes e PSlope já são de 7 dias.
    """
    pesos = pesos or PESOS_POR_OMISSAO
    n = len(ln)

    def _serie(d, k):
        v = (d or {}).get(k) if isinstance(d, dict) else None
        return v if isinstance(v, list) and len(v) == n else [None] * n

    pl = _serie(swc, 'estado')
    al = _serie(altini, 'estado') if (altini or {}).get('ok') else [None] * n
    jv = _serie(jav, 'prescricao')
    pz = _serie(ps, 'zonas') if (ps or {}).get('ok') else [None] * n
    if (beta or {}).get('ok'):
        bt, ag, cr = beta['beta'], beta['agudo'], beta['cronico']
    else:
        bt = ag = cr = [None] * n
    bt7 = _rolling(bt, 7, _media, minimo=4)
    if (kiv or {}).get('ok'):
        kv = [(_VOTO.get(p) if h is not None else None)
              for p, h in zip(kiv['prescricao'], kiv['hf'])]
    else:
        kv = [None] * n
    wl = wellness if wellness and len(wellness) == n else [None] * n
    b7 = _rolling(ln, 7, _media, minimo=4)
    m60 = _rolling(ln, 60, _media, minimo=30)
    s60 = _rolling(ln, 60, _sd, minimo=30)

    dia, sete = [], []
    for i in range(n):
        base = [_VOTO.get(pl[i]), _VOTO.get(jv[i]), _VOTO.get(pz[i])]
        dia.append(_juntar_familias(
            base + [_VOTO.get(al[i]), _voto_beta(bt[i], ag[i], cr[i])],
            kv[i], wl[i], pesos))
        k7, w7 = _janela(kv, i, 7), _janela(wl, i, 7)
        sete.append(_juntar_familias(
            base + [_voto_altini_7d(b7[i], m60[i], s60[i]),
                    _voto_beta(bt7[i], ag[i], cr[i])],
            sum(k7) / len(k7) if k7 else None,
            sum(w7) / len(w7) if w7 else None, pesos))
    r = lambda v: round(v, 3) if v is not None else None
    return {'dia': [r(v) for v in dia], 'sete': [r(v) for v in sete],
            'estado_dia': [_estado_score(v) for v in dia],
            'estado_sete': [_estado_score(v) for v in sete],
            'metodo': ('a de 7 dias troca o Altini do dia pela média de 7 '
                       'dias contra a faixa de 60 dias, o β pela média de 7 '
                       'dias, e o HF e o wellness pela média dos votos dos '
                       'últimos 7 dias')}


def painel(ln, rhr, rmssd, subj, doente=None):
    """Faixa normal, tendência de 14 dias, CV, o que puxa e mapa de calor.

    ln, rhr, rmssd: séries diárias alinhadas (None onde falta).
    subj: {nome: série} de itens em que MAIOR = MELHOR (escala 1–5 com
          5 = ótimo, e horas de sono).
    doente: série com 1 nos dias marcados como doente na folha.
    """
    n = len(ln)
    if sum(1 for v in ln if v is not None) < 30:
        return {'ok': False, 'motivo': 'são precisos 30 dias com HRV'}
    rhr = rhr if rhr and len(rhr) == n else [None] * n
    doente = doente if doente and len(doente) == n else [None] * n

    b7 = _rolling(ln, 7, _media, minimo=4)
    r7 = _rolling(rhr, 7, _media, minimo=4)
    m60 = _rolling(ln, 60, _media, minimo=30)
    s60 = _rolling(ln, 60, _sd, minimo=30)
    rm60 = _rolling(rhr, 60, _media, minimo=30)
    rs60 = _rolling(rhr, 60, _sd, minimo=30)

    def _cv(w):
        m = _media(w)
        s = _sd(w)
        return s / m * 100 if m and s is not None else None
    cv7 = _rolling(ln, 7, _cv, minimo=4)
    cm60 = _rolling(cv7, 60, _media, minimo=30)
    cs60 = _rolling(cv7, 60, _sd, minimo=30)
    # HRV normalizado: rMSSD sobre o RR médio da medição (RR = 60000/FC)
    nh = [(v / (60000.0 / f) * 100) if v is not None and f else None
          for v, f in zip(rmssd, rhr)]
    n7 = _rolling(nh, 7, _media, minimo=4)
    nm60 = _rolling(nh, 60, _media, minimo=30)
    ns60 = _rolling(nh, 60, _sd, minimo=30)

    def _baixo(i):
        return (b7[i] is not None and m60[i] is not None
                and s60[i] is not None and b7[i] < m60[i] - s60[i])

    tend = []
    for i in range(n):
        if i < 14 or b7[i] is None or m60[i] is None:
            tend.append(None)
            continue
        h = _dir(b7[i], b7[i - 14], s60[i])
        r = _dir(r7[i], r7[i - 14], rs60[i])
        c = _dir(cv7[i], cv7[i - 14], cs60[i])
        bx = _baixo(i)
        if h < 0 and r < 0:
            tend.append('sat')
        elif h < 0 and r > 0 and c > 0:
            tend.append('ma')
        elif (h < 0 and r > 0) or (bx and h <= 0 and r >= 0):
            tend.append('fadiga')
        elif h >= 0 and r <= 0 and c < 0 and not bx:
            tend.append('bem')
        else:
            tend.append('estavel')

    cvc = []
    for i in range(n):
        if None in (cv7[i], cm60[i], b7[i], m60[i]) or not cs60[i]:
            cvc.append(None)
            continue
        alto = cv7[i] > cm60[i] + cs60[i]
        if alto:
            cvc.append('mau' if _baixo(i) else 'instavel')
        elif _baixo(i):
            cvc.append('suprimido')
        else:
            cvc.append('bom' if cv7[i] <= cm60[i] else 'normal')

    L = n - 1

    def _z7(serie, inv=False):
        a, p = _janela(serie, L, 7), _janela(serie, L - 7, 28)
        s = _sd(p)
        if not a or not s:
            return None
        return (_media(a) - _media(p)) / s * (-1 if inv else 1)

    puxa = [{'nome': 'HRV', 'z': _z7(ln)},
            {'nome': 'FC de repouso', 'z': _z7(rhr, inv=True)}]
    zs = []
    for nome, serie in subj.items():
        z = _z7(serie)
        puxa.append({'nome': nome, 'z': z})
        if z is not None:
            zs.append(z)
    sub_media = sum(zs) / len(zs) if zs else None

    # conselho do dia, pela média de 7 dias
    ok_faixa = None not in (b7[L], m60[L], s60[L])
    h_baixo = ok_faixa and b7[L] < m60[L] - s60[L]
    h_muito = ok_faixa and b7[L] > m60[L] + 1.5 * s60[L]
    r_alto = (None not in (r7[L], rm60[L], rs60[L])
              and r7[L] > rm60[L] + rs60[L])
    nivel = 'verde'
    texto = 'Seguir o plano: HRV e FC de repouso dentro da faixa normal.'
    if not ok_faixa:
        nivel = 'cinza'
        texto = ('Sem média de 7 dias ou sem 30 dias para a faixa normal: '
                 'sem conselho hoje.')
    elif h_baixo and r_alto:
        nivel = 'vermelho'
        texto = ('Reduzir a intensidade: HRV abaixo e FC de repouso acima '
                 'da faixa normal ao mesmo tempo.')
    elif h_baixo or r_alto:
        nivel = 'laranja'
        texto = ('Atenção: ' + ('o HRV de 7 dias está abaixo' if h_baixo
                                else 'a FC de repouso de 7 dias está acima')
                 + ' da faixa normal. Ver o contexto antes de mexer no plano.')
    elif h_muito:
        nivel = 'laranja'
        texto = ('Atenção: HRV bem acima do habitual. Pode ser o corpo '
                 'ainda a recuperar, não prontidão.')
    if nivel == 'verde' and tend[L] in ('fadiga', 'ma'):
        nivel = 'laranja'
        texto = ('Manter, sem subir a carga: os valores estão na faixa, mas '
                 'a tendência de 14 dias aponta '
                 + ('fadiga acumulada' if tend[L] == 'fadiga'
                    else 'má adaptação') + '.')
    if ok_faixa and sub_media is not None and sub_media < -0.5:
        texto += ' E sentes-te pior que o habitual.'
        if nivel == 'verde':
            nivel = 'laranja'
    if doente[L] == 1:
        nivel = 'vermelho'
        texto = 'Doente marcado hoje: sem treino intenso, seja qual for o HRV.'

    # mapa de calor: cada dia contra os 60 dias anteriores, ± 0,5 SD
    mapa = {}
    for nome, serie in subj.items():
        cls = []
        for i in range(n):
            v = serie[i]
            p = _janela(serie, i - 1, 60)
            s = _sd(p)
            if v is None or not s:
                cls.append(None if v is None else 0)
                continue
            z = (v - _media(p)) / s
            cls.append(1 if z > 0.5 else (-1 if z < -0.5 else 0))
        mapa[nome] = cls

    r3 = lambda a, d=4: [round(v, d) if v is not None else None for v in a]
    return {
        'ok': True,
        'conselho': {'nivel': nivel, 'texto': texto,
                     'hrv_baixo': bool(h_baixo), 'hrv_muito_alto': bool(h_muito),
                     'fc_alta': bool(r_alto), 'subjectivo_z': sub_media,
                     'doente': doente[L] == 1},
        'b7': r3(b7), 'm60': r3(m60), 's60': r3(s60),
        'r7': r3(r7, 2), 'rm60': r3(rm60, 2), 'rs60': r3(rs60, 2),
        'cv7': r3(cv7, 3), 'cm60': r3(cm60, 3), 'cs60': r3(cs60, 3),
        'nh': r3(nh, 3), 'n7': r3(n7, 3), 'nm60': r3(nm60, 3),
        'ns60': r3(ns60, 3),
        'tendencia': tend, 'classe_cv': cvc,
        'nomes_tendencia': TENDENCIA, 'nomes_cv': CLASSE_CV,
        'puxa': puxa, 'mapa': mapa,
        'doente': [1 if d == 1 else 0 for d in doente],
        'metodo': ('faixa normal = média de 60 dias ± 1 SD do LnRMSSD; '
                   'conselho pela média de 7 dias; acima de 1,5 SD é '
                   'atenção. Tendência: os últimos 7 dias contra os 7 de '
                   'há 14 dias, com mudança acima de 0,5 SD de 60 dias'),
    }


def o_que_anda(ln, fatores, minimo=5):
    """Manhãs com e sem cada fator, em % do rMSSD, com intervalo de 90 %.

    Cada manhã é medida contra a média dos 30 dias anteriores (pelo menos
    15 medições), para a tendência não se confundir com o fator.
    fatores: [(nome, [True/False/None por dia])].
    """
    dev = []
    for i, v in enumerate(ln):
        p = _janela(ln, i - 1, 30)
        dev.append(v - _media(p) if v is not None and len(p) >= 15 else None)
    fora = []
    for nome, marca in fatores:
        com = [d for d, m in zip(dev, marca) if d is not None and m is True]
        sem = [d for d, m in zip(dev, marca) if d is not None and m is False]
        e = {'fator': nome, 'n_com': len(com), 'n_sem': len(sem)}
        if len(com) < minimo or len(sem) < minimo:
            e['ok'] = False
        else:
            d = _media(com) - _media(sem)
            se = ((_sd(com) ** 2) / len(com) + (_sd(sem) ** 2) / len(sem)) ** 0.5
            pc = lambda x: (math.exp(x) - 1) * 100
            e.update({'ok': True, 'pct': round(pc(d), 1),
                      'ic_inf': round(pc(d - 1.645 * se), 1),
                      'ic_sup': round(pc(d + 1.645 * se), 1)})
            e['claro'] = e['ic_inf'] > 0 or e['ic_sup'] < 0
        fora.append(e)
    return {'ok': True, 'fatores': fora,
            'metodo': ('diferença no rMSSD, em %, entre manhãs com e sem o '
                       'fator. Cada manhã contra a média dos 30 dias '
                       'anteriores. Intervalo de 90 % (Welch). Pelo menos '
                       f'{minimo} manhãs de cada lado')}


def correlacoes_7d(series, alvo='lnrmssd', lags=LAGS, alfa=0.05):
    """As mesmas correlações, do dia e entre médias de 7 dias.

    Médias de 7 dias seguidas partilham 6 dias, por isso no p-valor cada
    7 dias conta como uma observação. A correcção de Benjamini-Hochberg
    corre sobre todos os testes das duas escalas juntos.
    """
    base = series.get(alvo)
    if not base:
        return {'ok': False, 'motivo': f'sem série "{alvo}"'}
    base7 = _rolling(base, 7, _media, minimo=4)
    testes = []
    for nome, vs in series.items():
        if nome == alvo or not vs:
            continue
        fa, fb = FAMILIA_DE.get(alvo), FAMILIA_DE.get(nome)
        if tuple(sorted((alvo, nome))) in CIRCULARES or (fa and fa == fb):
            continue
        for tipo, a_s, b_s, div in (('dia', vs, base, 1),
                                    ('7d', _rolling(vs, 7, _media, minimo=4),
                                     base7, 7)):
            for lag in lags:
                a = a_s[:len(a_s) - lag] if lag else a_s
                b = b_s[lag:] if lag else b_s
                m = min(len(a), len(b))
                r, n = _spearman(a[:m], b[:m])
                if r is None:
                    continue
                p = _p_de_r(r, max(4, n // div))
                testes.append({'serie': nome, 'tipo': tipo, 'lag': lag,
                               'rho': round(r, 3), 'n': n, 'p': p})
    corte = _bh([t['p'] for t in testes], alfa)
    for t in testes:
        t['significativa'] = (corte is not None and t['p'] is not None
                              and t['p'] <= corte)
        t['p'] = round(t['p'], 5) if t['p'] is not None else None

    linhas = []
    for nome in dict.fromkeys(t['serie'] for t in testes):
        melhor = {}
        for tipo in ('dia', '7d'):
            c = [t for t in testes if t['serie'] == nome and t['tipo'] == tipo]
            sg = [t for t in c if t['significativa']] or c
            melhor[tipo] = max(sg, key=lambda t: abs(t['rho'])) if sg else None
        d, s = melhor['dia'], melhor['7d']
        ds = bool(d and d['significativa'])
        ss = bool(s and s['significativa'])
        usar = None
        if ss and (not ds or abs(s['rho']) > abs(d['rho'])):
            usar = '7d'
        elif ds:
            usar = 'dia'
        linhas.append({'serie': nome, 'dia': d, 'sete': s, 'usar': usar})
    return {'ok': True, 'alvo': alvo, 'linhas': linhas,
            'p_corte_bh': corte, 'n_testes': len(testes),
            'metodo': ('Spearman com atrasos de 0 a 28 dias, do dia e entre '
                       'médias de 7 dias. No p-valor de 7 dias cada 7 dias '
                       'conta como uma observação. Benjamini-Hochberg sobre '
                       'todos os testes das duas escalas juntos')}
