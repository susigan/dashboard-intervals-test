"""Historico do W' por sessao e por repeticao, na base de dados do perfil.

Cada sessao analisada fica gravada: a classe automatica, a que o atleta
escolheu (se escolheu), o RPE, quao depressa gastou o W' e quanto recuperou
nos descansos. Com o tempo isto mostra:

  - se o RPE costuma ficar abaixo ou acima do que o W' mediu
    (treinos "leves" feitos fortes, ou o contrario);
  - se o que fizeste bate com o que querias fazer;
  - se esvazias o W' mais depressa (perfil do W', Welburn) e se recuperas
    melhor nos descansos (W' recuperado e queda da FC no 1.o minuto).

Classe escolhida em branco = a automatica estava certa.
"""

import hashlib
import json
from datetime import datetime, timedelta
from statistics import median

# sobe quando a analise muda: o botao "gravar sessoes antigas" volta a
# gravar as que ficaram com uma versao anterior
# 2: RPE lido contra o RPE esperado do tipo de treino
# 3: CP e W' a' data da sessao (nao os de hoje)
# 4: potencia congelada do PM5 conta como paragem; teste sem blocos marcados
# 5: CP da sessao pela regra das seasons (sem misturar uma season fraca com a anterior)
# 6: o CP de cada sessao volta a ser o da sua data pela regra actual (as
#    gravadas antes ficaram com o CP de regras antigas); e um CP gravado ou
#    apagado na tab CP-Model marca para refazer as sessoes a partir dessa data
VERSAO = 6
# o CP guardado numa sessao so' e' reutilizado (fixo) se foi gravado a partir
# desta versao; abaixo dela a sessao recalcula o CP da sua data
CP_FIXO_DESDE = 6

COLS_SESSAO = (
    'activity_id', 'data', 'modalidade', 'cp', 'wp', 'cp_modelo',
    'classe_auto', 'classe_escolhida', 'veredito', 'rpe', 'estado_rpe',
    'nivel_wprime', 'minimo_pct', 'kj_acima_cp', 'kj_rel', 'n_reps',
    'dur_med_s', 'pct_cp_med', 'taxa_med', 'gasto_rep_med',
    'gasto_10s', 'gasto_30s', 'gasto_60s', 'gasto_180s',
    'rec_pct_med', 'rec_s_med', 'rec_pct_cp_med', 'fcr60_med',
    'fc_max_sessao', 'fc_max_atleta', 'assinatura', 'atualizado', 'versao',
    'estado', 'fonte', 'cp_origem')

# estado: ok | sem_potencia | sem_cp | erro | apagada
# fonte: impressao digital da atividade na Intervals.icu (data, duracao,
# intervalos, potencia ignorada). Se mudar, a sessao volta a ser gravada.
ESTADOS_FORA = ('apagada',)

COLS_REP = (
    'activity_id', 'n', 'ini_s', 'dur_s', 'watts', 'pct_cp', 'taxa_pct_min',
    'gasto_pct', 'wp_ini_pct', 'wp_min_pct', 'wp_fim_pct', 'fc_max',
    'fc_media', 'rec_s', 'rec_pct_cp', 'rec_pct', 'wp_pos_rec_pct', 'fcr60')


def criar_tabelas(cn):
    cn.execute("""CREATE TABLE IF NOT EXISTS wprime_sessao (
        activity_id TEXT PRIMARY KEY, data TEXT, modalidade TEXT,
        cp REAL, wp REAL, cp_modelo TEXT,
        classe_auto TEXT, classe_escolhida TEXT, veredito TEXT,
        rpe REAL, estado_rpe TEXT, nivel_wprime TEXT,
        minimo_pct REAL, kj_acima_cp REAL, kj_rel REAL, n_reps INTEGER,
        dur_med_s REAL, pct_cp_med REAL, taxa_med REAL, gasto_rep_med REAL,
        gasto_10s REAL, gasto_30s REAL, gasto_60s REAL, gasto_180s REAL,
        rec_pct_med REAL, rec_s_med REAL, rec_pct_cp_med REAL, fcr60_med REAL,
        fc_max_sessao REAL, fc_max_atleta REAL, assinatura TEXT, atualizado TEXT,
        versao INTEGER)""")
    cols = {r[1] for r in cn.execute('PRAGMA table_info(wprime_sessao)')}
    for col, tipo in (('versao', 'INTEGER'), ('estado', 'TEXT'), ('fonte', 'TEXT'),
                      ('cp_origem', 'TEXT')):
        if col not in cols:
            cn.execute(f'ALTER TABLE wprime_sessao ADD COLUMN {col} {tipo}')
    cn.execute("""CREATE TABLE IF NOT EXISTS wprime_rep (
        activity_id TEXT, n INTEGER, ini_s INTEGER, dur_s INTEGER,
        watts REAL, pct_cp REAL, taxa_pct_min REAL, gasto_pct REAL,
        wp_ini_pct REAL, wp_min_pct REAL, wp_fim_pct REAL,
        fc_max REAL, fc_media REAL, rec_s INTEGER, rec_pct_cp REAL,
        rec_pct REAL, wp_pos_rec_pct REAL, fcr60 REAL,
        PRIMARY KEY (activity_id, n))""")
    cn.execute('CREATE INDEX IF NOT EXISTS ix_wps_mod_data '
               'ON wprime_sessao (modalidade, data)')


def linha_sessao(activity_id, data, modalidade, cp, wp, cp_modelo, res,
                 fc_max_atleta=None, classe_escolhida=None, fonte=None,
                 cp_origem=None):
    m = res.get('medidas') or {}
    j = res.get('gasto_janelas') or {}
    rc = res.get('recuperacao') or {}
    rpe = res.get('rpe') or {}
    efetiva = classe_escolhida or res.get('classe')
    vered = ((res.get('intencao') or {}).get(efetiva) or {}).get('veredito')
    d = {
        'activity_id': str(activity_id), 'data': (data or '')[:19],
        'modalidade': modalidade, 'cp': cp, 'wp': wp, 'cp_modelo': cp_modelo,
        'classe_auto': res.get('classe'), 'classe_escolhida': classe_escolhida,
        'veredito': vered, 'rpe': rpe.get('rpe'), 'estado_rpe': rpe.get('estado'),
        'nivel_wprime': rpe.get('nivel_w'), 'minimo_pct': res.get('minimo_pct'),
        'kj_acima_cp': res.get('kj_acima_cp'), 'kj_rel': res.get('kj_relativo'),
        'n_reps': m.get('n'), 'dur_med_s': m.get('dur'), 'pct_cp_med': m.get('pct'),
        'taxa_med': m.get('taxa'), 'gasto_rep_med': m.get('gasto_rep'),
        'gasto_10s': j.get('10'), 'gasto_30s': j.get('30'),
        'gasto_60s': j.get('60'), 'gasto_180s': j.get('180'),
        'rec_pct_med': rc.get('rec_pct_med'), 'rec_s_med': rc.get('rec_s_med'),
        'rec_pct_cp_med': rc.get('rec_pct_cp_med'), 'fcr60_med': rc.get('fcr60_med'),
        'fc_max_sessao': res.get('fc_max_sessao'), 'fc_max_atleta': fc_max_atleta,
        'versao': VERSAO, 'estado': 'ok', 'fonte': fonte, 'cp_origem': cp_origem,
    }
    reps = [{k: r.get(k) for k in COLS_REP if k != 'activity_id'}
            | {'activity_id': str(activity_id)} for r in res.get('reps') or []]
    d['assinatura'] = hashlib.md5(json.dumps([d, reps], sort_keys=True, default=str)
                                  .encode()).hexdigest()
    return d, reps


def gravar(cn, sessao, reps):
    """Grava a sessao e as repeticoes. True se alguma coisa mudou."""
    criar_tabelas(cn)
    row = cn.execute('SELECT assinatura FROM wprime_sessao WHERE activity_id = ?',
                     (sessao['activity_id'],)).fetchone()
    if row and row[0] == sessao['assinatura']:
        return False
    sessao = dict(sessao, atualizado=datetime.now().isoformat(timespec='seconds'))
    cn.execute(f"INSERT OR REPLACE INTO wprime_sessao ({','.join(COLS_SESSAO)}) "
               f"VALUES ({','.join('?' * len(COLS_SESSAO))})",
               [sessao.get(c) for c in COLS_SESSAO])
    cn.execute('DELETE FROM wprime_rep WHERE activity_id = ?', (sessao['activity_id'],))
    cn.executemany(f"INSERT INTO wprime_rep ({','.join(COLS_REP)}) "
                   f"VALUES ({','.join('?' * len(COLS_REP))})",
                   [[r.get(c) for c in COLS_REP] for r in reps])
    cn.commit()
    return True


def marcar_escolha(cn, activity_id, classe_escolhida, veredito):
    criar_tabelas(cn)
    cn.execute('UPDATE wprime_sessao SET classe_escolhida = ?, veredito = ?, '
               'assinatura = NULL WHERE activity_id = ?',
               (classe_escolhida or None, veredito, str(activity_id)))
    cn.commit()


def _sessoes(cn, modalidade, antes_de, dias):
    criar_tabelas(cn)
    desde = (datetime.fromisoformat(antes_de[:19]) - timedelta(days=dias)).isoformat()
    cur = cn.execute(f"SELECT {','.join(COLS_SESSAO)} FROM wprime_sessao "
                     'WHERE modalidade = ? AND data < ? AND data >= ? '
                     "AND classe_auto IS NOT NULL AND COALESCE(estado, 'ok') = 'ok' "
                     'ORDER BY data',
                     (modalidade, antes_de[:19], desde))
    return [dict(zip(COLS_SESSAO, r)) for r in cur.fetchall()]


def _mmss(s):
    s = int(round(s or 0))
    return f'{s // 60}:{s % 60:02d}'


def _med(vs):
    vs = [v for v in vs if v is not None]
    return median(vs) if vs else None


def resumo(cn, modalidade, classe, data, atual, dias=120):
    """O historico desta modalidade antes desta sessao, em frases curtas.

    atual: a linha_sessao desta sessao (para comparar).
    """
    ant = _sessoes(cn, modalidade, data, dias)
    out = {'n_total': len(ant), 'linhas': [], 'mesma_classe': []}
    if not ant:
        return out
    L = out['linhas']

    # RPE contra o W', em todas as sessoes com RPE
    com_rpe = [s for s in ant + [atual] if s.get('estado_rpe') in ('abaixo', 'acima', 'coerente')]
    if len(com_rpe) >= 5:
        ab = sum(1 for s in com_rpe if s['estado_rpe'] == 'abaixo')
        ac = sum(1 for s in com_rpe if s['estado_rpe'] == 'acima')
        n = len(com_rpe)
        if ab >= max(3, n * 0.3):
            L.append({'nivel': 'atencao', 'texto': (
                f'Em {ab} de {n} sessões o RPE ficou abaixo do esperado para o tipo de treino: '
                'tendes a achar os treinos mais leves do que são. Vê se o CP '
                'não está baixo demais, ou se os dias "leves" estão a sair fortes.')})
        elif ac >= max(3, n * 0.3):
            L.append({'nivel': 'atencao', 'texto': (
                f'Em {ac} de {n} sessões o RPE ficou acima do esperado para o tipo de treino: '
                'sentes os treinos mais duros do que o modelo diz. Pode ser '
                'fadiga acumulada, ou o CP está alto demais.')})
        else:
            L.append({'nivel': 'ok', 'texto': (
                f'Em {n - ab - ac} de {n} sessões o RPE bateu com o tipo de treino.')})

    # o que fizeste contra o que querias (so' quando escolheste outra classe)
    esc = [s for s in ant + [atual] if s.get('classe_escolhida')]
    if len(esc) >= 3:
        ac = sum(1 for s in esc if s.get('veredito') == 'acima')
        ab = sum(1 for s in esc if s.get('veredito') == 'abaixo')
        if ac or ab:
            L.append({'nivel': 'info', 'texto': (
                f'Nas {len(esc)} sessões em que escolheste o tipo de treino: '
                f'{ac} saíram mais fortes e {ab} mais leves do que o objetivo.')})

    # a mesma classe: velocidade de gasto e recuperacao
    efet = lambda s: s.get('classe_escolhida') or s.get('classe_auto')
    mesmas = [s for s in ant if efet(s) == classe]
    out['mesma_classe'] = [{k: s.get(k) for k in (
        'activity_id', 'data', 'minimo_pct', 'gasto_30s', 'gasto_60s', 'taxa_med',
        'rec_pct_med', 'fcr60_med', 'rpe', 'estado_rpe', 'pct_cp_med', 'dur_med_s')}
        for s in mesmas[-6:]]
    ref = (f'na sessão de {classe} anterior' if len(mesmas) == 1
           else f'nas {len(mesmas)} sessões de {classe} anteriores')
    if mesmas:
        g = _med(s.get('gasto_30s') for s in mesmas)
        if g is not None and atual.get('gasto_30s') is not None and classe in (
                'SIT', 'HIIT', 'HIIT longo'):
            dif = atual['gasto_30s'] - g
            L.append({'nivel': 'ok' if dif >= 0 else 'info', 'texto': (
                f'Em 30 s gastaste {atual["gasto_30s"]}% do W′ '
                f'({"+" if dif >= 0 else ""}{round(dif)} contra {round(g)}% {ref}). '
                + ('Esvazias o W′ mais depressa do que antes.' if dif >= 5 else ''))})
        f = _med(s.get('fcr60_med') for s in mesmas)
        if f is not None and atual.get('fcr60_med') is not None:
            dif = atual['fcr60_med'] - f
            L.append({'nivel': 'ok' if dif > -5 else 'atencao', 'texto': (
                f'A FC desceu {atual["fcr60_med"]} bpm no 1.º minuto de descanso '
                f'({"+" if dif >= 0 else ""}{round(dif)} bpm contra {round(f)} bpm {ref}).'
                + (' Recuperas pior do que o costume: fadiga?' if dif <= -5
                   else (' Recuperas melhor do que antes.' if dif >= 5 else '')))})
        r = _med(s.get('rec_pct_med') for s in mesmas)
        rs = _med(s.get('rec_s_med') for s in mesmas)
        if r is not None and atual.get('rec_pct_med') is not None:
            L.append({'nivel': 'info', 'texto': (
                f'Pelo modelo, cada descanso devolveu {atual["rec_pct_med"]}% do W′ gasto'
                + (f' em ~{_mmss(atual["rec_s_med"])}' if atual.get('rec_s_med') else '')
                + f' ({round(r)}%' + (f' em ~{_mmss(rs)}' if rs else '') + f' {ref}).')})
    else:
        L.append({'nivel': 'info', 'texto': (
            f'É a primeira sessão de {classe} em {modalidade} gravada nos últimos '
            f'{dias} dias: a comparação aparece na próxima.')})
    return out


def fonte_da_atividade(a):
    """Impressao digital do que muda a analise: se a atividade for editada
    na Intervals.icu (cortada, intervalos refeitos, potencia ignorada), a
    sessao volta a ser gravada."""
    a = a or {}
    chave = [str(a.get('start_date_local') or a.get('date') or '')[:19],
             a.get('type'), a.get('moving_time'), a.get('elapsed_time'),
             a.get('icu_ignore_power'), a.get('interval_summary'),
             a.get('icu_rpe') or a.get('perceived_exertion')]
    return hashlib.md5(json.dumps(chave, sort_keys=True, default=str)
                       .encode()).hexdigest()


def marcar(cn, activity_id, data, modalidade, estado, fonte=None, motivo=None):
    """Sessao que nao se pode analisar (sem potencia, sem CP, apagada):
    fica registada para nao se tentar outra vez enquanto nao mudar."""
    criar_tabelas(cn)
    cn.execute('DELETE FROM wprime_rep WHERE activity_id = ?', (str(activity_id),))
    cn.execute("""INSERT INTO wprime_sessao (activity_id, data, modalidade, estado,
                      fonte, versao, cp_origem, atualizado)
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                  ON CONFLICT(activity_id) DO UPDATE SET
                      estado = excluded.estado, fonte = COALESCE(excluded.fonte, fonte),
                      cp_origem = COALESCE(excluded.cp_origem, cp_origem),
                      versao = excluded.versao, atualizado = excluded.atualizado,
                      classe_auto = CASE WHEN excluded.estado = 'apagada'
                                         THEN classe_auto ELSE NULL END,
                      assinatura = NULL""",
               (str(activity_id), str(data or '')[:19], modalidade, estado, fonte,
                VERSAO, motivo, datetime.now().isoformat(timespec='seconds')))
    cn.commit()


def invalidar_cp(cn, modalidade, desde):
    """O CP desta modalidade mudou a partir de `desde` (um CP gravado ou
    apagado na tab CP-Model): as sessoes dessa data em diante voltam a
    calcular o CP da sua data. As anteriores nao mudam. -> quantas."""
    criar_tabelas(cn)
    cur = cn.execute(
        "UPDATE wprime_sessao SET versao = 0 WHERE modalidade = ? "
        "AND substr(data, 1, 10) >= ? AND COALESCE(estado, 'ok') = 'ok'",
        (modalidade, str(desde)[:10]))
    return cur.rowcount or 0


def ja_feitas(cn):
    """{activity_id: (versao, fonte, estado, cp_origem)} do que ja' esta' gravado."""
    criar_tabelas(cn)
    return {r[0]: (r[1], r[2], r[3], r[4]) for r in cn.execute(
        'SELECT activity_id, versao, fonte, estado, cp_origem FROM wprime_sessao')}
