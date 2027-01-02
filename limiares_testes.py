"""Zonas de treino pelos testes Moxy x VST: faixas de BP1 e BP2 em FC e watts.

As faixas saem da analise dos ultimos testes de cada modalidade (Moxy de
degraus + VST de blocos longos, setembro de 2026): os breakpoints da
respiracao, da FC do ultimo minuto, do SmO2 e do RPE nos degraus, e a
deriva da FC, da respiracao e do SmO2 nos blocos do VST para o BP2.
No Ski o SmO2 (sensor no vasto lateral) so' serve de apoio.

As 3 zonas:
    leve      abaixo do valor mais baixo do BP1
    moderado  do valor mais baixo do BP1 ate' antes do valor mais baixo do BP2
    pesado    a partir do valor mais baixo do BP2

A FC e' a media do ultimo minuto (FC estabilizada). Para classificar uma
sessao usa-se o intervalo de trabalho mais duro com pelo menos 2 min: a sua
potencia media e a FC no fim dele (o max_heartrate do intervalo). Descansos
e tiros curtos (onde a FC nao chega a subir) ficam de fora.

So' classifica, nao grava nada.
"""

from api_client import norm_tipo, num

LIMIARES = {
    'Bike': {'bp1_w': (180, 203), 'bp2_w': (232, 243),
             'bp1_fc': (144, 153), 'bp2_fc': (160, 164),
             'moxy': 'i186745853', 'vst': 'i187444569'},
    'Row': {'bp1_w': (149, 162), 'bp2_w': (211, 223),
            'bp1_fc': (140, 149), 'bp2_fc': (157, 165),
            'moxy': 'i185349684', 'vst': 'i188366277'},
    'Ski': {'bp1_w': (139, 159), 'bp2_w': (183, 204),
            'bp1_fc': (140, 152), 'bp2_fc': (162, 167),
            'moxy': 'i184364036', 'vst': 'i189368532'},
}
NOMES = ('leve', 'moderado', 'pesado')
MIN_INTERVALO_S = 120


def zona(v, bp1, bp2):
    """0 leve, 1 moderado, 2 pesado; None sem valor."""
    v = num(v, None)
    if v is None or v <= 0:
        return None
    if v < bp1[0]:
        return 0
    return 2 if v >= bp2[0] else 1


def tempos(hist, bp1, bp2):
    """Segundos em cada zona a partir de um histograma [{min,max,secs}].

    Um bin que atravessa um corte e' repartido em proporcao."""
    t = [0.0, 0.0, 0.0]
    cortes = (bp1[0], bp2[0])
    for b in hist or []:
        lo, hi, s = num(b.get('min')), num(b.get('max')) + 1, num(b.get('secs'))
        if hi <= lo or not s:
            continue
        lims = ((float('-inf'), cortes[0]), cortes, (cortes[1], float('inf')))
        for k, (a, c) in enumerate(lims):
            t[k] += s * max(0.0, min(hi, c) - max(lo, a)) / (hi - lo)
    return [round(x) for x in t]


def intervalo_mais_duro(ivs):
    """O WORK com >= 2 min de maior potencia media e o de maior FC final."""
    lista = ivs.get('icu_intervals') if isinstance(ivs, dict) else ivs
    work = [x for x in (lista or []) if isinstance(x, dict)
            and x.get('type') == 'WORK'
            and num(x.get('elapsed_time')) >= MIN_INTERVALO_S]
    if not work:
        return None
    pw = max(work, key=lambda x: num(x.get('average_watts')))
    fc = max(work, key=lambda x: num(x.get('max_heartrate') or x.get('average_heartrate')))
    return {'watts': num(pw.get('average_watts'), None),
            'watts_dur_s': num(pw.get('elapsed_time')),
            'fc': num(fc.get('max_heartrate') or fc.get('average_heartrate'), None),
            'fc_dur_s': num(fc.get('elapsed_time')),
            'n': len(work)}


def da_atividade(act, ivs, phist, hhist):
    """Zonas e classificacao desta sessao, ou None se a modalidade nao tem testes."""
    mod = norm_tipo(act.get('type'))
    L = LIMIARES.get(mod)
    if not L:
        return None
    duro = intervalo_mais_duro(ivs)
    classe = None
    if duro:
        classe = {'por_watts': zona(duro['watts'], L['bp1_w'], L['bp2_w']),
                  'por_fc': zona(duro['fc'], L['bp1_fc'], L['bp2_fc'])}
    return {'modalidade': mod,
            'bp1_w': list(L['bp1_w']), 'bp2_w': list(L['bp2_w']),
            'bp1_fc': list(L['bp1_fc']), 'bp2_fc': list(L['bp2_fc']),
            'fonte': {'moxy': L['moxy'], 'vst': L['vst']},
            'tempos_w': tempos(phist if isinstance(phist, list) else None, L['bp1_w'], L['bp2_w']),
            'tempos_fc': tempos(hhist if isinstance(hhist, list) else None, L['bp1_fc'], L['bp2_fc']),
            'intervalo': duro, 'classe': classe}


def backtest(acts, desde, ate, offset, n, get_many, mods=None, bruto=False):
    """Zonas dos testes para um lote de atividades (Bike, Row, Ski), so' leitura.

    Para comparar com o RPE: tempo em cada zona pela potencia e pela FC, e a
    classe do intervalo mais duro. get_many e' api_client.icu_get_many.
    mods: modalidades a incluir (por omissao as que tem testes). bruto: junta
    os histogramas e os intervalos WORK, para estudar modalidades sem testes."""
    mods = mods or list(LIMIARES)
    lista = sorted((a for a in acts if norm_tipo(a.get('type')) in mods
                    and desde <= (a.get('start_date_local') or '')[:10] <= ate),
                   key=lambda a: a.get('start_date_local') or '')
    lote = lista[offset:offset + n]
    pedidos = {}
    for a in lote:
        i = a.get('id')
        pedidos[f'{i}|ivs'] = (f"/activity/{i}/intervals", None)
        pedidos[f'{i}|pw'] = (f"/activity/{i}/power-histogram", None)
        pedidos[f'{i}|hr'] = (f"/activity/{i}/hr-histogram", None)
    res = get_many(pedidos) if pedidos else {}
    itens = []
    for a in lote:
        i = a.get('id')
        ivs, e1 = res.get(f'{i}|ivs', (None, 'sem resposta'))
        pw, e2 = res.get(f'{i}|pw', (None, 'sem resposta'))
        hr, e3 = res.get(f'{i}|hr', (None, 'sem resposta'))
        z = da_atividade(a, ivs, pw, hr) or {'modalidade': norm_tipo(a.get('type')), 'tempos_w': None,
                                             'tempos_fc': None, 'intervalo': intervalo_mais_duro(ivs), 'classe': None}
        item = {'id': i, 'date': (a.get('start_date_local') or '')[:10],
                      'type': z['modalidade'], 'rpe': a.get('icu_rpe'),
                      'duration_min': round(num(a.get('moving_time')) / 60.0, 1),
                      'tempos_w': z['tempos_w'], 'tempos_fc': z['tempos_fc'],
                      'intervalo': z['intervalo'], 'classe': z['classe'],
                      'erros': [e for e in (e1, e2, e3) if e] or None}
        if bruto:
            lst = ivs.get('icu_intervals') if isinstance(ivs, dict) else ivs
            item['power_histogram'] = pw if isinstance(pw, list) else None
            item['hr_histogram'] = hr if isinstance(hr, list) else None
            item['work'] = [{'s': num(x.get('elapsed_time')), 'w': num(x.get('average_watts'), None),
                             'fc': num(x.get('average_heartrate'), None), 'fc_max': num(x.get('max_heartrate'), None),
                             'v': num(x.get('average_speed'), None)}
                            for x in (lst or []) if isinstance(x, dict) and x.get('type') == 'WORK']
        itens.append(item)
    return {'total': len(lista), 'offset': offset, 'n': len(itens),
            'faixas': {k: {c: list(v[c]) for c in ('bp1_w', 'bp2_w', 'bp1_fc', 'bp2_fc')}
                       for k, v in LIMIARES.items()},
            'itens': itens}
