"""Carga Z: classificação da semana, fase do mês e rota. Dados fictícios."""
import os, sys, tempfile, unittest
from unittest import mock
from datetime import date, timedelta

os.environ.setdefault('SQLITE_PATH', os.path.join(tempfile.mkdtemp(prefix='cz_test_'), 'teste.db'))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
import carga_zonas as C                       # noqa: E402


def atv(dia, tipo='Bike', z=(60, 0, 0), dur=None):
    """Atividade com minutos por zona."""
    return {'date': dia, 'type': tipo, 'z1_sec': z[0] * 60, 'z2_sec': z[1] * 60, 'z3_sec': z[2] * 60,
            'duration_min': dur if dur is not None else sum(z), 'distance_km': 10, 'kj': 500}


def semanas_iguais(seg0, n, z=(300, 30, 20)):
    """n semanas seguidas, uma atividade à terça com os minutos z."""
    return [atv((seg0 + timedelta(days=7 * k + 1)).isoformat(), z=z) for k in range(n)]


class Semana(unittest.TestCase):
    def test_tabela_do_pedido(self):
        casos = [((360, 125, 0), 610, 1.26, 'Recuperação'), ((840, 95, 0), 1030, 1.10, 'Base'),
                 ((300, 395, 30), 1210, 1.67, 'Threshold'), ((180, 65, 285), 1450, 2.74, 'VO2')]
        for m, carga, pm, esperado in casos:
            self.assertEqual(C._carga(m), carga)
            self.assertAlmostEqual(carga / sum(m), pm, places=2)
            self.assertEqual(C.classificar_semana(list(m), 960, 1.30), esperado, m)

    def test_empate_z2_z3_da_vo2(self):
        self.assertEqual(C.classificar_semana([0, 40, 20], 50, 1.30), 'VO2')   # Z2×2 = Z3×4 = 80

    def test_ajuste_por_sessoes(self):
        base, vo2, th = [840, 95, 0], [180, 65, 285], [300, 395, 30]
        self.assertEqual(C.classificar_semana(base, 960, 1.30, moderadas=2), 'Threshold')
        self.assertEqual(C.classificar_semana(vo2, 960, 1.30, moderadas=3, sit_hiit=1), 'Threshold')
        self.assertEqual(C.classificar_semana(vo2, 960, 1.30, moderadas=2, sit_hiit=2), 'VO2')  # misto: fica
        self.assertEqual(C.classificar_semana(th, 960, 1.30, sit_hiit=2, moderadas=1), 'VO2')
        self.assertEqual(C.classificar_semana(th, 960, 1.30, sit_hiit=2, moderadas=2), 'Threshold')
        self.assertEqual(C.classificar_semana([360, 125, 0], 960, 1.30, moderadas=4), 'Recuperação')
        self.assertEqual(C.classificar_semana(base, 960, 1.30, moderadas=1), 'Base')

    def test_sem_referencia_ou_corte(self):
        self.assertIsNone(C.classificar_semana([100, 10, 10], None, 1.3))
        self.assertIsNone(C.classificar_semana([100, 10, 10], 500, None))


class Mes(unittest.TestCase):
    def test_tabela_do_pedido(self):
        ref = [49, 26, 25]
        casos = [([56, 22, 22], 2.2, 2.1, 'Base'), ([51, 32, 17], 1.5, 2.8, 'Threshold'),
                 ([46, 23, 31], 2.5, 1.8, 'VO2'), ([50, 23, 27], 2.5, 2.0, 'VO2')]
        for pct, hit, mit, esperado in casos:
            self.assertEqual(C.classificar_mes(pct, ref, hit, 2.0, mit, 2.0)[0], esperado, pct)

    def test_empate_de_pontos_ganha_a_mais_intensa(self):
        self.assertEqual(C.classificar_mes([40, 31, 29], [40, 25, 23], 0, 0, 0, 0)[0], 'VO2')


class Calcular(unittest.TestCase):
    SEG = date(2026, 1, 5)      # segunda-feira

    def test_forca_e_outros_nao_contam(self):
        acts = semanas_iguais(self.SEG, 8) + [atv('2026-02-24', 'WeightTraining', (0, 0, 60)),
                                               atv('2026-02-24', 'Other', (0, 60, 0))]
        w = [x for x in C.calcular(acts, hoje=date(2026, 6, 1))['semanas'] if x['seg'] == '2026-02-23'][0]
        self.assertEqual(w['treinos'], 1)
        self.assertEqual(w['min_z'], [300, 30, 20])

    def test_menos_de_6_semanas_sem_referencia(self):
        r = C.calcular(semanas_iguais(self.SEG, 6), hoje=date(2026, 6, 1))['semanas']
        self.assertTrue(all(w['classe'] is None for w in r[:6]))
        self.assertTrue(all(w['referencia'] is None for w in r[:6]))

    def test_semana_em_curso_nao_e_recuperacao_nem_referencia(self):
        acts = semanas_iguais(self.SEG, 10) + [atv('2026-03-17', z=(20, 0, 0))]    # semana 11, muito curta
        r = C.calcular(acts, hoje=date(2026, 3, 18))['semanas']
        atual = r[-1]
        self.assertEqual(atual['estado'], 'em curso')
        self.assertNotEqual(atual['classe'], 'Recuperação')
        # a mesma semana, já fechada, seria Recuperação
        fechada = C.calcular(acts, hoje=date(2026, 3, 25))['semanas'][-2]
        self.assertEqual(fechada['classe'], 'Recuperação')
        # e a semana em curso não entra na referência da seguinte
        self.assertEqual(C.calcular(acts, hoje=date(2026, 3, 25))['semanas'][-1]['semanas_ref'], 11)

    def test_conta_moderadas_e_sit_hiit_na_semana(self):
        sem = [atv('2026-02-24', z=(40, 30, 0)), atv('2026-02-25', z=(40, 30, 0)),
               atv('2026-02-26', z=(40, 5, 10)), atv('2026-02-27', z=(60, 0, 0)), atv('2026-02-28', tipo='Strength')]
        for x, rpe in zip(sem, (5, 7, 7, 3, 6)):
            x['rpe'] = rpe
        sem[2]['sit_hiit'] = True                 # RPE 7, mas é HIIT: não conta como moderada
        r = C.calcular(semanas_iguais(self.SEG, 8) + sem, hoje=date(2026, 6, 1))
        w = [x for x in r['semanas'] if x['seg'] == '2026-02-23'][0]
        self.assertEqual((w['moderadas'], w['sit_hiit']), (2, 1))
        self.assertEqual(w['classe'], 'Threshold')

    def test_tags_de_teste(self):
        for t in (['Moxy'], ['VST'], ['vt1'], ['test'], ['VTest'], ['5min'], ['2km'], ['500m'], ['10km'],
                  'SFT,Moxy', ['MOxy'], [' 20min ']):
            self.assertTrue(C.e_teste(t), t)
        for t in (['SFT'], [], None, '', ['sft'], ['outdoor'], ['km'], ['5 series']):
            self.assertFalse(C.e_teste(t), t)

    def test_sessao_de_teste_nao_conta_como_hiit_nem_moderada(self):
        sem = [atv('2026-02-24', z=(40, 30, 0)), atv('2026-02-25', z=(40, 5, 10)), atv('2026-02-26', z=(40, 5, 10))]
        sem[0].update(rpe=6, tags=['Moxy'])
        sem[1].update(rpe=8, sit_hiit=True, tags=['VST'])
        sem[2].update(rpe=8, sit_hiit=True, tags=['SFT'])
        r = C.calcular(semanas_iguais(self.SEG, 8) + sem, hoje=date(2026, 6, 1))
        w = [x for x in r['semanas'] if x['seg'] == '2026-02-23'][0]
        self.assertEqual((w['testes'], w['moderadas'], w['sit_hiit']), (2, 0, 1))

    def test_fase_do_mes_nao_muda_com_o_peso_de_z3(self):
        acts = semanas_iguais(self.SEG, 20)
        antes = C.calcular(acts, hoje=date(2026, 8, 1))['meses']
        with mock.patch.object(C, 'PESOS', (1, 2, 9)):
            depois = C.calcular(acts, hoje=date(2026, 8, 1))['meses']
        self.assertEqual([m.get('fase') for m in antes], [m.get('fase') for m in depois])
        self.assertEqual([m.get('pct') for m in antes], [m.get('pct') for m in depois])

    def test_treino_sem_zonas_e_dado_em_falta(self):
        acts = semanas_iguais(self.SEG, 8) + [atv('2026-02-25', z=(0, 0, 0), dur=60),
                                              atv('2026-02-26', z=(0, 0, 0), dur=60)]
        w = [x for x in C.calcular(acts, hoje=date(2026, 6, 1))['semanas'] if x['seg'] == '2026-02-23'][0]
        self.assertEqual((w['treinos'], w['com_zonas']), (3, 1))
        self.assertEqual(w['estado'], 'dados incompletos')
        self.assertIsNone(w['classe'])

    def test_semana_que_atravessa_dois_meses_e_virada_de_ano(self):
        acts = semanas_iguais(date(2025, 10, 6), 20)
        meses = {(m['ano'], m['mes']): m for m in C.calcular(acts, hoje=date(2026, 6, 1))['meses']}
        # 29 dez 2025 – 4 jan 2026: quinta-feira 1 jan → janeiro de 2026
        self.assertEqual(meses[(2026, 1)]['de'], '2025-12-29')
        self.assertEqual(meses[(2025, 12)]['ate'], '2025-12-28')

    def test_corte_base_sobe_com_a_intensidade(self):
        leve = semanas_iguais(self.SEG, 26, z=(300, 10, 10))
        forte = semanas_iguais(self.SEG + timedelta(days=7 * 26), 26, z=(200, 60, 60))
        r = C.calcular(leve + forte, hoje=date(2027, 6, 1))['semanas']
        self.assertLess(r[26]['corte_base'], r[51]['corte_base'])


class Rota(unittest.TestCase):
    def test_filtros_nao_mudam_a_classificacao(self):
        from flask import Flask
        import tabs.tab_atividades as tab
        acts = [{'id': 'i%d' % k, 'start_date_local': a['date'] + 'T08:00:00', 'type': a['type'],
                 'moving_time': a['duration_min'] * 60, 'Z1sec': a['z1_sec'], 'Z2sec': a['z2_sec'],
                 'Z3sec': a['z3_sec']} for k, a in enumerate(semanas_iguais(date(2026, 1, 5), 12)
                                                             + [atv('2026-02-03', 'Row', (40, 20, 20))])]
        orig = tab.fetch_activities
        tab.fetch_activities = lambda force=False: acts
        try:
            app = Flask(__name__)
            app.add_url_rule('/api/atividades', 'api_atividades', tab.api_data)
            c = app.test_client()
            todas = c.get('/api/atividades').get_json()
            filtrada = c.get('/api/atividades?type=Row&limit=1').get_json()
        finally:
            tab.fetch_activities = orig
        self.assertEqual(len(filtrada['activities']), 1)
        self.assertEqual(todas['semanas'], filtrada['semanas'])
        self.assertEqual(todas['meses'], filtrada['meses'])
        self.assertTrue(any(w['classe'] for w in todas['semanas']))


if __name__ == '__main__':
    unittest.main()


class ResumoPorModalidade(unittest.TestCase):
    def test_zonas_por_modalidade(self):
        acts = [atv('2026-03-03', 'Bike', (60, 20, 10)), atv('2026-03-04', 'Row', (30, 0, 5)),
                atv('2026-03-05', 'Run', (0, 0, 0), dur=40)]
        mes = [m for m in C.calcular(acts, hoje=date(2026, 6, 1))['meses'] if (m['ano'], m['mes']) == (2026, 3)][0]
        mods = mes['resumo']['modalidades']
        self.assertEqual(mods['Bike']['z'], [60.0, 20.0, 10.0])
        self.assertEqual(mods['Row']['z'], [30.0, 0.0, 5.0])
        self.assertEqual((mods['Bike']['nz'], mods['Run']['nz'], mods['Run']['n']), (1, 0, 1))
        self.assertEqual(mods['Run']['z'], [0.0, 0.0, 0.0])
