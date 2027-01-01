"""api_cp.py — endpoints de Critical Power e do historico do perfil.

Vive fora do app.py para o manter navegavel. Registado com
    import api_cp; api_cp.registar(app)

Fonte dos MMP: tabela power_curves, sincronizada da API da Intervals.icu.
Nada aqui vem da Google Sheet -- a Sheet so' alimenta wellness e composicao
corporal (peso e %BF), que entram no perfil metabolico como entrada
antropometrica, nao como medida fisiologica.
"""

import os
import sys
import json
import traceback
from datetime import datetime

from flask import jsonify, request

_UTILS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'utils')


def _mods():
    """Mapa tipo-da-API -> modalidade. No config chama-se TYPE_MAP; o
    app.py importa-o como CFG_MODALIDADES, dai o engano inicial."""
    from config import TYPE_MAP
    return TYPE_MAP


def _variantes(modalidade):
    return [k for k, v in _mods().items() if v == modalidade]


def _pmax_icu(modalidade, janela_dias=None):
    """p_max da Intervals.icu, da actividade mais recente que o tenha.

    E' a mesma fonte do repo Streamlit. O pico de 1 s da power curve, que se
    usava aqui, e' outra coisa: mede o instante mais forte de uma sessao
    qualquer e sobe com qualquer arranque brusco. O p_max do modelo da
    Intervals.icu e' estimado da curva inteira e e' bastante mais estavel.
    """
    import json as _json
    import db as _db
    variantes = _variantes(modalidade)
    if not variantes:
        return None, None
    cond = [f"type IN ({','.join('?' * len(variantes))})", "raw IS NOT NULL"]
    args = list(variantes)
    if janela_dias:
        from datetime import timedelta
        args.append((datetime.now() - timedelta(days=int(janela_dias)))
                    .strftime('%Y-%m-%d'))
        cond.append("date >= ?")
    linhas = _db._exec(
        f"""SELECT date, raw FROM activities WHERE {' AND '.join(cond)}
             ORDER BY date DESC LIMIT 400""", tuple(args), fetch='all') or []
    for data, raw in linhas:
        try:
            j = raw if isinstance(raw, dict) else _json.loads(raw)
        except Exception:
            continue
        for chave in ('p_max', 'icu_pm_p_max', 'icu_rolling_p_max'):
            v = (j or {}).get(chave)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
                return float(v), {'campo': chave, 'data': str(data)[:10]}
    return None, None


def _dados_cp(cpm, modalidade, registos, season, op):
    """MMP do ajuste com as opcoes da pagina: as mesmas no calculo
    (/api/cp/modelos) e no Guardar, para se gravar o que se ve."""
    classicas = [int(x) for x in str(op.get('classicas') or '').split(',')
                 if x.strip().isdigit()]
    sem_dup = op.get('duplicados') != 'manter'
    dados = cpm.pontos_de_curvas(
        registos, modalidade, season_activa=season,
        limiar_max=op.get('limiar_max'), excluir_duplicados=sem_dup,
        modo=op.get('modo') or 'margem', duracoes=classicas or None)
    # Pmax da Intervals.icu tem prioridade sobre o pico de 1 s
    pm, origem = _pmax_icu(modalidade, op.get('janela'))
    if pm:
        dados['pmax_1s'] = dados.get('pmax')
        dados['pmax'] = pm
        dados['pmax_origem'] = origem
    overrides = {}
    for k, v in op.items():
        if str(k).startswith('mmp_'):
            try:
                overrides[int(k[4:])] = float(v)
            except (ValueError, TypeError):
                pass
    durs = [int(x) for x in str(op.get('duracoes') or '').split(',')
            if x.strip().isdigit()]
    if overrides or durs:
        dados = cpm.aplicar_ajustes(dados, modalidade, overrides, durs,
                                    excluir_duplicados=sem_dup)
    # pontos juntados das actividades com uso 'ajuste', da season do ajuste
    # (ou das de onde vem o conjunto); numa janela/ano, os do periodo
    pontos = pontos_atividade(modalidade)
    if season:
        seas = {season} | set((dados.get('seasons') or {}).values())
    else:
        datas = [r.get('date') for r in registos if r.get('date')]
        lo, hi = (min(datas), max(datas)) if datas else ('', '')
        pontos = [p for p in pontos if lo <= (p.get('data') or '') <= hi]
        seas = None
    dados['pontos_atividade'] = pontos
    dados['pontos_no_ajuste'] = juntar_pontos_ao_ajuste(
        dados, pontos, seas, excluidos(modalidade), sem_dup)
    return dados


def _registos(modalidade, janela_dias=None, ate=None):
    """power_curves da modalidade, com a season de cada uma.

    janela_dias filtra por data em vez de por season. As seasons deste
    atleta sao irregulares -- January 2023 cobre dois anos e meio, January
    2026 sete meses -- e comparar CP entre elas compara janelas de
    tamanhos diferentes. Uma janela movel fixa (365 dias) resolve isso.
    """
    import db as _db
    from config import season_de
    try:
        from api_client import seasons_do_atleta
        marcos = seasons_do_atleta() or []
    except Exception:
        marcos = []
    variantes = _variantes(modalidade)
    if not variantes:
        return None, None, marcos
    cond, args = [f"type IN ({','.join('?' * len(variantes))})"], list(variantes)
    if janela_dias:
        from datetime import timedelta
        limite = (datetime.now() - timedelta(days=int(janela_dias))).strftime('%Y-%m-%d')
        cond.append("date >= ?")
        args.append(limite)
    if ate:
        # so' o que ja' existia nessa data: o CP que se sabia na altura
        cond.append("date <= ?")
        args.append(str(ate)[:10])
    linhas = _db._exec(
        f"""SELECT date, secs, watts, activity_id FROM power_curves
             WHERE {' AND '.join(cond)}
             ORDER BY date DESC""", tuple(args), fetch='all') or []
    # esforcos que o atleta marcou como erro (pico do monitor, GPS) nao
    # entram no CP
    fora = excluidos(modalidade)
    linhas_aid = [(d, s_, w, aid) for d, s_, w, aid in linhas if str(aid) not in fora]
    linhas = [(d, s_, w) for d, s_, w, _a in linhas_aid]
    registos = [{'date': str(d)[:10] if d else None, 'secs': s, 'watts': w,
                 'season': season_de(str(d)[:10] if d else None, marcos),
                 'activity_id': str(aid) if aid is not None else None}
                for d, s, w, aid in linhas_aid]
    return registos, linhas, marcos


_CACHE_CP_DATA = {}


def _tabela_teto(cn):
    cn.execute("""CREATE TABLE IF NOT EXISTS pmax_teto (
        modalidade TEXT PRIMARY KEY, teto_w REAL, activity_id TEXT,
        atualizado TEXT)""")
    cn.execute("""CREATE TABLE IF NOT EXISTS pmax_teto_ignorados (
        activity_id TEXT PRIMARY KEY, modalidade TEXT, data TEXT,
        w REAL, criado TEXT)""")


def teto_pmax(modalidade):
    """Teto da potencia de 1 s desta modalidade: acima dele um valor e'
    pico do sensor e nao entra na curva nem no perfil metabolico.
    O gravado (quando o atleta o actualizou) ou o padrao do perfil.
    -> (teto_w, gravado: bool, ignorados: set de activity_id)"""
    sys.path.insert(0, _UTILS)
    import perfil_metabolico as pm
    padrao = float(pm.PMAX_PLAUSIVEL.get(modalidade, 2000))
    try:
        import drive_db_perfil as ddp
        cn = ddp.get_conn()
        _tabela_teto(cn)
        r = cn.execute("SELECT teto_w FROM pmax_teto WHERE modalidade = ?",
                       (modalidade,)).fetchone()
        ign = {str(x[0]) for x in cn.execute(
            "SELECT activity_id FROM pmax_teto_ignorados WHERE modalidade = ?",
            (modalidade,)).fetchall()}
        cn.close()
        if r and r[0]:
            return float(r[0]), True, ign
        return padrao, False, ign
    except Exception:
        return padrao, False, set()


def gravar_teto(modalidade, acao, activity_id, w=None, data=None):
    """acao 'actualizar': o teto passa a w (o valor era real).
    acao 'ignorar': o valor desta sessao era pico; deixa de ser apontado."""
    import drive_db_perfil as ddp
    agora = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cn = ddp.get_conn()
    _tabela_teto(cn)
    if acao == 'actualizar':
        cn.execute("INSERT OR REPLACE INTO pmax_teto VALUES (?,?,?,?)",
                   (modalidade, float(w), str(activity_id), agora))
    else:
        cn.execute("INSERT OR REPLACE INTO pmax_teto_ignorados VALUES (?,?,?,?,?)",
                   (str(activity_id), modalidade, str(data or '')[:10],
                    float(w) if w else None, agora))
    cn.commit()
    cn.close()
    limpar_cache_cp_data()
    ddp.upload_em_fundo()


# ── pontos juntados a partir da pagina da actividade ─────────────────────
# Esforcos maximos de 1 a 60 min que o atleta escolheu juntar ao CP Model.
# 'validacao' (por omissao): so' se mostram e servem para ver qual modelo
# acerta fora dos pontos do ajuste. 'ajuste': entram nos pontos do ajuste
# da season deles.

def _tabela_pontos(cn):
    cn.execute("""CREATE TABLE IF NOT EXISTS cp_pontos_atividade (
        activity_id TEXT, modalidade TEXT, data TEXT, season TEXT,
        t INTEGER, w REAL, uso TEXT, criado TEXT,
        PRIMARY KEY (activity_id, t))""")


def pontos_atividade(modalidade, activity_id=None):
    """[{activity_id, data, season, t, w, uso}] desta modalidade."""
    try:
        import drive_db_perfil as ddp
        cn = ddp.get_conn()
        _tabela_pontos(cn)
        q = ("SELECT activity_id, data, season, t, w, uso FROM cp_pontos_atividade "
             "WHERE modalidade = ?")
        a = [modalidade]
        if activity_id:
            q += " AND activity_id = ?"
            a.append(str(activity_id))
        rows = cn.execute(q + " ORDER BY data, t", a).fetchall()
        cn.close()
    except Exception:
        return []
    # a season e' lida de novo da data: se as seasons mudarem na
    # Intervals.icu, o ponto acompanha (a gravada fica so' de registo)
    try:
        from config import season_de
        from api_client import seasons_do_atleta
        marcos = seasons_do_atleta() or []
    except Exception:
        season_de, marcos = None, []
    return [{'activity_id': r[0], 'data': r[1],
             'season': season_de(r[1], marcos) if season_de else r[2],
             't': int(r[3]), 'w': float(r[4]), 'uso': r[5] or 'validacao'}
            for r in rows]


def gravar_ponto(modalidade, acao, activity_id, t, w=None, data=None, uso=None):
    """acao 'juntar' | 'tirar' | 'uso' (uso: 'validacao' | 'ajuste')."""
    import drive_db_perfil as ddp
    from config import season_de
    agora = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cn = ddp.get_conn()
    _tabela_pontos(cn)
    if acao == 'juntar':
        try:
            from api_client import seasons_do_atleta
            marcos = seasons_do_atleta() or []
        except Exception:
            marcos = []
        d = str(data or '')[:10]
        cn.execute("INSERT OR REPLACE INTO cp_pontos_atividade VALUES (?,?,?,?,?,?,?,?)",
                   (str(activity_id), modalidade, d, season_de(d, marcos),
                    int(t), float(w), uso or 'validacao', agora))
    elif acao == 'tirar':
        cn.execute("DELETE FROM cp_pontos_atividade WHERE activity_id = ? AND t = ?",
                   (str(activity_id), int(t)))
    else:
        cn.execute("UPDATE cp_pontos_atividade SET uso = ? WHERE activity_id = ? AND t = ?",
                   (uso, str(activity_id), int(t)))
    cn.commit()
    cn.close()
    limpar_cache_cp_data()
    ddp.upload_em_fundo()


def juntar_pontos_ao_ajuste(dados, pontos, seasons, excluidos=(), sem_dup=True):
    """Poe nos pontos do ajuste os juntados com uso 'ajuste' cuja season e'
    uma das do ajuste (None: todas). Na mesma duracao fica o maior. Devolve
    os que entraram."""
    sys.path.insert(0, _UTILS)
    import cp_model as cpm
    usados = [p for p in pontos
              if p.get('uso') == 'ajuste' and str(p.get('activity_id')) not in excluidos
              and (seasons is None or p.get('season') in seasons)]
    if not usados:
        return []
    for chave in ('all_mmp_pts', 'all_mmp_pts_full'):
        pts = {float(t): float(w) for w, t in (dados.get(chave) or [])}
        for p in usados:
            t = float(p['t'])
            pts[t] = max(pts.get(t, 0.0), float(p['w']))
        lista = sorted(((w, t) for t, w in pts.items()), key=lambda x: x[1])
        if sem_dup:
            limpos, _fora = cpm.marcar_duplicados(lista)
            if len(limpos) >= 3:
                lista = limpos
        dados[chave] = lista
    return usados


def _tabela_excluidos(cn):
    cn.execute("""CREATE TABLE IF NOT EXISTS esforcos_excluidos (
        activity_id TEXT PRIMARY KEY, modalidade TEXT, data TEXT,
        motivo TEXT, criado TEXT)""")


def excluidos(modalidade=None):
    """ids das sessoes cujos esforcos nao contam para o CP."""
    try:
        import drive_db_perfil as ddp
        cn = ddp.get_conn()
        _tabela_excluidos(cn)
        q = "SELECT activity_id FROM esforcos_excluidos"
        rows = (cn.execute(q + " WHERE modalidade = ?", (modalidade,)) if modalidade
                else cn.execute(q)).fetchall()
        cn.close()
        return {str(r[0]) for r in rows}
    except Exception:
        return set()


def marcar_excluido(activity_id, modalidade, data, excluir=True, motivo=None):
    """Tira (ou volta a por) os esforcos de uma sessao no CP. As sessoes
    gravadas a partir dessa data com o CP calculado voltam a ser gravadas."""
    import drive_db_perfil as ddp
    import historico_treino as _ht
    d = str(data or '')[:10]
    cn = ddp.get_conn()
    _tabela_excluidos(cn)
    _ht.criar_tabelas(cn)
    if excluir:
        cn.execute("INSERT OR REPLACE INTO esforcos_excluidos VALUES (?,?,?,?,?)",
                   (str(activity_id), modalidade, d, motivo,
                    datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    else:
        cn.execute("DELETE FROM esforcos_excluidos WHERE activity_id = ?",
                   (str(activity_id),))
    # o CP destas sessoes vinha (ou podia vir) deste esforco: recalcula-se
    n = cn.execute(
        "UPDATE wprime_sessao SET versao = 0, "
        "cp_origem = COALESCE(cp_origem, '') || ' (provisório: esforço de ' || ? || ' mudou)' "
        "WHERE modalidade = ? AND data >= ? AND COALESCE(estado, 'ok') = 'ok' "
        "AND COALESCE(cp_origem, '') NOT LIKE 'instantaneo%'",
        (d, modalidade, d)).rowcount
    cn.commit()
    cn.close()
    limpar_cache_cp_data()
    ddp.upload_em_fundo()
    _acordar_wprime()
    return n


def _acordar_wprime():
    """O W' das sessoes marcadas para refazer comeca ja', nao na volta
    seguinte do fio (30 min)."""
    try:
        import wprime_auto
        wprime_auto.acordar()
    except Exception:
        pass


def _refazer_sessoes(conn, modalidade, desde):
    """O CP desta modalidade mudou a partir de `desde`: o W' das sessoes
    dessa data em diante volta a ser calculado (em segundo plano)."""
    try:
        sys.path.insert(0, _UTILS)
        import historico_treino as _ht
        return _ht.invalidar_cp(conn, modalidade, desde)
    except Exception:
        return 0


def _season_da_data(modalidade, d):
    """Season a que a data pertence (sem ela, o instantaneo nao se apaga
    pelo historico, que identifica cada um por modalidade, season e data)."""
    try:
        from config import season_de
        _r, _l, marcos = _registos(modalidade, ate=d)
        return season_de(d, marcos) if marcos is not None else None
    except Exception:
        return None


def gravar_cp_da_data(modalidade, data, nota=None):
    """Grava na tab CP-Model o CP desta data (so' com os esforcos ate' ela)."""
    import drive_db_perfil as ddp
    d = str(data or '')[:10]
    limpar_cache_cp_data()
    r = cp_na_data(modalidade, d)
    if r.get('status') != 'ok' or r.get('origem') == 'instantaneo gravado' \
            and r.get('data_referencia', '')[:10] == d:
        return r
    cn = ddp.get_conn()
    cn.execute(
        """INSERT OR REPLACE INTO cp_resultados
           (data_referencia, data_gravacao, modalidade, season, modelo_escolhido,
            cp_w, wp_j, see_pct, n_pts, origem, nota)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (d, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), modalidade,
         r.get('season') or _season_da_data(modalidade, d), r.get('modelo'),
         r.get('cp_w'), r.get('wp_j'),
         r.get('see_pct'), r.get('n_pts'), 'novo melhor numa sessão', nota))
    _refazer_sessoes(cn, modalidade, d)
    cn.commit()
    cn.close()
    limpar_cache_cp_data()
    ddp.upload_em_fundo()
    _acordar_wprime()
    return dict(r, gravado=True)


# duracoes em que um esforco acima do modelo mostra que o CP/W' mudou
DURACOES_MELHORIA = (180, 300, 720, 1200)


def _potencia_em(secs, watts, t):
    try:
        secs = json.loads(secs) if isinstance(secs, str) else secs
        watts = json.loads(watts) if isinstance(watts, str) else watts
        for x, w in zip(secs or [], watts or []):
            if int(x) == int(t):
                return float(w) if w else None
    except Exception:
        pass
    return None


def _batido(cp, wp, registos, depois_de, margem=0.02):
    """True se alguma curva depois de `depois_de` passa CP + W'/t em mais de
    2% numa das duracoes de 3, 5, 12 ou 20 min."""
    if not cp or not wp:
        return False
    for reg in registos or []:
        if not reg.get('date') or reg['date'] <= depois_de:
            continue
        for t in DURACOES_MELHORIA:
            w = _potencia_em(reg.get('secs'), reg.get('watts'), t)
            if w and w > (cp + wp / t) * (1 + margem):
                return True
    return False


def melhores_da_sessao(modalidade, data, curva_secs, curva_watts, cp, wp):
    """Onde a sessao passou o que o modelo da vespera previa (3/5/12/20 min).
    Devolve [{t, watts, previsto}]."""
    out = []
    if not cp or not wp:
        return out
    for t in DURACOES_MELHORIA:
        w = _potencia_em(curva_secs, curva_watts, t)
        prev = cp + wp / t
        if w and w > prev * 1.02:
            out.append({'t': t, 'watts': round(w), 'previsto': round(prev)})
    return out


def margem_da_sessao(modalidade, data, curva_secs, curva_watts):
    """Esforcos desta sessao que ficam a menos de MARGEM_SEASON (5%) do valor
    que o CP ainda usa de uma season anterior: sao os que fazem a season
    nova passar a valer (regra 'margem'). So' as duracoes do cartao.
    -> [{t, watts, ref, ref_season, pct, season}]"""
    out = []
    try:
        from datetime import date as _d, timedelta as _td
        sys.path.insert(0, _UTILS)
        import perfil_metabolico as pmet
        import cp_model as cpm
        from config import season_de
        ontem = (_d.fromisoformat(str(data)[:10]) - _td(days=1)).isoformat()
        registos, _l, marcos = _registos(modalidade, ate=ontem)
        if not registos:
            return out
        sea = season_de(str(data)[:10], marcos)
        classicas = sorted(cpm.DURACOES_CLASSICAS.get(modalidade, [180, 300, 720]))
        ext = pmet.melhores_mmp(registos, modalidade, season_activa=sea, modo='margem',
                                duracoes=sorted(set(DURACOES_MELHORIA) | set(classicas)),
                                chave=classicas)
        mg = pmet.MARGEM_SEASON
        for t in DURACOES_MELHORIA:
            ref, ref_sea = (ext.get('mmp') or {}).get(t), (ext.get('seasons') or {}).get(t)
            w = _potencia_em(curva_secs, curva_watts, t)
            if not (w and ref and ref_sea) or ref_sea == sea:
                continue
            if ref * (1 - mg) <= w <= ref * 1.02:
                out.append({'t': t, 'watts': round(w), 'ref': round(ref),
                            'ref_season': ref_sea, 'season': sea,
                            'pct': round((w / ref - 1) * 100, 1)})
    except Exception:
        return []
    return out


def cp_na_data(modalidade, data=None):
    """O CP e o W' que valiam nesta data, pela mesma regra de /api/cp/actual.

    1. o ultimo instantaneo gravado na tab CP-Model ate' essa data;
    2. senao, o modelo de menor SEE% com as power_curves ate' essa data, na
       season dessa data (com recuo para a anterior).
    Para a data de hoje da' o mesmo que /api/cp/actual. Para uma sessao
    antiga nao usa esforcos que ainda nao tinham acontecido.
    """
    d = str(data or datetime.now().strftime('%Y-%m-%d'))[:10]
    chave = (modalidade, d)
    if chave in _CACHE_CP_DATA:
        return _CACHE_CP_DATA[chave]
    out = {'status': 'sem_dados', 'modalidade': modalidade, 'data': d}
    try:
        try:
            import drive_db_perfil as ddp
            conn = ddp.get_conn()
            r = conn.execute(
                """SELECT data_referencia, season, modelo_escolhido, cp_w, wp_j,
                          see_pct, n_pts
                     FROM cp_resultados
                    WHERE modalidade = ? AND cp_w IS NOT NULL
                      AND substr(data_referencia, 1, 10) <= ?
                    ORDER BY data_referencia DESC, data_gravacao DESC LIMIT 1""",
                (modalidade, d)).fetchone()
            conn.close()
        except Exception:
            r = None
        registos, _l, marcos = None, None, None
        if r:
            # um instantaneo antigo deixa de valer se depois dele (e ate' esta
            # data) houve esforcos acima do que ele previa: o atleta melhorou
            registos, _l, marcos = _registos(modalidade, ate=d)
            if _batido(r[3], r[4], registos, str(r[0])[:10]):
                r = None
        if r:
            out = {'status': 'ok', 'origem': 'instantaneo gravado',
                   'modalidade': modalidade, 'data': d,
                   'data_referencia': r[0], 'season': r[1], 'modelo': r[2],
                   'cp_w': r[3], 'wp_j': r[4], 'see_pct': r[5], 'n_pts': r[6]}
        else:
            sys.path.insert(0, _UTILS)
            import cp_model as cpm
            from config import season_de
            if registos is None:
                registos, _l, marcos = _registos(modalidade, ate=d)
            if registos:
                season = season_de(d, marcos)
                dados = cpm.pontos_de_curvas(registos, modalidade,
                                             season_activa=season, modo='margem')
                melhor = (cpm.calcular_cp_completo(dados, modalidade)
                          .get('melhor') or {})
                if melhor.get('cp'):
                    out = {'status': 'ok', 'origem': 'calculado à data (menor SEE%)',
                           'modalidade': modalidade, 'data': d, 'season': season,
                           'modelo': melhor.get('nome'), 'cp_w': melhor.get('cp'),
                           'wp_j': melhor.get('wp'), 'see_pct': melhor.get('see_pct'),
                           'n_pts': melhor.get('n_pts')}
    except Exception as e:
        out = {'status': 'erro', 'modalidade': modalidade, 'data': d,
               'mensagem': f'{type(e).__name__}: {e}'}
    if len(_CACHE_CP_DATA) > 2000:
        _CACHE_CP_DATA.clear()
    _CACHE_CP_DATA[chave] = out
    return out


def limpar_cache_cp_data():
    _CACHE_CP_DATA.clear()


# ── curva de potencia completa ────────────────────────────────────────────

def _curva_completa(registos, seasons=None, modalidade=None, teto=None,
                    ignorados=()):
    """Melhor potencia de cada duracao guardada nas curvas das seasons
    dadas, ou em todas (janela movel ou ano), com a data da sessao onde
    apareceu. Usa as duracoes que as curvas trazem (1, 5, 10, 15, 20, 30,
    45 s, 1, 1.5, 2, 3, 4, 5 min...).

    Uma sessao com um valor acima do teto da modalidade (potencia de 1 s)
    fica de fora da curva: e' pico do sensor. Volta em 'acima' (menos as
    que o atleta ja' marcou como pico), para ele decidir se o teto sobe.

    As seasons sao as de onde vem o conjunto de MMP do ajuste (o modo
    'margem' vai buscar duracoes a seasons anteriores): so' com a season
    actual, a linha ficava abaixo dos proprios pontos do ajuste.
    -> (curva [{t, w, data}], acima [{activity_id, data, t, w}])"""
    if isinstance(seasons, str):
        seasons = {seasons}
    sys.path.insert(0, _UTILS)
    import perfil_metabolico as pm
    melhor, acima = {}, {}
    for r in registos or []:
        if seasons and r.get('season') not in seasons:
            continue
        data, _s, indice = pm._indice_curva(r)
        if not indice:
            continue
        pico = max((w for d, w in indice.items() if w and 0 < d <= 7200),
                   default=0)
        if teto and pico > teto:
            # um pico acima do teto denuncia a sessao inteira (no Run de
            # 2026-05-17 o de 1 min tambem era falso): fica de fora
            aid = r.get('activity_id')
            if aid not in ignorados:
                d_pico = min(d for d, w in indice.items() if w == pico)
                acima[aid] = {'activity_id': aid, 'data': data, 't': d_pico,
                              'w': round(float(pico))}
            continue
        for d, w in indice.items():
            if w and 0 < d <= 7200 and w > melhor.get(d, (0, None))[0]:
                melhor[d] = (float(w), data)
    # uma curva de melhores potencias nunca sobe com a duracao: um ponto
    # abaixo de um mais longo herda o valor e a data desse
    out = []
    for d in sorted(melhor, reverse=True):
        w, data = melhor[d]
        if out and out[-1]['w'] > w:
            w, data = out[-1]['w'], out[-1]['data']
        out.append({'t': d, 'w': round(w), 'data': data})
    return out[::-1], sorted(acima.values(), key=lambda x: -x['w'])


# ── CP de cada season ─────────────────────────────────────────────────────

def _fins_de_season(modalidade):
    """[(season, inicio, fim)] das seasons com curvas desta modalidade, da
    mais antiga para a actual. fim = vespera do inicio da seguinte; a
    actual acaba hoje."""
    from datetime import date as _d, timedelta as _td
    registos, _l, marcos = _registos(modalidade)
    hoje = datetime.now().strftime('%Y-%m-%d')
    primeiro = {}
    for r in registos or []:
        if r.get('date') and r.get('season'):
            sea = r['season']
            primeiro[sea] = min(primeiro.get(sea, r['date']), r['date'])
    if not primeiro:
        return []
    # inicio de cada season: o marco da Intervals.icu, senao a 1.a curva
    inicio = {nome: d for d, nome in (marcos or [])}
    ordem = sorted(primeiro, key=lambda sea: inicio.get(sea, primeiro[sea]))
    out = []
    for i, sea in enumerate(ordem):
        ini = inicio.get(sea, primeiro[sea])
        if i + 1 < len(ordem):
            prox = inicio.get(ordem[i + 1], primeiro[ordem[i + 1]])
            fim = (_d.fromisoformat(prox) - _td(days=1)).isoformat()
        else:
            fim = hoje
        out.append((sea, ini, min(fim, hoje)))
    return out


def cp_das_seasons(modalidade):
    """CP de cada season com os esforcos ate' ao seu ultimo dia, pela regra
    da pagina (margem, duracoes da modalidade, Pmax da Intervals.icu), e o
    estado face ao que ja' esta' gravado."""
    sys.path.insert(0, _UTILS)
    import cp_model as cpm
    import drive_db_perfil as ddp
    gravados = {}
    try:
        cn = ddp.get_conn()
        for sea, dref, cp_w, wp_j in cn.execute(
                "SELECT season, substr(data_referencia, 1, 10), cp_w, wp_j "
                "FROM cp_resultados WHERE modalidade = ?", (modalidade,)):
            gravados[(sea, dref)] = (cp_w, wp_j)
        cn.close()
    except Exception:
        pass
    linhas = []
    for l in _seasons_calculadas(cpm, modalidade):
        linha = dict(l)
        if linha.get('estado') == 'sem_dados':
            linhas.append(linha)
            continue
        sea, fim = linha['season'], linha['data_referencia']
        m = {'cp': linha['cp_w'], 'wp': linha['wp_j']}
        g = gravados.get((sea, fim))
        linha['estado'] = ('novo' if not g else
                           'gravado' if abs((g[0] or 0) - m['cp']) < 0.5
                           and abs((g[1] or 0) - m['wp']) < 50 else 'diferente')
        if g and linha['estado'] == 'diferente':
            linha['gravado_cp_w'], linha['gravado_wp_j'] = g
        linhas.append(linha)
    return linhas


def _seasons_calculadas(cpm, modalidade):
    """O ajuste de cada season (a parte lenta, ~4 s). Fica em cache ate'
    limpar_cache_cp_data(): curvas novas, teto, sessoes excluidas ou pontos
    juntados. O estado face ao gravado calcula-se sempre de novo."""
    chave = ('seasons', modalidade)
    if chave in _CACHE_CP_DATA:
        return _CACHE_CP_DATA[chave]
    lo, hi = cpm.WPRIME_PLAUSIVEL
    linhas = []
    for sea, ini, fim in _fins_de_season(modalidade):
        linha = {'season': sea, 'inicio': ini, 'data_referencia': fim}
        regs, _l, _m = _registos(modalidade, ate=fim)
        res = {}
        if regs:
            dados = _dados_cp(cpm, modalidade, regs, sea, {'modo': 'margem'})
            res = cpm.calcular_cp_completo(dados, modalidade)
        m = res.get('melhor') or {}
        if not m.get('cp') or not m.get('wp') or not (lo <= m['wp'] <= hi):
            linha.update(estado='sem_dados', motivo=res.get('motivo') or
                         'nenhum modelo com W′ plausível')
            linhas.append(linha)
            continue
        linha.update(modelo=m.get('nome'), cp_w=m['cp'], wp_j=m['wp'],
                     see_pct=m.get('see_pct'), n_pts=m.get('n_pts'),
                     k_params=m.get('k_params'),
                     _gravar=(fim, modalidade, sea, m, res))
        linhas.append(linha)
    _CACHE_CP_DATA[chave] = linhas
    return linhas


def gravar_seasons(modalidade, seasons=None):
    """Grava numa so' escrita as seasons novas ou diferentes (todas, ou so'
    as pedidas). O W' das sessoes so' se refaz onde o CP gravado difere do
    que essas sessoes ja' usavam (cp_na_data antes de gravar)."""
    import drive_db_perfil as ddp
    linhas = cp_das_seasons(modalidade)
    a_gravar = [l for l in linhas if l['estado'] in ('novo', 'diferente')
                and (not seasons or l['season'] in seasons)]
    # o CP que as sessoes usavam em cada data, antes de gravar
    limpar_cache_cp_data()
    mudou_desde = None
    for l in a_gravar:
        antes = cp_na_data(modalidade, l['data_referencia'])
        if (abs((antes.get('cp_w') or 0) - l['cp_w']) >= 0.5
                or abs((antes.get('wp_j') or 0) - l['wp_j']) >= 50):
            mudou_desde = min(mudou_desde or l['data_referencia'], l['data_referencia'])
    agora = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    sessoes = 0
    if a_gravar:
        cn = ddp.get_conn()
        for l in a_gravar:
            fim, mod, sea, m, res = l['_gravar']
            cn.execute(
                """INSERT OR REPLACE INTO cp_resultados
                   (data_referencia, data_gravacao, modalidade, season,
                    modelo_escolhido, cp_w, wp_j, see_pct, n_pts, k_params,
                    pmax_w, mmp60_validacao_w, mmp_pts_json, modelos_json,
                    veloclinic_json, origem, nota)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (fim, agora, mod, sea, m.get('nome'), m['cp'], m['wp'],
                 m.get('see_pct'), m.get('n_pts'), m.get('k_params'),
                 res.get('pmax'), res.get('mmp60_val'),
                 json.dumps(res.get('mmp_pts_full') or []),
                 json.dumps(res.get('modelos') or {}),
                 json.dumps(res.get('veloclinic') or {}),
                 'power_curves / Intervals.icu', 'CP da season'))
        if mudou_desde:
            sessoes = _refazer_sessoes(cn, modalidade, mudou_desde)
        cn.commit()
        cn.close()
        limpar_cache_cp_data()
        ddp.upload_em_fundo()
        if mudou_desde:
            _acordar_wprime()
    for l in linhas:
        l.pop('_gravar', None)
        if l in a_gravar:
            l['estado'] = 'gravado'
    return {'status': 'ok', 'modalidade': modalidade, 'gravadas': len(a_gravar),
            'sessoes_a_refazer': sessoes, 'refazer_desde': mudou_desde,
            'seasons': linhas}


def registar(app):

    # ── CP ────────────────────────────────────────────────────────────────

    @app.route('/api/cp/periodos/<modalidade>')
    def api_cp_periodos(modalidade):
        """Periodos disponiveis: seasons e anos civis com dados."""
        try:
            from config import season_de
            try:
                from api_client import seasons_do_atleta
                marcos = seasons_do_atleta() or []
            except Exception:
                marcos = []
            registos, _l, _m = _registos(modalidade)
            seasons, anos = {}, {}
            for r in registos:
                d = r.get('date')
                if not d:
                    continue
                seasons[r.get('season')] = seasons.get(r.get('season'), 0) + 1
                anos[d[:4]] = anos.get(d[:4], 0) + 1
            hoje = datetime.now().strftime('%Y-%m-%d')
            activa = season_de(hoje, marcos)
            ordenadas = sorted(seasons, key=lambda s2: max(
                (r['date'] for r in registos if r.get('season') == s2),
                default=''), reverse=True)
            return jsonify({
                'status': 'ok', 'modalidade': modalidade,
                'season_activa': activa,
                'seasons': [{'valor': f'season:{s2}', 'rotulo': s2,
                             'n': seasons[s2],
                             'actual': s2 == activa} for s2 in ordenadas],
                'anos': [{'valor': f'ano:{a}', 'rotulo': a, 'n': anos[a]}
                         for a in sorted(anos, reverse=True)]})
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': str(e),
                            'trace': traceback.format_exc()}), 500

    @app.route('/api/cp/modelos/<modalidade>')
    def api_cp_modelos(modalidade):
        """Todos os modelos de CP para a modalidade, com SEE% e W'.

        ?season=  (default: activa)   ?min_pts=3   ?limiar_max=0.85
        ?usar_pmax=0        nao ancorar os modelos de 3 parametros no Pmax
        ?duplicados=manter  nao excluir duracoes com potencia igual
        ?janela=365         janela movel em dias, em vez da season
        ?modo=coerente|season|recuo   como escolher o conjunto de MMP
        ?duracoes=60,180,300,720,1200
        ?mmp_180=306        substituir o valor de uma duracao
        """
        try:
            sys.path.insert(0, _UTILS)
            import cp_model as cpm
            from config import season_de

            if not _variantes(modalidade):
                return jsonify({'status': 'erro',
                                'mensagem': f'modalidade desconhecida: {modalidade}'}), 400
            janela = request.args.get('janela', type=int)
            ano = request.args.get('ano')
            registos, _linhas, marcos = _registos(modalidade, janela)
            if ano:
                registos = [r for r in registos
                            if (r.get('date') or '')[:4] == str(ano)]
            if not registos:
                return jsonify({'status': 'sem_dados',
                                'mensagem': f'sem power_curves para {modalidade}'}), 200

            hoje = datetime.now().strftime('%Y-%m-%d')
            # com janela movel nao se filtra por season: o filtro e a janela
            season = (None if (janela or ano) else
                      (request.args.get('season') or season_de(hoje, marcos)))
            min_pts = request.args.get('min_pts', type=int) or 3
            op = request.args.to_dict()
            op['limiar_max'] = request.args.get('limiar_max', type=float)
            op['janela'] = janela
            dados = _dados_cp(cpm, modalidade, registos, season, op)

            res = cpm.calcular_cp_completo(
                dados, modalidade, min_pts=min_pts,
                usar_pmax=(request.args.get('usar_pmax') != '0'))
            res['status'] = 'ok'
            res['season'] = season
            res['janela_dias'] = janela
            res['ambito'] = (f'ano civil {ano}' if ano else
                             f'ultimos {janela} dias' if janela
                             else f'season {season}')
            res['todas_as_duracoes'] = dados.get('todas_as_duracoes')
            res['duracoes_classicas'] = dados.get('duracoes_classicas')
            res['duracoes_disponiveis'] = dados.get('duracoes_disponiveis')
            res['overrides_aplicados'] = dados.get('overrides_aplicados') or {}
            res['n_registos'] = len(registos)
            res['pmax_origem'] = dados.get('pmax_origem')
            res['pmax_1s'] = dados.get('pmax_1s')
            res['sensibilidade'] = cpm.sensibilidade_duracoes(dados, modalidade)
            res['seasons_disponiveis'] = dados.get('seasons_disponiveis')
            res['datas_dos_mmp'] = dados.get('datas')
            res['seasons_dos_mmp'] = dados.get('seasons')
            res['recuou_de_season'] = dados.get('recuou')
            res['tem_calculadora_c2'] = False
            _teto, _gravado, _ign = teto_pmax(modalidade)
            res['curva_mmp'], _acima = _curva_completa(
                registos, ({season} | set((dados.get('seasons') or {}).values())
                           if season else None), modalidade, _teto, _ign)
            res['teto_pmax'] = {'teto_w': _teto, 'gravado': _gravado,
                                'acima': _acima[:5]}
            try:
                res['proximo_teste'] = cpm.sugerir_testes(
                    res, res['curva_mmp'], res['datas_dos_mmp'], res['seasons_dos_mmp'],
                    season, hoje, res.get('duracoes_disponiveis'))
            except Exception as _e:
                res['proximo_teste'] = {'suficiente': False, 'erro': f'{type(_e).__name__}: {_e}'}
            _fora = excluidos(modalidade)
            _no = {(p['activity_id'], p['t']) for p in dados.get('pontos_no_ajuste') or []}
            res['pontos_atividade'] = [
                dict(p, excluido=p['activity_id'] in _fora,
                     no_ajuste=(p['activity_id'], p['t']) in _no)
                for p in dados.get('pontos_atividade') or []]

            # pace, so' na corrida: o pace REAL de cada ponto na sessao de
            # onde veio (run_curvas); sem ele, o equivalente em plano com o
            # custo habitual e o peso. O CP de cada modelo leva o equivalente.
            if modalidade == 'Run':
                try:
                    import run_curvas as _rc
                    import pace_run as _pr
                    pts = res.get('mmp_pts_full') or res.get('mmp_pts') or []
                    paces, eq = _rc.paces_dos_pontos(pts, res.get('datas_dos_mmp'))
                    res['pace_dos_mmp'] = paces
                    res['relacao_pace_watts'] = _rc.relacao_pace() or {
                        'suficiente': False, 'nota': 'ainda sem corridas com potência e pace calculados'}
                    if eq.get('custo_habitual') and eq.get('peso'):
                        def _eq(w):
                            return _pr.pace_txt(w / (eq['peso'] * eq['custo_habitual'])) + '/km'
                        for nome, mo in (res.get('modelos') or {}).items():
                            if mo.get('cp'):
                                mo['pace'] = _eq(mo['cp'])
                        if res.get('melhor', {}).get('cp'):
                            res['melhor']['pace'] = _eq(res['melhor']['cp'])
                except Exception as _e:
                    res['pace_erro'] = f'{type(_e).__name__}: {_e}'

            # curvas para desenhar
            # os de 2 parametros so' a partir de 2 min (abaixo nao valem);
            # os de 3, com Pmax, desde 1 s; todos ate' 2 h
            res['curvas'] = {
                nome: cpm.curva_do_modelo(
                    m['cp'], m['wp'], t_min=(1 if m.get('pmax') else 120),
                    t_max=7200, nome=nome, pmax=m.get('pmax'))
                for nome, m in (res.get('modelos') or {}).items()
                if m.get('cp') and m.get('wp')}
            res['nota_see'] = ('O SEE% mede a distância da curva aos pontos, '
                               'não se o CP está certo.')
            return jsonify(res)
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': str(e),
                            'trace': traceback.format_exc()}), 500

    @app.route('/api/cp/pontos_atividade/<modalidade>', methods=['POST'])
    def api_cp_pontos_atividade(modalidade):
        """{acao: 'juntar'|'tirar'|'uso', activity_id, t, w, data, uso}."""
        j = request.get_json(silent=True) or {}
        acao, aid = j.get('acao'), j.get('activity_id')
        try:
            t = int(j.get('t'))
        except (TypeError, ValueError):
            t = 0
        if (acao not in ('juntar', 'tirar', 'uso') or not aid or not (60 <= t <= 3600)
                or (acao == 'juntar' and not (j.get('w') and float(j['w']) > 0 and j.get('data')))
                or (acao == 'uso' and j.get('uso') not in ('validacao', 'ajuste'))):
            return jsonify({'status': 'erro', 'mensagem': 'pedido incompleto'}), 400
        gravar_ponto(modalidade, acao, aid, t, j.get('w'), j.get('data'), j.get('uso'))
        return jsonify({'status': 'ok',
                        'pontos': pontos_atividade(modalidade, aid)})

    @app.route('/api/cp/teto_pmax/<modalidade>', methods=['POST'])
    def api_cp_teto_pmax(modalidade):
        """Decisao do atleta sobre uma sessao acima do teto de 1 s:
        {acao: 'actualizar'|'ignorar', activity_id, w, data}."""
        j = request.get_json(silent=True) or {}
        acao = j.get('acao')
        if acao not in ('actualizar', 'ignorar') or not j.get('activity_id'):
            return jsonify({'status': 'erro', 'mensagem': 'pedido incompleto'}), 400
        if acao == 'actualizar' and not (j.get('w') and float(j['w']) > 0):
            return jsonify({'status': 'erro', 'mensagem': 'falta o valor'}), 400
        gravar_teto(modalidade, acao, j['activity_id'], j.get('w'), j.get('data'))
        return jsonify({'status': 'ok', 'teto_w': teto_pmax(modalidade)[0]})

    @app.route('/api/cp/concordancia/<modalidade>')
    def api_cp_concordancia(modalidade):
        """So' leitura: o que o perfil metabolico e o Moxy dizem, para a
        pagina comparar com o CP que tem carregado."""
        try:
            if not _variantes(modalidade):
                return jsonify({'status': 'erro',
                                'mensagem': f'modalidade desconhecida: {modalidade}'}), 400
            from app import perfil_metabolico_dados, CP_MENOS_MLSS_W
            p, _st = perfil_metabolico_dados(modalidade, {})
            if not isinstance(p, dict) or p.get('status') != 'ok':
                return jsonify({'status': 'sem_dados',
                                'mensagem': (p or {}).get('mensagem') if isinstance(p, dict) else None})
            mad = p.get('mader') or {}
            lim = p.get('limiares') or {}
            anc = p.get('ancoras') or {}
            opt = anc.get('optico') or {}
            return jsonify({
                'status': 'ok', 'modalidade': modalidade,
                'cp_menos_mlss_w': CP_MENOS_MLSS_W,
                'limites_concordancia_w': [-19, 44],
                'mader': {'mlss_w': mad.get('mlss_at_w'), 'fatmax_w': mad.get('fatmax_w'),
                          'lt1_w': lim.get('lt1_w'), 'lt2_w': lim.get('lt2_w')},
                'moxy': {'bp1_w': opt.get('lt1_w'), 'bp2_w': opt.get('lt2_w'),
                         'data': opt.get('data')},
                'mlss': {'w': anc.get('mlss_w_usado'), 'fonte': anc.get('mlss_fonte')},
                'fatmax': {'w': anc.get('fatmax_w_usado'), 'fonte': anc.get('fatmax_fonte')},
                'vo2max': {'hawley': p.get('vo2max'), 'sitko': p.get('vo2max_sitko')},
                'peso': (p.get('entradas') or {}).get('peso'),
                'pmax_w': p.get('pmax_w'),
                'indices_curva': p.get('indices_curva'),
                'alertas_mader': p.get('alertas_mader') or []})
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': f'{type(e).__name__}: {e}'}), 500

    @app.route('/api/cp/seasons/<modalidade>')
    def api_cp_seasons(modalidade):
        """CP de cada season (so' leitura) e o estado face ao gravado."""
        try:
            if not _variantes(modalidade):
                return jsonify({'status': 'erro',
                                'mensagem': f'modalidade desconhecida: {modalidade}'}), 400
            linhas = cp_das_seasons(modalidade)
            for l in linhas:
                l.pop('_gravar', None)
            return jsonify({'status': 'ok', 'modalidade': modalidade,
                            'seasons': linhas})
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': f'{type(e).__name__}: {e}'}), 500

    @app.route('/api/cp/seasons/<modalidade>/gravar', methods=['POST'])
    def api_cp_seasons_gravar(modalidade):
        """Grava o CP das seasons novas ou diferentes. Corpo: {seasons: [...]}
        (opcional; sem ele, todas)."""
        try:
            if not _variantes(modalidade):
                return jsonify({'status': 'erro',
                                'mensagem': f'modalidade desconhecida: {modalidade}'}), 400
            corpo = request.get_json(silent=True) or {}
            return jsonify(gravar_seasons(modalidade, corpo.get('seasons')))
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': f'{type(e).__name__}: {e}'}), 500

    @app.route('/api/cp/c2')
    def api_cp_c2():
        """PARQUEADA. As percentagens do 2 km sao de uma tabela de
        equivalencias do ergometro, nao deste atleta, e nao entram em
        calculo nenhum do CP. O Row e o Ski usam os MMP como o Bike."""
        return jsonify({
            'status': 'parqueada',
            'mensagem': ('a calculadora Concept2 esta desligada: as '
                         'percentagens do 2 km nao sao dados deste atleta e '
                         'nao devem alimentar o modelo de CP')}), 200

    # ── historico ─────────────────────────────────────────────────────────

    @app.route('/api/perfil/guardar', methods=['POST'])
    def api_perfil_guardar():
        """Grava um instantaneo de CP e/ou perfil metabolico.

        Corpo JSON:
          modalidade        obrigatorio
          season            default: activa
          data_referencia   default: hoje -- a data A QUE o instantaneo diz
                            respeito, escolhida por quem grava
          modelo_cp         nome do modelo de CP a fixar (opcional)
          opcoes            os parametros de /api/cp/modelos que a pagina usou
                            (modo, classicas, duracoes, mmp_<t>, usar_pmax,
                            janela, ano): grava-se o CP que se esta a ver
          guardar           ['cp', 'perfil', 'limiares'] (default: todos)
          nota              texto livre
        """
        try:
            sys.path.insert(0, _UTILS)
            import cp_model as cpm
            import perfil_metabolico as pmet
            import drive_db_perfil as ddp
            from config import season_de

            corpo = request.get_json(silent=True) or {}
            modalidade = corpo.get('modalidade')
            if not modalidade or not _variantes(modalidade):
                return jsonify({'status': 'erro',
                                'mensagem': 'modalidade em falta ou desconhecida'}), 400

            op = dict(corpo.get('opcoes') or {})
            janela = int(op['janela']) if str(op.get('janela') or '').isdigit() else None
            op['janela'] = janela
            ano = op.get('ano')
            hoje = datetime.now().strftime('%Y-%m-%d')
            data_ref = (corpo.get('data_referencia') or hoje)[:10]
            agora = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            quais = corpo.get('guardar') or ['cp', 'perfil', 'limiares']
            # numa data passada, so' os esforcos ate' ela
            registos, _l, marcos = _registos(modalidade, janela,
                                             ate=data_ref if data_ref < hoje else None)
            if ano:
                registos = [r for r in registos or []
                            if (r.get('date') or '')[:4] == str(ano)]
            if janela or ano:
                season = None      # o filtro e' a janela ou o ano, como na pagina
            elif data_ref < hoje and not corpo.get('season'):
                season = season_de(data_ref, marcos)
            else:
                season = corpo.get('season') or season_de(hoje, marcos)
            # a season identifica o instantaneo (UNIQUE modalidade, season, data)
            season_gravada = season or season_de(data_ref, marcos)

            escrito = {}
            cp_w = wp_j = None
            linha_cp = None
            if 'cp' in quais:
                if not registos:
                    return jsonify({'status': 'erro', 'mensagem':
                                    'sem curvas de potência nesse período'}), 400
                dados = _dados_cp(cpm, modalidade, registos, season, op)
                res = cpm.calcular_cp_completo(
                    dados, modalidade, usar_pmax=(str(op.get('usar_pmax')) != '0'))
                escolhido = corpo.get('modelo_cp') or (
                    (res.get('melhor') or {}).get('nome'))
                m = (res.get('modelos') or {}).get(escolhido) or {}
                cp_w, wp_j = m.get('cp'), m.get('wp')
                if not cp_w or not wp_j:
                    return jsonify({'status': 'erro', 'mensagem':
                                    f'o modelo {escolhido} não deu CP com estes dados'}), 400
                lo, hi = cpm.WPRIME_PLAUSIVEL
                if not (lo <= wp_j <= hi):
                    return jsonify({'status': 'erro', 'mensagem':
                                    f"W′ de {wp_j / 1000:.1f} kJ fora de "
                                    f"{lo / 1000:.0f}–{hi / 1000:.0f} kJ: escolhe outro modelo"}), 400
                linha_cp = (data_ref, agora, modalidade, season_gravada, escolhido,
                            cp_w, wp_j, m.get('see_pct'), m.get('n_pts'),
                            m.get('k_params'), res.get('pmax'), res.get('mmp60_val'),
                            json.dumps(res.get('mmp_pts_full') or []),
                            json.dumps(res.get('modelos') or {}),
                            json.dumps(res.get('veloclinic') or {}),
                            'power_curves / Intervals.icu', corpo.get('nota'))

            # tudo o que e' lento (Sheets, perfil, limiares) antes de abrir a
            # base: com uma escrita pendente, a base fica presa para o resto
            perfil = None
            if 'perfil' in quais or 'limiares' in quais:
                from app import perfil_metabolico_dados
                perfil, _cod = perfil_metabolico_dados(modalidade,
                                                       {'season': season})
            ext = None
            if 'limiares' in quais:
                from app import limiares_externos_dados
                ext = limiares_externos_dados(modalidade, {'season': season})

            conn = ddp.get_conn()
            if linha_cp:
                conn.execute(
                    """INSERT OR REPLACE INTO cp_resultados
                       (data_referencia, data_gravacao, modalidade, season,
                        modelo_escolhido, cp_w, wp_j, see_pct, n_pts,
                        k_params, pmax_w, mmp60_validacao_w, mmp_pts_json,
                        modelos_json, veloclinic_json, origem, nota)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", linha_cp)
                escrito['cp'] = {'modelo': linha_cp[4], 'cp_w': cp_w, 'wp_j': wp_j,
                                 'sessoes_a_refazer': _refazer_sessoes(conn, modalidade, data_ref)}
                limpar_cache_cp_data()

            if 'perfil' in quais and perfil and perfil.get('status') == 'ok':
                lim = perfil.get('limiares') or {}
                mad = perfil.get('mader') or {}
                ent = perfil.get('entradas') or {}
                # os valores ancorados (Moxy > consenso > CP - 12 W > Mader),
                # os mesmos das zonas; Mader so' na falta de todos
                anc = perfil.get('ancoras') or {}
                lt1 = anc.get('lt1_w_usado') or lim.get('lt1_w')
                lt2 = anc.get('lt2_w_usado') or lim.get('lt2_w')
                mlss = anc.get('mlss_w_usado') or mad.get('mlss_at_w')
                fatmax = anc.get('fatmax_w_usado') or mad.get('fatmax_w')
                avisos = ' | '.join(
                    v for k, v in perfil.items()
                    if k.startswith('aviso') and isinstance(v, str))
                conn.execute(
                    """INSERT OR REPLACE INTO perfil_snapshots
                       (data_referencia, data_gravacao, modalidade, season,
                        vo2max, vlamax, lt1_w, lt1_convencao_w, lt2_w,
                        mlss_w, fatmax_w, pvo2max_w, frac_utilizacao_pct,
                        cp_w, wp_j, peso_kg, bf_pct, mmp_json, zonas_json,
                        entradas_json, avisos, origem)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (data_ref, agora, modalidade, season_gravada,
                     perfil.get('vo2max'), perfil.get('vlamax'),
                     lt1, lim.get('lt1_convencao_w'),
                     lt2, mlss, fatmax, mad.get('pvo2max_w'),
                     mad.get('fractional_utilization_pct'),
                     cp_w, wp_j, ent.get('peso'), ent.get('bf_pct'),
                     json.dumps(perfil.get('mmp_usados') or {}),
                     json.dumps(perfil.get('zonas') or []),
                     json.dumps(ent), avisos or None,
                     'power_curves / Intervals.icu + peso dos Sheets'))
                escrito['perfil'] = {'lt1_w': lt1, 'mlss_w': mlss,
                                     'mlss_fonte': anc.get('mlss_fonte')}

            if 'limiares' in quais:
                n = 0
                for c in (ext or {}).get('campos', []):
                    q = c.get('quartis') or {}
                    conn.execute(
                        """INSERT OR REPLACE INTO limiares_snapshots
                           (data_referencia, data_gravacao, modalidade, season,
                            campo, grupo, unidade, n, p25, p50, p75, minimo,
                            maximo, watts_equivalente, hr_equivalente,
                            constante)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (data_ref, agora, modalidade, season_gravada, c.get('rotulo'),
                         c.get('grupo'), c.get('unidade'), q.get('n'),
                         q.get('p25'), q.get('p50'), q.get('p75'),
                         q.get('min'), q.get('max'),
                         c.get('watts_equivalente'), c.get('hr_equivalente'),
                         1 if c.get('constante') else 0))
                    n += 1
                escrito['limiares'] = {'campos': n}

            conn.commit()
            conn.close()
            # o Drive sobe em segundo plano: o checkpoint e o upload demoram
            # e nao devem prender o pedido nem a base
            ok, detalhe = True, ddp.upload_em_fundo()
            if linha_cp:
                _acordar_wprime()
            # IR: o P0 vem do CP gravado; actualiza-se so o que mudou (nunca falha a gravacao)
            try:
                import modelo_ir_servico as _mis
                ir_res = _mis.apos_cp_gravado({'escrito': escrito}, modalidade)
            except Exception as _e:
                ir_res = {'ok': False, 'erro': f'{type(_e).__name__}: {_e}'}
            return jsonify({'status': 'ok' if ok else 'gravado_sem_upload',
                            'data_referencia': data_ref,
                            'data_gravacao': agora,
                            'modalidade': modalidade, 'season': season_gravada,
                            'escrito': escrito, 'drive': detalhe,
                            'modelo_ir': ir_res})
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': str(e),
                            'trace': traceback.format_exc()}), 500

    @app.route('/api/cp/actual/<modalidade>')
    def api_cp_actual(modalidade):
        """O CP em vigor para esta modalidade.

        Prioridade ao ultimo instantaneo gravado: e' onde vive a ESCOLHA do
        modelo, feita na tab CP-Model. Sem instantaneo, calcula na hora e
        devolve o de menor SEE%, marcando que ainda nao foi confirmado --
        para nao dar a impressao de que um valor automatico foi validado.
        """
        try:
            sys.path.insert(0, _UTILS)
            import cp_model as cpm
            from config import season_de
            try:
                from api_client import seasons_do_atleta
                marcos = seasons_do_atleta() or []
            except Exception:
                marcos = []
            hoje = datetime.now().strftime('%Y-%m-%d')
            season = request.args.get('season') or season_de(hoje, marcos)
            superado = None

            try:
                import drive_db_perfil as ddp
                conn = ddp.get_conn()
                r = conn.execute(
                    """SELECT data_referencia, season, modelo_escolhido, cp_w,
                              wp_j, see_pct, n_pts, k_params
                         FROM cp_resultados
                        WHERE modalidade = ? AND cp_w IS NOT NULL
                        ORDER BY data_referencia DESC, data_gravacao DESC LIMIT 1""",
                    (modalidade,)).fetchone()
                conn.close()
                # superado por um esforco depois dele: deixa de valer, como
                # em cp_na_data (que o W' das sessoes usa)
                if r and _batido(r[3], r[4], _registos(modalidade)[0],
                                 str(r[0])[:10]):
                    superado = str(r[0])[:10]
                    r = None
                if r:
                    return jsonify({
                        'status': 'ok', 'origem': 'instantaneo gravado',
                        'confirmado': True, 'modalidade': modalidade,
                        'data_referencia': r[0], 'season': r[1],
                        'modelo': r[2], 'cp_w': r[3], 'wp_j': r[4],
                        'wp_kj': round(r[4] / 1000, 2) if r[4] else None,
                        'see_pct': r[5], 'n_pts': r[6], 'k_params': r[7]})
            except Exception as e:
                pass

            janela = request.args.get('janela', type=int)
            registos, _l, _m = _registos(modalidade, janela)
            if janela:
                season = None
            if not registos:
                return jsonify({'status': 'sem_dados',
                                'mensagem': f'sem power_curves para {modalidade}'}), 200
            dados = cpm.pontos_de_curvas(registos, modalidade,
                                         season_activa=season,
                                         modo=request.args.get('modo') or 'margem')
            _pm, _o = _pmax_icu(modalidade, janela)
            if _pm:
                dados['pmax'] = _pm
            res = cpm.calcular_cp_completo(dados, modalidade)
            melhor = res.get('melhor') or {}
            if not melhor.get('cp'):
                return jsonify({'status': 'sem_dados', 'modalidade': modalidade,
                                'mensagem': 'nenhum modelo convergiu'}), 200
            return jsonify({
                'status': 'ok', 'origem': 'calculado agora (menor SEE%)',
                'confirmado': False, 'modalidade': modalidade,
                'season': season, 'modelo': melhor.get('nome'),
                'cp_w': melhor.get('cp'), 'wp_j': melhor.get('wp'),
                'wp_kj': melhor.get('wp_kj'), 'see_pct': melhor.get('see_pct'),
                'n_pts': melhor.get('n_pts'), 'k_params': melhor.get('k_params'),
                'validacao': res.get('validacao'),
                'superado_em': superado,
                'nota': (f'o CP gravado em {superado} foi superado por um esforço depois dele'
                         if superado else 'sem CP gravado: menor SEE%, por confirmar na tab CP-Model')})
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': str(e),
                            'trace': traceback.format_exc()}), 500

    @app.route('/api/perfil/historico/<modalidade>')
    def api_perfil_historico(modalidade):
        """Serie temporal dos instantaneos.  ?de=2025-01-01&ate=2026-12-31"""
        try:
            import drive_db_perfil as ddp
            de = request.args.get('de') or '1900-01-01'
            ate = request.args.get('ate') or '2999-12-31'
            conn = ddp.get_conn()

            def _linhas(sql):
                cur = conn.execute(sql, (modalidade, de, ate))
                cols = [d[0] for d in cur.description]
                return [dict(zip(cols, r)) for r in cur.fetchall()]

            perfil = _linhas(
                """SELECT * FROM perfil_snapshots
                    WHERE modalidade = ? AND data_referencia BETWEEN ? AND ?
                    ORDER BY data_referencia""")
            cp = _linhas(
                """SELECT id, data_referencia, data_gravacao, season,
                          modelo_escolhido, cp_w, wp_j, see_pct, n_pts,
                          k_params, pmax_w, mmp60_validacao_w
                     FROM cp_resultados
                    WHERE modalidade = ? AND data_referencia BETWEEN ? AND ?
                    ORDER BY data_referencia""")
            lim = _linhas(
                """SELECT * FROM limiares_snapshots
                    WHERE modalidade = ? AND data_referencia BETWEEN ? AND ?
                    ORDER BY data_referencia, campo""")
            conn.close()

            # intervalos por campo ao longo do tempo
            por_campo = {}
            for r in lim:
                por_campo.setdefault(r['campo'], []).append(
                    {'data': r['data_referencia'], 'p25': r['p25'],
                     'p50': r['p50'], 'p75': r['p75'], 'n': r['n'],
                     'w': r['watts_equivalente']})

            return jsonify({'status': 'ok', 'modalidade': modalidade,
                            'de': de, 'ate': ate,
                            'perfil': perfil, 'cp': cp,
                            'limiares_por_campo': por_campo,
                            'n_instantaneos': len(perfil)})
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': str(e),
                            'trace': traceback.format_exc()}), 500

    @app.route('/api/perfil/apagar', methods=['POST'])
    def api_perfil_apagar():
        """Apaga um instantaneo. Corpo: modalidade, season, data_referencia."""
        try:
            import drive_db_perfil as ddp
            c = request.get_json(silent=True) or {}
            chave = (c.get('modalidade'), c.get('season'),
                     (c.get('data_referencia') or '')[:10])
            if not (chave[0] and chave[2]):
                return jsonify({'status': 'erro',
                                'mensagem': 'faltam modalidade ou data'}), 400
            conn = ddp.get_conn()
            apagadas = {}
            for t in ('cp_resultados', 'perfil_snapshots', 'limiares_snapshots'):
                if chave[1]:
                    cur = conn.execute(
                        f"""DELETE FROM {t} WHERE modalidade = ? AND season = ?
                             AND data_referencia = ?""", chave)
                else:
                    # sem season (gravados a partir de uma sessao, ou a
                    # tabela nao a tinha): a modalidade e a data identificam-nos
                    cur = conn.execute(
                        f"""DELETE FROM {t} WHERE modalidade = ?
                             AND data_referencia = ?""", (chave[0], chave[2]))
                apagadas[t] = cur.rowcount
            if apagadas.get('cp_resultados'):
                apagadas['sessoes_a_refazer'] = _refazer_sessoes(conn, chave[0], chave[2])
                limpar_cache_cp_data()
            conn.commit()
            conn.close()
            ok, detalhe = True, ddp.upload_em_fundo()
            if apagadas.get('cp_resultados'):
                _acordar_wprime()
            return jsonify({'status': 'ok' if ok else 'apagado_sem_upload',
                            'apagadas': apagadas, 'drive': detalhe})
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': str(e),
                            'trace': traceback.format_exc()}), 500

    @app.route('/api/perfil/diagnostico')
    def api_perfil_diagnostico():
        try:
            import drive_db_perfil as ddp
            return jsonify(ddp.diagnostico())
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': str(e),
                            'trace': traceback.format_exc()}), 500

    return app
