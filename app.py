#!/usr/bin/env python3
"""Intervals.icu Dashboard — servidor Flask.

Estrutura:
  app.py          rotas
  config.py       constantes (TYPE_MAP, cores, campos)
  api_client.py   cliente da API + cache + normalizacao
  helpers.py      ActivityProcessor
  tabs/           uma tab por ficheiro
"""

import os
import sys
import logging
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'utils'))

AQUECIMENTO_ERRO = None
try:
    import aquecimento_db as aq_db
    from aquecimento_analyzer import AquecimentoAnalyzer
    AQUECIMENTO_ENABLED = True
except Exception as e:
    aq_db = None
    AquecimentoAnalyzer = None
    AQUECIMENTO_ENABLED = False
    AQUECIMENTO_ERRO = f"{type(e).__name__}: {e}"
    print(f"[AQUECIMENTO] indisponivel -> {AQUECIMENTO_ERRO}")
from flask import jsonify, request, Response
from dotenv import load_dotenv

load_dotenv()

from config import API_KEY, ATHLETE_ID, ANOS_HISTORICO

if not API_KEY:
    print("ERRO: INTERVALS_ICU_API_KEY nao configurada")
    sys.exit(1)

print(f"Config carregada | ATHLETE_ID: {ATHLETE_ID} | historico: {ANOS_HISTORICO} anos")

from flask import Flask
import db
import sync
from datetime import datetime, timedelta
from api_client import (fetch_activities, cache_info, invalidar_cache,
                        fetch_da_api, icu_get)
from tabs import (tab_volume, tab_atividades, tab_detalhe,
                  tab_recordes, tab_pmc, tab_corporal, tab_metabol,
                  tab_cp_model, tab_moxy, tab_recovery, tab_training)

if db.ENABLED:
    db.init_schema()
    try:
        import zonas_potencia
        zonas_potencia.init_schema()
    except Exception as _e:
        print(f"Zonas por potência: tabelas não criadas ({_e})")
    try:
        import fases_propostas
        fases_propostas.init_schema()
    except Exception as _e:
        print(f"Fases propostas: tabela não criada ({_e})")
    print(f"Fonte de dados: {db.DRIVER} (com a API como fallback)")
    try:
        import garmin_sync
        if garmin_sync.iniciar():
            print("Garmin: sincronização de sono e FC de repouso ligada")
    except Exception as _e_g:
        print(f"Garmin: não arrancou ({type(_e_g).__name__}: {_e_g})")
    try:
        import wprime_auto
        if wprime_auto.iniciar():
            print("W′: gravação automática do histórico ligada")
    except Exception as _e_w:
        print(f"W′: gravação automática não arrancou ({type(_e_w).__name__}: {_e_w})")
else:
    print("Fonte de dados: API Intervals.icu (DATABASE_URL nao definida)")

try:
    from config import TYPE_MAP as CFG_MODALIDADES
except Exception:
    CFG_MODALIDADES = {}

def _duracao_atividade(aid):
    """Segundos de uma atividade. Necessario para saber o passo temporal
    dos streams (nao sao 1 Hz)."""
    try:
        import db as _db
        r = _db._exec("""SELECT COALESCE(elapsed_time, moving_time)
                         FROM activities WHERE id = ?""", (str(aid),), fetch='one')
        return float(r[0]) if r and r[0] else None
    except Exception:
        return None


app = Flask(__name__)
app.config['JSON_SORT_KEYS'] = False
logging.getLogger("werkzeug").setLevel(logging.WARNING)


# ── Paginas ───────────────────────────────────────────────────────────────

@app.route('/')
def page_volume():
    return tab_volume.render()


@app.route('/pmc')
def page_pmc():
    return tab_pmc.render()


@app.route('/corporal')
def page_corporal():
    return tab_corporal.render()


@app.route('/metabol')
def page_metabol():
    return tab_metabol.render()


@app.route('/cp-model')
def page_cp_model():
    return tab_cp_model.render()


@app.route('/moxy')
def page_moxy():
    return tab_moxy.render()


@app.route('/recovery')
def page_recovery():
    return tab_recovery.render()


@app.route('/training')
def page_training():
    return tab_training.render()


@app.route('/api/training/contexto')
def api_training_contexto():
    """Contexto fisiológico por modalidade para a aba Training.

    Retorna {status:'ok', modalidades:{bike:{...}, row:{...}, ski:{...}, run:{...}}}.

    Por modalidade, hierarquia:
      P1: VST+MOXY sincronizado com moxy_analyses gravado
          (JOIN vst_conjuntos + vst_results + moxy_analyses com rede_limitador no json_completo)
          Fonte canônica: moxy_vst_historico.db
      P1b: VST+MOXY sincronizado mas sem rede_limitador em moxy_analyses —
           extrai rede_causal do resultado_json do VST
           (resultado_json['rede_causal']['limitador']['sistema'])
      P2: MOXY recente com rede_limitador em moxy_analyses.json_completo
      P3: ausente — mas ainda mostra cards sem PRINCIPAL/SUPLEMENTAR

    Regra especial: MOXY posterior ao VST → usa o mais recente.
    """
    from datetime import datetime, timezone
    import json as _json, traceback as _tb

    _SISTEMA_NOME = {
        'cardiaco': 'Cardíaco', 'cardíaco': 'Cardíaco',
        'periferico': 'Periférico', 'periférico': 'Periférico',
        'respiratorio': 'Respiratório', 'respiratório': 'Respiratório',
        'autonomico': 'Autonómico', 'autonómico': 'Autonómico',
    }
    _SISTEMA_PARA_CHAVE = {
        'cardiaco': 'entrega', 'cardíaco': 'entrega',
        'periferico': 'utilizacao', 'periférico': 'utilizacao',
        'respiratorio': 'respiratorio', 'respiratório': 'respiratorio',
        'autonomico': None, 'autonómico': None,
    }
    _MOD = {'bike': 'Bike', 'row': 'Row', 'ski': 'Ski', 'run': 'Run'}

    def _dias(v):
        if not v: return None
        try:
            d = datetime.fromisoformat(str(v).replace('Z','+00:00'))
            now = datetime.now(timezone.utc)
            if d.tzinfo is None: d = d.replace(tzinfo=timezone.utc)
            return max(0, (now-d).days)
        except: return None

    def _sf(v):
        try: return float(v) if v is not None else None
        except: return None

    def _sistema_de_resultado_json(rjson_str):
        """Extrai sistema da rede causal do resultado_json do vst_conjuntos.

        Tenta várias estruturas possíveis dependendo de quando o resultado
        foi gravado (o formato pode variar entre versões).
        """
        if not rjson_str: return None
        try:
            rj = _json.loads(rjson_str) if isinstance(rjson_str, str) else rjson_str
            # 1. rede_causal.limitador.sistema (formato principal do vst_comparar)
            rc = rj.get('rede_causal') or {}
            lim = rc.get('limitador') or {}
            s = str(lim.get('sistema') or '').lower().strip()
            if s: return s
            # 2. rede_causal.sistema (fallback)
            s = str(rc.get('sistema') or '').lower().strip()
            if s: return s
            # 3. limitador.sistema directo (fallback antigo)
            lim2 = rj.get('limitador') or {}
            s = str(lim2.get('sistema') or '').lower().strip()
            if s: return s
            return None
        except: return None

    def _extrair_pontos_observados(validacao_fisiologica_json_str):
        """Extrai lista de {rpe, watts, fc, zona} de bp1/bp2.intervalos.

        Fonte: validacao_fisiologica_json (VST Dia 2).
        Não mistura Day1 nem extrapola (trava 3).
        Retorna [] se JSON ausente, inválido ou sem intervalos.
        """
        if not validacao_fisiologica_json_str:
            return []
        try:
            vf = (_json.loads(validacao_fisiologica_json_str)
                  if isinstance(validacao_fisiologica_json_str, str)
                  else validacao_fisiologica_json_str)
        except Exception:
            return []

        pontos = []
        # Mapeia cada bp para sua zona fisiológica canónica
        _BP_ZONA = {'bp1': 'z2', 'bp2': 'z3'}  # BP1 = limiar Z1→Z2, BP2 = limiar Z2→Z3
        for bp_key, zona_key in _BP_ZONA.items():
            bp_data = vf.get(bp_key) or {}
            intervalos = bp_data.get('intervalos') or []
            for iv in intervalos:
                rpe   = iv.get('rpe')
                watts = iv.get('potencia_media')
                # usar hr_final como FC preferencial; fallback hr_media
                fc    = iv.get('hr_final') or iv.get('hr_media')
                if rpe is None:
                    continue
                try:
                    rpe_f = float(rpe)
                except (TypeError, ValueError):
                    continue
                # classificação de zona do próprio intervalo quando disponível
                zona_do_iv = None
                pot_class = iv.get('potencia_classificacao', '')
                if pot_class == 'abaixo_BP1':
                    zona_do_iv = 'z1'
                elif pot_class == 'entre_BP1_BP2':
                    zona_do_iv = 'z2'
                elif pot_class == 'acima_BP2':
                    zona_do_iv = 'z3'
                pontos.append({
                    'rpe':   rpe_f,
                    'watts': _sf(watts),
                    'fc':    _sf(fc),
                    'zona':  zona_do_iv or zona_key,
                })
        return pontos

    def _build(fonte, sistema, us_lim, pc_lim,
               moxy_data, moxy_id, vst_id, vst_data,
               bp1_w, bp2_w, bp1_bpm, bp2_bpm,
               validacao_fisiologica_json_str=None):
        s_ = str(sistema or '').lower().strip()
        pontos = _extrair_pontos_observados(validacao_fisiologica_json_str)
        return {
            'fonte': fonte,
            'sistema': s_ or None,
            'limitador_nome': _SISTEMA_NOME.get(s_) if s_ else None,
            'limitador_chave': _SISTEMA_PARA_CHAVE.get(s_) if s_ else None,
            'us_limitador': us_lim, 'pc_limitador': pc_lim,
            'moxy_id': moxy_id, 'moxy_data': str(moxy_data) if moxy_data else None,
            'vst_id': vst_id,   'vst_data':  str(vst_data)  if vst_data  else None,
            'bp1_w': _sf(bp1_w), 'bp2_w': _sf(bp2_w),
            'bp1_bpm': _sf(bp1_bpm), 'bp2_bpm': _sf(bp2_bpm),
            'dias_moxy': _dias(moxy_data), 'dias_vst': _dias(vst_data),
            'pontos_observados': pontos,  # lista de {rpe, watts, fc, zona} — [] se ausente
        }

    def _bpm_referencia(ctx, validacao_json, bp1_w, bp2_w, bp1_bpm_m, bp2_bpm_m,
                        w1_moxy=False, w2_moxy=False):
        """BPM de BP1/BP2 com origem explícita. Regra em utils/training.resolver_bpm_bp:
        FC do mesmo bloco VST dos watts, ou BPM MOXY rotulado como outra sessão."""
        import sys as _sys_bp
        _sys_bp.path.insert(0, 'utils')
        import training as _trb
        b1, o1, ow1 = _trb.resolver_bpm_bp(validacao_json, 'bp1', _sf(bp1_w),
                                           _sf(bp1_bpm_m), w1_moxy)
        b2, o2, ow2 = _trb.resolver_bpm_bp(validacao_json, 'bp2', _sf(bp2_w),
                                           _sf(bp2_bpm_m), w2_moxy)
        ctx.update({'bp1_bpm': _sf(b1), 'bp2_bpm': _sf(b2),
                    'bp1_bpm_origem': o1, 'bp2_bpm_origem': o2,
                    'bp1_w_origem': ow1, 'bp2_w_origem': ow2})
        return ctx

    _AUSENTE = {
        'fonte': 'ausente', 'sistema': None,
        'limitador_nome': None, 'limitador_chave': None,
        'us_limitador': None, 'pc_limitador': None,
        'moxy_id': None, 'moxy_data': None,
        'vst_id': None, 'vst_data': None,
        'bp1_w': None, 'bp2_w': None, 'bp1_bpm': None, 'bp2_bpm': None,
        'dias_moxy': None, 'dias_vst': None,
        'pontos_observados': [],
    }

    try:
        import drive_db_moxy_vst as _mvdb
        from config import TYPE_MAP as _TM
        cn = _mvdb.get_moxy_vst_conn()
        resultado = {}

        # ── Helper: resolve modalidade canônica a partir do sport raw ─────
        def _mod_de_sport(sport_raw):
            if not sport_raw: return None
            return _TM.get(sport_raw) or _TM.get(sport_raw.capitalize())

        for mod_code, mod_nome in _MOD.items():

            # ── P1: VST+MOXY com análise gravada em moxy_analyses ────────
            # Fonte canônica: moxy_vst_historico.db
            # - vst_conjuntos (join key)
            # - vst_results   (resultado_json, validacao_fisiologica_json, analyzed_at, bp1/bp2)
            # - moxy_analyses (json_completo → rede_limitador, us_limitador, pc_limitador)
            # - moxy_activities (sport → TYPE_MAP → modalidade)
            #
            # Modalidade não existe como coluna — resolve via TYPE_MAP[act.sport] em Python.
            #
            # índices: 0=vst_id, 1=moxy_id, 2=analyzed_at(analisado_em),
            #          3=dia1_bp1_w, 4=dia1_bp2_w,
            #          5=resultado_json, 6=validacao_fisiologica_json,
            #          7=rede_limitador, 8=us_limitador, 9=pc_limitador,
            #          10=moxy_data(activity_date), 11=bp1_w, 12=bp2_w,
            #          13=bp1_bpm, 14=bp2_bpm, 15=sport
            _rows_p1 = cn.execute(
                "SELECT vc.vst_activity_id, vc.moxy_activity_id, vr.analyzed_at,"
                " vc.dia1_bp1_w, vc.dia1_bp2_w,"
                " vr.resultado_json, vr.validacao_fisiologica_json,"
                " json_extract(ma.json_completo,'$.rede_limitador') AS rede_limitador,"
                " json_extract(ma.json_completo,'$.us_limitador')  AS us_limitador,"
                " json_extract(ma.json_completo,'$.pc_limitador')  AS pc_limitador,"
                " act.activity_date, vr.bp1_w, vr.bp2_w, vr.bp1_bpm, vr.bp2_bpm,"
                " act.sport"
                " FROM vst_conjuntos vc"
                " JOIN vst_results vr ON vr.vst_conjunto_id = vc.id"
                " AND vr.version = (SELECT MAX(v2.version) FROM vst_results v2"
                "   WHERE v2.vst_conjunto_id = vc.id)"
                " JOIN moxy_analyses ma ON ma.activity_id = vc.moxy_activity_id"
                " AND ma.version = (SELECT MAX(m2.version) FROM moxy_analyses m2"
                "   WHERE m2.activity_id = ma.activity_id)"
                " JOIN moxy_activities act ON act.activity_id = vc.moxy_activity_id"
                " WHERE vc.moxy_activity_id IS NOT NULL"
                " AND json_extract(ma.json_completo,'$.rede_limitador') IS NOT NULL"
                " ORDER BY vr.analyzed_at DESC",
                ()).fetchall()
            vst_com_moxy = next(
                (_r for _r in _rows_p1 if _mod_de_sport(_r[15]) == mod_nome),
                None)

            # ── P1b: VST+MOXY sem json_completo com rede_limitador ───────
            # Usa resultado_json para extrair rede_causal
            vst_sem_moxy = None
            if not vst_com_moxy:
                # índices P1b: 0=vst_id, 1=moxy_id, 2=analyzed_at,
                #              3=dia1_bp1_w, 4=dia1_bp2_w, 5=resultado_json,
                #              6=sport(para TYPE_MAP), 7=bp1_w, 8=bp2_w,
                #              9=bp1_bpm, 10=bp2_bpm, 11=moxy_data,
                #              12=validacao_fisiologica_json
                _all_p1b = cn.execute(
                    "SELECT vc.vst_activity_id, vc.moxy_activity_id, vr.analyzed_at,"
                    " vc.dia1_bp1_w, vc.dia1_bp2_w, vr.resultado_json,"
                    " act.sport, vr.bp1_w, vr.bp2_w, vr.bp1_bpm, vr.bp2_bpm,"
                    " act.activity_date, vr.validacao_fisiologica_json"
                    " FROM vst_conjuntos vc"
                    " JOIN vst_results vr ON vr.vst_conjunto_id = vc.id"
                    " AND vr.version = (SELECT MAX(v2.version) FROM vst_results v2"
                    "   WHERE v2.vst_conjunto_id = vc.id)"
                    " JOIN moxy_activities act ON act.activity_id = vc.moxy_activity_id"
                    " WHERE vc.moxy_activity_id IS NOT NULL"
                    " AND vr.resultado_json IS NOT NULL"
                    " ORDER BY vr.analyzed_at DESC",
                    ()).fetchall()
                for _r in (_all_p1b or []):
                    if _mod_de_sport(_r[6]) == mod_nome:
                        vst_sem_moxy = _r
                        break

            # ── P2: MOXY mais recente desta modalidade ───────────────────
            # Fonte: moxy_analyses + moxy_activities
            # Filtragem por modalidade via TYPE_MAP em Python
            _all_moxy = cn.execute(
                "SELECT ma.activity_id,"
                " json_extract(ma.json_completo,'$.rede_limitador') AS rede_limitador,"
                " json_extract(ma.json_completo,'$.us_limitador')  AS us_limitador,"
                " json_extract(ma.json_completo,'$.pc_limitador')  AS pc_limitador,"
                " act.activity_date, ma.bp1_w, ma.bp2_w, ma.bp1_bpm, ma.bp2_bpm,"
                " act.sport"
                " FROM moxy_analyses ma"
                " JOIN moxy_activities act ON act.activity_id = ma.activity_id"
                " AND ma.version = (SELECT MAX(m2.version) FROM moxy_analyses m2"
                "   WHERE m2.activity_id = ma.activity_id)"
                " WHERE json_extract(ma.json_completo,'$.rede_limitador') IS NOT NULL"
                " ORDER BY act.activity_date DESC",
                ()).fetchall()
            moxy_row = None
            for _r in (_all_moxy or []):
                if _mod_de_sport(_r[9]) == mod_nome:
                    moxy_row = _r
                    break

            # ── Decidir qual fonte usar ───────────────────────────────────
            if vst_com_moxy:
                vst_dt = str(vst_com_moxy[2] or '')
                mxy_dt = str(moxy_row[4] if moxy_row else '')
                # Regra especial: MOXY posterior e sessão diferente → usa MOXY
                # (MOXY não tem validacao_fisiologica_json — pontos_observados=[])
                if moxy_row and mxy_dt > vst_dt and moxy_row[0] != vst_com_moxy[1]:
                    resultado[mod_code] = _build(
                        'moxy', moxy_row[1], moxy_row[2], moxy_row[3],
                        moxy_row[4], moxy_row[0], None, None,
                        moxy_row[5], moxy_row[6], moxy_row[7], moxy_row[8])
                    resultado[mod_code] = _bpm_referencia(
                        resultado[mod_code], None,
                        moxy_row[5], moxy_row[6], moxy_row[7], moxy_row[8],
                        w1_moxy=True, w2_moxy=True)
                else:
                    resultado[mod_code] = _build(
                        'vst', vst_com_moxy[7], vst_com_moxy[8], vst_com_moxy[9],
                        vst_com_moxy[10], vst_com_moxy[1], vst_com_moxy[0], vst_com_moxy[2],
                        vst_com_moxy[11], vst_com_moxy[12], vst_com_moxy[13], vst_com_moxy[14],
                        vst_com_moxy[6])  # validacao_fisiologica_json
                    resultado[mod_code] = _bpm_referencia(
                        resultado[mod_code], vst_com_moxy[6],
                        vst_com_moxy[11], vst_com_moxy[12],
                        vst_com_moxy[13], vst_com_moxy[14])

            elif vst_sem_moxy:
                # P1b: extrair sistema do resultado_json
                sistema = _sistema_de_resultado_json(vst_sem_moxy[5])
                # Se resultado_json não tem rede_causal, calcular em runtime
                # chamando api_moxy_rede(moxy_id) — mesmo que /vst/resultado faz
                if not sistema:
                    try:
                        import api_moxy as _am
                        _rd = _am.api_moxy_rede(vst_sem_moxy[1])
                        _rd = (_rd[0].get_json() if isinstance(_rd, tuple)
                               else _rd.get_json())
                        if _rd and _rd.get('status') == 'ok':
                            lim = (_rd.get('limitador') or {})
                            sistema = str(lim.get('sistema') or '').lower().strip() or None
                    except Exception:
                        pass
                bp1 = _sf(vst_sem_moxy[7]) or _sf(vst_sem_moxy[3])
                bp2 = _sf(vst_sem_moxy[8]) or _sf(vst_sem_moxy[4])
                resultado[mod_code] = _build(
                    'vst', sistema, None, None,
                    vst_sem_moxy[11], vst_sem_moxy[1],
                    vst_sem_moxy[0], vst_sem_moxy[2],
                    bp1, bp2,
                    _sf(vst_sem_moxy[9]), _sf(vst_sem_moxy[10]),
                    vst_sem_moxy[12])  # validacao_fisiologica_json
                # Watts MOXY dia 1 só entram quando o VST não tem o bloco (dia1_bp*_w):
                # nesse caso o BPM MOXY é do mesmo breakpoint e fica coerente.
                resultado[mod_code] = _bpm_referencia(
                    resultado[mod_code], vst_sem_moxy[12], bp1, bp2,
                    _sf(vst_sem_moxy[9]), _sf(vst_sem_moxy[10]),
                    w1_moxy=(_sf(vst_sem_moxy[7]) is None and bp1 is not None),
                    w2_moxy=(_sf(vst_sem_moxy[8]) is None and bp2 is not None))

            elif moxy_row:
                resultado[mod_code] = _build(
                    'moxy', moxy_row[1], moxy_row[2], moxy_row[3],
                    moxy_row[4], moxy_row[0], None, None,
                    moxy_row[5], moxy_row[6], moxy_row[7], moxy_row[8])
                resultado[mod_code] = _bpm_referencia(
                    resultado[mod_code], None,
                    moxy_row[5], moxy_row[6], moxy_row[7], moxy_row[8],
                    w1_moxy=True, w2_moxy=True)
                    # sem validacao_fisiologica_json — pontos_observados=[]
            else:
                resultado[mod_code] = dict(_AUSENTE)

        cn.close()
        return jsonify({'status': 'ok', 'modalidades': resultado})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': _tb.format_exc()}), 500
@app.route('/api/training/executar', methods=['POST'])
def api_training_executar():
    """Ponto de entrada do engine de treinamento.

    Recebe o contexto montado pelo frontend (JSON) e chama
    utils/training.executar(contexto). O engine não acede a DB nem a API.
    """
    import traceback
    try:
        import os
        import training as tr
        tabela_path = os.environ.get(
            'TRAINING_TABELA_PATH',
            os.path.join(os.path.dirname(__file__),
                         'Tabela_Mestre_Training_Engine_V5__1_.xlsx'))
        if not os.path.exists(tabela_path):
            return jsonify({'status': 'erro',
                            'mensagem': f'Tabela não encontrada: {tabela_path}'}), 500
        contexto = request.get_json(force=True, silent=True) or {}
        resultado = tr.executar(contexto, tabela_path)
        return jsonify(resultado)
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/relatorio/<modalidade>')
def page_relatorio(modalidade):
    """Relatorio imprimivel com os dados actuais desta modalidade.

    Devolve HTML com folha de estilo de impressao e chama window.print(),
    que no Chrome abre o dialogo com "Guardar como PDF". Preferi isto a
    gerar o PDF no servidor: nao acrescenta dependencia, o resultado e'
    seleccionavel e pesquisavel, e o utilizador ve o que vai guardar antes
    de guardar.
    """
    from flask import render_template_string
    perfil, _ = perfil_metabolico_dados(modalidade, {})
    ext = limiares_externos_dados(modalidade, {'todas': '1'})
    return render_template_string(
        _RELATORIO_HTML, mod=modalidade, p=perfil or {}, e=ext or {},
        hoje=datetime.now().strftime('%d/%m/%Y'))


_RELATORIO_HTML = """<!DOCTYPE html><html lang="pt"><head><meta charset="utf-8">
<title>Zonas de Treino — {{ mod }}</title><style>
@page { size: A4; margin: 18mm 16mm; }
body { font-family: Georgia, serif; color:#222; line-height:1.45; max-width:180mm;
       margin:0 auto; padding:10mm; }
h1 { font-size:22pt; margin:0 0 2mm 0; }
h2 { font-size:13pt; margin:8mm 0 2mm 0; border-bottom:1px solid #ddd;
     padding-bottom:1mm; }
.sub { color:#666; font-size:9pt; margin:0 0 5mm 0; }
.caixa { background:#f6f6f6; border-left:3px solid #999; padding:3mm 4mm;
         margin:4mm 0; font-size:9.5pt; }
table { width:100%; border-collapse:collapse; font-size:9pt; margin:3mm 0; }
th { background:#333; color:#fff; text-align:left; padding:2mm; font-weight:600; }
td { padding:2mm; border-bottom:1px solid #eee; vertical-align:top; }
tr.verde td:first-child { border-left:4px solid #2e7d32; }
tr.tempo td:first-child { border-left:4px solid #ef6c00; }
tr.vermelho td:first-child { border-left:4px solid #c62828; }
.nota { font-size:8pt; color:#666; margin-top:2mm; }
.imprimir { position:fixed; top:10px; right:10px; padding:8px 16px;
            background:#222; color:#fff; border:0; border-radius:4px;
            cursor:pointer; font-family:sans-serif; }
@media print { .imprimir { display:none; } body { padding:0; } }
</style></head><body>
<button class="imprimir" onclick="window.print()">Guardar como PDF</button>

<h1>Zonas de Treino — {{ mod }}</h1>
<p class="sub">Gerado em {{ hoje }} · dados do próprio atleta, sem valores de
tabela · {{ e.actividades or 0 }} actividades analisadas</p>

{% set a = p.ancoras or {} %}
<div class="caixa">
<b>Âncoras:</b> LT1 {{ a.lt1_w_usado|round(0)|int if a.lt1_w_usado else '?' }} W ·
LT2 {{ a.lt2_w_usado|round(0)|int if a.lt2_w_usado else '?' }} W —
origem: <b>{{ a.origem or 'modelo' }}</b>.
As zonas são ancoradas nestes limiares, não numa FTP fixa.
</div>

<h2>Domínios</h2>
<table><tr><th>Domínio</th><th>Potência</th><th>FC</th><th>O que faz</th><th>% treino</th></tr>
{% for z in p.zonas_tres or [] %}
<tr class="{{ 'verde' if loop.index==1 else 'tempo' if loop.index==2 else 'vermelho' }}">
<td><b>{{ z.zona }}</b></td><td>{{ z.de_w }} – {{ z.ate_w }} W</td>
<td>{% if z.de_bpm or z.ate_bpm %}{{ z.de_bpm or '<' }} – {{ z.ate_bpm or '>' }} bpm{% else %}—{% endif %}</td>
<td>{{ z.o_que_faz }}</td><td>{{ z.pct_treino }}</td></tr>
{% endfor %}</table>

<h2>Tabela completa — 5 zonas</h2>
<table><tr><th>Zona</th><th>Potência</th><th>Sensação</th><th>Respiração</th>
<th>Duração</th><th>% treino</th></tr>
{% for z in p.zonas_semaforo or [] %}
<tr><td><b>{{ z.zona }}</b></td><td>{{ z.de_w }} – {{ z.ate_w }} W</td>
<td>{{ z.sensacao }}</td><td>{{ z.respiracao }}</td>
<td>{{ z.duracao }}</td><td>{{ z.pct_treino }}</td></tr>
{% endfor %}</table>

<h2>De onde vêm os limiares</h2>
<table><tr><th>Limiar</th><th>Un.</th><th>Estimativas</th><th>Intervalo</th>
<th>Consenso</th><th>Modelo</th></tr>
{% for g, c in (e.coerencia_por_grupo or {}).items() %}
{% for k in ['em_watts','em_bpm'] %}{% set b = c.get(k) %}{% if b %}
<tr><td>{% if k=='em_watts' %}<b>{{ c.rotulo }}</b>{% endif %}</td>
<td>{{ b.unidade }}</td>
<td>{% for d in b.detalhe %}{{ d.campo }} {{ d.valor }}{% if not loop.last %} · {% endif %}{% endfor %}</td>
<td>{{ b.min }}–{{ b.max }}</td>
<td><b>{% if b.transicao %}{{ b.transicao.inicio.valor }} → {{ b.transicao.fim.valor }}{% else %}{{ b.consenso.valor or b.mediana }}{% endif %}</b>
{% if b.transicao %}<br><span style="font-size:7.5pt;color:#666;">transição de {{ b.transicao.largura }} {{ b.unidade }}</span>{% endif %}</td>
<td>{% if k=='em_watts' and c.modelo_w %}{{ c.modelo_w|round(0)|int }} W{% endif %}</td></tr>
{% endif %}{% endfor %}{% endfor %}
</table>
<p class="nota">Campos em watts nunca são comparados com campos em bpm: seria
comparar uma medição com uma conversão. Quando os métodos se separam em dois
grupos com mais de 20% entre eles, o consenso é substituído por
início → fim — um limiar não é um ponto, é uma transição com largura.</p>

{% set d = p.diagnostico_curva or {} %}
{% if not d.ok %}
<h2>Diagnóstico pela forma da curva</h2>
<p style="font-size:9pt;">{{ d.motivo }}{% if d.o_que_falta %}. Falta: {{ d.o_que_falta }}{% endif %}</p>
{% endif %}

<h2>Perfil metabólico</h2>
<table><tr><th>Medida</th><th>Valor</th><th>Medida</th><th>Valor</th></tr>
<tr><td>VO₂max</td><td>{{ p.vo2max or '—' }} ml/kg/min</td>
    <td>VLamax</td><td>{{ p.vlamax or '—' }} mmol/L/s</td></tr>
<tr><td>LT1</td><td>{{ (p.limiares or {}).lt1_w or '—' }} W</td>
    <td>LT2</td><td>{{ (p.limiares or {}).lt2_w or '—' }} W</td></tr>
<tr><td>MLSS</td><td>{{ (p.mader or {}).mlss_at_w or '—' }} W</td>
    <td>FatMax</td><td>{{ (p.mader or {}).fatmax_w or '—' }} W</td></tr>
<tr><td>Pvo₂max</td><td>{{ (p.mader or {}).pvo2max_w or '—' }} W</td>
    <td>Utilização fraccional</td><td>{{ (p.mader or {}).fractional_utilization_pct or '—' }} %</td></tr>
<tr><td>Peso</td><td>{{ (p.entradas or {}).peso or '—' }} kg</td>
    <td>MMP usados</td><td>{% for k, v in (p.mmp_usados or {}).items() %}{{ (k|int/60)|round(0)|int }}min {{ v|round(0)|int }}W{% if not loop.last %} · {% endif %}{% endfor %}</td></tr>
</table>
<p class="nota">VLamax é estimado de potências máximas, não medido. Serve para
acompanhar o próprio atleta ao longo do tempo, não como valor absoluto.</p>

</body></html>"""


@app.route('/atividades')
def page_atividades():
    return tab_atividades.render()


@app.route('/activity/<activity_id>')
def page_detalhe(activity_id):
    return tab_detalhe.render(activity_id)


# ── API por tab ───────────────────────────────────────────────────────────

@app.route('/api/volume')
def api_volume():
    return tab_volume.api_data()


@app.route('/api/pmc')
def api_pmc():
    return tab_pmc.api_data()


@app.route('/api/corporal')
def api_corporal():
    return tab_corporal.api_data()


@app.route('/api/metabol')
def api_metabol():
    return tab_metabol.api_data()


@app.route('/api/debug/sheets')
def api_debug_sheets():
    """Estado da ligacao aos Google Sheets e colunas reconhecidas."""
    return tab_pmc.api_sheets_debug()


@app.route('/api/zonas/faixas', methods=['GET', 'POST'])
def api_zonas_faixas():
    """GET: faixas com data de início. POST {modalidade, desde, bp1_w:[de,ate],
    bp2_w:[de,ate], bp1_fc, bp2_fc, origem}: faixa nova (teste novo); só os
    treinos dessa modalidade a partir de 'desde' voltam a ser calculados."""
    import zonas_potencia as zp
    if request.method == 'POST':
        c = request.get_json(silent=True) or {}
        try:
            par = lambda k: tuple((list(c.get(k) or []) + [None, None])[:2])
            zp.adicionar_faixa(c.get('modalidade'), str(c.get('desde') or ''), par('bp1_w'), par('bp2_w'),
                               par('bp1_fc'), par('bp2_fc'), c.get('origem') or '')
        except (ValueError, TypeError) as e:
            return jsonify({'erro': str(e)}), 400
    return jsonify({'faixas': zp.faixas()})


@app.route('/api/zonas/calcular', methods=['POST'])
def api_zonas_calcular():
    """Calcula e grava as zonas por potência de até 40 treinos em falta."""
    import zonas_potencia as zp
    from api_client import icu_get_many
    if not db.ENABLED:
        return jsonify({'erro': 'sem base de dados'}), 503
    return jsonify(zp.calcular_lote(fetch_activities(), icu_get_many, n=40))


@app.route('/api/zonas_testes/backtest')
def api_zonas_testes_backtest():
    """So' leitura: zonas Moxy x VST (potencia e FC) de um lote de atividades.

    ?desde=2026-01-01&ate=2026-12-31&offset=0&n=30 (n no maximo 40)
    &mods=Run (modalidades; por omissao as que tem testes) &bruto=1
    (junta histogramas e intervalos WORK)."""
    import limiares_testes
    from api_client import icu_get_many
    n = max(1, min(40, request.args.get('n', default=30, type=int)))
    return jsonify(limiares_testes.backtest(
        fetch_activities(), request.args.get('desde', '2026-01-01'),
        request.args.get('ate', '2026-12-31'),
        max(0, request.args.get('offset', default=0, type=int)), n,
        icu_get_many,
        mods=[m for m in (request.args.get('mods') or '').split(',') if m] or None,
        bruto=request.args.get('bruto') == '1'))


@app.route('/api/fases_propostas')
def api_fases_propostas():
    """Fases propostas gravadas (sem cache), a versão e a fase desta semana."""
    import fases_propostas as fp
    if not db.ENABLED:
        return jsonify({'erro': 'sem base de dados'}), 503
    return jsonify(fp.estado())


@app.route('/api/fases_propostas/<acao>', methods=['POST'])
def api_fases_propostas_gravar(acao):
    """atual {fase|null}: a partir desta semana (topo do Calendário).
    gravar {fases:[{seg,fase}], versao}: a lista toda (Periodização).
    importar: o plano, só com a lista vazia."""
    import fases_propostas as fp
    if not db.ENABLED:
        return jsonify({'erro': 'sem base de dados'}), 503
    c = request.get_json(silent=True) or {}
    try:
        if acao == 'atual':
            return jsonify(fp.definir_atual(c.get('fase')))
        if acao == 'gravar':
            fases = c.get('fases')
            if not isinstance(fases, list):
                return jsonify({'erro': 'lista de fases em falta'}), 400
            return jsonify(fp.gravar(fases, c.get('versao')))
        if acao == 'importar':
            return jsonify(fp.importar_plano())
    except fp.Conflito as e:
        return jsonify({'erro': str(e), 'conflito': True}), 409
    except ValueError as e:
        return jsonify({'erro': str(e)}), 400
    return jsonify({'erro': 'ação desconhecida'}), 404


@app.route('/api/atividades')
def api_atividades():
    return tab_atividades.api_data()


@app.route('/api/atividades/export.csv', methods=['POST'])
def api_atividades_export_csv():
    return tab_atividades.api_export_csv()


@app.route('/api/atividades/export.zip', methods=['POST'])
def api_atividades_export_zip():
    return tab_atividades.api_export_pacote()


@app.route('/api/activity/<activity_id>/full')
def api_activity_full(activity_id):
    return tab_detalhe.api_full(activity_id)


@app.route('/api/activity/<activity_id>/dfa')
def api_activity_dfa(activity_id):
    return tab_detalhe.api_dfa(activity_id)


@app.route('/api/activity/<activity_id>/reservas')
def api_activity_reservas(activity_id):
    return tab_detalhe.api_reservas(activity_id)


@app.route('/api/activity/<activity_id>/recorde', methods=['POST'])
def api_activity_recorde(activity_id):
    return tab_detalhe.api_recorde(activity_id)


@app.route('/api/activity/<activity_id>/classe', methods=['POST'])
def api_activity_classe(activity_id):
    return tab_detalhe.api_classe_gravar(activity_id)


# ── Debug e servico ───────────────────────────────────────────────────────

@app.route('/api/wprime/historico/preencher')
def api_wprime_historico_preencher():
    return tab_detalhe.api_historico_preencher()


@app.route('/api/wprime/historico/diagnostico')
def api_wprime_historico_diagnostico():
    return tab_detalhe.api_historico_diagnostico()


@app.route('/api/wprime/historico/reconciliar')
def api_wprime_historico_reconciliar():
    return tab_detalhe.api_historico_reconciliar()


@app.route('/api/activity/<activity_id>/debug')
def api_activity_debug(activity_id):
    return tab_detalhe.api_debug(activity_id)


# ── Perfil fisiológico (lag/recovery SmO2/tHb/HR/respiração) ────────────────
#
# Imports feitos DENTRO das funções (lazy) e envolvidos em try/except: se
# fisiologia_worker.py tiver algum problema, só estas 2 rotas falham
# (devolvem erro 500 em JSON) — o resto do dashboard continua de pé.

@app.route('/api/fisiologia/debug/<activity_id>')
def api_fisiologia_debug(activity_id):
    """Mostra, para 1 atividade, como os intervalos foram interpretados:
    resposta bruta da API, classificação WORK/REC calculada pela potência
    (ignora o campo 'type' da API, que pode estar errado), pares
    WORK->REC, e uma simulação do processamento completo (lags/recovery)
    SEM gravar nada no .db.

    Exemplo: /api/fisiologia/debug/i174526190
    """
    try:
        import fisiologia_worker as fw
        return jsonify(fw.debug_dict(activity_id))
    except Exception as e:
        import traceback
        return jsonify({'erro': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/processar')
def api_fisiologia_processar():
    """Processa um lote de atividades (mais recentes -> mais antigas, até
    2024-01-01) e grava em fisiologia_perfil.db no Drive.

    Query params: ?n=5 (max LOTE_WEB_MAX por pedido, evita timeout Railway)
    Exemplo: /api/fisiologia/processar?n=5
    """
    try:
        import fisiologia_worker as fw
        n = int(request.args.get('n', 5))
        n = min(n, fw.LOTE_WEB_MAX)
        resumo = fw.processar_lote(n, retornar_resumo=True)
        return jsonify(resumo)
    except Exception as e:
        import traceback
        return jsonify({'erro': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/status')
def api_fisiologia_status():
    """Quantos intervalos válidos há já, por modalidade — para saber se
    já vale a pena pedir o perfil de cada uma.
    """
    try:
        from tabs import tab_metabol as tm
        return jsonify({'status': 'ok', 'modalidades': tm.modalidades_disponiveis()})
    except Exception as e:
        import traceback
        return jsonify({'erro': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/diagnostico')
def api_fisiologia_diagnostico():
    """Estado da persistência no Google Drive: credenciais, pasta, se o
    ficheiro existe lá, quantas linhas tem o .db local agora mesmo.

    Usa isto quando /api/fisiologia/processar disser "ok" mas a tab
    Metabolismo continuar vazia — revela se o upload para o Drive está
    mesmo a funcionar ou a falhar silenciosamente.
    """
    try:
        import drive_db_fisiologia as ddf
        return jsonify({'status': 'ok', 'diagnostico': ddf.diagnostico()})
    except Exception as e:
        import traceback
        return jsonify({'erro': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/perfil')
def api_fisiologia_perfil():
    """Curva watts -> métrica esperada (HR/SmO2/tHb/respiração/DFA1),
    valor e tempo de resposta/recuperação, por faixas de potência
    calculadas dinamicamente (não fixas) a partir dos dados reais.

    Query params:
      ?modalidade=Row      (obrigatório: Bike, Row, Ski ou Run)
      ?min_n=20             (mínimo de intervalos para calcular, default 20)
      ?n_faixas=4            (quantas faixas de watts, default 4)

    Exemplo: /api/fisiologia/perfil?modalidade=Row
    """
    try:
        from tabs import tab_metabol as tm
        modalidade = request.args.get('modalidade')
        if not modalidade:
            return jsonify({'erro': 'falta o parametro ?modalidade='}), 400
        min_n = int(request.args.get('min_n', 20))
        n_faixas = int(request.args.get('n_faixas', 4))
        resultado = tm.perfil_por_modalidade(modalidade, min_n_total=min_n, n_faixas=n_faixas)
        return jsonify(resultado)
    except Exception as e:
        import traceback
        return jsonify({'erro': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/perfil_grafico')
def api_fisiologia_perfil_grafico():
    """Igual a /api/fisiologia/perfil, mas devolve HTML Plotly pronto a
    embeber: 1 subplot por métrica (HR/SmO2/tHb/Respiração/DFA1), X =
    faixa de watts, linha+banda p25-p75 no esforço, tracejado cinza de
    referência em repouso.

    Query params: iguais a /api/fisiologia/perfil (?modalidade=, ?min_n=,
    ?n_faixas=)

    Exemplo: /api/fisiologia/perfil_grafico?modalidade=Row
    """
    try:
        from tabs import tab_metabol as tm
        modalidade = request.args.get('modalidade')
        if not modalidade:
            return jsonify({'erro': 'falta o parametro ?modalidade='}), 400
        min_n = int(request.args.get('min_n', 20))
        n_faixas = int(request.args.get('n_faixas', 4))

        perfil = tm.perfil_por_modalidade(modalidade, min_n_total=min_n, n_faixas=n_faixas)
        if perfil.get('status') != 'ok':
            return jsonify(perfil), 200  # dados insuficientes -- devolve o motivo, sem gráfico

        fig = tm.grafico_perfil_metabolico(perfil)
        html = fig.to_html(include_plotlyjs='cdn', div_id='perfil-metabolico-chart',
                           config={'responsive': True, 'displayModeBar': False})
        return jsonify({'status': 'ok', 'html': html, 'modalidade': modalidade,
                        'n_intervalos_total': perfil['n_intervalos_total']}), 200
    except Exception as e:
        import traceback
        return jsonify({'erro': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/evolucao')
def api_fisiologia_evolucao():
    """Deriva longitudinal de uma métrica, numa faixa de watts fixa
    (ao contrário do /perfil, aqui a faixa é a que tu pedires, para
    comparares sempre "a mesma pergunta" ao longo do tempo).

    Query params:
      ?modalidade=Row
      ?campo=smo2_medio_work   (ver tab_metabol.TODOS_CAMPOS para a lista)
      ?watts_min=250&watts_max=320
      ?agregacao=mes           (ou 'semana')

    Exemplo:
      /api/fisiologia/evolucao?modalidade=Row&campo=smo2_medio_work&watts_min=250&watts_max=320
    """
    try:
        from tabs import tab_metabol as tm
        modalidade = request.args.get('modalidade')
        campo = request.args.get('campo')
        if not modalidade or not campo:
            return jsonify({'erro': 'faltam parametros ?modalidade= e ?campo='}), 400
        watts_min = request.args.get('watts_min', type=float)
        watts_max = request.args.get('watts_max', type=float)
        agregacao = request.args.get('agregacao', 'mes')
        resultado = tm.evolucao_temporal(modalidade, campo, watts_min, watts_max, agregacao)
        return jsonify(resultado)
    except Exception as e:
        import traceback
        return jsonify({'erro': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/debug/athlete')
def api_debug_athlete():
    return tab_detalhe.api_debug_athlete()


@app.route('/api/cache')
def api_cache():
    return jsonify(cache_info())


@app.route('/api/cache/refresh')
def api_cache_refresh():
    acts = fetch_activities(force=True)
    return jsonify({'status': 'OK', 'count': len(acts or [])})


@app.route('/api/db')
def api_db():
    return jsonify(db.stats())


@app.route('/api/sync')
def api_sync():
    """Sync incremental: actividades + curvas de potencia.

    As curvas vivem numa tabela propria e nao se actualizam sozinhas quando
    chegam sessoes novas, por isso vao no mesmo passo. Sao 4 pedidos (um por
    modalidade), nao um por sessao. Com ?curvas=0 ficam de fora.
    """
    res = sync.sync_activities('incremental')
    invalidar_cache()
    if res.get('ok'):
        try:
            import api_cp
            api_cp.limpar_cache_cp_data()   # curvas novas: o CP a' data pode mudar
        except Exception:
            pass
        try:
            import wprime_auto
            wprime_auto.acordar()     # grava ja' as sessoes novas no historico do W'
        except Exception:
            pass
    if res.get('ok') and request.args.get('curvas') != '0':
        try:
            res['curvas'] = sync.sync_power_curves()
        except Exception as e:
            res['curvas'] = {'ok': False, 'erro': str(e)}
        try:
            # le do JSON ja guardado, nao gasta pedidos
            res['zonas'] = db.extrair_zone_times()
        except Exception as e:
            res['zonas'] = {'ok': False, 'erro': str(e)}
    if res.get('ok') and request.args.get('streams') != '0':
        # Streams das sessoes que ainda nao os tem (as novas e as que ficaram
        # para tras), mais recentes primeiro. Um pedido por sessao, no maximo
        # LIMITE_STREAMS_SYNC por clique; o resto fica para o clique seguinte.
        try:
            res['streams'] = sync.sync_streams_bloco(limite=sync.LIMITE_STREAMS_SYNC)
        except Exception as e:
            res['streams'] = {'ok': False, 'erro': str(e)}
    return jsonify(res)


@app.route('/api/sync/reconciliar')
def api_sync_reconciliar():
    """Reconciliacao direcionada de atividades antigas (tags, interval_summary, icu_ignore_power).

    1 pedido a API para a janela [hoje-dias_fim, hoje-dias_inicio]. Com ?curvas=1 refaz tambem as curvas de potencia
    (sync_power_curves, custo de 4 pedidos). Se algo mudou, volta a correr a deteccao e o IR, como a sincronizacao.
    """
    import modelo_ir_servico as mis_r
    dias_inicio = request.args.get('dias_inicio', 21, type=int)
    dias_fim = request.args.get('dias_fim', 120, type=int)
    res = sync.reconciliar_antigas(dias_inicio, dias_fim)
    if res.get('ok') and request.args.get('curvas') == '1':
        try:
            res['curvas'] = sync.sync_power_curves(anos=max(1, -(-dias_fim // 365)))
        except Exception as e:
            res['curvas'] = {'ok': False, 'erro': str(e)}
    if res.get('ok') and (res.get('alteradas') or res.get('novas') or (res.get('remocao') or {}).get('apagadas')
                          or request.args.get('curvas') == '1'):
        invalidar_cache()
        try:
            import observacoes_auto
            res['observacoes_auto'] = observacoes_auto.atualizar(origem='reconciliacao')
        except Exception as e:
            res['observacoes_auto'] = {'ok': False, 'erro': f'{type(e).__name__}: {e}'}
        try:
            res['modelo_ir'] = mis_r.apos_deteccao(res.get('observacoes_auto'), origem='reconciliacao')
        except Exception as e:
            res['modelo_ir'] = {'ok': False, 'erro': f'{type(e).__name__}: {e}'}
    return jsonify(res)


@app.route('/api/protocolo/divergencias')
def api_protocolo_divergencias():
    """Confirmacoes manuais cujo MMP3 atual difere do valor confirmado (so leitura; nova decisao explicita)."""
    import modelo_ir_servico as mis_d
    import modelo_testes as mt
    import observacoes_auto as oa_d
    try:
        marcos, _fonte = oa_d.obter_marcos()
    except Exception:
        marcos = None
    curvas = db.load_power_curves() or []
    atividades = db.load_activities() or []
    hoje = mt.agora_utc().date().isoformat()
    return jsonify({'status': 'OK', 'divergencias': mis_d.divergencias_yes(
        curvas, atividades, hoje, marcos, db.revisoes_testes_modelo())})


@app.route('/api/sync/full')
def api_sync_full():
    """Sync completo: puxa ANOS_HISTORICO anos. Correr uma vez no inicio."""
    res = sync.sync_activities('full')
    invalidar_cache()
    return jsonify(res)


@app.route('/api/export')
@app.route('/api/export/')
def api_export_indice():
    """Que exportacoes existem."""
    import export
    return jsonify(export.indice())


@app.route('/api/export/<nome>')
def api_export(nome):
    """Descarregar os dados em bruto.

    /api/export/atividades.csv   /api/export/curvas.json?tipo=Bike
    /api/export/tudo.json        todos num so ficheiro
    """
    import export
    import protocolo
    import sheets_client as sheets
    import pmc as _pmc

    base, _, ext = nome.rpartition('.')
    base = base or nome
    ext = (ext or 'csv').lower()
    tipo = request.args.get('tipo')
    resumo = None

    try:
        if base == 'tudo':
            import csv as _csv_mod
            import io as _io

            def _linhas(txt):
                return list(_csv_mod.DictReader(_io.StringIO(txt)))

            # O wellness tem de passar pelo export.wellness(), que junta o
            # formulario com os campos da Intervals.icu (hrvSDNN_icu,
            # readiness_icu, etc). Usar sheets.carregar() directamente
            # trazia so o formulario, e o hrvSDNN nunca chegava a analise.
            wl, cp_, _erros = sheets.carregar()
            try:
                wl = _linhas(export.wellness(sheets))
            except Exception as e:
                print(f'wellness completo falhou, a usar so o formulario: {e}')
                wl = wl or []
            return jsonify({
                'gerado_em': datetime.now().isoformat(),
                'atividades': db.actividades_processadas(),
                'wellness': wl or [],
                'corporal': cp_ or [],
                'curvas': db.load_power_curves(tipo) or [],
                'cp_ajustado': db.cp_por_sessao() or [],
                'testes_maximos': _linhas(
                    export.testes_maximos(db, protocolo)),
            })

        if base == 'curvas':
            texto = export.curvas(db, tipo,
                                  'json' if ext == 'json' else 'longo')
        elif base == 'atividades':
            texto = export.atividades(db)
        elif base == 'wellness':
            texto = export.wellness(sheets)
        elif base == 'corporal':
            texto = export.corporal(sheets)
        elif base == 'testes':
            texto = export.testes_maximos(db, protocolo)
        elif base == 'cp':
            texto = export.cp_ajustado(db)
        elif base == 'serie_diaria':
            texto = export.serie_diaria(_pmc, db, sheets)
        elif base == 'cp_fallback' and ext == 'csv':
            try:
                texto, resumo = export.cp_fallback(db)
            except export.SemDados as e:
                return jsonify({'erro': str(e)}), 503
        elif base == 'cp_aceitas' and ext == 'csv':
            try:
                texto, resumo = export.cp_aceitas(db)
            except export.SemDados as e:
                return jsonify({'erro': str(e)}), 503
        else:
            return jsonify({'erro': f'"{base}" nao existe',
                            **export.indice()}), 404
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'erro': f'{type(e).__name__}: {e}',
                        'traceback': traceback.format_exc()[-1200:]}), 500

    mime = 'application/json' if ext == 'json' else 'text/csv'
    hoje = datetime.now().strftime('%Y%m%d')
    cab = {'Content-Disposition': f'attachment; filename="{base}_{hoje}.{ext}"'}
    if resumo is not None:
        import json as _json
        cab['X-Resumo'] = _json.dumps(resumo, ensure_ascii=True)
    return Response(texto, mimetype=f'{mime}; charset=utf-8', headers=cab)


@app.route('/api/garmin/estado')
def api_garmin_estado():
    """O que já veio do Garmin: dias guardados, últimos valores, erros."""
    import garmin_sync
    return jsonify(garmin_sync.estado())


@app.route('/api/debug/garmin')
def api_debug_garmin():
    """As horas de sono e a FC de repouso do Garmin batem com a folha?

    Lê os últimos `dias` (30 por omissão, até 90) pela Personal API do
    Garmin e compara com 'Horas de Sono' e 'HRR' do formulário. Só lê:
    nada muda de fonte enquanto esta comparação não disser que batem.

    Compara também com o dia anterior do Garmin, para apanhar um
    desfasamento de datas (o sono do Garmin tem a data da manhã).
    """
    import time as _t
    import statistics as st
    import garmin_client as gc
    import garmin_sync
    import sheets_client

    if not gc.tem_chave():
        return jsonify({'erro': 'GARMIN_PERSONAL_API_KEY não definida. '
                                'Cria a chave em Garmin Connect (Personal API '
                                'Key) e põe-na nas variáveis do Railway.'}), 400
    try:
        n = max(1, min(int(request.args.get('dias', 30)), 90))
    except ValueError:
        n = 30
    hoje = datetime.now().date()
    datas = [(hoje - timedelta(days=i)).isoformat() for i in range(n, -1, -1)]

    garmin, erros = {}, {}
    for d in datas:
        r = gc.dia(d)
        garmin[d] = r
        if r['erros']:
            erros[d] = r['erros']
            # chave rejeitada: não vale a pena insistir nos outros dias
            if any('token' in v for v in r['erros'].values()):
                return jsonify({'erro': 'o Garmin recusou a chave',
                                'detalhe': r['erros']}), 502
        _t.sleep(0.3)

    folha = {}
    try:
        # a folha crua: carregar() já traz o Garmin por cima
        w, _e = sheets_client.carregar_wellness()
        folha = {str(x.get('date'))[:10]: x for x in (w or [])}
    except Exception as e:
        erros['folha'] = str(e)[:120]

    def comparar(campo_g, campo_f, desvio, tol):
        pares = []
        for d in datas:
            dg = (datetime.fromisoformat(d).date()
                  + timedelta(days=desvio)).isoformat()
            g = (garmin.get(dg) or {}).get(campo_g)
            f = (folha.get(d) or {}).get(campo_f)
            if isinstance(g, (int, float)) and isinstance(f, (int, float)):
                pares.append((f, g))
        if len(pares) < 5:
            return {'dias_em_comum': len(pares)}
        fs, gs = [p[0] for p in pares], [p[1] for p in pares]
        try:
            r = round(st.correlation(fs, gs), 3)
        except st.StatisticsError:
            r = None
        return {'dias_em_comum': len(pares),
                'media_folha': round(st.mean(fs), 2),
                'media_garmin': round(st.mean(gs), 2),
                'diferenca_media': round(st.mean(g - f for f, g in pares), 2),
                'iguais': sum(1 for f, g in pares if abs(g - f) <= tol),
                'r': r}

    return jsonify({
        'status': 'OK',
        'periodo': {'de': datas[0], 'ate': datas[-1]},
        'dias_com_dado': {
            'sono_h': sum(1 for v in garmin.values() if v['sono_h'] is not None),
            'rhr': sum(1 for v in garmin.values() if v['rhr'] is not None)},
        'sono_h': {'mesmo_dia': comparar('sono_h', 'sleep_hours', 0, 0.5),
                   'garmin_dia_anterior': comparar('sono_h', 'sleep_hours', -1, 0.5)},
        'rhr': {'mesmo_dia': comparar('rhr', 'rhr', 0, 0),
                'garmin_dia_anterior': comparar('rhr', 'rhr', -1, 0)},
        'ultimos_dias': [
            {'data': d, 'garmin_sono': garmin_sync.horas_min(garmin[d]['sono_h']),
             'folha_sono': garmin_sync.horas_min((folha.get(d) or {}).get('sleep_hours')),
             'garmin_rhr': garmin[d]['rhr'],
             'folha_rhr': (folha.get(d) or {}).get('rhr')}
            for d in datas[-10:]],
        'erros': erros,
        'como_ler': ('"iguais" conta os dias em que o Garmin e a folha dão o '
                     'mesmo valor (sono até 0,5 h de diferença, porque a folha '
                     'arredonda à hora). Se "mesmo_dia" tiver r alto e muitos '
                     'iguais, a folha é cópia do Garmin e pode passar a vir de '
                     'lá. Se o "garmin_dia_anterior" bater melhor, as datas '
                     'estão desfasadas um dia.'),
    })


@app.route('/api/debug/garmin-hrv')
def api_debug_garmin_hrv():
    """O Garmin dá HRV ao longo do dia (para o Beta Model / FPCA)?

    ?data=2026-12-18,2026-12-19 (até 7; por omissão os últimos 3 dias).
    Para cada dia: o HRV da noite (quantas leituras, de quando a quando, de
    quantos em quantos minutos) e a série de stress de 24 h. Só lê."""
    import time as _t
    import garmin_client as gc

    if not gc.tem_chave():
        return jsonify({'erro': 'GARMIN_PERSONAL_API_KEY não definida'}), 400
    pedidas = [d.strip() for d in request.args.get('data', '').split(',')
               if d.strip()][:7]
    if not pedidas:
        hoje = datetime.now().date()
        pedidas = [(hoje - timedelta(days=i)).isoformat() for i in (3, 2, 1)]
    try:
        for d in pedidas:
            datetime.strptime(d, '%Y-%m-%d')
    except ValueError:
        return jsonify({'erro': 'data em AAAA-MM-DD'}), 400
    out = []
    for d in pedidas:
        out.append(gc.hrv_intradia(d))
        _t.sleep(1.0)
    return jsonify({'status': 'OK', 'dias': out})


@app.route('/api/debug/garmin-hrv-fit')
def api_debug_garmin_hrv_fit():
    """O "Log HRV" do relógio está a gravar os RR no FIT das actividades?

    ?id=123,456 (até 5 actividades) ou, sem id, as últimas `n` (3 por
    omissão, até 5) dos últimos 14 dias. Baixa o FIT original pela Personal
    API e conta as mensagens de HRV. Só lê; o FIT não é guardado."""
    import time as _t
    import garmin_client as gc

    if not gc.tem_chave():
        return jsonify({'erro': 'GARMIN_PERSONAL_API_KEY não definida'}), 400
    ids = [i.strip() for i in request.args.get('id', '').split(',') if i.strip()][:5]
    if any(not i.isdecimal() for i in ids):
        return jsonify({'erro': 'id numérico'}), 400
    lista = []
    try:
        if not ids:
            try:
                n = max(1, min(int(request.args.get('n', 3)), 5))
            except ValueError:
                n = 3
            hoje = datetime.now().date()
            lista = gc.atividades((hoje - timedelta(days=14)).isoformat(),
                                  hoje.isoformat())[:n]
            ids = [str(a['id']) for a in lista]
    except Exception as e:
        return jsonify({'erro': f'lista de actividades: {e}'}), 502
    info = {str(a['id']): a for a in lista}
    out = []
    for i in ids:
        r = dict(info.get(i, {'id': int(i)}))
        try:
            r.update(gc.hrv_do_fit(gc.fit_original(i)))
        except Exception as e:
            r['erro'] = f'{type(e).__name__}: {e}'
        out.append(r)
        _t.sleep(1.0)
    return jsonify({'status': 'OK', 'atividades': out})


@app.route('/api/garmin-ciq/rr', methods=['POST'])
def api_garmin_ciq_rr():
    """Recebe os RR da app Connect IQ "HRV 24h" (connectiq/hrv_bg)."""
    import garmin_ciq
    if not garmin_ciq.token_ok(request.args.get('token', '')):
        return jsonify({'erro': 'token'}), 403
    corpo = request.get_json(silent=True)
    if not isinstance(corpo, dict):
        return jsonify({'erro': 'JSON'}), 400
    garmin_ciq.criar_tabela()
    # v3: janelas de 3 min calculadas no relógio (app aberta no ecrã)
    if isinstance(corpo.get('janelas'), list):
        garmin_ciq.criar_tabela_janelas()
        garmin_ciq.criar_tabela_fundo()
        gravados, recusados, caixas = 0, 0, 0
        for j in corpo['janelas'][:200]:
            j = j if isinstance(j, dict) else {}
            try:
                if j.get('k') == 'bg':     # bloco do segundo plano (24 h)
                    caixas += garmin_ciq.gravar_fundo(j)
                else:
                    garmin_ciq.gravar_janela(j)
                gravados += 1
            except ValueError:
                recusados += 1
        return jsonify({'ok': True, 'gravados': gravados, 'recusados': recusados,
                        'caixas_fundo': caixas})
    # v2: a app manda um lote da fila do relógio; v1: um pacote só
    if isinstance(corpo.get('pacotes'), list):
        gravados, recusados = 0, 0
        for p in corpo['pacotes'][:100]:
            try:
                garmin_ciq.gravar(p if isinstance(p, dict) else {})
                gravados += 1
            except ValueError:
                recusados += 1
        # 200 mesmo com recusados: um pacote estragado não deve encravar a fila
        return jsonify({'ok': True, 'gravados': gravados, 'recusados': recusados})
    try:
        return jsonify({'ok': True, **garmin_ciq.gravar(corpo)})
    except ValueError as e:
        return jsonify({'erro': str(e)}), 400


@app.route('/api/debug/garmin-ciq')
def api_debug_garmin_ciq():
    """O que a app "HRV 24h" mandou nas últimas `horas` (24 por omissão)."""
    import garmin_ciq
    try:
        h = max(1, min(int(request.args.get('horas', 24)), 24 * 14))
    except ValueError:
        h = 24
    garmin_ciq.criar_tabela()
    return jsonify({'status': 'OK', **garmin_ciq.resumo(h)})


@app.route('/api/debug/garmin-ciq-janelas')
def api_debug_garmin_ciq_janelas():
    """Janelas de 3 min (rMSSD) gravadas com a app "HRV 24h" aberta."""
    import garmin_ciq
    try:
        h = max(1, min(int(request.args.get('horas', 24)), 24 * 14))
    except ValueError:
        h = 24
    garmin_ciq.criar_tabela_janelas()
    com_rr = request.args.get('rr') == '1'   # RR crus do modo teste
    return jsonify({'status': 'OK', **garmin_ciq.resumo_janelas(h, com_rr)})


@app.route('/api/debug/garmin-ciq-fundo')
def api_debug_garmin_ciq_fundo():
    """Stress, FC, Body Battery e respiração a cada 3 min, 24 h, lidos pelo
    segundo plano da app "HRV 24h" (não precisa da app aberta)."""
    import garmin_ciq
    try:
        h = max(1, min(int(request.args.get('horas', 24)), 24 * 14))
    except ValueError:
        h = 24
    garmin_ciq.criar_tabela_fundo()
    return jsonify({'status': 'OK', **garmin_ciq.resumo_fundo(h)})


@app.route('/api/debug/fit-inspecionar', methods=['POST'])
def api_debug_fit_inspecionar():
    """Lê um ficheiro copiado do relógio (corpo do pedido = bytes) e diz que
    mensagens FIT tem. ?nome= só para identificar. Protegido pelo mesmo
    token da app (GARMIN_CIQ_TOKEN). Não guarda nada."""
    import garmin_ciq
    import garmin_client as gc
    if not garmin_ciq.token_ok(request.args.get('token', '')):
        return jsonify({'erro': 'token'}), 403
    dados = request.get_data(cache=False) or b''
    if not dados or len(dados) > 30 * 1024 * 1024:
        return jsonify({'erro': 'ficheiro vazio ou maior que 30 MB'}), 400
    try:
        r = gc.inspecionar_fit(dados)
    except Exception as e:
        r = {'erro': f'{type(e).__name__}: {e}', 'bytes': len(dados),
             'cabecalho_hex': dados[:16].hex()}
    return jsonify({'nome': request.args.get('nome', '')[:200], **r})


@app.route('/api/debug/garmin-calorias')
def api_debug_garmin_calorias():
    """O 'Net', as 'Calorias' e as macros da Consolidado_Comida vêm do Garmin?

    Pega nos últimos `dias` (20 por omissão, até 40) em que a folha tem Net
    ou Calorias e pede ao Garmin o resumo do dia (gasto total, activo, BMR,
    consumidas) e o registo de comida (kcal e macros). Só lê.
    """
    import time as _t
    import statistics as st
    import garmin_client as gc
    import sheets_client

    if not gc.tem_chave():
        return jsonify({'erro': 'GARMIN_PERSONAL_API_KEY não definida'}), 400
    # ?data=2026-12-14,2026-12-13: só o que o Garmin diz nesses dias (até 7),
    # sem a folha, para conferir à mão com a app do Garmin / MyFitnessPal
    pedidas = [d.strip() for d in request.args.get('data', '').split(',')
               if d.strip()][:7]
    if pedidas:
        try:
            for d in pedidas:
                datetime.strptime(d, '%Y-%m-%d')
        except ValueError:
            return jsonify({'erro': 'data em AAAA-MM-DD'}), 400
        out = []
        for d in pedidas:
            out.append(gc.calorias(d))
            _t.sleep(1.0)
        return jsonify({'status': 'OK', 'dias': out})

    try:
        n = max(1, min(int(request.args.get('dias', 20)), 40))
    except ValueError:
        n = 20
    folha, err = sheets_client.carregar_corporal()
    if err:
        return jsonify({'erro': f'folha: {err}'}), 502
    folha = [r for r in folha
             if r.get('net') is not None or r.get('calorias') is not None][-n:]

    garmin, erros = {}, {}
    for r in folha:
        g = gc.calorias(r['date'])
        garmin[r['date']] = g
        if g['erros']:
            erros[r['date']] = g['erros']
            if any('429' in v or 'token' in v for v in g['erros'].values()):
                break
        _t.sleep(1.0)

    def comparar(col_folha, campo_garmin, tol):
        pares = [(r[col_folha], garmin[r['date']].get(campo_garmin))
                 for r in folha if r['date'] in garmin
                 and isinstance(r.get(col_folha), (int, float))
                 and isinstance(garmin[r['date']].get(campo_garmin), (int, float))]
        if len(pares) < 3:
            return {'dias_em_comum': len(pares)}
        fs, gs_ = [p[0] for p in pares], [p[1] for p in pares]
        try:
            r = round(st.correlation(fs, gs_), 3)
        except st.StatisticsError:
            r = None
        return {'dias_em_comum': len(pares),
                'media_folha': round(st.mean(fs), 1),
                'media_garmin': round(st.mean(gs_), 1),
                'diferenca_media': round(st.mean(g - f for f, g in pares), 1),
                'iguais': sum(1 for f, g in pares if abs(g - f) <= tol),
                'r': r}

    return jsonify({
        'status': 'OK',
        'periodo': {'de': folha[0]['date'] if folha else None,
                    'ate': folha[-1]['date'] if folha else None},
        'net': {'vs_gasto_total': comparar('net', 'total', 5),
                'vs_ativa': comparar('net', 'ativa', 5),
                'vs_consumidas_resumo': comparar('net', 'consumidas', 5)},
        'calorias': {'vs_registo_comida': comparar('calorias', 'comida_kcal', 5),
                     'vs_consumidas_resumo': comparar('calorias', 'consumidas', 5)},
        'macros': {'carb': comparar('carb', 'comida_carb', 1),
                   'ptn': comparar('ptn', 'comida_ptn', 1),
                   'fat': comparar('fat', 'comida_fat', 1)},
        'ultimos_dias': [
            {'data': r['date'], 'folha_net': r.get('net'),
             'folha_calorias': r.get('calorias'),
             **{k: v for k, v in garmin.get(r['date'], {}).items()
                if k not in ('data', 'erros')}}
            for r in folha[-8:]],
        'erros': erros,
        'como_ler': ('"iguais" = dias com diferença até 5 kcal (1 g nas '
                     'macros). O par com r perto de 1 e muitos iguais diz de '
                     'onde vem a coluna da folha.'),
    })


@app.route('/api/debug/wellness-icu')
def api_debug_wellness_icu():
    """O wellness da Intervals.icu traz o HRV nocturno do Garmin?

    A Intervals.icu sincroniza do Garmin Connect e guarda os campos em
    /athlete/{id}/wellness. Se o teu relogio grava HRV nocturno e a
    sincronizacao esta ligada, o campo `hrv` vem de la — e nesse caso nao
    e preciso ir buscar nada a mao.

    Este endpoint compara: quantos dias tem hrv, desde quando, e como se
    relaciona com o que tens no formulario.
    """
    from api_client import icu_get, athlete_id_real
    import sheets_client

    aid = athlete_id_real()
    oldest = request.args.get('oldest', '2023-01-01')
    dados, err = icu_get(f'/athlete/{aid}/wellness',
                         params={'oldest': oldest,
                                 'newest': datetime.now().strftime('%Y-%m-%d')})
    if err:
        return jsonify({'erro': err}), 502
    if not isinstance(dados, list):
        return jsonify({'erro': 'resposta inesperada',
                        'tipo': str(type(dados))}), 502

    campos = ['hrv', 'hrvSDNN', 'restingHR', 'sleepSecs', 'sleepScore',
              'sleepQuality', 'avgSleepingHR', 'readiness', 'respiration',
              'spO2', 'baevskySI', 'steps', 'weight', 'bodyFat',
              'kcalConsumed', 'carbohydrates', 'protein', 'fatTotal']
    resumo = {}
    for c in campos:
        vals = [(d.get('id'), d.get(c)) for d in dados
                if isinstance(d.get(c), (int, float))]
        if not vals:
            resumo[c] = {'n': 0}
            continue
        datas = sorted(v[0] for v in vals)
        nums = [v[1] for v in vals]
        resumo[c] = {
            'n': len(vals), 'primeiro': datas[0], 'ultimo': datas[-1],
            'media': round(sum(nums) / len(nums), 2),
            'min': round(min(nums), 2), 'max': round(max(nums), 2)}

    # cruzar com o formulario, para ver se sao a mesma medicao
    comparacao = None
    try:
        w, _c, _e = sheets_client.carregar()
        form = {x['date']: x.get('hrv') for x in (w or [])
                if isinstance(x.get('hrv'), (int, float))}
        pares = [(d.get('hrv'), form.get(d.get('id'))) for d in dados
                 if isinstance(d.get('hrv'), (int, float))
                 and isinstance(form.get(d.get('id')), (int, float))]
        if len(pares) >= 20:
            import statistics as st
            xs = [p[0] for p in pares]
            ys = [p[1] for p in pares]
            mx, my = st.mean(xs), st.mean(ys)
            num = sum((a - mx) * (b - my) for a, b in pares)
            den = (sum((a - mx) ** 2 for a in xs)
                   * sum((b - my) ** 2 for b in ys)) ** 0.5
            r = num / den if den else None
            comparacao = {
                'dias_em_comum': len(pares),
                'media_intervals': round(mx, 2),
                'media_formulario': round(my, 2),
                'diferenca': round(mx - my, 2),
                'r': round(r, 4) if r else None,
                'leitura': (
                    'praticamente a mesma medicao — o teu formulario e a '
                    'fonte' if r and r > 0.95 else
                    'muito parecidas mas nao identicas' if r and r > 0.85 else
                    'medicoes DIFERENTES — o hrv da Intervals.icu pode vir do '
                    'Garmin, o que seria exactamente o que procuramos')}
    except Exception as e:
        comparacao = {'erro': str(e)}

    return jsonify({
        'status': 'OK', 'athlete': aid,
        'registos': len(dados),
        'periodo': {'de': oldest, 'ate': datetime.now().strftime('%Y-%m-%d')},
        'campos': resumo,
        'comparacao_com_formulario': comparacao,
        'como_ler': (
            'Se `hrv` tiver muitos dias E a comparacao disser "medicoes '
            'diferentes", entao a Intervals.icu ja traz o HRV do Garmin e '
            'podemos usa-lo directamente, sem o script do Colab. Se `hrv` '
            'vier vazio, e preciso ligar a sincronizacao Garmin -> '
            'Intervals.icu nas definicoes da Intervals.icu.'),
    })


_cache_ignore_power = {'t': None, 'mapa': None}
TTL_IGNORE_POWER = 300    # segundos; evita reler activities.raw a cada pedido


def _mapa_ignore_power():
    """{activity_id: True|False|None} lido de activities.raw (so leitura, sem
    chamadas externas). None se as atividades nao estiverem disponiveis; nesse
    caso a elegibilidade fica 'desconhecida' e nada e excluido."""
    import time
    agora = time.monotonic()
    c = _cache_ignore_power
    if c['t'] is not None and agora - c['t'] < TTL_IGNORE_POWER:
        return c['mapa']
    try:
        import protocolo
        atividades = db.load_activities()
        mapa = protocolo.mapa_ignore_power(atividades)
        elig = _mapa_elegibilidade_estimador(atividades) if atividades is not None else None
    except Exception:
        import traceback
        traceback.print_exc()
        return None
    c['t'], c['mapa'] = (agora, mapa) if mapa is not None else (None, None)
    c['elig'] = elig            # mesma leitura, mesma validade da cache (so aditivo)
    return mapa


def _mapa_elegibilidade_estimador(atividades):
    """{activity_id: elegibilidade que o ESTIMADOR aplica} (modelo_estimador, regra
    canonica: icu_ignore_power e ignore_parts). Uma passagem sobre as atividades."""
    import modelo_estimador as me
    grupos = {}
    for a in atividades or []:
        if isinstance(a, dict) and a.get('id') is not None:
            grupos.setdefault(a['id'], []).append(a)
    return {aid: me.elegibilidade_aprendizagem(aid, g) for aid, g in grupos.items()}


def _elegibilidade_estimador():
    """callable(activity_id) -> elegibilidade do estimador, com a mesma cache TTL."""
    import modelo_estimador as me
    _mapa_ignore_power()                       # renova a cache se preciso
    elig = _cache_ignore_power.get('elig')

    def para(aid):
        if elig is None:                       # atividades indisponiveis
            return me.elegibilidade_aprendizagem(aid, None)
        return elig.get(aid) or me.elegibilidade_aprendizagem(aid, [])
    return para


@app.route('/api/protocolo')
def api_protocolo():
    """Testes maximos detectados e quais estao em atraso.

    ?tipo=Bike   filtra por modalidade
    """
    import protocolo
    curvas = db.load_power_curves(request.args.get('tipo') or None)
    det = protocolo.detectar_testes(curvas or [])
    # elegibilidade para calibracao: so anotacao, a deteccao nao muda
    try:
        det_anot = protocolo.anotar_elegibilidade(det, _mapa_ignore_power())
    except Exception:
        import traceback
        traceback.print_exc()
        det_anot = det        # sem anotacao; a deteccao e as sugestoes seguem
    cobertura = protocolo.cobertura(det)
    # suficiencia por modalidade: chave aditiva dentro de 'cobertura' (as
    # chaves de cobertura() e as do topo da resposta mantem-se). Uma falha
    # aqui nao deve derrubar o resto da resposta.
    try:
        cobertura['suficiencia'] = protocolo.suficiencia_por_modalidade(det_anot, curvas or [])
    except Exception as e:
        import traceback
        traceback.print_exc()
        cobertura['suficiencia'] = {'erro': f'{type(e).__name__}: {e}'}
    return jsonify({
        'status': 'OK',
        'cobertura': cobertura,
        'sugestoes': protocolo.sugerir(det),
        'robustez': protocolo.robustez(det),
        # so os recentes na resposta: a lista completa pode ter centenas
        'detectados': {m: {s: {k: v for k, v in d.items() if k != 'testes'}
                           for s, d in durs.items()}
                       for m, durs in det_anot.items()},
        'como_funciona': (
            f'Uma sessao conta como teste quando o esforco numa duracao chega '
            f'a {int(protocolo.LIMIAR_ESFORCO*100)}% do teu melhor dos ultimos '
            f'{protocolo.JANELA_MELHOR} dias. Nao e preciso marcar nada.'),
    })


# ── Registo de testes de performance (Fase 1 do modelo progressivo) ─────────
# Regista/consulta quais esforcos detetados o utilizador confirma ou rejeita como
# testes. Nao calibra, nao estima e nao altera nenhum resultado do PMC: nada
# neste bloco e lido por pmc.py, calibracao.py, ftlm.py ou fmt.py.
# Contrato: modelo_testes.py e docs/modelo_testes_contrato.md.
_AVISO_REGISTO = ('Registar um teste so guarda o registo e o historico. Nao calibra '
                  'nem atualiza o modelo de performance nesta fase.')


def _erro_registo(status, mensagem, campo=None):
    corpo = {'status': 'erro', 'mensagem': mensagem}
    if campo:
        corpo['campo'] = campo
    return jsonify(corpo), status


def _filtros_registo(com_pendente, duracoes_extra=()):
    """(filtros, None) ou (None, resposta_de_erro) a partir da query string.
    duracoes_extra: duracoes validas alem de mt.DURACOES (o IR aceita 180 s = MMP3)."""
    import modelo_testes as mt
    tipo = request.args.get('tipo') or None
    if tipo is not None and tipo not in mt.MODALIDADES:
        return None, _erro_registo(400, f'tipo invalido (use {", ".join(mt.MODALIDADES)})', 'tipo')
    duracao = request.args.get('duracao')
    if duracao is not None and duracao != '':
        try:
            duracao = int(duracao)
        except ValueError:
            duracao = None
        validas = tuple(sorted(set(mt.DURACOES) | set(duracoes_extra)))
        if duracao not in validas:
            return None, _erro_registo(
                400, f'duracao invalida (use {", ".join(map(str, validas))})', 'duracao')
    else:
        duracao = None
    estado = request.args.get('estado') or None
    validos = mt.ESTADOS_CONSULTA if com_pendente else mt.ESTADOS_GRAVADOS
    if estado is not None and estado not in validos:
        return None, _erro_registo(400, f'estado invalido (use {", ".join(validos)})', 'estado')
    return {'tipo': tipo, 'duracao': duracao, 'estado': estado}, None


def _deteccao_atual(tipo, fresco=False):
    """(deteccao anotada, curvas, atividades). fresco=True ignora a cache de
    elegibilidade: uma decisao usa sempre a elegibilidade do momento."""
    import protocolo
    curvas = db.load_power_curves(tipo) or []
    det = protocolo.detectar_testes(curvas)
    atividades = None
    if fresco:
        try:
            atividades = db.load_activities()
        except Exception:
            import traceback
            traceback.print_exc()
        mapa = protocolo.mapa_ignore_power(atividades)
    else:
        mapa = _mapa_ignore_power()
    return protocolo.anotar_elegibilidade(det, mapa), curvas, atividades


@app.route('/api/protocolo/candidatos')
def api_protocolo_candidatos():
    """Esforcos detetados com elegibilidade e estado no registo.

    ?tipo=Bike ?duracao=1200 ?estado=pendente|confirmado|rejeitado
    'pendente' = detetado e sem decisao do utilizador sobre a VERSAO ATUAL do valor:
    sem revisao, ou com watts diferentes dos da ultima revisao (valor atualizado;
    a decisao anterior fica no historico). Nada e gravado por omissao.
    """
    import modelo_testes as mt
    filtros, erro = _filtros_registo(com_pendente=True)
    if erro:
        return erro
    det_anot, _curvas, _ = _deteccao_atual(filtros['tipo'])
    atuais_lista = db.testes_modelo_atuais()
    atuais = {r['test_id']: r for r in atuais_lista}
    cands = mt.candidatos_com_estado(det_anot, atuais, filtros, _elegibilidade_estimador(),
                                     db.revisoes_testes_modelo())
    return jsonify({
        'status': 'OK', 'persistencia': bool(db.ENABLED),
        'contrato_versao': mt.VERSAO_CONTRATO,
        'n': len(cands), 'candidatos': cands,
        'resumo_registo': mt.resumo_registo(atuais_lista),
        'resumo_pendencias': mt.resumo_pendencias(cands),
        'aviso': _AVISO_REGISTO,
    })


@app.route('/api/protocolo/testes')
def api_protocolo_testes():
    """Testes registados (estado atual = ultima revisao).

    ?tipo=Bike ?duracao=1200 ?estado=confirmado|rejeitado
    'situacao_dados' compara os watts registados com a curva atual (informativo).
    """
    import modelo_testes as mt
    filtros, erro = _filtros_registo(com_pendente=False)
    if erro:
        return erro
    testes = db.testes_modelo_atuais(filtros['tipo'], filtros['duracao'], filtros['estado'])
    por_id = {c['activity_id']: c for c in (db.load_power_curves(filtros['tipo']) or [])}
    for t in testes:
        t['situacao_dados'] = mt.situacao_dados(t, por_id)
    return jsonify({'status': 'OK', 'persistencia': bool(db.ENABLED),
                    'contrato_versao': mt.VERSAO_CONTRATO,
                    'n': len(testes), 'testes': testes, 'aviso': _AVISO_REGISTO})


@app.route('/api/protocolo/testes/historico')
def api_protocolo_testes_historico():
    """Todas as revisoes (confirmacoes, rejeicoes, invalidacoes), mais antigas primeiro.

    ?test_id=Bike:1200:i123 ?tipo=Bike ?duracao=1200
    """
    import modelo_testes as mt
    filtros, erro = _filtros_registo(com_pendente=False)
    if erro:
        return erro
    revs = db.revisoes_testes_modelo(request.args.get('test_id') or None,
                                     filtros['tipo'], filtros['duracao'])
    if filtros['estado']:
        revs = [r for r in revs if r['estado'] == filtros['estado']]
    return jsonify({'status': 'OK', 'persistencia': bool(db.ENABLED),
                    'contrato_versao': mt.VERSAO_CONTRATO,
                    'n': len(revs), 'revisoes': revs})


def _candidatos_de_observacoes_auto(pedido, atividades):
    """Observacoes automaticas ATUAIS deste teste, na forma de candidato do registo, para
    permitir a sua exclusao (ou reinclusao) manual mesmo quando o protocolo 'recente' nao as
    detetaria (ex.: maximo de season abaixo do all-time). Elegibilidade do REGISTO
    (icu_ignore_power), a mesma regra de sempre."""
    import modelo_observacoes_auto as moa
    import modelo_testes as mt
    import protocolo
    tid = mt.id_teste(pedido['modalidade'], pedido['duracao_s'], pedido['activity_id'])
    hist = db.observacoes_auto_historico(pedido['modalidade'], pedido['duracao_s'])
    atuais = [o for o in moa.atuais([r for r in hist if r['test_id'] == tid])]
    if not atuais:
        return []
    mapa = protocolo.mapa_ignore_power(atividades)
    out = []
    for o in atuais:
        est, motivo = protocolo._estado_elegibilidade(o['activity_id'], mapa)
        out.append({'test_id': o['test_id'], 'modalidade': o['modalidade'],
                    'duracao_s': o['duracao_s'], 'activity_id': o['activity_id'],
                    'data': o['data'], 'watts': o['watts'],
                    'pct_do_melhor': o['pct_da_referencia'],
                    'melhor_recente': o['referencia_watts'],
                    'referencia_tipo': o['referencia_tipo'],
                    'elegibilidade': est, 'motivo_elegibilidade': motivo})
    return out


@app.route('/api/protocolo/testes/decisao', methods=['POST'])
def api_protocolo_testes_decisao():
    """Confirma ou rejeita um candidato detetado (acao explicita).

    Corpo JSON (Content-Type: application/json):
      modalidade, duracao_s, activity_id, decisao ('confirmar'|'rejeitar'),
      motivo (obrigatorio), confirmacao_explicita (true, obrigatorio),
      aceita_elegibilidade_desconhecida (so para elegibilidade desconhecida),
      metodo_confirmacao ('manual'), origem_registo, responsavel (opcionais).
    """
    import modelo_testes as mt
    import modelo_ir_servico as mis
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados: o registo nao pode ser gravado')
    if not request.is_json:
        return _erro_registo(415, 'Content-Type application/json obrigatorio')
    try:
        pedido = mt.validar_pedido(request.get_json(silent=True))
        tid = mt.id_teste(pedido['modalidade'], pedido['duracao_s'], pedido['activity_id'])
        mmp3 = pedido['duracao_s'] == mis.DURACAO_IR
        if mmp3:
            # candidatos MMP3 de 180 s: a MESMA identificacao do IR (mmp3.avaliar_esforcos), sem outro calculo
            atividades = db.load_activities()
            curvas_mmp3 = db.load_power_curves() or []
            try:
                import observacoes_auto as oa
                marcos_mmp3, _fonte = oa.obter_marcos()
            except Exception:
                marcos_mmp3 = None
            det_anot = {}
            adicionais = mis.candidatos_mmp3(curvas_mmp3, atividades or [], mt.agora_utc().date().isoformat(),
                                             marcos_mmp3, db.revisoes_testes_modelo(), pedido['modalidade'])
        else:
            det_anot, _curvas, atividades = _deteccao_atual(pedido['modalidade'], fresco=True)
            adicionais = _candidatos_de_observacoes_auto(pedido, atividades)
        ultima = db.ultima_revisao_teste(tid)
        rev = mt.decidir(pedido, det_anot, ultima, mt.agora_utc(),
                         mt.hora_local_da_atividade(atividades, pedido['activity_id']),
                         adicionais=adicionais)
        if rev is None:
            # repeticao sem alteracao: se a confirmacao ja existe mas a sua linha YES falta, repara-a (idempotente)
            reparado = 0
            if mmp3 and pedido['decisao'] == 'confirmar':
                try:
                    reparado = mis.garantir_yes_confirmacao(tid, curvas_mmp3, atividades or [],
                                                            mt.agora_utc().date().isoformat(), marcos_mmp3,
                                                            db.revisoes_testes_modelo())
                except Exception as e:
                    reparado = f'erro: {type(e).__name__}: {e}'
            return jsonify({'status': 'OK', 'alterado': False, 'teste': ultima,
                            'mensagem': 'Sem alteracao: o teste ja esta neste estado.',
                            'yes_reparado': reparado, 'aviso': _AVISO_REGISTO})
        recalibracao = None
        if mmp3 and rev['estado'] == mt.ESTADO_CONFIRMADO:
            # revisao + linha YES na MESMA transacao (tudo ou nada). A linha e calculada antes de gravar.
            linhas = mis.linhas_yes_confirmacao(rev, curvas_mmp3, atividades or [],
                                                mt.agora_utc().date().isoformat(), marcos_mmp3,
                                                db.revisoes_testes_modelo())
            db.confirmar_revisao_e_yes(rev, linhas)
        else:
            db.inserir_revisao_teste(rev)
        if mmp3:
            # a confirmacao/rejeicao entra no IR de imediato (idempotente; nunca levanta)
            try:
                recalibracao = mis.recalibrar(origem='confirmacao_manual')
                mis.registar_sombra(recalibracao, 'confirmacao_manual')   # modo sombra: so regista, nunca promove
            except Exception as e:
                recalibracao = {'ok': False, 'erro': f'{type(e).__name__}: {e}'}
        return jsonify({'status': 'OK', 'alterado': True,
                        'teste': db.ultima_revisao_teste(tid), 'recalibracao': recalibracao,
                        'aviso': _AVISO_REGISTO})
    except mt.ErroContrato as e:
        return _erro_registo(e.status, e.mensagem, e.campo)
    except db.ConflitoRevisao as e:
        return _erro_registo(409, str(e))
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')


# ── Observacoes MMP detetadas automaticamente (substitui a confirmacao individual) ──
# A deteccao regista versoes em modelo_observacoes_auto (so INSERT) depois de cada
# sincronizacao de curvas. Estimador e validacao usam estas observacoes quando elegiveis; as
# decisoes manuais (/api/protocolo/testes/decisao) ficam como sobreposicao OPCIONAL de exclusao.
_AVISO_AUTO = ('Deteccao automatica experimental: um esforco perto de um maximo (recente, season '
               'ou all-time) e detetado e, se cientificamente elegivel, entra no estimador e na '
               'validacao sem confirmacao individual. Detetar nao e validar o modelo, e o maximo '
               'de uma curva nao e um teste laboratorial ou padronizado.')


def _fonte_arg():
    """('automatica'|'confirmacao_manual', None) ou (None, resposta_de_erro)."""
    fonte = request.args.get('fonte') or 'automatica'
    if fonte not in ('automatica', 'confirmacao_manual'):
        return None, _erro_registo(400, 'fonte invalida (use automatica ou confirmacao_manual)',
                                   'fonte')
    return fonte, None


@app.route('/api/protocolo/observacoes-auto')
def api_protocolo_observacoes_auto():
    """Observacoes automaticas ATUAIS, com referencia usada, elegibilidade e exclusao.

    ?tipo=Bike ?duracao=300 ?incluida=sim|nao. So leitura: nao grava nem chama a API externa.
    """
    import observacoes_auto as oa
    filtros, erro = _filtros_registo(com_pendente=False)
    if erro:
        return erro
    incluida = request.args.get('incluida') or None
    if incluida not in (None, 'sim', 'nao'):
        return _erro_registo(400, 'incluida invalida (use sim ou nao)', 'incluida')
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    try:
        v = oa.vista(filtros['tipo'], filtros['duracao'], incluida)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    return jsonify({'status': 'OK', 'experimental': True, 'n': len(v['itens']),
                    'observacoes': v['itens'], 'resumo': v['resumo'],
                    'n_versoes_substituidas': v['n_versoes_substituidas'],
                    'n_retiradas': v['n_retiradas'],
                    'ultima_atualizacao': v['ultima_atualizacao'],
                    'historico_temporal': v['historico_temporal'],
                    'criterio': v['criterio_ultimo'],
                    'limitacoes': list(oa.LIMITACOES), 'aviso': _AVISO_AUTO})


@app.route('/api/protocolo/observacoes-auto/historico')
def api_protocolo_observacoes_auto_historico():
    """Todas as versoes (atuais, substituidas e retiradas), para auditoria."""
    import modelo_observacoes_auto as moa
    filtros, erro = _filtros_registo(com_pendente=False)
    if erro:
        return erro
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    hist = db.observacoes_auto_historico()
    linhas = [{**r, 'estado_versao': moa.estado_versao(r, hist)} for r in hist
              if (not filtros['tipo'] or r['modalidade'] == filtros['tipo'])
              and (filtros['duracao'] is None or r['duracao_s'] == filtros['duracao'])
              and (not request.args.get('test_id') or r['test_id'] == request.args['test_id'])]
    return jsonify({'status': 'OK', 'n': len(linhas), 'versoes': linhas})


@app.route('/api/protocolo/observacoes-auto/atualizar', methods=['POST'])
def api_protocolo_observacoes_auto_atualizar():
    """Corre a deteccao sobre as curvas ja sincronizadas e regista versoes novas.

    Idempotente. Nao sincroniza curvas. Pode pedir as fronteiras de season ao calendario
    (cache de 1 h); sem elas usa SEASON_INICIO_MES.
    """
    import observacoes_auto as oa
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    try:
        res = oa.atualizar(origem='manual')
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    import modelo_ir_servico as mis
    res['modelo_ir'] = mis.apos_deteccao(res, origem='manual')   # so recalibra o que mudou
    return jsonify({'status': 'OK' if res.get('ok') else 'erro', **res}), (200 if res.get('ok') else 409)


# ── Fase 2 do modelo progressivo: estimador EXPERIMENTAL (so leitura) ─────────
_AVISO_ESTIMADOR = ('Experimental e nao validado preditivamente (Fase 3). Nao altera '
                    'PMC, CTL, ATL, TSB, CTLgamma, FMT, homeostatico nem ancora. '
                    'Calculado de novo a cada pedido; nada e gravado.')


@app.route('/api/modelo/estimador')
def api_modelo_estimador():
    """Nivel estimado por modalidade x duracao, so com testes confirmados e elegiveis.

    ?tipo=Bike ?duracao=300 ?ate=YYYY-MM-DD (por omissao, hoje em UTC).
    So le (historico do registo, atividades, curvas); nunca escreve.
    """
    import modelo_estimador as me
    import modelo_testes as mt
    filtros, erro = _filtros_registo(com_pendente=False)
    if erro:
        return erro
    ate = request.args.get('ate') or mt.agora_utc().date().isoformat()
    if me._data_valida(ate) is None or len(ate) != 10:
        return _erro_registo(400, 'ate invalido (use YYYY-MM-DD)', 'ate')
    fonte, erro = _fonte_arg()
    if erro:
        return erro
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    try:
        import observacoes_auto as oa
        atividades = db.load_activities()
        revisoes = db.revisoes_testes_modelo()
        res = me.calcular_estado(revisoes, atividades,
                                 db.load_power_curves() or [], ate,
                                 tipo=filtros['tipo'], duracao=filtros['duracao'],
                                 auto=oa.fonte(revisoes) if fonte == 'automatica' else None)
    except me.HistoricoAmbiguo as e:
        return _erro_registo(409, 'historico de testes ambiguo: ' + str(e))
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    return jsonify({'status': 'OK', 'aviso': _AVISO_ESTIMADOR,
                    'atividades_disponiveis': atividades is not None, **res})


_AVISO_VALIDACAO = ('Validacao temporal EXPLORATORIA do estimador experimental. O alvo e o melhor '
                    'valor da duracao em toda a atividade (nao um teste padronizado). Nao altera q, '
                    'parametros, elegibilidade nem calculos de producao; nao promove o estimador. '
                    'Sem dados suficientes o resultado e inconclusivo. Os alvos so incluem esforcos '
                    'detetados (perto do melhor anterior): mede-se a previsao do proximo esforco detetado, '
                    'nao a capacidade do atleta. O modo retrospetivo usa observacoes detetadas depois da '
                    'data de cada alvo (exploratorio); so conhecido_na_epoca respeita o instante de deteccao. M1 usa a '
                    'media do ultimo dia quando a ordem das observacoes desse dia nao esta provada pela hora real.')


@app.route('/api/modelo/validacao')
def api_modelo_validacao():
    """Walk-forward do estimador contra M0 (media expansiva) e M1 (ultimo valor). So leitura.

    ?tipo=Bike ?duracao=300 ?modo=retrospectivo|conhecido_na_epoca|ambos (por omissao, ambos)
    """
    import modelo_estimador as me
    import modelo_validacao as mv
    filtros, erro = _filtros_registo(com_pendente=False)
    if erro:
        return erro
    modo = request.args.get('modo') or 'ambos'
    if modo != 'ambos' and modo not in mv.MODOS:
        return _erro_registo(400, 'modo invalido (use retrospectivo, conhecido_na_epoca ou ambos)', 'modo')
    fonte, erro = _fonte_arg()
    if erro:
        return erro
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    try:
        import observacoes_auto as oa
        revisoes = db.revisoes_testes_modelo()
        res = mv.validar(revisoes, db.load_activities(),
                         db.load_power_curves() or [],
                         modos=mv.MODOS if modo == 'ambos' else (modo,),
                         tipo=filtros['tipo'], duracao=filtros['duracao'],
                         auto=oa.fonte(revisoes) if fonte == 'automatica' else None)
        # orientacao de dados por unidade: derivada dos campos e criterios JA existentes
        # (nao altera nenhum calculo nem criterio); os nomes dos esforcos vem do protocolo
        import protocolo
        for m in res['modos'].values():
            for it in m['itens']:
                it['orientacao_dados'] = mv.orientacao_dados(
                    it, protocolo.TESTES, protocolo.LIMIAR_ESFORCO)
    except me.HistoricoAmbiguo as e:
        return _erro_registo(409, 'historico de testes ambiguo: ' + str(e))
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    return jsonify({'status': 'OK', 'aviso': _AVISO_VALIDACAO, **res})


@app.route('/api/calibracao')
def api_calibracao():
    """Parametros calibrados nos dados do atleta, com a evidencia.

    E o mesmo calculo que alimenta o FMT — aqui exposto sozinho, para se
    poder ver e auditar os valores sem abrir a tab.
    """
    return _seguro(tab_pmc.api_calibracao_dados)


@app.route('/api/sync/curvas')
def api_sync_curvas():
    """Curvas de potencia por sessao — base dos recordes.

    Uma chamada por modalidade, nao uma por sessao.
    """
    return jsonify(sync.sync_power_curves())


@app.route('/api/recordes')
def api_recordes():
    return tab_recordes.api_data()


@app.route('/recordes')
def page_recordes():
    return tab_recordes.render()


@app.route('/api/curva-progressiva')
def api_curva_progressiva():
    """Curva progressiva (Etapa 28): envelope MMP por modalidade e duracao. So leitura."""
    from tabs import tab_curva_progressiva as tcp
    return tcp.api_data()


@app.route('/curva-progressiva')
def page_curva_progressiva():
    from tabs import tab_curva_progressiva as tcp
    return tcp.render()


@app.route('/api/recordes/seasons')
def api_recordes_seasons():
    """Melhor curva por periodo. ?por=season (default) ou ?por=ano"""
    return tab_recordes.api_seasons()


@app.route('/api/activity/<activity_id>/prs')
def api_activity_prs(activity_id):
    return jsonify(db.prs_da_actividade(activity_id) or {'erro': 'sem curva guardada'})


@app.route('/api/frescura')
def api_frescura():
    """Ha quanto tempo a base foi actualizada e se ha sessoes novas na API.

    Compara a data mais recente na base com a data mais recente na
    Intervals.icu, sem gravar nada. Serve para o aviso no topo das paginas.
    """
    if not db.ENABLED:
        return jsonify({'db': False, 'nota': 'sem base de dados; le sempre da API'})

    ult = db.ultima_data()
    info = {'db': True,
            'ultima_na_base': ult.isoformat() if ult else None,
            'last_sync': None, 'novas': None}

    linha = db._exec("""SELECT criado_em FROM sync_log
                        WHERE erro IS NULL ORDER BY id DESC LIMIT 1""", fetch='one')
    if linha and linha[0]:
        info['last_sync'] = str(linha[0])

    if request.args.get('verificar') in ('1', 'true'):
        desde = ((ult - timedelta(days=1)).strftime("%Y-%m-%d") if ult
                 else datetime.now().strftime("%Y-%m-%d"))
        acts, err = fetch_da_api(desde)
        if err:
            info['erro'] = err
        else:
            ids = db.ids_existentes()
            novas = [a for a in (acts or []) if a.get('id') not in ids]
            info['novas'] = len(novas)
            info['novas_detalhe'] = [{
                'id': a.get('id'), 'date': (a.get('start_date_local') or '')[:10],
                'name': a.get('name'), 'type': a.get('type')} for a in novas[:10]]
    return jsonify(info)


@app.route('/api/db/schema')
def api_db_schema():
    """Colunas de cada tabela — para perceber erros 500 de SQL."""
    return jsonify({t: db.colunas_de(t) for t in
                    ('activities', 'power_curves', 'streams', 'sync_log')})


@app.route('/api/db/recriar-curvas')
def api_recriar_curvas():
    """Recria a tabela de curvas quando o esquema mudou."""
    res = db.recriar_power_curves()
    if res.get('ok'):
        try:
            res['sync'] = sync.sync_power_curves()
        except Exception as e:
            res['sync'] = {'ok': False, 'erro': str(e)}
    return jsonify(res)


@app.route('/api/debug/curvas')
def api_debug_curvas():
    """Testa variantes do endpoint de curvas para perceber o 403.

    Compara: id "0" vs id real, com e sem extensao .json, e o endpoint por
    actividade (que sabemos funcionar). Assim vemos qual das diferencas conta.
    """
    from api_client import icu_get, athlete_id_real
    from datetime import datetime as _dt

    real = athlete_id_real()
    oldest = (_dt.now() - timedelta(days=60)).strftime("%Y-%m-%d")
    newest = _dt.now().strftime("%Y-%m-%d")
    base_p = {"oldest": oldest, "newest": newest, "type": "Ride"}

    uma = db._exec("""SELECT id FROM activities WHERE type = 'Bike'
                      ORDER BY date DESC LIMIT 1""", fetch='one') if db.ENABLED else None
    aid = uma[0] if uma else None

    testes = [
        ('activities (controlo)', f"/athlete/{ATHLETE_ID}/activities",
         {"oldest": oldest}),
        ('perfil id=0', f"/athlete/{ATHLETE_ID}", None),
        ('perfil id real', f"/athlete/{real}", None),
        ('curvas id=0', f"/athlete/{ATHLETE_ID}/activity-power-curves", base_p),
        ('curvas id real', f"/athlete/{real}/activity-power-curves", base_p),
        ('curvas id real .json', f"/athlete/{real}/activity-power-curves.json", base_p),
        ('power-curves id real', f"/athlete/{real}/power-curves",
         {"type": "Ride", "curves": "42d"}),
    ]
    if aid:
        testes.append((f'power-curve da sessao {aid}', f"/activity/{aid}/power-curve", None))

    out = {'athlete_id_configurado': ATHLETE_ID, 'athlete_id_resolvido': real,
           'testes': {}}
    for nome, path, params in testes:
        data, err = icu_get(path, params, timeout=60)
        if err:
            out['testes'][nome] = {'ok': False, 'erro': err[:160]}
        elif isinstance(data, dict):
            out['testes'][nome] = {'ok': True, 'chaves': sorted(data.keys())[:12],
                                   'n_curvas': len(data.get('curves') or [])}
        elif isinstance(data, list):
            out['testes'][nome] = {'ok': True, 'n': len(data)}
        else:
            out['testes'][nome] = {'ok': True, 'tipo': type(data).__name__}
    return jsonify(out)


@app.route('/api/db/curvas')
def api_db_curvas():
    """Diagnostico da tabela de curvas."""
    return jsonify(db.diagnostico_curvas())


@app.route('/api/debug/zonas')
def api_debug_zonas():
    """Que custom_zones existem por modalidade, e onde faltam."""
    return jsonify(db.diagnostico_zonas())


@app.route('/api/sync/zonas')
def api_sync_zonas():
    """Extrai o tempo por zona do JSON ja guardado. Nao gasta pedidos a API."""
    return jsonify(db.extrair_zone_times())


@app.route('/api/zonas')
def api_zonas():
    """Tempo por zona, para os graficos.

    ?tipo=Bike  ?kind=power|hr|pace  ?desde=YYYY-MM-DD
    """
    return jsonify({
        'status': 'OK',
        'disponiveis': db.zonas_disponiveis(),
        'sessoes': db.tempo_por_zona(
            request.args.get('tipo') or None,
            request.args.get('kind') or 'power',
            request.args.get('desde') or None),
    })


def _seguro(fn, *args, **kwargs):
    """Corre fn e devolve o erro em JSON em vez de 500.

    Um endpoint de diagnostico que rebenta com 500 nao diz nada; a mensagem
    de erro e precisamente a informacao util.
    """
    try:
        return jsonify(fn(*args, **kwargs))
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'ok': False, 'erro': f'{type(e).__name__}: {e}',
                        'traceback': traceback.format_exc()[-1200:]}), 500


@app.route('/api/sync/streams')
def api_sync_streams():
    """Carrega streams em bloco.

    ?limite=60          quantas sessoes por chamada (1 pedido cada)
    ?tipos=Bike,Row     so estas modalidades
    ?desde=YYYY-MM-DD   so a partir desta data
    Repetir ate 'faltam' chegar a zero.
    """
    tipos = request.args.get('tipos')
    return _seguro(sync.sync_streams_bloco,
                   limite=request.args.get('limite', default=60, type=int),
                   tipos=[t.strip() for t in tipos.split(',')] if tipos else None,
                   desde=request.args.get('desde'))


@app.route('/api/db/streams')
def api_db_streams():
    """Cobertura dos streams guardados."""
    return _seguro(db.streams_stats)


@app.route('/fisiologia/perfil_grafico_enhanced/<modalidade>')
def page_perfil_grafico_enhanced(modalidade):
    """Página HTML com gráfico dual-axis (watts + pace) do perfil."""
    try:
        from tabs import tab_metabol_enhanced as tme
        min_n = int(request.args.get('min_n', 20))
        n_faixas = int(request.args.get('n_faixas', 10))
        enh = tme.MetabolicProfileEnhanced(modalidade)
        perfil = enh.gerar_perfil_com_pace(modalidade, min_n_total=min_n, n_faixas=n_faixas)
        if perfil.get('status') != 'ok':
            return f"<h1>Perfil — {modalidade}</h1><p>Dados insuficientes</p>"
        fig = enh.grafico_perfil_dual_axis(perfil)
        html = fig.to_html(include_plotlyjs='cdn', div_id=f'perfil-{modalidade}',
                          config={'responsive': True, 'displayModeBar': True})
        return f"""<html><head><title>Perfil {modalidade}</title><meta charset="utf-8"></head><body>
                <h1>Perfil Metabólico — {modalidade} (Dual Axis: Watts + Pace)</h1>{html}
                <p><a href="/">← Voltar</a></p></body></html>"""
    except Exception as e:
        import traceback
        return f"<h1>Erro</h1><pre>{traceback.format_exc()}</pre>", 500


@app.route('/fisiologia/evolucao_grafico/<modalidade>/<campo>')
def page_evolucao_grafico(modalidade, campo):
    """Página HTML com gráfico evolução temporal (watts + pace)."""
    try:
        from tabs import tab_metabol_enhanced as tme
        watts_min = request.args.get('watts_min', type=float)
        watts_max = request.args.get('watts_max', type=float)
        agregacao = request.args.get('agregacao', 'mes')
        resultado = tme.evolucao_temporal_com_pace(modalidade, campo, watts_min, watts_max, agregacao)
        if resultado.get('status') != 'ok':
            return f"<h1>Evolução — {modalidade}</h1><p>Dados insuficientes</p>"
        fig = tme.grafico_evolucao_dual_axis(resultado)
        html = fig.to_html(include_plotlyjs='cdn', div_id=f'evolucao-{modalidade}',
                          config={'responsive': True, 'displayModeBar': True})
        return f"""<html><head><title>Evolução {modalidade}</title><meta charset="utf-8"></head><body>
                <h1>Evolução {campo} — {modalidade} (Dual Axis: Watts + Pace)</h1>{html}
                <p><a href="/">← Voltar</a></p></body></html>"""
    except Exception as e:
        import traceback
        return f"<h1>Erro</h1><pre>{traceback.format_exc()}</pre>", 500


# ── Novas rotas: DFA-α1 + Pace/Watts ──────────────────────────────────────

@app.route('/api/fisiologia/validacao_dfa/<modalidade>')
def api_validacao_dfa(modalidade):
    """Validar qualidade de DFA-α1 para uma modalidade."""
    try:
        from tabs import tab_metabol_enhanced as tme
        resultado = tme.validacao_lote_dfa(modalidade)
        return jsonify(resultado)
    except Exception as e:
        import traceback
        return jsonify({'erro': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/perfil_enhanced/<modalidade>')
def api_perfil_enhanced(modalidade):
    """Perfil metabólico com coluna pace adicionada (Row/Ski)."""
    try:
        from tabs import tab_metabol_enhanced as tme
        min_n = int(request.args.get('min_n', 20))
        n_faixas = int(request.args.get('n_faixas', 10))
        enh = tme.MetabolicProfileEnhanced(modalidade)
        resultado = enh.gerar_perfil_com_pace(modalidade, min_n_total=min_n, n_faixas=n_faixas)
        return jsonify(resultado)
    except Exception as e:
        import traceback
        return jsonify({'erro': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/evolucao_com_pace')
def api_evolucao_com_pace():
    """Evolução temporal com pace secundário (Row/Ski)."""
    try:
        from tabs import tab_metabol_enhanced as tme
        modalidade = request.args.get('modalidade')
        campo = request.args.get('campo')
        if not modalidade or not campo:
            return jsonify({'erro': 'faltam parametros ?modalidade= e ?campo='}), 400
        watts_min = request.args.get('watts_min', type=float)
        watts_max = request.args.get('watts_max', type=float)
        agregacao = request.args.get('agregacao', 'mes')
        resultado = tme.evolucao_temporal_com_pace(modalidade, campo, watts_min, watts_max, agregacao)
        return jsonify(resultado)
    except Exception as e:
        import traceback
        return jsonify({'erro': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/health')
def health():
    return jsonify({'status': 'healthy'}), 200









# ===== ROTAS QUE A TAB METABOLISMO CONSOME =====

@app.route('/api/fisiologia/perfil_robusto/<modalidade>')
def api_fisiologia_perfil_robusto(modalidade):
    """Perfil ponderado por faixas de watts. Consumido por carregarPerfil()."""
    try:
        from tabs import tab_metabol as tm
        largura = int(request.args.get('largura_bin', 50))
        min_n = int(request.args.get('min_n', 15))
        campos = {k: v for k, v in request.args.items()
                  if k not in ('largura_bin', 'min_n', 'so_estabilizados')}
        if not campos:
            campos = {'hr': 'max', 'resp': 'avg', 'smo2': 'min', 'dfa1': 'avg'}
        res = tm.perfil_por_modalidade(
            modalidade, campos, min_n_total=min_n, largura_bin_manual=largura,
            so_estabilizados=request.args.get('so_estabilizados') in ('1', 'true'))
        return jsonify(res), 200
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 200


@app.route('/api/fisiologia/evolucao_robusta')
def api_fisiologia_evolucao_robusta():
    """Evolucao temporal de uma metrica. Consumido por carregarEvolucao()."""
    try:
        from tabs import tab_metabol as tm
        modalidade = request.args.get('modalidade')
        metrica = request.args.get('metrica')
        agregacao = request.args.get('agregacao')
        if not (modalidade and metrica and agregacao):
            return jsonify({'status': 'erro',
                            'mensagem': 'faltam modalidade/metrica/agregacao'}), 200
        res = tm.evolucao_temporal(
            modalidade, metrica, agregacao,
            watts_min=request.args.get('watts_min', type=float),
            watts_max=request.args.get('watts_max', type=float),
            agrupar=request.args.get('agrupar', 'mes'))
        return jsonify(res), 200
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 200


# ===== ROTAS AQUECIMENTO =====

def _aq_indisponivel():
    return jsonify({'status': 'erro', 'mensagem': 'Aquecimento não disponível',
                    'causa': AQUECIMENTO_ERRO}), 503


@app.route('/api/aquecimento/estado')
def api_aquecimento_estado():
    """Diagnostico completo: modulos, protocolos, deteccoes, rejeicoes
    agrupadas por motivo, e cobertura das colunas de metricas."""
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import aquecimento_analyzer as aa
        conn = aq_db.get_conn()

        rejeitadas = [dict(r) for r in conn.execute(
            """SELECT modalidade, motivo, COUNT(*) AS n
               FROM aquecimento_rejeitadas
               GROUP BY modalidade, motivo ORDER BY n DESC""").fetchall()]

        # que colunas de metrica tem mesmo dados na BD de fisiologia
        cobertura = {}
        try:
            import drive_db_fisiologia as ddf
            fc = ddf.get_conn()
            existentes = {r[1] for r in fc.execute(
                "PRAGMA table_info(fisiologia_intervalos)")}
            for col in aa.COLUNAS_METRICA:
                if col in existentes:
                    n = fc.execute(
                        f"SELECT COUNT({col}) FROM fisiologia_intervalos "
                        f"WHERE valido = 1").fetchone()[0]
                    cobertura[col] = n
                else:
                    cobertura[col] = 'coluna inexistente'
        except Exception as e:
            cobertura = {'erro': str(e)}

        return jsonify({
            'status': 'ok',
            'modulos_carregados': True,
            'protocolos': aa.PROTOCOLOS,
            'modalidades': aq_db.modalidades_disponiveis(),
            'sessoes_detectadas': len(aq_db.listar_sessoes()),
            'rejeitadas_por_motivo': rejeitadas,
            'cobertura_colunas': cobertura,
        })
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/dados')
def api_aquecimento_dados():
    """Sessoes detectadas. ?modalidade=Row para filtrar."""
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        mod = request.args.get('modalidade')
        sessoes = aq_db.listar_sessoes(mod)
        return jsonify({'status': 'ok', 'modalidade': mod,
                        'sessoes': sessoes, 'total': len(sessoes)})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 500


@app.route('/api/aquecimento/blocos')
def api_aquecimento_blocos():
    """Blocos individuais. ?modalidade=Row&watts_alvo=160"""
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        blocos = aq_db.listar_blocos(request.args.get('modalidade'),
                                     request.args.get('watts_alvo', type=int))
        return jsonify({'status': 'ok', 'blocos': blocos, 'total': len(blocos)})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 500


@app.route('/api/aquecimento/export.csv')
def api_aquecimento_export_csv():
    """CSV dos blocos de aquecimento persistidos (uma linha por bloco).

    ?modalidade=Bike  -- opcional; sem parametro exporta todas as modalidades.
    Le a copia local em modo somente leitura: nao deteta, nao sincroniza com
    o Drive e nao cria a base. Sem base local, responde com aviso explicito.
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    import export
    mod = request.args.get('modalidade') or None
    try:
        conteudo, info = export.aquecimento_blocos_csv(aq_db._LOCAL_DB, mod)
    except ValueError as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 400
    except Exception as e:
        return jsonify({'status': 'erro',
                        'mensagem': f'{type(e).__name__}: {e}'}), 500
    hoje = datetime.now().strftime('%Y%m%d')
    sufixo = f'_{mod}' if mod else ''
    cab = {'Content-Disposition':
           f'attachment; filename="aquecimento_blocos{sufixo}_{hoje}.csv"',
           'X-Registos': str(info['n'])}
    if info['aviso']:
        cab['X-Aviso'] = info['aviso'].encode('ascii', 'replace').decode('ascii')[:200]
    # Flask acrescenta charset=utf-8 a mimetypes text/*; passar so 'text/csv'
    # evita o charset duplicado.
    return Response(conteudo, mimetype='text/csv', headers=cab)


@app.route('/api/aquecimento/sessao/<activity_id>')
def api_aquecimento_sessao(activity_id):
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        s = aq_db.obter_sessao(activity_id)
        if not s:
            return jsonify({'status': 'erro', 'mensagem': 'sessao nao encontrada'}), 404
        return jsonify({'status': 'ok', 'sessao': s})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 500


@app.route('/api/aquecimento/serie')
def api_aquecimento_serie():
    """Serie temporal por escalao de watts, com SEM/MDC.

    ?modalidade=Row&metrica=hr&agregacao=avg[&rolling=3]
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        from aquecimento_analyzer import sem_por_pares
        mod = request.args.get('modalidade')
        metrica = request.args.get('metrica', 'hr')
        agreg = request.args.get('agregacao', 'avg')
        rolling = request.args.get('rolling', type=int)
        if not mod:
            return jsonify({'status': 'erro', 'mensagem': 'falta ?modalidade='}), 400

        hrw = metrica in ('hrw', 'hr_por_w')
        campo = 'hr_avg' if hrw else f'{metrica}_{agreg}'
        if hrw:
            campo = f'hr_{agreg}'
        blocos = aq_db.listar_blocos(mod)
        if not blocos:
            return jsonify({'status': 'sem_dados', 'modalidade': mod,
                            'mensagem': 'nenhum aquecimento detectado ainda'}), 200

        por_watts = {}
        for b in blocos:
            v = b.get(campo)
            if hrw:
                # batimentos por watt: quanto MENOR, mais eficiente
                w = b.get('watts_real') or b.get('watts_alvo')
                v = (v / w) if (v is not None and w) else None
            por_watts.setdefault(b['watts_alvo'], []).append((b['data'], v))

        saida = []
        for w in sorted(por_watts):
            pts = [(d, v) for d, v in por_watts[w] if v is not None]
            pts.sort(key=lambda p: p[0])
            valores = [v for _, v in pts]
            if rolling and rolling > 1 and valores:
                suav, jan = [], max(1, min(rolling, 12))
                for i in range(len(valores)):
                    ini = max(0, i - jan + 1)
                    suav.append(sum(valores[ini:i + 1]) / len(valores[ini:i + 1]))
                valores = suav
            reais = [b.get('watts_real') for b in blocos
                     if b['watts_alvo'] == w and b.get('watts_real') is not None]
            saida.append({
                'watts_alvo': w,
                'watts_reais_medio': (sum(reais)/len(reais)) if reais else None,
                'n': len(pts),
                'datas': [d for d, _ in pts],
                'valores': valores,
                'reliability': sem_por_pares(pts),
            })

        return jsonify({'status': 'ok', 'modalidade': mod, 'metrica': metrica,
                        'agregacao': agreg, 'rolling': rolling, 'series': saida})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/auditoria')
def api_aquecimento_auditoria():
    """Cruza as listas de datas (utils/calibracao_*.json) com a realidade.

    Para cada data que o utilizador declarou ter aquecimento, diz em que
    estado esta': detectada, rejeitada (com motivo), ou nem sequer existe
    na BD de fisiologia (atividade ainda por processar).

    ?modalidade=Bike   (sem parametro audita as tres)
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import json as _json
        import drive_db_fisiologia as ddf

        alvo = request.args.get('modalidade')
        mods = [alvo] if alvo else ['Row', 'Ski', 'Bike']
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'utils')
        fc = ddf.get_conn()
        ac = aq_db.get_conn()
        out = {}

        for mod in mods:
            caminho = os.path.join(base, f'calibracao_{mod.lower()}.json')
            if not os.path.exists(caminho):
                out[mod] = {'erro': f'{caminho} nao existe'}
                continue
            with open(caminho) as f:
                datas = _json.load(f).get('datas', [])

            iso = []
            for d in datas:
                d = str(d).strip()
                try:
                    if '/' in d:
                        dia, mes, ano = d.split('/')
                        iso.append(f'{ano}-{mes.zfill(2)}-{dia.zfill(2)}')
                    else:
                        iso.append(d[:10])
                except Exception:
                    pass

            na_bd, detectadas, rejeitadas, ausentes, motivos = 0, 0, 0, [], {}
            for d in iso:
                linha = fc.execute(
                    """SELECT activity_id FROM fisiologia_intervalos
                       WHERE modalidade = ? AND valido = 1 AND data LIKE ?
                       LIMIT 1""", (mod, d + '%')).fetchone()
                if not linha:
                    ausentes.append(d)
                    continue
                na_bd += 1
                aid = linha[0]
                if ac.execute("SELECT 1 FROM aquecimento_blocos WHERE activity_id=? LIMIT 1",
                              (aid,)).fetchone():
                    detectadas += 1
                else:
                    r = ac.execute("SELECT motivo FROM aquecimento_rejeitadas WHERE activity_id=?",
                                   (aid,)).fetchone()
                    if r:
                        rejeitadas += 1
                        motivos[r[0]] = motivos.get(r[0], 0) + 1

            total_bd = fc.execute(
                """SELECT COUNT(DISTINCT activity_id) FROM fisiologia_intervalos
                   WHERE modalidade = ? AND valido = 1""", (mod,)).fetchone()[0]

            out[mod] = {
                'datas_declaradas': len(iso),
                'existem_na_bd_fisiologia': na_bd,
                'ausentes_da_bd': len(ausentes),
                'detectadas': detectadas,
                'rejeitadas': rejeitadas,
                'motivos': motivos,
                'total_atividades_na_bd': total_bd,
                'exemplos_ausentes': ausentes[:8],
                'diagnostico': (
                    'a maioria das sessoes ainda nao foi processada para a BD '
                    'de fisiologia -- corre /api/fisiologia/processar mais vezes'
                    if len(ausentes) > na_bd else
                    'as sessoes estao na BD; ver o campo motivos'),
            }

        return jsonify({'status': 'ok', 'auditoria': out})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/tendencia_estatistica')
def api_aquecimento_tendencia_estatistica():
    """Uma metrica, todas as janelas (3, 6, 12, 24, 36 meses e todo o periodo).

    ?modalidade=Bike&metrica=hr
    Para cada janela: medias por escalao de watts e tendencia ao longo do tempo
    (Mann-Kendall / tau de Kendall e declive de Theil-Sen). Sem N na resposta.
    Nao altera a base: so le.
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import aquecimento_comparativo as cmp
        from datetime import date as _date
        mod = request.args.get('modalidade')
        metrica = request.args.get('metrica', 'hr')
        if not mod:
            return jsonify({'status': 'erro', 'mensagem': 'falta ?modalidade='}), 400
        if metrica not in cmp.METRICAS:
            return jsonify({'status': 'erro', 'mensagem': f'metrica desconhecida: {metrica}'}), 400
        if metrica in cmp.METRICAS_HRR:
            import aquecimento_hrr as _hrr_t
            blocos = aq_db.listar_hrr(mod, _hrr_t.VERSAO_HRR)
        else:
            blocos = aq_db.listar_blocos(mod)
        primeiro, ultimo = cmp.intervalo_dados(blocos)
        if primeiro is None:
            return jsonify({'status': 'sem_dados', 'modalidade': mod, 'metrica': metrica})
        hoje = _date.today()
        janelas = []
        for rotulo, meses in cmp.JANELAS_MESES:
            if meses is None:
                ini, fim = primeiro, ultimo
            else:
                ini, fim = cmp.menos_meses(hoje, meses).isoformat(), hoje.isoformat()
            janelas.append({'periodo': rotulo, **cmp.resumo_janela(blocos, metrica, ini, fim)})
        m = cmp.METRICAS[metrica]
        return jsonify({'status': 'ok', 'modalidade': mod, 'metrica': metrica,
                        'nome': m['nome'], 'unidade': m['unidade'], 'casas': m['casas'],
                        'janelas': janelas})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/tendencia_periodos')
def api_aquecimento_tendencia_periodos():
    """Linhas agregadas por periodo, com a media de TODAS as sessoes por escalao.

    ?modalidade=Bike&metricas=hr,smo2&periodo=mes|trimestre|semestre|ano|todo
    [&rolling=1|3][&inicio=AAAA-MM-DD&fim=AAAA-MM-DD]
    Sem N e sem uma linha por sessao. Nao altera a base: so le.
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import aquecimento_comparativo as cmp
        mod = request.args.get('modalidade')
        if not mod:
            return jsonify({'status': 'erro', 'mensagem': 'falta ?modalidade='}), 400
        metricas = [m.strip() for m in request.args.get('metricas', 'hr').split(',') if m.strip()]
        periodo = request.args.get('periodo', 'mes')
        rolling = request.args.get('rolling', default=1, type=int)
        ini_q, fim_q = request.args.get('inicio'), request.args.get('fim')
        saida = {}
        for m in metricas:
            if m not in cmp.METRICAS:
                saida[m] = {'status': 'metrica_desconhecida'}
                continue
            if m in cmp.METRICAS_HRR:
                import aquecimento_hrr as _hrr_t
                blocos = aq_db.listar_hrr(mod, _hrr_t.VERSAO_HRR)
            else:
                blocos = aq_db.listar_blocos(mod)
            primeiro, ultimo = cmp.intervalo_dados(blocos)
            if primeiro is None:
                saida[m] = {'status': 'sem_dados'}
                continue
            ini = ini_q or primeiro
            fim = fim_q or ultimo
            res = cmp.serie_por_periodo(blocos, m, periodo, ini, fim, rolling=rolling)
            saida[m] = {'status': 'ok', **res}
        return jsonify({'status': 'ok', 'modalidade': mod, 'periodo': periodo,
                        'rolling': rolling, 'metricas': saida})
    except ValueError as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 400
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/comparativo')
def api_aquecimento_comparativo():
    """Analise multi-sessao: todos os aquecimentos de um periodo, por escalao.

    ?modalidade=Bike&metrica=hr&dias=30          (30, 60 ou 90, ate hoje)
    ?modalidade=Bike&metrica=hr&inicio=2026-09-01&fim=2026-10-01  (personalizado)
    [&agregacao=mes|semana][&min_n=3]
    Nao altera a base: so le aquecimento_blocos.
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        from datetime import date as _date
        import aquecimento_comparativo as cmp
        mod = request.args.get('modalidade')
        if not mod:
            return jsonify({'status': 'erro', 'mensagem': 'falta ?modalidade='}), 400
        metrica = request.args.get('metrica', 'hr')
        agreg = request.args.get('agregacao', 'mes')
        min_n = request.args.get('min_n', default=3, type=int)
        dias = request.args.get('dias', type=int)
        ini = request.args.get('inicio')
        fim = request.args.get('fim')
        try:
            ini_d = _date.fromisoformat(ini) if ini else None
            fim_d = _date.fromisoformat(fim) if fim else None
        except ValueError:
            return jsonify({'status': 'erro', 'mensagem': 'datas em formato AAAA-MM-DD'}), 400
        if metrica in cmp.METRICAS_HRR:
            import aquecimento_hrr as _hrr_cmp
            blocos = aq_db.listar_hrr(mod, _hrr_cmp.VERSAO_HRR)
        else:
            blocos = aq_db.listar_blocos(mod)
        res = cmp.comparativo(blocos, mod, metrica, hoje=_date.today(),
                              dias=dias, inicio=ini_d, fim=fim_d,
                              agregacao=agreg, min_n=min_n)
        return jsonify(res)
    except ValueError as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 400
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/hrr')
def api_aquecimento_hrr():
    """HRR60 e HRR120 por degrau de Aquecimento. SO LEITURA, sem persistencia.

    ?activity_id=i000000001&modalidade=Bike

    Usa os streams BRUTOS da API (com 'time'), nao a copia reduzida que
    sync guarda na base local (essa perde o tempo e faz medias por blocos).
    """
    aid = request.args.get('activity_id')
    mod = request.args.get('modalidade')
    if not aid or not mod:
        return jsonify({'status': 'erro', 'mensagem': 'faltam ?activity_id= e ?modalidade='}), 400
    try:
        import api_client as _api
        import aquecimento_analyzer as _aa
        import aquecimento_hrr as _hrr
        # Mesmo pedido e mesma montagem que o painel de blocos (includeDefaults=true,
        # sem reduzir, entradas allNull/vazias nao sobrescrevem a FC util).
        streams, nomes_recebidos, err = _hrr.buscar_streams_brutos(_api.icu_get, aid)
        if err:
            return jsonify({'status': 'erro_api', 'mensagem': err}), 502
        # instantes dos WORK ja aceites (se existirem): nao se volta a detetar
        janelas_r = aq_db.janelas_da_sessao(aid, mod)
        r = _hrr.hrr_por_degrau(streams, mod, _aa.PROTOCOLOS,
                                duracao_s=_duracao_atividade(aid),
                                janelas=janelas_r)
        if r.get('status') == 'sem_hr':
            # nomes de TODOS os tipos recebidos, incluindo entradas ignoradas
            r['tipos_recebidos'] = nomes_recebidos
        r['activity_id'] = aid
        r['fonte'] = 'api_streams_brutos'
        r['somente_leitura'] = True
        # serie reduzida SO' para desenhar os graficos; os valores acima sao calculados
        # sobre a serie original. ?serie=1 e' opcional.
        if request.args.get('serie') == '1':
            # so' o aquecimento (do 1.o esforco ao fim da ultima recuperacao)
            r['serie_grafico'] = _hrr.serie_grafico(streams, janela=_hrr.janela_aquecimento(r))
        return jsonify(r)
    except Exception:
        # Detalhe completo (traceback) so' no log do servidor, nunca na resposta.
        import uuid
        ref = uuid.uuid4().hex[:12]
        app.logger.exception('aquecimento/hrr falhou (ref=%s, aid=%s, modalidade=%s)', ref, aid, mod)
        return jsonify({'status': 'erro_interno',
                        'mensagem': 'Erro interno ao calcular HRR. Consulte os registos do servidor.',
                        'referencia': ref}), 500


def _diagnostico_sem_degraus(streams, mod, aid, data):
    """Diagnostico passo a passo do detector quando nao ha escada (HRR)."""
    import aquecimento_analyzer as _aa
    import aquecimento_streams as _aqs
    dg = _aqs.diagnosticar_escada(streams, mod, _aa.PROTOCOLOS,
                                  duracao_s=_duracao_atividade(aid))
    return {'activity_id': aid, 'data': str(data)[:10] if data else None,
            'veredicto': dg.get('veredicto'),
            'degraus_ok': dg.get('degraus_ok'),
            'passos': [{k: p.get(k) for k in ('alvo_W', 'estado', 'inicio_s',
                                             'duracao_s', 'watts_medidos', 'pausa_antes_s')}
                       for p in dg.get('passos', [])]}


def _janelas_da_sessao(aid, mod):
    """Instantes (t_inicio_s, t_fim_s, watts_alvo) dos WORK aceites de uma sessao.

    Se a BD ainda nao os tem (sessao aceite antes desta versao), recalcula-os
    sobre a COPIA REDUZIDA -- a mesma deteccao que aceitou a sessao, sem mudar
    regras -- e confirma que o numero de degraus bate com os blocos guardados.
    Devolve (janelas, erro, preenchidas).
    """
    import aquecimento_streams as _aqs
    import aquecimento_analyzer as _aa
    import db as _db_j
    aid = str(aid)
    j = aq_db.janelas_da_sessao(aid, mod)
    if j:
        return j, None, False
    streams_red, _meta = _db_j.get_streams(aid)
    if not streams_red:
        return None, 'sem_copia_reduzida', False
    r = _aqs.analisar_streams(streams_red, mod, _aa.PROTOCOLOS,
                              duracao_s=_duracao_atividade(aid))
    if not r.get('detectado'):
        return None, 'copia_reduzida_sem_escada', False
    if len(r['blocos']) != aq_db.contar_blocos(aid):
        return None, 'degraus_nao_batem_com_blocos_guardados', False
    aq_db.definir_tempos_blocos(aid, r['blocos'])
    janelas = [(b['t_inicio_s'], b['t_fim_s'], b['watts_alvo']) for b in r['blocos']]
    return janelas, None, True


@app.route('/api/aquecimento/hrr/reprocessar')
def api_aquecimento_hrr_reprocessar():
    """Calcula e GUARDA o HRR de todas as sessoes aceites de uma modalidade.

    ?modalidade=Bike[&max_api=25]
    Cada chamada faz no maximo max_api pedidos de streams a API. Idempotente:
    as sessoes ja calculadas com a versao atual saltam. Sessoes sem FC ficam
    com status 'sem_hr' (nao se estima nada), e as que falham na API ficam
    pendentes para a proxima chamada.
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    mod = request.args.get('modalidade')
    if not mod:
        return jsonify({'status': 'erro', 'mensagem': 'falta ?modalidade='}), 400
    max_api = request.args.get('max_api', default=25, type=int)
    try:
        import api_client as _api
        import aquecimento_analyzer as _aa
        import aquecimento_hrr as _hrr

        sessoes = aq_db.aceites_para_hrr(mod)
        ja, feitas, erros_api, estados, erros_ids = 0, 0, 0, {}, []
        diag_sem_degraus = []  # como o detector falhou, por sessao (sem FC; so' diagnostico)
        chamadas = 0
        tempos_preenchidos = 0  # sessoes que receberam os instantes dos WORK nesta chamada
        for aid, data in sessoes:
            aid = str(aid)
            if aq_db.hrr_processada(aid, _hrr.VERSAO_HRR):
                ja += 1
                continue
            if chamadas >= max_api:
                break
            chamadas += 1
            try:
                janelas, erro_j, preenchida = _janelas_da_sessao(aid, mod)
                if preenchida:
                    tempos_preenchidos += 1
                if erro_j:
                    # sem instantes de WORK nao ha onde ler a FC: regista o motivo
                    r_j = {'status': 'sem_janelas', 'modalidade': mod,
                           'degraus': [], 'gaps': [], 'detalhe': erro_j}
                    sessao_j, deg_j = _hrr.registo_para_bd(
                        aid, mod, str(data)[:10] if data else None, r_j)
                    aq_db.salvar_hrr(sessao_j, deg_j, _hrr.VERSAO_HRR)
                    estados['sem_janelas'] = estados.get('sem_janelas', 0) + 1
                    feitas += 1
                    continue
                streams, nomes, err = _hrr.buscar_streams_brutos(_api.icu_get, aid)
                if err:
                    erros_api += 1
                    erros_ids.append(aid)
                    continue
                r = _hrr.hrr_por_degrau(streams, mod, _aa.PROTOCOLOS,
                                        duracao_s=_duracao_atividade(aid),
                                        janelas=janelas)
                if r.get('status') == 'sem_hr':
                    r['tipos_recebidos'] = nomes
                diag = None
                if r.get('status') == 'sem_degraus':
                    diag = _diagnostico_sem_degraus(streams, mod, aid,
                                                    data)
                    if len(diag_sem_degraus) < 30:
                        diag_sem_degraus.append(diag)
                sessao, degraus = _hrr.registo_para_bd(
                    aid, mod, str(data)[:10] if data else None, r, diagnostico=diag)
                aq_db.salvar_hrr(sessao, degraus, _hrr.VERSAO_HRR)
                estados[r.get('status', 'erro')] = estados.get(r.get('status', 'erro'), 0) + 1
                feitas += 1
                if feitas % 10 == 0:
                    aq_db.sincronizar()
            except Exception as _e:
                erros_api += 1
                erros_ids.append(aid)
                app.logger.exception('aquecimento/hrr/reprocessar falhou (aid=%s): %s', aid, _e)

        if feitas:
            aq_db.sincronizar()
        pendentes = len(sessoes) - ja - feitas
        return jsonify({
            'status': 'ok', 'modalidade': mod,
            'total_aceites': len(sessoes),
            'ja_processadas': ja,
            'processadas_nesta_chamada': feitas,
            'tempos_preenchidos_nesta_chamada': tempos_preenchidos,
            'pendentes': pendentes,
            'erros_api': erros_api, 'erros_ids': erros_ids[:20],
            'estados': estados,
            'diagnostico_sem_degraus': diag_sem_degraus,
            'versao_hrr': _hrr.VERSAO_HRR,
            'nota': ('Volta a chamar esta rota ate pendentes = 0.' if pendentes > 0
                     else 'Concluido.')})
    except Exception:
        import uuid
        ref = uuid.uuid4().hex[:12]
        app.logger.exception('aquecimento/hrr/reprocessar falhou (ref=%s, modalidade=%s)', ref, mod)
        return jsonify({'status': 'erro_interno',
                        'mensagem': 'Erro interno ao reprocessar HRR. Consulte os registos do servidor.',
                        'referencia': ref}), 500


@app.route('/api/aquecimento/hrr/sem_degraus')
def api_aquecimento_hrr_sem_degraus():
    """Sessoes aceites em que o detector nao encontrou a escada nos streams
    completos, com o diagnostico guardado. SO LEITURA.

    ?modalidade=Bike
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    mod = request.args.get('modalidade')
    if not mod:
        return jsonify({'status': 'erro', 'mensagem': 'falta ?modalidade='}), 400
    try:
        import aquecimento_hrr as _hrr
        lista = aq_db.listar_sem_degraus(mod, _hrr.VERSAO_HRR)
        return jsonify({'status': 'ok', 'modalidade': mod,
                        'versao_hrr': _hrr.VERSAO_HRR,
                        'total': len(lista), 'sessoes': lista})
    except Exception:
        import uuid
        ref = uuid.uuid4().hex[:12]
        app.logger.exception('aquecimento/hrr/sem_degraus falhou (ref=%s)', ref)
        return jsonify({'status': 'erro_interno', 'referencia': ref}), 500


@app.route('/api/aquecimento/tendencia')
def api_aquecimento_tendencia():
    """Tendencia por janelas temporais (60d, 90d, 1a, 2a, 3a).

    Por escalao de watts, diz se a metrica esta a subir, a descer ou estavel
    -- e estavel significa "mudanca menor que o MDC", ou seja, indistinguivel
    do ruido de medicao.

    ?modalidade=Row&metrica=hrw&agregacao=avg
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        from aquecimento_analyzer import tendencia, sem_por_pares, DIRECAO_BOA

        mod = request.args.get('modalidade')
        metrica = request.args.get('metrica', 'hr')
        agreg = request.args.get('agregacao', 'avg')
        if not mod:
            return jsonify({'status': 'erro', 'mensagem': 'falta ?modalidade='}), 400

        hrw = metrica in ('hrw', 'hr_por_w')
        campo = f'hr_{agreg}' if hrw else f'{metrica}_{agreg}'
        chave = 'hrw' if hrw else metrica

        blocos = aq_db.listar_blocos(mod)
        if not blocos:
            return jsonify({'status': 'sem_dados', 'modalidade': mod}), 200

        def valor(b):
            v = b.get(campo)
            if hrw and v is not None:
                w = b.get('watts_real') or b.get('watts_alvo')
                return v / w if w else None
            return v

        escaloes = []
        for w in sorted({b['watts_alvo'] for b in blocos}):
            pts = [(b['data'], valor(b)) for b in blocos if b['watts_alvo'] == w]
            pts = [(d, v) for d, v in pts if v is not None]
            ref = sem_por_pares(pts)
            escaloes.append({
                'watts_alvo': w, 'n_total': len(pts),
                'sem': ref.get('sem'), 'mdc95': ref.get('mdc95'),
                'janelas': tendencia(pts, metrica=chave, mdc=ref.get('mdc95')),
            })

        return jsonify({
            'status': 'ok', 'modalidade': mod,
            'metrica': 'HR/W' if hrw else metrica, 'agregacao': agreg,
            'direccao_boa': DIRECAO_BOA.get(chave),
            'escaloes': escaloes,
            'nota': ('"Estavel" = mudanca menor que o MDC, logo nao '
                     'distinguivel do ruido. O SmO2 nao tem direccao de '
                     'melhoria inequivoca, por isso so se indica o sentido.')})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/contexto')
def api_aquecimento_contexto():
    """Houve outro treino no mesmo dia, ANTES do aquecimento? Muda alguma coisa?

    Assume-se que o WeightTraining foi feito antes da sessao ciclica (como o
    utilizador indicou). Para as outras atividades ciclicas usa-se a hora de
    inicio quando existe.

    Compara os grupos por escalao de watts e mede a diferenca CONTRA O MDC da
    propria metrica -- e' o unico limiar com significado aqui. Isto e' um
    estudo observacional: os dias com forca podem diferir noutras coisas
    (dia da semana, sono, fase do plano), por isso a leitura e' indicativa.

    ?modalidade=Row&metrica=hr&agregacao=avg
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import db as _db
        from aquecimento_analyzer import sem_por_pares
        import statistics as _st

        mod = request.args.get('modalidade')
        metrica = request.args.get('metrica', 'hr')
        agreg = request.args.get('agregacao', 'avg')
        if not mod:
            return jsonify({'status': 'erro', 'mensagem': 'falta ?modalidade='}), 400

        hrw = metrica in ('hrw', 'hr_por_w')
        campo = f'hr_{agreg}' if hrw else f'{metrica}_{agreg}'
        blocos = aq_db.listar_blocos(mod)
        if not blocos:
            return jsonify({'status': 'sem_dados', 'modalidade': mod}), 200

        # que tipos de treino houve em cada dia
        datas = sorted({b['data'] for b in blocos if b['data']})
        contexto = {}
        for d in datas:
            try:
                linhas = _db._exec(
                    """SELECT type, start_local FROM activities
                       WHERE date = ? ORDER BY start_local""", (d,), fetch='all') or []
            except Exception:
                linhas = []
            forca = any(CFG_MODALIDADES.get(t, t) == 'WeightTraining' for t, _ in linhas)
            ciclicas = [CFG_MODALIDADES.get(t, t) for t, _ in linhas
                        if CFG_MODALIDADES.get(t, t) in ('Row', 'Ski', 'Bike', 'Run')]
            outra_ciclica = len([c for c in ciclicas]) > 1
            if forca:
                contexto[d] = 'forca_antes'
            elif outra_ciclica:
                contexto[d] = 'outra_ciclica'
            else:
                contexto[d] = 'sessao_isolada'

        grupos = ('sessao_isolada', 'forca_antes', 'outra_ciclica')
        saida = []
        for w in sorted({b['watts_alvo'] for b in blocos}):
            do_w = [b for b in blocos if b['watts_alvo'] == w]

            def valor(b):
                v = b.get(campo)
                if hrw and v is not None:
                    ww = b.get('watts_real') or b.get('watts_alvo')
                    return v / ww if ww else None
                return v

            ref = sem_por_pares([(b['data'], valor(b)) for b in do_w])
            mdc = ref.get('mdc95')

            linha = {'watts_alvo': w, 'mdc95': mdc,
                     'sem': ref.get('sem'), 'grupos': {}}
            base = None
            for g in grupos:
                vals = [valor(b) for b in do_w
                        if contexto.get(b['data']) == g and valor(b) is not None]
                if not vals:
                    continue
                m = _st.fmean(vals)
                info = {'n': len(vals), 'media': round(m, 3),
                        'sd': round(_st.stdev(vals), 3) if len(vals) > 1 else None}
                if g == 'sessao_isolada':
                    base = m
                linha['grupos'][g] = info

            if base is not None:
                for g, info in linha['grupos'].items():
                    if g == 'sessao_isolada':
                        continue
                    dif = info['media'] - base
                    info['diferenca'] = round(dif, 3)
                    if mdc is None:
                        info['leitura'] = 'sem MDC para comparar'
                    elif abs(dif) >= mdc:
                        info['leitura'] = 'acima do ruido'
                    else:
                        info['leitura'] = 'dentro do ruido'
                    if info['n'] < 5:
                        info['aviso'] = f"apenas {info['n']} sessoes"
            saida.append(linha)

        return jsonify({
            'status': 'ok', 'modalidade': mod,
            'metrica': 'HR/W' if hrw else metrica, 'agregacao': agreg,
            'dias_por_contexto': {g: sum(1 for v in contexto.values() if v == g)
                                  for g in grupos},
            'escaloes': saida,
            'nota': ('Observacional: os dias com forca podem diferir noutras '
                     'coisas alem da forca. Diferenca abaixo do MDC nao e '
                     'distinguivel do ruido de medicao.')})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/listagem')
def api_aquecimento_listagem():
    """Todas as sessoes de aquecimento analisadas, para conferencia.

    ?modalidade=Row  -- sem parametro devolve as tres.
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        mod = request.args.get('modalidade')
        conn = aq_db.get_conn()
        cond, params = [], []
        if mod:
            cond.append("modalidade = ?")
            params.append(mod)
        where = f"WHERE {' AND '.join(cond)}" if cond else ""
        linhas = conn.execute(
            f"""SELECT modalidade, data, activity_id,
                       COUNT(*)                AS n_blocos,
                       GROUP_CONCAT(watts_alvo) AS alvos,
                       ROUND(AVG(watts_real), 1) AS watts_medio,
                       SUM(tempo_seg)           AS tempo_total_s,
                       SUM(CASE WHEN hr_avg   IS NOT NULL THEN 1 ELSE 0 END) AS c_hr,
                       SUM(CASE WHEN smo2_avg IS NOT NULL THEN 1 ELSE 0 END) AS c_smo2,
                       SUM(CASE WHEN resp_avg IS NOT NULL THEN 1 ELSE 0 END) AS c_resp,
                       SUM(CASE WHEN dfa1_avg IS NOT NULL THEN 1 ELSE 0 END) AS c_dfa1
                FROM aquecimento_blocos {where}
                GROUP BY activity_id
                ORDER BY data DESC, modalidade""", tuple(params)).fetchall()

        sessoes = []
        for l in linhas:
            d = dict(l)
            n = d.pop('n_blocos')
            metricas = []
            for m in ('hr', 'smo2', 'resp', 'dfa1'):
                c = d.pop(f'c_{m}')
                if c:
                    metricas.append(m if c == n else f"{m}({c}/{n})")
            d['n_blocos'] = n
            d['metricas'] = metricas
            sessoes.append(d)

        por_mod = {}
        for s_ in sessoes:
            por_mod[s_['modalidade']] = por_mod.get(s_['modalidade'], 0) + 1

        return jsonify({'status': 'ok', 'total': len(sessoes),
                        'por_modalidade': por_mod, 'sessoes': sessoes})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/perfil')
def api_aquecimento_perfil():
    """Descobre a escada REAL das sessoes, sem assumir protocolo.

    Quando a Bike (ou outra) nao e' detectada, isto mostra os degraus que
    a sessao tem mesmo -- duracao e watts de cada patamar. E' assim que se
    corrige o protocolo em vez de continuar a adivinhar.

    ?modalidade=Bike[&n=3][&data=2026-07-20]
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import db as _db
        import aquecimento_streams as aqs

        mod = request.args.get('modalidade')
        n = request.args.get('n', default=3, type=int)
        data = request.args.get('data')
        alvos = []

        if data:
            if '/' in data:
                dia, mes, ano = data.split('/')
                data = f'{ano}-{mes.zfill(2)}-{dia.zfill(2)}'
            variantes = [k for k, v in CFG_MODALIDADES.items() if v == mod] if mod else []
            q = "SELECT id, date FROM activities WHERE date = ?"
            p = [data]
            if variantes:
                q += f" AND type IN ({','.join('?' * len(variantes))})"
                p.extend(variantes)
            linhas = _db._exec(q + " LIMIT 1", tuple(p), fetch='all') or []
            alvos = [(str(r[0]), str(r[1])[:10]) for r in linhas]
        else:
            ac = aq_db.get_conn()
            q = "SELECT activity_id, data FROM aquecimento_rejeitadas"
            p = ()
            if mod:
                q += " WHERE modalidade = ?"
                p = (mod,)
            q += " ORDER BY data DESC LIMIT ?"
            p = p + (n,)
            alvos = [(r[0], r[1]) for r in ac.execute(q, p).fetchall()]

        if not alvos:
            return jsonify({'status': 'nao_encontrada',
                            'mensagem': 'nenhuma sessao para inspeccionar'}), 200

        import aquecimento_analyzer as aa
        saida = []
        for aid, dt in alvos:
            streams, _m = _db.get_streams(str(aid))
            if not streams:
                saida.append({'activity_id': aid, 'data': dt,
                              'erro': 'sem streams guardados'})
                continue
            dur_s = _duracao_atividade(aid)
            saida.append({
                'activity_id': aid, 'data': dt,
                **aqs.resumir_inicio(streams, duracao_s=dur_s,
                                     protocolo=aa.PROTOCOLOS.get(mod)),
                'diagnostico': aqs.diagnosticar_escada(
                    streams, mod, aa.PROTOCOLOS, duracao_s=dur_s)})

        return jsonify({'status': 'ok', 'modalidade': mod,
                        'protocolo_assumido': aa.PROTOCOLOS.get(mod),
                        'sessoes': saida})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/forcar_datas')
def api_aquecimento_forcar_datas():
    """Processa as datas dos JSON de calibracao -- as que o utilizador
    garante terem aquecimento.

    Para cada data: encontra a atividade, garante os streams (descarrega-os
    se faltarem) e analisa em modo assistido, relaxando a tolerancia ate
    encontrar a escada. Usa as metricas que existirem; se faltar SmO2 num
    bloco, o bloco conta na mesma com HR e as restantes.

    ?modalidade=Bike[&limite=40][&trazer_streams=1]
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import json as _json
        import db as _db
        import aquecimento_streams as aqs
        import aquecimento_analyzer as aa

        mod = request.args.get('modalidade')
        if not mod:
            return jsonify({'status': 'erro', 'mensagem': 'falta ?modalidade='}), 400
        limite = request.args.get('limite', default=40, type=int)
        trazer = request.args.get('trazer_streams') in ('1', 'true', 'sim')

        caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               'utils', f'calibracao_{mod.lower()}.json')
        if not os.path.exists(caminho):
            return jsonify({'status': 'erro',
                            'mensagem': f'{caminho} nao existe'}), 404
        with open(caminho) as f:
            datas = _json.load(f).get('datas', [])

        variantes = [k for k, v in CFG_MODALIDADES.items() if v == mod]
        det, rej, salt, sem_act, sem_str = 0, 0, 0, 0, 0
        niveis, motivos, exemplos = {}, {}, []

        for bruta in datas:
            if det + rej >= limite:
                break
            d = str(bruta).strip()
            if '/' in d:
                dia, mes, ano = d.split('/')
                d = f'{ano}-{mes.zfill(2)}-{dia.zfill(2)}'

            marcas = ",".join("?" * len(variantes)) if variantes else None
            q = "SELECT id FROM activities WHERE date = ?"
            p = [d]
            if marcas:
                q += f" AND type IN ({marcas})"
                p.extend(variantes)
            linha = _db._exec(q + " LIMIT 1", tuple(p), fetch='one')
            if not linha:
                sem_act += 1
                continue

            aid = str(linha[0])
            if aq_db.ja_analisada(aid, aqs.VERSAO_DETECTOR):
                salt += 1
                continue

            streams, _m = _db.get_streams(aid)
            if not streams and trazer:
                try:
                    import sync as _sync
                    _sync.sync_streams(aid)
                    streams, _m = _db.get_streams(aid)
                except Exception as e:
                    print(f"[FORCAR] sync_streams {aid}: {e}")
            if not streams:
                sem_str += 1
                continue

            r = aqs.analisar_assistido(streams, mod, aa.PROTOCOLOS,
                                       duracao_s=_duracao_atividade(aid))
            if r.get('detectado'):
                aq_db.salvar_blocos(aid, mod, d, r['blocos'], sync=False)
                det += 1
                nivel = r.get('nivel_deteccao', 'normal')
                niveis[nivel] = niveis.get(nivel, 0) + 1
            else:
                m = r.get('motivo', 'desconhecido')
                motivos[m] = motivos.get(m, 0) + 1
                aq_db.marcar_rejeitada(aid, mod, d, m,
                                       versao=aqs.VERSAO_DETECTOR)
                rej += 1
                if len(exemplos) < 3:
                    exemplos.append({'data': d, 'activity_id': aid,
                                     'watts_a_cada_2min': r.get('watts_a_cada_2min'),
                                     'duracao_s': r.get('duracao_s')})

        if det or rej:
            aq_db.sincronizar()

        return jsonify({
            'status': 'ok', 'modalidade': mod,
            'datas_no_ficheiro': len(datas),
            'detectados': det, 'niveis_usados': niveis,
            'rejeitados': rej, 'motivos': motivos,
            'ja_analisadas': salt,
            'sem_atividade_na_bd': sem_act,
            'sem_streams_guardados': sem_str,
            'exemplos_rejeitados': exemplos,
            'sugestao': ('junta &trazer_streams=1 para descarregar os streams '
                         'em falta (mais lento, respeita o limite da API)')
            if sem_str else None,
        })
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/ingerir')
def api_aquecimento_ingerir():
    """Analisa o aquecimento a partir dos STREAMS (Postgres), sem depender
    da fisiologia_intervalos.

    ?modalidade=Bike&limite=50   -- corre por blocos para nao demorar de mais.
    Idempotente: salta o que ja foi analisado.
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import db as _db
        import aquecimento_streams as aqs
        import aquecimento_analyzer as aa

        mod_alvo = request.args.get('modalidade')
        limite = request.args.get('limite', default=200, type=int)
        # buscar streams a API quando nao estao guardados. Sem isto, uma
        # sessao nova ficava eternamente em "sem_streams_guardados" e nunca
        # aparecia nas datas analisadas, por muito que se carregasse em
        # Actualizar -- que e' exactamente o sintoma reportado.
        buscar_api = request.args.get('buscar_api', '1') not in ('0', 'false')
        max_api = request.args.get('max_api', default=25, type=int)

        cond, params = ["type IS NOT NULL"], []
        if mod_alvo:
            variantes = [k for k, v in CFG_MODALIDADES.items() if v == mod_alvo]
            if variantes:
                cond.append("(" + " OR ".join(["type = ?"] * len(variantes)) + ")")
                params.extend(variantes)
        params.append(limite)

        linhas = _db._exec(
            f"""SELECT id, date, type FROM activities
                WHERE {' AND '.join(cond)}
                ORDER BY date DESC LIMIT ?""", tuple(params), fetch='all') or []

        det, rej, salt, sem_streams, motivos = 0, 0, 0, 0, {}
        hrr_api, hrr_feitos, hrr_erros = 0, 0, 0
        buscados, erros_api, sem_streams_ids = 0, {}, []
        for aid, data, tipo in linhas:
            mod = CFG_MODALIDADES.get(tipo, tipo)
            if mod not in aa.PROTOCOLOS:
                continue
            if mod_alvo and mod != mod_alvo:
                continue
            if aq_db.ja_analisada(str(aid), aqs.VERSAO_DETECTOR):
                salt += 1
                continue
            streams, _meta = _db.get_streams(str(aid))
            if not streams and buscar_api and buscados < max_api:
                try:
                    import api_client as _api
                    import aquecimento_hrr as _hrr_bs
                    # mesmo pedido e mesma montagem que o HRR (includeDefaults=true)
                    _api_streams, _, _err = _hrr_bs.buscar_streams_brutos(_api.icu_get, aid)
                    if not _err and _api_streams:
                        streams = _api_streams
                        buscados += 1
                except Exception as _e:
                    erros_api[str(_e)[:60]] = erros_api.get(str(_e)[:60], 0) + 1
            if not streams:
                sem_streams += 1
                sem_streams_ids.append(str(aid))
                continue
            r = aqs.analisar_streams(streams, mod, aa.PROTOCOLOS,
                                     duracao_s=_duracao_atividade(aid))
            data_iso = str(data)[:10] if data else None
            if r.get('detectado'):
                aq_db.salvar_blocos(str(aid), mod, data_iso, r['blocos'], sync=False)
                det += 1
                # HRR automatico: streams completos da API (nao a copia reduzida).
                # Respeita o mesmo limite de pedidos; o que ficar fora fica pendente
                # e e' calculado na proxima chamada.
                try:
                    import api_client as _api_h
                    import aquecimento_hrr as _hrr_ing
                    if buscar_api and hrr_api < max_api and not aq_db.hrr_processada(
                            str(aid), _hrr_ing.VERSAO_HRR):
                        hrr_api += 1
                        s_h, nomes_h, err_h = _hrr_ing.buscar_streams_brutos(_api_h.icu_get, str(aid))
                        if not err_h:
                            rh = _hrr_ing.hrr_por_degrau(
                                s_h, mod, aa.PROTOCOLOS,
                                duracao_s=_duracao_atividade(aid),
                                janelas=[(b['t_inicio_s'], b['t_fim_s'], b['watts_alvo'])
                                         for b in r['blocos']])
                            if rh.get('status') == 'sem_hr':
                                rh['tipos_recebidos'] = nomes_h
                            diag_h = None
                            if rh.get('status') == 'sem_degraus':
                                diag_h = _diagnostico_sem_degraus(s_h, mod, str(aid), data_iso)
                            sess_h, deg_h = _hrr_ing.registo_para_bd(
                                str(aid), mod, data_iso, rh, diagnostico=diag_h)
                            aq_db.salvar_hrr(sess_h, deg_h, _hrr_ing.VERSAO_HRR)
                            hrr_feitos += 1
                except Exception as _e_h:
                    hrr_erros += 1
                    app.logger.exception('aquecimento/ingerir HRR falhou (aid=%s): %s', aid, _e_h)
            else:
                m = r.get('motivo', 'desconhecido')
                aq_db.marcar_rejeitada(str(aid), mod, data_iso, m,
                                       versao=aqs.VERSAO_DETECTOR)
                motivos[m] = motivos.get(m, 0) + 1
                rej += 1

        if det or rej:
            aq_db.sincronizar()

        return jsonify({
            'status': 'ok', 'modalidade': mod_alvo,
            'atividades_vistas': len(linhas), 'detectados': det,
            'rejeitados': rej, 'ja_analisadas': salt,
            'streams_buscados_a_api': buscados,
            'limite_api_por_chamada': max_api,
            'hrr_calculados': hrr_feitos, 'hrr_erros': hrr_erros,
            'sem_streams_guardados': sem_streams,
            'sem_streams_ids': sem_streams_ids[:20],
            'erros_api': erros_api, 'motivos': motivos,
            'nota': (f'{buscados} sessoes tiveram os streams buscados a API '
                     f'nesta chamada (tecto {max_api}). Se sem_streams for > 0, '
                     'volta a correr -- cada chamada avanca mais um bloco'
                     if buscados or sem_streams else None)})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/faixa_sugerida/<modalidade>')
def api_fisiologia_faixa_sugerida(modalidade):
    """Faixa de watts util para esta modalidade (p10-p90 sem outliers)."""
    try:
        from tabs import tab_metabol as tm
        return jsonify({'status': 'ok', 'modalidade': modalidade,
                        **tm.faixa_watts_sugerida(modalidade)})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 500


@app.route('/api/fisiologia/qualidade')
def api_fisiologia_qualidade():
    """Quantos blocos chegaram a estabilizar, por metrica e modalidade.

    Um bloco onde a metrica nao estabilizou nao mede o efeito daquela
    potencia -- mede um ponto qualquer do caminho ate la. Isto diz quantos
    dos dados estao nessa situacao.
    """
    try:
        import drive_db_fisiologia as ddf
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'utils'))
        import fisiologia_ingestor as ing
        conn = ddf.get_conn()
        # a migracao so corria dentro de gravar(); sem ingestao nova as
        # colunas nunca eram criadas e este endpoint rebentava
        criadas = ing.garantir_colunas(conn)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(fisiologia_intervalos)")}
        out = {}
        for m in ('hr', 'smo2', 'resp', 'dfa1', 'rra1'):
            c_plat, c_tau = f'{m}_atingiu_plateau', f'{m}_tau_s'
            if c_plat not in cols or c_tau not in cols:
                continue
            c_fi = f'{m}_tau_fiavel'
            tem_fi = c_fi in cols
            filtro_tau = f"CASE WHEN {c_fi} = 1 THEN {c_tau} END" if tem_fi else c_tau
            linhas = conn.execute(
                f"""SELECT modalidade, COUNT(*) AS n,
                           SUM(CASE WHEN {c_plat} = 1 THEN 1 ELSE 0 END) AS estab,
                           ROUND(AVG({filtro_tau}), 1) AS tau_medio,
                           COUNT({filtro_tau}) AS n_tau
                    FROM fisiologia_intervalos
                    WHERE valido = 1 AND {c_plat} IS NOT NULL
                    GROUP BY modalidade""").fetchall()
            out[m] = {r[0]: {'n': r[1], 'estabilizados': r[2],
                             'pct': round(100.0 * r[2] / r[1], 1) if r[1] else 0,
                             'tau_medio_s': r[3],
                             'bloco_minimo_sugerido_s': round(3 * r[3]) if r[3] else None,
                             'n_com_tau_fiavel': r[4],
                             'origem': ('ingestor' if r[3] is not None
                                        else 'processo anterior (sem tau)')}
                      for r in linhas}
        qual = {}
        if 'dfa1_qualidade' in cols:
            qual = {r[0]: r[1] for r in conn.execute(
                """SELECT dfa1_qualidade, COUNT(*) FROM fisiologia_intervalos
                   WHERE valido = 1 AND dfa1_qualidade IS NOT NULL
                   GROUP BY dfa1_qualidade""").fetchall()}
        preenchidas = sum(1 for mm in out.values()
                          for v in mm.values() if v.get('n'))
        return jsonify({'status': 'ok',
                        'colunas_criadas_agora': criadas,
                        'plateau_por_metrica': out,
                        'dfa1_artefactos': qual,
                        'como_ler': (
                            'tau_medio_s = null significa que a linha foi '
                            'gravada por um processo anterior, que calculou '
                            'atingiu_plateau por um criterio que desconhecemos. '
                            'Essas percentagens NAO vem do calculo novo. Só '
                            'depois de reprocessar com ?refazer=1 e que passam '
                            'a ser comparaveis.'),
                        'aviso': ('sem dados de cinetica: as atividades ja '
                                  'ingeridas foram gravadas antes destes campos. '
                                  'Corre /api/fisiologia/ingerir?refazer=1 para '
                                  'as reprocessar')
                        if not preenchidas else None,
                        'nota': ('bloco_minimo_sugerido = 3 x tau: abaixo disso a '
                                 'metrica nao chega ao valor que aquela potencia '
                                 'produz, e a media do bloco subestima o efeito')})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/metabol/vo2max_moxy/<modalidade>')
def api_metabol_vo2max_moxy(modalidade):
    """VO2max previsto pelo Moxy (SmO2×FC repouso, Peikon/NNOXX) e, para
    Row/Ski, pelo teste de 2000 m — comparados com o VO2max do modelo
    (Hawley/Mader) já calculado no Perfil Metabólico.

    ?peso=  ?pvo2max_hawley=  ?w_at=  — vêm do que já está carregado no
    frontend, para não recalcular o modelo aqui outra vez.
    """
    try:
        import drive_db_perfil as ddp
        import perfil_metabolico as pmet
        peso = request.args.get('peso', type=float)
        pvo2_hawley = request.args.get('pvo2max_hawley', type=float)
        w_at = request.args.get('w_at', type=float)

        cn = ddp.get_conn()
        r = cn.execute(
            "SELECT vo2max_previsto, vo2max_plausivel, data, activity_id "
            "FROM moxy_analises "
            "WHERE modalidade=? AND vo2max_previsto IS NOT NULL "
            "ORDER BY data DESC LIMIT 1", (modalidade,)).fetchone()

        # Teste de 2000 m — só faz sentido para Row/Ski. Procura-se
        # pela TAG "2km" (não pela distância — a distância registada varia
        # com GPS/ergómetro e não é fiável para identificar o teste certo).
        #
        # A coluna `type` na base guarda o tipo EM BRUTO da Intervals.icu
        # (ex.: "Rowing"), não a modalidade já mapeada ("Row") — filtrar
        # com "WHERE type=?" e a modalidade nunca batia certo. Mapeia-se
        # tipo→modalidade em Python, com TYPE_MAP, como já se faz no
        # endpoint de estilos recentes.
        teste_2km = None
        if modalidade in ('Row', 'Ski') and peso:
            import db as _db
            from config import TYPE_MAP
            import re as _re
            import json as _json
            linhas = _db._exec(
                "SELECT id, date, type, avg_watts, distance_m, "
                "moving_time, raw FROM activities "
                "WHERE raw IS NOT NULL AND avg_watts IS NOT NULL "
                "ORDER BY date DESC", fetch='all') or []
            padrao_2km = _re.compile(r'2\s*[\-]?\s*k\s*m', _re.I)
            for aid2, data2, tipo2, watts2, dist2, dur2, raw2 in linhas:
                if TYPE_MAP.get(tipo2) != modalidade:
                    continue
                try:
                    j2 = raw2 if isinstance(raw2, dict) else _json.loads(raw2)
                except Exception:
                    continue
                tt = j2.get('tags')
                if isinstance(tt, str):
                    tags2 = [x.strip() for x in tt.split(',') if x.strip()]
                else:
                    tags2 = [str(x).strip() for x in (tt or []) if x]
                if not any(padrao_2km.search(t) for t in tags2):
                    continue
                # psycopg devolve DOUBLE PRECISION como Decimal, nao
                # float -- watts2/peso rebentava com TypeError sem isto
                watts2 = float(watts2) if watts2 is not None else None
                dist2 = float(dist2) if dist2 is not None else None
                dur2 = float(dur2) if dur2 is not None else None
                v2km = pmet.vo2max_2km_erg(watts2, peso, duracao_s=dur2)
                if v2km:
                    teste_2km = {
                        'vo2max_2km': round(v2km, 1),
                        'watts_medio_2km': round(watts2),
                        'distancia_m': round(dist2) if dist2 else None,
                        'duracao_s': round(dur2) if dur2 else None,
                        'corrigido_pela_duracao': bool(dur2),
                        'data': str(data2)[:10], 'activity_id': aid2,
                        'pvo2max_2km_w': round(watts2),
                        'aviso': ('adaptação da fórmula de Hawley a um '
                                 'teste de 2 km — não é uma equação '
                                 'publicada e validada especificamente '
                                 'para ergómetros'),
                    }
                break  # a mais recente com a tag — já não se procura mais

        if not r and not teste_2km:
            return jsonify({'status': 'sem_dados',
                            'mensagem': ('nenhuma sessão Moxy com VO2max '
                                        'gravado nem teste de 2 km '
                                        'encontrado para esta modalidade')})

        fora = {'status': 'ok', 'teste_2km': teste_2km}

        if r:
            vo2_moxy, plausivel, data, aid = r
            fora['vo2max_moxy'] = round(vo2_moxy, 1)
            fora['plausivel'] = bool(plausivel)
            fora['data'] = data
            fora['activity_id'] = aid
            if not plausivel:
                fora['aviso'] = ('o VO2max do Moxy desta sessão foi '
                                 'marcado como implausível — a comparação '
                                 'existe mas não é de confiar')

        if not peso:
            fora.setdefault('aviso', 'sem peso — não dá para converter em watts')
            return jsonify(fora)

        if r:
            pvo2_moxy_w = round(vo2_moxy * peso / 12.5)
            fora['pvo2max_moxy_w'] = pvo2_moxy_w
            if w_at:
                fora['fractional_utilization_moxy_pct'] = round(
                    w_at / pvo2_moxy_w * 100, 1)

        # comparações entre os pares que existirem: Hawley×Moxy,
        # Hawley×2km, Moxy×2km — cada uma só aparece se os dois lados
        # tiverem valor
        comparacoes = []
        candidatos = []
        if pvo2_hawley:
            candidatos.append(('Hawley (modelo)', pvo2_hawley))
        if r:
            candidatos.append(('Moxy (SmO2×FC repouso)', pvo2_moxy_w))
        if teste_2km:
            candidatos.append(('Teste de 2 km', teste_2km['pvo2max_2km_w']))
        for i in range(len(candidatos)):
            for j in range(i + 1, len(candidatos)):
                nome_a, w_a = candidatos[i]
                nome_b, w_b = candidatos[j]
                delta = w_b - w_a
                delta_pct = round(delta / w_a * 100, 1) if w_a else None
                if delta_pct is None:
                    continue
                comparacoes.append({
                    'a': nome_a, 'b': nome_b,
                    'pvo2max_a_w': round(w_a), 'pvo2max_b_w': round(w_b),
                    'delta_w': round(delta), 'delta_pct': delta_pct,
                    'concordam': abs(delta_pct) <= 10,
                })
        fora['comparacoes'] = comparacoes
        return jsonify(fora)
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/metabol/rpe_pontos/<modalidade>')
def api_metabol_rpe_pontos(modalidade):
    """RPE gravado, com os watts do bloco, para todas as sessões da
    modalidade — para as zonas do Perfil Metabólico mostrarem o RPE
    que corresponde a cada uma.

    O RPE alinha-se pelos WATTS do bloco, não por FC nem por SmO2: os
    watts são a única grandeza comum entre uma sessão Moxy e as zonas do
    perfil metabólico, que também são definidas em watts.
    """
    try:
        import drive_db_perfil as ddp
        cn = ddp.get_conn()
        linhas = cn.execute(
            """SELECT r.watts_medio, r.rpe
                 FROM moxy_rpe r
                 JOIN moxy_analises a ON a.activity_id = r.activity_id
                WHERE a.modalidade = ? AND r.watts_medio IS NOT NULL
             ORDER BY r.watts_medio""", (modalidade,)).fetchall()
        pontos = [{'watts_medio': round(r[0]), 'rpe': int(r[1])}
                  for r in linhas]
        return jsonify({'status': 'ok', 'modalidade': modalidade,
                        'pontos': pontos, 'n': len(pontos)})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/metabol/custom_fields')
def api_metabol_custom_fields():
    """Descobre que campos existem mesmo no JSON das atividades.

    Nao ha lista fixa de custom fields: cada atleta configura os seus. Isto
    varre o 'raw' guardado e devolve os campos numericos com a frequencia,
    o intervalo de valores e um exemplo, para se decidir quais servem para
    montar limiares.

    ?contem=lt&limite=400  -- filtra pelo nome
    """
    try:
        import json as _json
        import db as _db
        filtro = (request.args.get('contem') or '').lower()
        limite = request.args.get('limite', default=400, type=int)

        linhas = _db._exec(
            "SELECT type, raw FROM activities WHERE raw IS NOT NULL "
            "ORDER BY date DESC LIMIT ?", (limite,), fetch='all') or []

        campos = {}
        for tipo, raw in linhas:
            try:
                d = raw if isinstance(raw, dict) else _json.loads(raw)
            except Exception:
                continue
            mod = CFG_MODALIDADES.get(tipo, tipo)
            for k, v in (d or {}).items():
                if isinstance(v, bool) or v is None:
                    continue
                if not isinstance(v, (int, float)):
                    continue
                if filtro and filtro not in k.lower():
                    continue
                c = campos.setdefault(k, {'n': 0, 'min': v, 'max': v,
                                          'exemplo': v, 'modalidades': {}})
                c['n'] += 1
                c['min'] = min(c['min'], v)
                c['max'] = max(c['max'], v)
                c['modalidades'][mod] = c['modalidades'].get(mod, 0) + 1

        # candidatos a limiar: nome sugestivo e valores plausiveis
        def _e_limiar(nome, info):
            n = nome.lower()
            pistas = ('lt1', 'lt2', 'vt1', 'vt2', 'threshold', 'limiar', 'aet',
                      'ant', 'mlss', 'ftp', 'cp', 'vo2', 'lactate', 'lactato',
                      'hrvt', 'fatmax', 'vlamax', 'pmax', 'mmp')
            return any(p in n for p in pistas)

        ordenados = sorted(campos.items(), key=lambda kv: -kv[1]['n'])
        return jsonify({
            'status': 'ok',
            'atividades_analisadas': len(linhas),
            'campos_numericos': len(campos),
            'candidatos_a_limiar': {k: v for k, v in ordenados if _e_limiar(k, v)},
            'todos': {k: {'n': v['n'], 'min': v['min'], 'max': v['max'],
                          'modalidades': v['modalidades']}
                      for k, v in ordenados[:120]},
            'nota': ('usa ?contem=lt para filtrar. Os candidatos sao escolhidos '
                     'pelo nome; confirma os valores antes de os usar como limiar')})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/metabol/limiares_externos/<modalidade>')
def api_metabol_limiares_externos(modalidade):
    """Rota. A logica vive em limiares_externos_dados, para o historico a
    poder gravar sem fazer um pedido HTTP a nos proprios."""
    corpo = limiares_externos_dados(modalidade, request.args)
    return jsonify(corpo), (200 if corpo.get('status') != 'erro' else 500)


# CP - MLSS medio (Micheli et al., PeerJ 2025: 12.42 W, LoA -19 a +44 W)
CP_MENOS_MLSS_W = 12


def _ultima_analise_moxy(modalidade):
    """Ultima analise gravada na tab Moxy para esta modalidade.

    Vive aqui e no perfil_metabolico porque o grafico de validacao externa
    e' desenhado a partir do PMEXT, e a tabela a partir do PM. Ter so' num
    deles fazia as riscas aparecerem ou nao conforme a ordem de
    carregamento -- que era o que estava a acontecer.
    """
    try:
        import drive_db_perfil as ddp
        cn = ddp.get_conn()
        r = cn.execute(
            """SELECT data, perfil, bp1_w, bp1_bpm, bp2_w, bp2_bpm,
                      bp2_origem, versao_analise, activity_id
                 FROM moxy_analises WHERE modalidade = ?
                ORDER BY data DESC LIMIT 1""", (modalidade,)).fetchone()
        cn.close()
        if not r:
            return {'sem_dados': True,
                    'motivo': ('nenhuma análise gravada para esta '
                               'modalidade. Vai à tab Moxy, escolhe uma '
                               'sessão e carrega em "Gravar análise"')}
        return {'data': r[0], 'perfil': r[1], 'bp1_w': r[2], 'bp1_bpm': r[3],
                'bp2_w': r[4], 'bp2_bpm': r[5], 'bp2_origem': r[6],
                'versao': r[7], 'activity_id': r[8],
                'lt1_reox_w': r[9] if len(r) > 9 else None,
                'lt1_reox_entre': ([r[10], r[11]]
                                   if len(r) > 11 and r[10] else None),
                'mlss_dessat_w': r[12] if len(r) > 12 else None,
                'mlss_dessat_entre': ([r[13], r[14]]
                                      if len(r) > 14 and r[13] else None),
                'nota': ('última sessão com Moxy desta modalidade. Não é '
                         'média de várias: é a mais recente, porque o '
                         'breakpoint muda com a forma'),
                **_range_verificado_vst(r[8])}
    except Exception as e:
        return {'erro': f'{type(e).__name__}: {e}'}


def _range_verificado_vst(moxy_activity_id):
    """Range Dia1×Dia2 ja' persistido em vst_conjuntos (Verificação VST),
    pelo mesmo moxy_activity_id -- nada recalculado, so' lido.
    """
    if not moxy_activity_id:
        return {}
    try:
        import drive_db_perfil as ddp
        cn = ddp.get_conn()
        r = cn.execute(
            "SELECT bp1_status, bp2_status, dia1_bp1_w, dia2_bp1_w, "
            "dia1_bp2_w, dia2_bp2_w FROM vst_conjuntos "
            "WHERE moxy_activity_id = ? ORDER BY analisado_em DESC LIMIT 1",
            (moxy_activity_id,)).fetchone()
        cn.close()
        if not r or r[0] is None:
            return {}
        fora = {}
        if r[2] is not None and r[3] is not None:
            fora['lt1_range_verificado'] = [round(min(r[2], r[3]), 1),
                                            round(max(r[2], r[3]), 1)]
            fora['lt1_range_status'] = r[0]
        if r[4] is not None and r[5] is not None:
            fora['lt2_range_verificado'] = [round(min(r[4], r[5]), 1),
                                            round(max(r[4], r[5]), 1)]
            fora['lt2_range_status'] = r[1]
        return fora
    except Exception:
        return {}


# Campos que precisam de intensidades que o aquecimento em escada NUNCA
# atinge. O aquecimento deste atleta vai de ~72 a ~158 W:
#
#   AeT      mediana 107 W  ->  fica NO MEIO da rampa. Atravessado.
#   MSS      mediana 159 W  ->  mesmo no topo. Atravessado por pouco.
#   PBP      mediana 185 W  ->  acima da rampa.
#   Pvo2max  mediana 255 W  ->  100 W acima do topo.
#
# Os dois primeiros sao medidos de verdade em quase todas as sessoes, e
# filtrar so' tiraria dados. Os dois ultimos nao: o valor vem de outro
# sitio da sessao, e uma mediana de 244 valores em que a maioria e' o pico
# de uma rodagem nao estima a potencia aerobia maxima -- estima picos de
# rodagem.
#
# Por isso o filtro e' estreito de proposito. Filtrar nao acrescenta
# dados, so' tira; so' se justifica onde o valor nao filtrado nao mede o
# que diz medir.
CAMPOS_QUE_EXIGEM_MAXIMO = ('pvo2max', 'pbp', 'lthrdetected')

# Tipos de sessao onde um esforco quase maximo e' plausivel.
TIPOS_COM_ESFORCO_MAXIMO = ('escada (teste de degraus)',
                            'blocos repetidos',
                            'intervalado por tempo',
                            'intervalado com descanso variável',
                            'intervalado irregular')


def _tipo_por_sessao(modalidade, dias=1095):
    """{id: tipo de sessão} a partir do interval_summary já guardado."""
    try:
        import json as _json
        import db as _db
        from config import TYPE_MAP
        import os as _o
        import sys as _s
        _s.path.insert(0, _o.path.join(
            _o.path.dirname(_o.path.abspath(__file__)), 'utils'))
        import mnirs as _mn

        corte = (datetime.now() - timedelta(days=dias)).strftime('%Y-%m-%d')
        cond, args = ["raw IS NOT NULL", "date >= ?"], [corte]
        if modalidade:
            vs = [k for k, v in TYPE_MAP.items() if v == modalidade]
            if vs:
                cond.append(f"type IN ({','.join('?' * len(vs))})")
                args += vs
        linhas = _db._exec(
            f"SELECT id, date, raw FROM activities WHERE {' AND '.join(cond)}",
            tuple(args), fetch='all') or []
        fora = {}
        for aid, data, raw in linhas:
            try:
                j = raw if isinstance(raw, dict) else _json.loads(raw)
            except Exception:
                continue
            isum = (j or {}).get('interval_summary')
            if not (isinstance(isum, list) and isum
                    and isinstance(isum[0], str)):
                continue
            try:
                c = _mn.classificar_de_summary(isum)
                if c.get('ok'):
                    fora[str(data)[:10]] = c['tipo']
            except Exception:
                pass
        return fora
    except Exception:
        return {}


def _treino_sugerido(modalidade):
    """Categorias de treino com os watts e bpm DESTE atleta.

    Fica no perfil metabólico e não na tab Moxy porque é aqui que estão as
    âncoras: os limiares, a relação HR-Watts e a FC máxima. Na tab Moxy
    haveria que ir buscar tudo isto de volta.
    """
    try:
        import os as _o
        import sys as _s
        _s.path.insert(0, _o.path.join(
            _o.path.dirname(_o.path.abspath(__file__)), 'utils'))
        import intervencoes as _iv

        mx = _ultima_analise_moxy(modalidade) or {}
        # com_ancoras=False, OBRIGATORIAMENTE.
        #
        # Com True, o perfil_metabolico_dados chama o
        # limiares_externos_dados para ir buscar o consenso, e esse chama
        # de volta o _treino_sugerido -> recursao infinita, e a tab fica
        # em "a calcular..." para sempre.
        #
        # E' a MESMA armadilha que ja' apanhou este projecto uma vez, entre
        # o perfil_metabolico_dados e o limiares_externos_dados. Qualquer
        # funcao nova chamada a partir do limiares_externos tem de usar
        # com_ancoras=False.
        try:
            pm, _ = perfil_metabolico_dados(modalidade, {}, com_ancoras=False)
            pm = pm or {}
        except Exception:
            pm = {}
        anc = pm.get('ancoras') or {}
        lim = pm.get('limiares') or {}
        zonas = pm.get('zonas_semaforo') or []
        fc_max = None
        if zonas:
            fc_max = max((z.get('ate_bpm') or 0) for z in zonas) or None

        r = _iv.alvos_para_atleta(
            fc_max=fc_max,
            lt1_w=anc.get('lt1_w_usado') or lim.get('lt1_w'),
            lt2_w=anc.get('lt2_w_usado') or lim.get('lt2_w'),
            lt1_bpm=anc.get('lt1_bpm'),
            lt2_bpm=anc.get('lt2_bpm'),
            smo2_max=mx.get('smo2max'))
        r['origem_das_ancoras'] = anc.get('origem')
        r['limitador_conhecido'] = mx.get('perfil')
        r['ok'] = True
        return r
    except Exception as e:
        return {'ok': False, 'erro': f'{type(e).__name__}: {e}'}


def _campos_do_moxy(modalidade):
    """BP1 e BP2 do SmO2 como campos MEDIDOS, para entrarem no consenso.

    O BP1 vem de um sensor óptico no músculo. Não tem nada a ver com a
    curva de potência nem com os MMP — é a medição mais independente do
    modelo que existe neste dashboard, e estava fora da tabela de
    validação enquanto campos derivados da curva lá estavam.

    Entram com n=1: são de UMA sessão, a mais recente. Isso conta contra
    eles no peso do consenso, e é justo — mas n=1 de uma medição óptica
    vale mais do que n=350 de um cálculo que parte dos mesmos MMP que o
    modelo.
    """
    mx = _ultima_analise_moxy(modalidade) or {}
    if mx.get('sem_dados') or mx.get('erro'):
        return {'ok': False, 'motivo': mx.get('motivo') or mx.get('erro')}
    fora = []
    for chave, w, bpm, grupo, rot in (
            # o bpm vem a None quando a cinta congelou nessa sessão: o
            # api_moxy não o grava, e aqui não se inventa
            ('BP1_SmO2', mx.get('bp1_w'), mx.get('bp1_bpm'), 'aerobio',
             'BP1 SmO2'),
            ('BP2_SmO2', mx.get('bp2_w'), mx.get('bp2_bpm'), 'limiar',
             'BP2 SmO2'),
            # as duas transicoes do protocolo de degraus, medidas
            # opticamente: a reoxigenacao marca o primeiro limiar, o fim
            # da estabilizacao marca o segundo
            ('LT1_reox', mx.get('lt1_reox_w'), None, 'aerobio',
             'Reoxigenação (Yogev)'),
            ('MLSS_dessat', mx.get('mlss_dessat_w'), None, 'limiar',
             'Dessaturação (Rogers)')):
        if w is None:
            continue
        # Um bpm gravado quando a cinta congelou não é medição. As
        # gravações novas já não o trazem, mas as antigas trazem — e essas
        # continuam na base.
        _bpm_ok = bpm and 40 < float(bpm) < 220
        fora.append({
            'chave': chave, 'rotulo': rot, 'grupo': grupo,
            'fonte': 'medido',
            'watts_medido': round(float(w), 1),
            'hr_medido': round(float(bpm)) if _bpm_ok else None,
            'hr_descartado': (round(float(bpm))
                              if bpm and not _bpm_ok else None),
            'quartis': {'n': 1, 'p50': round(float(w), 1)},
            'data': mx.get('data'),
            'origem': mx.get('bp2_origem') or 'análise Moxy',
            'nota': ('sensor óptico no músculo — independente da curva de '
                     'potência e dos MMP. Uma sessão só'),
        })
    return {'ok': bool(fora), 'campos': fora, 'data': mx.get('data'),
            'perfil': mx.get('perfil'),
            'aviso': ('vêm de UMA sessão. Contam pouco no peso, mas são a '
                      'única medição verdadeiramente independente do modelo'
                      if fora else None)}


def _filtrar_por_tipo(modalidade, por_data):
    """Mediana filtrada vs não filtrada, para os campos que exigem máximo.

    Mostra as DUAS, e não substitui uma pela outra: assim vê-se o efeito
    do filtro em vez de se acreditar nele.
    """
    tipos = _tipo_por_sessao(modalidade)
    if not tipos:
        return {'ok': False,
                'motivo': ('não foi possível classificar as sessões: sem '
                           'interval_summary no JSON guardado')}

    def _med(vs):
        vs = sorted(v for v in vs if v is not None)
        if not vs:
            return None
        n = len(vs)
        return vs[n // 2] if n % 2 else (vs[n // 2 - 1] + vs[n // 2]) / 2

    fora = {}
    for campo, valores in (por_data or {}).items():
        if campo.lower() not in CAMPOS_QUE_EXIGEM_MAXIMO:
            continue
        todos = list(valores.values())
        com_max = [v for d, v in valores.items()
                   if tipos.get(d) in TIPOS_COM_ESFORCO_MAXIMO]
        sem_tipo = [v for d, v in valores.items() if d not in tipos]
        m_todos, m_max = _med(todos), _med(com_max)
        dif = ((m_max - m_todos) / m_todos * 100
               if m_todos and m_max else None)
        fora[campo] = {
            'todas': {'n': len(todos),
                      'mediana': round(m_todos, 1) if m_todos else None},
            'com_esforco_maximo': {
                'n': len(com_max),
                'mediana': round(m_max, 1) if m_max else None},
            'sem_classificacao': len(sem_tipo),
            'diferenca_pct': round(dif, 1) if dif is not None else None,
            'recomendado': 'com_esforco_maximo',
        }

    return {
        'ok': True, 'campos': fora,
        'n_sessoes_classificadas': len(tipos),
        'tipos_aceites': list(TIPOS_COM_ESFORCO_MAXIMO),
        'porque_so_estes': (
            'o aquecimento em escada vai de ~72 a ~158 W. O AeT (mediana '
            '107 W) e o MSS (159 W) são atravessados por essa rampa e são '
            'medidos de verdade em quase todas as sessões — filtrá-los só '
            'tirava dados. O Pvo2max (255 W) e o PBP (185 W) ficam acima do '
            'topo da rampa: o valor vem de outro sítio da sessão, e a '
            'mediana de 244 valores estima picos de rodagem, não potência '
            'aeróbia máxima'),
        'nota': ('mostram-se as duas medianas de propósito. O filtro não '
                 'acrescenta dados, só tira — a decisão de o usar deve ser '
                 'tomada a ver o efeito, não por confiança no critério'),
    }


def _correlacao_campos(por_data):
    """Spearman entre campos, sobre as sessoes em comum a cada par."""
    try:
        import os as _o
        import sys as _s
        _s.path.insert(0, _o.path.join(
            _o.path.dirname(_o.path.abspath(__file__)), 'utils'))
        import correlacao_campos as _cc
        return _cc.correlacionar(por_data)
    except Exception as e:
        return {'ok': False, 'erro': f'{type(e).__name__}: {e}'}


# veredictos por modalidade (rotulo -> veredicto), para uma modalidade sem
# testes Moxy herdar o 'erro' de um campo que falha em todas as outras
_VEREDICTOS_POR_MOD = {}


def _fiabilidade_dos_campos(modalidade, saida, marcos, peso, sem_heranca=False):
    """Poe em cada campo de 'saida' o veredicto do backtest (fidedigno,
    possivel, erro, configuracao, sem_teste) e devolve o resumo e a
    evolucao por season para a pagina. Nunca falha o pedido."""
    try:
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'utils'))
        import fiabilidade_campos as fc
        from config import season_de
        # testes Moxy gravados desta modalidade
        testes = []
        try:
            import drive_db_moxy_vst as _mv
            _cn = _mv.get_moxy_vst_conn()
            try:
                testes = [t for t in _mv.listar_moxy_limiares(_cn, modalidade)
                          if t.get('bp1_w') or t.get('bp2_w')]
            finally:
                _cn.close()
        except Exception:
            testes = []
        # CP gravado de cada season (o ultimo de cada uma)
        cp_sea = {}
        try:
            import drive_db_perfil as _ddp
            _cn = _ddp.get_conn()
            for sea, cp in _cn.execute(
                    "SELECT season, cp_w FROM cp_resultados WHERE modalidade = ? "
                    "AND season IS NOT NULL ORDER BY data_referencia",
                    (modalidade,)).fetchall():
                if cp:
                    cp_sea[sea] = float(cp)
            _cn.close()
        except Exception:
            cp_sea = {}

        def _sd(d):
            return season_de(str(d)[:10], marcos) if d else None

        avaliados = {}
        for c in saida:
            if fc._e_medido(c):
                continue
            r = fc.avaliar_campo(c, testes, cp_sea, _sd, peso)
            avaliados[c.get('rotulo')] = r
        if testes:
            _VEREDICTOS_POR_MOD[modalidade] = {k: v['veredicto']
                                               for k, v in avaliados.items()}
        elif not sem_heranca:
            # sem testes: herda das modalidades que os tem
            for outra in ('Bike', 'Row', 'Ski', 'Run'):
                if outra != modalidade and outra not in _VEREDICTOS_POR_MOD:
                    try:
                        limiares_externos_dados(outra, {'todas': '1',
                                                        '_sem_heranca': '1'})
                    except Exception:
                        pass
            outras = [v for k, v in _VEREDICTOS_POR_MOD.items() if k != modalidade]
            for rot, r in avaliados.items():
                if r['veredicto'] == 'sem_teste':
                    v, porque = fc.herdar('sem_teste', rot, outras)
                    if porque:
                        r['veredicto'], r['motivo'] = v, porque
        for c in saida:
            r = avaliados.get(c.get('rotulo'))
            if r:
                c['veredicto'] = r['veredicto']
                c['fiabilidade'] = r
        # ordem cronologica: pelo inicio de cada season (marcos) ou pelo
        # proprio nome ('January 2026')
        _ini = {nome: ini for ini, nome in (marcos or [])}

        def _ordem(sea):
            if _ini.get(sea):
                return _ini[sea]
            try:                       # 'January 2026' -> '2026-01'
                return datetime.strptime(sea, '%B %Y').strftime('%Y-%m')
            except Exception:
                return str(sea)
        seasons = sorted({s for c in saida for s in (c.get('p50_por_season') or {})}
                         | set(cp_sea), key=_ordem)
        return {'ok': True, 'n_testes_moxy': len(testes),
                'testes': [{'data': t.get('data'), 'season': _sd(t.get('data')),
                            'bp1_w': t.get('bp1_w'), 'bp2_w': t.get('bp2_w'),
                            'bp1_bpm': t.get('bp1_bpm'), 'bp2_bpm': t.get('bp2_bpm'),
                            'cp_w': cp_sea.get(_sd(t.get('data')))}
                           for t in testes],
                'campos': [{'rotulo': k, 'rotulo_veredicto': fc.ROTULO.get(v['veredicto']),
                            **v} for k, v in avaliados.items()],
                'evolucao': fc.evolucao(saida, testes, cp_sea, _sd, peso, seasons),
                'regras': {'fidedigno_pct': fc.FIDEDIGNO_PCT, 'possivel_pct': fc.POSSIVEL_PCT,
                           'fidedigno_bpm': fc.FIDEDIGNO_BPM, 'possivel_bpm': fc.POSSIVEL_BPM}}
    except Exception as e:
        return {'ok': False, 'erro': f'{type(e).__name__}: {e}'}


def limiares_externos_dados(modalidade, args):
    """Campos da Intervals.icu que estimam o mesmo que o modelo, com quartis.

    O modelo de Mader parte de potencias maximas; estes campos vem dos
    streams de cada sessao. Sao dois caminhos independentes para as mesmas
    grandezas -- EBP contra LT2, MSS contra LT1, Pvo2max contra o MAP,
    Fractional Utilization contra MLSS/MAP. E' a unica validacao externa
    disponivel sem laboratorio: se divergirem de forma sistematica, o
    modelo nao esta a descrever este atleta.

    Quartis em vez de media: estes campos sao estimados sessao a sessao e
    tem cauda pesada (sessoes curtas, aquecimentos, falhas de sensor). A
    mediana e o intervalo p25-p75 dizem mais do que uma media puxada por
    dois outliers.

    ?season=January 2026 (default: activa) | ?todas=1 para ignorar a season
    """
    try:
        args = _Args(args)
        import json as _json
        import db as _db
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'utils'))
        import perfil_metabolico as pmet
        from config import season_de
        try:
            from api_client import seasons_do_atleta
            marcos = seasons_do_atleta() or []
        except Exception:
            marcos = []

        variantes = [k for k, v in CFG_MODALIDADES.items() if v == modalidade]
        if not variantes:
            return {'status': 'erro',
                            'mensagem': f'modalidade desconhecida: {modalidade}'}

        linhas = _db._exec(
            f"""SELECT date, raw FROM activities
                WHERE raw IS NOT NULL AND type IN ({','.join('?' * len(variantes))})
                ORDER BY date DESC""", tuple(variantes), fetch='all') or []
        if not linhas:
            return {'status': 'sem_dados',
                            'mensagem': f'sem actividades para {modalidade}'}

        hoje = datetime.now().strftime('%Y-%m-%d')
        todas = args.get('todas') in ('1', 'true', 'sim')
        season_pedida = args.get('season') or season_de(hoje, marcos)

        # 1a passagem: que nomes existem mesmo no JSON deste atleta.
        # Sem limite: cortar nas 400 mais recentes fazia com que um campo
        # que so' existisse em sessoes antigas nem chegasse a ser
        # descoberto.
        nomes = set()
        for _d, raw in linhas:
            try:
                j = raw if isinstance(raw, dict) else _json.loads(raw)
            except Exception:
                continue
            nomes.update(k for k, v in (j or {}).items()
                         if isinstance(v, (int, float)) and not isinstance(v, bool))
        encontrados, duplicados = pmet.mapear_campos_externos(nomes)

        # tudo o que existe e nao foi reconhecido: e' aqui que aparecem os
        # nomes reais dos custom fields que faltam no registo, sem ser
        # preciso adivinhar como e' que o atleta os escreveu
        from config import STD_FIELDS as _STD
        nao_reconhecidos = sorted(
            n for n in nomes
            if n not in encontrados and n not in _STD
            and not n.startswith('icu_') and not n.startswith('Z')
        )

        # 2a passagem: recolher valores
        recolha = {n: [] for n in encontrados}
        recolha_season = {n: [] for n in encontrados}
        # valor por DATA, para correlacionar campos entre si. So' se
        # comparam campos medidos na MESMA sessao -- correlacionar medianas
        # de janelas diferentes daria relacoes entre coisas que nunca
        # coexistiram.
        por_data = {n: {} for n in encontrados}
        ultimo = {}
        por_season = {n: {} for n in encontrados}
        for data, raw in linhas:
            try:
                j = raw if isinstance(raw, dict) else _json.loads(raw)
            except Exception:
                continue
            d10 = str(data)[:10] if data else None
            sea = season_de(d10, marcos)
            for nome in encontrados:
                v = (j or {}).get(nome)
                if v is None or isinstance(v, bool) or not isinstance(v, (int, float)):
                    continue
                recolha[nome].append(float(v))
                if d10:
                    por_data[nome][d10] = float(v)
                por_season[nome].setdefault(sea, []).append(float(v))
                if sea == season_pedida:
                    recolha_season[nome].append(float(v))
                if nome not in ultimo:      # linhas vem por data decrescente
                    ultimo[nome] = {'valor': round(float(v), 2), 'data': d10,
                                    'season': sea}

        # ── DFA-a1 individualizado das escadas de aquecimento ─────────
        # Entra como se fosse mais um campo, para ser comparado com os
        # outros nas mesmas condicoes.
        a1_indiv = {}
        try:
            import sys as _s2
            _s2.path.insert(0, os.path.join(
                os.path.dirname(os.path.abspath(__file__)), 'utils'))
            import hrv_qualidade as _hq
            import aquecimento_db as _aqdb
            _cn = _aqdb.get_conn()
            _rs = _cn.execute(
                """SELECT activity_id, data, bloco_num, watts_alvo,
                          hr_avg, dfa1_avg
                     FROM aquecimento_blocos
                    WHERE modalidade = ? AND dfa1_avg IS NOT NULL
                    ORDER BY data, bloco_num""", (modalidade,)).fetchall()
            _por = {}
            for _r in _rs:
                _por.setdefault(_r['activity_id'], []).append(dict(_r))
            _inf = []
            for _aid, _bl in _por.items():
                _w = _hq.inflexao_na_escada(_bl, 'watts_alvo', 'dfa1_avg')
                _h = _hq.inflexao_na_escada(_bl, 'hr_avg', 'dfa1_avg')
                # BUG que estava aqui: escadas de 3 blocos devolvem
                # razao_declives = None (nao ha dois segmentos para
                # comparar), e (None or 0) >= 2 e' falso -- o Row e o Ski
                # eram TODOS excluidos, e no Bike sobravam 2 de 71. A
                # qualidade ja' e' garantida pela queda minima de 10% dentro
                # do inflexao_na_escada; aqui so' se exclui o que for
                # explicitamente fraco.
                if _w.get('ok'):
                    _rz = _w.get('razao_declives')
                    if _rz is not None and _rz < 1.5:
                        continue          # duas rectas quase paralelas
                    _inf.append({'w': _w['inflexao'], 'a1': _w['a1_na_inflexao'],
                                 'bpm': _h.get('inflexao'),
                                 'metodo': _w.get('metodo', 'ajuste'),
                                 'queda': _w.get('queda_relativa_pct')})
            if _inf:
                a1_indiv = {
                    'a1_inflexao_W': _hq.resumir_inflexoes(
                        [{'inflexao': x['w']} for x in _inf], 'inflexao'),
                    'a1_inflexao_bpm': _hq.resumir_inflexoes(
                        [{'inflexao': x['bpm']} for x in _inf if x['bpm']],
                        'inflexao'),
                    'a1_no_ponto': _hq.resumir_inflexoes(
                        [{'inflexao': x['a1']} for x in _inf], 'inflexao'),
                    'n_aquecimentos': len(_inf),
                    'n_escadas_na_base': len(_por),
                    'por_metodo': {m: sum(1 for x in _inf
                                          if x.get('metodo') == m)
                                   for m in {x.get('metodo') for x in _inf}}}
        except Exception as e:
            a1_indiv = {'erro': f'{type(e).__name__}: {e}'}

        # ── relacao HR <-> Watts do proprio atleta ────────────────────
        # Sem isto nao se pode por num mesmo grafico o EBP (W) e o HRVT2
        # (bpm). A melhor fonte sao os patamares dos intervalos ja
        # processados (esforco estabilizado); so' na falta deles se usam
        # as medias por sessao, que incluem aquecimentos e pausas e
        # achatam a recta.
        pares, fonte_rel = [], None
        try:
            import drive_db_fisiologia as _ddf
            _cn = _ddf.get_conn()
            _rs = _cn.execute(
                """SELECT watts_medio, hr_plateau_work FROM fisiologia_intervalos
                     WHERE modalidade = ? AND valido = 1
                       AND watts_medio > 0 AND hr_plateau_work > 0""",
                (modalidade,)).fetchall()
            if len(_rs) >= 8:
                pares = [(r[0], r[1]) for r in _rs]
                fonte_rel = 'patamares dos intervalos (fisiologia_intervalos)'
        except Exception:
            pares = []
        if not pares:
            _rs = _db._exec(
                f"""SELECT avg_watts, avg_hr FROM activities
                     WHERE avg_watts > 0 AND avg_hr > 0
                       AND type IN ({','.join('?' * len(variantes))})""",
                tuple(variantes), fetch='all') or []
            pares = [(r[0], r[1]) for r in _rs]
            fonte_rel = 'medias por sessao (inclui aquecimento e pausas)'
        relacao = pmet.regressao_hr_watts(pares)
        relacao['fonte'] = fonte_rel

        # modelo, para comparar
        modelo, erro_modelo, peso = {}, None, None
        try:
            _args = {} if todas else {'season': season_pedida}
            _corpo, _ = perfil_metabolico_dados(modalidade, _args,
                                                com_ancoras=False)
            modelo = pmet.valores_do_modelo(_corpo or {})
            peso = ((_corpo or {}).get('entradas') or {}).get('peso')
        except Exception as e:
            erro_modelo = f'{type(e).__name__}: {e}'

        saida = []
        # os campos de DFA-a1 individualizado entram como qualquer outro
        for chave, res_a1 in (a1_indiv or {}).items():
            if not isinstance(res_a1, dict) or not res_a1.get('ok'):
                continue
            definicao = next((d for d in pmet.CAMPOS_EXTERNOS
                              if d['chave'] == chave), None)
            if not definicao:
                continue
            q = {'n': res_a1['n'], 'p25': res_a1['p25'], 'p50': res_a1['mediana'],
                 'p75': res_a1['p75'], 'min': res_a1['min'], 'max': res_a1['max']}
            eixo = definicao.get('eixo')
            wm = res_a1['mediana'] if eixo == 'W' else None
            hm = res_a1['mediana'] if eixo == 'bpm' else None
            comp = definicao['compara_com']
            vm = modelo.get(comp) if comp else None
            saida.append({
                'campo': chave, 'rotulo': definicao['chave'],
                'unidade': definicao['unidade'], 'eixo': eixo,
                'grupo': definicao.get('grupo'),
                'grupo_rotulo': pmet.ROTULO_GRUPO.get(definicao.get('grupo')),
                'descricao': definicao['descricao'],
                'compara_com': comp, 'quartis': q,
                'watts_medido': wm, 'hr_medido': hm,
                'watts_convertido': None, 'hr_convertido': None,
                'watts_equivalente': wm, 'hr_equivalente': hm,
                'constante': False, 'origem': 'escadas de aquecimento',
                'repetivel': res_a1.get('repetivel'),
                'iqr_relativo_pct': res_a1.get('iqr_relativo_pct'),
                'ultimo': None, 'p50_por_season': {},
                'usou_historico_por_falta_na_season': False,
                'comparacao': ({'modelo': vm, 'externo_p50': res_a1['mediana'],
                                'diferenca': round(res_a1['mediana'] - vm, 2),
                                'diferenca_pct': round(
                                    (res_a1['mediana'] - vm) / vm * 100, 1)}
                               if vm else None)})
        for nome, definicao in encontrados.items():
            base = recolha[nome] if todas else (recolha_season[nome] or recolha[nome])
            usou_historico = (not todas) and not recolha_season[nome]
            q = pmet.quartis(base)
            comp = definicao['compara_com']
            valor_modelo = modelo.get(comp) if comp else None
            delta = None
            if valor_modelo and q and q['p50']:
                delta = {'modelo': valor_modelo,
                         'externo_p50': q['p50'],
                         'diferenca': round(q['p50'] - valor_modelo, 2),
                         'diferenca_pct': round(
                             (q['p50'] - valor_modelo) / valor_modelo * 100, 1)}
            # O que foi MEDIDO fica separado do que e' CONVERTIDO. Antes
            # havia so' 'watts_equivalente' e 'hr_equivalente', e nada
            # distinguia um valor medido de um convertido -- foi assim que
            # tres campos em bpm, convertidos por uma recta de r2=0.079,
            # esticaram o intervalo do LT1 de 1% para 86%.
            eixo = definicao.get('eixo')
            p50 = q['p50'] if q else None
            watts_medido = hr_medido = None
            if p50 is not None:
                if eixo == 'W':
                    watts_medido = p50
                elif eixo == 'wkg' and peso:
                    watts_medido = round(p50 * float(peso), 1)
                elif eixo == 'bpm':
                    hr_medido = p50
            watts_conv = (pmet.watts_de_hr(relacao, hr_medido)
                          if (hr_medido is not None and watts_medido is None)
                          else None)
            hr_conv = (pmet.hr_de_watts(relacao, watts_medido)
                       if (watts_medido is not None and hr_medido is None)
                       else None)
            watts_eq = watts_medido if watts_medido is not None else watts_conv
            hr_eq = hr_medido if hr_medido is not None else hr_conv
            constante = pmet.e_constante(q)

            saida.append({
                'campo': nome,
                'n_na_season': len(recolha_season[nome]),
                'n_no_historico': len(recolha[nome]),
                'rotulo': definicao['chave'],
                'unidade': definicao['unidade'],
                'eixo': eixo,
                'grupo': definicao.get('grupo'),
                'grupo_rotulo': pmet.ROTULO_GRUPO.get(definicao.get('grupo')),
                'watts_medido': watts_medido,
                'hr_medido': hr_medido,
                'watts_convertido': watts_conv,
                'hr_convertido': hr_conv,
                'watts_equivalente': watts_eq,
                'hr_equivalente': hr_eq,
                'constante': constante,
                'descricao': definicao['descricao'],
                'compara_com': comp,
                'quartis': q,
                'usou_historico_por_falta_na_season': usou_historico,
                'ultimo': ultimo.get(nome),
                'p50_por_season': {s: pmet.quartis(v)['p50']
                                   for s, v in sorted(por_season[nome].items())
                                   if pmet.quartis(v)},
                'comparacao': delta,
            })
        # ── juntar os limiares medidos com o Moxy ────────────────────
        #
        # Estavam a ser calculados e nunca chegavam a esta lista, que e' a
        # que alimenta a coluna ESTIMATIVAS e o consenso. O resultado era o
        # pior dos dois mundos: a tabela mostrava o AeT (que ja' nao conta)
        # e escondia o BP1 e a reoxigenacao (que contam).
        try:
            _mxc = _campos_do_moxy(modalidade)
            for c in (_mxc.get('campos') or []):
                c.setdefault('unidade', 'W')
                c.setdefault('eixo', 'W')
                c.setdefault('constante', False)
                c.setdefault('watts_equivalente', c.get('watts_medido'))
                c.setdefault('descricao',
                             'medido com sensor óptico no músculo')
                c.setdefault('comparacao', None)
                c.setdefault('ultimo', None)
                c.setdefault('p50_por_season', {})
                c.setdefault('compara_com',
                             'lt1_w' if c.get('grupo') == 'aerobio'
                             else 'mlss_at_w')
                saida.append(c)
        except Exception as _e:
            pass

        _ordem = {g: i for i, g in enumerate(pmet.ORDEM_GRUPOS)}
        saida.sort(key=lambda x: (_ordem.get(x.get('grupo'), 99),
                                  x.get('hr_medido') is not None,
                                  x['watts_equivalente'] is None,
                                  x['watts_equivalente'] or 0,
                                  x['rotulo']))
        # ── fiabilidade: backtest de cada campo contra os testes Moxy ──
        # O veredicto e' recalculado a cada pedido; os campos com erro
        # continuam a ser lidos e voltam a contar quando passarem a regra.
        fiab = _fiabilidade_dos_campos(modalidade, saida, marcos, peso,
                                       sem_heranca=args.get('_sem_heranca') == '1')
        coerencia = pmet.coerencia_por_grupo(saida, modelo)

        _presentes = {x['rotulo'] for x in saida}
        em_falta = [d['chave'] for d in pmet.CAMPOS_EXTERNOS
                    if d['chave'] not in _presentes]

        return {
            'status': 'ok',
            'modalidade': modalidade,
            'season': None if todas else season_pedida,
            'ambito': 'todo o historico' if todas else 'season',
            'actividades': len(linhas),
            'ambito_explicado': (
                'todo o historico' if todas else
                f'so a season {season_pedida}. Os quartis usam so essas '
                'sessoes -- e por isso que o n aparece baixo. Cada campo '
                'traz tambem n_no_historico, e ?todas=1 calcula sobre tudo'),
            'modelo': modelo,
            'modelo_em_hr': {k: pmet.hr_de_watts(relacao, v)
                             for k, v in modelo.items()
                             if k in ('lt1_w', 'lt2_w', 'mlss_at_w',
                                      'fatmax_w', 'pvo2max_w') and v
                             and pmet.hr_de_watts(relacao, v) is not None},
            'conversao_disponivel': bool(relacao.get('fiavel')),
            'relacao_hr_watts': {k: v for k, v in relacao.items()
                                 if k != 'pontos'},
            'nuvem_hr_watts': relacao.get('pontos', [])[:1500],
            'erro_modelo': erro_modelo,
            'campos': saida,
            'coerencia_por_grupo': coerencia,
            'fiabilidade': fiab,
            'peso_usado_kg': peso,
            'campos_nao_encontrados': em_falta,
            'campos_duplicados': duplicados,
            'campos_por_reconhecer': nao_reconhecidos,
            'moxy': _ultima_analise_moxy(modalidade),
            'campos_moxy': _campos_do_moxy(modalidade),
            'treino_sugerido': _treino_sugerido(modalidade),
            'filtro_por_tipo': _filtrar_por_tipo(modalidade, por_data),
            'correlacao_campos': _correlacao_campos(por_data),
            'a1_individualizado': a1_indiv,
            'a1_referencia_literatura': 0.75,
            'nota': ('quartis e nao media: estes campos sao estimados sessao '
                     'a sessao e tem cauda pesada. Compara o p50 externo com '
                     'o valor do modelo -- divergencia sistematica significa '
                     'que o modelo nao descreve este atleta'),
            'nota_campos': ('campos_por_reconhecer traz os nomes reais dos '
                            'custom fields que ainda nao estao no registo: '
                            'basta acrescentar o nome como alias em '
                            'CAMPOS_EXTERNOS')}
    except Exception as e:
        import traceback
        return {'status': 'erro', 'mensagem': str(e),
                'trace': traceback.format_exc()}


def _racios_mmp(por_duracao, duracoes):
    """Racio entre duracoes consecutivas, na season e de sempre.

    A forma da curva de potencia e' muito mais estavel do que os valores
    absolutos: um atleta que faz 1.25x a potencia de 5 min aos 60 s
    continua a fazer 1.25x quando esta em forma ou fora dela. Comparar os
    racios da season com os de sempre denuncia um valor contaminado --
    tipicamente um pico curto de um sensor ou um esforco que nao foi
    maximo -- sem precisar de saber qual e' o valor certo.
    """
    ds = sorted(duracoes)
    out = []
    for i in range(len(ds) - 1):
        curto, longo = ds[i], ds[i + 1]
        a, b = por_duracao.get(str(curto)) or {}, por_duracao.get(str(longo)) or {}
        linha = {'curto_s': curto, 'longo_s': longo}
        for suf, ka, kb in (('season', 'melhor_na_season_w', 'melhor_na_season_w'),
                            ('de_sempre', 'melhor_de_sempre_w', 'melhor_de_sempre_w')):
            va, vb = a.get(ka), b.get(kb)
            linha[f'racio_{suf}'] = (round(va / vb, 3) if va and vb else None)
            linha[f'{suf}_w'] = [va, vb]
        r1, r2 = linha.get('racio_season'), linha.get('racio_de_sempre')
        if r1 and r2:
            linha['desvio_pct'] = round((r1 - r2) / r2 * 100, 1)
            linha['suspeito'] = abs(linha['desvio_pct']) > 20
        out.append(linha)
    return out


@app.route('/api/metabol/mmp_diagnostico/<modalidade>')
def api_metabol_mmp_diagnostico(modalidade):
    """Porque e' que o MMP de uma duracao aparece mais baixo do que devia.

    Para cada duracao: melhor de sempre vs melhor na season activa, com as
    datas e as 10 melhores sessoes. Se os dois divergirem, a causa e' o
    filtro de season. Se nem o melhor de sempre bater com o Intervals.icu,
    faltam curvas na base -- correr /api/sync/curvas.

    ?season=2026&duracoes=180,300,720
    """
    try:
        import db as _db
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'utils'))
        import perfil_metabolico as pmet
        from config import season_de
        try:
            from api_client import seasons_do_atleta
            marcos = seasons_do_atleta() or []
        except Exception:
            marcos = []

        variantes = [k for k, v in CFG_MODALIDADES.items() if v == modalidade]
        if not variantes:
            return jsonify({'status': 'erro',
                            'mensagem': f'modalidade desconhecida: {modalidade}'}), 400

        linhas = _db._exec(
            f"""SELECT date, secs, watts, activity_id FROM power_curves
                WHERE type IN ({','.join('?' * len(variantes))})
                ORDER BY date DESC""", tuple(variantes), fetch='all') or []
        if not linhas:
            return jsonify({'status': 'sem_dados',
                            'mensagem': f'sem power_curves para {modalidade}'}), 200

        hoje = datetime.now().strftime('%Y-%m-%d')
        season_activa = request.args.get('season') or season_de(hoje, marcos)
        pedidas = [int(x) for x in (request.args.get('duracoes') or '').split(',')
                   if x.strip().isdigit()]
        duracoes = pedidas or pmet.DURACOES_MMP.get(modalidade, [])

        por_duracao = {d: [] for d in duracoes}
        seasons, sem_parse = {}, 0
        comprimentos = {}
        for data, secs, watts, act_id in linhas:
            s, w = pmet._descomprimir(secs, watts)
            comprimentos[f'{len(s)}s/{len(w)}w'] = \
                comprimentos.get(f'{len(s)}s/{len(w)}w', 0) + 1
            d10, _sea_ign, indice = pmet._indice_curva(
                {'date': data, 'secs': secs, 'watts': watts})
            if not indice:
                sem_parse += 1
                continue
            sea = season_de(d10, marcos)
            seasons[sea] = seasons.get(sea, 0) + 1
            for dur in duracoes:
                v = pmet._watts_em(indice, dur)
                if v is not None:
                    por_duracao[dur].append((float(v), d10, sea, act_id))

        out = {}
        for dur, vals in por_duracao.items():
            vals.sort(key=lambda t: -t[0])
            na_season = [v for v in vals if v[2] == season_activa]
            out[str(dur)] = {
                'melhor_de_sempre_w': round(vals[0][0]) if vals else None,
                'melhor_de_sempre_data': vals[0][1] if vals else None,
                'melhor_de_sempre_season': vals[0][2] if vals else None,
                'melhor_na_season_w': round(na_season[0][0]) if na_season else None,
                'melhor_na_season_data': na_season[0][1] if na_season else None,
                'n_sessoes': len(vals),
                'n_sessoes_na_season': len(na_season),
                'top10_de_sempre': [
                    {'w': round(v), 'data': dt, 'season': sea,
                     'activity_id': aid,
                     'url': f'https://intervals.icu/activities/{aid}'}
                    for v, dt, sea, aid in vals[:10]],
            }

        return jsonify({
            'status': 'ok',
            'modalidade': modalidade,
            'season_activa': season_activa,
            'marcos_season': marcos,
            'curvas_na_base': len(linhas),
            'curvas_sem_parse': sem_parse,
            'comprimentos_secs_watts': dict(sorted(
                comprimentos.items(), key=lambda kv: -kv[1])),
            'data_mais_recente_na_base': str(linhas[0][0])[:10] if linhas else None,
            'racios_entre_duracoes': _racios_mmp(out, duracoes),
            'curvas_por_season': dict(sorted(seasons.items(),
                                             key=lambda kv: str(kv[0]))),
            'duracoes_analisadas': duracoes,
            'por_duracao': out,
            'nota': ('melhor_de_sempre != melhor_na_season -> e o filtro de '
                     'season; melhor_de_sempre abaixo do que o Intervals.icu '
                     'mostra -> faltam curvas, correr /api/sync/curvas')})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/metabol/perfil_metabolico/<modalidade>')
def api_perfil_metabolico(modalidade):
    """Rota do perfil metabolico. A logica vive em perfil_metabolico_dados,
    para poder ser reutilizada pelo cruzamento com os campos externos sem
    ter de fazer um pedido HTTP a nos proprios."""
    corpo, codigo = perfil_metabolico_dados(modalidade, request.args)
    return jsonify(corpo), codigo


class _Args:
    """Aceita request.args (MultiDict) ou um dict simples.

    Existe para o perfil metabolico poder ser chamado directamente por
    outro endpoint, sem fingir um pedido HTTP a nos proprios.
    """

    def __init__(self, origem):
        self._o = origem or {}

    def get(self, chave, default=None, type=None):
        try:
            return self._o.get(chave, default, type=type)
        except TypeError:
            v = self._o.get(chave, default)
            if type is not None and v is not None and v is not default:
                try:
                    return type(v)
                except (ValueError, TypeError):
                    return default
            return v

    def items(self):
        return self._o.items()


# Guarda contra recursão. Se o perfil_metabolico_dados voltar a ser
# chamado enquanto já está a correr para a mesma modalidade, devolve-se
# logo sem âncoras em vez de entrar em ciclo.
#
# Isto já aconteceu duas vezes neste projecto: primeiro entre o
# perfil_metabolico_dados e o limiares_externos_dados, depois com o
# _treino_sugerido. Uma flag é mais barata do que descobrir a terceira vez
# com a página bloqueada em "a calcular...".
_A_CALCULAR = set()


def perfil_metabolico_dados(modalidade, args, com_ancoras=True):
    if com_ancoras and modalidade in _A_CALCULAR:
        com_ancoras = False
    _A_CALCULAR.add(modalidade)
    try:
        return _perfil_metabolico_dados(modalidade, args, com_ancoras)
    finally:
        _A_CALCULAR.discard(modalidade)


def _perfil_metabolico_dados(modalidade, args, com_ancoras=True):
    """VO2max, VLamax, MLSS/AT, FatMax e zonas, a partir dos MMP da season.

    ?altura=186&idade=40&peso=86.3&bf=15[&season=2026][&pmax=1182]
    Sem peso, usa o mais recente registado nas power_curves.
    """
    args = _Args(args)
    try:
        import db as _db
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'utils'))
        import perfil_metabolico as pmet
        from config import season_de
        try:
            from api_client import seasons_do_atleta
            marcos = seasons_do_atleta() or []
        except Exception:
            marcos = []

        variantes = [k for k, v in CFG_MODALIDADES.items() if v == modalidade]
        if not variantes:
            return {'status': 'erro',
                    'mensagem': f'modalidade desconhecida: {modalidade}'}, 400

        linhas = _db._exec(
            f"""SELECT date, weight, secs, watts FROM power_curves
                WHERE type IN ({','.join('?' * len(variantes))})
                ORDER BY date DESC""", tuple(variantes), fetch='all') or []
        if not linhas:
            return {'status': 'sem_dados',
                    'mensagem': f'sem power_curves para {modalidade}'}, 200

        hoje = datetime.now().strftime('%Y-%m-%d')
        season_pedida = args.get('season') or season_de(hoje, marcos)

        # NAO se filtra aqui pela season: manda-se tudo com a etiqueta da
        # season e e' o melhores_mmp que escolhe. Assim, uma duracao que
        # nao exista na season activa recua para a anterior em vez de
        # deixar o modelo sem dados.
        registos, pesos = [], []
        n_na_season = 0
        for data, peso_l, secs, watts in linhas:
            d = str(data)[:10] if data else None
            sea = season_de(d, marcos)
            registos.append({'date': d, 'secs': secs, 'watts': watts,
                             'season': sea})
            if sea == season_pedida:
                n_na_season += 1
            if peso_l:
                pesos.append((d, float(peso_l)))

        if not registos:
            return {'status': 'sem_dados', 'season': season_pedida,
                    'mensagem': f'sem power_curves para {modalidade}'}, 200

        # o teto de 1 s e' o mesmo da curva do CP-Model (o padrao, ou o
        # que o atleta actualizou quando apareceu um valor real acima)
        try:
            import api_cp as _apc_t
            _teto_1s = _apc_t.teto_pmax(modalidade)[0]
        except Exception:
            _teto_1s = None
        extraido = pmet.melhores_mmp(
            registos, modalidade, season_activa=season_pedida,
            limiar_max=args.get('limiar_max', type=float),
            modo=args.get('modo') or 'margem', pmax_max=_teto_1s)

        # o utilizador pode substituir qualquer MMP: ?mmp_180=345&mmp_300=312
        # e ate mudar as duracoes: ?duracoes=180,300,900
        duracoes_pedidas = args.get('duracoes')
        if duracoes_pedidas:
            try:
                novas = [int(x) for x in duracoes_pedidas.split(',') if x.strip()]
                if novas:
                    pmet.DURACOES_MMP[modalidade] = novas
                    extraido = pmet.melhores_mmp(
                        registos, modalidade, season_activa=season_pedida,
                        limiar_max=args.get('limiar_max', type=float),
                        modo=args.get('modo') or 'margem', pmax_max=_teto_1s)
            except Exception:
                pass
        overrides = {}
        for k, v in args.items():
            if k.startswith('mmp_'):
                try:
                    d = int(k[4:])
                    extraido['mmp'][d] = float(v)
                    extraido['datas'][d] = 'manual'
                    extraido['seasons'][d] = 'manual'
                    extraido['recuou'][d] = False
                    overrides[d] = float(v)
                except Exception:
                    pass

        # Peso e % de gordura: media do ultimo trimestre (dos Sheets, via
        # tab Corporal). Um peso de um dia isolado propaga-se a VO2max,
        # VLamax e a toda a curva -- a media trimestral e' mais estavel.
        # BUG que estava aqui: o corporal.preparar devolve linhas com a chave
        # 'date', e este bloco procurava 'data'. O filtro por datas nunca
        # apanhava nada, corp_media vinha sempre {} sem erro nenhum a
        # denunciar, e o peso caia para o ultimo valor das power_curves.
        #
        # Janelas: preferir o mes, que e' o que o atleta reconhece como "o
        # meu peso agora"; recuar para o trimestre se o mes nao tiver
        # registos, e ate' 180 dias se necessario. Um peso de um dia
        # isolado propaga-se ao VO2max, ao VLamax e a curva toda.
        corp_media = {}
        try:
            import corporal as _corp
            import sheets_client as _sheets
            wel, cor, _err = _sheets.carregar()
            linhas_c = _corp.preparar(cor or [], wel or []) or []
            corp_media['n_linhas_corporal'] = len(linhas_c)
            if _err:
                corp_media['erro_sheets'] = str(_err)

            def _media(campo, dias):
                corte = (datetime.now() - timedelta(days=dias)).strftime('%Y-%m-%d')
                vals = []
                for l in linhas_c:
                    d = str(l.get('date') or l.get('data') or '')[:10]
                    if d < corte:
                        continue
                    v = l.get(campo)
                    if v in (None, ''):
                        continue
                    try:
                        vals.append(float(v))
                    except (TypeError, ValueError):
                        pass
                return vals

            for campo in ('peso', 'bf'):
                for dias, etiqueta in ((30, 'mes'), (90, 'trimestre'),
                                       (180, 'semestre')):
                    vals = _media(campo, dias)
                    if vals:
                        corp_media[campo] = round(sum(vals) / len(vals), 2)
                        corp_media[f'n_{campo}'] = len(vals)
                        corp_media[f'janela_{campo}'] = etiqueta
                        corp_media[f'min_{campo}'] = round(min(vals), 2)
                        corp_media[f'max_{campo}'] = round(max(vals), 2)
                        break
            if linhas_c:
                datas = sorted(str(l.get('date') or '')[:10]
                               for l in linhas_c if l.get('date'))
                if datas:
                    corp_media['ultima_data'] = datas[-1]
        except Exception as e:
            corp_media['erro'] = f'{type(e).__name__}: {e}'

        peso = args.get('peso', type=float)
        if not peso:
            peso = corp_media.get('peso')
        if not peso and pesos:
            peso = sorted(pesos, key=lambda p: p[0] or '')[-1][1]
        altura = args.get('altura', type=float) or pmet.ALTURA_CM_DEFEITO
        idade = args.get('idade', type=float) or pmet.IDADE_DEFEITO
        bf = args.get('bf', type=float)
        if bf is None:
            bf = corp_media.get('bf')
        pmax = args.get('pmax', type=float) or extraido['pmax_w']

        if not peso:
            return {'status': 'erro',
                    'mensagem': 'sem peso: passa ?peso='}, 400

        res = pmet.calcular(modalidade, extraido['mmp'], peso=peso,
                            altura_cm=altura, idade=idade, pmax=pmax, bf_pct=bf)
        # Pace, so' para a corrida: watts sem pace nao dizem nada a quem
        # treina. A recta e' do proprio atleta, ajustada as sessoes dele,
        # porque a conversao depende da economia de corrida individual --
        # usar formula generica seria inventar um atleta medio.
        if modalidade == 'Run':
            try:
                _rs = db._exec(
                    f"""SELECT avg_watts, distance_m, moving_time
                          FROM activities
                         WHERE avg_watts > 0 AND distance_m > 0
                           AND moving_time > 0
                           AND type IN ({','.join('?' * len(variantes))})""",
                    tuple(variantes), fetch='all') or []
                # a mesma conversao do CP-Model e dos graficos: velocidade =
                # watts / (peso x custo habitual). A recta das medias de
                # sessoes inteiras (r2 ~0,3) so' fica de reserva: dava 6:03/km
                # a 412 W num esforco feito a 4:46/km.
                try:
                    import run_curvas as _rc
                    _rel = _rc.relacao_pace()
                except Exception:
                    _rel = None
                if not _rel:
                    _rel = pmet.regressao_pace_watts([(a, b, c) for a, b, c in _rs])
                res['relacao_pace_watts'] = {k: v for k, v in _rel.items()
                                             if k != 'pontos'}
                if _rel.get('suficiente'):
                    _lim = res.get('limiares') or {}
                    _mad = res.get('mader') or {}
                    res['pace'] = {}
                    for chave, valor in (('lt1_w', _lim.get('lt1_w')),
                                         ('lt2_w', _lim.get('lt2_w')),
                                         ('mlss_at_w', _mad.get('mlss_at_w')),
                                         ('fatmax_w', _mad.get('fatmax_w')),
                                         ('pvo2max_w', _mad.get('pvo2max_w'))):
                        if valor:
                            seg = pmet.pace_de_watts(_rel, valor)
                            res['pace'][chave] = {
                                'seg_km': seg,
                                'texto': pmet.formatar_pace(seg)}
                    for z in res.get('zonas') or []:
                        z['pace_de'] = pmet.formatar_pace(
                            pmet.pace_de_watts(_rel, z.get('de_w')))
                        z['pace_ate'] = pmet.formatar_pace(
                            pmet.pace_de_watts(_rel, z.get('ate_w')))
            except Exception as e:
                res['relacao_pace_watts'] = {'suficiente': False,
                                             'erro': f'{type(e).__name__}: {e}'}

        # zonas do semaforo e diagnostico da forma, estilo Gordo Byrn
        try:
            _lim = res.get('limiares') or {}
            _mad = res.get('mader') or {}
            res['moxy'] = _ultima_analise_moxy(modalidade)

            # ancoras do CONSENSO da validacao externa quando existem;
            # so' na falta delas e' que se usa o modelo
            # com_ancoras=False quebra o ciclo: o limiares_externos_dados
            # chama esta funcao para ir buscar o modelo, e se ela voltasse a
            # chamar aquele para as ancoras a recursao nunca terminava. Era
            # isso que fazia o tab inteiro dizer "sem dados".
            _anc = {}
            if com_ancoras:
                try:
                    _ext = limiares_externos_dados(modalidade, {'todas': '1'})
                    _anc = pmet.ancoras_do_consenso(
                        (_ext or {}).get('coerencia_por_grupo') or {})
                    # sem LT1 em watts (no Run, sem Moxy, o AeT tem erro), o
                    # da FC (HRVT1, 'possivel') convertido pela relacao FC-W
                    # do proprio atleta, quando ela e' fiavel
                    if not _anc.get('lt1_w') and _anc.get('lt1_bpm'):
                        _w1 = pmet.watts_de_hr(
                            (_ext or {}).get('relacao_hr_watts') or {},
                            _anc['lt1_bpm'])
                        if _w1:
                            _anc['lt1_w'] = _w1
                            _anc['lt1_w_de_fc'] = True
                except Exception as _e:
                    _anc = {'erro': f'{type(_e).__name__}: {_e}'}
            # PRIORIDADE: medicao optica > consenso dos campos > modelo.
            #
            # As duas transicoes do protocolo de degraus -- reoxigenacao
            # para o primeiro limiar, fim da estabilizacao para o segundo --
            # sao medidas com um sensor no musculo. Nao dependem da curva de
            # potencia nem dos MMP, que e' de onde o modelo parte E de onde
            # o AeT parte tambem.
            #
            # Ancorar no AeT era ancorar as zonas num segundo modelo
            # alimentado pelos mesmos dados do primeiro. Ancorar aqui e'
            # ancorar numa medicao.
            _mx = _ultima_analise_moxy(modalidade) or {}
            _l1_optico = _mx.get('lt1_reox_w') or _mx.get('bp1_w')
            _l2_optico = _mx.get('mlss_dessat_w') or _mx.get('bp2_w')

            # CP da data (o mesmo de /api/cp/actual): ancora o MLSS quando
            # nao ha medicao. Em media o CP fica 12 W acima do MLSS
            # (Micheli et al. 2025, limites de concordancia -19 a +44 W).
            _cpd = {}
            try:
                import api_cp as _apc
                _cpd = _apc.cp_na_data(modalidade) or {}
            except Exception:
                _cpd = {}
            _cp_w, _wp_j = _cpd.get('cp_w'), _cpd.get('wp_j')
            _mlss_cp = round(_cp_w - CP_MENOS_MLSS_W) if _cp_w else None

            _l1 = _l1_optico or _anc.get('lt1_w') or _lim.get('lt1_w')
            _l2 = (_l2_optico or _anc.get('lt2_w') or _mlss_cp
                   or _mad.get('mlss_at_w') or _lim.get('lt2_w'))
            _mlss_fonte = ('medição óptica (Moxy)' if _l2_optico else
                           'consenso da validação externa' if _anc.get('lt2_w')
                           else f'CP − {CP_MENOS_MLSS_W} W' if _mlss_cp
                           else 'modelo de Mader')
            _fat = _l1_optico or _mad.get('fatmax_w')

            # indices da propria curva, no lugar do VLamax (que nesta formula
            # depende do IMC e quase nada da potencia)
            _mmp5 = (res.get('mmp_usados') or {}).get('300') or \
                (extraido.get('mmp') or {}).get(300)
            _pmx = res.get('pmax_w')
            res['indices_curva'] = {
                'wp_j_kg': round(_wp_j / peso) if _wp_j and peso else None,
                'pmax_cp': round(_pmx / _cp_w, 2) if _pmx and _cp_w else None,
                'reserva_anaerobia_w': round(_pmx - _mmp5) if _pmx and _mmp5 else None,
                'cp_w': _cp_w, 'wp_j': _wp_j, 'mmp5_w': _mmp5}
            _mmp20 = (extraido.get('mmp') or {}).get(1200)
            _alertas = []
            if _mad.get('mlss_at_w') and _cp_w and _mad['mlss_at_w'] > _cp_w:
                _alertas.append(f"MLSS de Mader ({_mad['mlss_at_w']} W) acima do CP ({round(_cp_w)} W)")
            if _mad.get('mlss_at_w') and _mmp20 and _mad['mlss_at_w'] > _mmp20:
                _alertas.append(f"MLSS de Mader acima do melhor de 20 min ({round(_mmp20)} W)")
            res['alertas_mader'] = _alertas
            _origem = ('medição óptica (Moxy)' if _l1_optico else
                       'HRVT1 convertido pela FC (possível, sem teste Moxy)'
                       if _anc.get('lt1_w_de_fc') else
                       'consenso da validação externa' if _anc.get('lt1_w')
                       else 'modelo de Mader')
            res['ancoras'] = {
                **_anc,
                'lt1_w_usado': _l1, 'lt2_w_usado': _l2,
                'mlss_w_usado': _l2, 'mlss_fonte': _mlss_fonte,
                'mlss_cp_w': _mlss_cp,
                'mlss_cp_limites': ([round(_cp_w - 44), round(_cp_w + 19)]
                                    if _cp_w else None),
                'fatmax_w_usado': _fat,
                'fatmax_fonte': ('BP1 do Moxy' if _l1_optico
                                 else 'modelo de Mader'),
                'origem': _origem,
                'optico': ({
                    'lt1_w': _l1_optico, 'lt2_w': _l2_optico,
                    'data': _mx.get('data'),
                    'lt1_entre': _mx.get('lt1_reox_entre'),
                    'lt2_entre': _mx.get('mlss_dessat_entre'),
                    'lt1_range_verificado': _mx.get('lt1_range_verificado'),
                    'lt1_range_status': _mx.get('lt1_range_status'),
                    'lt2_range_verificado': _mx.get('lt2_range_verificado'),
                    'lt2_range_status': _mx.get('lt2_range_status'),
                    'porque_tem_prioridade': (
                        'vem de um sensor no músculo. O modelo parte dos '
                        'MMP e o AeT parte da curva de potência, que são os '
                        'mesmos dados — ancorar neles era o modelo a '
                        'confirmar-se a si próprio'),
                } if _l1_optico or _l2_optico else None)}
            res['zonas_semaforo'] = pmet.zonas_semaforo(
                _l1, _l2, _anc.get('lt1_bpm'), _anc.get('lt2_bpm'))
            res['zonas_tres'] = pmet.zonas_tres(
                _l1, _l2, _anc.get('lt1_bpm'), _anc.get('lt2_bpm'),
                _mad.get('pvo2max_w'))
            res['diagnostico_curva'] = pmet.diagnostico_curva(
                _mad.get('curva'), _lim.get('lt1_w'), _lim.get('lt2_w'),
                _mad.get('pvo2max_w'))
        except Exception as e:
            res['zonas_semaforo'] = []
            res['diagnostico_curva'] = {'ok': False,
                                        'motivo': f'{type(e).__name__}: {e}'}

        res['season'] = season_pedida
        res['n_curvas_na_season'] = n_na_season
        res['n_curvas_total'] = len(registos)
        res['datas_dos_mmp'] = {str(k): v for k, v in extraido['datas'].items()}
        res['seasons_dos_mmp'] = {str(k): v for k, v in extraido['seasons'].items()}
        res['recuou_de_season'] = {str(k): bool(v)
                                   for k, v in extraido['recuou'].items()}
        res['seasons_disponiveis'] = extraido['seasons_disponiveis']
        res['modo'] = extraido.get('modo')
        res['season_do_conjunto'] = extraido.get('season_do_conjunto')
        res['conjuntos_por_season'] = extraido.get('conjuntos_por_season')
        res['qualidade_dos_mmp'] = {str(k): v
                                    for k, v in extraido['qualidade'].items()}
        res['ajustado_por_coerencia'] = {
            str(k): bool(v) for k, v in extraido['ajustado_por_coerencia'].items()}
        res['limiar_esforco_maximo'] = extraido['limiar_esforco_maximo']
        res['curvas_lidas'] = extraido['curvas_lidas']
        res['curvas_ignoradas'] = extraido['curvas_ignoradas']
        res['pmax_data'] = extraido['pmax_data']
        res['pmax_season'] = extraido['pmax_season']
        res['pmax_recuou'] = bool(extraido['pmax_recuou'])
        res['pmax_racio_na_season'] = extraido['pmax_racio_na_season']
        res['pmax_tecto'] = extraido['pmax_tecto_aplicado']

        # que duracoes tiveram de recuar para uma season anterior
        recuadas = [d for d, v in extraido['recuou'].items() if v]
        if extraido['pmax_recuou']:
            recuadas = recuadas + ['pmax']
        if recuadas:
            det = ', '.join(
                f"{'Pmax' if d == 'pmax' else str(int(d)) + 's'}"
                f" -> {extraido['pmax_season'] if d == 'pmax' else extraido['seasons'][d]}"
                for d in recuadas)
            res['aviso_recuo'] = (
                f'sem esforco maximo destas duracoes na season {season_pedida} '
                f'(abaixo de {int(extraido["limiar_esforco_maximo"] * 100)}% do '
                f'melhor historico); usados valores de seasons anteriores ({det}). '
                'O perfil mistura momentos diferentes -- confirma antes de o '
                'usar para prescrever zonas.')
        res['entradas'] = {'peso': peso, 'altura_cm': altura,
                           'idade': idade, 'bf_pct': bf}
        res['corporal_trimestre'] = corp_media
        res['mmp_manuais'] = {str(k): v for k, v in overrides.items()}
        res['duracoes_editaveis'] = True

        # os MMP sao contemporaneos entre si?
        # 'manual' e' truthy e ordena acima de qualquer data ('m' > '2'),
        # por isso entrava no max() e rebentava o fromisoformat em todos
        # os recalculos com valores manuais
        def _e_data(v):
            return bool(v) and len(str(v)) >= 10 and str(v)[:4].isdigit()

        ds = [v for v in extraido['datas'].values() if _e_data(v)] + \
             ([extraido['pmax_data']] if _e_data(extraido['pmax_data']) else [])
        if len(ds) >= 2:
            span = (datetime.fromisoformat(max(ds)[:10]) -
                    datetime.fromisoformat(min(ds)[:10])).days
            res['dispersao_datas_dias'] = span
            if span > 120:
                res['aviso_datas'] = (
                    f'os MMP usados estao separados por {span} dias; '
                    'valores de alturas diferentes da epoca produzem um '
                    'perfil que nao corresponde a nenhum momento concreto')
        coer = [d for d, v in extraido['ajustado_por_coerencia'].items() if v]
        if coer:
            res['aviso_coerencia'] = (
                'a curva escolhida entre seasons nao decrescia com a duracao '
                f"({', '.join(str(int(d)) + 's' for d in coer)} acima da duracao "
                'mais curta); esses valores foram re-escolhidos para manter a '
                'curva fisicamente possivel')
        return res, 200
    except Exception as e:
        import traceback
        return {'status': 'erro', 'mensagem': str(e),
                'trace': traceback.format_exc()}, 500


@app.route('/api/fisiologia/estado')
def api_fisiologia_estado():
    """Resumo unico: o que esta feito, o que falta e qual o proximo passo."""
    try:
        import db as _db
        import drive_db_fisiologia as ddf
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'utils'))
        import fisiologia_ingestor as ing

        conn = ddf.get_conn()
        ing.garantir_colunas(conn)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(fisiologia_intervalos)")}

        ja = {r[0] for r in conn.execute(
            "SELECT DISTINCT activity_id FROM fisiologia_intervalos")}
        elegiveis = 0
        for aid, tipo in (_db._exec(
                "SELECT id, type FROM activities WHERE type IS NOT NULL",
                fetch='all') or []):
            if CFG_MODALIDADES.get(tipo, tipo) in ('Row', 'Ski', 'Bike', 'Run'):
                elegiveis += 1

        sem_cinetica = 0
        if 'hr_tau_s' in cols:
            sem_cinetica = conn.execute(
                """SELECT COUNT(*) FROM (
                     SELECT activity_id FROM fisiologia_intervalos
                     WHERE valido = 1 GROUP BY activity_id
                     HAVING COUNT(hr_tau_s) = 0 AND COUNT(hr_avg_60s) > 0)"""
            ).fetchone()[0]

        try:
            st = _db.streams_stats()
        except Exception:
            st = {}
        faltam_streams = st.get('sem_streams') or st.get('faltam') or 0

        passos = []
        if faltam_streams:
            passos.append(f"1. /api/fisiologia/carregar_streams?limite=60 "
                          f"({faltam_streams} sessoes sem streams) - repetir")
        if len(ja) < elegiveis:
            passos.append(f"2. /api/fisiologia/ingerir_tudo?segundos=180 "
                          f"({elegiveis - len(ja)} por ingerir) - repetir")
        if sem_cinetica:
            passos.append(f"3. /api/fisiologia/recalcular?segundos=180 "
                          f"({sem_cinetica} sem cinetica nova) - repetir")
        if not passos:
            passos.append("nada a fazer: tudo ingerido e com cinetica calculada")

        return jsonify({
            'status': 'ok',
            'atividades_elegiveis': elegiveis,
            'ingeridas': len(ja),
            'por_ingerir': max(0, elegiveis - len(ja)),
            'sem_cinetica_nova': sem_cinetica,
            'streams': st,
            'intervalos_na_bd': conn.execute(
                "SELECT COUNT(*) FROM fisiologia_intervalos WHERE valido = 1").fetchone()[0],
            'proximos_passos': passos,
            'tudo_pronto': not faltam_streams and len(ja) >= elegiveis and not sem_cinetica})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/recalcular')
def api_fisiologia_recalcular():
    """Reprocessa as atividades gravadas ANTES dos campos de cinetica.

    Ao contrario de ingerir?refazer=1, esta rota sabe o que ja foi feito:
    escolhe as atividades cujas linhas ainda nao tem tau calculado. Assim
    cada chamada avanca, em vez de refazer sempre as mesmas.

    ?segundos=120 -- repetir enquanto 'faltam' > 0.
    """
    try:
        import time as _time
        import db as _db
        import drive_db_fisiologia as ddf
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'utils'))
        import fisiologia_ingestor as ing

        limite_s = min(request.args.get('segundos', default=120, type=int), 240)
        t0 = _time.time()
        conn = ddf.get_conn()
        ing.garantir_colunas(conn)

        # atividades sem cinetica nova (a coluna existe mas esta a NULL)
        pendentes = [r[0] for r in conn.execute(
            """SELECT activity_id FROM fisiologia_intervalos
               WHERE valido = 1
               GROUP BY activity_id
               HAVING COUNT(hr_tau_s) = 0 AND COUNT(hr_avg_60s) > 0
               ORDER BY MAX(data) DESC""").fetchall()]

        meta = {}
        try:
            for aid, data, tipo, dur in (_db._exec(
                """SELECT id, date, type, COALESCE(elapsed_time, moving_time)
                   FROM activities WHERE type IS NOT NULL""", fetch='all') or []):
                meta[str(aid)] = (str(data)[:10] if data else None,
                                  CFG_MODALIDADES.get(tipo, tipo), dur)
        except Exception as e:
            return jsonify({'status': 'erro', 'mensagem': str(e)}), 500

        feitas, intervalos, sem_streams, restantes = 0, 0, 0, 0
        for aid in pendentes:
            if _time.time() - t0 > limite_s:
                restantes += 1
                continue
            info = meta.get(aid)
            if not info:
                continue
            data, mod, dur = info
            try:
                streams, _m = _db.get_streams(aid)
                if not streams:
                    sem_streams += 1
                    continue
                ext = ing.extrair_intervalos(streams, duracao_s=dur, modalidade=mod)
                if not ext:
                    continue
                intervalos += ing.gravar(conn, aid, data, mod, ext)
                feitas += 1
            except Exception as e:
                print(f"[RECALC] {aid}: {type(e).__name__}: {e}")

        if feitas:
            try:
                ddf.upload()
            except Exception as e:
                print(f"[RECALC] upload falhou: {e}")

        return jsonify({
            'status': 'ok', 'segundos_usados': round(_time.time() - t0, 1),
            'recalculadas': feitas, 'intervalos_reescritos': intervalos,
            'sem_streams_guardados': sem_streams,
            'faltam': restantes + max(0, len(pendentes) - feitas - sem_streams - restantes),
            'concluido': restantes == 0,
            'nota': 'repete enquanto concluido=false'})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/carregar_streams')
def api_fisiologia_carregar_streams():
    """Descarrega streams em falta da Intervals.icu.

    E' o passo que destranca a ingestao: sem streams guardados nao ha nada
    para extrair. Um pedido por sessao, por isso vai em blocos -- o limite
    da API sao 2500 pedidos por 15 min.

    ?limite=60[&tipos=Ride,Rowing]  -- repetir enquanto 'faltam' > 0.
    """
    try:
        import sync as _sync
        limite = min(request.args.get('limite', default=60, type=int), 150)
        tipos = request.args.get('tipos')
        tipos = [t.strip() for t in tipos.split(',')] if tipos else None
        res = _sync.sync_streams_bloco(limite=limite, tipos=tipos)
        res['proximo_passo'] = ('corre /api/fisiologia/ingerir_tudo depois de '
                                'carregar os streams')
        return jsonify(res)
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/progresso')
def api_fisiologia_progresso():
    """Quanto falta ingerir. Serve para saber quando parar de repetir."""
    try:
        import db as _db
        import drive_db_fisiologia as ddf
        conn = ddf.get_conn()

        ja = {r[0] for r in conn.execute(
            "SELECT DISTINCT activity_id FROM fisiologia_intervalos")}
        linhas = _db._exec(
            "SELECT id, type FROM activities WHERE type IS NOT NULL",
            fetch='all') or []

        elegiveis, por_mod = 0, {}
        for aid, tipo in linhas:
            mod = CFG_MODALIDADES.get(tipo, tipo)
            if mod not in ('Row', 'Ski', 'Bike', 'Run'):
                continue
            elegiveis += 1
            d = por_mod.setdefault(mod, {'total': 0, 'ingeridas': 0})
            d['total'] += 1
            if str(aid) in ja:
                d['ingeridas'] += 1

        feitas = sum(d['ingeridas'] for d in por_mod.values())
        n_int = conn.execute(
            "SELECT COUNT(*) FROM fisiologia_intervalos WHERE valido = 1").fetchone()[0]

        streams_info = {}
        try:
            streams_info = _db.streams_stats()
        except Exception as e:
            streams_info = {'erro': str(e)}

        return jsonify({
            'status': 'ok', 'atividades_elegiveis': elegiveis,
            'ja_ingeridas': feitas, 'em_falta': elegiveis - feitas,
            'percentagem': round(100.0 * feitas / elegiveis, 1) if elegiveis else 0,
            'intervalos_na_bd': n_int, 'por_modalidade': por_mod,
            'streams': streams_info,
            'concluido': feitas >= elegiveis,
            'travao': ('faltam streams guardados: corre '
                       '/api/fisiologia/carregar_streams?limite=60 varias '
                       'vezes antes de voltar a ingerir')
            if (elegiveis - feitas) > 0 else None})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/ingerir_tudo')
def api_fisiologia_ingerir_tudo():
    """Ingere em ciclo ate acabar ou ate esgotar o tempo permitido.

    ?segundos=120  -- limite de tempo, para nao rebentar o timeout do proxy.
    Repetir enquanto 'concluido' for false.
    """
    try:
        import time as _time
        import db as _db
        import drive_db_fisiologia as ddf
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'utils'))
        import fisiologia_ingestor as ing

        limite_s = min(request.args.get('segundos', default=120, type=int), 240)
        t0 = _time.time()
        conn = ddf.get_conn()

        ja = {r[0] for r in conn.execute(
            "SELECT DISTINCT activity_id FROM fisiologia_intervalos")}
        linhas = _db._exec(
            """SELECT id, date, type, COALESCE(elapsed_time, moving_time)
               FROM activities WHERE type IS NOT NULL
               ORDER BY date DESC""", fetch='all') or []

        feitas, intervalos, sem_streams, sem_blocos, erros = 0, 0, 0, 0, 0
        restantes = 0
        for aid, data, tipo, dur in linhas:
            mod = CFG_MODALIDADES.get(tipo, tipo)
            if mod not in ('Row', 'Ski', 'Bike', 'Run'):
                continue
            aid = str(aid)
            if aid in ja:
                continue
            if _time.time() - t0 > limite_s:
                restantes += 1
                continue
            try:
                streams, _m = _db.get_streams(aid)
                if not streams:
                    sem_streams += 1
                    continue
                ext = ing.extrair_intervalos(streams, duracao_s=dur, modalidade=mod)
                if not ext:
                    sem_blocos += 1
                    continue
                intervalos += ing.gravar(conn, aid,
                                         str(data)[:10] if data else None, mod, ext)
                feitas += 1
            except Exception as e:
                erros += 1
                print(f"[INGESTOR] {aid}: {type(e).__name__}: {e}")

        if feitas:
            try:
                ddf.upload()
            except Exception as e:
                print(f"[INGESTOR] upload falhou: {e}")

        return jsonify({
            'status': 'ok', 'segundos_usados': round(_time.time() - t0, 1),
            'atividades_ingeridas': feitas, 'intervalos_criados': intervalos,
            'sem_streams_guardados': sem_streams,
            'sem_blocos_detectados': sem_blocos, 'erros': erros,
            'ficaram_por_fazer': restantes,
            'concluido': restantes == 0,
            'nota': ('repete enquanto concluido=false; o que ja foi gravado '
                     'esta no .db e nao se perde ao reiniciar')})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/ingerir')
def api_fisiologia_ingerir():
    """Cria linhas em fisiologia_intervalos a partir dos streams.

    E' o passo que faltava: sem isto o Perfil por Watts ficava preso as
    atividades que alguem inseriu por fora do projecto.

    ?limite=40[&modalidade=Bike][&refazer=1]
    Idempotente: salta as atividades que ja tem intervalos, salvo &refazer=1.
    """
    try:
        import db as _db
        import drive_db_fisiologia as ddf
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'utils'))
        import fisiologia_ingestor as ing

        limite = request.args.get('limite', default=40, type=int)
        mod_alvo = request.args.get('modalidade')
        refazer = request.args.get('refazer') in ('1', 'true', 'sim')

        conn = ddf.get_conn()
        ja_tem = {r[0] for r in conn.execute(
            "SELECT DISTINCT activity_id FROM fisiologia_intervalos")}

        cond, params = ["type IS NOT NULL"], []
        if mod_alvo:
            variantes = [k for k, v in CFG_MODALIDADES.items() if v == mod_alvo]
            if variantes:
                cond.append(f"type IN ({','.join('?' * len(variantes))})")
                params.extend(variantes)
        params.append(limite * 3)

        linhas = _db._exec(
            f"""SELECT id, date, type, COALESCE(elapsed_time, moving_time)
                FROM activities WHERE {' AND '.join(cond)}
                ORDER BY date DESC LIMIT ?""", tuple(params), fetch='all') or []

        feitas, saltadas, sem_streams, sem_blocos, erros = 0, 0, 0, 0, 0
        total_intervalos = 0
        detalhe = []

        for aid, data, tipo, dur in linhas:
            if feitas >= limite:
                break
            mod = CFG_MODALIDADES.get(tipo, tipo)
            if mod not in ('Row', 'Ski', 'Bike', 'Run'):
                continue
            aid = str(aid)
            if aid in ja_tem and not refazer:
                saltadas += 1
                continue
            try:
                streams, _m = _db.get_streams(aid)
                if not streams:
                    sem_streams += 1
                    continue
                extraidos = ing.extrair_intervalos(streams, duracao_s=dur,
                                                   modalidade=mod)
                if not extraidos:
                    sem_blocos += 1
                    continue
                n = ing.gravar(conn, aid, str(data)[:10] if data else None,
                               mod, extraidos)
                feitas += 1
                total_intervalos += n
                detalhe.append({'activity_id': aid, 'modalidade': mod,
                                'data': str(data)[:10] if data else None,
                                'intervalos': n})
            except Exception as e:
                erros += 1
                detalhe.append({'activity_id': aid, 'erro': f"{type(e).__name__}: {e}"})

        if feitas:
            try:
                ddf.upload()
            except Exception as e:
                print(f"[INGESTOR] sync falhou: {e}")

        return jsonify({
            'status': 'ok', 'atividades_ingeridas': feitas,
            'intervalos_criados': total_intervalos,
            'ja_tinham_intervalos': saltadas,
            'sem_streams_guardados': sem_streams,
            'sem_blocos_detectados': sem_blocos,
            'erros': erros, 'detalhe': detalhe[:20],
            'nota': 'corre varias vezes ate ja_tinham_intervalos estabilizar'})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/fisiologia/cobertura_metricas')
def api_fisiologia_cobertura_metricas():
    """Que metrica/agregacao tem mesmo dados na BD do perfil por watts."""
    try:
        from tabs import tab_metabol as tm
        cob = tm.cobertura_metricas()
        opcionais = []
        for m in getattr(tm, 'METRICAS_OPCIONAIS', []):
            info = cob.get(m) or {}
            if any((v or {}).get('coluna_usada') and (v or {}).get('cobertura_pct', 0) >= 5
                   for v in info.values()):
                opcionais.append(m)
        fracas = []
        for m, ags in cob.items():
            if m.startswith('_'):
                continue
            for a, info in ags.items():
                if not info.get('utilizavel'):
                    fracas.append(f"{m}/{a}: {info.get('cobertura_pct')}%")
        return jsonify({'status': 'ok', 'cobertura': cob,
                        'opcionais_com_dados': opcionais,
                        'cobertura_baixa': fracas,
                        'nota': ('Colunas abaixo de 20% de cobertura dao graficos '
                                 'com poucos pontos; a escolha e feita pela '
                                 'coluna equivalente com mais dados.')})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 500


@app.route('/api/fisiologia/cobertura')
def api_fisiologia_cobertura():
    """Onde estao os dados: atividades no Postgres, streams guardados, e
    quantas chegaram mesmo a' BD de fisiologia.

    Serve para perceber porque e' que sessoes antigas nao aparecem no
    aquecimento: se estao em 'activities' mas nao em 'fisiologia_intervalos',
    falta o passo de extraccao de intervalos.
    """
    try:
        import db as _db
        import drive_db_fisiologia as ddf
        out = {'status': 'ok'}

        try:
            out['streams'] = _db.streams_stats()
        except Exception as e:
            out['streams'] = {'erro': str(e)}

        try:
            linhas = _db._exec(
                """SELECT type, COUNT(*) FROM activities
                   GROUP BY type ORDER BY COUNT(*) DESC""", fetch='all') or []
            out['activities_por_tipo'] = {r[0]: r[1] for r in linhas}
        except Exception as e:
            out['activities_por_tipo'] = {'erro': str(e)}

        try:
            fc = ddf.get_conn()
            linhas = fc.execute(
                """SELECT modalidade, COUNT(DISTINCT activity_id),
                          MIN(data), MAX(data)
                   FROM fisiologia_intervalos WHERE valido = 1
                   GROUP BY modalidade""").fetchall()
            out['fisiologia_intervalos'] = {
                r[0]: {'atividades': r[1], 'de': r[2], 'ate': r[3]}
                for r in linhas}
        except Exception as e:
            out['fisiologia_intervalos'] = {'erro': str(e)}

        out['nota'] = ('Se activities_por_tipo tiver muito mais sessoes do que '
                       'fisiologia_intervalos, faltam extrair intervalos dessas '
                       'atividades -- e nao ha, neste repo, codigo que o faca.')
        return jsonify(out)
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/inspeccionar')
def api_aquecimento_inspeccionar():
    """Mostra os watts e duracoes reais de uma sessao, para se perceber
    porque e' que nao bateu no protocolo.

    ?data=2024-01-03&modalidade=Bike   ou   ?activity_id=i12345
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import aquecimento_analyzer as aa
        import drive_db_fisiologia as ddf
        fc = ddf.get_conn()

        aid = request.args.get('activity_id')
        mod = request.args.get('modalidade')

        # ?rejeitada=1 -> apanha automaticamente uma que tenha falhado
        if not aid and request.args.get('rejeitada') in ('1', 'true', 'sim'):
            ac = aq_db.get_conn()
            q = "SELECT activity_id, modalidade FROM aquecimento_rejeitadas"
            p = ()
            if mod:
                q += " WHERE modalidade = ?"
                p = (mod,)
            q += " ORDER BY data DESC LIMIT 1"
            r = ac.execute(q, p).fetchone()
            if not r:
                return jsonify({'status': 'nao_encontrada',
                                'mensagem': 'nenhuma atividade rejeitada'}), 200
            aid, mod = r[0], r[1]

        if not aid:
            data = request.args.get('data')
            if not data:
                return jsonify({'status': 'erro',
                                'mensagem': 'usa ?activity_id=, ?data=&modalidade= ou ?rejeitada=1'}), 400
            if '/' in data:
                dia, mes, ano = data.split('/')
                data = f'{ano}-{mes.zfill(2)}-{dia.zfill(2)}'
            cond = "data LIKE ?"
            params = [data + '%']
            if mod:
                cond += " AND modalidade = ?"
                params.append(mod)
            linha = fc.execute(
                f"""SELECT activity_id, modalidade FROM fisiologia_intervalos
                    WHERE {cond} AND valido = 1 LIMIT 1""", tuple(params)).fetchone()
            if not linha:
                return jsonify({'status': 'nao_encontrada',
                                'mensagem': f'sem atividade na BD para {data}',
                                'nota': 'a atividade ainda nao foi processada'}), 200
            aid, mod = linha[0], linha[1]

        analyzer = aa.AquecimentoAnalyzer(fc)
        intervalos = analyzer._carregar_intervalos(aid)
        proto = aa.PROTOCOLOS.get(mod, {})
        resultado = analyzer.analisar_atividade(aid, mod)

        return jsonify({
            'status': 'ok',
            'activity_id': aid,
            'modalidade': mod,
            'protocolo_esperado': proto,
            'n_intervalos': len(intervalos),
            'intervalos': [{
                'n': iv.get('interval_num'),
                'watts': round(iv['watts_medio']) if iv.get('watts_medio') else None,
                'dur_work_s': iv.get('dur_work_s'),
                'dur_rec_s': iv.get('dur_rec_s'),
            } for iv in intervalos[:15]],
            'resultado': {k: v for k, v in resultado.items() if k != 'blocos'},
        })
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/scan')
def api_aquecimento_scan():
    """Varre TODO o historico, todas as modalidades, so o que ainda nao foi
    analisado. Idempotente -- pode correr as vezes que forem precisas."""
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import drive_db_fisiologia as ddf
        forcar = request.args.get('forcar') in ('1', 'true', 'sim')
        conn = ddf.get_conn()
        if forcar:
            c = aq_db.get_conn()
            c.execute("DELETE FROM aquecimento_blocos")
            c.execute("DELETE FROM aquecimento_rejeitadas")
            c.commit()
        atividades = conn.execute(
            """SELECT activity_id, modalidade, MAX(data) AS data
               FROM fisiologia_intervalos
               WHERE valido = 1 AND modalidade IN ('Row', 'Ski', 'Bike')
               GROUP BY activity_id, modalidade
               ORDER BY data ASC""").fetchall()

        analyzer = AquecimentoAnalyzer(conn)
        det, rej, salt, motivos = 0, 0, 0, {}
        for row in atividades:
            aid, mod, data = row[0], row[1], row[2]
            if aq_db.ja_analisada(aid, aqs.VERSAO_DETECTOR):
                salt += 1
                continue
            r = analyzer.analisar_atividade(aid, mod)
            if r.get('detectado'):
                aq_db.salvar_blocos(aid, mod, data, r['blocos'], sync=False)
                det += 1
            else:
                m = r.get('motivo', 'desconhecido')
                aq_db.marcar_rejeitada(aid, mod, data, m)
                motivos[m] = motivos.get(m, 0) + 1
                rej += 1
        if det or rej:
            aq_db.sincronizar()
        return jsonify({'status': 'ok', 'total_atividades': len(atividades),
                        'forcado': forcar, 'detectados': det,
                        'rejeitados': rej, 'ja_analisadas': salt,
                        'motivos': motivos})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/aquecimento/calibrar', methods=['GET', 'POST'])
def api_aquecimento_calibrar():
    """Varre atividades historicas a procura do protocolo.

    ?modalidade=Row[&desde=2024-01-01][&limite=500]
    Sem ?desde=, comeca na atividade mais antiga da modalidade.
    """
    if not AQUECIMENTO_ENABLED:
        return _aq_indisponivel()
    try:
        import drive_db_fisiologia as ddf
        if request.method == 'POST' and request.get_json(silent=True):
            body = request.get_json()
            mod = body.get('modalidade')
            desde = body.get('desde')
            limite = int(body.get('limite', 500))
        else:
            mod = request.args.get('modalidade')
            desde = request.args.get('desde')
            limite = request.args.get('limite', default=500, type=int)

        conn = ddf.get_conn()
        cond, params = ['valido = 1'], []
        if mod:
            cond.append('modalidade = ?')
            params.append(mod)
        if desde:
            cond.append('data >= ?')
            params.append(desde)
        params.append(limite)

        atividades = conn.execute(
            f"""SELECT activity_id, modalidade, MAX(data) AS data
                FROM fisiologia_intervalos
                WHERE {' AND '.join(cond)}
                GROUP BY activity_id, modalidade
                ORDER BY data ASC LIMIT ?""", tuple(params)).fetchall()

        analyzer = AquecimentoAnalyzer(conn)
        detectados, rejeitados, saltados, motivos = 0, 0, 0, {}

        for row in atividades:
            aid, modalidade, data = row[0], row[1], row[2]
            if modalidade not in ('Row', 'Ski', 'Bike'):
                continue
            if aq_db.ja_analisada(aid, aqs.VERSAO_DETECTOR):
                saltados += 1
                continue
            r = analyzer.analisar_atividade(aid, modalidade)
            if r.get('detectado'):
                aq_db.salvar_blocos(aid, modalidade, data, r['blocos'], sync=False)
                detectados += 1
            else:
                motivo = r.get('motivo', 'desconhecido')
                aq_db.marcar_rejeitada(aid, modalidade, data, motivo)
                motivos[motivo] = motivos.get(motivo, 0) + 1
                rejeitados += 1

        aq_db.sincronizar()
        return jsonify({'status': 'ok', 'modalidade': mod, 'desde': desde,
                        'analisadas': len(atividades), 'detectados': detectados,
                        'rejeitados': rejeitados, 'ja_analisadas': saltados,
                        'motivos': motivos})
    except Exception as e:
        import traceback
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


# Endpoints de CP e do historico do perfil (api_cp.py), registados no fim
# para que o perfil_metabolico_dados e o limiares_externos_dados ja' existam
# quando o modulo for importado.
import api_cp
api_cp.registar(app)
import run_curvas
run_curvas.registar(app)

# Diagnostico de streams e campos de HRV: descobrir os nomes reais em vez
# de os assumir. Adivinhar ja' custou duas rondas neste projecto.
import api_streams_diag
api_streams_diag.registar(app)


# ── Training: biblioteca de protocolos ────────────────────────────────────
# Tolerâncias centralizadas para análise planejado×realizado
_TRAINING_TOLERANCIAS = {
    'duracao_pct':    0.05,   # ±5%
    'work_pct':       0.05,   # ±5%
    'recovery_pct':   0.10,   # ±10%
    'potencia_pct':   0.05,   # ±5%
    'fc_abs':         5.0,    # ±5 bpm
}

@app.route('/api/training/biblioteca', methods=['GET'])
def api_training_biblioteca_listar():
    """Lista protocolos da biblioteca com filtros opcionais.
    ?modalidade=Bike ?limitador=cardiaco ?zona=Z2 ?tipo=Threshold
    ?compativel_com_limitador_atual=1 (filtra pelo limitador de /api/training/contexto)
    """
    try:
        import drive_db_perfil as ddp
        cn = ddp.get_conn()
        cond, args = ['ativo = 1'], []
        if request.args.get('modalidade'):
            cond.append('modalidade = ?'); args.append(request.args['modalidade'])
        if request.args.get('limitador'):
            cond.append('limitador = ?'); args.append(request.args['limitador'])
        if request.args.get('zona'):
            cond.append('zona = ?'); args.append(request.args['zona'])
        if request.args.get('tipo'):
            cond.append('tipo_treino = ?'); args.append(request.args['tipo'])
        if request.args.get('prioridade'):
            cond.append('prioridade = ?'); args.append(request.args['prioridade'])
        w = 'WHERE ' + ' AND '.join(cond)
        rows = cn.execute(
            f'SELECT * FROM training_library {w} ORDER BY modalidade, prioridade, nome',
            args).fetchall()
        cols = [d[0] for d in cn.execute(f'SELECT * FROM training_library {w} LIMIT 0', args).description or []]
        # fallback para obter colunas
        if not cols:
            cols = [d[0] for d in cn.execute('SELECT * FROM training_library LIMIT 0').description]
        items = []
        for r in rows:
            proto = dict(zip(cols, r))
            # blocos do protocolo
            blocos = cn.execute(
                'SELECT * FROM training_library_blocks WHERE training_id = ? ORDER BY ordem',
                (proto['id'],)).fetchall()
            if blocos:
                bcols = [d[0] for d in cn.execute(
                    'SELECT * FROM training_library_blocks WHERE training_id = ? LIMIT 0',
                    (proto['id'],)).description]
                proto['blocos'] = [dict(zip(bcols, b)) for b in blocos]
            else:
                proto['blocos'] = []
            items.append(proto)
        return jsonify({'status': 'ok', 'n': len(items), 'protocolos': items})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500

@app.route('/api/training/opcoes')
def api_training_opcoes():
    """Opções do training engine SQLite para uma modalidade.
    Usa tm_buscar_opcoes() de utils/training.py (secção B — engine SQLite).
    """
    try:
        import sys as _sys
        _sys.path.insert(0, 'utils')
        import training as _tr
        mod = (request.args.get('modalidade') or '').lower().strip()
        if not mod or mod not in ('bike', 'row', 'ski', 'run'):
            return jsonify({'status': 'erro',
                            'mensagem': 'modalidade obrigatória: bike|row|ski|run'}), 400
        lim_code = request.args.get('limitador') or None
        # Normalizar limiter_code (pode vir como chave canónica ou código directo)
        if lim_code and lim_code not in ('CD', 'UT', 'RD', 'FR', 'ME', 'CO2'):
            lim_code = _tr.tm_limiter_code(lim_code) or lim_code

        def _f(k):
            v = request.args.get(k)
            if v in (None, ''): return None
            try: return float(v)
            except: return None

        # pontos_observados: JSON array de {rpe, watts, fc, zona} vindo do contexto
        pontos_observados_raw = request.args.get('pontos_observados') or None
        pontos_observados = []
        if pontos_observados_raw:
            try:
                import json as _json_ops
                pontos_observados = _json_ops.loads(pontos_observados_raw)
                if not isinstance(pontos_observados, list):
                    pontos_observados = []
            except Exception:
                pontos_observados = []

        opcoes = _tr.tm_buscar_opcoes(
            modality_code=mod,
            limiter_code_atual=lim_code,
            filtro_zona=request.args.get('zona') or None,
            filtro_tipo=request.args.get('tipo') or None,
            filtro_limitador=request.args.get('filtro_limitador') or None,
            filtro_work=request.args.get('work') or None,
            bp1_w=_f('bp1_w'), bp2_w=_f('bp2_w'),
            bp1_bpm=_f('bp1_bpm'), bp2_bpm=_f('bp2_bpm'),
            n_max=min(int(request.args.get('n') or 10), 50),
            pontos_observados=pontos_observados,  # Trava 4: pontos VST Dia 2
        )
        return jsonify({'status': 'ok', 'modalidade': mod,
                        'n': len(opcoes), 'opcoes': opcoes})
    except Exception as e:
        import traceback as _tb
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': _tb.format_exc()}), 500


def _json_de_rota(endpoint):
    """Chama outra rota de leitura desta app e devolve o JSON (ou {})."""
    try:
        r = app.view_functions[endpoint]()
        r = r[0] if isinstance(r, tuple) else r
        return r.get_json(silent=True) or {}
    except Exception as e:
        print(f'[training/perfil] {endpoint}: {e}')
        return {}


@app.route('/api/training/perfil')
def api_training_perfil():
    """Perfil de treino por modalidade, para a aba Training. Só lê.

    Não guarda nada: lê sempre o último limiar gravado na Moxy (o «Gravar»
    da Moxy e da VST escrevem em moxy_limiares), por isso cada gravação
    actualiza o Training de imediato.
      - BP1/BP2 em W e FC, coerência e blocos do teste: moxy_limiares
      - pontos da VST (RPE por intervalo): /api/training/contexto
      - α1 individual (só complemento): /api/moxy/dfa/individual
      - CP e W′: api_cp.cp_na_data (CP-Model gravado, ou calculado agora)
    """
    import json
    import classe_treino as _ct
    import api_cp as _acp
    mods = {}
    try:
        import drive_db_moxy_vst as _mv
        cn = _mv.get_moxy_vst_conn()
        try:
            lims = _mv.listar_moxy_limiares(cn)
        finally:
            cn.close()
    except Exception as e:
        lims = []
        print(f'[training/perfil] moxy_limiares: {e}')
    for l in lims:   # do mais recente para o mais antigo
        m = l.get('modalidade')
        if m not in ('Bike', 'Row', 'Ski') or m in mods or not (l.get('bp1_w') and l.get('bp2_w')):
            continue
        try:
            blocos = (json.loads(l.get('metodos_json') or '{}') or {}).get('blocos') or []
        except Exception:
            blocos = []
        mods[m] = {
            'activity_id': l['activity_id'], 'data': l.get('data'),
            'gravado_em': l.get('gravado_em'),
            'bp1_w': l['bp1_w'], 'bp1_bpm': l.get('bp1_bpm'),
            'bp2_w': l['bp2_w'], 'bp2_bpm': l.get('bp2_bpm'),
            'coerencia': l.get('coerencia'),
            'coerencia_n_passou': l.get('coerencia_n_passou'),
            'coerencia_n_testes': l.get('coerencia_n_testes'),
            'rede_limitador': l.get('rede_limitador'),
            'blocos': [[b.get('watts'), b.get('heartrate_fim'), b.get('respiration_fim'),
                        b.get('dfa_a1'), b.get('rpe')]
                       for b in blocos if b.get('watts')],
        }
    ctx = (_json_de_rota('api_training_contexto').get('modalidades') or {})
    dfa = _json_de_rota('api_moxy_dfa_individual')
    fixo = dfa.get('fixo') or {'BP1': 0.75, 'BP2': 0.5}
    for m in ('Bike', 'Row', 'Ski', 'Run'):
        d = mods.setdefault(m, {})
        c = ctx.get(m.lower()) or {}
        d['vst'] = {'id': c.get('vst_id'),
                    'pontos': [[p.get('watts'), p.get('rpe'), p.get('fc')]
                               for p in (c.get('pontos_observados') or [])
                               if p.get('watts') is not None]}
        if m != 'Run':
            li = ((dfa.get('modalidades') or {}).get(m) or {}).get('limiares') or {}
            b1, b2 = li.get('BP1') or {}, li.get('BP2') or {}
            d['a1'] = {'bp1': b1.get('usar') or fixo['BP1'], 'bp2': b2.get('usar') or fixo['BP2'],
                       'confianca': [b1.get('confianca'), b2.get('confianca')],
                       # o DFA devolve o valor fixo quando nao tem confianca
                       'padrao': (b1.get('usar') in (None, fixo['BP1'])
                                  and b2.get('usar') in (None, fixo['BP2']))}
        try:
            cp = _acp.cp_na_data(m)
        except Exception as e:
            cp = {}
            print(f'[training/perfil] cp {m}: {e}')
        d['cp'] = {'cp_w': cp.get('cp_w'), 'wp_j': cp.get('wp_j'),
                   'origem': cp.get('origem'),
                   'gravado': cp.get('origem') == 'instantaneo gravado'}
    # catálogo anterior (data/training_master.db): as 10 regras e os tipos
    # auxiliares (IMT, isocápnico) aparecem como exemplos dentro das classes
    regras, auxiliares = [], []
    try:
        import training as _tr
        cn = _tr._tm_conn()
        try:
            regras = [dict(r) for r in cn.execute(
                "SELECT rule_id, zone, training_type, format, work_range, recovery_range, "
                "expected_rpe_work, limiter_codes, adaptation_target, mechanism_target, "
                "monitor_primary, success_rule, failure_rule, progression_rule, notes, "
                "evidence_level, source FROM training_rules ORDER BY rule_id")]
            auxiliares = [dict(r) for r in cn.execute(
                "SELECT training_type_code, training_type_name, typical_work, "
                "primary_physiological_targets, should_not_be_auto_assigned_to, "
                "evidence_level FROM training_types "
                "WHERE category = 'respiratory_auxiliary'")]
        finally:
            cn.close()
    except Exception as e:
        print(f'[training/perfil] training_master: {e}')
    return jsonify({'status': 'ok', 'modalidades': mods,
                    'regras': regras, 'auxiliares': auxiliares,
                    'classes': list(_ct.CLASSES),
                    'rpe_esperado': {k: list(v) for k, v in _ct.RPE_ESPERADO.items()}})


@app.route('/api/training/meta')
def api_training_meta():
    """Metadados do training engine SQLite para popular os filtros da UI."""
    try:
        import sys as _sys
        _sys.path.insert(0, 'utils')
        import training as _tr
        return jsonify({
            'status': 'ok',
            'training_types': _tr.tm_carregar_tipos(),
            'limiters':       _tr.tm_carregar_limiters(),
            'work_categories': _tr.tm_work_categories,
        })
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 500




@app.route('/api/training/biblioteca', methods=['POST'])
def api_training_biblioteca_criar():
    """Cria novo protocolo na biblioteca.
    Corpo JSON: campos de training_library + lista opcional de blocos.
    """
    try:
        import drive_db_perfil as ddp
        from datetime import datetime as _dt
        corpo = request.get_json(force=True, silent=True) or {}
        nome = (corpo.get('nome') or '').strip()
        modalidade = (corpo.get('modalidade') or '').strip()
        if not nome:
            return jsonify({'status': 'erro', 'mensagem': 'nome obrigatório'}), 400
        if modalidade not in ('Bike', 'Row', 'Ski', 'Run'):
            return jsonify({'status': 'erro', 'mensagem': 'modalidade inválida'}), 400
        agora = _dt.now().isoformat(timespec='seconds')
        cn = ddp.get_conn()
        cur = cn.execute(
            """INSERT INTO training_library
               (nome, modalidade, tipo_treino, objetivo, limitador, zona,
                series, work_seconds, recovery_seconds, work_total_seconds,
                duration_total_seconds, intensidade_min, intensidade_max,
                intensidade_unidade, alvo_power_min, alvo_power_max,
                alvo_hr_min, alvo_hr_max, alvo_rpe_min, alvo_rpe_max,
                descricao, instrucoes, progressao, prioridade, ativo,
                criado_em, atualizado_em)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)""",
            (nome, modalidade,
             corpo.get('tipo_treino'), corpo.get('objetivo'),
             corpo.get('limitador'), corpo.get('zona'),
             corpo.get('series'), corpo.get('work_seconds'),
             corpo.get('recovery_seconds'), corpo.get('work_total_seconds'),
             corpo.get('duration_total_seconds'),
             corpo.get('intensidade_min'), corpo.get('intensidade_max'),
             corpo.get('intensidade_unidade'),
             corpo.get('alvo_power_min'), corpo.get('alvo_power_max'),
             corpo.get('alvo_hr_min'), corpo.get('alvo_hr_max'),
             corpo.get('alvo_rpe_min'), corpo.get('alvo_rpe_max'),
             corpo.get('descricao'), corpo.get('instrucoes'),
             corpo.get('progressao'), corpo.get('prioridade', 'principal'),
             agora, agora))
        training_id = cur.lastrowid
        # inserir blocos se fornecidos
        for i, bloco in enumerate(corpo.get('blocos') or []):
            cn.execute(
                """INSERT INTO training_library_blocks
                   (training_id, ordem, tipo_bloco, nome, series,
                    duration_seconds, work_seconds, recovery_seconds,
                    intensidade_min, intensidade_max, intensidade_unidade,
                    zona, alvo_power_min, alvo_power_max,
                    alvo_hr_min, alvo_hr_max, observacoes)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (training_id, bloco.get('ordem', i),
                 bloco.get('tipo_bloco'), bloco.get('nome'),
                 bloco.get('series'), bloco.get('duration_seconds'),
                 bloco.get('work_seconds'), bloco.get('recovery_seconds'),
                 bloco.get('intensidade_min'), bloco.get('intensidade_max'),
                 bloco.get('intensidade_unidade'), bloco.get('zona'),
                 bloco.get('alvo_power_min'), bloco.get('alvo_power_max'),
                 bloco.get('alvo_hr_min'), bloco.get('alvo_hr_max'),
                 bloco.get('observacoes')))
        cn.commit()
        import drive_db_perfil as _ddp; _ddp.upload()
        return jsonify({'status': 'ok', 'id': training_id})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/training/biblioteca/<int:training_id>', methods=['PUT'])
def api_training_biblioteca_editar(training_id):
    """Actualiza campos de um protocolo existente."""
    try:
        import drive_db_perfil as ddp
        from datetime import datetime as _dt
        corpo = request.get_json(force=True, silent=True) or {}
        agora = _dt.now().isoformat(timespec='seconds')
        cn = ddp.get_conn()
        campos_editaveis = ['nome','modalidade','tipo_treino','objetivo','limitador',
            'zona','series','work_seconds','recovery_seconds','work_total_seconds',
            'duration_total_seconds','intensidade_min','intensidade_max',
            'intensidade_unidade','alvo_power_min','alvo_power_max',
            'alvo_hr_min','alvo_hr_max','alvo_rpe_min','alvo_rpe_max',
            'descricao','instrucoes','progressao','prioridade','ativo']
        sets, vals = [], []
        for c in campos_editaveis:
            if c in corpo:
                sets.append(f'{c}=?'); vals.append(corpo[c])
        if not sets:
            return jsonify({'status': 'erro', 'mensagem': 'nenhum campo a actualizar'}), 400
        sets.append('atualizado_em=?'); vals.append(agora)
        vals.append(training_id)
        cn.execute(f"UPDATE training_library SET {','.join(sets)} WHERE id=?", vals)
        cn.commit()
        import drive_db_perfil as _ddp; _ddp.upload()
        return jsonify({'status': 'ok'})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 500


@app.route('/api/training/biblioteca/<int:training_id>', methods=['DELETE'])
def api_training_biblioteca_desativar(training_id):
    """Desactiva (soft-delete) um protocolo."""
    try:
        import drive_db_perfil as ddp
        from datetime import datetime as _dt
        cn = ddp.get_conn()
        cn.execute("UPDATE training_library SET ativo=0, atualizado_em=? WHERE id=?",
                   (_dt.now().isoformat(timespec='seconds'), training_id))
        cn.commit()
        import drive_db_perfil as _ddp; _ddp.upload()
        return jsonify({'status': 'ok'})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 500


@app.route('/api/training/actividades-recentes')
def api_training_actividades_recentes():
    """Lista actividades reais recentes para seleccionar como 'executado'.
    ?n=20 ?modalidade=Bike ?q=<texto>
    Não duplica dados — lê de activities (intervals.db).
    """
    try:
        import db as _db
        from config import TYPE_MAP
        n = min(int(request.args.get('n') or 30), 100)
        modalidade = request.args.get('modalidade', '').strip()
        q = request.args.get('q', '').strip().lower()
        cond, args = ['raw IS NOT NULL'], []
        if modalidade:
            variantes = [k for k, v in TYPE_MAP.items() if v == modalidade]
            if variantes:
                cond.append(f"type IN ({','.join('?'*len(variantes))})"); args += variantes
        if q:
            cond.append("(LOWER(name) LIKE ? OR LOWER(id) LIKE ?)"); args += [f'%{q}%', f'%{q}%']
        rows = _db._exec(
            f"SELECT id, date, type, name, elapsed_time, avg_watts, avg_hr, rpe "
            f"FROM activities WHERE {' AND '.join(cond)} "
            f"ORDER BY date DESC LIMIT ?",
            tuple(args + [n]), fetch='all') or []
        items = []
        for aid, date, tipo, nome, dur, avg_w, avg_hr, rpe in rows:
            items.append({
                'activity_id': str(aid),
                'date': str(date),
                'modalidade': TYPE_MAP.get(tipo, tipo),
                'nome': nome,
                'elapsed_time': dur,
                'avg_watts': avg_w,
                'avg_hr': avg_hr,
                'rpe': rpe,
            })
        return jsonify({'status': 'ok', 'n': len(items), 'actividades': items})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500


@app.route('/api/training/analisar-execucao', methods=['POST'])
def api_training_analisar_execucao():
    """Compara protocolo planificado (training_library) com actividade real.

    Corpo: {training_id: int, activity_id: str, gravar: bool (default: false)}

    Análise:
      A) Duração total: elapsed_time vs duration_total_seconds (±5%)
      B) Work total: z2_sec+z3_sec vs work_total_seconds (±5%)
      C) Potência: avg_watts vs alvo_power_min/max (±5%)
      D) FC: avg_hr vs alvo_hr_min/max (±5 bpm)
      E) Séries: se definido no protocolo
      F) Zona: tempo na zona alvo vs work_total
    Classificação: executado_conforme|parcialmente|fora_protocolo|nao_avaliavel
    """
    try:
        import db as _db
        import drive_db_perfil as ddp
        from datetime import datetime as _dt
        from config import TYPE_MAP
        corpo = request.get_json(force=True, silent=True) or {}
        training_id = corpo.get('training_id')
        activity_id = str(corpo.get('activity_id') or '').strip()
        gravar = bool(corpo.get('gravar', False))
        if not training_id or not activity_id:
            return jsonify({'status': 'erro',
                            'mensagem': 'training_id e activity_id obrigatórios'}), 400

        cn = ddp.get_conn()
        # Protocolo planificado
        proto_row = cn.execute(
            'SELECT * FROM training_library WHERE id=?', (training_id,)).fetchone()
        if not proto_row:
            return jsonify({'status': 'erro', 'mensagem': 'protocolo não encontrado'}), 404
        pcols = [d[0] for d in cn.execute('SELECT * FROM training_library LIMIT 0').description]
        proto = dict(zip(pcols, proto_row))

        # Actividade real
        act_row = _db._exec(
            "SELECT elapsed_time, avg_watts, avg_hr, rpe, z1_sec, z2_sec, z3_sec, type "
            "FROM activities WHERE id=?", (activity_id,), fetch='one')
        if not act_row:
            return jsonify({'status': 'erro', 'mensagem': 'actividade não encontrada'}), 404
        dur_r, w_r, hr_r, rpe_r, z1_r, z2_r, z3_r, tipo_r = act_row
        work_r = (z2_r or 0) + (z3_r or 0)  # proxy: work = Z2 + Z3

        tol = _TRAINING_TOLERANCIAS
        metricas = {}

        # A) Duração total
        if proto.get('duration_total_seconds') and dur_r:
            plan = proto['duration_total_seconds']
            pct = dur_r / plan
            ok = abs(1 - pct) <= tol['duracao_pct']
            metricas['duracao'] = {
                'planificado_s': plan, 'realizado_s': int(dur_r),
                'pct': round(pct * 100, 1),
                'dentro_tolerancia': ok, 'tolerancia_pct': tol['duracao_pct'] * 100,
            }

        # B) Work total
        if proto.get('work_total_seconds') and work_r:
            plan = proto['work_total_seconds']
            pct = work_r / plan
            ok = abs(1 - pct) <= tol['work_pct']
            metricas['work'] = {
                'planificado_s': plan, 'realizado_s': int(work_r),
                'pct': round(pct * 100, 1),
                'dentro_tolerancia': ok, 'tolerancia_pct': tol['work_pct'] * 100,
            }

        # C) Potência
        if proto.get('alvo_power_min') and proto.get('alvo_power_max') and w_r:
            alvo_mid = (proto['alvo_power_min'] + proto['alvo_power_max']) / 2
            dentro = proto['alvo_power_min'] * (1 - tol['potencia_pct']) <= w_r <= proto['alvo_power_max'] * (1 + tol['potencia_pct'])
            metricas['potencia'] = {
                'alvo_min': proto['alvo_power_min'], 'alvo_max': proto['alvo_power_max'],
                'realizado': round(w_r, 1), 'dentro_alvo': dentro,
                'tolerancia_pct': tol['potencia_pct'] * 100,
            }

        # D) FC
        if proto.get('alvo_hr_min') and proto.get('alvo_hr_max') and hr_r:
            dentro = (proto['alvo_hr_min'] - tol['fc_abs']) <= hr_r <= (proto['alvo_hr_max'] + tol['fc_abs'])
            metricas['fc'] = {
                'alvo_min': proto['alvo_hr_min'], 'alvo_max': proto['alvo_hr_max'],
                'realizado': round(hr_r, 1), 'dentro_alvo': dentro,
                'tolerancia_bpm': tol['fc_abs'],
            }

        # E) RPE
        if rpe_r:
            metricas['rpe'] = {'realizado': rpe_r, 'alvo_min': proto.get('alvo_rpe_min'),
                               'alvo_max': proto.get('alvo_rpe_max')}

        # Classificação global
        avaliados = [v for v in metricas.values() if 'dentro_tolerancia' in v or 'dentro_alvo' in v]
        if not avaliados:
            classificacao = 'nao_avaliavel'
            pct_execucao = None
        else:
            n_ok = sum(1 for v in avaliados
                       if v.get('dentro_tolerancia', True) and v.get('dentro_alvo', True))
            pct_execucao = round(n_ok / len(avaliados) * 100, 1)
            if pct_execucao >= 80:
                classificacao = 'executado_conforme'
            elif pct_execucao >= 50:
                classificacao = 'parcialmente'
            else:
                classificacao = 'fora_protocolo'

        resultado = {
            'status': 'ok',
            'training_id': training_id,
            'activity_id': activity_id,
            'protocolo_nome': proto['nome'],
            'modalidade': proto['modalidade'],
            'limitador_protocolo': proto.get('limitador'),
            'classificacao': classificacao,
            'percentual_execucao': pct_execucao,
            'metricas': metricas,
            'tolerancias': tol,
        }

        # Gravar no histórico se pedido
        if gravar:
            import json as _json
            cn.execute(
                """INSERT INTO training_executions
                   (training_id, activity_id, modalidade, analisado_em,
                    percentual_execucao, classificacao, resultado_json, limitador_contexto)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (training_id, activity_id, proto['modalidade'],
                 _dt.now().isoformat(timespec='seconds'),
                 pct_execucao, classificacao,
                 _json.dumps(resultado, ensure_ascii=False),
                 None))
            cn.commit()
            ddp.upload()

        return jsonify(resultado)
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500



@app.route('/api/admin/download-db')
def api_admin_download_db():
    """Serve o perfil_historico.db actual para download manual.

    Uso obrigatório:
      1. Baixar este ficheiro.
      2. Fazer upload para o Google Drive na pasta:
         https://drive.google.com/drive/folders/11oXQPkFrG6ZBCsvjDqb8RAiE_VfwBSfV
         (substituir o ficheiro existente, ou criar se for a 1ª vez).
      3. A partir daí, o upload automático passa a funcionar.

    Contém todas as tabelas:
      moxy_analises, vst_conjuntos, activity_interval_rpe,
      moxy_rpe, moxy_cortes, moxy_modo_blocos,
      cp_resultados, limiares_snapshots, perfil_snapshots,
      training_library, training_library_blocks, training_executions.
    """
    import os
    from flask import send_file, abort
    import drive_db_perfil as _ddp
    # Garantir que o schema está actualizado antes de servir
    try:
        cn = _ddp.get_conn()
        cn.close()
    except Exception:
        pass
    db_path = '/tmp/perfil_historico.db'
    if not os.path.exists(db_path):
        abort(404, 'perfil_historico.db não encontrado em /tmp')
    return send_file(
        db_path,
        mimetype='application/octet-stream',
        as_attachment=True,
        download_name='perfil_historico.db',
    )


@app.route('/api/admin/db-status')
def api_admin_db_status():
    """Diagnóstico completo do DB e da persistência no Drive."""
    import os, drive_db_perfil as _ddp
    try:
        # 1. Variáveis de ambiente
        gcp_ok     = bool(os.environ.get('GCP_SERVICE_ACCOUNT'))
        folder_id  = os.environ.get('GDRIVE_FOLDER_ID', _ddp._FOLDER_ID)

        # 2. Testar download (sem fazer nada no DB)
        ok_down, det_down = _ddp.download() if not os.path.exists(_ddp._LOCAL_DB) else (None, 'ficheiro já existe')

        # 3. Estado do DB
        cn = _ddp.get_conn()
        tbls = cn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        contagens = {}
        for (t,) in tbls:
            try:
                contagens[t] = cn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]
            except Exception:
                contagens[t] = None
        cn.close()

        db_path    = _ddp._LOCAL_DB
        tamanho_kb = round(os.path.getsize(db_path)/1024, 1) if os.path.exists(db_path) else None

        # 4. Testar upload
        ok_up, det_up = _ddp.upload()

        # 5. Diagnóstico
        if not gcp_ok:
            diagnostico = ('PROBLEMA: GCP_SERVICE_ACCOUNT não configurada no Railway. '
                           'Configure a variável de ambiente com o JSON da service account '
                           'e faça upload manual do perfil_historico.db para a pasta do Drive '
                           f'({folder_id}). Depois o upload/download automáticos funcionarão.')
        elif ok_up:
            diagnostico = 'OK: dados sincronizados com o Google Drive.'
        else:
            diagnostico = (f'PROBLEMA: upload falhou — {det_up}. '
                           'Baixe o DB em /api/admin/download-db e faça upload manual para o Drive.')

        return jsonify({
            'status': 'ok',
            'db_path': db_path,
            'tamanho_kb': tamanho_kb,
            'tabelas': contagens,
            'env': {
                'GCP_SERVICE_ACCOUNT': 'configurada' if gcp_ok else 'NÃO configurada ← causa provável do problema',
                'GDRIVE_FOLDER_ID': folder_id,
            },
            'upload_drive': {'ok': ok_up, 'detalhe': det_up},
            'diagnostico': diagnostico,
        })
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 500



@app.route('/admin/db')
def page_admin_db():
    """Página de diagnóstico e download do perfil_historico.db.

    Mostra estado de todas as tabelas, resultado do upload para o Drive,
    e disponibiliza o download do .db para upload manual.
    """
    html = """<!DOCTYPE html>
<html lang="pt">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ATHELTICA — DB Admin</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#0d1117;color:#c9d1d9;font-family:system-ui,sans-serif;padding:24px;max-width:900px}
h1{color:#5DADE2;margin-bottom:4px;font-size:20px}
.sub{color:#8b949e;font-size:12px;margin-bottom:20px}
.card{border:1px solid #30363d;border-radius:8px;padding:14px 16px;margin-bottom:14px;background:#161b22}
.card h2{font-size:13px;color:#8b949e;text-transform:uppercase;letter-spacing:.5px;margin-bottom:10px}
table{width:100%;border-collapse:collapse;font-size:12px}
th{color:#8b949e;text-align:left;padding:5px 8px;border-bottom:1px solid #30363d}
td{padding:5px 8px;border-bottom:1px solid #21262d}
.ok{color:#3FB950}.warn{color:#F0883E}.err{color:#E74C3C}
.btn{display:inline-block;padding:8px 18px;border-radius:6px;font-size:13px;font-weight:600;
     text-decoration:none;cursor:pointer;border:none}
.btn-dl{background:#1c2331;border:2px solid #5DADE2;color:#5DADE2}
.btn-dl:hover{background:#5DADE2;color:#0d1117}
.btn-status{background:#1c2331;border:1px solid #30363d;color:#8b949e}
.tag{display:inline-block;padding:2px 8px;border-radius:4px;font-size:10px;font-weight:600}
</style>
</head>
<body>
<h1>ATHELTICA — perfil_historico.db</h1>
<p class="sub">Diagnóstico e gestão da base de dados de perfil fisiológico.</p>

<div class="card">
  <h2>Download e instrução de bootstrap</h2>
  <p style="font-size:13px;margin-bottom:12px;color:#c9d1d9;">
    O upload automático para o Google Drive requer o módulo
    <code style="color:#5DADE2;">googleapiclient</code>. Quando não está disponível,
    os dados são gravados localmente em <code>/tmp/perfil_historico.db</code>
    (efémero — apagado no redeploy). Para persistir:
  </p>
  <ol style="font-size:12px;color:#8b949e;margin:0 0 14px 18px;line-height:2;">
    <li>Baixe o ficheiro abaixo (contém todos os dados actuais).</li>
    <li>Faça upload para a pasta do Google Drive:<br>
      <a href="https://drive.google.com/drive/folders/11oXQPkFrG6ZBCsvjDqb8RAiE_VfwBSfV"
         target="_blank" style="color:#5DADE2;">
        drive.google.com → pasta ATHELTICA
      </a>
    </li>
    <li>Se o ficheiro já existir, substitua-o. Se não existir, crie-o com esse nome.</li>
    <li>A partir daí, o upload automático passa a funcionar em cada gravação.</li>
  </ol>
  <a href="/api/admin/download-db" download="perfil_historico.db" class="btn btn-dl">
    ⬇ Baixar perfil_historico.db
  </a>
</div>

<div class="card">
  <h2>Estado das tabelas</h2>
  <div id="status">a carregar…</div>
</div>

<div class="card">
  <h2>Tabelas e dados</h2>
  <table>
    <thead><tr><th>Tabela</th><th>Registos</th><th>Propósito</th></tr></thead>
    <tbody id="tabelasBody"></tbody>
  </table>
</div>

<script>
const DESCRICOES = {
  moxy_analises: 'Análise completa de cada sessão MOXY (BP1/BP2, limitadores, 5-1-5, Rede Causal, json_completo)',
  vst_conjuntos: 'Par MOXY+VST — resultado da verificação (comparação BP1/BP2, recovery, limiter, hipotese, rede_causal)',
  activity_interval_rpe: 'RPE por intervalo da actividade (start_time, tipo, elapsed_time)',
  moxy_rpe: 'RPE por bloco MOXY (t0_s/t1_s/watts_medio)',
  moxy_cortes: 'Cortes de tempo definidos para cada sessão MOXY',
  moxy_modo_blocos: 'Modo WORK/RECOVERY escolhido para cada sessão',
  cp_resultados: 'Modelos CP/W′ calculados por modalidade',
  limiares_snapshots: 'Limiares percentílicos históricos',
  perfil_snapshots: 'Snapshots completos do perfil metabólico',
  training_library: 'Biblioteca de protocolos de treino planificados',
  training_library_blocks: 'Blocos internos de cada protocolo',
  training_executions: 'Histórico de execuções (protocolo × actividade real)',
  sqlite_sequence: 'Interno do SQLite',
};

fetch('/api/admin/db-status').then(r=>r.json()).then(function(d){
  const st = document.getElementById('status');
  const tb = document.getElementById('tabelasBody');

  if(d.status!=='ok'){ st.innerHTML='<span class="err">Erro: '+d.mensagem+'</span>'; return; }

  const upOk = d.upload_drive&&d.upload_drive.ok;
  st.innerHTML =
    '<div style="display:flex;gap:20px;flex-wrap:wrap;margin-bottom:10px;">'
    +'<div><span style="color:#8b949e;font-size:11px;">Ficheiro</span><br>'
    +'<code style="color:#5DADE2;">'+d.db_path+'</code></div>'
    +'<div><span style="color:#8b949e;font-size:11px;">Tamanho</span><br>'
    +'<b>'+(d.tamanho_kb||'?')+' KB</b></div>'
    +'<div><span style="color:#8b949e;font-size:11px;">Drive</span><br>'
    +'<span class="tag" style="background:'+(upOk?'#1a3a1a':'#3a1a1a')+';color:'+(upOk?'#3FB950':'#F0883E')+'">'
    +(upOk?'✓ SINCRONIZADO':'⚠ APENAS LOCAL')+'</span></div>'
    +'</div>'
    +(upOk?'':'<div style="font-size:11px;color:#8b949e;margin-top:6px;">'+d.instrucoes+'</div>');

  const tabs = d.tabelas||{};
  let rows = '';
  Object.entries(tabs).filter(([k])=>k!=='sqlite_sequence').sort().forEach(function([nome, n]){
    const cor = n>0?'#3FB950':n===0?'#8b949e':'#E74C3C';
    rows += '<tr>'
      +'<td><code style="color:#5DADE2;">'+nome+'</code></td>'
      +'<td style="color:'+cor+';font-weight:600;">'+(n===null?'erro':n)+'</td>'
      +'<td style="color:#8b949e;">'+(DESCRICOES[nome]||'')+'</td>'
      +'</tr>';
  });
  tb.innerHTML = rows;

}).catch(function(e){
  document.getElementById('status').innerHTML='<span class="err">Erro de rede: '+e.message+'</span>';
});
</script>
</body>
</html>"""
    return html



@app.route('/api/activity/<activity_id>/salvar-snapshot', methods=['POST'])
def api_activity_salvar_snapshot(activity_id):
    """Grava snapshot completo de uma actividade em perfil_historico.db.

    Recebe do frontend (JSON):
      {
        nome, data, modalidade, elapsed_time, avg_watts, avg_hr,
        rpe_sessao, z1_sec, z2_sec, z3_sec,
        icu_intervals: [...],    ← lista de icu_intervals
        rpe_intervalos: {...}    ← {start_time: rpe} de activity_interval_rpe
      }

    Grava em activity_snapshot (upsert por activity_id).
    Depois chama upload() para o Drive.
    """
    import traceback
    try:
        import drive_db_perfil as ddp, json as _json
        from datetime import datetime as _dt
        corpo = request.get_json(force=True, silent=True) or {}
        agora = _dt.now().isoformat(timespec='seconds')
        cn = ddp.get_conn()

        # Garantir que o schema existe (cria a tabela se não existir)
        import perfil_schema as ps
        ps.aplicar_schema(cn)

        aid = str(activity_id)
        # Mescla com o snapshot já existente (nunca apaga RPE/intervalos).
        _atual = cn.execute(
            "SELECT icu_intervals_json, rpe_intervalos_json FROM activity_snapshot "
            "WHERE activity_id=?", (aid,)).fetchone()
        _ivs_atuais = _json.loads(_atual[0]) if (_atual and _atual[0]) else []
        _rpe_atuais = _json.loads(_atual[1]) if (_atual and _atual[1]) else {}
        # Lista de intervalos vazia não apaga a lista já gravada.
        _ivs_novos = corpo.get('icu_intervals') or []
        _ivs_final = _ivs_novos if _ivs_novos else _ivs_atuais
        # RPE: mescla por intervalo. Campo vazio (None) não apaga o valor antigo.
        _rpe_novos = {k: v for k, v in (corpo.get('rpe_intervalos') or {}).items()
                      if v is not None}
        _rpe_final = {**_rpe_atuais, **_rpe_novos}

        cn.execute(
            """INSERT INTO activity_snapshot
               (activity_id, nome, data, modalidade, elapsed_time,
                avg_watts, avg_hr, rpe_sessao,
                z1_sec, z2_sec, z3_sec,
                icu_intervals_json, rpe_intervalos_json, gravado_em)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(activity_id) DO UPDATE SET
                 nome         = COALESCE(excluded.nome, nome),
                 data         = COALESCE(excluded.data, data),
                 modalidade   = COALESCE(excluded.modalidade, modalidade),
                 elapsed_time = COALESCE(excluded.elapsed_time, elapsed_time),
                 avg_watts    = COALESCE(excluded.avg_watts, avg_watts),
                 avg_hr       = COALESCE(excluded.avg_hr, avg_hr),
                 rpe_sessao   = COALESCE(excluded.rpe_sessao, rpe_sessao),
                 z1_sec       = COALESCE(excluded.z1_sec, z1_sec),
                 z2_sec       = COALESCE(excluded.z2_sec, z2_sec),
                 z3_sec       = COALESCE(excluded.z3_sec, z3_sec),
                 icu_intervals_json  = excluded.icu_intervals_json,
                 rpe_intervalos_json = excluded.rpe_intervalos_json,
                 gravado_em   = excluded.gravado_em""",
            (aid,
             corpo.get('nome') or None, corpo.get('data') or None,
             corpo.get('modalidade') or None,
             corpo.get('elapsed_time'), corpo.get('avg_watts'),
             corpo.get('avg_hr'), corpo.get('rpe_sessao'),
             corpo.get('z1_sec'), corpo.get('z2_sec'), corpo.get('z3_sec'),
             _json.dumps(_ivs_final, ensure_ascii=False),
             _json.dumps(_rpe_final, ensure_ascii=False),
             agora))
        cn.commit()
        ok_up, det_up = ddp.upload()
        return jsonify({
            'status': 'ok' if ok_up else 'gravado_sem_upload',
            'activity_id': str(activity_id),
            'upload_ok': ok_up,
            'upload_detalhe': None if ok_up else det_up,
        })
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e),
                        'trace': traceback.format_exc()}), 500



@app.route('/api/admin/vst-debug')
def api_admin_vst_debug():
    """Debug do conteúdo de vst_conjuntos — para diagnosticar o contexto de training."""
    import drive_db_perfil as _ddp, json as _json
    try:
        cn = _ddp.get_conn()
        rows = cn.execute(
            "SELECT vst_activity_id, moxy_activity_id, analisado_em, "
            "bp1_status, bp2_status, resultado_json "
            "FROM vst_conjuntos ORDER BY analisado_em DESC"
        ).fetchall()
        resultado = []
        for r in rows:
            rj = None
            sistema = None
            tem_rede = False
            if r[5]:
                try:
                    rj = _json.loads(r[5])
                    rc = rj.get('rede_causal') or {}
                    lim = rc.get('limitador') or {}
                    sistema = lim.get('sistema') or rc.get('sistema')
                    tem_rede = bool(rc)
                except Exception:
                    pass
            resultado.append({
                'vst_id': r[0], 'moxy_id': r[1], 'analisado_em': r[2],
                'bp1_status': r[3], 'bp2_status': r[4],
                'tem_resultado_json': bool(r[5]),
                'tem_rede_causal': tem_rede,
                'sistema_extraido': sistema,
                'chaves_resultado_json': list(rj.keys()) if rj else [],
            })
        cn.close()
        return jsonify({'status': 'ok', 'n': len(resultado), 'conjuntos': resultado})
    except Exception as e:
        return jsonify({'status': 'erro', 'mensagem': str(e)}), 500


import api_moxy
api_moxy.registar(app)

import api_recovery
api_recovery.registar(app)


# ── Modelo Impulse-Response (IR) experimental ─────────────────────────────────
@app.route('/api/modelo/ir')
def api_modelo_ir():
    """Ultimo ajuste do IR por modalidade (MMP3, 180 s; e historico com ?historico=1). So leitura.

    ?tipo=Bike ?historico=1. ?duracao=60|300|1200 consulta so o historico dos ajustes antigos (descontinuados).
    """
    import modelo_ir_servico as mis
    filtros, erro = _filtros_registo(com_pendente=False, duracoes_extra=(180,))
    if erro:
        return erro
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    try:
        res = mis.vista(filtros['tipo'], filtros['duracao'],
                        historico=request.args.get('historico') in ('1', 'true'))
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    return jsonify({'status': 'OK', **res})


@app.route('/api/modelo/ir/recalibrar', methods=['POST'])
def api_modelo_ir_recalibrar():
    """Recalibra o IR so onde as entradas mudaram (idempotente). Corpo JSON opcional:
    {"forcar": true, "tipo": "Bike", "duracao_s": 300}. Nao chama a API externa nem escreve
    fora de modelo_ir_ajustes (so INSERT)."""
    import modelo_ir_servico as mis
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    corpo = request.get_json(silent=True) or {}
    try:
        res = mis.recalibrar(origem='manual', forcar=bool(corpo.get('forcar')),
                             tipo=corpo.get('tipo') or None, duracao=corpo.get('duracao_s'))
        mis.registar_sombra(res, 'manual')   # modo sombra: so regista, nunca promove
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    return jsonify({'status': 'OK' if res.get('ok') else 'erro', **res}), (200 if res.get('ok') else 409)


@app.route('/api/modelo/ir/influencia')
def api_modelo_ir_influencia():
    """Curvas de influencia do ULTIMO ajuste IR de uma modalidade (MMP3, 180 s; so leitura; nao
    recalibra). ?tipo=Bike (obrigatorio; duracao opcional, por omissao 180) &atividade=<id> &ate=YYYY-MM-DD"""
    import modelo_ir_servico as mis
    filtros, erro = _filtros_registo(com_pendente=False, duracoes_extra=(180,))
    if erro:
        return erro
    if not filtros['tipo']:
        return _erro_registo(400, 'tipo obrigatorio', 'tipo')
    if filtros['duracao'] is None:
        filtros['duracao'] = mis.DURACAO_IR
    ate = request.args.get('ate') or None
    if ate is not None:
        try:
            import datetime as _dt
            _dt.date.fromisoformat(ate)
        except ValueError:
            return _erro_registo(400, 'ate invalido (use YYYY-MM-DD)', 'ate')
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    try:
        res = mis.curva_influencia(filtros['tipo'], filtros['duracao'],
                                   atividade_id=request.args.get('atividade') or None, ate=ate)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    return jsonify({'status': 'OK', **res}), (404 if res.get('erro') == 'atividade_nao_encontrada' else 200)


@app.route('/api/modelo/ir/conjunto')
def api_modelo_ir_conjunto():
    """Curvas de influencia IR das quatro modalidades (um ajuste por modalidade, sobre o MMP3 de 180 s), num
    eixo diario comum e em % do P0 (global = MMP3 do ultimo YES) do proprio ajuste, com o contexto MMP3 e o estado do ajuste.
    SO LEITURA: usa o ULTIMO ajuste guardado de cada modalidade; nao recalibra nem grava. &ate=YYYY-MM-DD.
    Nao aceita ?tipo. ?duracao so e aceite se for 180 (as duracoes antigas foram descontinuadas)."""
    import modelo_ir_servico as mis
    filtros, erro = _filtros_registo(com_pendente=False, duracoes_extra=(180,))
    if erro:
        return erro
    if filtros['tipo']:
        return _erro_registo(400, 'o conjunto inclui todas as modalidades: nao aceita tipo', 'tipo')
    if filtros['duracao'] not in (None, mis.DURACAO_IR):
        return _erro_registo(400, f'duracao descontinuada: o IR so tem ajuste sobre o MMP3 ({mis.DURACAO_IR} s)',
                             'duracao')
    ate = request.args.get('ate') or None
    if ate is not None:
        try:
            import datetime as _dt
            _dt.date.fromisoformat(ate)
        except ValueError:
            return _erro_registo(400, 'ate invalido (use YYYY-MM-DD)', 'ate')
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    try:
        import observacoes_auto as _oa
        marcos, _fonte = _oa.obter_marcos()                       # calendario de seasons (cache); falhar -> ano civil
        res = mis.curvas_conjuntas(mis.DURACAO_IR, ate=ate, marcos=marcos, revisoes=db.revisoes_testes_modelo())
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    return jsonify({'status': 'OK', **res})


@app.route('/api/modelo/ir/global')
def api_modelo_ir_global():
    """Modelo IR GLOBAL de referencia para UMA duracao (analise separada; so leitura; nao persistida;
    nao altera os ajustes por modalidade). ?duracao=300 (obrigatorio). Nao aceita ?tipo.
    ?rapido=1 salta o bootstrap da homogeneidade (so F indicativo, anti-conservador)."""
    import modelo_ir_servico as mis
    filtros, erro = _filtros_registo(com_pendente=False)
    if erro:
        return erro
    if filtros['tipo']:
        return _erro_registo(400, 'o modelo global junta as modalidades: nao aceita tipo', 'tipo')
    if filtros['duracao'] is None:
        return _erro_registo(400, 'duracao obrigatoria (um grupo = uma duracao)', 'duracao')
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    try:
        res = mis.analise_global(filtros['duracao'],
                                 config={'bootstrap_B': 0} if request.args.get('rapido') in ('1', 'true') else None)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    return jsonify({'status': 'OK', **res})


@app.route('/api/modelo/ir/principal')
def api_modelo_ir_principal():
    """Vista principal do IR: Overall e modalidades a 300 s numa unidade comum (z). EXPLORATORIA, NAO VALIDADA.
    SO LEITURA: nao persiste, nao recalibra e nao altera ajustes. Carga = icu_training_load; curvas de potencia."""
    import modelo_ir_servico as mis
    import modelo_ir_principal as mip
    import config as _cfg
    if not db.ENABLED:
        return jsonify({'status': 'ERRO', 'mensagem': 'sem base de dados', 'persistido': False}), 503
    try:
        atividades = db.load_activities() or []
        curvas = db.load_power_curves() or []
        cargas, _info = mis.carga_por_modalidade(atividades)
        res = mip.calcular(cargas, curvas, cores=_cfg.CORES_MOD)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'status': 'ERRO', 'mensagem': f'{type(e).__name__}: {e}', 'persistido': False}), 500
    return jsonify(res)


@app.route('/api/modelo/ir/exploratorio')
def api_modelo_ir_exploratorio():
    """Modo IR EXPLORATORIO historico (nao validado): por modalidade e duracao (60/300/1200 s), P0 livre por
    unidade, sobre o historico do detetor. SO LEITURA: nao persiste, nao substitui ajustes e nao usa o P0 do IR
    de 180 s. ?duracao=60|300|1200 (opcional; sem ele devolve as tres). Erros devolvem status ERRO com o motivo."""
    import modelo_ir_servico as mis
    import modelo_ir_exploratorio as mex
    duracoes = None
    if request.args.get('duracao') not in (None, ''):
        try:
            d = int(request.args.get('duracao'))
        except (TypeError, ValueError):
            return jsonify({'status': 'ERRO', 'mensagem': 'duracao invalida'}), 400
        if d not in mex.DURACOES_HISTORICAS:
            return jsonify({'status': 'ERRO', 'mensagem': 'duracao fora das historicas '
                            + ', '.join(str(x) for x in mex.DURACOES_HISTORICAS)}), 400
        duracoes = (d,)
    try:
        res = mis.analise_exploratoria(duracoes)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'status': 'ERRO', 'mensagem': f'{type(e).__name__}: {e}', 'persistido': False}), 500
    return jsonify(res)


@app.route('/api/modelo/ir/validacao')
def api_modelo_ir_validacao():
    """LEGADO: walk-forward do IR contra M0/M1/M2 sobre as observacoes de 60/300/1200 s (so leitura; recalibra
    por alvo, por isso e lento). Nao valida o IR baseado em MMP3 (180 s).

    ?tipo=Bike (obrigatorio) ?duracao=300 ?modo=retrospectivo|conhecido_na_epoca|ambos
    """
    import modelo_estimador as me
    import modelo_ir_servico as mis
    import modelo_validacao as mv
    filtros, erro = _filtros_registo(com_pendente=False)
    if erro:
        return erro
    if not filtros['tipo']:
        return _erro_registo(400, 'tipo obrigatorio (a avaliacao reajusta o modelo por alvo)', 'tipo')
    modo = request.args.get('modo') or 'ambos'
    if modo != 'ambos' and modo not in mv.MODOS:
        return _erro_registo(400, 'modo invalido (use retrospectivo, conhecido_na_epoca ou ambos)', 'modo')
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    import modelo_ir_temporal as mtemp
    import modelo_ir_curvas as mcurv
    import modelo_ir_contrato as mct
    modos_sel = mv.MODOS if modo == 'ambos' else (modo,)
    leitor, estado_t = mtemp.leitor_producao()
    hist_curvas, estado_c = mcurv.leitor_producao()
    contagem_t = contagem_c = None
    try:
        contagem_t = leitor.contar() if leitor is not None else None
        contagem_c = hist_curvas.contar() if hist_curvas is not None else None
    except Exception:  # noqa: BLE001 - leitura falhou: o historico nao e provado, nunca se avalia
        leitor, estado_t, hist_curvas, estado_c = None, 'erro', None, 'erro'
    # Contrato (Etapa 14): a avaliacao temporal so corre com os DOIS historicos disponiveis e com registos.
    motivo = mct.motivo_bloqueio(estado_t, contagem_t, estado_c, contagem_c)
    itens_por_modo, motivos_bloqueio, base = {}, {}, None
    try:
        hist, rev = db.observacoes_auto_historico(), db.revisoes_testes_modelo()
        atv, cur = db.load_activities(), db.load_power_curves() or []
        # retrospectivo: y e estado ATUAIS (NAO e validacao temporal). conhecido_na_epoca: so com os historicos.
        if 'retrospectivo' in modos_sel:
            r = mis.validar_preditivo(hist, rev, atv, cur, modos=('retrospectivo',),
                                      tipo=filtros['tipo'], duracao=filtros['duracao'])
            itens_por_modo['retrospectivo'] = r['itens']
            base = r
        if 'conhecido_na_epoca' in modos_sel:
            if motivo:
                motivos_bloqueio['conhecido_na_epoca'] = motivo
                itens_por_modo['conhecido_na_epoca'] = []
            else:
                r = mis.validar_preditivo(hist, rev, atv, cur, modos=('conhecido_na_epoca',),
                                          tipo=filtros['tipo'], duracao=filtros['duracao'], temporal=leitor,
                                          historico_curvas=hist_curvas)
                itens_por_modo['conhecido_na_epoca'] = r['itens']
                base = base or r
    except me.HistoricoAmbiguo as e:
        return _erro_registo(409, 'historico de testes ambiguo: ' + str(e))
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    partes = []
    for m in modos_sel:
        for it in itens_por_modo.get(m, []):
            it['natureza'] = mis.natureza_avaliacao(it, temporal_usado=(m == 'conhecido_na_epoca' and not motivo))
            partes.append(it)
    contrato = mct.montar(modos_sel, itens_por_modo, motivos_bloqueio, estado_t, contagem_t, estado_c, contagem_c)
    corpo = {k: v for k, v in (base or {}).items() if k not in ('itens', 'modos_omitidos', 'historico_temporal')}
    temporal_ativo = 'conhecido_na_epoca' in modos_sel and motivo is None
    if temporal_ativo:
        legado_ht = 'registo_prospetivo'
    elif 'conhecido_na_epoca' in modos_sel:
        legado_ht = 'bloqueado_sem_historico'
    else:
        legado_ht = 'reconstrucao_por_deteccao'
    if 'conhecido_na_epoca' not in modos_sel:
        nat_epoca = 'nao_solicitado'
    elif temporal_ativo:
        nat_epoca = 'temporal_com_historico'
    else:
        nat_epoca = 'bloqueada_por_historico_insuficiente (' + motivo + ')'
    return jsonify({'status': 'OK', **corpo, 'itens': partes,
                    'historico_temporal': legado_ht,
                    'historico_temporal_estado': contrato['historico_temporal_estado'],
                    'historico_temporal_estado_legado': estado_t,
                    'historico_curvas_estado': contrato['historico_curvas_estado'],
                    'natureza_avaliacao': contrato['natureza_avaliacao'],
                    'resultado_por_modo': contrato['resultado_por_modo'],
                    'definicoes_estado': contrato['definicoes_estado'],
                    'limitacoes': contrato['limitacoes'],
                    'natureza_por_modo': {
                        'retrospectivo': 'retrospectiva_valores_atuais (nao e validacao historica)',
                        'conhecido_na_epoca': nat_epoca},
                    'legado': True,
                    'aviso_legado': 'LEGADO (60/300/1200 s): nao valida o IR baseado em MMP3 (180 s) nem o alimenta'})


@app.route('/api/modelo/ir/sombra')
def api_modelo_ir_sombra():
    """Etapa 15: vista do painel IR sombra para UMA selecao (tipo, duracao, modo). SO LEITURA.

    Reutiliza a leitura de /api/modelo/ir/validacao (esse contrato NAO muda) e devolve a vista ja montada por
    modelo_ir_painel. Nao escreve, nao recalibra, nao promove. Sem cache: cada pedido le o estado atual.
    Nao substitui /api/modelo/validacao (legado) nem /api/modelo/ir/conjunto (operacional).
    """
    import modelo_ir_painel as mip
    try:
        duracao = int(request.args.get('duracao', ''))
    except ValueError:
        duracao = None
    tipo, modo = request.args.get('tipo'), request.args.get('modo')
    if tipo not in mip.MODALIDADES:
        return _erro_registo(400, f'tipo invalido (use {", ".join(mip.MODALIDADES)})', 'tipo')
    if duracao not in mip.DURACOES_VISIVEIS:
        return _erro_registo(400, 'duracao invalida (use 60, 300 ou 1200)', 'duracao')
    if modo not in mip.MODOS:
        return _erro_registo(400, 'modo invalido (use retrospectivo ou conhecido_na_epoca)', 'modo')
    resp = api_modelo_ir_validacao()
    corpo, codigo = (resp if isinstance(resp, tuple) else (resp, 200))
    if codigo != 200:   # erro real do endpoint (400/409/500/503): propaga o codigo, nunca finge 'OK'
        return corpo, codigo
    payload = corpo.get_json(silent=True) or {}
    return jsonify({'status': 'OK', 'vista': mip.montar(payload, tipo, duracao, modo),
                    'fonte': '/api/modelo/ir/validacao'})


@app.route('/api/modelo/ir/sombra/prospetiva')
def api_modelo_ir_sombra_prospetiva():
    """Etapa 17: estado do REGISTO PROSPETIVO da sombra (so leitura). Nunca escreve e nunca reconstroi previsoes
    passadas: mostra apenas o que foi registado no instante real do calculo. Sem migracao: estado migracao_pendente.
    Nao substitui /api/modelo/ir/sombra (validacao retrospetiva/temporal existente)."""
    import modelo_ir_produtor_previsoes as mpp
    import modelo_testes as mt
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    try:
        import modelo_ir_previsoes as mpv
        loja = mpv.loja_da_base()
        historico = db.observacoes_auto_historico()
        agora = mt.agora_utc()
        registo = mpp.estado_registo(loja, historico, agora)
        recentes = mpp.listar(loja) if registo['estado'] != 'migracao_pendente' else []
    except Exception as e:  # noqa: BLE001
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    return jsonify({'status': 'OK', 'registo': registo, 'recentes': recentes, 'retroativa': False})


@app.route('/api/carga/distribuicao')
def api_carga_distribuicao():
    """Distribuicao OBSERVADA da carga entre Bike/Row/Run/Ski numa janela movel, por Training Load ou TRIMP
    (metodo=) e a comparacao entre os dois. So leitura da BD local:
    sem API externa, sem escritas. Musculacao e restantes tipos ficam fora antes de qualquer soma."""
    import distribuicao_carga as dcg
    try:
        janela = int(request.args.get('janela', dcg.JANELA_PADRAO))
        dias = int(request.args.get('dias', dcg.HORIZONTE_PADRAO))
    except ValueError:
        return _erro_registo(400, 'janela e dias devem ser inteiros')
    metodo = request.args.get('metodo', dcg.METODO_PADRAO)
    if metodo not in dcg.METODOS:
        return _erro_registo(400, f'metodo invalido (use {", ".join(dcg.METODOS)})', 'metodo')
    if janela not in dcg.JANELAS:
        return _erro_registo(400, f'janela invalida (use {", ".join(map(str, dcg.JANELAS))})', 'janela')
    if not (1 <= dias <= dcg.HORIZONTE_MAX):
        return _erro_registo(400, f'dias fora de 1..{dcg.HORIZONTE_MAX}', 'dias')
    ate = request.args.get('ate') or None
    if ate is not None:
        try:
            datetime.strptime(ate, '%Y-%m-%d')
        except ValueError:
            return _erro_registo(400, 'ate deve ser AAAA-MM-DD', 'ate')
    if not db.ENABLED:
        return _erro_registo(503, 'sem base de dados')
    try:
        res = dcg.distribuicao(db.load_activities() or [], janela=janela, ate=ate, dias=dias, metodo=metodo)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return _erro_registo(500, f'{type(e).__name__}: {e}')
    return jsonify({'status': 'OK', **res})


if __name__ == '__main__':
    port = int(os.getenv('PORT', 8080))
    print(f"Starting server on port {port}")
    app.run(host='0.0.0.0', port=port, debug=False)
