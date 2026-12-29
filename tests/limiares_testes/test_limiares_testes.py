"""Zonas pelos testes Moxy x VST: cortes, tempos por zona e intervalo mais duro."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import limiares_testes as lt   # noqa: E402

BIKE = lt.LIMIARES['Bike']


class TestZona(unittest.TestCase):
    def test_cortes_no_fundo_do_bp1_e_do_bp2(self):
        z = lambda w: lt.zona(w, BIKE['bp1_w'], BIKE['bp2_w'])
        self.assertEqual([z(179), z(180), z(231), z(232), z(300)], [0, 1, 1, 2, 2])
        self.assertIsNone(z(None))
        self.assertIsNone(z(0))

    def test_fc(self):
        z = lambda f: lt.zona(f, BIKE['bp1_fc'], BIKE['bp2_fc'])
        self.assertEqual([z(143), z(144), z(159), z(160)], [0, 1, 1, 2])


class TestTempos(unittest.TestCase):
    def test_bin_que_atravessa_o_corte_e_repartido(self):
        # bin 140-149 (10 bpm, 100 s) com o corte em 144: 40 s leve, 60 s moderado
        hist = [{'min': 130, 'max': 139, 'secs': 50},
                {'min': 140, 'max': 149, 'secs': 100},
                {'min': 160, 'max': 169, 'secs': 30}]
        self.assertEqual(lt.tempos(hist, (144, 153), (160, 164)), [90, 60, 30])

    def test_sem_histograma(self):
        self.assertEqual(lt.tempos(None, (144, 153), (160, 164)), [0, 0, 0])


class TestIntervalo(unittest.TestCase):
    def test_ignora_descanso_e_tiros_curtos(self):
        ivs = {'icu_intervals': [
            {'type': 'WORK', 'elapsed_time': 30, 'average_watts': 500, 'max_heartrate': 150},
            {'type': 'RECOVERY', 'elapsed_time': 300, 'average_watts': 90, 'max_heartrate': 170},
            {'type': 'WORK', 'elapsed_time': 480, 'average_watts': 210, 'max_heartrate': 156},
            {'type': 'WORK', 'elapsed_time': 300, 'average_watts': 240, 'max_heartrate': 162}]}
        d = lt.intervalo_mais_duro(ivs)
        self.assertEqual((d['watts'], d['fc'], d['n']), (240, 162, 2))

    def test_sem_intervalos_longos(self):
        self.assertIsNone(lt.intervalo_mais_duro([{'type': 'WORK', 'elapsed_time': 60}]))


class TestAtividade(unittest.TestCase):
    def test_modalidade_sem_testes(self):
        self.assertIsNone(lt.da_atividade({'type': 'Run'}, [], [], []))

    def test_classifica_pela_potencia_e_pela_fc(self):
        ivs = [{'type': 'WORK', 'elapsed_time': 480, 'average_watts': 150, 'max_heartrate': 138}]
        d = lt.da_atividade({'type': 'VirtualSki'}, ivs, [], [])
        self.assertEqual(d['modalidade'], 'Ski')
        self.assertEqual((d['classe']['por_watts'], d['classe']['por_fc']), (1, 0))


if __name__ == '__main__':
    unittest.main()
