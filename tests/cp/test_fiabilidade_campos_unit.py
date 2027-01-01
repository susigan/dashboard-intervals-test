"""Backtest dos campos da Intervals.icu contra os testes Moxy.

Os numeros imitam os de producao (Bike, Row): AeT ~42 % abaixo do BP1,
MSS/PBP 20-35 % abaixo do BP2, HRVT1 6 bpm abaixo do BP1 num so' teste.
"""
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', '..', 'utils'))

import fiabilidade_campos as fc          # noqa: E402
import perfil_metabolico as pm           # noqa: E402

SEASONS = {'2024-05-27': 'S23', '2025-05-20': 'S23', '2026-01-19': 'S25',
           '2026-09-14': 'S26'}


def _sd(d):
    return SEASONS.get(d)


TESTES = [{'data': '2024-05-27', 'bp1_w': 169.2, 'bp2_w': 228.0, 'bp1_bpm': 137, 'bp2_bpm': 163},
          {'data': '2025-05-20', 'bp1_w': 194.9, 'bp2_w': 268.4, 'bp1_bpm': 139, 'bp2_bpm': 159},
          {'data': '2026-01-19', 'bp1_w': 199.7, 'bp2_w': 240.4},
          {'data': '2026-09-14', 'bp1_w': 188.1, 'bp2_w': 240.1, 'bp1_bpm': 147, 'bp2_bpm': 162}]
CP = {'S23': 228.2, 'S25': 236.1, 'S26': 238.7}


def _campo(rot, grupo, eixo, por_season, **kw):
    return {'rotulo': rot, 'grupo': grupo, 'eixo': eixo,
            'p50_por_season': por_season, 'constante': False, **kw}


class TestVeredicto(unittest.TestCase):
    def test_aet_muito_abaixo_do_bp1_e_erro(self):
        c = _campo('AeT', 'aerobio', 'W', {'S23': 105.9, 'S25': 108.1, 'S26': 111.9})
        r = fc.avaliar_campo(c, TESTES, CP, _sd, 84.8)
        self.assertEqual(r['veredicto'], 'erro')
        self.assertEqual(r['n'], 4)
        self.assertLess(r['vies'], -35)

    def test_mss_abaixo_do_bp2_e_do_cp_e_erro(self):
        c = _campo('MSS', 'limiar', 'W', {'S23': 158.0, 'S25': 159.1, 'S26': 170.8})
        r = fc.avaliar_campo(c, TESTES, CP, _sd, 84.8)
        self.assertEqual(r['veredicto'], 'erro')
        self.assertLess(r['vies_cp_pct'], -25)

    def test_wkg_converte_pelo_peso(self):
        c = _campo('AeTwkg', 'aerobio', 'wkg', {'S26': 1.33})
        r = fc.avaliar_campo(c, TESTES, CP, _sd, 84.8)
        self.assertEqual(r['unidade'], 'W')
        self.assertEqual(r['veredicto'], 'erro')

    def test_fc_perto_num_so_teste_e_possivel(self):
        c = _campo('HRVT1', 'aerobio', 'bpm', {'S26': 141.0})
        r = fc.avaliar_campo(c, TESTES, CP, _sd, 84.8)
        self.assertEqual((r['veredicto'], r['n'], r['unidade'], r['vies']),
                         ('possivel', 1, 'bpm', -6.0))
        self.assertEqual((r['moxy'], r['observado']), (147.0, 141.0))

    def test_perto_em_dois_testes_e_fidedigno(self):
        c = _campo('X', 'limiar', 'bpm', {'S23': 160.0, 'S26': 161.0})
        r = fc.avaliar_campo(c, TESTES, CP, _sd, 84.8)
        self.assertEqual(r['veredicto'], 'fidedigno')

    def test_constante_e_configuracao(self):
        c = _campo('AeTHR', 'aerobio', 'bpm', {'S23': 140.6}, constante=True)
        self.assertEqual(fc.avaliar_campo(c, TESTES, CP, _sd, 84.8)['veredicto'],
                         'configuracao')

    def test_igual_em_todas_as_seasons_e_configuracao(self):
        c = _campo('AeTHR', 'aerobio', 'bpm', {'S23': 140.6, 'S25': 140.6, 'S26': 140.6})
        self.assertEqual(fc.avaliar_campo(c, TESTES, CP, _sd, 84.8)['veredicto'],
                         'configuracao')

    def test_sem_testes_e_sem_teste(self):
        c = _campo('AeT', 'aerobio', 'W', {'S26': 175.0})
        self.assertEqual(fc.avaliar_campo(c, [], CP, _sd, 84.8)['veredicto'],
                         'sem_teste')

    def test_herda_erro_so_quando_falha_em_todas(self):
        self.assertEqual(fc.herdar('sem_teste', 'AeT',
                                   [{'AeT': 'erro'}, {'AeT': 'erro'}])[0], 'erro')
        self.assertEqual(fc.herdar('sem_teste', 'HRVT1',
                                   [{'HRVT1': 'possivel'}, {'HRVT1': 'erro'}])[0],
                         'possivel')
        self.assertEqual(fc.herdar('sem_teste', 'Z', [{}])[0], 'sem_teste')

    def test_quem_conta_no_consenso(self):
        self.assertFalse(fc.conta_no_consenso({'veredicto': 'erro'}, 'aerobio'))
        self.assertFalse(fc.conta_no_consenso({'veredicto': 'possivel'}, 'limiar'))
        self.assertTrue(fc.conta_no_consenso({'veredicto': 'possivel'}, 'aerobio'))
        self.assertFalse(fc.conta_no_consenso(
            {'rotulo': 'HRVT1PLUS', 'veredicto': 'possivel'}, 'aerobio'))
        self.assertTrue(fc.conta_no_consenso({'veredicto': 'fidedigno'}, 'limiar'))
        self.assertTrue(fc.conta_no_consenso({'fonte': 'medido'}, 'limiar'))

    def test_evolucao_por_season(self):
        c = _campo('MSS', 'limiar', 'W', {'S23': 158.0, 'S26': 170.8})
        ev = fc.evolucao([c], TESTES, CP, _sd, 84.8, ['S23', 'S25', 'S26'])
        self.assertEqual(ev[0]['teste'], '2025-05-20')       # o ultimo da season
        self.assertEqual(ev[2]['campos']['MSS'], {'v': 170.8, 'un': 'W'})
        self.assertEqual(ev[1]['campos'], {})


class TestConsenso(unittest.TestCase):
    """No Row, MSS e PBP concordavam entre si e marcavam o BP2 do Moxy
    como discrepante. Com o veredicto, saem do consenso."""

    def _campos(self, com_veredicto):
        def w(rot, v, fonte, n=300, ver=None):
            c = {'rotulo': rot, 'chave': rot, 'grupo': 'limiar', 'watts_medido': v,
                 'hr_medido': None, 'constante': False, 'fonte': fonte,
                 'quartis': {'n': n}}
            if com_veredicto and ver:
                c['veredicto'] = ver
            return c
        return [w('MSS', 164.5, 'modelo', ver='erro'),
                w('PBP', 176.7, 'modelo', ver='erro'),
                w('BP2 SmO2', 222.7, 'medido', n=1)]

    def test_sem_veredicto_o_moxy_e_discrepante(self):
        co = pm.coerencia_por_grupo(self._campos(False), {})
        self.assertIn('BP2 SmO2', [d['campo'] for d in
                                   co['limiar']['em_watts']['discrepantes']])

    def test_com_veredicto_so_conta_o_moxy(self):
        co = pm.coerencia_por_grupo(self._campos(True), {})
        b = co['limiar']['em_watts']
        self.assertEqual(b['discrepantes'], [])
        self.assertEqual(b['consenso']['valor'], 222.7)

    def test_run_sem_campos_validos_fica_sem_consenso_de_limiar(self):
        cs = [c for c in self._campos(True) if c['rotulo'] != 'BP2 SmO2']
        co = pm.coerencia_por_grupo(cs, {})
        self.assertNotIn('limiar', co)
        self.assertIsNone(pm.ancoras_do_consenso(co)['lt2_w'])


if __name__ == '__main__':
    unittest.main()
