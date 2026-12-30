"""tab_moxy.py — sessões com sensor NIRS (Moxy).

A página é o painel de tab_moxy_painel: Limiares, Sessão, Comparar testes,
Verificação VST, Perfil e limitador, DFA-α1. Abrir a tab só lê; gravar,
emparelhar e apagar são botões.
"""

from tabs.base import page
from tabs.tab_moxy_painel import PAINEL_CSS, PAINEL_SUBTABS, PAINEL_JS

SLUG = 'moxy'

BODY = """
<div class="wrap" style="max-height:none;overflow:visible;">
  <h1>Moxy</h1>
  <style>""" + PAINEL_CSS + """</style>
""" + PAINEL_SUBTABS + """
</div>
"""


def render():
    # a página não tem marcas de template: não é preciso passar pelo Jinja
    return page('Moxy', SLUG, BODY, PAINEL_JS)
