"""utils/balance.py — quanto da reserva já foi gasta, a cada momento.

DUAS RESERVAS, DUAS COBERTURAS DIFERENTES

  W′ balance   precisa só de POTÊNCIA, CP e W′.
               Funciona em TODAS as sessões — as 717.

  M′ balance   precisa de SmO2. É o análogo do W′ feito com a taxa de
               dessaturação em vez da potência.
               Só nas sessões com Moxy — 3 no Bike, 5 no Row, 5 no Ski.

Não há como calcular o M′ sem SmO2: é a definição dele.

QUAL MODELO, E PORQUÊ ESTE

Há duas famílias para o W′ balance:

  INTEGRAL (Skiba 2012) — a recuperação segue uma exponencial com uma
  constante de tempo τ que depende da diferença entre CP e a potência de
  recuperação. Ajusta melhor os dados originais, mas o τ tem de ser
  calibrado com testes específicos que este atleta não fez. Usar o τ da
  publicação seria importar a fisiologia de outra pessoa.

  DIFERENCIAL (Froncioni–Clarke–Skiba) — a recuperação é proporcional ao
  que falta encher:

      acima do CP:   dW′/dt = −(P − CP)
      abaixo do CP:  dW′/dt = +(W′ − W′bal) · (CP − P) / W′

  Não tem parâmetro livre. É o que se usa aqui, por isso: um modelo sem
  constante emprestada vale mais do que um modelo melhor com uma
  constante que não é do atleta.

A diferença prática: o diferencial recupera mais depressa em recuperações
longas e mais devagar em curtas. Fica dito no resultado.
"""


def _serie_limpa(vs):
    return [float(v) if v is not None else None for v in (vs or [])]


def _simular_wprime(ws, ts, cp, w_prime):
    """Corre o modelo diferencial uma vez. Devolve a serie e os totais."""
    bal = float(w_prime)
    serie, minimo, i_min = [], float(w_prime), 0
    esgotou = 0
    estava_a_zero = False
    ultimo_t = ts[0] if ts else 0
    kj = abaixo50 = abaixo25 = zero_acima = 0.0

    for i, p in enumerate(ws):
        dt = (ts[i] - ultimo_t) if i and ts[i] is not None else 1.0
        dt = dt if 0 < dt <= 10 else 1.0
        ultimo_t = ts[i] if ts[i] is not None else ultimo_t + dt
        if p is None:
            serie.append(round(bal))
            continue
        if p > cp:
            bal -= (p - cp) * dt
            kj += (p - cp) * dt
            # o modelo ja' estava a zero e o atleta continuou acima do CP:
            # o CP ou o W' estao subestimados
            if bal <= 0:
                zero_acima += dt
        else:
            # recuperacao proporcional ao que falta encher
            bal += (w_prime - bal) * (cp - p) / w_prime * dt
        bal = max(0.0, min(float(w_prime), bal))
        serie.append(round(bal))
        if bal < w_prime * 0.5:
            abaixo50 += dt
        if bal < w_prime * 0.25:
            abaixo25 += dt
        if bal < minimo:
            minimo, i_min = bal, i
        if bal <= 0 and not estava_a_zero:
            esgotou += 1
            estava_a_zero = True
        elif bal > w_prime * 0.05:
            estava_a_zero = False

    return {'serie': serie, 'minimo': minimo, 'i_min': i_min,
            'esgotou': esgotou, 'kj': kj, 'abaixo50': abaixo50,
            'abaixo25': abaixo25, 'zero_acima': zero_acima}


# Um erro de 5 W no CP muda muito o gasto de W' (Alex Welburn,
# podcast That Triathlon Show 728). A faixa
# CP +- 5 W mostra quanto a leitura da sessao depende desse numero.
SENSIBILIDADE_CP_W = 5.0
# Segundos acima do CP com o W' ja' a zero a partir dos quais se avisa
ZERO_ACIMA_AVISO_S = 30


def wprime_balance(tempo, watts, cp, w_prime):
    """W′ restante a cada instante, pelo modelo diferencial.

    Devolve a série, o mínimo atingido, quantas vezes chegou a zero, o
    trabalho feito acima do CP, o tempo com pouca reserva e a mesma
    leitura com o CP 5 W abaixo e acima.
    """
    if not cp or not w_prime or w_prime <= 0:
        return {'ok': False, 'motivo': 'sem CP ou W′'}
    ws = _serie_limpa(watts)
    ts = _serie_limpa(tempo) or list(range(len(ws)))
    if len(ws) < 30:
        return {'ok': False, 'motivo': f'só {len(ws)} pontos de potência'}

    cp, w_prime = float(cp), float(w_prime)
    r = _simular_wprime(ws, ts, cp, w_prime)
    minimo, i_min, esgotou = r['minimo'], r['i_min'], r['esgotou']

    sens = {}
    for nome, c in (('cp_menos', cp - SENSIBILIDADE_CP_W),
                    ('cp_mais', cp + SENSIBILIDADE_CP_W)):
        s = _simular_wprime(ws, ts, c, w_prime)
        sens[nome] = {'cp': round(c, 1), 'serie': s['serie'],
                      'minimo_pct': round(s['minimo'] / w_prime * 100, 1),
                      'kj_acima_cp': round(s['kj'] / 1000, 2)}

    zero_acima = round(r['zero_acima'])
    return {
        'ok': True,
        'serie': r['serie'],
        'w_prime': round(w_prime),
        'cp': round(cp, 1),
        'minimo_j': round(minimo),
        'minimo_pct': round(minimo / w_prime * 100, 1),
        'instante_do_minimo_s': (round(ts[i_min])
                                 if i_min < len(ts) and ts[i_min] is not None
                                 else None),
        'vezes_esgotado': esgotou,
        'kj_acima_cp': round(r['kj'] / 1000, 2),
        'tempo_abaixo_50_s': round(r['abaixo50']),
        'tempo_abaixo_25_s': round(r['abaixo25']),
        'zero_acima_cp_s': zero_acima,
        'aviso_subestimado': zero_acima > ZERO_ACIMA_AVISO_S,
        'sensibilidade': sens,
        'modelo': 'diferencial (Froncioni–Clarke–Skiba), sem τ calibrado',
        'leitura': _ler_balance(minimo / w_prime, esgotou, 'W′'),
        'nota': ('recuperação proporcional ao que falta encher, sem '
                 'constante de tempo. O modelo integral de Skiba ajusta '
                 'melhor mas exige um τ calibrado com testes que não '
                 'existem — usar o da publicação seria importar a '
                 'fisiologia de outra pessoa'),
    }


def comparar_fontes(tempo, watts, fontes):
    """A mesma sessao com o CP e o W' de varias fontes.

    fontes: lista de (nome, cp, w_prime). As que nao tem os dois valores
    ficam de fora. Devolve o minimo e o trabalho acima do CP de cada uma.
    """
    ws = _serie_limpa(watts)
    ts = _serie_limpa(tempo) or list(range(len(ws)))
    out = []
    if len(ws) < 30:
        return out
    for nome, cp, wp in fontes:
        if not cp or not wp or wp <= 0:
            continue
        r = _simular_wprime(ws, ts, float(cp), float(wp))
        out.append({'nome': nome, 'cp': round(float(cp), 1),
                    'w_prime': round(float(wp)),
                    'minimo_pct': round(r['minimo'] / wp * 100, 1),
                    'kj_acima_cp': round(r['kj'] / 1000, 2),
                    'esgotou': r['esgotou'] > 0})
    return out


def mprime_balance(tempo, smo2, cer, m_prime, suavizar=15):
    """M′ restante a cada instante — o análogo do W′ com SmO2.

    cer: taxa crítica de dessaturação, em %/s (valor NEGATIVO ou o seu
    módulo; normaliza-se aqui).
    m_prime: reserva, na mesma unidade integrada (% · s).
    """
    if cer is None or not m_prime:
        return {'ok': False, 'motivo': 'sem CER ou M′'}
    vs = _serie_limpa(smo2)
    ts = _serie_limpa(tempo) or list(range(len(vs)))
    if len(vs) < 30:
        return {'ok': False, 'motivo': f'só {len(vs)} pontos de SmO2'}

    cer = abs(float(cer))
    m_prime = abs(float(m_prime))

    # taxa instantanea de queda, suavizada: a derivada ponto a ponto do
    # SmO2 e' dominada por ruido, e sem suavizar o balance oscila sem
    # significado
    taxa = []
    meia = max(1, suavizar // 2)
    for i in range(len(vs)):
        a = max(0, i - meia)
        b = min(len(vs) - 1, i + meia)
        if vs[a] is None or vs[b] is None or ts[b] == ts[a]:
            taxa.append(None)
            continue
        taxa.append((vs[b] - vs[a]) / (ts[b] - ts[a]))

    bal = m_prime
    serie, minimo, i_min = [], m_prime, 0
    esgotou = 0
    estava_a_zero = False
    ultimo_t = ts[0]

    for i, r in enumerate(taxa):
        dt = (ts[i] - ultimo_t) if i else 1.0
        dt = dt if 0 < dt <= 10 else 1.0
        ultimo_t = ts[i]
        if r is None:
            serie.append(round(bal, 1))
            continue
        queda = -r  # positivo quando o SmO2 desce
        if queda > cer:
            bal -= (queda - cer) * dt
        else:
            bal += (m_prime - bal) * (cer - queda) / m_prime * dt
        bal = max(0.0, min(m_prime, bal))
        serie.append(round(bal, 1))
        if bal < minimo:
            minimo, i_min = bal, i
        if bal <= 0 and not estava_a_zero:
            esgotou += 1
            estava_a_zero = True
        elif bal > m_prime * 0.05:
            estava_a_zero = False

    return {
        'ok': True,
        'serie': serie,
        'm_prime': round(m_prime, 1),
        'cer_pct_por_s': round(cer, 4),
        'minimo': round(minimo, 1),
        'minimo_pct': round(minimo / m_prime * 100, 1),
        'instante_do_minimo_s': round(ts[i_min]) if i_min < len(ts) else None,
        'vezes_esgotado': esgotou,
        'suavizacao_s': suavizar,
        'modelo': 'diferencial, análogo ao W′ balance',
        'leitura': _ler_balance(minimo / m_prime, esgotou, 'M′'),
        'limite': ('o M′ e o CER vêm de um ajuste que precisa de ensaios de '
                   'durações diferentes até à exaustão. Se esse ajuste não '
                   'for válido, esta série é aritmética correcta sobre '
                   'parâmetros errados'),
    }


def _ler_balance(fraccao_minima, esgotou, nome):
    if esgotou:
        return (f'a reserva {nome} chegou a zero {esgotou} vez(es): o '
                'esforço foi até ao limite do que o modelo prevê ser '
                'sustentável')
    if fraccao_minima < 0.15:
        return (f'restaram {round(fraccao_minima * 100)}% da reserva {nome} '
                'no pior momento — muito perto do limite')
    if fraccao_minima < 0.5:
        return (f'a reserva {nome} desceu a {round(fraccao_minima * 100)}%: '
                'esforço substancial, com margem')
    return (f'a reserva {nome} nunca desceu abaixo de '
            f'{round(fraccao_minima * 100)}%: a sessão ficou longe do limite')


# ══════════════════════════════════════════════════════════════════════════
# ROLLING — média móvel para o gráfico
#
# Serve para o utilizador escolher a janela, de 10 s a 2 min, e ver o mesmo
# sinal com mais ou menos detalhe.
#
# Centrada, não à esquerda: uma média móvel à esquerda desloca todos os
# picos para a direita pela metade da janela. Com 2 min de janela isso
# seriam 60 s de erro na leitura de quando uma coisa aconteceu — e o que
# se procura nestes gráficos é precisamente o QUANDO.
#
# As reservas W′ e M′ NÃO devem ser suavizadas: já são um integral, e
# suavizar um integral é suavizar duas vezes. Ficam na lista de excepções.
# ══════════════════════════════════════════════════════════════════════════

JANELAS_S = (0, 10, 30, 60, 120)

NAO_SUAVIZAR = ('wprime', 'mprime')


def rolling(vs, janela_s, hz=1.0, centrada=True):
    """Média móvel. janela_s=0 devolve a série intacta."""
    if not janela_s or janela_s <= 0:
        return list(vs or [])
    n = len(vs or [])
    if not n:
        return []
    w = max(1, int(round(janela_s * hz)))
    metade = w // 2
    fora = []
    for i in range(n):
        a = max(0, i - metade) if centrada else max(0, i - w + 1)
        b = min(n, i + metade + 1) if centrada else i + 1
        jan = [x for x in vs[a:b] if x is not None]
        fora.append(sum(jan) / len(jan) if jan else None)
    return fora


def aplicar_rolling(canais, janela_s, hz=1.0, excepcoes=NAO_SUAVIZAR):
    """Aplica rolling a todos os canais, menos às excepções."""
    if not janela_s:
        return dict(canais or {}), []
    fora, suavizados = {}, []
    for k, v in (canais or {}).items():
        if k.lower() in excepcoes:
            fora[k] = list(v)
        else:
            fora[k] = rolling(v, janela_s, hz)
            suavizados.append(k)
    return fora, suavizados
