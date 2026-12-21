"""hrv_do_fit e fit_original: lê os RR do "Log HRV" de um FIT feito à mão."""
import io
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import garmin_client as gc


def _crc(dados):
    tab = [0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
           0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400]
    crc = 0
    for b in dados:
        t = tab[crc & 0xF]; crc = (crc >> 4) & 0x0FFF; crc = crc ^ t ^ tab[b & 0xF]
        t = tab[crc & 0xF]; crc = (crc >> 4) & 0x0FFF; crc = crc ^ t ^ tab[(b >> 4) & 0xF]
    return crc


def _defn(local, glob, campos):
    out = struct.pack('<BBBHB', 0x40 | local, 0, 0, glob, len(campos))
    for num, tam, base in campos:
        out += struct.pack('<BBB', num, tam, base)
    return out


def fit_com_rr(rr_ms, timer_s, com_cinta=True):
    """FIT mínimo: file_id, device_info (cinta ANT+), hrv (5 RR por mensagem)
    e session com total_timer_time."""
    corpo = _defn(0, 0, [(0, 1, 0x00), (1, 2, 0x84), (2, 2, 0x84)])
    corpo += struct.pack('<BBHH', 0, 4, 1, 3906)               # activity, garmin
    if com_cinta:
        # source_type=antplus (1) e device_type=120 (heart_rate)
        corpo += _defn(1, 23, [(25, 1, 0x00), (1, 1, 0x02), (2, 2, 0x84)])
        corpo += struct.pack('<BBBH', 1, 1, 120, 1)
    corpo += _defn(2, 78, [(0, 10, 0x84)])
    for i in range(0, len(rr_ms), 5):
        bloco = (rr_ms[i:i + 5] + [0xFFFF] * 5)[:5]
        corpo += struct.pack('<B5H', 2, *bloco)
    corpo += _defn(3, 18, [(8, 4, 0x86)])
    corpo += struct.pack('<BI', 3, int(timer_s * 1000))
    cab = struct.pack('<BBHI4s', 14, 0x20, 2100, len(corpo), b'.FIT')
    cab += struct.pack('<H', _crc(cab))
    f = cab + corpo
    return f + struct.pack('<H', _crc(f))


def test_le_rr_do_log_hrv():
    rr = [1000, 980, 1020, 1000, 990] * 24      # 120 batidas, ~2 min
    r = gc.hrv_do_fit(fit_com_rr(rr, 120))
    assert r['erros_fit'] == []
    assert r['mensagens_hrv'] == 24
    assert r['rr_validos'] == 120
    assert r['fc_media_rr'] == 60
    assert 15 < r['rmssd_ms'] < 35
    assert r['duracao_min'] == 2.0
    assert 95 < r['cobertura_pct'] <= 100
    assert r['sensores_fc'] and r['sensores_fc'][0]['tipo'] == 'heart_rate'


def test_fit_sem_log_hrv():
    r = gc.hrv_do_fit(fit_com_rr([], 600, com_cinta=False))
    assert r['mensagens_hrv'] == 0 and r['rr_validos'] == 0
    assert 'rmssd_ms' not in r and r['sensores_fc'] == []


def test_fit_original_tira_do_zip(monkeypatch):
    f = fit_com_rr([1000] * 10, 10)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('123_ACTIVITY.fit', f)
    monkeypatch.setattr(gc, '_get_bin', lambda path: buf.getvalue())
    assert gc.fit_original(123) == f


def test_fit_original_recusa_id_estranho():
    try:
        gc.fit_original('12/../x')
    except ValueError:
        return
    assert False


def test_inspecionar_fit_conta_mensagens():
    r = gc.inspecionar_fit(fit_com_rr([1000, 990] * 10, 20))
    assert r['fit'] is True
    assert r['mensagens'][0]['nome'] == 'hrv_mesgs' and r['mensagens'][0]['n'] == 4
    assert 'time' in r['mensagens'][0]['campos']
    assert 'hrv_mesgs' in r['exemplos']


def test_inspecionar_ficheiro_que_nao_e_fit():
    r = gc.inspecionar_fit(b'nao sou fit nenhum')
    assert r['fit'] is False and r['bytes'] == 18
