"""Persistencia — Postgres (Railway) com fallback SQLite.

A app funciona sem base de dados: se nao houver nenhuma, api_client vai
directo a API como antes. A BD e uma cache persistente, nao um requisito.

Tabelas
  activities  1 linha por sessao; colunas indexadas + JSON completo em 'raw'
  streams     1 linha por (actividade, stream); dados comprimidos com zlib
  sync_log    historico de sincronizacoes
"""

import os
import json
import zlib
import threading
from datetime import datetime, date

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
SQLITE_PATH = os.getenv("SQLITE_PATH", "/tmp/intervals.db").strip()

DRIVER = None      # 'postgres' | 'sqlite' | None
ENABLED = False
_conn = None
_lock = threading.RLock()  # a ligacao (Postgres ou SQLite) e' UMA so, partilhada
# por todos os pedidos Flask; psycopg nao e seguro para dois cursores
# executarem ao mesmo tempo na mesma ligacao -- sem isto, dois pedidos
# simultaneos batem um no outro e o segundo apanha
# "another command is already in progress" (ou, do lado do servidor,
# "SSL error: unexpected eof" / "connection reset by peer", porque o
# protocolo fica com o estado trocado a meio de uma query).

# Colunas da tabela activities pela ordem do INSERT
COLS = ['id', 'athlete_id', 'date', 'start_local', 'type_raw', 'type', 'name',
        'elapsed_time', 'moving_time', 'distance_m', 'kj', 'kj_acima_ftp',
        'z1_kj', 'z2_kj', 'z3_kj', 'z1_sec', 'z2_sec', 'z3_sec',
        'training_load', 'rpe', 'xss', 'aerobic', 'glycolytic', 'sprint',
        'epoc', 'elevation', 'avg_hr', 'max_hr', 'avg_watts', 'ftp',
        'source', 'icu_sync_date', 'analyzed', 'raw']


def _connect():
    global _conn, DRIVER, ENABLED
    with _lock:
        if _conn is not None:
            return _conn

        if DATABASE_URL:
            try:
                import psycopg
                url = DATABASE_URL.replace("postgres://", "postgresql://", 1)
                _conn = psycopg.connect(url, autocommit=True)
                DRIVER, ENABLED = 'postgres', True
                print("DB: Postgres ligado")
                return _conn
            except Exception as e:
                print(f"DB: Postgres indisponivel ({e})")

        try:
            import sqlite3
            _conn = sqlite3.connect(SQLITE_PATH, check_same_thread=False)
            _conn.execute("PRAGMA journal_mode=WAL")
            DRIVER, ENABLED = 'sqlite', True
            print(f"DB: SQLite em {SQLITE_PATH}")
            return _conn
        except Exception as e:
            print(f"DB: sem persistencia ({e}) — a usar a API directamente")
            DRIVER, ENABLED = None, False
        return None


_connect()   # determina DRIVER/ENABLED no arranque


def _q(sql):
    """? -> %s quando o driver e Postgres."""
    return sql.replace('?', '%s') if DRIVER == 'postgres' else sql


def _exec(sql, params=None, fetch=None, many=None):
    with _lock:
        conn = _connect()
        if conn is None:
            return None
        try:
            return _exec_uma_vez(conn, sql, params, fetch, many)
        except Exception as e:
            # a ligacao pode ter morrido entretanto (idle timeout do
            # lado do servidor, "connection reset by peer" visto nos
            # logs do Postgres) -- sem isto, _conn ficava em cache para
            # sempre e TODOS os pedidos seguintes falhavam ate' a app
            # reiniciar. Tenta-se UMA reconexao; se falhar outra vez,
            # o erro sobe normalmente.
            global _conn
            print(f"DB: query falhou ({type(e).__name__}: {e}) — "
                  f"a tentar reconectar")
            _conn = None
            conn = _connect()
            if conn is None:
                raise
            return _exec_uma_vez(conn, sql, params, fetch, many)


def _exec_uma_vez(conn, sql, params, fetch, many):
    cur = conn.cursor()
    try:
        if many is not None:
            cur.executemany(_q(sql), many)
        else:
            cur.execute(_q(sql), params or ())
        out = None
        if fetch == 'one':
            out = cur.fetchone()
        elif fetch == 'all':
            out = cur.fetchall()
        if DRIVER == 'sqlite':
            conn.commit()
        return out
    finally:
        cur.close()


def init_schema():
    if _connect() is None:
        return False
    pg = DRIVER == 'postgres'
    blob = 'BYTEA' if pg else 'BLOB'
    ts = 'TIMESTAMP' if pg else 'TEXT'
    jsn = 'JSONB' if pg else 'TEXT'
    serial = 'SERIAL PRIMARY KEY' if pg else 'INTEGER PRIMARY KEY AUTOINCREMENT'

    _exec(f"""CREATE TABLE IF NOT EXISTS activities (
        id             TEXT PRIMARY KEY,
        athlete_id     TEXT,
        date           DATE,
        start_local    {ts},
        type_raw       TEXT,
        type           TEXT,
        name           TEXT,
        elapsed_time   INTEGER,
        moving_time    INTEGER,
        distance_m     DOUBLE PRECISION,
        kj             DOUBLE PRECISION,
        kj_acima_ftp   DOUBLE PRECISION,
        z1_kj          DOUBLE PRECISION,
        z2_kj          DOUBLE PRECISION,
        z3_kj          DOUBLE PRECISION,
        z1_sec         DOUBLE PRECISION,
        z2_sec         DOUBLE PRECISION,
        z3_sec         DOUBLE PRECISION,
        training_load  DOUBLE PRECISION,
        rpe            DOUBLE PRECISION,
        xss            DOUBLE PRECISION,
        aerobic        DOUBLE PRECISION,
        glycolytic     DOUBLE PRECISION,
        sprint         DOUBLE PRECISION,
        epoc           DOUBLE PRECISION,
        elevation      DOUBLE PRECISION,
        avg_hr         DOUBLE PRECISION,
        max_hr         DOUBLE PRECISION,
        avg_watts      DOUBLE PRECISION,
        ftp            DOUBLE PRECISION,
        source         TEXT,
        icu_sync_date  {ts},
        analyzed       {ts},
        raw            {jsn},
        updated_at     {ts}
    )""")
    _exec("CREATE INDEX IF NOT EXISTS ix_act_date ON activities(date)")
    _exec("CREATE INDEX IF NOT EXISTS ix_act_type ON activities(type)")
    _exec("CREATE INDEX IF NOT EXISTS ix_act_type_date ON activities(type, date)")

    _exec(f"""CREATE TABLE IF NOT EXISTS streams (
        activity_id  TEXT,
        skey         TEXT,
        stype        TEXT,
        sensor_name  TEXT,
        is_custom    BOOLEAN,
        points       INTEGER,
        data         {blob},
        updated_at   {ts},
        PRIMARY KEY (activity_id, skey)
    )""")
    _exec("CREATE INDEX IF NOT EXISTS ix_str_type ON streams(stype)")

    _exec(f"""CREATE TABLE IF NOT EXISTS power_curves (
        activity_id  TEXT PRIMARY KEY,
        type         TEXT,
        date         DATE,
        weight       DOUBLE PRECISION,
        secs         TEXT,
        watts        TEXT,
        updated_at   {ts}
    )""")
    _exec("CREATE INDEX IF NOT EXISTS ix_pc_type_date ON power_curves(type, date)")

    _exec(f"""CREATE TABLE IF NOT EXISTS zone_times (
        activity_id  TEXT,
        date         DATE,
        type         TEXT,
        code         TEXT,
        kind         TEXT,
        zone_id      TEXT,
        zone_idx     INTEGER,
        secs         INTEGER,
        start_value  DOUBLE PRECISION,
        end_value    DOUBLE PRECISION,
        n_zonas      INTEGER,
        PRIMARY KEY (activity_id, code, zone_idx)
    )""")
    _exec("CREATE INDEX IF NOT EXISTS ix_zt_type ON zone_times(type, kind)")
    _exec("CREATE INDEX IF NOT EXISTS ix_zt_date ON zone_times(date)")

    _exec(f"""CREATE TABLE IF NOT EXISTS sync_log (
        id            {serial},
        modo          TEXT,
        oldest        DATE,
        recebidas     INTEGER,
        inseridas     INTEGER,
        actualizadas  INTEGER,
        segundos      DOUBLE PRECISION,
        erro          TEXT,
        criado_em     {ts}
    )""")

    # Fase 1 do modelo progressivo: registo AUDITAVEL de testes de performance.
    # Append-only: cada decisao e uma revisao nova do mesmo test_id; o estado
    # atual e a ultima revisao. Sem FK para activities/power_curves de proposito:
    # um re-sync (ou recriar_power_curves) nunca toca neste registo.
    # Ver modelo_testes.py e docs/modelo_testes_contrato.md.
    _exec(f"""CREATE TABLE IF NOT EXISTS modelo_testes_revisoes (
        test_id        TEXT NOT NULL,
        revisao        INTEGER NOT NULL,
        evento         TEXT NOT NULL CHECK (evento IN
                         ('confirmacao','rejeicao','invalidacao','reconfirmacao')),
        estado         TEXT NOT NULL CHECK (estado IN ('confirmado','rejeitado')),
        estado_anterior TEXT,
        modalidade     TEXT NOT NULL,
        duracao_s      INTEGER NOT NULL,
        activity_id    TEXT NOT NULL,
        data           DATE,
        hora_local     TEXT,
        watts          DOUBLE PRECISION NOT NULL,
        pct_do_melhor  DOUBLE PRECISION,
        melhor_recente DOUBLE PRECISION,
        deteccao       {jsn},
        elegibilidade  TEXT NOT NULL,
        motivo_elegibilidade TEXT,
        icu_ignore_power INTEGER,
        aceita_elegibilidade_desconhecida INTEGER NOT NULL DEFAULT 0,
        metodo_confirmacao TEXT NOT NULL,
        motivo         TEXT NOT NULL,
        responsavel    TEXT,
        origem_registo TEXT NOT NULL,
        versao_contrato INTEGER NOT NULL,
        registado_em   {ts} NOT NULL,
        revisado_em    {ts} NOT NULL,
        confirmado_em  {ts},
        PRIMARY KEY (test_id, revisao)
    )""")
    _exec("CREATE INDEX IF NOT EXISTS ix_mtr_mod_dur "
          "ON modelo_testes_revisoes(modalidade, duracao_s)")

    # Observacoes MMP detetadas automaticamente (experimental). So INSERT: cada versao e
    # uma linha nova de (test_id, versao); a versao atual e a ultima, as anteriores ficam
    # 'substituidas' (estado derivado da cadeia) e uma 'retirada' e uma linha nova.
    # Sem FK para activities/power_curves de proposito: um re-sync (ou
    # recriar_power_curves) nunca toca nesta tabela. Ver modelo_observacoes_auto.py.
    _exec(f"""CREATE TABLE IF NOT EXISTS modelo_observacoes_auto (
        test_id        TEXT NOT NULL,
        versao         INTEGER NOT NULL,
        evento         TEXT NOT NULL CHECK (evento IN ('detetada','retirada')),
        substitui_versao INTEGER,
        modalidade     TEXT NOT NULL,
        duracao_s      INTEGER NOT NULL,
        activity_id    TEXT NOT NULL,
        data           DATE,
        hora_local     TEXT,
        watts          DOUBLE PRECISION NOT NULL,
        referencia_tipo TEXT CHECK (referencia_tipo IN ('recente','season','all_time')),
        referencia_watts DOUBLE PRECISION,
        pct_da_referencia DOUBLE PRECISION,
        referencias    {jsn},
        season         TEXT,
        elegibilidade  TEXT NOT NULL,
        motivo_exclusao TEXT,
        icu_ignore_power INTEGER,
        ignore_parts_presente INTEGER,
        tags           {jsn},
        criterio       {jsn},
        origem         TEXT NOT NULL,
        motivo_retirada TEXT,
        versao_contrato INTEGER NOT NULL,
        detetado_em    {ts} NOT NULL,
        PRIMARY KEY (test_id, versao)
    )""")
    _exec("CREATE INDEX IF NOT EXISTS ix_moa_mod_dur "
          "ON modelo_observacoes_auto(modalidade, duracao_s)")

    # Ajustes do modelo Impulse-Response (experimental): historico AUDITAVEL por modalidade e
    # duracao. So INSERT (versao_ajuste crescente por unidade): um ajuste novo nunca substitui
    # nem apaga o anterior, e o 'motivo' diz porque foi feito. Sem FK de proposito (um re-sync
    # nao toca aqui). Ver modelo_ir.py e modelo_ir_servico.py.
    _exec(f"""CREATE TABLE IF NOT EXISTS modelo_ir_ajustes (
        modalidade     TEXT NOT NULL,
        duracao_s      INTEGER NOT NULL,
        versao_ajuste  INTEGER NOT NULL,
        ajustado_em    {ts} NOT NULL,
        origem         TEXT NOT NULL,
        motivo         TEXT NOT NULL,
        estado         TEXT NOT NULL,
        p0             DOUBLE PRECISION,
        k1             DOUBLE PRECISION,
        k2             DOUBLE PRECISION,
        t1             DOUBLE PRECISION,
        t2             DOUBLE PRECISION,
        n_obs          INTEGER NOT NULL,
        data_ini       DATE,
        data_fim       DATE,
        funcao_objetivo DOUBLE PRECISION,
        r2             DOUBLE PRECISION,
        rmse           DOUBLE PRECISION,
        convergiu      INTEGER,
        p0_inicial     DOUBLE PRECISION,
        p0_origem      TEXT,
        assinatura     TEXT NOT NULL,
        versao_modelo  INTEGER NOT NULL,
        configuracao   {jsn},
        metricas       {jsn},
        identificabilidade {jsn},
        entradas       {jsn},
        PRIMARY KEY (modalidade, duracao_s, versao_ajuste)
    )""")

    # Referencias de P0 do modelo IR (MMP3 do YES, NAO o CP Model; o nome e historico): historico AUDITAVEL. So INSERT
    # (versao_referencia crescente por modalidade x duracao). `conhecida_desde` e o instante em que o IR
    # registou a referencia e nunca se reescreve (nao ha preenchimento retroativo): e o que a validacao
    # walk-forward usa. Ver modelo_ir_p0.py e modelo_ir_servico.py.
    _exec(f"""CREATE TABLE IF NOT EXISTS modelo_ir_p0_referencias (
        modalidade       TEXT NOT NULL,
        duracao_s        INTEGER NOT NULL,
        versao_referencia INTEGER NOT NULL,
        conhecida_desde  {ts} NOT NULL,
        valor_p0         DOUBLE PRECISION NOT NULL,
        formulacao       TEXT NOT NULL,
        modelo_cp        TEXT NOT NULL,
        cp_w             DOUBLE PRECISION NOT NULL,
        wp_j             DOUBLE PRECISION,
        cp_data_referencia DATE,
        cp_data_gravacao TEXT,
        cp_resultado_ref {jsn},
        parametros       {jsn},
        assinatura       TEXT NOT NULL,
        versao_modulo    INTEGER NOT NULL,
        origem           TEXT NOT NULL,
        PRIMARY KEY (modalidade, duracao_s, versao_referencia)
    )""")
    # Historico de YES por teste e versao da regra (append-only): um YES gravado continua a valer para o P0
    # mesmo que a temporada mude ou que o teste deixe de ser elegivel nos esforcos vivos. So a rejeicao manual
    # o retira (tratada em modelo_mmp3.p0_global). Nunca se atualiza nem se apaga uma linha.
    _exec(f"""CREATE TABLE IF NOT EXISTS modelo_mmp3_yes_historico (
        test_id              TEXT NOT NULL,
        regra_versao         INTEGER NOT NULL,
        activity_id          TEXT NOT NULL,
        modalidade           TEXT NOT NULL,
        data                 TEXT NOT NULL,
        inicio               TEXT,
        watts                DOUBLE PRECISION NOT NULL,
        season               TEXT,
        origem_classificacao TEXT,
        classe_intervalo     TEXT,
        motivo_decisao      TEXT,
        referencia_watts    DOUBLE PRECISION,
        registado_em         {ts} NOT NULL,
        PRIMARY KEY (test_id, regra_versao)
    )""")
    # Revisao manual de um YES (append-only). Nova tabela, para NAO alterar a chave de modelo_mmp3_yes_historico
    # em producao: cada confirmacao manual (revisao n >= 1) grava a sua linha; a automatica fica na tabela antiga
    # como revisao 0. Ver yes_historico(): prevalece a revisao mais recente.
    _exec(f"""CREATE TABLE IF NOT EXISTS modelo_mmp3_yes_revisoes (
        test_id              TEXT NOT NULL,
        revisao              INTEGER NOT NULL,
        regra_versao         INTEGER NOT NULL,
        activity_id          TEXT NOT NULL,
        modalidade           TEXT NOT NULL,
        data                 TEXT NOT NULL,
        inicio               TEXT,
        watts                DOUBLE PRECISION NOT NULL,
        season               TEXT,
        origem_classificacao TEXT,
        classe_intervalo     TEXT,
        motivo_decisao      TEXT,
        referencia_watts    DOUBLE PRECISION,
        registado_em         {ts} NOT NULL,
        PRIMARY KEY (test_id, revisao, regra_versao)
    )""")
    return True


def _now():
    return datetime.utcnow() if DRIVER == 'postgres' else datetime.utcnow().isoformat()


def _dt(v):
    """datetime -> valor aceite pelo driver."""
    if v is None:
        return None
    if DRIVER == 'postgres':
        return v
    return v.isoformat() if hasattr(v, 'isoformat') else str(v)


# ── actividades ───────────────────────────────────────────────────────────

def upsert_activities(rows):
    """Grava/actualiza. Devolve (inseridas, actualizadas)."""
    if not ENABLED or not rows:
        return 0, 0

    existentes = ids_existentes()
    novos = sum(1 for r in rows if r['id'] not in existentes)

    now = _now()
    params = []
    for r in rows:
        raw = r.get('raw')
        raw_val = json.dumps(raw, ensure_ascii=False) if raw is not None else None
        params.append(tuple(
            [r.get('id'), r.get('athlete_id'), r.get('date'),
             _dt(r.get('start_local')), r.get('type_raw'), r.get('type'), r.get('name'),
             r.get('elapsed_time'), r.get('moving_time'), r.get('distance_m'),
             r.get('kj'), r.get('kj_acima_ftp'),
             r.get('z1_kj'), r.get('z2_kj'), r.get('z3_kj'),
             r.get('z1_sec'), r.get('z2_sec'), r.get('z3_sec'),
             r.get('training_load'), r.get('rpe'), r.get('xss'),
             r.get('aerobic'), r.get('glycolytic'), r.get('sprint'),
             r.get('epoc'), r.get('elevation'), r.get('avg_hr'), r.get('max_hr'),
             r.get('avg_watts'), r.get('ftp'), r.get('source'),
             _dt(r.get('icu_sync_date')), _dt(r.get('analyzed')), raw_val, now]))

    placeholders = ','.join(['?'] * (len(COLS) + 1))
    updates = ','.join(f"{c}=EXCLUDED.{c}" for c in COLS if c != 'id')
    _exec(f"""INSERT INTO activities ({','.join(COLS)}, updated_at)
              VALUES ({placeholders})
              ON CONFLICT (id) DO UPDATE SET {updates}, updated_at=EXCLUDED.updated_at""",
          many=params)

    return novos, len(rows) - novos


def ids_existentes():
    rows = _exec("SELECT id FROM activities", fetch='all') or []
    return {r[0] for r in rows}


def ids_entre(depois_de, antes_de=None):
    """Ids das actividades com data estritamente entre as duas datas (ISO).

    Estritamente: o dia da fronteira pode vir incompleto da API (fuso), e uma
    actividade que so faltou por isso nao pode ser dada como apagada.
    """
    if not ENABLED:
        return set()
    sql, params = "SELECT id FROM activities WHERE date > ?", [depois_de]
    if antes_de:
        sql += " AND date < ?"
        params.append(antes_de)
    return {r[0] for r in (_exec(sql, tuple(params), fetch='all') or [])}


# Dados calculados a partir da actividade: saem com ela. Os que tu
# introduziste (analises Moxy gravadas, cortes, RPE, pares VST, classes,
# esforcos excluidos) e o historico append-only do modelo ficam, e sao
# contados em 'mantidas' para decidires.
TABELAS_DERIVADAS = ('streams', 'power_curves', 'zone_times', 'activity_streams',
                     'run_curvas', 'aquecimento_blocos', 'fisiologia_intervalos',
                     'wprime_sessao', 'wprime_rep', 'dfa_sessoes', 'activity_snapshot')
TABELAS_DO_UTILIZADOR = ('moxy_activities', 'vst_activities', 'moxy_analyses',
                         'moxy_analises', 'moxy_cortes', 'moxy_modo_blocos', 'moxy_rpe',
                         'moxy_limiares', 'activity_interval_rpe', 'vst_intervals',
                         'classe_treino', 'esforcos_excluidos', 'training_executions',
                         'modelo_testes_revisoes', 'modelo_observacoes_auto',
                         'modelo_mmp3_yes_historico', 'modelo_mmp3_yes_revisoes')


def _tem_activity_id(tabela):
    return any(c['nome'] == 'activity_id' for c in colunas_de(tabela))


def apagar_atividades(ids):
    """Apaga actividades que ja nao existem na Intervals.icu e os dados derivados.

    Devolve quantas linhas saiu de cada tabela derivada e quantas ficaram nas
    tabelas com dados teus.
    """
    ids = sorted({str(i) for i in ids if i})
    if not ENABLED or not ids:
        return {'linhas': 0, 'derivadas': {}, 'mantidas': {}}
    marcas = ','.join('?' * len(ids))

    def _contar(t):
        r = _exec(f"SELECT COUNT(*) FROM {t} WHERE activity_id IN ({marcas})",
                  tuple(ids), fetch='one')
        return int(r[0]) if r else 0

    derivadas, mantidas = {}, {}
    for t in TABELAS_DERIVADAS:
        if _tem_activity_id(t):
            n = _contar(t)
            if n:
                _exec(f"DELETE FROM {t} WHERE activity_id IN ({marcas})", tuple(ids))
                derivadas[t] = n
    for t in TABELAS_DO_UTILIZADOR:
        if _tem_activity_id(t):
            n = _contar(t)
            if n:
                mantidas[t] = n
    r = _exec(f"SELECT COUNT(*) FROM activities WHERE id IN ({marcas})", tuple(ids), fetch='one')
    _exec(f"DELETE FROM activities WHERE id IN ({marcas})", tuple(ids))
    return {'linhas': int(r[0]) if r else 0, 'derivadas': derivadas, 'mantidas': mantidas}


def ultima_data():
    """Data mais recente na base, como date. None se vazia."""
    row = _exec("SELECT MAX(date) FROM activities", fetch='one')
    if not row or not row[0]:
        return None
    v = row[0]
    if isinstance(v, date) and not isinstance(v, datetime):
        return v
    if isinstance(v, datetime):
        return v.date()
    try:
        return datetime.fromisoformat(str(v)[:10]).date()
    except Exception:
        return None


def actividades_processadas(desde=None):
    """Colunas ja normalizadas da tabela activities.

    Diferente de load_activities(), que devolve o JSON original da API. Para
    exportar interessa o que o dashboard usa de facto.
    """
    if not ENABLED:
        return []
    cols = ['id', 'date', 'type', 'type_raw', 'name', 'elapsed_time',
            'moving_time', 'distance_m', 'kj', 'kj_acima_ftp',
            'z1_kj', 'z2_kj', 'z3_kj', 'z1_sec', 'z2_sec', 'z3_sec',
            'training_load', 'rpe', 'xss', 'aerobic', 'glycolytic',
            'sprint', 'epoc', 'elevation', 'avg_hr', 'max_hr',
            'avg_watts', 'ftp', 'source']
    cond = "WHERE date >= ?" if desde else ""
    params = (desde,) if desde else ()
    rows = _exec(f"SELECT {', '.join(cols)} FROM activities {cond} "
                 "ORDER BY date", params, fetch='all') or []
    out = []
    for r in rows:
        d = dict(zip(cols, r))
        d['date'] = str(d['date']) if d['date'] is not None else None
        out.append(d)
    return out


def load_activities(desde=None):
    """Dicts originais das actividades (coluna raw). None se a BD nao servir."""
    if not ENABLED:
        return None
    if desde:
        rows = _exec("SELECT raw FROM activities WHERE date >= ? ORDER BY date DESC",
                     (desde,), fetch='all')
    else:
        rows = _exec("SELECT raw FROM activities ORDER BY date DESC", fetch='all')
    if not rows:
        return None
    out = []
    for (raw,) in rows:
        if raw is None:
            continue
        try:
            out.append(raw if isinstance(raw, dict) else json.loads(raw))
        except Exception:
            continue
    return out


# ── streams ───────────────────────────────────────────────────────────────

def upsert_streams(activity_id, meta, streams):
    """Guarda os streams comprimidos (zlib nivel 6)."""
    if not ENABLED or not streams:
        return 0
    now = _now()
    by_key = {m['key']: m for m in (meta or [])}
    params = []
    for key, data in streams.items():
        m = by_key.get(key, {})
        blob = zlib.compress(json.dumps(data).encode(), 6)
        custom = m.get('custom')
        params.append((activity_id, key, m.get('type'), m.get('sensor_name'),
                       bool(custom) if DRIVER == 'postgres' else int(bool(custom)),
                       m.get('points'), blob, now))
    _exec("""INSERT INTO streams
             (activity_id, skey, stype, sensor_name, is_custom, points, data, updated_at)
             VALUES (?,?,?,?,?,?,?,?)
             ON CONFLICT (activity_id, skey) DO UPDATE SET
               stype=EXCLUDED.stype, sensor_name=EXCLUDED.sensor_name,
               is_custom=EXCLUDED.is_custom, points=EXCLUDED.points,
               data=EXCLUDED.data, updated_at=EXCLUDED.updated_at""",
          many=params)
    return len(params)


def get_streams(activity_id):
    """(streams, meta) ou (None, None) se ainda nao foram guardados."""
    if not ENABLED:
        return None, None
    rows = _exec("""SELECT skey, stype, sensor_name, is_custom, points, data
                    FROM streams WHERE activity_id = ?""", (activity_id,), fetch='all')
    if not rows:
        return None, None
    streams, meta = {}, []
    for skey, stype, sensor, custom, points, blob in rows:
        try:
            streams[skey] = json.loads(zlib.decompress(bytes(blob)).decode())
        except Exception:
            continue
        meta.append({'key': skey, 'type': stype, 'label': sensor or stype,
                     'sensor_name': sensor, 'custom': bool(custom),
                     'points': points, 'plotted': True,
                     'nirs': stype in ('smo2', 'thb', 'O2Hb', 'HHb', 'DiffHb')})
    return streams, meta


# ── curvas de potencia e recordes ──────────────────────────────────────────

# Duracoes canonicas. Incluem as dos custom fields MMP (60s, 180, 300, 720,
# 1200, 3600) mais o intervalo curto que interessa ao W'.
DURACOES = [1, 5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 300, 420, 600,
            720, 900, 1200, 1800, 2400, 3600, 5400]


def diagnostico_curvas(limite=3):
    """Estado real da tabela de curvas: contagens, amostra crua e parsing.

    Serve para perceber porque e que a pagina fica a zero apesar de o sync
    dizer que gravou.
    """
    if not ENABLED:
        return {'enabled': False}
    out = {'driver': DRIVER, 'colunas': colunas_de('power_curves')}

    tot = _exec("SELECT COUNT(*) FROM power_curves", fetch='one')
    out['linhas'] = tot[0] if tot else 0

    por_tipo = _exec("""SELECT type, COUNT(*) FROM power_curves
                        GROUP BY type ORDER BY COUNT(*) DESC""", fetch='all') or []
    out['por_tipo'] = [{'type': t, 'n': n} for t, n in por_tipo]

    nulos = _exec("""SELECT
                       SUM(CASE WHEN secs IS NULL THEN 1 ELSE 0 END),
                       SUM(CASE WHEN watts IS NULL THEN 1 ELSE 0 END),
                       SUM(CASE WHEN date IS NULL THEN 1 ELSE 0 END)
                     FROM power_curves""", fetch='one')
    if nulos:
        out['nulos'] = {'secs': nulos[0], 'watts': nulos[1], 'date': nulos[2]}

    rows = _exec(f"""SELECT activity_id, type, date, weight, secs, watts
                     FROM power_curves LIMIT {int(limite)}""", fetch='all') or []
    amostra = []
    for aid, tp, dt, w, secs, watts in rows:
        item = {'activity_id': aid, 'type': tp, 'date': str(dt),
                'tipo_python_secs': type(secs).__name__,
                'tipo_python_watts': type(watts).__name__,
                'secs_cru': str(secs)[:80], 'watts_cru': str(watts)[:80]}
        try:
            item['secs_parsed'] = _lista(secs)[:5]
            item['watts_parsed'] = _lista(watts)[:5]
            item['parse'] = 'ok'
        except Exception as e:
            item['parse'] = f'{type(e).__name__}: {e}'
        amostra.append(item)
    out['amostra'] = amostra
    out['load_power_curves'] = len(load_power_curves() or [])
    return out


def actividades_sem_streams(limite=100, tipos=None, desde=None, com_potencia=True):
    """Sessoes que ainda nao tem streams guardados, mais recentes primeiro.

    Serve para carregar em blocos: sao N pedidos a API, um por sessao, e o
    limite da Intervals.icu e 2500 por 15 min.
    """
    if not ENABLED:
        return []
    cond = ["NOT EXISTS (SELECT 1 FROM streams s WHERE s.activity_id = a.id)"]
    params = []
    if tipos:
        cond.append("a.type IN (" + ",".join(["?"] * len(tipos)) + ")")
        params += list(tipos)
    else:
        cond.append("a.type <> 'WeightTraining'")
    if desde:
        cond.append("a.date >= ?")
        params.append(desde)
    if com_potencia:
        # sem potencia nao ha kJ/kg para calcular
        cond.append("a.avg_watts > 0")
    params.append(limite)
    rows = _exec(f"""SELECT a.id, a.date, a.type FROM activities a
                     WHERE {' AND '.join(cond)}
                     ORDER BY a.date DESC LIMIT ?""", tuple(params), fetch='all') or []
    return [{'id': r[0], 'date': str(r[1]), 'type': r[2]} for r in rows]


def streams_stats():
    """Cobertura dos streams: quantas sessoes tem, quantas faltam, tamanho.

    Cada consulta e independente: se uma falhar, as outras ainda respondem —
    isto e diagnostico, nao deve rebentar por causa de um detalhe de dialecto.
    """
    if not ENABLED:
        return {'enabled': False}
    # LENGTH() sobre BYTEA no Postgres conta caracteres, nao bytes — e em
    # algumas versoes rebenta. OCTET_LENGTH funciona nos dois dialectos.
    fn = 'OCTET_LENGTH' if DRIVER == 'postgres' else 'LENGTH'
    tot = _exec(f"""SELECT COUNT(DISTINCT activity_id), COUNT(*),
                          COALESCE(SUM(points), 0), COALESCE(SUM({fn}(data)), 0)
                   FROM streams""", fetch='one') or (0, 0, 0, 0)
    falta = _exec("""SELECT COUNT(*) FROM activities a
                     WHERE NOT EXISTS (SELECT 1 FROM streams s
                                       WHERE s.activity_id = a.id)
                       AND a.type <> 'WeightTraining' AND a.avg_watts > 0""",
                  fetch='one') or (0,)
    por_tipo = _exec("""SELECT a.type, COUNT(DISTINCT s.activity_id)
                        FROM activities a JOIN streams s ON s.activity_id = a.id
                        GROUP BY a.type ORDER BY 2 DESC""", fetch='all') or []
    tipos_stream = _exec("""SELECT stype, COUNT(DISTINCT activity_id)
                            FROM streams GROUP BY stype ORDER BY 2 DESC""",
                         fetch='all') or []
    mb = (tot[3] or 0) / (1024 * 1024) if tot else 0.0
    return {
        'enabled': True,
        'actividades_com_streams': tot[0],
        'series_guardadas': tot[1],
        'pontos': int(tot[2] or 0),
        'tamanho_mb': round(mb, 1),
        'por_carregar': falta[0],
        'por_tipo': [{'type': t, 'n': n} for t, n in por_tipo],
        'tipos_de_stream': [{'stream': t, 'sessoes': n} for t, n in tipos_stream],
    }


def diagnostico_zonas():
    """Que conjuntos de custom_zones existem, por modalidade.

    Le do JSON ja guardado — zero pedidos a API. Mostra o codigo de cada
    conjunto, quantas zonas tem, os ids, os limites e em quantas sessoes
    aparece. Serve para ver onde faltam zonas definidas.
    """
    if not ENABLED:
        return {'enabled': False}

    rows = _exec("SELECT type, raw FROM activities", fetch='all') or []
    por_mod = {}
    for tipo, raw in rows:
        if raw is None:
            continue
        try:
            a = raw if isinstance(raw, dict) else json.loads(raw)
        except Exception:
            continue
        alvo = por_mod.setdefault(tipo, {'sessoes': 0, 'com_zonas': 0, 'conjuntos': {}})
        alvo['sessoes'] += 1
        cz = a.get('custom_zones')
        if not isinstance(cz, list) or not cz:
            continue
        alvo['com_zonas'] += 1
        for zs in cz:
            if not isinstance(zs, dict):
                continue
            code = zs.get('code') or '?'
            zonas = zs.get('zones') or []
            c = alvo['conjuntos'].setdefault(code, {
                'sessoes': 0, 'n_zonas': len(zonas),
                'ids': [z.get('id') for z in zonas],
                'exemplo': None, 'com_secs': 0})
            c['sessoes'] += 1
            if any(z.get('secs') for z in zonas):
                c['com_secs'] += 1
            if c['exemplo'] is None and zonas:
                c['exemplo'] = [{
                    'id': z.get('id'), 'start': z.get('start'), 'end': z.get('end'),
                    'start_value': z.get('start_value'), 'end_value': z.get('end_value'),
                    'secs': z.get('secs')} for z in zonas]

    # o que falta: modalidade sem conjunto de HR ou sem conjunto de potencia
    lacunas = []
    for mod, v in por_mod.items():
        if mod == 'WeightTraining':
            continue
        codes = list(v['conjuntos'])
        tem_hr = any('hr' in c.lower() for c in codes)
        tem_pw = any('power' in c.lower() or 'pace' in c.lower() for c in codes)
        if not tem_hr:
            lacunas.append(f"{mod}: sem zonas de HR")
        if not tem_pw:
            lacunas.append(f"{mod}: sem zonas de potencia/pace")

    return {'enabled': True, 'por_modalidade': por_mod, 'lacunas': sorted(lacunas)}


def recriar_power_curves():
    """Apaga e recria a tabela de curvas.

    CREATE TABLE IF NOT EXISTS nao altera uma tabela que ja exista, por isso
    se o esquema mudou e preciso deitar abaixo. Nao se perde nada: as curvas
    vem todas da API em 4 pedidos (/api/sync/curvas).
    """
    if not ENABLED:
        return {'ok': False, 'erro': 'sem base de dados'}
    antes = colunas_de('power_curves')
    _exec("DROP TABLE IF EXISTS power_curves")
    init_schema()
    return {'ok': True, 'colunas_antes': antes,
            'colunas_agora': colunas_de('power_curves'),
            'nota': 'corre /api/sync/curvas para voltar a preencher'}


def colunas_de(tabela):
    """Colunas de uma tabela, para diagnostico."""
    if not ENABLED:
        return []
    if DRIVER == 'postgres':
        rows = _exec("""SELECT column_name, data_type
                        FROM information_schema.columns
                        WHERE table_name = ? ORDER BY ordinal_position""",
                     (tabela,), fetch='all')
    else:
        rows = _exec(f"PRAGMA table_info({tabela})", fetch='all')
        rows = [(r[1], r[2]) for r in (rows or [])]
    return [{'nome': r[0], 'tipo': r[1]} for r in (rows or [])]


def upsert_power_curves(rows):
    """rows: lista de {activity_id, type, date, weight, secs, watts}."""
    if not ENABLED or not rows:
        return 0
    now = _now()
    params = [(r['activity_id'], r['type'], r['date'], r.get('weight'),
               json.dumps(r['secs']), json.dumps(r['watts']), now) for r in rows]
    _exec("""INSERT INTO power_curves
             (activity_id, type, date, weight, secs, watts, updated_at)
             VALUES (?,?,?,?,?,?,?)
             ON CONFLICT (activity_id) DO UPDATE SET
               type=EXCLUDED.type, date=EXCLUDED.date, weight=EXCLUDED.weight,
               secs=EXCLUDED.secs, watts=EXCLUDED.watts,
               updated_at=EXCLUDED.updated_at""", many=params)
    return len(params)


def load_power_curves(tipo=None, desde=None):
    """Curvas ordenadas por data (a ordem importa para calcular progressao)."""
    if not ENABLED:
        return []
    cond, params = [], []
    if tipo:
        cond.append("type = ?")
        params.append(tipo)
    if desde:
        cond.append("date >= ?")
        params.append(desde)
    where = ("WHERE " + " AND ".join(cond)) if cond else ""
    rows = _exec(f"""SELECT activity_id, type, date, weight, secs, watts
                     FROM power_curves {where} ORDER BY date, activity_id""",
                 tuple(params), fetch='all') or []
    out, falhas = [], []
    for aid, tp, dt, w, secs, watts in rows:
        try:
            out.append({'activity_id': aid, 'type': tp, 'date': str(dt)[:10],
                        'weight': float(w) if w is not None else None,
                        'secs': _lista(secs), 'watts': _lista(watts)})
        except Exception as e:
            falhas.append(f"{aid}: {type(e).__name__}: {e}")
    if falhas:
        # nao engolir em silencio: sem isto a pagina fica a zero sem explicacao
        print(f"load_power_curves: {len(falhas)} linhas ilegiveis, ex: {falhas[:3]}")
    return out


def _lista(v):
    """secs/watts podem vir como lista (JSONB), string JSON (TEXT) ou memoryview."""
    if v is None:
        return []
    if isinstance(v, list):
        return v
    if isinstance(v, (bytes, bytearray, memoryview)):
        v = bytes(v).decode()
    if isinstance(v, str):
        return json.loads(v)
    return list(v)


def _nomes_actividades(ids):
    if not ids or not ENABLED:
        return {}
    marcas = ','.join(['?'] * len(ids))
    rows = _exec(f"SELECT id, name, type FROM activities WHERE id IN ({marcas})",
                 tuple(ids), fetch='all') or []
    return {r[0]: {'name': r[1], 'type': r[2]} for r in rows}


def curvas_por_periodo(tipo=None, marcos=None, por='season'):
    """Melhor curva de cada periodo — season (do calendario) ou ano civil.

    por='ano'    -> agrupa por ano civil, sempre
    por='season' -> usa os SEASON_START; sem eles cai no ano civil
    """
    from config import season_de, season_por_mes

    curvas = load_power_curves(tipo)
    if not curvas:
        return {'periodos': [], 'por_periodo': {}, 'duracoes': []}

    def etiqueta(d):
        if por == 'ano':
            return str(d)[:4]
        return season_de(d, marcos)

    grupos, duracoes = {}, set()
    for c in curvas:
        s = etiqueta(c['date'])
        if not s:
            continue
        alvo = grupos.setdefault(s, {'melhores': {}, 'n_sessoes': 0,
                                     'de': c['date'], 'ate': c['date']})
        alvo['n_sessoes'] += 1
        alvo['de'] = min(alvo['de'], c['date'])
        alvo['ate'] = max(alvo['ate'], c['date'])
        for secs, w in zip(c['secs'], c['watts']):
            if not isinstance(w, (int, float)) or w <= 0:
                continue
            duracoes.add(secs)
            m = alvo['melhores'].get(secs)
            if m is None or w > m['watts']:
                alvo['melhores'][secs] = {'watts': w, 'date': c['date'],
                                          'activity_id': c['activity_id']}

    ids = {m['activity_id'] for v in grupos.values() for m in v['melhores'].values()}
    nomes = _nomes_actividades(list(ids))
    for v in grupos.values():
        for m in v['melhores'].values():
            m['name'] = (nomes.get(m['activity_id']) or {}).get('name')

    ordem = sorted(grupos, key=lambda s: grupos[s]['de'], reverse=True)
    return {'periodos': ordem, 'por_periodo': grupos,
            'duracoes': sorted(duracoes)}


def curvas_por_season(tipo=None, marcos=None):
    """Melhor curva de cada season.

    Para cada season e cada duracao, o melhor watt de todas as sessoes dessa
    season — e a sessao onde aconteceu. E o que permite sobrepor a epoca
    actual com as anteriores.
    """
    from config import season_de

    curvas = load_power_curves(tipo)
    if not curvas:
        return {'seasons': [], 'por_season': {}, 'duracoes': []}

    por_season, duracoes = {}, set()
    for c in curvas:
        s = season_de(c['date'], marcos)
        if not s:
            continue
        alvo = por_season.setdefault(s, {'melhores': {}, 'n_sessoes': 0,
                                         'de': c['date'], 'ate': c['date']})
        alvo['n_sessoes'] += 1
        alvo['de'] = min(alvo['de'], c['date'])
        alvo['ate'] = max(alvo['ate'], c['date'])
        for secs, w in zip(c['secs'], c['watts']):
            if not isinstance(w, (int, float)) or w <= 0:
                continue
            duracoes.add(secs)
            m = alvo['melhores'].get(secs)
            if m is None or w > m['watts']:
                alvo['melhores'][secs] = {'watts': w, 'date': c['date'],
                                          'activity_id': c['activity_id']}

    ids = {m['activity_id'] for v in por_season.values()
           for m in v['melhores'].values()}
    nomes = _nomes_actividades(list(ids))
    for v in por_season.values():
        for m in v['melhores'].values():
            m['name'] = (nomes.get(m['activity_id']) or {}).get('name')

    # ordenar pela data de inicio de cada season, nao pelo nome
    ordem = sorted(por_season, key=lambda s: por_season[s]['de'], reverse=True)
    return {'seasons': ordem, 'por_season': por_season,
            'duracoes': sorted(duracoes)}


def cp_por_sessao(tipo=None, secs_min=120, secs_max=1200, minimo_pontos=4):
    """CP e W' por sessao, ajustados a curva de potencia ja guardada.

    Modelo de dois parametros (Monod & Scherrer):
        P(t) = W'/t + CP
    Regressao linear de P contra 1/t: a ordenada na origem e o CP, o declive
    e o W'. Usamos 2 a 20 min — abaixo disso o esforco e demasiado anaerobio
    para o modelo, acima ha deriva e o CP sai subestimado.

    Melhor proxy que o icu_pm_cp por sessao: aquele usa so a curva daquela
    actividade e, num dia sem esforcos maximos, subestima muito.
    """
    if not ENABLED:
        return []
    curvas = load_power_curves(tipo)
    out = []
    for c in curvas:
        pts = [(s, w) for s, w in zip(c['secs'], c['watts'])
               if isinstance(w, (int, float)) and w > 0
               and secs_min <= s <= secs_max]
        if len(pts) < minimo_pontos:
            continue
        n = len(pts)
        xs = [1.0 / s for s, _ in pts]
        ys = [float(w) for _, w in pts]
        mx = sum(xs) / n
        my = sum(ys) / n
        den = sum((x - mx) ** 2 for x in xs)
        if den < 1e-12:
            continue
        w_prime = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
        cp = my - w_prime * mx
        if cp <= 0 or w_prime <= 0:
            continue                    # ajuste sem sentido fisico
        ss_tot = sum((y - my) ** 2 for y in ys)
        prev = [cp + w_prime * x for x in xs]
        ss_res = sum((y - p) ** 2 for y, p in zip(ys, prev))
        r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0
        # P(1 s) da propria curva: so para validar (ver tabs/tab_pmc.py); nao entra no ajuste
        p1 = next((float(w) for s_, w in zip(c['secs'], c['watts'])
                   if s_ == 1 and isinstance(w, (int, float)) and w > 0), None)
        out.append({'activity_id': c['activity_id'], 'date': c['date'],
                    'type': c['type'], 'cp': round(cp, 1),
                    'w_prime': round(w_prime, 0), 'r2': round(r2, 4),
                    'n_pontos': n, 'p1': p1})
    out.sort(key=lambda r: r['date'])
    return out


def calcular_recordes(tipo=None, desde=None, ate=None):
    """Recordes por duracao dentro de uma janela.

    Sem 'desde', devolve o melhor de sempre — util para saber do que ja foste
    capaz, mas enganador como retrato da forma actual: um esforco de 2022 fica
    a marcar o recorde para sempre. Por isso a janela existe: com desde/ate
    vemos o melhor DESSE periodo, e comparamos com o de sempre.
    """
    curvas = load_power_curves(tipo, desde)
    if ate:
        curvas = [c for c in curvas if c['date'] < ate]
    if not curvas:
        return {'duracoes': [], 'progressao': {}, 'melhores': {}, 'n_sessoes': 0}

    melhores = {}      # secs -> {watts, date, activity_id, anterior_*}
    progressao = {}    # secs -> [{date, watts, activity_id, delta}]
    prs_por_act = {}   # activity_id -> [secs...]

    for c in curvas:
        for s, w in zip(c['secs'], c['watts']):
            if not isinstance(w, (int, float)) or w <= 0:
                continue
            m = melhores.get(s)
            if m is None or w > m['watts']:
                anterior = dict(m) if m else None
                melhores[s] = {
                    'watts': w, 'date': c['date'], 'activity_id': c['activity_id'],
                    'anterior_watts': anterior['watts'] if anterior else None,
                    'anterior_date': anterior['date'] if anterior else None,
                    'anterior_activity_id': anterior['activity_id'] if anterior else None,
                }
                progressao.setdefault(s, []).append({
                    'date': c['date'], 'watts': w, 'activity_id': c['activity_id'],
                    'delta': round(w - anterior['watts'], 1) if anterior else None,
                })
                prs_por_act.setdefault(c['activity_id'], []).append(s)

    ids = {v['activity_id'] for v in melhores.values()}
    nomes = _nomes_actividades(list(ids))
    for v in melhores.values():
        v['name'] = (nomes.get(v['activity_id']) or {}).get('name')

    out = {
        'duracoes': sorted(melhores),
        'melhores': melhores,
        'progressao': progressao,
        'prs_por_actividade': prs_por_act,
        'n_sessoes': len(curvas),
        'periodo': {'de': curvas[0]['date'], 'ate': curvas[-1]['date']},
        'janela': {'desde': desde, 'ate': ate},
    }

    # Referencia de sempre, para o periodo poder ser lido em contexto:
    # 260 W aos 20min so diz alguma coisa se souberes que o teu melhor e 285.
    if desde or ate:
        todas = load_power_curves(tipo)
        sempre = {}
        for c in todas:
            for s, w in zip(c['secs'], c['watts']):
                if not isinstance(w, (int, float)) or w <= 0:
                    continue
                m = sempre.get(s)
                if m is None or w > m['watts']:
                    sempre[s] = {'watts': w, 'date': c['date'],
                                 'activity_id': c['activity_id']}
        nomes_s = _nomes_actividades([v['activity_id'] for v in sempre.values()])
        for v in sempre.values():
            v['name'] = (nomes_s.get(v['activity_id']) or {}).get('name')
        out['sempre'] = sempre
        out['n_sessoes_sempre'] = len(todas)
    else:
        out['sempre'] = melhores
        out['n_sessoes_sempre'] = len(curvas)

    return out


def prs_da_actividade(activity_id):
    """Que duracoes esta sessao bateu, comparando so com as ANTERIORES.

    Um PR so conta contra o que ja tinha acontecido nessa data — comparar com
    o historico completo diria que quase nada foi recorde.
    """
    if not ENABLED:
        return None
    row = _exec("""SELECT type, date, secs, watts FROM power_curves
                   WHERE activity_id = ?""", (activity_id,), fetch='one')
    if not row:
        return None
    tipo, data, secs, watts = row
    secs = secs if isinstance(secs, list) else json.loads(secs)
    watts = watts if isinstance(watts, list) else json.loads(watts)
    data = str(data)[:10]

    anteriores = load_power_curves(tipo)
    melhor_antes = {}
    for c in anteriores:
        if c['date'] >= data and c['activity_id'] != activity_id:
            continue
        if c['activity_id'] == activity_id:
            continue
        for s, w in zip(c['secs'], c['watts']):
            if isinstance(w, (int, float)) and w > melhor_antes.get(s, 0):
                melhor_antes[s] = w

    out = []
    for s, w in zip(secs, watts):
        if not isinstance(w, (int, float)) or w <= 0:
            continue
        antes = melhor_antes.get(s)
        out.append({
            'secs': s, 'watts': w,
            'melhor_anterior': antes,
            'pr': antes is None or w > antes,
            'delta': round(w - antes, 1) if antes else None,
            'pct_do_melhor': round(w / antes * 100, 1) if antes else None,
        })
    return {'activity_id': activity_id, 'type': tipo, 'date': data, 'duracoes': out}


# ── log e estado ──────────────────────────────────────────────────────────

def log_sync(modo, oldest, recebidas, inseridas, actualizadas, segundos, erro=None):
    if not ENABLED:
        return
    _exec("""INSERT INTO sync_log
             (modo, oldest, recebidas, inseridas, actualizadas, segundos, erro, criado_em)
             VALUES (?,?,?,?,?,?,?,?)""",
          (modo, oldest, recebidas, inseridas, actualizadas,
           round(segundos, 2), erro, _now()))


def stats():
    if not ENABLED:
        return {'enabled': False, 'driver': None,
                'nota': 'sem DATABASE_URL — a app usa a API directamente'}
    a = _exec("""SELECT COUNT(*), MIN(date), MAX(date), COUNT(DISTINCT type)
                 FROM activities""", fetch='one') or (0, None, None, 0)
    s = _exec("""SELECT COUNT(DISTINCT activity_id), COUNT(*), COALESCE(SUM(points),0)
                 FROM streams""", fetch='one') or (0, 0, 0)
    por_tipo = _exec("""SELECT type, COUNT(*), ROUND(SUM(kj)::numeric, 0)
                        FROM activities GROUP BY type ORDER BY COUNT(*) DESC"""
                     if DRIVER == 'postgres' else
                     """SELECT type, COUNT(*), ROUND(SUM(kj), 0)
                        FROM activities GROUP BY type ORDER BY COUNT(*) DESC""",
                     fetch='all') or []
    pc = _exec("SELECT COUNT(*), COUNT(DISTINCT type) FROM power_curves",
               fetch='one') or (0, 0)
    ult = _exec("""SELECT modo, oldest, recebidas, inseridas, actualizadas,
                          segundos, erro, criado_em
                   FROM sync_log ORDER BY id DESC LIMIT 5""", fetch='all') or []
    return {
        'enabled': True, 'driver': DRIVER,
        'actividades': a[0], 'date_min': str(a[1]) if a[1] else None,
        'date_max': str(a[2]) if a[2] else None, 'modalidades': a[3],
        'por_tipo': [{'type': t, 'n': n, 'kj': float(k or 0)} for t, n, k in por_tipo],
        'streams': {'actividades': s[0], 'series': s[1], 'pontos': int(s[2] or 0)},
        'power_curves': {'actividades': pc[0], 'modalidades': pc[1]},
        'ultimos_syncs': [{
            'modo': r[0], 'oldest': str(r[1]), 'recebidas': r[2],
            'inseridas': r[3], 'actualizadas': r[4], 'segundos': r[5],
            'erro': r[6], 'em': str(r[7])} for r in ult],
    }


# ── agregacao em SQL ──────────────────────────────────────────────────────

def volume_rows(desde=None):
    """So as colunas que o Volume usa — evita carregar 183 campos x N sessoes."""
    if not ENABLED:
        return None
    cols = """id, date, type, type_raw, elapsed_time, moving_time, distance_m,
              kj, kj_acima_ftp, z1_kj, z2_kj, z3_kj, z1_sec, z2_sec, z3_sec,
              training_load, rpe, xss, aerobic, glycolytic, sprint, epoc, elevation"""
    where = "WHERE date >= ?" if desde else ""
    rows = _exec(f"SELECT {cols} FROM activities {where} ORDER BY date",
                 (desde,) if desde else (), fetch='all')
    if rows is None:
        return None
    nomes = [c.strip() for c in cols.replace('\n', ' ').split(',')]
    return [dict(zip(nomes, r)) for r in rows]


# ── tempo por zona (custom zones do atleta) ───────────────────────────────

def _kind_do_code(code):
    """HR, potencia ou pace, a partir do nome do conjunto."""
    c = (code or '').lower()
    if 'hr' in c or 'heart' in c:
        return 'hr'
    if 'pace' in c:
        return 'pace'
    if 'power' in c or 'watt' in c:
        return 'power'
    return 'outro'


def extrair_zone_times():
    """Preenche zone_times a partir do JSON ja guardado das actividades.

    Nao gasta pedidos a API: o campo custom_zones ja traz o secs de cada
    zona calculado pela Intervals.icu.
    """
    if not ENABLED:
        return {'ok': False, 'erro': 'sem base de dados'}

    rows = _exec("SELECT id, date, type, raw FROM activities", fetch='all') or []
    params, sessoes, sem = [], 0, 0
    for aid, d, tipo, raw in rows:
        if raw is None:
            continue
        try:
            a = raw if isinstance(raw, dict) else json.loads(raw)
        except Exception:
            continue
        cz = a.get('custom_zones')
        if not isinstance(cz, list) or not cz:
            sem += 1
            continue
        usou = False
        for zs in cz:
            if not isinstance(zs, dict):
                continue
            code = zs.get('code')
            zonas = zs.get('zones') or []
            kind = _kind_do_code(code)
            for i, z in enumerate(zonas):
                secs = z.get('secs')
                if secs is None:
                    continue
                usou = True
                params.append((aid, d, tipo, code, kind, z.get('id'), i,
                               int(secs), z.get('start_value'), z.get('end_value'),
                               len(zonas)))
        if usou:
            sessoes += 1

    if params:
        _exec("""INSERT INTO zone_times
                 (activity_id, date, type, code, kind, zone_id, zone_idx,
                  secs, start_value, end_value, n_zonas)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?)
                 ON CONFLICT (activity_id, code, zone_idx) DO UPDATE SET
                   date=EXCLUDED.date, type=EXCLUDED.type, kind=EXCLUDED.kind,
                   zone_id=EXCLUDED.zone_id, secs=EXCLUDED.secs,
                   start_value=EXCLUDED.start_value, end_value=EXCLUDED.end_value,
                   n_zonas=EXCLUDED.n_zonas""", many=params)

    return {'ok': True, 'sessoes_com_zonas': sessoes,
            'sessoes_sem_zonas': sem, 'linhas': len(params),
            'resumo': zonas_disponiveis()}


def zonas_disponiveis():
    """Conjuntos de zonas guardados, por modalidade e tipo."""
    if not ENABLED:
        return []
    rows = _exec("""SELECT type, kind, code, MAX(n_zonas), COUNT(DISTINCT activity_id)
                    FROM zone_times GROUP BY type, kind, code
                    ORDER BY type, kind""", fetch='all') or []
    return [{'type': t, 'kind': k, 'code': c, 'n_zonas': n, 'sessoes': s}
            for t, k, c, n, s in rows]


def tempo_por_zona(tipo=None, kind='power', desde=None):
    """Horas em cada zona, por sessao — para os graficos do Volume."""
    if not ENABLED:
        return []
    cond, params = ["secs > 0"], []
    if tipo:
        cond.append("type = ?")
        params.append(tipo)
    if kind:
        cond.append("kind = ?")
        params.append(kind)
    if desde:
        cond.append("date >= ?")
        params.append(desde)
    rows = _exec(f"""SELECT activity_id, date, type, code, zone_id, zone_idx,
                            secs, start_value, end_value, n_zonas
                     FROM zone_times WHERE {' AND '.join(cond)}
                     ORDER BY date, zone_idx""", tuple(params), fetch='all') or []
    return [{'activity_id': r[0], 'date': str(r[1]), 'type': r[2], 'code': r[3],
             'zone_id': r[4], 'zone_idx': r[5], 'secs': r[6],
             'start_value': r[7], 'end_value': r[8], 'n_zonas': r[9]}
            for r in rows]


def kj_por_zona_real(tipo=None):
    """z1_kj/z2_kj/z3_kj REAIS por sessão — já vêm calculados e guardados
    nas colunas da tabela activities, da integração real do stream de
    potência (não uma aproximação por tempo×watts representativo).

    Devolve {activity_id: {'date':, 'z1':, 'z2':, 'z3':}}.
    """
    if not ENABLED:
        return {}
    cond = ["z1_kj IS NOT NULL OR z2_kj IS NOT NULL OR z3_kj IS NOT NULL"]
    params = []
    if tipo:
        cond.append("type = ?")
        params.append(tipo)
    rows = _exec(
        f"SELECT id, date, z1_kj, z2_kj, z3_kj FROM activities "
        f"WHERE {' AND '.join(cond)}", tuple(params), fetch='all') or []
    return {r[0]: {'date': str(r[1])[:10],
                   'z1': float(r[2] or 0), 'z2': float(r[3] or 0),
                   'z3': float(r[4] or 0)}
            for r in rows}


# ── registo de testes de performance (Fase 1 do modelo progressivo) ──────────
# Append-only. Nao ha UPDATE nem DELETE neste modulo para esta tabela: corrigir
# ou invalidar um teste e inserir uma revisao nova. Nada aqui alimenta calculos.

class ConflitoRevisao(Exception):
    """A revisao ja existe: outro pedido registou a mesma decisao entretanto."""


_COLS_REVISAO = ['test_id', 'revisao', 'evento', 'estado', 'estado_anterior',
                 'modalidade', 'duracao_s', 'activity_id', 'data', 'hora_local',
                 'watts', 'pct_do_melhor', 'melhor_recente', 'deteccao',
                 'elegibilidade', 'motivo_elegibilidade', 'icu_ignore_power',
                 'aceita_elegibilidade_desconhecida', 'metodo_confirmacao',
                 'motivo', 'responsavel', 'origem_registo', 'versao_contrato',
                 'registado_em', 'revisado_em', 'confirmado_em']
_SEL_REVISAO = ', '.join(f'r.{c}' for c in _COLS_REVISAO)


def _iso(v):
    if v is None:
        return None
    return v.isoformat() if hasattr(v, 'isoformat') else str(v)


def _revisao_de_linha(linha):
    r = dict(zip(_COLS_REVISAO, linha))
    r['data'] = str(r['data'])[:10] if r['data'] is not None else None
    det = r['deteccao']
    if isinstance(det, str):
        try:
            det = json.loads(det)
        except ValueError:
            det = None
    r['deteccao'] = det
    for k in ('registado_em', 'revisado_em', 'confirmado_em'):
        r[k] = _iso(r[k])
    r['aceita_elegibilidade_desconhecida'] = bool(r['aceita_elegibilidade_desconhecida'])
    if r['icu_ignore_power'] is not None:
        r['icu_ignore_power'] = bool(r['icu_ignore_power'])
    return r


def ultima_revisao_teste(test_id):
    """Ultima revisao gravada de um teste, ou None."""
    if not ENABLED:
        return None
    linha = _exec(f"""SELECT {_SEL_REVISAO} FROM modelo_testes_revisoes r
                      WHERE r.test_id = ? ORDER BY r.revisao DESC LIMIT 1""",
                  (test_id,), fetch='one')
    return _revisao_de_linha(linha) if linha else None


def transacao(operacoes):
    """Executa [(sql, params)] numa UNICA transacao: tudo ou nada. Em erro faz rollback e relanca a excecao.

    Postgres (autocommit=True): BEGIN/COMMIT explicitos via conn.transaction(). SQLite: BEGIN + COMMIT manuais
    (o _exec normal faz commit por instrucao, por isso aqui usa-se o cursor diretamente).
    """
    if not ENABLED:
        raise RuntimeError('sem base de dados')
    with _lock:
        conn = _connect()
        if conn is None:
            raise RuntimeError('sem base de dados')
        if DRIVER == 'postgres':
            with conn.transaction():
                cur = conn.cursor()
                try:
                    for sql, params in operacoes:
                        cur.execute(_q(sql), params or ())
                finally:
                    cur.close()
            return True
        try:
            conn.execute('BEGIN')
            cur = conn.cursor()
            try:
                for sql, params in operacoes:
                    cur.execute(_q(sql), params or ())
            finally:
                cur.close()
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return True


def _sql_revisao(rev):
    valores = []
    for c in _COLS_REVISAO:
        v = rev.get(c)
        if c == 'deteccao':
            v = json.dumps(v, ensure_ascii=False) if v is not None else None
        elif c in ('registado_em', 'revisado_em', 'confirmado_em'):
            v = _dt(v)
        elif c == 'icu_ignore_power':
            v = None if v is None else int(bool(v))
        elif c == 'aceita_elegibilidade_desconhecida':
            v = int(bool(v))
        valores.append(v)
    sql = (f"INSERT INTO modelo_testes_revisoes ({', '.join(_COLS_REVISAO)}) "
           f"VALUES ({', '.join('?' * len(_COLS_REVISAO))})")
    return sql, tuple(valores)


def _conflito_revisao(rev, erro):
    ult = ultima_revisao_teste(rev['test_id'])
    if ult and ult['revisao'] >= rev['revisao']:
        return ConflitoRevisao(f"{rev['test_id']} ja tem a revisao {ult['revisao']}")
    return erro


def inserir_revisao_teste(rev):
    """Insere UMA revisao (um unico INSERT: atomico nos dois drivers).

    Levanta ConflitoRevisao se (test_id, revisao) ja existir. Nunca atualiza.
    """
    if not ENABLED:
        raise RuntimeError('sem base de dados')
    sql, valores = _sql_revisao(rev)
    try:
        _exec(sql, valores)
    except Exception as e:
        raise _conflito_revisao(rev, e)
    return True


def confirmar_revisao_e_yes(rev, linhas_yes):
    """Grava a revisao CONFIRMADA e as suas linhas YES na MESMA transacao (tudo ou nada).

    Sem estados parciais: ou ficam a revisao e o YES, ou nada. linhas_yes sao calculadas antes (sem escrita).
    Idempotente nas linhas YES (ON CONFLICT DO NOTHING); a revisao repetida levanta ConflitoRevisao e nada e gravado.
    """
    sql, valores = _sql_revisao(rev)
    marca = _ts_yes(rev.get('registado_em'))
    ops = [(sql, valores)] + [_sql_yes_revisao(dict(l, registado_em=l.get('registado_em') or marca))
                              for l in (linhas_yes or [])]
    try:
        transacao(ops)
    except Exception as e:
        raise _conflito_revisao(rev, e)
    return True


def _ts_yes(v):
    """registado_em normalizado como as revisoes (_dt): datetime ou texto ISO ('T'), nunca os dois formatos."""
    if v is None:
        return _now()
    if isinstance(v, str):
        return v if DRIVER == 'postgres' else v.replace(' ', 'T', 1)
    return _dt(v)


def _sql_yes_revisao(l):
    cols = _COLS_YES[:-1] + ['revisao']
    sql = (f"INSERT INTO modelo_mmp3_yes_revisoes ({', '.join(cols + ['registado_em'])}) "
           f"VALUES ({', '.join('?' * (len(cols) + 1))}) ON CONFLICT (test_id, revisao, regra_versao) DO NOTHING")
    valores = [l.get(c) for c in cols] + [_ts_yes(l.get('registado_em'))]
    return sql, tuple(valores)


def gravar_yes_revisao(linhas, agora_iso):
    """Grava linhas YES de revisoes manuais (append-only, idempotente). Cada linha traz 'revisao'."""
    if not ENABLED or not linhas:
        return 0
    ops = []
    for l in linhas:
        l = dict(l, registado_em=l.get('registado_em') or agora_iso)
        ops.append(_sql_yes_revisao(l))
    transacao(ops)
    return len(linhas)


def testes_modelo_atuais(tipo=None, duracao=None, estado=None):
    """Estado atual (ultima revisao) de cada teste registado, filtravel."""
    if not ENABLED:
        return []
    cond, params = [], []
    if tipo:
        cond.append("r.modalidade = ?")
        params.append(tipo)
    if duracao is not None:
        cond.append("r.duracao_s = ?")
        params.append(int(duracao))
    if estado:
        cond.append("r.estado = ?")
        params.append(estado)
    where = (" AND " + " AND ".join(cond)) if cond else ""
    rows = _exec(f"""SELECT {_SEL_REVISAO} FROM modelo_testes_revisoes r
                     WHERE r.revisao = (SELECT MAX(x.revisao) FROM modelo_testes_revisoes x
                                        WHERE x.test_id = r.test_id){where}
                     ORDER BY r.modalidade, r.duracao_s, r.data, r.test_id""",
                 tuple(params), fetch='all') or []
    return [_revisao_de_linha(l) for l in rows]


def revisoes_testes_modelo(test_id=None, tipo=None, duracao=None):
    """Historico completo (todas as revisoes), por teste, modalidade e/ou duracao."""
    if not ENABLED:
        return []
    cond, params = [], []
    if test_id:
        cond.append("r.test_id = ?")
        params.append(test_id)
    if tipo:
        cond.append("r.modalidade = ?")
        params.append(tipo)
    if duracao is not None:
        cond.append("r.duracao_s = ?")
        params.append(int(duracao))
    where = ("WHERE " + " AND ".join(cond)) if cond else ""
    rows = _exec(f"""SELECT {_SEL_REVISAO} FROM modelo_testes_revisoes r {where}
                     ORDER BY r.modalidade, r.duracao_s, r.data, r.test_id, r.revisao""",
                 tuple(params), fetch='all') or []
    return [_revisao_de_linha(l) for l in rows]


# ── Observacoes MMP automaticas (so INSERT) ─────────────────────────────────

class ConflitoObservacao(Exception):
    """A versao ja existe: outro pedido gravou a mesma observacao entretanto."""


_COLS_OBS_AUTO = ['test_id', 'versao', 'evento', 'substitui_versao', 'modalidade',
                  'duracao_s', 'activity_id', 'data', 'hora_local', 'watts',
                  'referencia_tipo', 'referencia_watts', 'pct_da_referencia',
                  'referencias', 'season', 'elegibilidade', 'motivo_exclusao',
                  'icu_ignore_power', 'ignore_parts_presente', 'tags', 'criterio',
                  'origem', 'motivo_retirada', 'versao_contrato', 'detetado_em']
_JSON_OBS_AUTO = ('referencias', 'tags', 'criterio')
_BOOL_OBS_AUTO = ('icu_ignore_power', 'ignore_parts_presente')


def _obs_auto_de_linha(linha):
    r = dict(zip(_COLS_OBS_AUTO, linha))
    r['data'] = str(r['data'])[:10] if r['data'] is not None else None
    for k in _JSON_OBS_AUTO:
        v = r[k]
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                v = None
        r[k] = v
    for k in _BOOL_OBS_AUTO:
        if r[k] is not None:
            r[k] = bool(r[k])
    r['detetado_em'] = _iso(r['detetado_em'])
    return r


def inserir_observacao_auto(obs):
    """Insere UMA versao (um unico INSERT). Levanta ConflitoObservacao se
    (test_id, versao) ja existir. Nunca atualiza nem apaga."""
    if not ENABLED:
        raise RuntimeError('sem base de dados')
    valores = []
    for c in _COLS_OBS_AUTO:
        v = obs.get(c)
        if c in _JSON_OBS_AUTO:
            v = json.dumps(v, ensure_ascii=False, default=str) if v is not None else None
        elif c == 'detetado_em':
            v = _dt(v)
        elif c in _BOOL_OBS_AUTO:
            v = None if v is None else int(bool(v))
        valores.append(v)
    sql = (f"INSERT INTO modelo_observacoes_auto ({', '.join(_COLS_OBS_AUTO)}) "
           f"VALUES ({', '.join('?' * len(_COLS_OBS_AUTO))})")
    try:
        _exec(sql, tuple(valores))
    except Exception:
        existe = _exec("SELECT 1 FROM modelo_observacoes_auto WHERE test_id = ? AND versao = ?",
                       (obs['test_id'], obs['versao']), fetch='one')
        if existe:
            raise ConflitoObservacao(f"{obs['test_id']} ja tem a versao {obs['versao']}")
        raise
    return True


def observacoes_auto_historico(tipo=None, duracao=None):
    """Todas as versoes (inclui substituidas e retiradas), por ordem de teste e versao."""
    if not ENABLED:
        return []
    cond, params = [], []
    if tipo:
        cond.append("modalidade = ?")
        params.append(tipo)
    if duracao is not None:
        cond.append("duracao_s = ?")
        params.append(int(duracao))
    where = ("WHERE " + " AND ".join(cond)) if cond else ""
    rows = _exec(f"""SELECT {', '.join(_COLS_OBS_AUTO)} FROM modelo_observacoes_auto {where}
                     ORDER BY modalidade, duracao_s, data, test_id, versao""",
                 tuple(params), fetch='all') or []
    return [_obs_auto_de_linha(l) for l in rows]


# ── Ajustes do modelo IR (so INSERT) ───────────────────────────────────────

class ConflitoAjusteIR(Exception):
    """A versao de ajuste ja existe: outro pedido gravou o mesmo ajuste entretanto."""


_COLS_IR = ['modalidade', 'duracao_s', 'versao_ajuste', 'ajustado_em', 'origem', 'motivo',
            'estado', 'p0', 'k1', 'k2', 't1', 't2', 'n_obs', 'data_ini', 'data_fim',
            'funcao_objetivo', 'r2', 'rmse', 'convergiu', 'p0_inicial', 'p0_origem',
            'assinatura', 'versao_modelo', 'configuracao', 'metricas', 'identificabilidade',
            'entradas']
_JSON_IR = ('configuracao', 'metricas', 'identificabilidade', 'entradas')


def _ajuste_ir_de_linha(linha):
    r = dict(zip(_COLS_IR, linha))
    for k in ('data_ini', 'data_fim'):
        r[k] = str(r[k])[:10] if r[k] is not None else None
    for k in _JSON_IR:
        v = r[k]
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                v = None
        r[k] = v
    if r['convergiu'] is not None:
        r['convergiu'] = bool(r['convergiu'])
    r['ajustado_em'] = _iso(r['ajustado_em'])
    return r


def inserir_ajuste_ir(aj):
    """Insere UM ajuste (um unico INSERT). Levanta ConflitoAjusteIR se (modalidade, duracao_s,
    versao_ajuste) ja existir. Nunca atualiza nem apaga."""
    if not ENABLED:
        raise RuntimeError('sem base de dados')
    valores = []
    for c in _COLS_IR:
        v = aj.get(c)
        if c in _JSON_IR:
            v = json.dumps(v, ensure_ascii=False, default=str) if v is not None else None
        elif c == 'ajustado_em':
            v = _dt(v)
        elif c == 'convergiu':
            v = None if v is None else int(bool(v))
        valores.append(v)
    sql = (f"INSERT INTO modelo_ir_ajustes ({', '.join(_COLS_IR)}) "
           f"VALUES ({', '.join('?' * len(_COLS_IR))})")
    try:
        _exec(sql, tuple(valores))
    except Exception:
        existe = _exec("SELECT 1 FROM modelo_ir_ajustes WHERE modalidade = ? AND duracao_s = ? "
                       "AND versao_ajuste = ?",
                       (aj['modalidade'], aj['duracao_s'], aj['versao_ajuste']), fetch='one')
        if existe:
            raise ConflitoAjusteIR(f"{aj['modalidade']}:{aj['duracao_s']} ja tem a versao "
                                   f"{aj['versao_ajuste']}")
        raise
    return True


def ajustes_ir_historico(tipo=None, duracao=None):
    """Todos os ajustes (do mais antigo ao mais recente por unidade)."""
    if not ENABLED:
        return []
    cond, params = [], []
    if tipo:
        cond.append("modalidade = ?")
        params.append(tipo)
    if duracao is not None:
        cond.append("duracao_s = ?")
        params.append(int(duracao))
    where = ("WHERE " + " AND ".join(cond)) if cond else ""
    rows = _exec(f"""SELECT {', '.join(_COLS_IR)} FROM modelo_ir_ajustes {where}
                     ORDER BY modalidade, duracao_s, versao_ajuste""",
                 tuple(params), fetch='all') or []
    return [_ajuste_ir_de_linha(l) for l in rows]


# ── Referencias de P0 do IR (so INSERT) ───────────────────────────────────

class ConflitoReferenciaP0(Exception):
    """A versao da referencia ja existe: outro pedido gravou a mesma entretanto."""


_COLS_P0 = ['modalidade', 'duracao_s', 'versao_referencia', 'conhecida_desde', 'valor_p0', 'formulacao',
            'modelo_cp', 'cp_w', 'wp_j', 'cp_data_referencia', 'cp_data_gravacao', 'cp_resultado_ref',
            'parametros', 'assinatura', 'versao_modulo', 'origem']
_JSON_P0 = ('cp_resultado_ref', 'parametros')


def _p0_de_linha(linha):
    r = dict(zip(_COLS_P0, linha))
    r['cp_data_referencia'] = str(r['cp_data_referencia'])[:10] if r['cp_data_referencia'] is not None else None
    for k in _JSON_P0:
        v = r[k]
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                v = None
        r[k] = v
    r['conhecida_desde'] = _iso(r['conhecida_desde'])
    return r


def inserir_referencia_p0(ref):
    """Insere UMA referencia (um unico INSERT). Levanta ConflitoReferenciaP0 se a versao ja existir.
    Nunca atualiza nem apaga."""
    if not ENABLED:
        raise RuntimeError('sem base de dados')
    valores = []
    for c in _COLS_P0:
        v = ref.get(c)
        if c in _JSON_P0:
            v = json.dumps(v, ensure_ascii=False, default=str) if v is not None else None
        elif c == 'conhecida_desde':
            v = _dt(v)
        valores.append(v)
    sql = (f"INSERT INTO modelo_ir_p0_referencias ({', '.join(_COLS_P0)}) "
           f"VALUES ({', '.join('?' * len(_COLS_P0))})")
    try:
        _exec(sql, tuple(valores))
    except Exception:
        existe = _exec("SELECT 1 FROM modelo_ir_p0_referencias WHERE modalidade = ? AND duracao_s = ? "
                       "AND versao_referencia = ?",
                       (ref['modalidade'], ref['duracao_s'], ref['versao_referencia']), fetch='one')
        if existe:
            raise ConflitoReferenciaP0(f"{ref['modalidade']}:{ref['duracao_s']} ja tem a versao "
                                       f"{ref['versao_referencia']}")
        raise
    return True


_COLS_YES = ['test_id', 'regra_versao', 'activity_id', 'modalidade', 'data', 'inicio', 'watts', 'season',
             'origem_classificacao', 'classe_intervalo', 'motivo_decisao', 'referencia_watts', 'registado_em']
_COLS_YES_REV = _COLS_YES[:-1] + ['revisao', 'registado_em']


def gravar_yes_historico(linhas, agora_iso):
    """Grava YES (append-only): `INSERT ... ON CONFLICT DO NOTHING`. Nunca atualiza nem apaga. Devolve o nº de
    linhas enviadas (as que ja existiam para o mesmo test_id e versao sao ignoradas pela base)."""
    if not ENABLED or not linhas:
        return 0
    sql = (f"INSERT INTO modelo_mmp3_yes_historico ({', '.join(_COLS_YES)}) "
           f"VALUES ({', '.join('?' * len(_COLS_YES))}) ON CONFLICT (test_id, regra_versao) DO NOTHING")
    for l in linhas:
        valores = [l.get(c) for c in _COLS_YES[:-1]] + [agora_iso]
        _exec(sql, tuple(valores))
    return len(linhas)


def yes_historico():
    """YES efetivo por teste. Automatico (revisao 0) = primeiro registo da tabela antiga, como antes. Uma
    confirmacao manual (revisao n >= 1, tabela modelo_mmp3_yes_revisoes) PREVALECE sobre o automatico, e a revisao
    mais recente prevalece sobre a anterior. Nenhuma linha e apagada: a decisao original fica na tabela."""
    if not ENABLED:
        return []
    rows = _exec(f"SELECT {', '.join(_COLS_YES)} FROM modelo_mmp3_yes_historico "
                 f"ORDER BY registado_em, test_id", fetch='all') or []
    rev_rows = _exec(f"SELECT {', '.join(_COLS_YES_REV)} FROM modelo_mmp3_yes_revisoes "
                     f"ORDER BY registado_em, test_id", fetch='all') or []
    melhor = {}
    for l in rows:
        r = dict(zip(_COLS_YES, l), revisao=0)
        melhor.setdefault(r['test_id'], r)            # primeiro registado (revisao 0)
    for l in rev_rows:
        r = dict(zip(_COLS_YES_REV, l))
        atual = melhor.get(r['test_id'])
        if atual is None or r['revisao'] > atual['revisao']:
            melhor[r['test_id']] = r                # revisao manual mais recente prevalece
    out = [{k: v for k, v in r.items() if k != 'revisao'} | {'revisao': r['revisao']} for r in melhor.values()]
    return sorted(out, key=lambda r: (r['registado_em'], r['test_id']))


def referencias_p0_historico(tipo=None, duracao=None):
    """Todas as referencias (da mais antiga a mais recente por unidade)."""
    if not ENABLED:
        return []
    cond, params = [], []
    if tipo:
        cond.append("modalidade = ?")
        params.append(tipo)
    if duracao is not None:
        cond.append("duracao_s = ?")
        params.append(int(duracao))
    where = ("WHERE " + " AND ".join(cond)) if cond else ""
    rows = _exec(f"""SELECT {', '.join(_COLS_P0)} FROM modelo_ir_p0_referencias {where}
                     ORDER BY modalidade, duracao_s, versao_referencia""",
                 tuple(params), fetch='all') or []
    return [_p0_de_linha(l) for l in rows]


def ultima_referencia_p0(tipo, duracao):
    """Referencia mais recente de uma unidade, ou None."""
    if not ENABLED:
        return None
    row = _exec(f"""SELECT {', '.join(_COLS_P0)} FROM modelo_ir_p0_referencias
                    WHERE modalidade = ? AND duracao_s = ?
                    ORDER BY versao_referencia DESC LIMIT 1""",
                (tipo, int(duracao)), fetch='one')
    return _p0_de_linha(row) if row else None


def ultimo_ajuste_ir(tipo, duracao):
    """Ajuste mais recente de uma unidade, ou None."""
    if not ENABLED:
        return None
    row = _exec(f"""SELECT {', '.join(_COLS_IR)} FROM modelo_ir_ajustes
                    WHERE modalidade = ? AND duracao_s = ?
                    ORDER BY versao_ajuste DESC LIMIT 1""",
                (tipo, int(duracao)), fetch='one')
    return _ajuste_ir_de_linha(row) if row else None
