"""Duas gravações em paralelo não podem recusar o upload ao Drive.

O servidor atende pedidos em threads. Com outra transação aberta, o
checkpoint TRUNCATE do WAL devolvia busy e o upload era recusado
("checkpoint WAL bloqueado"). Agora espera e tenta de novo.
"""
import os
import sqlite3
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
import drive_db_seguro as dbseg  # noqa: E402


def _base(tmp_path):
    p = str(tmp_path / 'b.db')
    cn = sqlite3.connect(p)
    cn.execute('PRAGMA journal_mode=WAL')
    cn.execute('CREATE TABLE t(x)')
    cn.executemany('INSERT INTO t VALUES(?)', [(i,) for i in range(200)])
    cn.commit()
    cn.close()
    return p


def _segurar(p, segundos, pronto):
    cn = sqlite3.connect(p, isolation_level=None)
    cn.execute('BEGIN')
    cn.execute('SELECT count(*) FROM t').fetchone()   # transação de leitura aberta
    cn.execute('INSERT INTO t VALUES(-1)')             # e de escrita
    pronto.set()
    time.sleep(segundos)
    cn.execute('COMMIT')
    cn.close()


def test_espera_pela_transacao_e_consolida(tmp_path):
    p = _base(tmp_path)
    pronto = threading.Event()
    th = threading.Thread(target=_segurar, args=(p, 2, pronto))
    th.start()
    pronto.wait(5)
    dbseg.consolidar_wal(p, espera_s=30)
    th.join()
    assert not os.path.exists(p + '-wal') or os.path.getsize(p + '-wal') == 0


def test_desiste_ao_fim_do_prazo(tmp_path):
    p = _base(tmp_path)
    pronto = threading.Event()
    th = threading.Thread(target=_segurar, args=(p, 4, pronto))
    th.start()
    pronto.wait(5)
    with pytest.raises(RuntimeError, match='bloqueado'):
        dbseg.consolidar_wal(p, espera_s=0)
    th.join()


def test_lock_de_escrita_e_reentrante():
    import drive_db_moxy_vst as mv
    with mv.ESCRITA:
        assert mv.ESCRITA.acquire(timeout=1)   # o mesmo pedido pode chamar upload()
        mv.ESCRITA.release()
