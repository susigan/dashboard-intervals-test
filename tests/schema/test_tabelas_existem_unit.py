"""Cada tabela que o codigo le ou grava tem de ser criada em algum lado.

Protege contra o que aconteceu em 10/2026: tabelas retiradas do
perfil_schema.py enquanto o codigo ainda as usava. Numa base nova, o
"Gravar" falhava com "no such table".
"""
import os
import re
import subprocess
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

# tabelas de sistema ou nomes que o regex apanha sem serem tabelas
IGNORAR = {'sqlite_master', 'sqlite_sequence', 'pragma_table_info', 'information_schema',
           'excluded', 'EXCLUDED', 'ultimo', 'sel', 'x', 't', 'q'}


def _ficheiros():
    out = subprocess.check_output(['git', 'ls-files', '*.py'], cwd=RAIZ).decode().split()
    return [f for f in out if not f.startswith(('tests/', 'tools/')) and 'migrat' not in f
            and 'migrate' not in f]


class TestTabelas(unittest.TestCase):

    def test_tabelas_usadas_sao_criadas(self):
        criadas, usadas = set(), {}
        # bases carregadas de ficheiros .sql (ex.: data/training_master.sql)
        for f in subprocess.check_output(['git', 'ls-files', '*.sql'], cwd=RAIZ).decode().split():
            src = open(os.path.join(RAIZ, f), encoding='utf-8', errors='ignore').read()
            criadas.update(re.findall(r'CREATE TABLE(?: IF NOT EXISTS)?\s+"?(\w+)', src))
        for f in _ficheiros():
            src = open(os.path.join(RAIZ, f), encoding='utf-8', errors='ignore').read()
            criadas.update(re.findall(r'CREATE TABLE IF NOT EXISTS\s+(\w+)', src))
            criadas.update(re.findall(r'CREATE TABLE\s+(\w+)', src))
            for t in re.findall(r'(?:INSERT(?: OR REPLACE| OR IGNORE)? INTO|UPDATE|FROM)\s+(\w+)\b', src):
                usadas.setdefault(t, set()).add(f)
        faltam = {t: sorted(fs) for t, fs in usadas.items()
                  if t not in criadas and t not in IGNORAR and t.islower() and '_' in t}
        self.assertEqual(faltam, {}, f'tabelas usadas e nunca criadas: {faltam}')


if __name__ == '__main__':
    unittest.main()
