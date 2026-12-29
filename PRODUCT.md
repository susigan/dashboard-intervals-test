# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Um único utilizador: o próprio atleta, que analisa os seus testes de limiares (Moxy em escada e verificação VST em blocos constantes) no computador, à secretária, depois de cada teste.

## Product Purpose
Dashboard pessoal sobre os dados da intervals.icu. A tab Moxy define e confirma os limiares BP1/BP2 (watts e bpm) de cada modalidade (Bike, Row, Ski) a partir de SmO2/NIRS, FC, respiração, DFA-α1 e RPE, e grava-os para o resto do dashboard. Em 5 segundos a tab tem de responder a três perguntas: quais são os meus BP1/BP2 (e se estão confirmados), como treinar a partir deles (zonas e limitador), e como mudaram entre testes.

## Operating Context
Flask (`app.py`), páginas montadas em Python com HTML/JS em strings (`tabs/*.py`, helpers em `tabs/base.py`). Gráficos em canvas 2D desenhados à mão. Bases SQLite (atividades, perfil, `moxy_vst_historico.db`). Deploy na Railway. Fluxo: escolher a sessão, acertar o corte do aquecimento, calcular, gravar; depois emparelhar a VST com o teste Moxy e salvar a verificação.

## Capabilities and Constraints
- Faixas aprovadas por modalidade em `limiares_testes.LIMIARES`.
- O BP gravado é o consenso dos métodos por bloco (último minuto); os métodos antigos continuam calculados e visíveis.
- Algumas rotas gravam mesmo em GET (ver `api_moxy.py`); a página não deve gravar sem o utilizador perceber.
- Tema escuro em todo o dashboard; texto em português de Portugal.

## Evidence on Hand
Testes reais: Bike i186745853 / VST i187444569, Row i185349684 / VST i188366277, Ski i184364036 / VST i189368532.

## Product Principles
1. Um só BP em todo o lado: o que se mostra é o que se grava.
2. Nenhuma análise se perde: o que sai do topo fica recolhido, não apagado.
3. Dizer de onde vem cada número (método, bloco, data) e se está confirmado.
4. Nada se grava sem uma ação explícita do utilizador.
