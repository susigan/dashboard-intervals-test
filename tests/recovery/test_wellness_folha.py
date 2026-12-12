"""Leitura da folha de wellness e voto do wellness na tab Recovery.

Trava três erros encontrados: fadiga/stress/dores contados ao contrário,
horas de sono nunca lidas, e o HRV lido como HF numa folha sem HF.
"""
import os
import sys
import unittest
from datetime import date, timedelta

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'utils'))

import sheets_client as sc  # noqa: E402

# cabeçalho real da aba "Respostas ao formulário 1"
CAB = ['Carimbo de data/hora', 'Data', 'Stress Do dia', 'Horas  de Sono',
       'Sono Qualidade', 'HRV', 'Peso', 'FAT',
       'Cansaço/Vontade de Treinar', 'Humor', 'Cansaço Muscular Geral',
       'Doente', 'Performance', 'HRR', 'HF Power']


def _folha(cab, linhas):
    antes = sc._ler_aba
    sc._ler_aba = lambda url, aba: ([cab] + linhas, None)
    try:
        return sc.carregar_wellness()
    finally:
        sc._ler_aba = antes


class LeituraFolha(unittest.TestCase):
    def test_colunas_reais_reconhecidas(self):
        esperado = {'hrv': 'HRV', 'rhr': 'HRR', 'sleep_hours': 'Horas  de Sono',
                    'sleep_quality': 'Sono Qualidade', 'stress': 'Stress Do dia',
                    'fatiga': 'Cansaço/Vontade de Treinar', 'humor': 'Humor',
                    'soreness': 'Cansaço Muscular Geral', 'doente': 'Doente',
                    'hf_power': 'HF Power'}
        for var, col in esperado.items():
            self.assertEqual(sc.detectar_col(CAB, sc.MAPA_WELLNESS[var]), col, var)

    def test_sem_coluna_de_hf_o_hrv_nao_vira_hf(self):
        sem_hf = [c for c in CAB if c != 'HF Power']
        self.assertIsNone(sc.detectar_col(sem_hf, sc.MAPA_WELLNESS['hf_power']))

    def test_valores_fora_da_escala_e_hf_zero_ficam_de_fora(self):
        linha = ['', '05/01/2026', '3,20', '84', '34,00', '50,00', '', '',
                 '5,80', '3,30', '3,20', '', '', '45,00', '0,0000']
        w, err = _folha(CAB, [linha])
        self.assertIsNone(err)
        r = w[0]
        self.assertIsNone(r['sleep_hours'])     # 84 h
        self.assertIsNone(r['sleep_quality'])   # 34 numa escala 1-5
        self.assertIsNone(r['fatiga'])          # 5,8
        self.assertIsNone(r['hf_power'])        # 0,0000 = medição falhou
        self.assertEqual(r['stress'], 3.2)


class VotoWellness(unittest.TestCase):
    def _seq(self, ultimo):
        seq, d0 = [], date(2026, 1, 1)
        for i in range(40):
            v = 3 + (i % 3) * 0.3            # 3,0 / 3,3 / 3,6
            seq.append({'data': (d0 + timedelta(days=i)).isoformat(),
                        'sono_qualidade': v, 'sono_h': 7 + (i % 3) * 0.5,
                        'fadiga': v, 'stress': v, 'dores': v, 'humor': v})
        seq[-1].update(ultimo)
        return seq

    def test_dia_pessimo_vota_negativo(self):
        import api_recovery as ar
        mau = {'sono_qualidade': 1, 'sono_h': 4, 'fadiga': 1, 'stress': 1,
               'dores': 1, 'humor': 1}
        w = ar._wellness(self._seq(mau))
        self.assertTrue(w['ok'])
        self.assertLess(w['voto'], -0.9)
        for campo in ('fadiga', 'stress', 'dores', 'sono_h'):
            self.assertLess(w['campos'][campo]['z'], 0, campo)
        self.assertLess(ar._serie_wellness(self._seq(mau))[-1], -0.9)

    def test_dia_otimo_vota_positivo(self):
        import api_recovery as ar
        bom = {'sono_qualidade': 5, 'sono_h': 9, 'fadiga': 5, 'stress': 5,
               'dores': 5, 'humor': 5}
        self.assertGreater(ar._wellness(self._seq(bom))['voto'], 0.9)


if __name__ == '__main__':
    unittest.main()
