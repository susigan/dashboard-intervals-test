"""garmin_client: leitura dos campos, token e cache, com respostas falsas."""
import base64
import json
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import garmin_client as gc


class Resp:
    def __init__(self, status, corpo=None, texto=''):
        self.status_code = status
        self._corpo = corpo
        self.text = texto
        self.content = (json.dumps(corpo).encode() if corpo is not None
                        else texto.encode())

    def json(self):
        return self._corpo


def _jwt(seg):
    c = base64.urlsafe_b64encode(json.dumps(
        {'iat': 1000, 'exp': 1000 + seg}).encode()).decode().rstrip('=')
    return 'aaa.' + c + '.bbb'


def _limpar(monkeypatch):
    gc._token.update(valor=None, ate=0.0)
    gc._cache_dias.clear()
    monkeypatch.setenv('GARMIN_PERSONAL_API_KEY', 'segredo-de-teste')


def test_sono_aceita_dto_directo_e_embrulhado():
    assert gc.sono_horas({'sleepTimeSeconds': 27000}) == 7.5
    assert gc.sono_horas({'dailySleepDTO': {'sleepTimeSeconds': 27000}}) == 7.5
    assert gc.sono_horas({'sleepTimeSeconds': None}) is None
    assert gc.sono_horas(None) is None


def test_fc_repouso_fora_do_limite_fica_vazia():
    assert gc.fc_repouso({'restingHeartRate': 46}) == 46
    assert gc.fc_repouso({'restingHeartRate': 0}) is None
    assert gc.fc_repouso({}) is None


def test_validade_do_token_no_maximo_24h():
    assert gc._validade(_jwt(3600)) == 3600
    assert gc._validade(_jwt(10 * 24 * 3600)) == 24 * 3600
    assert gc._validade('nao-e-jwt') == 24 * 3600


def test_dia_le_os_dois_campos_e_guarda_dias_passados(monkeypatch):
    _limpar(monkeypatch)
    chamadas = []

    def post(url, **kw):
        assert kw['headers']['Authorization'] == 'ApiKey segredo-de-teste'
        return Resp(200, texto=_jwt(3600))

    def get(url, params=None, **kw):
        chamadas.append(url)
        assert kw['headers']['Authorization'].startswith('Bearer aaa.')
        if url.endswith(gc.SONO_PATH):
            return Resp(200, {'sleepTimeSeconds': 25200})
        return Resp(200, {'restingHeartRate': 47})

    monkeypatch.setattr(gc.requests, 'post', post)
    monkeypatch.setattr(gc.requests, 'get', get)
    r = gc.dia('2026-12-01')
    assert (r['sono_h'], r['rhr'], r['erros']) == (7.0, 47, {})
    gc.dia('2026-12-01')
    assert len(chamadas) == 2          # o segundo pedido veio da cache


def test_chave_rejeitada_nao_aparece_no_erro(monkeypatch):
    _limpar(monkeypatch)
    monkeypatch.setattr(gc.requests, 'post', lambda url, **kw: Resp(401))
    r = gc.dia('2026-12-01')
    assert r['sono_h'] is None and 'token' in r['erros']['sono_h']
    assert 'segredo' not in json.dumps(r)


def test_401_nos_dados_pede_token_novo_uma_vez(monkeypatch):
    _limpar(monkeypatch)
    tokens = []
    monkeypatch.setattr(gc.requests, 'post',
                        lambda url, **kw: tokens.append(1) or Resp(200, texto=_jwt(3600)))
    estados = iter([401, 200])
    monkeypatch.setattr(gc.requests, 'get',
                        lambda url, **kw: Resp(next(estados), {'restingHeartRate': 50}))
    assert gc.fc_repouso(gc._get(gc.RESUMO_PATH, {})) == 50
    assert len(tokens) == 2


def test_calorias_le_resumo_e_registo_de_comida(monkeypatch):
    _limpar(monkeypatch)
    monkeypatch.setattr(gc.requests, 'post', lambda url, **kw: Resp(200, texto=_jwt(3600)))

    def get(url, params=None, **kw):
        if '/nutrition-service/' in url:
            return Resp(200, {'dailyNutritionContent': {'calories': 2231, 'carbs': 272,
                                                        'protein': 190, 'fat': 37}})
        return Resp(200, {'totalKilocalories': 3190, 'activeKilocalories': 1100,
                          'bmrKilocalories': 2090, 'consumedKilocalories': 0})

    monkeypatch.setattr(gc.requests, 'get', get)
    r = gc.calorias('2026-08-31')
    assert (r['total'], r['ativa'], r['bmr']) == (3190, 1100, 2090)
    assert r['consumidas'] is None                       # 0 = nada registado
    assert (r['comida_kcal'], r['comida_carb'], r['comida_ptn'], r['comida_fat']) == (2231, 272, 190, 37)


def test_calorias_sem_registo_de_comida_nao_estraga_o_resto(monkeypatch):
    _limpar(monkeypatch)
    monkeypatch.setattr(gc.requests, 'post', lambda url, **kw: Resp(200, texto=_jwt(3600)))
    monkeypatch.setattr(gc.requests, 'get', lambda url, **kw: Resp(500) if '/nutrition-service/' in url
                        else Resp(200, {'totalKilocalories': 2800}))
    r = gc.calorias('2026-08-31')
    assert r['total'] == 2800 and 'nutricao' in r['erros'] and 'resumo' not in r['erros']


def test_dia_tira_gasto_e_consumidas_do_mesmo_resumo(monkeypatch):
    _limpar(monkeypatch)
    pedidos = []
    monkeypatch.setattr(gc.requests, 'post', lambda url, **kw: Resp(200, texto=_jwt(3600)))

    def get(url, params=None, **kw):
        pedidos.append(url)
        if url.endswith(gc.SONO_PATH):
            return Resp(200, {'sleepTimeSeconds': 25200})
        return Resp(200, {'restingHeartRate': 47, 'totalKilocalories': 3190,
                          'consumedKilocalories': 0})

    monkeypatch.setattr(gc.requests, 'get', get)
    r = gc.dia('2026-08-31')
    assert (r['rhr'], r['gasto'], r['consumidas']) == (47, 3190, None)
    assert len(pedidos) == 2


def test_hrv_intradia_resume_noite_e_stress(monkeypatch):
    _limpar(monkeypatch)
    hrv = {'hrvSummary': {'lastNightAvg': 48, 'weeklyAvg': 50, 'status': 'BALANCED'},
           'hrvReadings': [{'hrvValue': 40 + i, 'readingTimeLocal':
                            f'2026-12-18T0{1 + i // 12}:{(i % 12) * 5:02d}:00.0'}
                           for i in range(24)]}
    t0 = 1797552000000  # ms
    stress = {'stressValuesArray': [[t0 + i * 180000, -1 if i == 5 else 20]
                                    for i in range(480)]}

    def falso_get(path, params):
        return hrv if 'hrv-service' in path else stress
    monkeypatch.setattr(gc, '_get', falso_get)
    r = gc.hrv_intradia('2026-12-18')
    assert r['erros'] == {}
    assert r['hrv_resumo']['lastNightAvg'] == 48
    assert r['hrv_leituras']['n'] == 24
    assert r['hrv_leituras']['passo_min'] == 5
    assert r['hrv_leituras']['inicio'] == '2026-12-18 01:00'
    assert r['stress_24h']['n'] == 479          # o -1 (sem dado) fica de fora
    assert r['stress_24h']['passo_min'] == 3
    assert r['stress_24h']['horas_cobertas'] == 23.9


def test_hrv_intradia_erro_num_nao_tapa_o_outro(monkeypatch):
    _limpar(monkeypatch)

    def falso_get(path, params):
        if 'dailyStress' in path:
            raise gc.GarminErro(path + ': HTTP 403')
        return None   # 204: sem HRV nesse dia
    monkeypatch.setattr(gc, '_get', falso_get)
    r = gc.hrv_intradia('2026-12-18')
    assert r['hrv_leituras'] == {'n': 0}
    assert 'HTTP 403' in r['erros']['stress']
