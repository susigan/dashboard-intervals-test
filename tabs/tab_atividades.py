"""Tab Atividades — lista completa, ordenavel e filtravel."""

from flask import Response, jsonify, request
from api_client import fetch_activities, cache_info, norm_tipo, num, kj_da_atividade
import re
import export
import db as _db
import carga_zonas
import zonas_potencia

_DATA_NOME = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def _intervalo_nome(de, ate):
    """Parte do nome do arquivo: so datas validas AAAA-MM-DD entram no nome."""
    if not (de and ate and _DATA_NOME.match(de) and _DATA_NOME.match(ate)):
        return 'sem_data'
    return de if de == ate else f'{de}_a_{ate}'
from config import CORES_MOD, CICLICOS
from tabs.base import page

SLUG = 'atividades'
ROUTE = '/atividades'


def api_data():
    acts = fetch_activities()
    if not acts:
        return jsonify({'error': 'Fetch failed'}), 500

    out = []
    for a in acts:
        secs = num(a.get('elapsed_time')) or num(a.get('moving_time'))
        dist = num(a.get('icu_distance')) or num(a.get('distance'))
        raw = a.get('type')
        out.append({
            'id': a.get('id'), 'date': (a.get('start_date_local') or '')[:10],
            'name': a.get('name') or 'Sem nome',
            'type': norm_tipo(raw), 'type_raw': raw,
            'duration_min': round(secs / 60.0, 1),
            'distance_km': round(dist / 1000.0, 1),
            'kj': round(kj_da_atividade(a), 0),
            'training_load': num(a.get('icu_training_load')),
            'avg_watts': num(a.get('icu_weighted_avg_watts')) or num(a.get('icu_average_watts')),
            'eftp_atividade': num(a.get('icu_pm_ftp')) or None,
            'ftp_configurado': num(a.get('icu_ftp')) or None,
            'rpe': a.get('icu_rpe'), 'xss': round(num(a.get('SS')), 0),
            'avg_hr': num(a.get('average_heartrate')), 'max_hr': num(a.get('max_heartrate')),
            'source': a.get('source'),
            # segundos por zona (campos Z1sec/Z2sec/Z3sec da Intervals.icu), para o calendario
            'z1_sec': num(a.get('Z1sec')), 'z2_sec': num(a.get('Z2sec')), 'z3_sec': num(a.get('Z3sec')),
            # tags vem null quando nao ha nenhuma, e lista de strings quando ha
            'tags': [t for t in (a.get('tags') or []) if t],
        })

    # Carga Z por semana e fase do mês: sempre com todas as atividades, antes de type/limit
    # 2026 em diante: zonas por potência com as faixas datadas (gravadas)
    faltam = zonas_potencia.aplicar(out)
    cz = carga_zonas.calcular(out, ciclicos=CICLICOS)

    limit = request.args.get('limit', type=int)
    atype = request.args.get('type', type=str)
    if atype:
        out = [r for r in out if r['type'] == atype]
    if limit:
        out = out[:limit]
    todas_tags = sorted({t for r in out for t in r['tags']})
    return jsonify({'status': 'OK', 'total': len(out), 'cores': CORES_MOD, 'ciclicos': CICLICOS,
                    'tags': todas_tags, 'activities': out,
                    'semanas': cz['semanas'], 'meses': cz['meses'], 'zonas_faltam': faltam})


LIMITE_IDS_CSV = 20000


def api_export_csv():
    """CSV das atividades pedidas pela aba: POST {"ids": [...]}.

    Os IDs chegam ja filtrados pela propria tabela (funcao filtrados() da pagina),
    por isso a exportacao usa exatamente os mesmos criterios, sem segunda copia.
    """
    corpo = request.get_json(silent=True)
    ids = corpo.get('ids') if isinstance(corpo, dict) else None
    if not isinstance(ids, list) or len(ids) > LIMITE_IDS_CSV or \
            not all(isinstance(i, (str, int)) and not isinstance(i, bool) for i in ids):
        return jsonify({'erro': 'pedido invalido: esperado {"ids": [...]}'}), 400
    if not ids:
        return jsonify({'status': 'vazio',
                        'mensagem': 'Nenhuma atividade corresponde aos filtros.'}), 404
    acts = fetch_activities()
    if not acts:
        return jsonify({'erro': 'sem atividades disponiveis'}), 503
    conteudo, info = export.atividades_csv(acts, ids)
    if info['n'] == 0:
        return jsonify({'status': 'vazio',
                        'mensagem': 'Nenhuma atividade corresponde aos filtros.'}), 404
    nome = f"atividades_{_intervalo_nome(info['de'], info['ate'])}.csv"
    cab = {'Content-Disposition': f'attachment; filename="{nome}"',
           'X-Linhas': str(info['n']),
           'X-Ids-Ausentes': str(len(info['ids_ausentes']))}
    return Response(conteudo, mimetype='text/csv; charset=utf-8', headers=cab)


def api_export_pacote():
    """ZIP completo: atividades (CSV e JSONL), streams e manifesto.

    POST {"ids": [...], "filtros": {...}}. Streams vem so do banco local; ver export.pacote_zip.
    """
    corpo = request.get_json(silent=True)
    ids = corpo.get('ids') if isinstance(corpo, dict) else None
    if not isinstance(ids, list) or len(ids) > LIMITE_IDS_CSV or \
            not all(isinstance(i, (str, int)) and not isinstance(i, bool) for i in ids):
        return jsonify({'erro': 'pedido invalido: esperado {"ids": [...]}'}), 400
    if not ids:
        return jsonify({'status': 'vazio',
                        'mensagem': 'Nenhuma atividade corresponde aos filtros.'}), 404
    bruto = corpo.get('filtros') if isinstance(corpo.get('filtros'), dict) else {}
    filtros = {k: str(bruto.get(k, ''))[:200] for k in export.FILTROS_PERMITIDOS}
    acts = fetch_activities()
    if not acts:
        return jsonify({'erro': 'sem atividades disponiveis'}), 503
    try:
        conteudo, res = export.pacote_zip(
            acts, ids, _db.get_streams, filtros=filtros,
            fonte_atividades=cache_info().get('fonte'), banco_ativo=_db.ENABLED)
    except export.LimitePacote as e:
        return jsonify({'status': 'limite',
                        'mensagem': (f'Pacote limitado a {export.LIMITE_ATIVIDADES_PACOTE} '
                                     f'atividades por arquivo ({e.n} selecionadas). '
                                     'Restrinja os filtros, por exemplo por datas.')}), 413
    except ValueError:
        return jsonify({'status': 'vazio',
                        'mensagem': 'Nenhuma atividade corresponde aos filtros.'}), 404
    intervalo = _intervalo_nome(res['de'], res['ate'])
    cab = {'Content-Disposition': f'attachment; filename="pacote_atividades_{intervalo}.zip"',
           'X-Atividades': str(res['n']),
           'X-Streams-Amostras': str(res['streams_amostras']),
           'X-Sem-Streams': str(res['sem_streams']),
           'X-Erros-Leitura': str(res['erros']),
           'X-Ids-Ausentes': str(len(res['ids_ausentes']))}
    return Response(conteudo, mimetype='application/zip', headers=cab)


BODY = r"""
<h1>Atividades</h1>
<div class="sub" id="sub">A carregar...</div>
<style>
.controls button:not(.vista button),.mais{background:#1c2331;border:1px solid #30363d;color:#c9d1d9;border-radius:6px;padding:0 12px;min-height:32px;font:inherit;font-size:12px;cursor:pointer}
.controls button:not(.vista button):hover,.mais:hover{border-color:#484f58;color:#e6e6e6}
.controls button:disabled{opacity:.5;cursor:default}
:is(.controls button,.mais,#search,select,input):focus-visible{outline:2px solid #58A6FF;outline-offset:2px}
.vista{display:inline-flex;border:1px solid #30363d;border-radius:6px;overflow:hidden}
.vista button{border:0;border-radius:0;background:transparent;color:#c9d1d9;padding:0 12px;min-height:32px;cursor:pointer;font:inherit;font-size:12px}
.vista button[aria-pressed=true]{background:#22304a;color:#e6e6e6}
.escala{display:flex;align-items:center;gap:6px 8px;flex-wrap:wrap;font-size:12px;color:#8b949e;margin:0 0 12px}
.escala .sw{display:inline-flex;align-items:center;justify-content:center;width:22px;height:18px;border-radius:4px;color:#e6e6e6;font-weight:600;font-variant-numeric:tabular-nums}
.rolo{overflow-x:auto;padding-bottom:4px}
.rolo>*{min-width:1120px}
.cal-cab{margin:0 0 2px}
.cal-cab,.cal-dias{display:grid;grid-template-columns:repeat(7,minmax(0,1fr)) minmax(0,.9fr);gap:6px}
.cal-cab{padding:6px 0;font-size:11px;color:#8b949e;text-transform:uppercase;letter-spacing:.5px}
.cal-cab div{padding:0 4px}
.semana{margin:0 0 16px}
.sem-top{padding:10px 12px 8px;background:#161b22;border:1px solid #21262d;border-bottom:0;border-radius:8px 8px 0 0}
.blocos{display:flex;gap:10px 28px;flex-wrap:wrap;align-items:flex-start}
.sem-t{margin:0;padding:0;border:0;font-weight:600;color:#c9d1d9;font-size:14px;min-width:110px;display:flex;flex-direction:column}
.sem-t small{color:#8b949e;font-weight:400;font-size:12px}
.bl{display:flex;flex-direction:column;gap:4px;min-width:0}
.bl h3{margin:0;font-size:11px;font-weight:500;color:#8b949e;text-transform:uppercase;letter-spacing:.5px}
.horas{display:flex;gap:18px;font-variant-numeric:tabular-nums}
.horas div{display:flex;flex-direction:column}
.horas b{font-size:17px;font-weight:700;color:#e6e6e6;line-height:1.15}
.horas span{font-size:11.5px;color:#8b949e}
.zonas{display:grid;grid-template-columns:auto minmax(140px,220px) auto auto;gap:3px 8px;align-items:center;font-size:12px;font-variant-numeric:tabular-nums}
.zonas .zn{font-weight:600}
.zonas .bar{height:10px;border-radius:5px;background:#21262d;overflow:hidden}
.zonas .bar i{display:block;height:100%;border-radius:5px}
.zonas .pc{text-align:right;color:#e6e6e6;font-weight:600;min-width:46px}
.zonas .hz{color:#8b949e;text-align:right;min-width:48px}
.mods{display:grid;grid-template-columns:repeat(2,auto);gap:2px 14px;font-size:12px;color:#c9d1d9;font-variant-numeric:tabular-nums}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:1px}
.sec{display:flex;gap:16px;flex-wrap:wrap;padding-top:6px;margin-top:8px;border-top:1px solid #21262d;font-variant-numeric:tabular-nums}
.sec span{color:#8b949e;font-size:11.5px;margin-right:4px}
.sec b{font-weight:600;color:#e6e6e6}
.rolo{border:1px solid #21262d;border-radius:0 0 8px 8px;background:#0d1117}
.cal-dias{padding:6px}
@media (max-width:900px){.cal-cab{display:none}.zonas{grid-template-columns:auto minmax(90px,1fr) auto auto}.bl-mod{margin-left:0!important}}
.dia{display:flex;flex-direction:column;gap:5px;min-width:0}
.dia .n{font-size:11.5px;color:#8b949e;padding:2px 2px 0}
.dia.hoje .n{color:#58A6FF;font-weight:600}
.dia.hoje{outline:1px solid #1f6feb;outline-offset:2px;border-radius:6px}
.lista{display:flex;flex-direction:column;gap:6px}
.vazio,.extra{aspect-ratio:1/0.82;border-radius:8px}
.vazio{border:1px solid #161b22}
.extra{border:1px dashed #30363d;margin-top:22px}
.act{position:relative;display:flex;flex-direction:column;text-decoration:none;color:#e6e6e6;border-radius:8px;overflow:hidden;border:1px solid rgba(255,255,255,.08);aspect-ratio:1/0.82;min-width:0;text-align:center}
.act:hover{border-color:rgba(255,255,255,.35);text-decoration:none}
.act .top{display:flex;align-items:center;justify-content:space-between;gap:4px;padding:5px 8px;background:rgba(0,0,0,.28);font-size:12.5px;font-weight:600;font-variant-numeric:tabular-nums}
.act .tp{display:flex;align-items:center;min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.act .corpo{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;padding:4px 6px}
.act .dur{font-size:17px;font-weight:700;font-variant-numeric:tabular-nums;line-height:1.1}
.act .met{font-size:12px;font-variant-numeric:tabular-nums}
.act .rpe{font-size:12px;font-weight:700;padding:1px 8px;border-radius:10px;background:rgba(0,0,0,.35);font-variant-numeric:tabular-nums;margin-top:3px}
.act .tags{display:flex;gap:3px;flex-wrap:wrap;justify-content:center;padding:0 6px 6px}
.act .tag{font-size:11.5px;padding:0 6px;border-radius:9px;background:rgba(0,0,0,.35);border:1px solid rgba(255,255,255,.2)}
.act.semrpe{background:#1c2128;border:1px dashed #484f58}
.mais{display:block;margin:4px auto 0}
.mais[hidden]{display:none}
.fase{position:sticky;top:0;z-index:5;background:#0e1117;border-bottom:1px solid #21262d;margin:0 0 10px;padding:8px 0;font-size:13px;color:#c9d1d9;display:flex;flex-wrap:wrap;align-items:center;gap:2px 8px;line-height:1.4;font-variant-numeric:tabular-nums}
.fase .m{font-weight:600;color:#e6e6e6}
.fase .f{font-weight:700}
.fase .s{color:#8b949e}
.fase .q{width:24px;height:24px;border-radius:50%;border:1px solid #30363d;background:#161b22;color:#c9d1d9;font:inherit;font-size:12px;cursor:pointer;padding:0}
.fase .q:focus-visible{outline:2px solid #58A6FF;outline-offset:2px}
.fase .pq{flex-basis:100%;color:#8b949e;font-size:12.5px}
.cz{display:flex;align-items:baseline;gap:10px;font-variant-numeric:tabular-nums}
.cz .cl{font-size:17px;font-weight:700;line-height:1.15}
.cz .v{font-size:14px;font-weight:600;color:#e6e6e6}
.cz .pm{font-size:12px;color:#8b949e}
.cz-d{font-size:12px;color:#c9d1d9;font-variant-numeric:tabular-nums}
.cz-d span,.cz-c{color:#8b949e;font-size:12px}
.mesbloco{display:flex;gap:8px;align-items:stretch}
.mes-lado{flex:none;width:28px;border-radius:8px;background:color-mix(in srgb,var(--c) 22%,#161b22);border:1px solid #21262d;margin:0 0 16px}
.mes-lado span{position:sticky;top:76px;display:block;writing-mode:vertical-rl;transform:rotate(180deg);padding:12px 0;font-size:12.5px;color:#e6e6e6;white-space:nowrap;margin:0 auto}
.mes-lado b{font-weight:700}
.mes-semanas{flex:1;min-width:0}
.meses{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,360px),1fr));gap:12px}
.mc{background:#161b22;border:1px solid #21262d;border-radius:8px;padding:12px 14px;display:flex;flex-direction:column;gap:10px;font-variant-numeric:tabular-nums}
.mc h2{margin:0;border:0;padding:0;font-size:16px;color:#e6e6e6;display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline}
.mc h2 .f{font-size:16px;font-weight:700}
.mc .s{color:#8b949e;font-size:12px}
.mc .k{display:flex;flex-wrap:wrap;gap:6px 16px}
.mc .k div{display:flex;flex-direction:column}
.mc .k b{font-size:16px;font-weight:700;color:#e6e6e6}
.mc .k span{font-size:11.5px;color:#8b949e}
.mc table{font-size:12.5px;width:100%}
.mc th{position:static;cursor:default;padding:4px 6px;font-size:11px}
.mc td{padding:4px 6px;border-bottom:1px solid #21262d;white-space:nowrap}
.mc td.n,.mc th.n{text-align:right}
.mc .cls{display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:12px}
.mc .cls span{padding:1px 8px;border-radius:10px;background:#0d1117;border:1px solid #30363d}
.subv{margin:0 0 12px}
.ctl{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;font-size:12.5px;color:#8b949e}
.ctl label{display:flex;align-items:center;gap:6px}
.ctl select{min-width:auto;min-height:36px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chips button{min-height:36px;padding:0 12px;border-radius:18px;border:1px dashed #30363d;background:transparent;color:#8b949e;font:inherit;font-size:12.5px;cursor:pointer}
.chips button[aria-pressed=true]{background:#22304a;border:1px solid #58A6FF;color:#e6e6e6}
:is(.chips button,.subv button,.det summary):focus-visible{outline:2px solid #58A6FF;outline-offset:2px}
.nota{font-size:12.5px;color:#8b949e;margin:6px 0 10px;max-width:90ch}
.h3{font-size:13px;font-weight:600;color:#e6e6e6;margin:18px 0 6px}
.leg{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12.5px;color:#c9d1d9;margin:0 0 4px}
.leg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.leg i.esb{background:#8b949e;opacity:.42}
.leg .s{color:#8b949e}
.colw{margin:0 0 6px}
.colsvg{display:block;font-variant-numeric:tabular-nums}
.colsvg .ax{font-size:12px;fill:#8b949e}
.colsvg .xl{font-size:12.5px;fill:#c9d1d9}
.colsvg .fl{font-size:12px;font-weight:600}
.colsvg .hit{cursor:pointer}
.colsvg .hit:hover{fill:rgba(88,166,255,.06)}
.ctip{position:fixed;z-index:50;min-width:190px;max-width:280px;padding:8px 10px;background:#161b22;border:1px solid #30363d;border-radius:8px;box-shadow:0 6px 18px rgba(0,0,0,.45);font-size:12.5px;color:#c9d1d9;pointer-events:none;font-variant-numeric:tabular-nums}
.ctip .th{font-weight:600;color:#e6e6e6;margin-bottom:4px}
.ctip .tl{margin-top:6px}
.ctip .tr{display:flex;align-items:center;gap:6px}
.ctip .tr i{width:8px;height:8px;border-radius:2px;display:inline-block}
.ctip .tr span{margin-left:auto}
.ctip .s{color:#8b949e}
.dl{font-size:12px;font-weight:500;color:#8b949e;white-space:nowrap}
.ctab{font-size:12.5px;min-width:560px}
.ctab.pf{min-width:640px}
.ctab th{position:static;cursor:default}
.ctab td{padding:7px 8px;border-bottom:1px solid #21262d;font-variant-numeric:tabular-nums;vertical-align:top}
.ctab td.n,.ctab th.n{text-align:right}
.ctab tr.tot td{font-weight:600;border-top:1px solid #30363d}
.ctab tr.tot.b td{color:#8b949e;font-weight:500}
.ctab .s{color:#8b949e;font-weight:400;font-size:12px}
.ctab .baixo{color:#D29922}
.zst{display:inline-flex;width:96px;height:10px;border-radius:5px;overflow:hidden;background:#21262d;vertical-align:middle;margin-right:8px}
.zst i{display:block;height:100%}
.zt{font-size:12px;color:#c9d1d9;white-space:nowrap}
.fstrip{display:inline-flex;gap:2px}
.fstrip i{width:10px;height:14px;border-radius:2px;display:block}
.tw{overflow-x:auto}
.det{margin:14px 0 0}
.det summary{cursor:pointer;font-size:13px;color:#c9d1d9;padding:6px 0;min-height:32px}
.controls[data-vista=per] :is(#search,#typeFilter,#tagFilter,label.sel),.controls[data-vista=mes] :is(#search,#typeFilter,#tagFilter,label.sel),.controls[data-vista=ano] :is(#search,#typeFilter,#tagFilter,label.sel){display:none}
.zaviso{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin:8px 0;padding:8px 12px;border:1px solid #30363d;border-radius:8px;background:#161b22;font-size:13px;color:#c9d1d9}
.zaviso[hidden]{display:none}
.zaviso button{min-height:32px;padding:0 12px;border:1px solid #58A6FF;border-radius:6px;background:#22304a;color:#e6e6e6;font:inherit;cursor:pointer}
.zaviso button:focus-visible{outline:2px solid #58A6FF;outline-offset:2px}
.fprop{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;margin:0 0 8px;font-size:13px;color:#c9d1d9}
.fprop select,.per select,.per input[type=date]{min-height:32px;background:#0d1117;color:#e6e6e6;border:1px solid #30363d;border-radius:6px;padding:0 6px;font:inherit;font-size:12.5px;color-scheme:dark}
.fprop .s,.per .s{color:#8b949e;font-size:12px}
.tb{display:inline-block;font-size:11px;padding:0 7px;border-radius:9px;background:#0f2540;color:#58A6FF;border:1px solid #1f4d80}
.lk{background:none;border:0;color:#58A6FF;cursor:pointer;font:inherit;font-size:12.5px;padding:4px}
.per h2{font-size:15px;color:#e6e6e6;margin:14px 0 8px}
.per table{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%}
.per th{text-align:left;color:#8b949e;font-weight:500;font-size:12px;padding:6px 8px;border-bottom:1px solid #30363d}
.per td{padding:5px 8px;border-bottom:1px solid #21262d;font-size:12.5px;vertical-align:middle}
.per .bl{max-width:760px}.per tr.mud td{background:#1d1a10}
.per tr.pm{cursor:pointer}.per tr.pm:hover td{background:#11161d}.per tr.pm td:first-child{font-weight:600;color:#e6e6e6}
.per tr.ps td{background:#0b0f14}.per tr.ps td:first-child{padding-left:26px;color:#8b949e}
.per .ok{color:#3FB950}.per .no{color:#F85149}.per .err{color:#F85149}
.per .acoes{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:10px 0 4px}
.per .bt{min-height:34px;padding:0 14px;border:1px solid #30363d;border-radius:6px;background:#21262d;color:#e6e6e6;font:inherit;font-size:12.5px;cursor:pointer}
.per .bt.pri{background:#238636;border-color:#2ea043}.per .bt:disabled{opacity:.5;cursor:default}
.per .kpi{display:flex;flex-wrap:wrap;gap:24px;margin:4px 0 10px}.per .kpi b{display:block;font-size:18px;color:#e6e6e6}.per .kpi span{color:#8b949e;font-size:12px}
.per .tw{overflow-x:auto}
:is(.lk,.per .bt,.per tr.pm):focus-visible{outline:2px solid #58A6FF;outline-offset:2px}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
:is(.act,.vista button,.mais):focus-visible{outline:2px solid #58A6FF;outline-offset:2px}
</style>
<div class="controls">
  <div class="vista" role="group" aria-label="Vista">
    <button type="button" id="vCal" aria-pressed="true">Calendário</button>
    <button type="button" id="vTab" aria-pressed="false">Tabela</button>
    <button type="button" id="vMes" aria-pressed="false">Meses</button>
    <button type="button" id="vAno" aria-pressed="false">Anos</button>
    <button type="button" id="vPer" aria-pressed="false">Periodização</button>
  </div>
  <input id="search" placeholder="Procurar nome...">
  <select id="typeFilter"><option value="">Todos os tipos</option></select>
  <select id="tagFilter"><option value="">Todas as tags</option></select>
  <label class="sel">De <input id="dtDe" type="date" style="min-width:auto"></label>
  <label class="sel">Até <input id="dtAte" type="date" style="min-width:auto"></label>
  <a href="/api/atividades" target="_blank">JSON</a>
  <button id="btnCsv" type="button">Exportar CSV</button>
  <button id="btnPacote" type="button" title="Streams do banco local: reduzidos a ate 1500 pontos quando aplicavel, sem stream de tempo e sem unidades. Ver manifest.json no ZIP.">Exportar dados completos</button>
  <span class="sub">Streams locais: reduzidos (até 1500 pontos), sem tempo e sem unidades</span>
  <span class="sub" id="msgCsv"></span>
</div>
<div class="zaviso" id="zonasAviso" role="status" hidden></div>
<div class="count" id="count"></div>
<div id="vistaCal">
  <div class="fprop" id="faseProp"></div>
  <div class="fase" id="faseBar" role="status" aria-live="polite"></div>
  <div class="escala" id="escala"></div>
  <div>
    <div class="rolo" style="border:0;background:none"><div class="cal-cab" aria-hidden="true"><div>Seg</div><div>Ter</div><div>Qua</div><div>Qui</div><div>Sex</div><div>Sáb</div><div>Dom</div><div>Extra</div></div></div>
    <div id="semanas"><p class="sub">A carregar...</p></div>
  </div>
  <button type="button" class="mais" id="btnMais" hidden>Mostrar mais 8 semanas</button>
</div>
<div id="vistaMes" hidden></div>
<div id="vistaAno" hidden></div>
<div id="vistaPer" hidden></div>
<div class="wrap" id="vistaTab" hidden><table>
  <thead><tr id="head"></tr></thead>
  <tbody id="body"><tr><td class="loading">A carregar...</td></tr></tbody>
</table></div>
"""

JS = r"""
const COLS=[['date','Data',0],['name','Nome',0],['type','Tipo',0],['type_raw','Tipo API',0],
 ['duration_min','Min',1],['distance_km','km',1],['kj','kJ',1],['training_load','TL',1],
 ['avg_watts','W',1],['eftp_atividade','eFTP ativ.',1],['ftp_configurado','FTP conf.',1],['rpe','RPE',1],['xss','XSS',1],
 ['avg_hr','HR',1],['max_hr','HR max',1],['tags','Tags',0],['source','Fonte',0]];
let data=[],CORES={},CIC=[],sortKey='date',sortAsc=false;
let VISTA='cal',N_SEM=8;

function esc(v){return String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function fmt(v,num){if(v===null||v===undefined||v==='')return '-';
 if(num&&typeof v==='number')return v.toLocaleString('pt-PT');return esc(v);}

function filtrados(){
 const q=document.getElementById('search').value.toLowerCase();
 const t=document.getElementById('typeFilter').value;
 const de=document.getElementById('dtDe').value;
 const ate=document.getElementById('dtAte').value;
 const tag=document.getElementById('tagFilter').value;
 return data.filter(r=>(!q||(r.name||'').toLowerCase().indexOf(q)!==-1)
  &&(!t||r.type===t)&&(!de||r.date>=de)&&(!ate||r.date<=ate)
  &&(!tag||(r.tags||[]).indexOf(tag)!==-1));
}

function render(){
 if(VISTA==='cal')return renderCal();
 if(VISTA==='mes')return renderMes();
 if(VISTA==='ano')return renderAno();
 if(VISTA==='per')return renderPer();
 let rows=filtrados();
 rows.sort(function(a,b){var x=a[sortKey],y=b[sortKey];
  if(Array.isArray(x))x=x.join(',');
  if(Array.isArray(y))y=y.join(',');
  if(typeof x==='number')return sortAsc?x-y:y-x;
  x=String(x||'');y=String(y||'');return sortAsc?x.localeCompare(y):y.localeCompare(x);});
 document.getElementById('count').textContent=rows.length+' de '+data.length+' atividades';
 document.getElementById('body').innerHTML=rows.map(r=>
  '<tr class="clickable" onclick="location.href=\'/activity/'+encodeURIComponent(r.id)+'\'">'+
  COLS.map(function(c){
   let v;
   if(c[0]==='tags'){
    v=(r.tags&&r.tags.length)
      ? r.tags.map(t=>'<span class="pill">'+esc(t)+'</span>').join('') : '-';
   } else {
    v=fmt(r[c[0]],c[2]);
    if(c[0]==='type')v='<span style="color:'+(CORES[r.type]||'#8b949e')+'">'+v+'</span>';
   }
   return '<td class="'+(c[2]?'num':'')+'">'+v+'</td>';}).join('')+'</tr>').join('');
}

// ── Calendário semanal ──
// fundo do card pela RPE: verde (leve) a vermelho (máximo), escuro para texto claro
const RPE_BG={1:'#123a2c',2:'#154630',3:'#1e4d27',4:'#33531f',5:'#4e521a',6:'#5f4a16',7:'#683b14',8:'#702f16',9:'#76241a',10:'#7c1a22'};
const RPE_TXT={1:'muito leve',3:'leve',5:'moderado',7:'duro',9:'máximo'};
const NOMES={Bike:'Bike',Row:'Remo',Run:'Corrida',Ski:'Ski',WeightTraining:'Força',Other:'Outro'};
const ZCOR=['#3FB950','#D29922','#F85149'];
const DSEM=['Seg','Ter','Qua','Qui','Sex','Sáb','Dom'];
const MES=['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'];
function nf(v,d){return Number(v).toLocaleString('pt-PT',{minimumFractionDigits:d,maximumFractionDigits:d});}
function hm(m){m=Math.round(m);return m>=60?Math.floor(m/60)+'h'+String(m%60).padStart(2,'0'):m+' min';}
function isoDia(d){return d.toISOString().slice(0,10);}
let SEMZ={},MESZ=[];
const CLCOR={Base:ZCOR[0],Threshold:ZCOR[1],VO2:ZCOR[2],'Recuperação':'#8b949e'};
const MESES_L=['Janeiro','Fevereiro','Março','Abril','Maio','Junho','Julho','Agosto','Setembro','Outubro','Novembro','Dezembro'];
function sinal(v,f){return (v>0?'+':v<0?'−':'±')+f(Math.abs(v));}
function blocoCargaZ(seg){
 const w=SEMZ[seg];if(!w)return '';
 let cl,cor='#8b949e';
 if(w.estado==='sem treino')cl='sem treino';
 else if(w.estado==='dados incompletos')cl='dados incompletos';
 else if(w.classe){cl=w.classe;cor=CLCOR[w.classe];}
 else cl=w.estado==='em curso'?'—':'sem referência';
 const emCurso=w.estado==='em curso'?' <span class="pm">em curso</span>':'';
 const dif=(w.var_carga_pct!=null||w.var_horas_min!=null)?'<div class="cz-d">'+
   (w.var_carga_pct!=null?sinal(w.var_carga_pct,x=>x+' %'):'–')+' · '+(w.var_horas_min!=null?sinal(w.var_horas_min,hm):'–')+' <span>vs semana anterior</span></div>':'';
 const cob=w.treinos&&w.com_zonas<w.treinos?'<div class="cz-c">'+w.com_zonas+' de '+w.treinos+' treinos com zonas</div>':'';
 const aj=w.classe&&w.classe_carga&&w.classe!==w.classe_carga?'<div class="cz-c">pela carga: '+w.classe_carga+'; '+
   w.moderadas+' sess'+(w.moderadas===1?'ão':'ões')+' RPE 5–7 e '+w.sit_hiit+' SIT/HIIT → '+w.classe+'</div>':'';
 const ref=w.referencia?'referência '+nf(w.referencia,0)+(w.corte_base?' · Base < '+nf(w.corte_base,2)+' /min':''):'sem referência: menos de 6 semanas válidas nas 12 anteriores';
 const pp=propDe(seg),bt=bateSem(seg),pb=bt===null?'':bt?' <span style="color:#3FB950">✓ bate</span>':' <span style="color:#F85149">✗ não bate</span>';
 const tst=w.testes?'<div class="cz-c"><span class="tb">Teste/Prova na semana</span> '+w.testes+' sess'+(w.testes===1?'ão':'ões')+' de teste (pelas tags)</div>':'';
 const prop=pp?'<div class="cz-c">proposta: <b style="color:'+(FPCOR[pp]||'#8b949e')+'">'+pp+'</b>'+pb+'</div>':'';
 return '<div class="bl"><h3>Carga Z</h3><div class="cz"><span class="cl" style="color:'+cor+'">'+cl+'</span>'+
  (w.carga?'<span class="v">'+nf(w.carga,0)+'</span><span class="pm">'+(w.por_min!=null?nf(w.por_min,2)+' /min':'')+'</span>':'')+emCurso+'</div>'+
  dif+cob+aj+tst+prop+'<div class="cz-c">'+ref+'</div></div>';
}
function mesDaSemana(seg){const d=new Date(seg+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+3);return [d.getUTCFullYear(),d.getUTCMonth()+1];}
function textoFase(a,m){
 const x=MESZ.find(o=>o.ano===a&&o.mes===m);
 const nome='<span class="m">'+MESES_L[m-1]+' '+a+'</span>';
 if(!x||!x.semanas)return nome+'<span class="s">· Fase: ainda sem dados (nenhuma semana completa)</span>';
 if(!x.fase)return nome+'<span class="s">· Fase: sem referência (menos de 6 semanas válidas antes do mês)</span>';
 const pp=x.dif.map((v,k)=>'Z'+(k+1)+' '+(v>0?'+':v<0?'−':'±')+nf(Math.abs(v),1)).join(' · ');
 return nome+'<span>· Fase: <span class="f" style="color:'+CLCOR[x.fase]+'">'+x.fase+'</span>'+(x.estado==='provisória'?' <span class="s">(provisória)</span>':'')+'</span>'+
  (x.nivel?'<span>· '+x.nivel+'</span>':'')+
  '<span>· '+x.pct.map((v,k)=>'Z'+(k+1)+' '+nf(v,0)+' %').join(' · ')+'</span>'+
  '<span>· HIT '+nf(x.dias_hit,1)+' dias/sem</span>'+
  '<button type="button" class="q" aria-expanded="false" aria-controls="fasePq" aria-label="Porquê esta fase">?</button>'+
  '<div class="pq" id="fasePq" hidden>'+x.porque+'. Diferença para as 12 semanas anteriores: '+pp+' pontos. HIT '+nf(x.dias_hit,1)+' (ref. '+nf(x.hit_ref,1)+') e MIT '+nf(x.dias_mit,1)+' (ref. '+nf(x.mit_ref,1)+') dias/sem. '+x.semanas+' semana'+(x.semanas===1?'':'s')+' completa'+(x.semanas===1?'':'s')+'.</div>';
}
function abrirMes(k){
 const [a,m]=k.split('-').map(Number),x=MESZ.find(o=>o.ano===a&&o.mes===m);
 const f=x&&x.fase,cor=f?CLCOR[f]:'#8b949e';
 return '<div class="mesbloco"><div class="mes-lado" style="--c:'+cor+'"><span>'+MESES_L[m-1]+' '+a+' · <b style="color:'+cor+'">'+(f||'sem fase')+'</b>'+(x&&x.estado==='provisória'?' (provisória)':'')+'</span></div><div class="mes-semanas">';
}
function dataCurta(s){const d=new Date(s+'T12:00:00Z');return d.getUTCDate()+' '+MES[d.getUTCMonth()];}
function renderMesCartoes(){
 const el=document.getElementById('mesCorpo');
 const l=MESZ.filter(x=>x.resumo&&x.semanas_mes).slice(-13).reverse();
 el.innerHTML='<p class="sub" style="margin:0 0 12px">Cada semana (seg–dom) conta para o mês da sua quinta-feira. Os totais usam todas as atividades e não dependem dos filtros.</p><div class="meses">'+l.map(function(x){
  const r=x.resumo,mods=r.modalidades,ks=Object.keys(mods).sort((a,b)=>mods[b].min-mods[a].min);
  const sm=(f,lst)=>(lst||ks).reduce((t,k)=>t+((mods[k]||{})[f]||0),0),cic=ks.filter(k=>CIC.indexOf(k)!==-1);
  const zt=r.zonas_min[0]+r.zonas_min[1]+r.zonas_min[2];
  const zonas=zt?r.zonas_min.map(function(v,k){const p=100*v/zt;return '<span class="zn" style="color:'+ZCOR[k]+'">Z'+(k+1)+'</span><span class="bar" role="img" aria-label="Z'+(k+1)+' '+nf(p,1)+' %"><i style="width:'+p.toFixed(1)+'%;background:'+ZCOR[k]+'"></i></span><span class="pc">'+nf(p,1)+' %</span><span class="hz">'+hm(v)+'</span>';}).join(''):'<span style="grid-column:1/-1;color:#8b949e">sem tempo por zona</span>';
  const cl=Object.keys(x.classes||{}).map(k=>'<span><b style="color:'+CLCOR[k]+'">'+x.classes[k]+'</b> '+k+'</span>').join('');
  return '<article class="mc"><h2>'+MESES_L[x.mes-1]+' '+x.ano+(x.fase?'<span class="f" style="color:'+CLCOR[x.fase]+'">'+x.fase+'</span>':'<span class="s">sem fase</span>')+
   '<span class="s">'+[x.estado==='provisória'?'provisória':'',x.nivel||''].filter(Boolean).join(' · ')+'</span></h2>'+
   '<div class="s">'+dataCurta(x.de)+' – '+dataCurta(x.ate)+' · '+x.semanas_mes+' semanas'+(x.porque?' · '+x.porque:'')+'</div>'+
   '<div class="k"><div><b>'+hm(sm('min'))+'</b><span>total</span></div><div><b>'+hm(sm('min',cic))+'</b><span>cíclicos</span></div><div><b>'+hm(sm('min',['WeightTraining']))+'</b><span>força</span></div>'+
   '<div><b>'+nf(sm('kj'),0)+'</b><span>kJ</span></div><div><b>'+nf(sm('km'),0)+'</b><span>km</span></div><div><b>'+nf(r.carga,0)+'</b><span>Carga Z</span></div></div>'+
   '<div class="zonas">'+zonas+'</div>'+
   '<table><thead><tr><th>Modalidade</th><th class="n">Sessões</th><th class="n">Horas</th><th class="n">km</th><th class="n">kJ</th></tr></thead><tbody>'+
   ks.map(k=>'<tr><td><span class="dot" style="background:'+(CORES[k]||'#8b949e')+'"></span>'+esc(NOMES[k]||k)+'</td><td class="n">'+mods[k].n+'</td><td class="n">'+hm(mods[k].min)+'</td><td class="n">'+(mods[k].km?nf(mods[k].km,1):'–')+'</td><td class="n">'+(mods[k].kj?nf(mods[k].kj,0):'–')+'</td></tr>').join('')+'</tbody></table>'+
   (cl?'<div class="cls">Semanas '+cl+'</div>':'')+'</article>';}).join('')+'</div>';
}
let FASE_MES='';
function atualizarFase(){
 const bar=document.getElementById('faseBar');if(!bar||!bar.getBoundingClientRect||document.getElementById('vistaCal').hidden)return;
 const lim=bar.getBoundingClientRect().bottom+1;
 const sec=[].find.call(document.querySelectorAll('#semanas .semana'),s=>s.getBoundingClientRect().bottom>lim);
 if(!sec)return;
 const [a,m]=mesDaSemana(sec.dataset.seg),k=a+'-'+m;
 if(k===FASE_MES)return;FASE_MES=k;
 bar.innerHTML=textoFase(a,m);
 const q=bar.querySelector('.q');
 if(q)q.onclick=function(){const p=document.getElementById('fasePq');p.hidden=!p.hidden;q.setAttribute('aria-expanded',!p.hidden);};
}
let faseRaf=0;
if(typeof window!=='undefined')window.addEventListener('scroll',function(){if(!faseRaf)faseRaf=requestAnimationFrame(function(){faseRaf=0;atualizarFase();});},{passive:true});
let MSUB='cards',CMP={a:null,b:'',mod:'',col:'zmin'},ANO={mod:'',col:'zmin',esc:'tot',sel:null};
try{const s=JSON.parse(localStorage.getItem('at_cmp')||'{}');if(s.MSUB)MSUB=s.MSUB;Object.assign(CMP,s.CMP||{});Object.assign(ANO,s.ANO||{});}catch(e){}
function guardarCmp(){try{localStorage.setItem('at_cmp',JSON.stringify({MSUB:MSUB,CMP:CMP,ANO:ANO}));}catch(e){}}
const COR_A='#58A6FF',FASES=['Base','Threshold','VO2','Recuperação'],FAB={Base:'B',Threshold:'T',VO2:'V','Recuperação':'R'};
const nfx=v=>nf(v,v<20&&v%1?1:0);
const COLZ={
 zmin:{t:'Horas por zona',fmt:hm,div:60,seg:o=>[['Z1',o.z[0],ZCOR[0]],['Z2',o.z[1],ZCOR[1]],['Z3',o.z[2],ZCOR[2]],['sem zonas',Math.max(0,o.min-o.z[0]-o.z[1]-o.z[2]),'#484f58']]},
 carga:{t:'Carga Z por zona (Z1×1, Z2×2, Z3×4)',fmt:v=>nf(v,0),div:1,seg:o=>[['Z1 ×1',o.z[0],ZCOR[0]],['Z2 ×2',2*o.z[1],ZCOR[1]],['Z3 ×4',4*o.z[2],ZCOR[2]]]},
 mod:{t:'Horas por modalidade',fmt:hm,div:60,seg:o=>o.ks.map(k=>[NOMES[k]||k,o.pm[k]||0,CORES[k]||COR_A])},
 km:{t:'km',fmt:v=>nf(v,0),div:1,seg:o=>[['km',o.km,COR_A]]},
 kj:{t:'kJ',fmt:v=>nf(v,0),div:1,seg:o=>[['kJ',o.kj,COR_A]]},
 n:{t:'Sessões',fmt:nfx,div:1,seg:o=>[['sessões',o.n,COR_A]]}
};
const MET=[['min','Horas',v=>hm(v)],['km','km',v=>nf(v,0)],['kj','kJ',v=>nf(v,0)],['n','Sessões',nfx],['carga','Carga Z',v=>nf(v,0)]];
function agg(lista,mod){
 const o={n:0,nz:0,min:0,km:0,kj:0,z:[0,0,0],pm:{},ks:mod?[mod]:CIC.slice(),sem:0};
 lista.forEach(x=>{o.sem+=x.semanas_mes||0;const ms=(x.resumo||{}).modalidades||{};o.ks.forEach(k=>{const v=ms[k];if(!v)return;
  o.n+=v.n;o.nz+=v.nz||0;o.min+=v.min;o.km+=v.km;o.kj+=v.kj;o.pm[k]=(o.pm[k]||0)+v.min;(v.z||[0,0,0]).forEach((z,i)=>{o.z[i]+=z;});});});
 o.carga=o.z[0]+2*o.z[1]+4*o.z[2];o.cob=o.n?o.nz/o.n:1;return o;
}
function porSemana(o){const f=1/Math.max(1,o.sem),r=Object.assign({},o);['n','nz','min','km','kj','carga'].forEach(k=>{r[k]=o[k]*f;});
 r.z=o.z.map(v=>v*f);r.pm={};Object.keys(o.pm).forEach(k=>{r.pm[k]=o.pm[k]*f;});return r;}
const totCol=(col,o)=>o?COLZ[col].seg(o).reduce((s,x)=>s+x[1],0):0;
function anosDisp(){return Array.from(new Set(MESZ.filter(x=>x.resumo).map(x=>x.ano))).sort((a,b)=>b-a);}
function mesesDoAno(a){return MESZ.filter(x=>x.ano===a&&x.resumo);}
function opt(v,t,s){return '<option value="'+v+'"'+(String(v)===String(s)?' selected':'')+'>'+t+'</option>';}
function selMod(id,val){return '<label>Modalidade <select id="'+id+'">'+opt('','Cíclicos (todos)',val)+CIC.map(k=>opt(k,NOMES[k]||k,val)).join('')+'</select></label>';}
function selCol(id,val){return '<label>Colunas <select id="'+id+'">'+Object.keys(COLZ).map(k=>opt(k,COLZ[k].t,val)).join('')+'</select></label>';}
function difPct(a,b,suf){if(!b)return '';const d=100*(a/b-1);return '<span class="dl">'+(d>0?'+':d<0?'−':'±')+nf(Math.abs(d),0)+' %'+(suf||'')+'</span>';}
function zpct(o){const t=o.z[0]+o.z[1]+o.z[2];return t?o.z.map(z=>100*z/t):null;}
function zBarra(o){const p=zpct(o);if(!p)return '<span class="s">sem zonas</span>';
 return '<span class="zst" role="img" aria-label="Z1 '+nf(p[0],0)+' %, Z2 '+nf(p[1],0)+' %, Z3 '+nf(p[2],0)+' %">'+p.map((v,k)=>'<i style="width:'+v.toFixed(1)+'%;background:'+ZCOR[k]+'"></i>').join('')+'</span><span class="zt">'+p.map(v=>nf(v,0)).join(' · ')+' %</span>';}
function faseTxt(f){return f?'<b style="color:'+CLCOR[f]+'">'+f+'</b>':'<span class="s">–</span>';}
function topo(v){const e=Math.pow(10,Math.floor(Math.log10(v))),m=v/e;return (m<=1?1:m<=2?2:m<=2.5?2.5:m<=5?5:10)*e;}
// grupos: [{lb, sub, fases:[fA,fB], cols:[o|null,...], tip:html}]; series: rótulos das colunas
function colunas(el,grupos,col,series,comFase){
 const C=COLZ[col],cw0=(el&&el.clientWidth)||0,W=Math.max(340,cw0),H=comFase?300:260,PL=62,PR=6,PT=12;
 const PB=(comFase?18+16*series.length:20)+(grupos.some(g=>g.sub)?16:0)+6;
 const ph=H-PT-PB,vm=Math.max(1,...grupos.flatMap(g=>g.cols.map(o=>totCol(col,o)))),st=topo(vm/C.div/4)*C.div,nt=Math.max(1,Math.ceil(vm/st)),mx=st*nt;
 const gw=(W-PL-PR)/grupos.length,nc=series.length,bw=Math.max(6,Math.min(34,(gw*0.78)/nc-2)),estreito=gw<40;
 let s='<svg class="colsvg" width="'+W+'" height="'+H+'" role="img" aria-label="'+esc(C.t)+' por '+(comFase?'mês':'ano')+'">';
 for(let i=0;i<=nt;i++){const v=st*i,y=PT+ph-ph*i/nt;s+='<line x1="'+PL+'" x2="'+(W-PR)+'" y1="'+y+'" y2="'+y+'" stroke="'+(i?'#21262d':'#30363d')+'"/><text x="'+(PL-8)+'" y="'+(y+4)+'" text-anchor="end" class="ax">'+(v?C.fmt(v):'0')+'</text>';}
 grupos.forEach((g,gi)=>{const x0=PL+gi*gw+(gw-nc*(bw+2)+2)/2;
  g.cols.forEach((o,ci)=>{if(!o)return;let y=PT+ph;const x=x0+ci*(bw+2);
   C.seg(o).forEach(sg=>{const h=ph*sg[1]/mx;if(h<=0)return;const hh=Math.max(1,h-(h>4?2:0));y-=h;
    s+='<rect x="'+x.toFixed(1)+'" y="'+(y+(h-hh)).toFixed(1)+'" width="'+bw.toFixed(1)+'" height="'+hh.toFixed(1)+'" rx="2" fill="'+sg[2]+'"'+(ci?' fill-opacity=".42"':'')+'/>';});
});
  const cx=PL+gi*gw+gw/2;let ly=PT+ph+16;
  s+='<text x="'+cx+'" y="'+ly+'" text-anchor="middle" class="xl">'+g.lb+'</text>';
  if(g.sub){ly+=15;s+='<text x="'+cx+'" y="'+ly+'" text-anchor="middle" class="ax">'+g.sub+'</text>';}
  if(comFase)g.fases.forEach((f,k)=>{ly+=16;s+='<text x="'+cx+'" y="'+ly+'" text-anchor="middle" class="fl" fill="'+(f?CLCOR[f]:'#6e7681')+'"'+(k?' opacity=".8"':'')+'>'+(f?(estreito?FAB[f]:f==='Threshold'?'Thr':f==='Recuperação'?'Rec':f):'–')+'</text>';});
  s+='<rect class="hit" data-g="'+gi+'" x="'+(PL+gi*gw)+'" y="'+PT+'" width="'+gw+'" height="'+(H-PT)+'" fill="transparent"/>';
 });
 if(comFase){let ly=PT+ph+16+(grupos.some(g=>g.sub)?15:0);series.forEach(sr=>{ly+=16;s+='<text x="'+(PL-8)+'" y="'+ly+'" text-anchor="end" class="ax">'+sr+'</text>';});}
 s+='</svg>';
 const lg=C.seg(grupos.find(g=>g.cols[0])?.cols[0]||agg([],''));
 const leg='<div class="leg">'+(lg.length>1?lg.map(x=>'<span><i style="background:'+x[2]+'"></i>'+esc(x[0])+'</span>').join(''):'')+
  (nc>1?'<span><i style="background:#8b949e"></i>'+series[0]+' sólido</span><span><i class="esb"></i>'+series[1]+' esbatido</span><span class="s">fase de cada ano por baixo do mês</span>':'')+
  (comFase&&estreito?'<span class="s">B Base · T Threshold · V VO2 · R Recuperação</span>':'')+'</div>';
 return leg+'<div class="tw colw">'+s+'</div>';
}
function ligarTip(el,grupos){
 el.querySelectorAll('.hit').forEach(r=>{const mostra=ev=>{let t=document.getElementById('czTip');
   if(!t){t=document.createElement('div');t.id='czTip';t.className='ctip';t.setAttribute('role','tooltip');document.body.appendChild(t);}
   t.innerHTML=grupos[+r.dataset.g].tip;t.hidden=false;
   const x=Math.min(ev.clientX+14,window.innerWidth-t.offsetWidth-8),y=Math.min(ev.clientY+14,window.innerHeight-t.offsetHeight-8);
   t.style.left=Math.max(8,x)+'px';t.style.top=Math.max(8,y)+'px';};
  r.addEventListener('mousemove',mostra);r.addEventListener('click',mostra);
  r.addEventListener('mouseleave',()=>{const t=document.getElementById('czTip');if(t)t.hidden=true;});});
}
function tipSerie(rot,o,col,f,ref,suf){
 if(!o)return '<div class="tl"><b>'+rot+'</b> <span class="s">sem treinos</span></div>';
 const C=COLZ[col],t=totCol(col,o);
 return '<div class="tl"><b>'+rot+'</b>'+(f?' · '+faseTxt(f):'')+' · <b>'+C.fmt(t)+'</b>'+(ref?' '+difPct(t,totCol(col,ref),suf):'')+'</div>'+
  (C.seg(o).length>1?C.seg(o).map(x=>'<div class="tr"><i style="background:'+x[2]+'"></i>'+esc(x[0])+'<span>'+C.fmt(x[1])+'</span></div>').join(''):'')+
  (o.cob<0.8?'<div class="s">zonas em '+nf(100*o.cob,0)+' % dos treinos</div>':'');
}
function renderMes(){
 const el=document.getElementById('vistaMes');
 el.innerHTML='<div class="subv vista" role="group" aria-label="Meses"><button type="button" data-s="cards" aria-pressed="'+(MSUB==='cards')+'">Cartões</button><button type="button" data-s="cmp" aria-pressed="'+(MSUB==='cmp')+'">Comparação</button></div><div id="mesCorpo"></div>';
 el.querySelectorAll('.subv button').forEach(b=>b.onclick=()=>{MSUB=b.dataset.s;guardarCmp();renderMes();});
 if(MSUB==='cmp')renderMesCmp();else renderMesCartoes();
}
function renderMesCmp(){
 const el=document.getElementById('mesCorpo'),anos=anosDisp();
 if(!anos.length){el.innerHTML='<p class="sub">Ainda não há meses com treinos cíclicos.</p>';return;}
 if(CMP.a==null||anos.indexOf(+CMP.a)<0)CMP.a=anos[0];
 if(CMP.b&&(anos.indexOf(+CMP.b)<0||+CMP.b===+CMP.a))CMP.b='';
 if(!COLZ[CMP.col])CMP.col='zmin';
 const A=+CMP.a,B=CMP.b?+CMP.b:null,col=CMP.col,series=B?[String(A),String(B)]:[String(A)];
 const porMes=a=>{const o={};mesesDoAno(a).forEach(x=>{o[x.mes]=x;});return o;};
 const ma=porMes(A),mb=B?porMes(B):{},grupos=[],linhas=[];
 for(let m=1;m<=12;m++){
  const xa=ma[m],xb=mb[m],oa=xa?agg([xa],CMP.mod):null,ob=xb?agg([xb],CMP.mod):null;
  if(!xa&&!xb)continue;
  grupos.push({lb:MES[m-1],fases:B?[xa&&xa.fase,xb&&xb.fase]:[xa&&xa.fase],cols:B?[oa,ob]:[oa],
   tip:'<div class="th">'+MESES_L[m-1]+'</div>'+tipSerie(A,oa,col,xa&&xa.fase,ob)+(B?tipSerie(B,ob,col,xb&&xb.fase):'')});
  linhas.push([m,xa,oa,ob]);
 }
 const ta=agg(Object.values(ma),CMP.mod),tb=B?agg(Object.values(mb),CMP.mod):null;
 // por fase: média por mês da métrica das colunas
 const fase=(mm,f)=>{const l=Object.values(mm).filter(x=>x.fase===f);return {k:l.length,o:agg(l,CMP.mod)};};
 const pf=FASES.map(f=>[f,fase(ma,f),B?fase(mb,f):null]).filter(r=>r[1].k||(r[2]&&r[2].k));
 const med=r=>r&&r.k?totCol(col,r.o)/r.k:null,C=COLZ[col];
 el.innerHTML='<div class="ctl">'+
  '<label>Ano <select id="cmpA">'+anos.map(a=>opt(a,a,A)).join('')+'</select></label>'+
  '<label>Comparar com <select id="cmpB">'+opt('','nenhum',CMP.b)+anos.filter(a=>a!==A).map(a=>opt(a,a,CMP.b)).join('')+'</select></label>'+
  selMod('cmpMod',CMP.mod)+selCol('cmpCol',col)+'</div>'+
  '<p class="nota">Só treinos cíclicos'+(CMP.mod?' de '+esc(NOMES[CMP.mod]||CMP.mod):'')+'. Cada semana conta para o mês da sua quinta-feira. Os filtros do topo não se aplicam aqui. Passa o rato (ou toca) num mês para ver os valores.</p>'+
  '<div id="cmpGraf"></div>'+
  '<h3 class="h3">Por fase · média por mês de '+esc(C.t.toLowerCase())+'</h3>'+
  '<div class="tw"><table class="ctab pf"><thead><tr><th>Fase</th><th class="n">'+A+'</th>'+(B?'<th class="n">'+B+'</th><th class="n">Diferença</th>':'')+'<th>Zonas '+A+' (Z1 · Z2 · Z3)</th>'+(B?'<th>Zonas '+B+'</th>':'')+'</tr></thead><tbody>'+
  pf.map(r=>'<tr><td>'+faseTxt(r[0])+'</td><td class="n">'+(r[1].k?C.fmt(med(r[1]))+' <span class="s">'+r[1].k+(r[1].k>1?' meses':' mês')+'</span>':'–')+'</td>'+
   (B?'<td class="n">'+(r[2].k?C.fmt(med(r[2]))+' <span class="s">'+r[2].k+(r[2].k>1?' meses':' mês')+'</span>':'–')+'</td><td class="n">'+(r[1].k&&r[2].k?difPct(med(r[1]),med(r[2])):'–')+'</td>':'')+
   '<td>'+(r[1].k?zBarra(r[1].o):'–')+'</td>'+(B?'<td>'+(r[2].k?zBarra(r[2].o):'–')+'</td>':'')+'</tr>').join('')+'</tbody></table></div>'+
  '<details class="det"><summary>Tabela completa por mês</summary><div class="tw"><table class="ctab"><thead><tr><th>Mês</th><th>Fase</th>'+MET.map(m=>'<th class="n">'+m[1]+'</th>').join('')+'<th>Zonas (Z1 · Z2 · Z3)</th></tr></thead><tbody>'+
  linhas.map(([m,xa,oa,ob])=>'<tr><td>'+MESES_L[m-1]+'</td><td>'+faseTxt(xa&&xa.fase)+'</td>'+
   MET.map(mt=>'<td class="n">'+(oa?mt[2](oa[mt[0]]):'–')+(B&&oa&&ob?'<br>'+(mt[0]==='carga'&&(oa.cob<0.8||ob.cob<0.8)?'<span class="dl">n/c</span>':difPct(oa[mt[0]],ob[mt[0]])):'')+'</td>').join('')+
   '<td>'+(oa?zBarra(oa):'–')+'</td></tr>').join('')+
  '<tr class="tot"><td>Total '+A+'</td><td></td>'+MET.map(mt=>'<td class="n">'+mt[2](ta[mt[0]])+(tb?'<br>'+difPct(ta[mt[0]],tb[mt[0]]):'')+'</td>').join('')+'<td>'+zBarra(ta)+'</td></tr>'+
  (tb?'<tr class="tot b"><td>Total '+B+'</td><td></td>'+MET.map(mt=>'<td class="n">'+mt[2](tb[mt[0]])+'</td>').join('')+'<td>'+zBarra(tb)+'</td></tr>':'')+
  '</tbody></table></div>'+(B?'<p class="nota">As percentagens comparam com o mesmo mês de '+B+'. «n/c»: um dos meses tem zonas em menos de 80 % dos treinos.</p>':'')+'</details>';
 const g=document.getElementById('cmpGraf');g.innerHTML=colunas(g,grupos,col,series,true);ligarTip(g,grupos);
 const on=(id,k)=>{document.getElementById(id).onchange=e=>{CMP[k]=e.target.value;guardarCmp();renderMesCmp();};};
 on('cmpA','a');on('cmpB','b');on('cmpMod','mod');on('cmpCol','col');
}
function renderAno(){
 const el=document.getElementById('vistaAno'),anos=anosDisp();
 if(!anos.length){el.innerHTML='<p class="sub">Ainda não há meses com treinos cíclicos.</p>';return;}
 if(!ANO.sel)ANO.sel=anos.slice();
 if(!COLZ[ANO.col])ANO.col='zmin';
 const col=ANO.col,sem=ANO.esc==='sem',C=COLZ[col];
 const dados=anos.filter(a=>ANO.sel.indexOf(a)>=0).sort((a,b)=>a-b).map(a=>{const ms=mesesDoAno(a),o=agg(ms,ANO.mod);o.ano=a;o.meses=ms.length;
  o.fm={};ms.forEach(x=>{o.fm[x.mes]=x.fase;});o.de=ms.length?ms[0].mes:0;o.ate=ms.length?ms[ms.length-1].mes:0;o.parcial=o.meses<12;return o;});
 const parc=o=>o.parcial?MES[o.de-1]+'–'+MES[o.ate-1]:'';
 const ant=o=>dados.find(x=>x.ano===o.ano-1);
 const v=o=>sem?porSemana(o):o;
 const dlt=(o,k)=>{const p=ant(o);if(!p)return '';if(k==='carga'&&(o.cob<0.8||p.cob<0.8))return '<br><span class="dl">n/c</span>';
  const ps=sem||o.parcial||p.parcial,a=ps?porSemana(o):o,b=ps?porSemana(p):p;return '<br>'+difPct(a[k],b[k],ps&&!sem?' /sem':'');};
 const grupos=dados.map(o=>{const p=ant(o),ps=sem||o.parcial||(p&&p.parcial);
  const cur=(document.getElementById('vistaAno').clientWidth||900)/Math.max(1,dados.length)<90;
  return {lb:String(o.ano),sub:o.parcial?(cur?'parcial':parc(o)):(o.cob<0.8&&(col==='zmin'||col==='carga')?(cur?'z ':'zonas ')+nf(100*o.cob,0)+' %':''),cols:[v(o)],
   tip:'<div class="th">'+o.ano+(o.parcial?' <span class="s">(parcial: '+parc(o)+')</span>':'')+'</div>'+tipSerie(sem?'por semana':'total',v(o),col,null,p?(ps?porSemana(p):p):null,p?(ps&&!sem?' /sem vs '+p.ano:' vs '+p.ano):'')};});
 const LIN=[['Horas',o=>hm(o.min),'min'],['km',o=>nf(o.km,0),'km'],['kJ',o=>nf(o.kj,0),'kj'],['Sessões',o=>nf(o.n,0),'n'],['Carga Z',o=>nf(o.carga,0),'carga'],
  ['Intensidade média (Carga Z ÷ min com zonas)',o=>{const t=o.z[0]+o.z[1]+o.z[2];return t?nf(o.carga/t,2):'–';},null],
  ['Horas por semana',o=>hm(o.min/Math.max(1,o.sem)),null],
  ['Zonas (Z1 · Z2 · Z3)',o=>zBarra(o),null],
  ['Treinos com zonas',o=>o.n?'<span'+(o.cob<0.8?' class="baixo"':'')+'>'+nf(100*o.cob,0)+' %</span>':'–',null],
  ['Fase de cada mês',o=>'<span class="fstrip" role="img" aria-label="'+[...Array(12)].map((_,i)=>MES[i]+' '+(o.fm[i+1]||'sem dados')).join(', ')+'">'+[...Array(12)].map((_,i)=>{const f=o.fm[i+1];return '<i title="'+MES[i]+': '+(f||'sem dados')+'" style="background:'+(f?CLCOR[f]:'#21262d')+'"></i>';}).join('')+'</span>',null]];
 el.innerHTML='<div class="ctl">'+selMod('anoMod',ANO.mod)+selCol('anoCol',col)+
  '<label>Escala <select id="anoEsc">'+opt('tot','Total do ano',ANO.esc)+opt('sem','Média por semana',ANO.esc)+'</select></label>'+
  '<div class="chips" role="group" aria-label="Anos a mostrar">'+anos.slice().sort((a,b)=>a-b).map(a=>'<button type="button" data-a="'+a+'" aria-pressed="'+(ANO.sel.indexOf(a)>=0)+'">'+a+'</button>').join('')+'</div></div>'+
  '<p class="nota">Só treinos cíclicos'+(ANO.mod?' de '+esc(NOMES[ANO.mod]||ANO.mod):'')+'. Cada semana conta para o ano da sua quinta-feira. Um ano parcial compara-se com o anterior pela média por semana («/sem»). Os filtros do topo não se aplicam aqui.</p>'+
  (dados.length?'<div id="anoGraf"></div><div class="tw"><table class="ctab"><thead><tr><th></th>'+dados.map(o=>'<th class="n">'+o.ano+(o.parcial?'<br><span class="s">parcial: '+parc(o)+'</span>':'')+'</th>').join('')+'</tr></thead><tbody>'+
  LIN.map(l=>'<tr><td>'+l[0]+'</td>'+dados.map(o=>'<td class="n">'+l[1](o)+(l[2]?dlt(o,l[2]):'')+'</td>').join('')+'</tr>').join('')+
  '</tbody></table></div><p class="nota">A percentagem compara com o ano anterior. «n/c»: um dos anos tem zonas em menos de 80 % dos treinos, por isso a Carga Z não é comparável.</p>':'<p class="sub">Escolhe pelo menos um ano nos botões acima.</p>');
 if(dados.length){const g=document.getElementById('anoGraf');g.innerHTML=colunas(g,grupos,col,['ano'],false);ligarTip(g,grupos);}
 const on=(id,k)=>{document.getElementById(id).onchange=e=>{ANO[k]=e.target.value;guardarCmp();renderAno();};};
 on('anoMod','mod');on('anoCol','col');on('anoEsc','esc');
 el.querySelectorAll('.chips button').forEach(b=>b.onclick=()=>{const a=+b.dataset.a,i=ANO.sel.indexOf(a);if(i>=0)ANO.sel.splice(i,1);else ANO.sel.push(a);guardarCmp();renderAno();});
}
function segundaDe(s){const d=new Date(s+'T12:00:00Z');d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7);return d;}
function semanaISO(d){const t=new Date(d);t.setUTCDate(t.getUTCDate()+3);const a=new Date(Date.UTC(t.getUTCFullYear(),0,4));
 return 1+Math.round(((t-a)/864e5-3+((a.getUTCDay()+6)%7))/7);}
function rpeNum(r){const v=Math.round(Number(r.rpe));return v>=1&&v<=10?v:null;}
function cardAtv(r){
 const rpe=rpeNum(r),met=[];
 if(r.distance_km)met.push(nf(r.distance_km,1)+' km');
 if(r.kj)met.push(nf(r.kj,0)+' kJ');
 return '<a class="act'+(rpe?'':' semrpe')+'" href="/activity/'+encodeURIComponent(r.id)+'"'+
  (rpe?' style="background:'+RPE_BG[rpe]+'"':'')+' title="'+esc(r.name)+'">'+
  '<div class="top"><span class="tp"><span class="dot" style="background:'+(CORES[r.type]||'#8b949e')+'"></span>'+
  esc(NOMES[r.type]||r.type)+'</span><span title="Load">'+(r.training_load?'<span aria-hidden="true">L</span><span class="vh">Load</span> '+nf(r.training_load,0):'')+'</span></div>'+
  '<div class="corpo"><div class="dur">'+hm(r.duration_min)+'</div>'+
  (met.length?'<div class="met">'+met.join(' · ')+'</div>':'')+
  '<div class="rpe">'+(rpe?'RPE '+rpe:'sem RPE')+'</div></div>'+
  ((r.tags||[]).length?'<div class="tags">'+r.tags.map(t=>'<span class="tag">'+esc(t)+'</span>').join('')+'</div>':'')+
  '</a>';
}
function topoSemana(d0,acts){
 const d6=new Date(d0);d6.setUTCDate(d6.getUTCDate()+6);
 const soma=(l,f)=>l.reduce((x,r)=>x+(Number(f(r))||0),0);
 const cic=acts.filter(r=>CIC.indexOf(r.type)!==-1),forca=acts.filter(r=>r.type==='WeightTraining');
 const zs=[soma(cic,r=>r.z1_sec),soma(cic,r=>r.z2_sec),soma(cic,r=>r.z3_sec)],zt=zs[0]+zs[1]+zs[2];
 const comRpe=acts.filter(r=>rpeNum(r)&&r.duration_min),minR=soma(comRpe,r=>r.duration_min);
 const rpeM=minR?soma(comRpe,r=>rpeNum(r)*r.duration_min)/minR:null;
 const mods={};acts.forEach(r=>{mods[r.type]=(mods[r.type]||0)+(r.duration_min||0);});
 const zonas=zt?zs.map(function(v,k){const p=100*v/zt;
   return '<span class="zn" style="color:'+ZCOR[k]+'">Z'+(k+1)+'</span><span class="bar" role="img" aria-label="Z'+(k+1)+' '+nf(p,1)+' %, '+hm(v/60)+'"><i style="width:'+p.toFixed(1)+'%;background:'+ZCOR[k]+'"></i></span><span class="pc">'+nf(p,1)+' %</span><span class="hz">'+hm(v/60)+'</span>';}).join('')
  :'<span style="grid-column:1/-1;color:#8b949e">sem tempo por zona</span>';
 return '<div class="sem-top"><div class="blocos">'+
  '<h2 class="sem-t">Semana '+semanaISO(d0)+'<small>'+d0.getUTCDate()+' '+MES[d0.getUTCMonth()]+' – '+d6.getUTCDate()+' '+MES[d6.getUTCMonth()]+' '+d6.getUTCFullYear()+'</small></h2>'+
  '<div class="bl"><h3>Horas</h3><div class="horas"><div><b>'+hm(soma(acts,r=>r.duration_min))+'</b><span>total</span></div>'+
  '<div><b>'+hm(soma(cic,r=>r.duration_min))+'</b><span>cíclicos</span></div><div><b>'+hm(soma(forca,r=>r.duration_min))+'</b><span>força</span></div></div></div>'+
  '<div class="bl"><h3>Zonas · cíclicos</h3><div class="zonas">'+zonas+'</div></div>'+
  blocoCargaZ(isoDia(d0))+'<div class="bl bl-mod" style="margin-left:auto"><h3>Por modalidade</h3><div class="mods">'+
  Object.keys(mods).sort((a,b)=>mods[b]-mods[a]).map(t=>'<span><span class="dot" style="background:'+(CORES[t]||'#8b949e')+'"></span>'+esc(NOMES[t]||t)+' '+hm(mods[t])+'</span>').join('')+'</div></div>'+
  '</div><div class="sec"><div><span>Sessões</span><b>'+acts.length+'</b></div><div><span>Distância</span><b>'+nf(soma(acts,r=>r.distance_km),1)+' km</b></div>'+
  '<div><span>Trabalho</span><b>'+nf(soma(acts,r=>r.kj),0)+' kJ</b></div><div><span>Load</span><b>'+nf(soma(acts,r=>r.training_load),0)+'</b></div>'+
  '<div><span>RPE médio</span><b>'+(rpeM?nf(rpeM,1):'–')+'</b></div></div></div>';
}
function renderCal(){
 const rows=filtrados().filter(r=>r.date);
 const el=document.getElementById('semanas'),mais=document.getElementById('btnMais');
 document.getElementById('count').textContent=rows.length+' de '+data.length+' atividades';
 if(!rows.length){el.innerHTML='<p class="sub">Nenhuma atividade corresponde aos filtros.</p>';mais.hidden=true;return;}
 const porDia={};rows.forEach(r=>{(porDia[r.date]=porDia[r.date]||[]).push(r);});
 const datas=Object.keys(porDia).sort();
 const hoje=isoDia(new Date());
 const ate=document.getElementById('dtAte').value;
 // começa na semana mais recente com atividades (ou na semana de hoje, se não houver filtro de datas)
 let s=segundaDe(!ate&&hoje>datas[datas.length-1]?hoje:datas[datas.length-1]);
 const fim=segundaDe(datas[0]);
 let h='',n=0,mk='';
 while(s>=fim&&n<N_SEM){
  const k=mesDaSemana(isoDia(s)).join('-');if(k!==mk){h+=(mk?'</div></div>':'')+abrirMes(k);mk=k;}
  const dias=[0,1,2,3,4,5,6].map(i=>{const d=new Date(s);d.setUTCDate(d.getUTCDate()+i);return isoDia(d);});
  const acts=[].concat.apply([],dias.map(d=>porDia[d]||[]));
  h+='<section class="semana" data-seg="'+isoDia(s)+'" aria-label="Semana '+semanaISO(s)+'">'+topoSemana(new Date(s),acts)+'<div class="rolo"><div class="cal-dias">'+
   dias.map(function(d,i){const l=porDia[d]||[];
    return '<div class="dia'+(d===hoje?' hoje':'')+'"><div class="n">'+DSEM[i]+' '+Number(d.slice(8))+'</div><div class="lista">'+
     (l.length?l.map(cardAtv).join(''):'<div class="vazio" aria-hidden="true"></div>')+'</div></div>';}).join('')+
   '<div class="extra" aria-hidden="true"></div></div></div></section>';
  s.setUTCDate(s.getUTCDate()-7);n++;
 }
 if(mk)h+='</div></div>';
 el.innerHTML=h;
 mais.hidden=!(s>=fim);
 FASE_MES='';atualizarFase();
}
function mudarVista(v){
 VISTA=v;
 document.getElementById('vCal').setAttribute('aria-pressed',v==='cal');
 document.getElementById('vTab').setAttribute('aria-pressed',v==='tab');
 document.getElementById('vistaCal').hidden=v!=='cal';
 document.getElementById('vistaTab').hidden=v!=='tab';
 document.getElementById('vMes').setAttribute('aria-pressed',v==='mes');
 document.getElementById('vistaMes').hidden=v!=='mes';
 document.getElementById('vAno').setAttribute('aria-pressed',v==='ano');
 document.getElementById('vistaAno').hidden=v!=='ano';
 document.getElementById('vPer').setAttribute('aria-pressed',v==='per');
 document.getElementById('vistaPer').hidden=v!=='per';
 document.querySelector('.controls').dataset.vista=v;
 document.getElementById('count').hidden=v==='mes'||v==='ano'||v==='per';
 if(v==='per'&&!perSujo())carregarFases();
 render();FASE_MES='';atualizarFase();
}

function buildHead(){
 document.getElementById('head').innerHTML=COLS.map(c=>
  '<th class="'+(c[2]?'num':'')+'" data-k="'+c[0]+'">'+c[1]+'</th>').join('');
 document.querySelectorAll('th').forEach(th=>th.onclick=function(){
  var k=th.dataset.k;if(sortKey===k)sortAsc=!sortAsc;else{sortKey=k;sortAsc=false;}render();});
}

function avisoZonas(n){
 const el=document.getElementById('zonasAviso');if(!el)return;
 el.hidden=!n;if(!n)return;
 el.innerHTML='<span>Zonas por potência: <b>'+n+'</b> treino'+(n>1?'s':'')+' desde o primeiro teste Moxy por calcular (zonas ou repetições SIT/HIIT). Até lá, os sem zonas contam como sem zonas na Carga Z e nenhum conta como SIT/HIIT.</span> <button type="button" id="btnZonas">Calcular zonas</button>';
 document.getElementById('btnZonas').onclick=calcularZonas;
}
async function calcularZonas(){
 const b=document.getElementById('btnZonas');b.disabled=true;
 try{for(let i=0;i<120;i++){
  const r=await fetch('/api/zonas/calcular',{method:'POST'}).then(x=>x.json());
  if(r.erro){b.textContent='Erro: '+r.erro;return;}
  b.textContent='A calcular… faltam '+r.faltam;
  if(!r.faltam||!r.calculados)break;}
  await load();
 }catch(e){b.textContent='Erro ao calcular';b.disabled=false;}
}
// ---- Fases propostas (base de dados; nada em cache) ----
const FPS=['Base','Threshold','VO2','Recuperação','Teste/Prova'];
const FPCOR={Base:'#3FB950',Threshold:'#D29922',VO2:'#F85149','Recuperação':'#8b949e','Teste/Prova':'#58A6FF'};
let FP={fases:[],versao:null,semana:null,atual:null,plano:0},PER_ED=null,PER_MSG='',PER_ABERTO=new Set(),PER_TODAS=false;
const dtc=s=>s?s.slice(8,10)+'/'+s.slice(5,7)+'/'+s.slice(2,4):'';
const dMais=(s,n)=>{const d=new Date(s+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);};
const dSeg=s=>{const d=new Date(s+'T12:00:00Z');d.setUTCDate(d.getUTCDate()-((d.getUTCDay()+6)%7));return d.toISOString().slice(0,10);};
function propDe(seg,lista){let r=null;(lista||FP.fases).forEach(x=>{if(x.seg<=seg)r=x.fase;});return r;}
function perSujo(){return PER_ED!==null&&JSON.stringify(PER_ED)!==JSON.stringify(FP.fases);}
async function carregarFases(silencioso){
 try{const r=await fetch('/api/fases_propostas',{cache:'no-store'});const j=await r.json();
  if(!r.ok||!Array.isArray(j.fases))throw new Error(j.erro||r.status);FP=j;PER_ED=null;}
 catch(e){if(!silencioso)PER_MSG='Erro a ler as fases: '+e.message;}
 renderFaseProp();if(VISTA==='per')renderPer();if(VISTA==='cal'&&!silencioso)render();
}
async function postFases(acao,corpo){
 const r=await fetch('/api/fases_propostas/'+acao,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(corpo||{})});
 const j=await r.json().catch(()=>({erro:'resposta inválida'}));
 if(!r.ok){const e=new Error(j.erro||('erro '+r.status));e.conflito=!!j.conflito;throw e;}
 if(Array.isArray(j.fases))FP=j;return j;
}
function renderFaseProp(){
 const el=document.getElementById('faseProp');if(!el)return;
 const a=FP.atual,esta=a&&a.seg===FP.semana;
 el.innerHTML='<label for="fpSel">Fase proposta</label><select id="fpSel"><option value="">— sem proposta —</option>'+
  FPS.map(x=>'<option'+(a&&a.fase===x?' selected':'')+'>'+x+'</option>').join('')+'</select>'+
  (a?'<span class="s">desde '+dtc(a.seg)+', até mudares</span>':'<span class="s">vale desta semana em diante</span>')+
  (esta?'<button type="button" class="lk" id="fpApagar">Apagar a mudança desta semana</button>':'')+
  '<span class="s" id="fpMsg" role="status"></span>';
 const msg=t=>{const m=document.getElementById('fpMsg');if(m)m.textContent=t;};
 const pend=()=>{if(!perSujo())return false;renderFaseProp();msg('Há alterações por gravar na Periodização: grava-as ou desfaz primeiro.');return true;};
 document.getElementById('fpSel').onchange=async function(){if(pend())return;const v=this.value||null;this.disabled=true;
  try{await postFases('atual',{fase:v});renderFaseProp();render();}catch(e){renderFaseProp();msg('Erro: '+e.message);}};
 const ap=document.getElementById('fpApagar');
 if(ap)ap.onclick=async()=>{if(pend())return;try{await postFases('atual',{fase:null});renderFaseProp();render();}catch(e){msg('Erro: '+e.message);}};
}
function semanasDoMes(m){return Object.keys(SEMZ).filter(s=>{const [a,mm]=mesDaSemana(s);return a===m.ano&&mm===m.mes;}).sort();}
// Teste/Prova bate quando a semana tem uma sessão de teste (tags); as outras fases, com a classe.
function bateSem(s,ed){const w=SEMZ[s],p=propDe(s,ed);if(!w||!p)return null;if(p==='Teste/Prova')return (w.testes||0)>0;return w.classe?p===w.classe:null;}
function bateTxt(p,c){if(!p||!c||p==='Teste/Prova')return '<span class="s">–</span>';return p===c?'<span class="ok">✓ bate</span>':'<span class="no">✗</span>';}
const bateSemTxt=b=>b===null?'<span class="s">–</span>':b?'<span class="ok">✓ bate</span>':'<span class="no">✗</span>';
const fcor=x=>x?'<b style="color:'+(FPCOR[x]||'#8b949e')+'">'+x+'</b>':'<span class="s">–</span>';
function renderPer(){
 const el=document.getElementById('vistaPer');if(!el)return;
 const ed=PER_ED||FP.fases,sujo=perSujo(),a=FP.atual;
 let h='<div class="per"><p>Fase proposta desta semana: '+(a?fcor(a.fase)+' <span class="s">desde '+dtc(a.seg)+'</span>':'<span class="s">nenhuma</span>')+
  ' <span class="s">· escolhe-se no Calendário; as datas corrigem-se aqui, e o que gravares aqui vale também no Calendário.</span></p>';
 h+='<h2>Fases propostas</h2>';
 if(!FP.fases.length&&!PER_ED){
  h+='<p class="s">Ainda não há fases propostas.</p><div class="acoes"><button type="button" class="bt pri" id="perImp">Importar o plano ('+FP.plano+' fases, 2022–2026)</button><button type="button" class="bt" id="perNova">+ Fase nova</button></div>';
 }else{
  const ks=ed.map(x=>x.seg),lst=ed.slice().reverse(),vis=PER_TODAS?lst:lst.slice(0,8),orig={};FP.fases.forEach(x=>{orig[x.seg]=x.fase;});
  h+='<div class="tw bl"><table><thead><tr><th>Fase</th><th>Início</th><th>Fim</th><th class="n">Semanas</th><th></th></tr></thead><tbody>';
  vis.forEach(x=>{const i=ks.indexOf(x.seg),nx=ks[i+1],fim=nx?dMais(nx,-1):null;
   const n=Math.max(1,Math.round(((nx?new Date(nx):new Date(dMais(FP.semana||x.seg,7)))-new Date(x.seg))/6048e5));
   h+='<tr'+(orig[x.seg]!==x.fase?' class="mud"':'')+'><td><select data-pf="'+x.seg+'" aria-label="Fase">'+FPS.map(f=>'<option'+(f===x.fase?' selected':'')+'>'+f+'</option>').join('')+'</select></td>'+
    '<td><input type="date" data-pi="'+x.seg+'" value="'+x.seg+'" aria-label="Início"></td>'+
    '<td>'+(fim?'<input type="date" data-pe="'+nx+'" value="'+fim+'" aria-label="Fim">':'<span class="s">em aberto</span>')+'</td><td class="n">'+n+'</td>'+
    '<td><button type="button" class="lk" data-pd="'+x.seg+'">Apagar</button></td></tr>';});
  if(lst.length>8)h+='<tr><td colspan="5"><button type="button" class="lk" id="perTodas">'+(PER_TODAS?'Mostrar só as 8 mais recentes':'Mostrar as '+lst.length+' fases')+'</button></td></tr>';
  h+='</tbody></table></div><div class="acoes"><button type="button" class="bt" id="perNova">+ Fase nova</button><button type="button" class="bt pri" id="perGravar"'+(sujo?'':' disabled')+'>Gravar</button>'+
   (sujo?'<button type="button" class="lk" id="perDesf">Desfazer alterações</button><span class="err">Alterações por gravar</span><span class="s">(a comparação abaixo já as mostra)</span>':'<span class="s">Tudo gravado na base de dados</span>')+'</div>';
 }
 if(PER_MSG)h+='<p class="err" role="alert">'+esc(PER_MSG)+(PER_MSG.indexOf('Recarrega')>=0?' <button type="button" class="lk" id="perRec">Recarregar (perde as alterações)</button>':'')+'</p>';
 // comparação
 let n=0,ok=0,nm=0,okm=0,rows='',ano=null;
 Object.keys(SEMZ).forEach(s=>{const b=bateSem(s,ed);if(b!==null){n++;if(b)ok++;}});
 MESZ.slice().reverse().forEach(m=>{
  const ss=semanasDoMes(m);if(!ss.length)return;
  const ps=[...new Set(ss.map(s=>propDe(s,ed)).filter(Boolean))],pm=ps.length===1?ps[0]:null;
  if(pm&&pm!=='Teste/Prova'&&m.fase){nm++;if(pm===m.fase)okm++;}
  const bs=ss.filter(s=>bateSem(s,ed)!==null),bo=bs.filter(s=>bateSem(s,ed)).length;
  if(m.ano!==ano){ano=m.ano;rows+='<tr><th colspan="5" style="color:#e6e6e6;font-size:13px;padding-top:14px">'+ano+'</th></tr>';}
  const k=m.ano+'-'+m.mes,ab=PER_ABERTO.has(k);
  rows+='<tr class="pm" data-k="'+k+'" tabindex="0" aria-expanded="'+ab+'"><td>'+(ab?'▾ ':'▸ ')+MESES_L[m.mes-1]+'</td><td>'+(ps.length>1?ps.map(fcor).join(' → '):fcor(pm))+'</td><td>'+fcor(m.fase)+'</td><td>'+(ps.length>1?'<span class="s">misto</span>':bateTxt(pm,m.fase))+'</td><td>'+(bs.length?bo+' de '+bs.length:'<span class="s">–</span>')+'</td></tr>';
  if(ab)ss.slice().reverse().forEach(s=>{const w=SEMZ[s],p=propDe(s,ed),ini=ed.some(x=>x.seg===s);
   const aj=w.classe&&w.classe_carga&&w.classe!==w.classe_carga?'pela carga '+w.classe_carga+'; '+w.moderadas+' RPE 5–7, '+w.sit_hiit+' SIT/HIIT':'';
   rows+='<tr class="ps"><td>'+dtc(s)+'</td><td>'+fcor(p)+(ini?' <span class="s">início da fase</span>':'')+'</td><td>'+fcor(w.classe)+(w.estado==='em curso'?' <span class="s">em curso</span>':'')+(w.testes?' <span class="tb">teste</span>':'')+'</td><td>'+bateSemTxt(bateSem(s,ed))+'</td><td class="s">'+aj+'</td></tr>';});
 });
 h+='<h2>Proposta × feita</h2><div class="kpi"><div><b>'+(n?Math.round(100*ok/n):0)+' %</b><span>semanas em que a feita bate com a proposta ('+ok+' de '+n+')</span></div><div><b>'+(nm?Math.round(100*okm/nm):0)+' %</b><span>meses que batem ('+okm+' de '+nm+')</span></div></div>'+
  '<div class="tw"><table><thead><tr><th>Mês</th><th>Proposta</th><th>Feita (fase do mês)</th><th>Bate?</th><th>Semanas que batem</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
  '<p class="s">A fase proposta não muda a classificação: só compara. Semana proposta como Teste/Prova bate quando tem uma sessão de teste (tags Moxy, VST, VT1, test, 5min, 2km…; SFT não conta). As sessões de teste não contam como SIT/HIIT nem como RPE 5–7. Um mês com mais de uma fase proposta fica «misto».</p></div>';
 el.innerHTML=h;
 const edit=()=>{if(PER_ED===null)PER_ED=FP.fases.map(x=>Object.assign({},x));return PER_ED;};
 const ordena=()=>{PER_ED.sort((a,b)=>a.seg<b.seg?-1:1);};
 const mover=(de,para)=>{para=dSeg(para);if(para===de)return;const e=edit();if(e.some(x=>x.seg===para)){PER_MSG='Já há uma fase a começar na semana de '+dtc(para)+'.';return;}
  e.find(x=>x.seg===de).seg=para;ordena();};
 el.querySelectorAll('[data-pf]').forEach(s=>s.onchange=()=>{edit().find(x=>x.seg===s.dataset.pf).fase=s.value;PER_MSG='';renderPer();});
 el.querySelectorAll('[data-pi]').forEach(s=>s.onchange=()=>{PER_MSG='';if(s.value)mover(s.dataset.pi,s.value);renderPer();});
 el.querySelectorAll('[data-pe]').forEach(s=>s.onchange=()=>{PER_MSG='';if(s.value)mover(s.dataset.pe,dMais(s.value,1));renderPer();});
 el.querySelectorAll('[data-pd]').forEach(b=>b.onclick=()=>{PER_ED=edit().filter(x=>x.seg!==b.dataset.pd);PER_MSG='';renderPer();});
 el.querySelectorAll('tr.pm').forEach(t=>{const tg=()=>{const k=t.dataset.k;PER_ABERTO.has(k)?PER_ABERTO.delete(k):PER_ABERTO.add(k);renderPer();};
  t.onclick=tg;t.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();tg();}};});
 const by=id=>document.getElementById(id);
 if(by('perTodas'))by('perTodas').onclick=()=>{PER_TODAS=!PER_TODAS;renderPer();};
 if(by('perNova'))by('perNova').onclick=()=>{const e=edit();let k=FP.semana||dSeg(new Date().toISOString().slice(0,10));while(e.some(x=>x.seg===k))k=dMais(k,7);e.push({seg:k,fase:'Base'});ordena();renderPer();};
 if(by('perDesf'))by('perDesf').onclick=()=>{PER_ED=null;PER_MSG='';renderPer();};
 if(by('perRec'))by('perRec').onclick=()=>{PER_MSG='';carregarFases();};
 if(by('perGravar'))by('perGravar').onclick=async function(){this.disabled=true;
  try{await postFases('gravar',{fases:PER_ED,versao:FP.versao});PER_ED=null;PER_MSG='';renderFaseProp();renderPer();}
  catch(e){PER_MSG=e.message;renderPer();}};
 if(by('perImp'))by('perImp').onclick=async function(){this.disabled=true;
  try{await postFases('importar');PER_MSG='';renderFaseProp();renderPer();}catch(e){PER_MSG=e.message;renderPer();}};
}
if(typeof window!=='undefined')window.addEventListener('beforeunload',e=>{if(perSujo()){e.preventDefault();e.returnValue='';}});
async function load(){
 buildHead();
 const pf=carregarFases(true);
 const d=await fetch('/api/atividades').then(r=>r.json());
 await pf;
 if(d.error){document.getElementById('sub').textContent='Erro: '+d.error;
  document.getElementById('semanas').innerHTML='<p class="sub">Não foi possível carregar as atividades.</p>';return;}
 data=d.activities||[];CORES=d.cores||{};CIC=d.ciclicos||[];
 SEMZ={};(d.semanas||[]).forEach(w=>{SEMZ[w.seg]=w;});MESZ=d.meses||[];
 avisoZonas(d.zonas_faltam||0);
 const datas=data.map(r=>r.date).filter(Boolean).sort();
 document.getElementById('sub').textContent=
  data.length+' sessões de '+(datas[0]||'?')+' a '+(datas[datas.length-1]||'?')+
  ' - clica numa atividade para ver o detalhe';
 const types=Array.from(new Set(data.map(r=>r.type))).sort();
 document.getElementById('typeFilter').innerHTML='<option value="">Todos os tipos</option>'+
  types.map(t=>'<option>'+esc(t)+'</option>').join('');
 const tags=d.tags||[];
 const selTag=document.getElementById('tagFilter');
 if(tags.length){
  selTag.innerHTML='<option value="">Todas as tags ('+tags.length+')</option>'+
   tags.map(t=>'<option>'+esc(t)+'</option>').join('');
 } else {
  selTag.innerHTML='<option value="">Sem tags</option>';
  selTag.disabled=true;
 }
 render();
}
function exportarCsv(){
 const msg=document.getElementById('msgCsv');
 const rows=filtrados();
 if(!rows.length){msg.textContent='Nenhuma atividade corresponde aos filtros.';return;}
 msg.textContent='A gerar CSV ('+rows.length+')...';
 fetch('/api/atividades/export.csv',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({ids:rows.map(r=>r.id)})})
  .then(function(res){
   if(!res.ok)return res.json().then(function(j){throw new Error(j.mensagem||j.erro||('HTTP '+res.status));});
   const m=/filename="([^"]+)"/.exec(res.headers.get('Content-Disposition')||'');
   const nome=m?m[1]:'atividades.csv';
   return res.blob().then(function(b){return {b:b,nome:nome};});
  })
  .then(function(x){
   const u=URL.createObjectURL(x.b);const a=document.createElement('a');
   a.href=u;a.download=x.nome;document.body.appendChild(a);a.click();a.remove();
   setTimeout(function(){URL.revokeObjectURL(u);},1000);
   msg.textContent=rows.length+' atividades exportadas';})
  .catch(function(e){msg.textContent='Erro: '+e.message;});
}
document.getElementById('btnCsv').onclick=exportarCsv;
function exportarPacote(){
 const msg=document.getElementById('msgCsv');
 const rows=filtrados();
 if(!rows.length){msg.textContent='Nenhuma atividade corresponde aos filtros.';return;}
 const filtros={search:document.getElementById('search').value,
   typeFilter:document.getElementById('typeFilter').value,
   tagFilter:document.getElementById('tagFilter').value,
   dtDe:document.getElementById('dtDe').value,dtAte:document.getElementById('dtAte').value};
 msg.textContent='A gerar pacote ('+rows.length+' atividades)...';
 fetch('/api/atividades/export.zip',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({ids:rows.map(r=>r.id),filtros:filtros})})
  .then(function(res){
   if(!res.ok)return res.json().then(function(j){throw new Error(j.mensagem||j.erro||('HTTP '+res.status));});
   const m=/filename="([^"]+)"/.exec(res.headers.get('Content-Disposition')||'');
   const nome=m?m[1]:'pacote_atividades.zip';
   const erros=res.headers.get('X-Erros-Leitura')||'0';
   const semS=res.headers.get('X-Sem-Streams')||'0';
   return res.blob().then(function(b){return {b:b,nome:nome,erros:erros,semS:semS};});
  })
  .then(function(x){
   const u=URL.createObjectURL(x.b);const a=document.createElement('a');
   a.href=u;a.download=x.nome;document.body.appendChild(a);a.click();a.remove();
   setTimeout(function(){URL.revokeObjectURL(u);},1000);
   msg.textContent=rows.length+' atividades exportadas; sem streams locais: '+x.semS+'; erros de leitura: '+x.erros+'. Streams locais estão reduzidos a até 1500 pontos, sem tempo e sem unidades (ver manifest.json).';})
  .catch(function(e){msg.textContent='Erro: '+e.message;});
}
document.getElementById('btnPacote').onclick=exportarPacote;
['search','dtDe','dtAte'].forEach(id=>document.getElementById(id).oninput=render);
['typeFilter','tagFilter'].forEach(id=>document.getElementById(id).onchange=render);
document.getElementById('vCal').onclick=function(){mudarVista('cal');};
document.getElementById('vTab').onclick=function(){mudarVista('tab');};
document.getElementById('vMes').onclick=function(){mudarVista('mes');};
document.getElementById('vAno').onclick=function(){mudarVista('ano');};
document.getElementById('vPer').onclick=function(){mudarVista('per');};
document.getElementById('btnMais').onclick=function(){N_SEM+=8;renderCal();};
document.getElementById('escala').innerHTML='RPE'+[1,2,3,4,5,6,7,8,9,10].map(function(k){
 return '<span class="sw" style="background:'+RPE_BG[k]+'">'+k+'</span>'+(RPE_TXT[k]?'<span>'+RPE_TXT[k]+'</span>':'');}).join('')+
 '<span class="sw" style="background:#1c2128;border:1px dashed #484f58;color:#8b949e">–</span><span>sem RPE</span>';
load();
"""


def render():
    return page('Atividades', SLUG, BODY, JS)
