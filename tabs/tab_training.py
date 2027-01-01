"""tab_training.py — tipos de treino por zona, com os limiares do atleta.

Arquitectura:
  «Gravar» na Moxy / VST → moxy_limiares (BP1/BP2 em W e FC, blocos do teste)
  + pontos da VST (RPE) + α1 individual (complemento) + CP/W′ do CP Model
  → /api/training/perfil (só lê) → esta aba.

Tipos de treino: as 13 classes da Reserva W′ (utils/classe_treino.py),
agrupadas por zona (Z1 < BP1 ≤ Z2 ≤ BP2 < Z3). Dentro de cada classe: o
estilo para o limitador escolhido (guias do Peikon) e os exemplos de
Laursen e Buchheit que lhe pertencem (formatos de HIIT e sessões LIT/MIT).

Não prescreve treino: mostra as opções e os alvos; o atleta escolhe.
"""
from tabs.base import page

SLUG = 'training'

BODY = r"""
<style>
#tr{--sf:#161b22;--sf2:#1c2129;--ln:#30363d;--mu:#8b949e;--fa:#848d97;--pri:#3FB950;--evi:#F0883E;
 --z1:#2b4a33;--z2:#5a4620;--z3:#5c2f30}
#tr .nota{max-width:68ch;background:var(--sf);border:1px solid var(--ln);border-radius:8px;padding:10px 14px;margin:12px 0;color:var(--mu);font-size:13px}
#tr .nota b{color:#e6e6e6}
#tr .nota.av{color:var(--evi)}
#tr .tabs{display:flex;gap:4px;border-bottom:1px solid var(--ln);margin:14px 0 0}
#tr .tabs button{background:none;border:0;color:var(--mu);font:inherit;font-size:13px;padding:8px 16px;cursor:pointer;border-bottom:2px solid transparent}
#tr .tabs button[aria-selected=true]{color:#e6e6e6;border-bottom-color:#5DADE2}
#tr .perfil{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:14px 0}
#tr .cx{background:var(--sf);border:1px solid var(--ln);border-radius:8px;padding:10px 12px}
#tr .cx .k{font-size:11.5px;color:var(--mu)}
#tr .cx .v{font-size:17px;font-weight:600;font-variant-numeric:tabular-nums}
#tr .cx .s{font-size:12px;color:var(--fa)}
#tr .limsel{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:14px 0 8px;font-size:13px}
#tr .limsel button{background:var(--sf);border:1px solid var(--ln);color:#e6e6e6;border-radius:6px;padding:0 12px;min-height:32px;font:inherit;cursor:pointer}
#tr .limsel button[aria-pressed=true]{border-color:#5DADE2}
#tr .fis{background:var(--sf);border:1px solid var(--ln);border-radius:8px;padding:10px 14px;display:grid;gap:6px;font-size:13px}
#tr .mut{color:var(--mu)} #tr .fa{color:var(--fa)}
#tr .mtz td{vertical-align:top;font-size:12.5px} #tr .mtz td.sel,#tr .mtz th.sel{background:#1a2230}
#tr .zb{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
#tr .zh2{margin:20px 0 8px;color:#c9d1d9;font-size:13px;font-weight:600}
#tr .cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(480px,1fr));gap:10px;align-items:start}
#tr .card{display:grid;gap:8px;min-width:0;align-content:start}
#tr .card header{display:flex;gap:10px;align-items:baseline}
#tr .cl{font-weight:600;font-size:14.5px}
#tr .pri{font-size:11.5px;color:var(--pri)} #tr .evi{font-size:11.5px;color:var(--evi)}
#tr .wr{font-size:13px} #tr .wr .k{color:var(--mu)}
#tr .alvos{display:grid;grid-template-columns:repeat(3,1fr);gap:6px 12px}
#tr .al .k{font-size:11.5px;color:var(--mu)} #tr .al .v{font-variant-numeric:tabular-nums;font-weight:500;font-size:13px}
#tr .al .o{font-size:12px;color:var(--fa)}
#tr .estl{max-width:68ch;text-wrap:pretty;margin:0;color:var(--mu);font-size:12.5px;border-top:1px solid var(--ln);padding-top:8px}
#tr .exs{border-top:1px solid var(--ln);padding-top:8px}
#tr .exs .t{font-size:12px;color:var(--mu);margin-bottom:6px}
#tr .exg{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px}
#tr .ex{background:var(--sf2);border:1px solid var(--ln);border-radius:8px;padding:8px 10px;font-size:12px;display:grid;gap:6px;cursor:default;align-content:start}
#tr .ex.p{border-color:#2e5a3a;background:#18221c}
#tr .ex.x{border-color:#5a3a22}
#tr .ex .top{display:flex;justify-content:space-between;gap:8px;align-items:baseline}
#tr .ex .n{font-weight:600;font-size:12.5px}
#tr .ex .lv{flex:none;font-size:11.5px;color:var(--mu)}
#tr .ex.p .lv{color:var(--pri)} #tr .ex.x .lv{color:var(--evi)}
#tr .ex .px{color:#c9d1d9}
#tr .ex .mini{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px 10px;border-top:1px solid var(--ln);padding-top:6px}
#tr .ex .mini .k{font-size:11.5px;color:var(--mu)}
#tr .ex .mini .v{font-size:12px;font-weight:500;font-variant-numeric:tabular-nums}
#tr .ex details{font-size:12px;color:var(--mu)}
#tr .ex summary{cursor:pointer;color:var(--mu);font-size:11.5px;min-height:24px;display:flex;align-items:center}
#tr .ex details p{margin:4px 0 0;white-space:pre-line;line-height:1.45}
#tr .ex .tg{font-size:11.5px;color:var(--fa)}
#tr .tth{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:8px 16px;margin:30px 0 10px;border-bottom:1px solid #21262d;padding-bottom:8px}
#tr .tth h2{margin:0;border:0;padding:0}
#tr .zsel{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;font-size:13px}
#tr .zsel .cat{display:flex;align-items:center;gap:6px;color:var(--mu);font-size:12.5px}
#tr .zsel select{min-height:32px;padding:0 8px}
#tr .zsel .seg{display:inline-flex;border:1px solid var(--ln);border-radius:6px;overflow:hidden}
#tr .zsel button{background:transparent;border:0;color:#c9d1d9;font:inherit;font-size:12.5px;padding:0 14px;min-height:32px;cursor:pointer;display:inline-flex;align-items:center;gap:6px}
@media (max-width:640px){ #tr .zsel .seg{display:grid;grid-template-columns:repeat(4,auto)} #tr .zsel .d{display:none}}
#tr .zsel button+button{border-left:1px solid var(--ln)}
#tr .zsel button[aria-pressed=true]{background:#22304a;color:#e6e6e6}
#tr :is(.zsel button,.limsel button,.tabs button):focus-visible{outline:2px solid #58A6FF;outline-offset:2px}
@media (max-width:640px){ #tr .cards{grid-template-columns:1fr} #tr .alvos{grid-template-columns:repeat(2,1fr)}}
</style>
<div id="tr">
  <h1>Training</h1>
  <p class="sub">Tipos de treino por zona, com os teus limiares. Não é prescrição: mostra as opções e os alvos, e tu escolhes.</p>
  <div class="nota">
    <b>De onde vem cada valor.</b> BP1 e BP2 (W e FC) são os limiares gravados na aba Moxy, a partir do teste Moxy e da verificação VST: cada «Gravar» actualiza esta aba.
    A respiração vem dos blocos do teste Moxy, o RPE dos blocos da VST, o CP e o W′ do CP Model.
    O α1 do DFA é só complemento: não define limiares.
  </div>
  <div class="tabs" role="tablist" id="trTabs"></div>
  <div id="trConteudo"><div class="loading">a carregar…</div></div>

  <details style="margin-top:22px;">
    <summary style="cursor:pointer;font-size:12px;color:#8b949e;padding:4px 0;user-select:none;">Biblioteca de treinos adicionados</summary>
    <div style="margin-top:12px;"><div id="trBiblioteca" style="font-size:12px;color:#8b949e;">(sem treinos adicionados)</div></div>
  </details>

  <details style="margin-top:8px;">
    <summary style="cursor:pointer;font-size:12px;color:#8b949e;padding:4px 0;user-select:none;">Adicionar treino à biblioteca pessoal</summary>
    <div style="margin-top:14px;" id="trFormAdd">
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;margin-bottom:10px;">
        <label class="sel">Nome *<input id="addNome" type="text" style="width:100%;min-width:0"></label>
        <label class="sel">Modalidade *
          <select id="addMod" style="width:100%;">
            <option value="">—</option>
            <option value="bike">Bike</option><option value="row">Row</option>
            <option value="ski">Ski</option><option value="run">Run</option>
          </select>
        </label>
        <label class="sel">Tipo
          <select id="addTipo" style="width:100%;"><option value="">—</option></select>
        </label>
        <label class="sel">Zona
          <select id="addZona" style="width:100%;">
            <option value="">—</option>
            <option value="Z1">Z1</option><option value="Z2">Z2</option><option value="Z3">Z3</option>
          </select>
        </label>
        <label class="sel">Work (descrição)<input id="addWork" type="text" placeholder="ex: 4×8min" style="width:100%;min-width:0"></label>
        <label class="sel">Recovery<input id="addRec" type="text" placeholder="ex: 3min" style="width:100%;min-width:0"></label>
        <label class="sel">RPE esperado<input id="addRpe" type="text" placeholder="ex: 7–8" style="width:100%;min-width:0"></label>
      </div>
      <button onclick="trSalvarBiblioteca()"
        style="padding:6px 16px;background:#1c2331;border:1px solid #3FB950;color:#3FB950;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600;">
        Salvar na biblioteca
      </button>
      <span id="trAddStatus" style="font-size:11px;color:#8b949e;margin-left:10px;"></span>
    </div>
  </details>
</div>
"""

JS = r"""
runRelCarregar();
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const r=v=>Math.round(v);
const f2=v=>v.toFixed(2).replace('.',',');
const kj=j=>(j/1000).toFixed(1).replace('.',',')+' kJ';
let TR=null, trMod='Bike', limSel=null, zSel='', catSel='';

// ── Limitadores: fisiologia e estilo por classe (Peikon 2021, pasta Dropbox; utils/intervencoes.py) ──
const PK_D='Peikon, Training The Delivery Limited Athlete', PK_U='Peikon, Training The Utilization Limited Athlete',
      PK_R='Peikon, Training The Respiratory Limited Athlete', PK_E='Peikon, Extended Desaturation Training',
      PK_G='Peikon, Understanding Energetic Limitations';
const LIM={
 entrega:{nome:'Entrega',en:'Delivery',
  fis:'O coração não manda sangue que chegue aos músculos que trabalham. A extracção é boa: o SmO2 chega ao mínimo e é aí que o esforço acaba. Falha mais em esforços de corpo inteiro do que em músculos isolados.',
  alvo:'débito cardíaco e volume sistólico, fluxo periférico, coordenação entre coração e respiração',
  sinais:'SmO2 chega ao mínimo nas cargas altas; FC sem patamar',
  estr:'Desaturação gradual: começar abaixo do ritmo alvo e subir dentro do intervalo, para o fornecimento acompanhar o consumo.',
  c:{
  'Recuperação':{t:'D0: intensidade só suficiente para o SmO2 subir ao máximo local. Se descer, baixar.',f:PK_D},
  'Resistência':{p:1,t:'D1: contínuo longo, ou partido em blocos curtos com pausas curtas se o atleta for pesado. Potência para a FC ficar baixa e o SmO2 subir ou estabilizar.',f:PK_D},
  'Resistência com picos':{t:'Base D1 com picos curtos e espaçados; voltar à base até o SmO2 recuperar.',f:PK_D},
  'Técnica / cadência':{t:'Fundações: mobilidade, coordenação e respiração no gesto. Relaxar depressa entre contracções mantém o fluxo.',f:PK_D},
  'Tempo':{p:1,t:'D2: contínuo ou blocos longos com pausas curtas. A maior potência que mantém o SmO2 estável a meio da faixa. Se for preciso baixar mais de 10 %, pausar.',f:PK_D},
  'Limiar':{p:1,t:'D3: blocos médios com pausa de metade a igual ao bloco, ou contínuo. SmO2 estável mais baixo do que no D2, sem cair.',f:PK_D},
  'Limiar alto':{t:'Desaturação gradual longa: começar abaixo do BP2 e acabar acima, com a média no limiar.',f:PK_D},
  'VO2max':{p:1,t:'Desaturação gradual: subir o ritmo ao longo do bloco para o SmO2 descer em linha recta e só chegar ao mínimo no fim.',f:PK_D},
  'HIIT longo':{p:1,t:'Blocos a construir: abaixo do ritmo alvo no início, no ritmo alvo no fim. Pausa até recuperar.',f:PK_D},
  'HIIT':{t:'Construir o ritmo dentro do bloco em vez de arrancar forte.',f:PK_G},
  'Intermitente':{p:1,t:'Blocos curtos com pausas curtas, agrupados em séries, para a FC ficar sempre alta.',f:'Billat / Rønnestad (utils/intervencoes.py)'},
  'SIT':{e:1,t:'Evitar sprints curtos com pausas longas: a FC nunca se mantém perto do máximo.',f:'utils/intervencoes.py'},
  'Máximo / teste':{t:'Teste: VST ou 5-1-5.'}}},
 utilizacao:{nome:'Utilização',en:'Utilization',
  fis:'Chega oxigénio que sobra, mas o músculo não o consegue usar: poucas mitocôndrias ou capilares, recrutamento ou coordenação fracos. O SmO2 não desce nas cargas altas.',
  alvo:'densidade mitocondrial, enzimas, recrutamento de fibras rápidas, taxa de extracção (ΔSmO2 mais negativo)',
  sinais:'SmO2 não dessatura nas cargas altas',
  estr:'Ritmo fixo dentro do intervalo.',
  c:{
  'Resistência':{t:'Manter a base: o limitador não é a única coisa a treinar.',f:PK_G},
  'Resistência com picos':{t:'Os picos recrutam fibras rápidas sem custo grande; manter a base entre eles.',f:PK_U},
  'Técnica / cadência':{t:'Força específica a cadência baixa para o recrutamento.',f:PK_U},
  'Tempo':{t:'Ritmo fixo nos blocos.'},
  'Limiar':{t:'Ritmo fixo nos blocos.'},
  'Limiar alto':{t:'Ritmo fixo nos blocos.'},
  'VO2max':{t:'Ritmo fixo nos blocos.'},
  'HIIT longo':{p:1,t:'U1 contínuo: arrancar forte, manter no mínimo do SmO2 até começar a compensar; pausa até à linha de base.',f:PK_U},
  'HIIT':{p:1,t:'U1: quase máximo, com pausas longas para repetir a mesma potência. Poucas semanas seguidas, 1 × por semana.',f:PK_U},
  'Intermitente':{p:1,t:'Dessaturação repetida: blocos curtos e fortes com pausa curta. Parar quando o SmO2 já não desce ao mesmo mínimo ou não recupera.',f:PK_U},
  'SIT':{p:1,t:'U2: sprints máximos muito curtos com pausa completa, sem perder potência entre séries. ≥ 48 h para recuperar.',f:PK_U},
  'Máximo / teste':{t:'Teste: VST ou 5-1-5.'}}},
 respiratorio:{nome:'Ventilação',en:'Respiratory',
  fis:'Os músculos respiratórios são fracos ou cansam-se (diafragma), ou a difusão no pulmão não chega. O CO₂ acumula e a hemoglobina recarrega pior.',
  alvo:'força e resistência dos músculos respiratórios, VO2max, potência no estado estável máximo',
  sinais:'SmO2 desce de bloco para bloco e recarrega menos nas pausas; THb sobe (CO₂); SpO2 pode descer',
  estr:'Arranque forte: começar acima do ritmo alvo e descer dentro do intervalo, para passar mais tempo perto do VO2máx com menos desgaste.',
  c:{
  'Recuperação':{t:'Treino respiratório fora do treino: progredir no tempo e depois na frequência respiratória.',f:PK_R},
  'Técnica / cadência':{p:1,t:'Fundações: posição da pélvis, coluna torácica e costelas; força dos músculos respiratórios.',f:PK_R},
  'Resistência':{t:'Base contínua com foco na mecânica respiratória antes de subir a carga.',f:'utils/intervencoes.py'},
  'Resistência com picos':{t:'Picos curtos para treinar a recuperação da respiração na base.',f:PK_R},
  'Tempo':{t:'Contínuo com respiração controlada; subir a carga só quando a mecânica aguenta.',f:PK_R},
  'Limiar':{p:1,t:'B1: logo abaixo do ponto em que o consumo passa o fornecimento. Contínuo ou blocos; encurtar a pausa à medida que evolui.',f:PK_R},
  'Limiar alto':{p:1,t:'Coordenação cardio-respiratória: blocos à volta do BP2; subir a frequência respiratória mantendo a profundidade.',f:PK_E},
  'VO2max':{p:1,t:'B2: pausa parecida com o trabalho para repetir a potência. Parar se a FC passar 95 % da máx ou a SpO2 descer. Espaçar ≥ 72 h.',f:PK_R},
  'HIIT longo':{p:1,t:'Arranque forte: começar acima do ritmo alvo e descer em degraus dentro do bloco.',f:PK_E},
  'HIIT':{t:'B2 curto: pausa igual ao trabalho. Baixar a carga se o SmO2 cair muito ou não recuperar.',f:PK_R},
  'Intermitente':{p:1,t:'EDT: potência fixa, rápida mas não máxima, até o SmO2 parar de descer; pausa até à linha de base. A duração vem do sinal, não do relógio.',f:PK_E},
  'SIT':{e:1,t:'Evitar sprints muito curtos como estímulo principal: acabam antes de a respiração ser o travão.',f:'utils/intervencoes.py'},
  'Máximo / teste':{t:'Teste: VST ou 5-1-5.'}}}
};
const LIM_REDE={cardiaco:'entrega',periferico:'utilizacao',respiratorio:'respiratorio',pulmonar:'respiratorio'};

const ZONAS=[['Z1','abaixo do BP1 · fornecimento de O₂ maior do que o consumo'],
 ['Z2','entre BP1 e BP2 · fornecimento e consumo equilibrados'],
 ['Z3','acima do BP2 · consumo maior do que o fornecimento']];
const MATRIZ={
 entrega:{
  Z1:{o:'Acelerar a cinética do VO₂ e criar adaptações cardiovasculares de base; recuperar.',a:'D0/D1. FC 50–65 % da máx e SmO2 a subir ou estável. Atletas pesados: blocos 40 s / 20 s.'},
  Z2:{o:'Eficiência do coração sem limitação local: volume sistólico.',a:'D2 → D3. SmO2 estável 40–70 % (D2) e depois 30–50 % (D3). Se a potência cair mais de 10 % para manter a FC, pausar.'},
  Z3:{o:'Débito cardíaco máximo e tolerância a intensidade alta.',a:'Desaturação gradual: subir o ritmo dentro do bloco e acabar com SmO2 25–35 %. Pausas que mantenham a FC alta.'}},
 utilizacao:{
  Z1:{o:'Manter a base: aqui não está o ganho principal.',a:'D1 sem excesso de volume. Força a cadência baixa para o recrutamento.'},
  Z2:{o:'Sustentar o consumo a ritmo constante.',a:'Blocos a ritmo fixo. O estímulo principal fica na Z3.'},
  Z3:{o:'Extracção máxima e mais mitocôndrias: ΔSmO2 mais negativo.',a:'U1, U2 e dessaturação repetida. Pausas completas. Parar quando o SmO2 já não desce ao mesmo mínimo.'}},
 respiratorio:{
  Z1:{o:'Mecânica e coordenação respiratória.',a:'Base contínua com foco nas costelas e no diafragma. Treino respiratório fora do treino.'},
  Z2:{o:'Subir a potência que se aguenta antes de o consumo passar o fornecimento.',a:'B1: FC 85–90 % da máx, SmO2 30–40 %, pausa de ¼ a 1 × o bloco.'},
  Z3:{o:'Mais tempo perto do VO2máx com menos volume e desgaste.',a:'B2, EDT e arranque forte. Parar se a FC passar 95 % da máx ou a SpO2 descer abaixo de 94 %.'}}
};

// Work : rest de exemplo por classe (proporções das regras de cada categoria) e ajustes por limitador
const WR={'Recuperação':['30–45 min contínuo','—'],'Resistência':['60–120 min contínuo','—'],
 'Resistência com picos':['75 min com 6 × 15 s acima do CP, um a cada 10 min','—'],'Técnica / cadência':['6 × 2 min : 2 min','1 : 1'],
 'Tempo':['3 × 15 min : 3 min','5 : 1'],'Limiar':['4 × 8 min : 2 min','4 : 1'],'Limiar alto':['4 × 6 min : 3 min','2 : 1'],
 'VO2max':['5 × 4 min : 3 min','≈ 1 : 1'],'HIIT longo':['6 × 2:30 : 2:30','1 : 1'],'HIIT':['8 × 1 min : 1 min','1 : 1'],
 'Intermitente':['3 × (10 × 30 s : 30 s), 4 min entre séries','1 : 1'],'SIT':['6 × 15 s : 3 min','1 : 12'],'Máximo / teste':['teste: VST ou 5-1-5','—']};
const WR_LIM={
 entrega:{'Tempo':['2 × 25 min : 90 s','≈ 17 : 1'],'Limiar':['5 × 6 min : 3 min','2 : 1'],'VO2max':['4 × 5 min a subir o ritmo : 3 min','≈ 1,7 : 1'],
  'HIIT longo':['6 × 3 min a subir o ritmo : 2 min','1,5 : 1'],'Intermitente':['3 × (10 min de 30 s : 30 s), 3 min entre séries','1 : 1']},
 utilizacao:{'HIIT longo':['3 × até ao mínimo do SmO2 (≈ 3–5 min) : 5 min','≈ 1 : 1,5'],'HIIT':['6 × 1 min : 6 min','1 : 6'],
  'Intermitente':['20 s : 1 min, até deixar de dessaturar (≈ 8–12)','1 : 3'],'SIT':['8 × 10 s : 3 min','1 : 18']},
 respiratorio:{'Limiar':['3 × 12 min : 3 min','4 : 1'],'Limiar alto':['5 × 6 min : 5 min','≈ 1 : 1'],'VO2max':['5 × 4 min : 4 min','1 : 1'],
  'HIIT longo':['6 × 2 min a descer o ritmo : 2 min','1 : 1'],'HIIT':['12 × 1 min : 1 min','1 : 1'],
  'Intermitente':['EDT: até o SmO2 parar de descer (≈ 45–90 s) : até à linha de base × 4','variável']}};

// ── Exemplos de Laursen e Buchheit, na classe da Reserva W′ a que pertencem ──
// Z3: formatos de HIIT (figuras 4.13–4.17); lo/hi = fracção de P_IncTest, d = duração do trabalho (s).
// Z1/Z2: sessões LIT/MIT das semanas-tipo do remo (tabelas 16.5–16.6) e do esqui de fundo (tabela 12.1);
//        LIT = lactato < 2,5 mmol/L, FC < 80 % da máx; MIT = 2,5–4 mmol/L, FC 80–90 % da máx.
// lim: p principal, s secundário, x a evitar, n neutro.
const LB_HIIT='Laursen e Buchheit, figuras 4.13–4.17', LB_ROW='Laursen e Buchheit, remo (tabelas 16.5–16.6)', LB_XC='Laursen e Buchheit, esqui de fundo (tabela 12.1)';
const FMT=[
 // Z1 — LIT
 {fmt:'Recuperação contínua',tipo:'LIT',cls:['Recuperação'],work:'8–12 km de remo, ou 30 min muito leve',int:'LIT baixo',rest:'—',classe:1,f:LB_ROW,
  lim:{entrega:['p','Fluxo sem carga: o SmO2 sobe e a recuperação acelera.'],utilizacao:['s','Recuperação entre sessões duras de Z3.'],respiratorio:['s','Respiração calma e controlada.']}},
 {fmt:'LIT contínuo longo',tipo:'LIT',cls:['Resistência'],work:'16–26 km de remo a 18–22 rem/min, ou 1,5–3,5 h',int:'LIT',rest:'—',classe:1,f:LB_ROW+'; '+LB_XC,
  lim:{entrega:['p','Volume com FC baixa: volume sistólico e capilares, a base da Entrega.'],utilizacao:['s','Mantém a base; o ganho principal está na Z3.'],respiratorio:['s','Base, com foco na mecânica respiratória.']}},
 {fmt:'LIT com sprints curtos',tipo:'LIT + tipo 6',cls:['Resistência com picos'],work:'1,5 h com 10 × 12 s ou 6 × 15 s de sprint',int:'LIT + sprints máximos',rest:'LIT entre sprints',classe:1,f:LB_XC,
  lim:{utilizacao:['p','Os sprints recrutam fibras rápidas sem custo metabólico grande.'],entrega:['s','A base LIT continua a ser a maior parte.'],respiratorio:['n','Sprints curtos demais para a respiração ser o travão.']}},
 {fmt:'Técnica (TECH)',tipo:'LIT',cls:['Técnica / cadência'],work:'6–12 km fácil com exercícios técnicos',int:'LIT',rest:'—',classe:1,f:LB_ROW,
  lim:{respiratorio:['p','Coordenar a respiração com o gesto.'],entrega:['s','Relaxar entre contracções mantém o fluxo.'],utilizacao:['s','Coordenação e recrutamento.']}},
 {fmt:'Velocidade e força (não é HIIT)',tipo:'6',cls:['Técnica / cadência'],work:'séries curtas',int:'máximo ou carga alta',rest:'completa',max:1,f:LB_HIIT,
  lim:{utilizacao:['p','Recrutamento e potência máxima.'],entrega:['x','Isometria pesada perto da falha sobe a pressão arterial e reduz o volume ejectado.'],respiratorio:['n','Só com apneia ou Valsalva: aí evitar.']}},
 // Z2 — MIT
 {fmt:'MIT contínuo',tipo:'MIT · tipo 2',cls:['Tempo'],work:'50 min contínuo, ou 1 × 8 km de remo',int:'MIT',rest:'—',classe:1,f:LB_XC+'; '+LB_ROW,
  lim:{entrega:['p','Ritmo estável longo: eficiência do coração sem limitação local.'],respiratorio:['s','Respiração estável a carga moderada.'],utilizacao:['n','Pouco estímulo periférico.']}},
 {fmt:'Blocos MIT longos',tipo:'MIT · tipo 2',cls:['Tempo','Limiar'],work:'2 × 5 km : 5 min, ou 2 × 4 km de remo',int:'MIT a limiar',rest:'5 min',classe:1,f:LB_ROW,
  lim:{entrega:['p','D2/D3: SmO2 estável em blocos longos.'],respiratorio:['p','B1: logo abaixo do ponto em que o consumo passa o fornecimento.'],utilizacao:['n','—']}},
 {fmt:'Intervalos MIT',tipo:'MIT · tipo 2',cls:['Limiar'],work:'4 × 8 min, 5 × 8 min, 3 × 5 min ou 8 × 1 km : 1 min',int:'MIT a limiar',rest:'1–3 min',classe:1,f:LB_ROW+'; '+LB_XC,
  lim:{entrega:['p','D3: blocos médios com SmO2 estável sem cair.'],respiratorio:['p','B1: encurtar a pausa à medida que evolui.'],utilizacao:['s','Ritmo fixo nos blocos.']}},
 {fmt:'Intervalos MIT com resistência extra',tipo:'MIT · tipo 4',cls:['Limiar'],work:'6 × 3 min : 3 min com elástico (binário alto)',int:'MIT, cadência baixa',rest:'3 min',classe:1,f:LB_ROW,
  lim:{utilizacao:['p','Binário alto recruta fibras rápidas a intensidade moderada.'],entrega:['s','O binário alto aperta os vasos e pode limitar o fluxo.'],respiratorio:['n','—']}},
 // Z3 — HIIT
 {fmt:'Intervalos longos',tipo:'3',cls:['VO2max','HIIT longo'],work:'2–5 min',int:'95–100 % P_IncTest',rest:'1–3 min passiva, ou 2–4 min activa ≤ 60 % P_IncTest',lo:.95,hi:1,d:[120,300],f:LB_HIIT,
  lim:{entrega:['p','Volume sistólico e débito cardíaco perto do máximo, com tempo para o fornecimento acompanhar.'],respiratorio:['p','Muito tempo perto do VO2máx; esforço longo o bastante para a respiração ser o travão.'],utilizacao:['s','Ajuda se a pausa for curta e o SmO2 chegar ao mínimo.']}},
 {fmt:'Intervalos longos com carga neuromuscular',tipo:'4',cls:['VO2max','HIIT longo'],work:'2–5 min',int:'95–100 % P_IncTest, cadência baixa',rest:'1–3 min passiva, ou 2–4 min activa',lo:.95,hi:1,d:[120,300],f:LB_HIIT,
  lim:{utilizacao:['p','Recruta fibras rápidas sob esforço aeróbio longo.'],entrega:['s','Carrega o coração, mas o binário alto aperta os vasos e pode limitar o fluxo.'],respiratorio:['s','Tempo perto do VO2máx, com mais CO₂.']}},
 {fmt:'Intervalos curtos',tipo:'1',cls:['Intermitente'],work:'10–60 s',int:'100–120 % P_IncTest',rest:'< 1 min, passiva ou ≤ 60 % P_IncTest',lo:1,hi:1.2,d:[10,60],f:LB_HIIT,
  lim:{entrega:['p','A pausa curta mantém a FC alta: muito tempo com o coração perto do máximo.'],respiratorio:['s','Muito tempo perto do VO2máx com pouco desgaste; os blocos curtos não esgotam a respiração.'],utilizacao:['n','Pouca dessaturação por bloco.']}},
 {fmt:'Intervalos curtos com carga neuromuscular',tipo:'2',cls:['Intermitente'],work:'10–60 s',int:'100–120 % P_IncTest, cadência baixa ou arranques',rest:'< 1 min',lo:1,hi:1.2,d:[10,60],f:LB_HIIT,
  lim:{entrega:['p','Igual ao tipo 1 na parte central.'],utilizacao:['s','A carga neuromuscular junta recrutamento.'],respiratorio:['s','Tempo perto do VO2máx.']}},
 {fmt:'Intervalos curtos glicolíticos',tipo:'3',cls:['Intermitente','HIIT'],work:'10–60 s',int:'≈ 115–120 % P_IncTest',rest:'curta e passiva',lo:1.15,hi:1.2,d:[10,60],f:LB_HIIT,
  lim:{utilizacao:['p','Dessaturação repetida: o SmO2 desce bloco a bloco até ao mínimo.'],respiratorio:['s','Mais CO₂ e ventilação alta; mostra se a respiração recarrega nas pausas.'],entrega:['s','A FC fica alta, mas o estímulo é sobretudo periférico.']}},
 {fmt:'Intervalos curtos glicolíticos com carga neuromuscular',tipo:'4',cls:['HIIT'],work:'10–60 s',int:'≈ 115–120 % P_IncTest, cadência baixa',rest:'curta e passiva',lo:1.15,hi:1.2,d:[10,60],f:LB_HIIT,
  lim:{utilizacao:['p','Extracção e recrutamento ao mesmo tempo.'],entrega:['n','—'],respiratorio:['n','—']}},
 {fmt:'HIIT baseado em jogo',tipo:'2 · 3 · 4',cls:['HIIT longo'],work:'2–5 min',int:'auto-seleccionada',rest:'1:30–2 min, passiva',na:1,f:LB_HIIT,
  lim:{entrega:['n','Não aplicável a ergómetros.'],utilizacao:['n','Não aplicável a ergómetros.'],respiratorio:['n','Não aplicável a ergómetros.']}},
 {fmt:'Sprints repetidos (RST)',tipo:'3 · 4',cls:['Intermitente','SIT'],work:'3–10 s',int:'máximo',rest:'15–60 s, passiva ou ≤ 60 % P_IncTest',max:1,f:LB_HIIT,
  lim:{utilizacao:['p','Leva o SmO2 ao mínimo e recruta fibras rápidas; a pausa curta acumula a dessaturação.'],entrega:['n','Só ajuda se a pausa for curta o bastante para a FC não descer.'],respiratorio:['x','Esforços curtos demais para a respiração ser o travão.']}},
 {fmt:'Sprints longos (SIT)',tipo:'5',cls:['SIT'],work:'20–30 s',int:'máximo',rest:'1–4 min, passiva',max:1,f:LB_HIIT,
  lim:{utilizacao:['p','Taxa de extracção máxima e mitocôndrias: o ΔSmO2 fica mais negativo.'],entrega:['x','A pausa longa deixa a FC descer: pouco estímulo central.'],respiratorio:['x','Acaba antes de a respiração ser o travão.']}}
];
const LV={p:['principal','pri'],s:['secundário','mut'],x:['a evitar','evi'],n:['neutro','fa']};
const ORD={p:0,s:1,n:2,x:3};
// o que fazer, em poucas palavras
const PX={'Recuperação contínua':'8–12 km ou 30 min muito leve','LIT contínuo longo':'16–26 km a 18–22 rem/min, ou 1,5–3,5 h',
 'LIT com sprints curtos':'1,5 h com 10 × 12 s de sprint','Técnica (TECH)':'6–12 km fácil, exercícios técnicos',
 'Velocidade e força (não é HIIT)':'séries curtas máximas : pausa completa','MIT contínuo':'50 min, ou 1 × 8 km',
 'Blocos MIT longos':'2 × 5 km : 5 min','Intervalos MIT':'4–5 × 8 min : 2–3 min, ou 8 × 1 km : 1 min',
 'Intervalos MIT com resistência extra':'6 × 3 min : 3 min, binário alto','Intervalos longos':'2–5 min : 1–3 min',
 'Intervalos longos com carga neuromuscular':'2–5 min : 1–3 min, cadência baixa','Intervalos curtos':'10–60 s : < 1 min',
 'Intervalos curtos com carga neuromuscular':'10–60 s : < 1 min, arranques','Intervalos curtos glicolíticos':'10–60 s : pausa curta parada',
 'Intervalos curtos glicolíticos com carga neuromuscular':'10–60 s : pausa curta, cadência baixa',
 'Sprints repetidos (RST)':'3–10 s máx : 15–60 s','Sprints longos (SIT)':'20–30 s máx : 1–4 min'};
function exCard(c,nome,px,alvos,orig,dica,rot){
 const mini=alvos&&alvos.length?`<div class="mini">${alvos.map(([k,v])=>`<div><div class="k">${k}</div><div class="v">${v}</div></div>`).join('')}</div>`:'';
 return `<div class="ex ${c}"><div class="top"><div class="n">${esc(nome)}</div><span class="lv">${rot||LV[c][0]}</span></div><div class="px">${esc(px)}</div>${mini}<details><summary>Porquê e como · ${orig}</summary><p>${esc(dica)}</p></details></div>`;
}
// alvos de um exemplo: potência, FC, respiração, RPE e α1 para o intervalo [lo, hi] em W
function alvosEx(d,run,z,cl,lo,hi,rpe){
 if(run) return [['Potência',potTxt(lo,hi)],['RPE',rpe||rpeTxt(d,cl,lo,hi).v]];
 return [['Potência',potTxt(lo,hi)],['FC',fcTxt(d,z,lo,hi,cl).v],['Respiração',rfTxt(d,lo,hi).v.replace(' resp/min','')],
  ['RPE',rpe||rpeTxt(d,cl,lo,hi).v],['α1',a1Txt(d,z,lo,hi).v]];
}

// ── Catálogo anterior (data/training_master.db): as 10 regras e os tipos auxiliares, na classe a que pertencem ──
const REGRA_CLS={'CD-Z1-01':['Resistência'],'UT-Z1-01':['Resistência'],'CD-Z2-01':['Limiar'],'RD-Z2-01':['Limiar'],
 'FR-Z2-01':['Tempo','Limiar'],'CD-Z3-01':['VO2max'],'UT-Z3-01':['VO2max'],'RD-Z3-01':['VO2max','HIIT longo'],
 'CO2-Z3-01':['HIIT longo','HIIT'],'FR-Z3-01':['HIIT','Intermitente']};
const REGRA_ZONA_CLS={Z1:'Resistência',Z2:'Limiar',Z3:'VO2max'};   // regra nova sem classe definida
const AUX_CLS={IMT:'Técnica / cadência',ISO:'Técnica / cadência'};
const COD_LIM={CD:'entrega',UT:'utilizacao',RD:'respiratorio',CO2:'respiratorio'};
const COD_NOME={CD:'Entrega',UT:'Utilização',RD:'Ventilação',CO2:'Ventilação (CO₂)',FR:'Fadiga / recuperação',ME:'Mecânica / coordenação'};
function regrasDaClasse(cl){
 return (TR.regras||[]).filter(g=>(REGRA_CLS[g.rule_id]||[REGRA_ZONA_CLS[g.zone]]).includes(cl));
}
function regraEx(g,ctx){
 const cods=String(g.limiter_codes||'').split(',').map(x=>x.trim()).filter(Boolean);
 const c=cods.some(x=>COD_LIM[x]===limSel)?'p':'n';
 const px=g.work_range+(g.recovery_range&&g.recovery_range!=='—'?' : '+g.recovery_range:'');
 const dica=[g.adaptation_target,'Monitorizar: '+g.monitor_primary,'Progressão: '+g.progression_rule,'Falha: '+g.failure_rule,
  'Limitadores: '+cods.map(x=>COD_NOME[x]||x).join(', '),g.rule_id+' · evidência '+g.evidence_level].join('\n');
 return {c,h:exCard(c,g.format+' · '+cods.map(x=>COD_NOME[x]||x).join(' / '),px,
  alvosEx(ctx.d,ctx.run,ctx.z,ctx.cl,ctx.lo,ctx.hi,esc(g.expected_rpe_work)),'Catálogo',dica,c==='p'?'':'outro limitador')};
}
function auxEx(t){
 const c=limSel==='respiratorio'?'p':'n';
 return {c,h:exCard(c,t.training_type_name,'sessão separada do treino, sem alvo de potência',null,'Catálogo',t.primary_physiological_targets+'\n'+t.typical_work,c==='p'?'':'outro limitador')};
}

// ── Interpolação nos blocos do teste Moxy: [watts, fc, resp, α1, rpe] ──
function emBloco(d,w,i){const a=(d.blocos||[]).filter(b=>b[i]!=null);if(!a.length)return null;
 if(w<=a[0][0])return a[0][i];for(let k=1;k<a.length;k++)if(w<=a[k][0]){const x0=a[k-1][0],x1=a[k][0];return a[k-1][i]+(a[k][i]-a[k-1][i])*(w-x0)/(x1-x0);}return null;}
function topo(d,i){const a=(d.blocos||[]).filter(b=>b[i]!=null);return a.length?a[a.length-1]:null;}

function classes(d,run){
 const C=d.cp.cp_w, B1=d.bp1_w, B2=d.bp2_w, mid=B1&&B2?(B1+B2)/2:null, top=B2?Math.max(B2,C):C;
 const z3=[
  ['Z3','Limiar alto',top,Math.max(1.12*C,top*1.05),'100–112 % CP','blocos 6–10 min','W′ mínimo 40–85 %'],
  ['Z3','VO2max',Math.max(top,1.03*C),1.25*C,'103–125 % CP','blocos 3:30–8:00','W′ mínimo ≤ 50 %; FC perto da máx. em ≥ ½ dos blocos'],
  ['Z3','HIIT longo',1.10*C,1.50*C,'110–150 % CP','blocos 2:00–3:30','≥ 25 % do W′ por bloco; mínimo ≤ 40 %'],
  ['Z3','HIIT',1.15*C,1.70*C,'115–170 % CP','blocos 0:40–2:00','≥ 15 % do W′ por bloco; mínimo ≤ 50 %'],
  ['Z3','Intermitente',C,null,'acima do CP','blocos ≤ 60 s; pausa ≤ 1,5 × bloco','W′ mínimo ≤ 50 %'],
  ['Z3','SIT',null,null,'máximo','sprints ≤ 40 s','gasto ≥ 20 % do W′/min; W′ ≥ 85 % no início de cada sprint'],
  ['Z3','Máximo / teste',null,null,'máximo','teste','W′ mínimo ≤ 5 %']];
 if(run) return [
  ['Z1','Recuperação',null,0.75*C,'≤ 75 % CP','—','W′ ≥ 95 %'],
  ['Z1','Resistência',0.6*C,0.85*C,'≤ 85 % CP','contínuo','W′ ≥ 85 %; acima do CP ≤ 0,3 × W′'],
  ['Z1','Resistência com picos',0.6*C,0.85*C,'base ≤ 85 % CP + picos','contínuo com picos','acima do CP ≥ 0,3 × W′; W′ ≥ 30 %'],
  ['Z1','Técnica / cadência',0.6*C,0.8*C,'—','blocos curtos','—'],
  ['Z2','Tempo',0.75*C,0.88*C,'75–88 % CP','blocos ≥ 8 min','W′ ≥ 85 %'],
  ['Z2','Limiar',0.88*C,C,'88–100 % CP','blocos ≥ 4 min','W′ ≥ 60 %'],...z3];
 return [
  ['Z1','Recuperação',null,0.75*B1,'≤ 75 % CP','—','W′ ≥ 95 %'],
  ['Z1','Resistência',0.75*B1,B1,'≤ 85 % CP','contínuo','W′ ≥ 85 %; acima do CP ≤ 0,3 × W′'],
  ['Z1','Resistência com picos',0.75*B1,B1,'base + picos > CP','contínuo com picos','acima do CP ≥ 0,3 × W′; W′ ≥ 30 %'],
  ['Z1','Técnica / cadência',0.6*B1,B1,'—','blocos curtos','—'],
  ['Z2','Tempo',B1,mid,'75–88 % CP','blocos ≥ 8 min','W′ ≥ 85 %'],
  ['Z2','Limiar',mid,B2,'88–100 % CP','blocos ≥ 4 min','W′ ≥ 60 %'],...z3];
}
function potTxt(lo,hi){if(lo==null&&hi==null)return 'máximo';if(lo==null)return '≤ '+r(hi)+' W';if(hi==null)return '≥ '+r(lo)+' W';return r(lo)+'–'+r(hi)+' W';}
function fcTxt(d,z,lo,hi,cl){
 const a=d.bp1_bpm,b=d.bp2_bpm;if(a==null||b==null)return {v:'—',o:'sem FC de limiar'};
 const it=w=>a+(b-a)*(w-d.bp1_w)/(d.bp2_w-d.bp1_w);
 if(z==='Z1')return {v:(cl==='Recuperação'?'< '+r(a-15):'< '+r(a))+' bpm',o:'abaixo da FC do BP1'};
 if(z==='Z2')return {v:r(it(lo))+'–'+r(it(hi))+' bpm',o:'entre a FC do BP1 e do BP2'};
 return {v:'≥ '+r(b)+' bpm',o:cl==='VO2max'?'subir até 5–10 bpm da máxima':'acima da FC do BP2'};
}
function a1Txt(d,z,lo,hi){
 if(!d.a1)return {v:'—',o:'sem DFA'};
 const x=d.a1.bp1,y=d.a1.bp2,it=w=>x+(y-x)*(w-d.bp1_w)/(d.bp2_w-d.bp1_w),o=d.a1.padrao?'padrão · complemento':'complemento';
 if(z==='Z1')return {v:'> '+f2(x),o};
 if(z==='Z2')return {v:f2(it(hi))+'–'+f2(it(lo)),o};
 if(y<=0.5)return {v:'< 0,50',o:'sem valor útil acima do BP2'};
 return {v:'< '+f2(y),o:'abaixo de 0,5 deixa de discriminar'};
}
function rfTxt(d,lo,hi){
 const t=topo(d,2);if(!t)return {v:'—',o:'sem respiração medida'};
 if(lo==null&&hi==null)return {v:'até ao máximo',o:'máx. no teste '+r(t[2])+' resp/min'};
 if(lo==null)return {v:'< '+r(emBloco(d,hi,2))+' resp/min',o:'teste Moxy'};
 const a=emBloco(d,lo,2);if(a==null)return {v:'≥ '+r(t[2])+' resp/min',o:'acima do último degrau do teste'};
 if(hi==null)return {v:'≥ '+r(a)+' resp/min',o:'até '+r(t[2])+' no teste'};
 const b=emBloco(d,hi,2);if(b==null)return {v:'≥ '+r(a)+' resp/min',o:'o topo passa o último degrau'};
 return {v:(r(a)===r(b)?r(a):r(a)+'–'+r(b))+' resp/min',o:'teste Moxy'};
}
function rpeTxt(d,cl,lo,hi){
 const pts=(d.vst&&d.vst.pontos)||[];
 if(pts.length&&lo!=null&&hi!=null&&!['Resistência com picos','Técnica / cadência'].includes(cl)){
  const p=pts.filter(q=>q[0]>=lo-0.5&&q[0]<=hi+0.5);
  if(p.length){const v=p.map(q=>q[1]),mn=Math.min(...v),mx=Math.max(...v);
   return {v:(mn===mx?String(mn):mn+'–'+mx).replace(/\./g,','),o:'VST: '+p.length+(p.length>1?' blocos':' bloco')};}
 }
 const q=(TR.rpe_esperado||{})[cl]||{'Técnica / cadência':[1,3]}[cl];
 return q?{v:q[0]+'–'+q[1],o:'padrão (Reserva W′)'}:{v:'—',o:''};
}
function fmtEx(f,d,run,ctx){
 const [c,t]=f.lim[limSel];
 let alvos;
 if(f.max) alvos=[['Potência','máximo'],['FC','sobe ao longo das séries'],['RPE','9–10']];
 else if(!f.classe&&!run&&topo(d,0)){
  // formatos de HIIT: intensidade em fracção de P_IncTest (último degrau do teste Moxy)
  const P=topo(d,0)[0],lo=f.lo*P,hi=f.hi*P,rpe=emBloco(d,lo,4);
  alvos=alvosEx(d,run,'Z3',ctx.cl,lo,hi,rpe!=null?'≥ '+String(Math.round(rpe*2)/2).replace('.',','):null);
 } else alvos=alvosEx(d,run,ctx.z,ctx.cl,ctx.lo,ctx.hi);
 const nome=f.fmt.replace(' (não é HIIT)','')+(/^\d/.test(f.tipo)?' (tipo '+f.tipo+')':'');
 return {c,h:exCard(c,nome,PX[f.fmt]||f.work,alvos,'Buchheit',t+'\n'+f.work+' · '+f.int.replace(/P_IncTest/g,'P IncTest')+' · pausa '+f.rest.replace(/P_IncTest/g,'P IncTest')+'\n'+f.f)};
}

function trRender(){
 const el=document.getElementById('trConteudo'), m=trMod, d=(TR.modalidades||{})[m]||{}, run=m==='Run';
 const cp=d.cp||{};
 if(!run && !(d.bp1_w&&d.bp2_w)){el.innerHTML='<div class="nota av">Sem limiares gravados na Moxy para '+m+'. Grava o teste Moxy e a verificação VST na aba Moxy.</div>';return;}
 if(!cp.cp_w){el.innerHTML='<div class="nota av">Sem CP para '+m+' no CP Model: as classes acima do BP2 precisam dele.</div>';return;}
 const atleta=LIM_REDE[String(d.rede_limitador||'').toLowerCase()]||null;
 if(!limSel) limSel=atleta||'entrega';
 const cpTxt=`<div class="cx"><div class="k">CP · W′</div><div class="v">${r(cp.cp_w)} W · ${cp.wp_j?kj(cp.wp_j):'—'}</div><div class="s">${cp.gravado?'gravado no CP Model':'calculado agora (menor SEE%), ainda não gravado no CP Model'}</div></div>`;
 let h='';
 h+='<div class="perfil">';
 if(!run){
  const coer=d.coerencia?esc(d.coerencia)+(d.coerencia_n_testes?' ('+d.coerencia_n_passou+' de '+d.coerencia_n_testes+')':''):'';
  const a1s=k=>d.a1?`<div class="s">α1 ${f2(d.a1[k])} · só complemento${d.a1.padrao?' (padrão)':''}</div>`:'';
  h+=`<div class="cx"><div class="k">BP1</div><div class="v">${r(d.bp1_w)} W · ${d.bp1_bpm!=null?r(d.bp1_bpm)+' bpm':'—'}</div><div class="s">limiar gravado na Moxy (teste + VST)</div>${a1s('bp1')}</div>
   <div class="cx"><div class="k">BP2</div><div class="v">${r(d.bp2_w)} W · ${d.bp2_bpm!=null?r(d.bp2_bpm)+' bpm':'—'}</div><div class="s">limiar gravado na Moxy (teste + VST)</div>${a1s('bp2')}</div>`+cpTxt+
   `<div class="cx"><div class="k">Limitador do atleta</div><div class="v">${atleta?LIM[atleta].nome+' <span class="mut" style="font-weight:400;font-size:13px">('+LIM[atleta].en+')</span>':'—'}</div><div class="s">rede causal do teste Moxy</div></div>
   <div class="cx"><div class="k">Teste Moxy</div><div class="v" style="font-size:14px">${esc(d.activity_id)} · ${esc(String(d.data||'').slice(0,10))}</div><div class="s">${coer?'coerência: '+coer:''}${d.vst&&d.vst.id?' · VST '+esc(d.vst.id):''}</div></div>`;
 } else h+=cpTxt;
 h+='</div>';
 const avisos=[];
 if(run) avisos.push('Sem Moxy nem VST na corrida. Só o CP Model: potência em % do CP e W′. FC, α1 e RPE ficam padrão.');
 else{
  if(d.coerencia&&!/^coerente/i.test(d.coerencia)) avisos.push('O limiar de '+m+' está «'+esc(d.coerencia)+'» com os testes: confirma-o na aba Moxy.');
  if(d.bp2_w>cp.cp_w) avisos.push('O CP ('+r(cp.cp_w)+' W) está abaixo do BP2 ('+r(d.bp2_w)+' W). Os tipos acima do BP2 usam o maior dos dois.');
  if(d.a1&&d.a1.padrao) avisos.push('O α1 de '+m+' ainda é o padrão (0,75 / 0,50) e serve só de referência.');
 }
 avisos.forEach(a=>h+=`<div class="nota av">${a}</div>`);
 const L=LIM[limSel];
 h+=`<div class="limsel"><span class="mut">Estilos para o limitador:</span>`+Object.entries(LIM).map(([k,v])=>`<button data-l="${k}" aria-pressed="${k===limSel}">${v.nome} <span class="fa">(${v.en})</span>${k===atleta?' · o teu':''}</button>`).join('')+`</div>
 <div class="fis"><div><b>${L.nome} (${L.en})</b> — ${L.fis}</div><div class="mut"><b>Sinais no Moxy:</b> ${L.sinais}. <b>Adaptações-alvo:</b> ${L.alvo}.</div><div class="mut"><b>Estrutura dentro do intervalo:</b> ${L.estr} <span class="fa">${PK_G}</span></div></div>`;
 h+='<h2>Limitador × zona</h2><div class="wrap" style="max-height:none"><table class="mtz"><thead><tr><th style="width:130px;cursor:default">Zona</th>';
 Object.keys(LIM).forEach(k=>h+=`<th class="${k===limSel?'sel':''}" style="cursor:default">${LIM[k].nome}${k===atleta?' · o teu':''}</th>`);
 h+='</tr></thead><tbody>';
 ZONAS.forEach(([z,dz])=>{h+=`<tr><td><span class="zb" style="background:var(--${z.toLowerCase()})"></span><b>${z}</b><div class="fa" style="font-size:12px">${dz}</div></td>`;
  Object.keys(LIM).forEach(k=>{const c=MATRIZ[k][z];h+=`<td class="${k===limSel?'sel':''}"><div>${c.o}</div><div class="mut" style="margin-top:4px"><b>Ajuste:</b> ${c.a}</div></td>`});h+='</tr>'});
 h+='</tbody></table></div>';
 const lista=classes(d,run);
 if(catSel&&!lista.some(x=>x[1]===catSel&&(!zSel||x[0]===zSel)))catSel='';
 const zn=run?{Z1:'< 85 % CP',Z2:'75–100 % CP',Z3:'> CP'}:{Z1:'< BP1 · LIT',Z2:'BP1–BP2 · MIT',Z3:'> BP2 · HIIT'};
 h+=`<div class="tth"><h2>Tipos de treino por zona</h2><div class="zsel"><div class="seg" role="group" aria-label="Zona">`+
  [['','Todas'],['Z1','Z1'],['Z2','Z2'],['Z3','Z3']].map(([k,t])=>`<button type="button" data-z="${k}" aria-pressed="${k===zSel}">${k?`<span class="zb" style="background:var(--${k.toLowerCase()});margin:0"></span>${t} <span class="fa d">${zn[k]}</span>`:t}</button>`).join('')+
  `</div><label class="cat">Categoria <select id="trCat"><option value="">Todas</option>`+
  lista.filter(x=>!zSel||x[0]===zSel).map(x=>`<option value="${esc(x[1])}"${x[1]===catSel?' selected':''}>${esc(x[1])} · ${x[0]}</option>`).join('')+
  `</select></label></div></div>`;
 const nomeZ=run?{Z1:'Z1 · abaixo de 85 % do CP',Z2:'Z2 · 75–100 % do CP',Z3:'Z3 · acima do CP'}:{Z1:'Z1 · abaixo do BP1 (LIT)',Z2:'Z2 · entre BP1 e BP2 (MIT)',Z3:'Z3 · acima do BP2 (HIIT)'};
 let zAnt='';
 for(const [z,cl,lo,hi,pct,estr,w] of lista){
  if(zSel&&z!==zSel)continue;
  if(catSel&&cl!==catSel)continue;
  if(z!==zAnt){if(zAnt)h+='</div>';zAnt=z;h+=`<div class="zh2"><span class="zb" style="background:var(--${z.toLowerCase()})"></span>${nomeZ[z]}</div><div class="cards">`;}
  const wr=(WR_LIM[limSel]||{})[cl]||WR[cl], es=L.c[cl]||{},
   fc=run?{v:'—',o:'padrão: sem FC de limiar'}:fcTxt(d,z,lo,hi,cl), a=run?{v:'—',o:'sem DFA na corrida'}:a1Txt(d,z,lo,hi),
   rf=run?{v:'—',o:'sem respiração medida'}:rfTxt(d,lo,hi), rp=rpeTxt(d,cl,lo,hi);
  const marca=es.p?'<span class="pri">Prioritário</span>':(es.e?'<span class="evi">A evitar</span>':'');
  const al=(k,v,o)=>`<div class="al"><div class="k">${k}</div><div class="v">${v}</div><div class="o">${o||''}</div></div>`;
  const fm=FMT.filter(f=>f.cls.includes(cl)&&!f.na);
  const rg=regrasDaClasse(cl), ax=(TR.auxiliares||[]).filter(t=>AUX_CLS[t.training_type_code]===cl);
  const ctx={d,run,z,cl,lo,hi};
  const exs=[...fm.map(f=>fmtEx(f,d,run,ctx)),...rg.map(g=>regraEx(g,ctx)),...ax.map(auxEx)].sort((a,b)=>ORD[a.c]-ORD[b.c]);
  h+=`<article class="card"><header><span class="cl">${cl}</span>${marca}</header>
   <div class="wr"><span class="k">Work : rest</span> <b>${wr[0]}</b> <span class="fa">· razão ${wr[1]} · ${estr}</span></div>
   <div class="alvos">${al('Potência',potTxt(lo,hi),pct)}${al('FC',fc.v,fc.o)}${al('Respiração',rf.v,rf.o)}${al('RPE',rp.v,rp.o)}${al('α1',a.v,a.o)}${al('W′',w,/\d+ %/.test(w)&&cp.wp_j?'W′ = '+kj(cp.wp_j):'')}</div>
   ${es.t?`<p class="estl">${es.t}${es.f?` <span class="fa">— ${es.f}</span>`:''}</p>`:''}
   ${exs.length?`<div class="exs"><div class="t">Exemplos (Buchheit e catálogo anterior) · alvos para o teu perfil</div><div class="exg">${exs.map(e=>e.h).join('')}</div></div>`:''}
  </article>`;
 }
 h+='</div><p class="fa" style="font-size:12px;margin-top:10px;max-width:68ch">LIT, MIT e HIIT: modelo de três zonas de Laursen e Buchheit (LIT: lactato &lt; 2,5 mmol/L, FC &lt; 80 % da máx; MIT: 2,5–4 mmol/L, 80–90 %; HIIT: &gt; 4 mmol/L, &gt; 90 %). Aqui as zonas são as dos teus limiares BP1 e BP2. P<sub>IncTest</sub> = potência final do teste incremental; aqui, o último degrau do teste Moxy gravado. Catálogo anterior: data/training_master.db. Estilos: Peikon, Training The Delivery / Utilization / Respiratory Limited Athlete e Extended Desaturation Training. Exemplos: Laursen e Buchheit, Science and Application of High-Intensity Interval Training (figuras 4.13–4.17; tabelas 12.1, 16.5 e 16.6).</p>';
 el.innerHTML=h;
 el.querySelectorAll('.limsel button').forEach(b=>b.onclick=()=>{limSel=b.dataset.l;trRender();});
 el.querySelectorAll('.zsel button').forEach(b=>b.onclick=()=>{zSel=b.dataset.z;trRender();});
 const sc=el.querySelector('#trCat');if(sc)sc.onchange=()=>{catSel=sc.value;trRender();};
}

function trTabs(){
 const t=document.getElementById('trTabs');
 t.innerHTML=['Bike','Row','Ski','Run'].map(m=>`<button role="tab" data-m="${m}" aria-selected="${m===trMod}">${m}</button>`).join('');
 t.querySelectorAll('button').forEach(b=>b.onclick=()=>{trMod=b.dataset.m;limSel=null;trTabs();trRender();});
}

(function(){
 fetch('/api/training/perfil').then(r=>r.json()).then(function(d){
  TR=d;
  const addT=document.getElementById('addTipo');
  (d.classes||[]).forEach(c=>{const o=document.createElement('option');o.value=c;o.textContent=c;addT.appendChild(o);});
  trTabs();trRender();
 }).catch(function(e){
  document.getElementById('trConteudo').innerHTML='<div class="nota av">Perfil de treino indisponível: '+esc(e.message)+'</div>';
 });
 trCarregarBiblioteca();
})();

// ── Biblioteca pessoal ────────────────────────────────────────────────────
function trCarregarBiblioteca(){
  fetch('/api/training/biblioteca').then(r=>r.json()).then(function(d){
    const box=document.getElementById('trBiblioteca');
    if(!box) return;
    const ps=(d.protocolos||[]).filter(p=>p.ativo);
    if(!ps.length){ box.innerHTML='(sem treinos adicionados)'; return; }
    box.innerHTML='<div style="display:flex;flex-wrap:wrap;gap:8px;">'+ps.map(function(p){
      const rpe=p.alvo_rpe_min!=null?(p.alvo_rpe_min+(p.alvo_rpe_max!=null&&p.alvo_rpe_max!==p.alvo_rpe_min?'–'+p.alvo_rpe_max:'')):null;
      return '<div style="border:1px solid #30363d;border-radius:6px;padding:8px 10px;width:200px;">'
        +'<div style="font-size:10px;color:#8b949e;font-weight:600;">'+esc(String(p.modalidade||'').toUpperCase())+(p.zona?' · '+esc(p.zona):'')+'</div>'
        +'<div style="font-size:12px;font-weight:600;color:#c9d1d9;margin:3px 0;">'+esc(p.nome)+'</div>'
        +(p.tipo_treino?'<div style="font-size:10px;color:#8b949e;">'+esc(p.tipo_treino)+'</div>':'')
        +(p.descricao?'<div style="font-size:10px;color:#8b949e;">'+esc(p.descricao)+(p.instrucoes?' : '+esc(p.instrucoes):'')+'</div>':'')
        +(rpe?'<div style="font-size:10px;color:#8b949e;">RPE '+esc(rpe)+'</div>':'')
        +'</div>';
    }).join('')+'</div>';
  }).catch(function(){});
}

// "7–8", "7-8" ou "7" -> [7, 8]
function trRpe(txt){
  const n=String(txt||'').replace(/,/g,'.').match(/\d+(\.\d+)?/g);
  if(!n) return [null,null];
  const a=+n[0], b=n.length>1?+n[1]:a;
  return [Math.min(a,b),Math.max(a,b)];
}

function trSalvarBiblioteca(){
  const v=id=>((document.getElementById(id)||{}).value||'').trim();
  const nome=v('addNome'), mod=v('addMod'), st=document.getElementById('trAddStatus');
  if(!nome||!mod){ st.textContent='Nome e modalidade obrigatórios.'; return; }
  const [rmin,rmax]=trRpe(v('addRpe'));
  const payload={
    nome, modalidade: mod.charAt(0).toUpperCase()+mod.slice(1),
    tipo_treino:v('addTipo')||null, zona:v('addZona')||null,
    descricao:v('addWork')||null, instrucoes:v('addRec')||null,
    alvo_rpe_min:rmin, alvo_rpe_max:rmax, prioridade:'possível',
  };
  st.textContent='a salvar…';
  fetch('/api/training/biblioteca',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
    .then(r=>r.json()).then(function(d){
      if(d.status==='ok'){ st.textContent='✓ Salvo.'; trCarregarBiblioteca(); }
      else st.textContent='Erro: '+(d.mensagem||'?');
    }).catch(function(e){ st.textContent='Erro: '+e.message; });
}
"""


def render():
    from flask import render_template_string
    return render_template_string(page('Training', SLUG, BODY, JS))
