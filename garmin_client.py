"""Garmin Connect Personal API: horas de sono e FC de repouso de um dia.

A Personal API é a forma oficial de ler os TEUS dados do Garmin, com uma
chave criada em Garmin Connect (página Personal API Key). Sem password.

  GARMIN_PERSONAL_API_KEY   a chave (variável de ambiente no Railway)

A chave troca-se por um token (um JWT em texto) que vale até 24 h; os
pedidos de dados levam esse token como Bearer. Os caminhos e os nomes dos
campos são os que o garmin-intervals-bridge mediu (docs/PERSONAL_API.md).

A chave nunca entra em mensagens de erro nem em respostas.
"""

import os
import time
import base64
import json

import requests

ROOT = 'https://personal.connectapi.garmin.com'
TOKEN_PATH = '/personalapitoken-service/personal-api/personal-api-key/token'
SONO_PATH = '/sleep-service/sleep/dailySleep'
RESUMO_PATH = '/usersummary-service/usersummary/daily'
NUTRICAO_PATH = '/nutrition-service/food/logs/{}'
HRV_PATH = '/hrv-service/hrv/{}'
STRESS_PATH = '/wellness-service/wellness/dailyStress/{}'
ATIVIDADES_PATH = '/activitylist-service/activities/search/activities'
FIT_PATH = '/download-service/files/activity/{}'

_token = {'valor': None, 'ate': 0.0}
_cache_dias = {}   # dias passados não mudam: lê-se cada um uma vez


class GarminErro(Exception):
    pass


def tem_chave():
    return bool(os.getenv('GARMIN_PERSONAL_API_KEY', '').strip())


def _validade(jwt):
    """Segundos até o JWT expirar (no máximo 24 h). Sem verificar a assinatura:
    só serve para saber quando pedir outro."""
    try:
        corpo = jwt.split('.')[1]
        corpo += '=' * (-len(corpo) % 4)
        c = json.loads(base64.urlsafe_b64decode(corpo))
        if c.get('exp') and c.get('iat'):
            return min(int(c['exp']) - int(c['iat']), 24 * 3600)
    except Exception:
        pass
    return 24 * 3600


def _obter_token():
    if _token['valor'] and time.time() < _token['ate']:
        return _token['valor']
    chave = os.getenv('GARMIN_PERSONAL_API_KEY', '').strip()
    if not chave:
        raise GarminErro('GARMIN_PERSONAL_API_KEY não definida')
    r = requests.post(ROOT + TOKEN_PATH, timeout=20, allow_redirects=False,
                      headers={'Authorization': 'ApiKey ' + chave})
    if r.status_code != 200:
        raise GarminErro(f'token: HTTP {r.status_code}'
                         + (' (chave rejeitada ou expirada)'
                            if r.status_code in (400, 401) else ''))
    txt = r.text.strip()
    if txt.startswith('{'):   # se um dia vier em JSON
        txt = (json.loads(txt).get('access_token') or '').strip()
    if txt.count('.') != 2:
        raise GarminErro('token: resposta inesperada')
    _token['valor'] = txt
    _token['ate'] = time.time() + _validade(txt) - 300
    return txt


def _get(path, params):
    for tentativa in (1, 2):
        r = requests.get(ROOT + path, params=params, timeout=20,
                         allow_redirects=False,
                         headers={'Authorization': 'Bearer ' + _obter_token()})
        if r.status_code == 401 and tentativa == 1:
            _token['valor'] = None      # token caducou: pede outro, uma vez
            continue
        if r.status_code == 204:
            return None
        if r.status_code != 200:
            raise GarminErro(f'{path}: HTTP {r.status_code}')
        return r.json() if r.content else None
    raise GarminErro(f'{path}: HTTP 401')


def sono_horas(payload):
    """Horas dormidas. A Personal API devolve o DTO directo; o login
    normal embrulha-o em dailySleepDTO. Aceitam-se os dois."""
    if not isinstance(payload, dict):
        return None
    dto = payload.get('dailySleepDTO', payload)
    s = dto.get('sleepTimeSeconds') if isinstance(dto, dict) else None
    if isinstance(s, (int, float)) and 0 < s <= 86400:
        return round(s / 3600, 2)
    return None


def fc_repouso(payload):
    if not isinstance(payload, dict):
        return None
    v = payload.get('restingHeartRate')
    return v if isinstance(v, (int, float)) and 25 <= v <= 120 else None


def dia(data_iso):
    """{'data', 'sono_h', 'rhr', 'gasto', 'consumidas', 'erros'} de um dia.

    O sono do dia D é a noite que acaba na manhã de D. Do resumo diário (um
    só pedido) saem a FC de repouso, o gasto total do dia (BMR + activo, o
    "Net" da folha) e as calorias consumidas (as do MyFitnessPal, quando
    está ligado ao Garmin; as macros não passam). No próprio dia tudo isto
    é provisório, por isso o dia de hoje não fica em cache."""
    if data_iso in _cache_dias:
        return _cache_dias[data_iso]
    out = {'data': data_iso, 'sono_h': None, 'rhr': None, 'gasto': None,
           'consumidas': None, 'erros': {}}
    try:
        out['sono_h'] = sono_horas(_get(SONO_PATH, {'date': data_iso}))
    except GarminErro as e:
        out['erros']['sono_h'] = str(e)
    except requests.RequestException as e:
        out['erros']['sono_h'] = type(e).__name__
    try:
        st = _get(RESUMO_PATH, {'calendarDate': data_iso})
        out['rhr'] = fc_repouso(st)
        st = st if isinstance(st, dict) else {}
        out['gasto'] = _num(st.get('totalKilocalories'), 500, 15000)
        # 0 = nada registado, não uma refeição de zero calorias
        out['consumidas'] = _num(st.get('consumedKilocalories'), 1, 20000)
    except GarminErro as e:
        out['erros']['resumo'] = str(e)
    except requests.RequestException as e:
        out['erros']['resumo'] = type(e).__name__
    if not out['erros'] and data_iso < time.strftime('%Y-%m-%d'):
        _cache_dias[data_iso] = out
    return out


def _num(v, lo, hi):
    return v if isinstance(v, (int, float)) and lo <= v <= hi else None


def calorias(data_iso):
    """Calorias do dia: gasto (resumo diário) e o que comeste (registo de
    comida do Garmin, onde entra o MyFitnessPal se estiver ligado).
    Só para diagnóstico: não fica em cache nem na base de dados."""
    out = {'data': data_iso, 'erros': {}}
    try:
        st = _get(RESUMO_PATH, {'calendarDate': data_iso}) or {}
        for k, campo in (('total', 'totalKilocalories'),
                         ('ativa', 'activeKilocalories'),
                         ('bmr', 'bmrKilocalories'),
                         ('consumidas', 'consumedKilocalories'),
                         ('passos', 'totalSteps')):
            out[k] = _num(st.get(campo), 1, 100000)
    except (GarminErro, requests.RequestException) as e:
        out['erros']['resumo'] = str(e) if isinstance(e, GarminErro) else type(e).__name__
    try:
        nu = _get(NUTRICAO_PATH.format(data_iso), {}) or {}
        c = nu.get('dailyNutritionContent') or {}
        out['comida_kcal'] = _num(c.get('calories'), 1, 20000)
        out['comida_carb'] = _num(c.get('carbs'), 0.1, 3000)
        out['comida_ptn'] = _num(c.get('protein'), 0.1, 1500)
        out['comida_fat'] = _num(c.get('fat'), 0.1, 1000)
    except (GarminErro, requests.RequestException) as e:
        out['erros']['nutricao'] = str(e) if isinstance(e, GarminErro) else type(e).__name__
    return out


def _resumo_serie(pontos):
    """pontos: [(datetime, valor)] por ordem. Quantos, de quando a quando,
    de quantos em quantos minutos e os valores (mín, mediana, máx)."""
    import statistics as st
    if not pontos:
        return {'n': 0}
    pontos.sort()
    passos = [(b[0] - a[0]).total_seconds() / 60
              for a, b in zip(pontos, pontos[1:])]
    vals = [v for _, v in pontos]
    ini, fim = pontos[0][0], pontos[-1][0]
    return {'n': len(pontos),
            'inicio': ini.strftime('%Y-%m-%d %H:%M'),
            'fim': fim.strftime('%Y-%m-%d %H:%M'),
            'horas_cobertas': round((fim - ini).total_seconds() / 3600, 1),
            'passo_min': round(st.median(passos), 1) if passos else None,
            'min': min(vals), 'mediana': st.median(vals), 'max': max(vals)}


def hrv_intradia(data_iso):
    """Que HRV o Garmin dá para um dia, e com que resolução. Só diagnóstico.

    hrv: o rMSSD da noite (o "HRV Status"), em leituras de alguns minutos.
    stress: o stress do dia todo, que o Garmin calcula a partir do HRV; não
    é rMSSD, mas é a única série de 24 h que costuma existir. A Personal
    API pode não o dar (fica o erro)."""
    from datetime import datetime, timezone
    out = {'data': data_iso, 'erros': {}}
    try:
        h = _get(HRV_PATH.format(data_iso), {}) or {}
        s = h.get('hrvSummary') or {}
        out['hrv_resumo'] = {k: s.get(k) for k in
                             ('lastNightAvg', 'lastNight5MinHigh', 'weeklyAvg',
                              'status', 'baseline')}
        pts = []
        for r in h.get('hrvReadings') or []:
            v, t = r.get('hrvValue'), r.get('readingTimeLocal') or r.get('readingTimeGMT')
            if isinstance(v, (int, float)) and t:
                try:
                    pts.append((datetime.fromisoformat(t[:19]), v))
                except ValueError:
                    pass
        out['hrv_leituras'] = _resumo_serie(pts)
        out['hrv_campos'] = sorted(h.keys())
    except (GarminErro, requests.RequestException) as e:
        out['erros']['hrv'] = str(e) if isinstance(e, GarminErro) else type(e).__name__
    try:
        sr = _get(STRESS_PATH.format(data_iso), {}) or {}
        pts = []
        for par in sr.get('stressValuesArray') or []:
            if (isinstance(par, (list, tuple)) and len(par) >= 2
                    and isinstance(par[1], (int, float)) and par[1] >= 0):
                pts.append((datetime.fromtimestamp(par[0] / 1000, timezone.utc).replace(tzinfo=None), par[1]))
        out['stress_24h'] = _resumo_serie(pts)
        out['stress_24h']['fuso'] = 'GMT'
    except (GarminErro, requests.RequestException) as e:
        out['erros']['stress'] = str(e) if isinstance(e, GarminErro) else type(e).__name__
    return out


# ---------------------------------------------------------------------------
# "Log HRV" (Sistema > Gravação de dados): os intervalos RR de uma actividade
# vão para o FIT original, na mensagem 'hrv' (n.º 78 do perfil FIT oficial).
# O manual da Garmin diz que só grava durante uma actividade.

def _get_bin(path):
    for tentativa in (1, 2):
        r = requests.get(ROOT + path, timeout=60, allow_redirects=False,
                         headers={'Authorization': 'Bearer ' + _obter_token()})
        if r.status_code == 401 and tentativa == 1:
            _token['valor'] = None
            continue
        if r.status_code != 200:
            raise GarminErro(f'{path}: HTTP {r.status_code}')
        return r.content
    raise GarminErro(f'{path}: HTTP 401')


def atividades(inicio_iso, fim_iso, limite=20):
    """As últimas actividades entre duas datas (id, nome, tipo, início, duração)."""
    lst = _get(ATIVIDADES_PATH, {'start': 0, 'limit': limite,
                                 'startDate': inicio_iso, 'endDate': fim_iso})
    out = []
    for a in lst if isinstance(lst, list) else []:
        if isinstance(a, dict) and str(a.get('activityId', '')).isdecimal():
            out.append({'id': int(a['activityId']),
                        'nome': a.get('activityName'),
                        'tipo': (a.get('activityType') or {}).get('typeKey'),
                        'inicio': a.get('startTimeLocal'),
                        'duracao_min': round(a['duration'] / 60, 1)
                        if isinstance(a.get('duration'), (int, float)) else None})
    return out


def fit_original(activity_id):
    """Os bytes do FIT original de uma actividade (o Garmin manda um ZIP)."""
    import io
    import zipfile
    aid = str(activity_id)
    if not aid.isdecimal():
        raise ValueError('id da actividade tem de ser numérico')
    dados = _get_bin(FIT_PATH.format(aid))
    if dados[:2] == b'PK':
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            nomes = [n for n in z.namelist() if n.lower().endswith('.fit')]
            if not nomes:
                raise GarminErro('ZIP sem .fit')
            dados = z.read(nomes[0])
    if dados[8:12] != b'.FIT':
        raise GarminErro('a resposta não é um FIT')
    return dados


def hrv_do_fit(dados):
    """O que o FIT tem de HRV: os RR da mensagem 'hrv' (Log HRV), os
    beat_intervals e os hrv_value (rMSSD de 5 min), e que sensores de FC
    estavam ligados. Lido com o SDK oficial da Garmin."""
    import math
    from garmin_fit_sdk import Decoder, Stream
    msgs, erros = Decoder(Stream.from_byte_array(bytearray(dados))).read()
    rr = []
    for m in msgs.get('hrv_mesgs', []):
        t = m.get('time')
        for v in t if isinstance(t, (list, tuple)) else [t]:
            # 0xFFFF (65.535 s) marca "sem valor"
            if isinstance(v, (int, float)) and 0.25 <= v <= 2.5:
                rr.append(v)
    out = {'mensagens_hrv': len(msgs.get('hrv_mesgs', [])),
           'rr_validos': len(rr),
           'beat_intervals': len(msgs.get('beat_intervals_mesgs', [])),
           'hrv_value_5min': len(msgs.get('hrv_value_mesgs', [])),
           'erros_fit': [str(e) for e in erros][:3]}
    if rr:
        out['rr_soma_min'] = round(sum(rr) / 60, 1)
        out['fc_media_rr'] = round(60 / (sum(rr) / len(rr)))
        dif = [(b - a) * 1000 for a, b in zip(rr, rr[1:])
               if abs(b - a) <= 0.2 * a]          # tira ectópicos/artefactos
        if len(dif) > 10:
            out['rmssd_ms'] = round(math.sqrt(sum(d * d for d in dif) / len(dif)), 1)
        out['artefactos_pct'] = round(100 * (1 - (len(dif) + 1) / len(rr)), 1)
    ses = (msgs.get('session_mesgs') or [{}])[0]
    if isinstance(ses.get('total_timer_time'), (int, float)):
        out['duracao_min'] = round(ses['total_timer_time'] / 60, 1)
        if rr:
            out['cobertura_pct'] = round(100 * sum(rr) / ses['total_timer_time'], 1)
    sensores = []
    for d in msgs.get('device_info_mesgs', []):
        tipo = d.get('antplus_device_type') or d.get('ble_device_type') or d.get('device_type')
        if tipo in ('heart_rate', 120) or 'heart' in str(tipo):
            sensores.append({'tipo': str(tipo), 'fonte': str(d.get('source_type')),
                             'fabricante': str(d.get('manufacturer')),
                             'produto': d.get('product_name') or d.get('garmin_product') or d.get('product')})
    out['sensores_fc'] = sensores
    return out


def inspecionar_fit(dados):
    """Que mensagens tem um ficheiro do relógio (FIT ou não). Para descobrir
    o que as pastas GARMIN\\HSA, HRVStatus, Monitor, Metrics guardam.
    Conta todas as mensagens (as sem nome no perfil vêm como número), dá os
    campos de cada uma e 3 exemplos das que interessam ao HRV."""
    out = {'bytes': len(dados), 'cabecalho_hex': dados[:16].hex()}
    if len(dados) < 12 or dados[8:12] != b'.FIT':
        out['fit'] = False
        return out
    from garmin_fit_sdk import Decoder, Stream
    msgs, erros = Decoder(Stream.from_byte_array(bytearray(dados))).read(
        convert_datetimes_to_dates=False)
    out['fit'] = True
    out['erros_fit'] = [str(e) for e in erros][:3]
    resumo = {}
    for nome, lista in msgs.items():
        if not isinstance(lista, list):
            continue
        campos = set()
        for m in lista[:50]:
            if isinstance(m, dict):
                campos.update(str(k) for k in m.keys())
        resumo[str(nome)] = {'nome': str(nome), 'n': len(lista),
                             'campos': sorted(campos)[:40]}
    # lista (não dicionário): o jsonify do Flask reordena chaves
    out['mensagens'] = sorted(resumo.values(), key=lambda m: -m['n'])
    interesse = ('hrv', 'beat', 'bbi', 'stress', 'rr', 'respiration', 'monitoring',
                 'file_id', 'device_info')
    exemplos = {}
    for nome, lista in msgs.items():
        n = str(nome).lower()
        if isinstance(lista, list) and (n[:1].isdigit() or any(k in n for k in interesse)):
            exemplos[str(nome)] = [{str(k): (v if isinstance(v, (int, float, str, type(None)))
                                             else str(v)[:120]) for k, v in m.items()}
                                   for m in lista[:3] if isinstance(m, dict)]
    out['exemplos'] = exemplos
    return out
