"""Fiabilidade dos campos da Intervals.icu, posta a prova contra os testes
Moxy gravados e o CP de cada season.

Cada campo (AeT, MSS, PBP, HRVT1...) e' estimado sessao a sessao por um
script da Intervals.icu. Aqui compara-se a mediana do campo na season de
cada teste Moxy com o BP1 (limiar aerobio) ou o BP2 (limiar) desse teste.
Os campos em bpm comparam-se em bpm com a FC do BP; os em W ou W/kg em
watts. O veredicto e' recalculado a cada pedido: um campo com erro
continua a ser lido e volta a contar logo que passe a cumprir a regra.

    fidedigno    |vies| <= 5 % (ou 5 bpm) em pelo menos 2 testes
    possivel     |vies| <= 10 % (ou 10 bpm), ou so' 1 teste para comparar
    erro         |vies| > 10 % (ou 10 bpm)
    configuracao o mesmo valor em todas as sessoes (vem das definicoes)
    sem_teste    nenhum teste Moxy na modalidade; herda 'erro' quando o
                 campo falha em todas as modalidades que tem testes
"""

import statistics as _st

FIDEDIGNO_PCT, POSSIVEL_PCT = 5.0, 10.0
FIDEDIGNO_BPM, POSSIVEL_BPM = 5.0, 10.0

# o que cada grupo compara no teste Moxy
REF_DO_GRUPO = {'aerobio': ('bp1_w', 'bp1_bpm'), 'limiar': ('bp2_w', 'bp2_bpm')}

ROTULO = {'fidedigno': 'Fidedigno', 'possivel': 'Possível', 'erro': 'Erro',
          'configuracao': 'Configuração', 'sem_teste': 'Sem teste Moxy',
          'sem_referencia': 'Sem referência'}


def _e_medido(c):
    """Os BP do proprio Moxy sao a referencia, nao se avaliam."""
    return c.get('fonte') == 'medido' or 'SmO2' in str(c.get('rotulo') or '')


def _valor_na_season(c, season, peso):
    """(valor, unidade) da mediana do campo nessa season: bpm ou W."""
    v = (c.get('p50_por_season') or {}).get(season)
    if v is None:
        return None, None
    eixo = c.get('eixo')
    if eixo == 'bpm':
        return float(v), 'bpm'
    if eixo == 'wkg':
        return (float(v) * float(peso), 'W') if peso else (None, None)
    if eixo == 'W':
        return float(v), 'W'
    return None, None


def _correlacao(pares):
    if len(pares) < 3:
        return None
    xs, ys = zip(*pares)
    if len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    try:
        return round(_st.correlation(xs, ys), 2)
    except Exception:
        return None


def avaliar_campo(c, testes, cp_por_season, season_de, peso):
    """Backtest de um campo. -> dict com n, vies, dp, vies_cp_pct, r_cp,
    unidade, veredicto e motivo."""
    grupo = c.get('grupo')
    _ps = [v for v in (c.get('p50_por_season') or {}).values() if v is not None]
    # o mesmo valor em todas as seasons (o AeTHR do Bike: 140,6 de 2021 a
    # 2026) e' uma definicao, mesmo que uma ou outra sessao varie
    if c.get('constante') or (len(_ps) >= 3 and max(_ps) == min(_ps)):
        return {'veredicto': 'configuracao', 'n': 0,
                'motivo': 'o mesmo valor em todas as sessões: vem das '
                          'definições, não é uma estimativa'}
    if grupo not in REF_DO_GRUPO:
        return {'veredicto': 'sem_referencia', 'n': 0,
                'motivo': 'não há um BP do Moxy que meça o mesmo'}
    ref_w, ref_bpm = REF_DO_GRUPO[grupo]
    difs, difs_cp, unidade = [], [], None
    refs, vals = [], []                  # o que o Moxy achou e o que o campo diz
    for t in testes:
        sea = season_de(t.get('data'))
        v, un = _valor_na_season(c, sea, peso)
        if v is None:
            continue
        ref = t.get(ref_bpm) if un == 'bpm' else t.get(ref_w)
        if not ref:
            continue
        unidade = un
        refs.append(float(ref))
        vals.append(v)
        difs.append(v - ref if un == 'bpm' else (v / ref - 1) * 100)
        cp = cp_por_season.get(sea)
        if un == 'W' and grupo == 'limiar' and cp:
            difs_cp.append((v / cp - 1) * 100)

    pares = []
    for sea, cp in cp_por_season.items():
        v, un = _valor_na_season(c, sea, peso)
        if v is not None and cp:
            pares.append((v, cp))
    r_cp = _correlacao(pares)

    out = {'n': len(difs), 'unidade': unidade, 'r_cp': r_cp,
           'vies': round(_st.mean(difs), 1) if difs else None,
           'moxy': round(_st.mean(refs), 1) if refs else None,
           'observado': round(_st.mean(vals), 1) if vals else None,
           'dp': round(_st.pstdev(difs), 1) if len(difs) > 1 else None,
           'vies_cp_pct': round(_st.mean(difs_cp), 1) if difs_cp else None}
    if not difs:
        out.update(veredicto='sem_teste',
                   motivo='nenhum teste Moxy numa season em que o campo exista')
        return out
    lim_ok, lim_pos = ((FIDEDIGNO_BPM, POSSIVEL_BPM) if unidade == 'bpm'
                       else (FIDEDIGNO_PCT, POSSIVEL_PCT))
    suf = ' bpm' if unidade == 'bpm' else ' %'
    va = abs(out['vies'])
    if va <= lim_ok and len(difs) >= 2:
        ver = 'fidedigno'
    elif va <= lim_pos:
        ver = 'possivel'
    else:
        ver = 'erro'
    # concorda em media mas anda ao contrario do CP entre seasons
    if ver == 'fidedigno' and r_cp is not None and r_cp < 0 and len(pares) >= 4:
        ver = 'possivel'
    ref_nome = 'BP1' if grupo == 'aerobio' else 'BP2'
    out['veredicto'] = ver
    out['motivo'] = (f"{out['vies']:+.1f}".replace('.', ',')
                     + f"{suf} do {ref_nome} do Moxy em {len(difs)} "
                     f"teste{'s' if len(difs) != 1 else ''}"
                     + ('; limite superior da banda, não entra no consenso'
                        if c.get('rotulo') in SO_BANDA else ''))
    return out


def herdar(veredicto, rotulo, outras):
    """Modalidade sem testes: 'erro' quando o campo falha em todas as que
    tem testes; senao fica 'possivel' (sem teste Moxy).
    outras: [{rotulo: veredicto}] das modalidades com testes."""
    vs = [o[rotulo] for o in outras if o.get(rotulo) not in (None, 'sem_teste')]
    if vs and all(v == 'erro' for v in vs):
        return 'erro', 'falha nas outras modalidades com teste Moxy'
    if vs:
        return 'possivel', 'sem teste Moxy nesta modalidade'
    return veredicto, None


def evolucao(campos, testes, cp_por_season, season_de, peso, seasons):
    """Por season: CP, BP1/BP2 do ultimo teste Moxy dessa season e a
    mediana de cada campo (W ou bpm)."""
    ultimo = {}
    for t in sorted(testes, key=lambda x: x.get('data') or ''):
        ultimo[season_de(t.get('data'))] = t
    out = []
    for sea in seasons:
        t = ultimo.get(sea) or {}
        linha = {'season': sea, 'cp_w': cp_por_season.get(sea),
                 'bp1_w': t.get('bp1_w'), 'bp2_w': t.get('bp2_w'),
                 'teste': t.get('data'), 'campos': {}}
        for c in campos:
            if _e_medido(c):
                continue
            v, un = _valor_na_season(c, sea, peso)
            if v is not None:
                linha['campos'][c.get('rotulo')] = {'v': round(v, 1), 'un': un}
        out.append(linha)
    return out


# Os veredictos entram no consenso assim: 'erro', 'configuracao' e
# 'sem_teste' nunca; 'possivel' so' no limiar aerobio (o limiar / MLSS tem
# sempre o CP como alternativa, e o aerobio nao).
NAO_CONTA = {'erro', 'configuracao', 'sem_teste'}

# Limite superior da banda do DFA-a1, nao uma estimativa do ponto do LT1:
# avalia-se e mostra-se, mas no consenso puxaria o LT1 para o fim da banda
# (no Run, 144 + 154 bpm -> ~344 W, praticamente o CP).
SO_BANDA = {'HRVT1PLUS'}


def conta_no_consenso(c, grupo):
    if c.get('rotulo') in SO_BANDA and c.get('veredicto') is not None:
        return False
    v = c.get('veredicto')
    if v is None:
        return True              # sem backtest (Moxy, ou chamada antiga)
    if v in NAO_CONTA:
        return False
    if v == 'possivel' and grupo != 'aerobio':
        return False
    return True
