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
