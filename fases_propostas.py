"""Fases propostas: a fase que o utilizador se propõe seguir (periodização).

fases_propostas  uma linha por início de fase (segunda-feira). A fase vale
                 dessa semana em diante até ao início seguinte: sem buracos.
Só para comparar com a fase feita (carga_zonas); não muda nenhuma classe.
Nada fica em cache: cada pedido lê e grava na base de dados.
"""
import hashlib
from datetime import date, datetime, timedelta

import db

FASES = ('Base', 'Threshold', 'VO2', 'Recuperação', 'Teste/Prova')

# Plano do utilizador (plano.xlsx, 2022-04 a 2026-10), já nas fases da Carga Z.
PLANO = [
    ('2022-04-11', 'VO2'),
    ('2022-04-25', 'Recuperação'),
    ('2022-05-02', 'VO2'),
    ('2022-05-16', 'Recuperação'),
    ('2022-05-23', 'Threshold'),
    ('2022-06-06', 'Recuperação'),
    ('2022-07-04', 'Teste/Prova'),
    ('2022-07-18', 'Base'),
    ('2022-08-01', 'VO2'),
    ('2022-09-05', 'Recuperação'),
    ('2022-09-12', 'VO2'),
    ('2022-10-03', 'Recuperação'),
    ('2022-10-10', 'Threshold'),
    ('2022-10-31', 'Recuperação'),
    ('2022-11-07', 'Teste/Prova'),
    ('2022-11-21', 'VO2'),
    ('2022-12-26', 'Recuperação'),
    ('2023-01-02', 'VO2'),
    ('2023-01-23', 'Threshold'),
    ('2023-02-13', 'Teste/Prova'),
    ('2023-03-06', 'VO2'),
    ('2023-04-10', 'Recuperação'),
    ('2023-04-17', 'VO2'),
    ('2023-05-22', 'Recuperação'),
    ('2023-05-29', 'Threshold'),
    ('2023-06-26', 'Recuperação'),
    ('2023-07-03', 'Teste/Prova'),
    ('2023-07-24', 'Base'),
    ('2023-07-31', 'VO2'),
    ('2023-09-11', 'Recuperação'),
    ('2023-09-25', 'VO2'),
    ('2023-10-30', 'Recuperação'),
    ('2023-11-06', 'Threshold'),
    ('2023-12-04', 'Teste/Prova'),
    ('2023-12-18', 'Recuperação'),
    ('2024-01-01', 'Base'),
    ('2024-01-08', 'VO2'),
    ('2024-02-19', 'Teste/Prova'),
    ('2024-03-04', 'VO2'),
    ('2024-04-01', 'Recuperação'),
    ('2024-04-15', 'Threshold'),
    ('2024-05-13', 'Recuperação'),
    ('2024-05-27', 'Teste/Prova'),
    ('2024-06-10', 'Base'),
    ('2024-06-24', 'VO2'),
    ('2024-08-05', 'Recuperação'),
    ('2024-08-12', 'VO2'),
    ('2024-09-16', 'Recuperação'),
    ('2024-09-30', 'Threshold'),
    ('2024-10-28', 'Recuperação'),
    ('2024-11-04', 'Teste/Prova'),
    ('2024-11-11', 'Recuperação'),
    ('2024-11-18', 'Teste/Prova'),
    ('2024-12-02', 'Base'),
    ('2024-12-16', 'VO2'),
    ('2025-02-10', 'Teste/Prova'),
    ('2025-02-17', 'Recuperação'),
    ('2025-02-24', 'VO2'),
    ('2025-04-07', 'Recuperação'),
    ('2025-04-14', 'Threshold'),
    ('2025-05-19', 'Teste/Prova'),
    ('2025-06-23', 'Base'),
    ('2025-08-18', 'VO2'),
    ('2025-10-13', 'Recuperação'),
    ('2025-10-27', 'VO2'),
    ('2025-12-01', 'Recuperação'),
    ('2025-12-08', 'Threshold'),
    ('2026-01-12', 'Teste/Prova'),
    ('2026-02-09', 'Base'),
    ('2026-04-06', 'VO2'),
    ('2026-06-01', 'Recuperação'),
    ('2026-06-15', 'VO2'),
    ('2026-07-20', 'Recuperação'),
    ('2026-08-03', 'Threshold'),
    ('2026-09-07', 'Teste/Prova'),
    ('2026-09-28', 'Recuperação'),
]


def init_schema():
    if not db.ENABLED:
        return False
    db._exec("""CREATE TABLE IF NOT EXISTS fases_propostas (
        seg TEXT PRIMARY KEY, fase TEXT NOT NULL, criado_em TEXT)""")
    return True


def segunda(d):
    d = date.fromisoformat(str(d)[:10])
    return (d - timedelta(days=d.weekday())).isoformat()


def listar():
    rows = db._exec("SELECT seg, fase FROM fases_propostas ORDER BY seg", fetch='all') or []
    return [{'seg': r[0], 'fase': r[1]} for r in rows]


def versao(lista):
    """Impressão digital da lista gravada: o «Gravar» só passa se não mudou."""
    txt = ';'.join(f"{x['seg']}={x['fase']}" for x in lista)
    return hashlib.sha1(txt.encode()).hexdigest()[:12]


def estado(hoje=None):
    lista = listar()
    seg = segunda(hoje or date.today())
    atual = next((x for x in reversed(lista) if x['seg'] <= seg), None)
    return {'fases': lista, 'versao': versao(lista), 'semana': seg, 'atual': atual, 'plano': len(PLANO)}


def _validar(lista):
    out = {}
    for x in lista:
        if not isinstance(x, dict):
            raise ValueError('cada fase tem de ter seg e fase')
        fase = x.get('fase')
        if fase not in FASES:
            raise ValueError(f'fase desconhecida: {fase}')
        try:
            seg = segunda(x.get('seg'))
        except (TypeError, ValueError):
            raise ValueError(f"data inválida: {x.get('seg')}")
        if seg in out:
            raise ValueError(f'duas fases a começar na semana de {seg}')
        out[seg] = fase
    return out


def _agora():
    return datetime.utcnow().isoformat(timespec='seconds')


def definir_atual(fase, hoje=None):
    """Topo do Calendário: a fase começa na semana atual (ou sai, com None)."""
    seg = segunda(hoje or date.today())
    if fase is None:
        db._exec("DELETE FROM fases_propostas WHERE seg = ?", (seg,))
    else:
        _validar([{'seg': seg, 'fase': fase}])
        db._exec("DELETE FROM fases_propostas WHERE seg = ?", (seg,))
        db._exec("INSERT INTO fases_propostas (seg, fase, criado_em) VALUES (?,?,?)", (seg, fase, _agora()))
    return estado(hoje)


class Conflito(Exception):
    pass


def gravar(lista, base, hoje=None):
    """Periodização: substitui a lista toda. Recusa se a lista gravada mudou
    desde que foi lida (base = versão lida)."""
    novo = _validar(lista)
    atual = listar()
    if base != versao(atual):
        raise Conflito('As fases mudaram entretanto (por exemplo no Calendário). Recarrega antes de gravar.')
    # só as linhas que mudam: sem apagar a tabela toda (sem transações no db.py)
    cur = {x['seg']: x['fase'] for x in atual}
    t = _agora()
    for seg in cur:
        if cur[seg] != novo.get(seg):
            db._exec("DELETE FROM fases_propostas WHERE seg = ?", (seg,))
    for seg, fase in sorted(novo.items()):
        if cur.get(seg) != fase:
            db._exec("INSERT INTO fases_propostas (seg, fase, criado_em) VALUES (?,?,?)", (seg, fase, t))
    return estado(hoje)


def importar_plano(hoje=None):
    """Só com a tabela vazia: nunca substitui fases escolhidas."""
    if listar():
        raise Conflito('Já há fases propostas: a importação só se faz com a lista vazia.')
    t = _agora()
    db._exec("INSERT INTO fases_propostas (seg, fase, criado_em) VALUES (?,?,?)",
             many=[(s, f, t) for s, f in PLANO])
    return estado(hoje)
