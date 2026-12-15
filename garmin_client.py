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
