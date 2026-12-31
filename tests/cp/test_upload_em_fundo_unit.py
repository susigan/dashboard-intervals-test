"""O upload do perfil para o Drive corre numa thread e junta pedidos."""
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
import drive_db_perfil as ddp  # noqa: E402


class TestUploadEmFundo(unittest.TestCase):

    def test_junta_pedidos_durante_um_upload(self):
        solta = threading.Event()
        chamadas = []

        def lento():
            chamadas.append(1)
            solta.wait(2)
            return True, 'ok'
        with mock.patch.object(ddp, 'upload', side_effect=lento):
            t0 = time.monotonic()
            self.assertIn('segundo plano', ddp.upload_em_fundo())
            self.assertLess(time.monotonic() - t0, 0.5)   # nao espera pelo upload
            ddp.upload_em_fundo()
            ddp.upload_em_fundo()
            solta.set()
            for _ in range(50):
                if not ddp._UPLOAD['a_correr']:
                    break
                time.sleep(0.05)
        self.assertEqual(len(chamadas), 2)   # o primeiro e um so' para os outros dois
        self.assertEqual(ddp._UPLOAD['ultimo'], (True, 'ok'))


if __name__ == '__main__':
    unittest.main()
