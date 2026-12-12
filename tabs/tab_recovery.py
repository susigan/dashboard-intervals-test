"""tab_recovery.py — prescrição diária a partir do HRV.

Cinco modelos, mas não cinco opiniões independentes: quatro saem todos do
LnRMSSD da manhã. A tab é construída à volta dessa distinção — a síntese
pesa por FAMÍLIA, e cada modelo mostra-se por si num dropdown.
"""

from tabs.base import page

SLUG = 'recovery'

BODY = """
<div class="rcpg">

<h1>Recovery</h1>
<div class="controls">
  <label class="sel">Janela
    <select id="rcDias" onchange="rcMudaJanela()">
      <option value="90">90 dias</option>
      <option value="180" selected>180 dias</option>
      <option value="365">1 ano</option>
      <option value="730">2 anos</option>
    </select>
  </label>
  <span id="rcEstado" class="mut"></span>
</div>

<style>
/* Tab Recovery. Estados de decisão: verde = forte, âmbar = moderado,
   vermelho = recuar, e só para isso. Melhor/pior que o habitual usa uma
   escala azul ↔ vermelho (legível com daltonismo vermelho-verde). */
.rcpg { --grn:#3FB950; --amb:#D29922; --red:#F85149; --neu:#30363d;
  --mut:#9198a1; --ink:#e6e6e6; --band:rgba(145,152,161,.16);
  --mel:#58A6FF; --pio:#F47067; --sh:rgba(255,255,255,.035);
  --sup:#161b22; --lin:#30363d; }
.rcpg p, .rcpg .alerta { max-width:72ch; text-wrap:pretty; }
.rcpg h2, .rcpg h3 { text-wrap:balance; }
.rcpg p.mut { max-width:62ch; }   /* letra pequena: menos caracteres cabem em 72ch */
.rcpg h2 { margin-top:34px; }
.rcpg h3 { text-transform:none; letter-spacing:0; font-size:14px; color:#c9d1d9;
  margin:20px 0 6px; }
.rcpg th { cursor:default; position:static; text-transform:none; font-size:12px; }
.rcpg th:hover { color:#8b949e; }
.rcpg td { font-size:12px; }
.rcpg .mut { color:var(--mut); font-size:12px; }
.rcpg .tsc { overflow-x:auto; }
.rcpg abbr { text-decoration:underline dotted; text-underline-offset:3px; cursor:help; }
.rcpg details > summary { cursor:pointer; font-size:13px; color:#9198a1;
  padding:10px 0; min-height:44px; display:flex; align-items:center; }
.rcpg details > summary:hover { color:#c9d1d9; }
.rcpg details > summary::-webkit-details-marker { display:none; }
.rcpg details > summary { list-style:none; }
.rcpg details > summary::before { content:''; width:6px; height:6px; flex:none;
  border-right:2px solid currentColor; border-bottom:2px solid currentColor;
  transform:rotate(-45deg); margin:0 12px 0 2px; transition:transform .15s ease-out; }
.rcpg details[open] > summary::before { transform:rotate(45deg); }
.rcpg .dot { display:inline-block; width:9px; height:9px; border-radius:50%;
  margin-right:6px; vertical-align:baseline; }
.rcpg .sw { display:inline-block; width:10px; height:10px; border-radius:2px;
  margin-right:5px; vertical-align:-1px; }
.rcpg .alerta { font-size:12px; margin:6px 0 0; color:var(--ink); }
.rcpg .alerta b { color:var(--amb); }

/* bloco de decisão */
.rcpg .dec { border:1px solid var(--lin); border-radius:10px; background:var(--sup);
  padding:16px 20px; margin:6px 0 20px; min-height:120px; max-width:1180px; }
.rcpg .dec .grade { display:grid; grid-template-columns:minmax(0,1fr) minmax(280px,340px);
  grid-template-areas:"cab lado" "sin lado"; gap:4px 36px; align-items:start; }
.rcpg .dec .cab { grid-area:cab; }
.rcpg .dec .lado { grid-area:lado; padding-top:6px; }
.rcpg .dec .sinais { grid-area:sin; }
@media (max-width:900px){
  .rcpg .dec .grade { grid-template-columns:1fr; grid-template-areas:"cab" "lado" "sin"; }
}
.rcpg .dec .q { font-size:12px; color:var(--mut); }
.rcpg .dec .ver { font-size:34px; font-weight:700; line-height:1.1; margin:4px 0 6px;
  display:flex; align-items:center; gap:10px; }
.rcpg .dec .ver svg { width:28px; height:28px; flex:none; }
.rcpg .dec .por { font-size:14px; color:var(--ink); max-width:62ch; }
.rcpg .dec .sinais { margin:12px 0 0; padding:10px 0 0; list-style:none;
  border-top:1px solid var(--lin); }
.rcpg .dec .sinais li { font-size:13px; padding:5px 0; display:grid;
  grid-template-columns:170px 104px minmax(0,72ch); gap:10px; align-items:baseline; }
.rcpg .dec .sinais li .k { color:var(--mut); }
.rcpg .dec .chip { display:inline-flex; align-items:center; gap:4px; font-weight:600;
  font-size:12px; white-space:nowrap; }
.rcpg .dec .chip svg { width:13px; height:13px; flex:none; }
.rcpg .dec .faixas { margin-top:16px; }
.rcpg .skel { color:var(--mut); font-size:13px; }
.rcpg .dec.erro { border-color:var(--red); }
.rcpg .dec button { background:#1c2331; border:1px solid var(--lin); color:#58A6FF;
  padding:8px 14px; border-radius:6px; font-size:13px; cursor:pointer; min-height:40px; }

.rcpg .kp { display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr));
  gap:10px; margin-bottom:6px; }
.rcpg .kp > div { background:var(--sup); border:1px solid var(--lin); border-radius:8px;
  padding:10px 12px; }
.rcpg .kp .l { font-size:12px; color:var(--mut); }
.rcpg .kp .v { font-size:24px; font-weight:600; margin:4px 0 2px; }
.rcpg .kp .v.t { font-size:18px; margin:7px 0 5px; }
.rcpg .kp .v small { font-size:12px; color:var(--mut); font-weight:400; }
.rcpg .kp .s { font-size:12px; color:var(--mut); }
.rcpg .kp .e { font-size:12px; font-weight:600; margin-top:4px; }
.rcpg .row { display:grid; grid-template-columns:minmax(150px,230px) 1fr 70px;
  gap:10px; align-items:center; font-size:13px; padding:4px 0; }
.rcpg .row .num { text-align:right; }
.rcpg .trk { position:relative; height:12px; background:#21262d; border-radius:3px; }
.rcpg .trk .z { position:absolute; left:50%; top:-2px; bottom:-2px; width:1px;
  background:var(--mut); }
.rcpg .trk .b { position:absolute; top:2px; bottom:2px; border-radius:2px; }
.rcpg .trk .ci { position:absolute; top:5px; height:2px; background:var(--ink); }
.rcpg .trk .pt { position:absolute; top:1px; width:10px; height:10px; margin-left:-5px;
  border-radius:50%; border:2px solid var(--sup); }
.rcpg .hm { display:grid; grid-template-columns:minmax(150px,200px) 1fr; gap:3px 10px;
  font-size:12px; align-items:center; }
.rcpg .hm .cells { display:grid; gap:1px; height:14px; }
.rcpg .hm .cells span { border-radius:1px; }
.rcpg .hm .datas { height:auto; position:relative; display:block; min-height:16px; }
.rcpg .hm .datas span { position:absolute; top:0; font-size:11px; color:var(--mut);
  white-space:nowrap; transform:translateX(-100%); }
.rcpg svg { display:block; width:100%; }
.rcpg #rcSintese table { width:100%; max-width:900px; }
.rcpg .notas { margin:6px 0; padding-left:18px; font-size:13px; max-width:90ch; }
.rcpg .notas li { margin:4px 0; }
@media (max-width:600px){
  .rcpg .row { grid-template-columns:1fr 56px; gap:2px 8px; }
  .rcpg .row > :first-child { grid-column:1 / -1; }
  .rcpg .hm { grid-template-columns:1fr; }
  .rcpg .hm > span:empty { display:none; }
  .rcpg .dec .ver { font-size:28px; }
  .rcpg .dec .sinais li { grid-template-columns:auto 1fr; gap:2px 10px; }
  .rcpg .dec .sinais li > :last-child { grid-column:1 / -1; }
}
</style>

<!-- 1. a decisão: uma só resposta, a da síntese de 7 dias -->
<div id="rcDecisao" class="dec" aria-live="polite"><p class="skel">A carregar os dados de recuperação…</p></div>

<div id="rcCorpo" hidden>
<!-- 2. há quanto tempo se está assim -->

<!-- 3. os números de hoje contra a tua faixa -->
<div id="rcKpis" class="kp"></div>

<h2>O que está a puxar, 7 dias contra o mês anterior</h2>
<p class="mut" style="margin:0 0 6px;">Média dos últimos 7 dias contra os 28 antes deles, em desvios-padrão. Azul: melhor que o habitual. Vermelho: pior. FC de repouso invertida: descer é bom.</p>
<div id="rcPuxa"></div>

<h2>Fisiologia em repouso: HRV, FC e CV juntos</h2>
<p class="mut" style="margin:0 0 6px;">Linha: média de 7 dias. Faixa: média de 60 dias ± 1 SD. Pontos laranja: HRV mais de 1,5 SD acima (atenção, não prontidão).</p>
<div class="chartbox"><svg id="rcFis" role="img" aria-label="Tendência, HRV, FC de repouso, CV do HRV e HRV normalizado"></svg></div>
<div id="rcLegFis"></div>
<details><summary>Ver os últimos 14 dias em tabela</summary><div id="rcFisTab" class="tsc"></div></details>

<h2>Como te sentiste, dia a dia</h2>
<p class="mut" style="margin:0 0 6px;">Últimos 60 dias. Cada dia contra os 60 dias anteriores: azul acima de 0,5 SD, vermelho abaixo, cinzento no habitual. Escalas 1–5 com 5 = ótimo.</p>
<div id="rcMapa" class="hm"></div>
<div class="legend" style="margin-top:8px"><span><i style="background:var(--mel)"></i>melhor que o habitual</span><span><i style="background:var(--neu)"></i>habitual</span><span><i style="background:var(--pio)"></i>pior que o habitual</span><span><i style="background:var(--red);clip-path:polygon(50% 100%,0 0,100% 0)"></i>doente</span></div>

<h2>O que baixa (ou sobe) o teu HRV de manhã</h2>
<div id="rcAnda"></div>

<!-- 4. a evidência: como os modelos chegam lá -->
<h2>Como os modelos chegam lá</h2>
<div id="rcSintese"></div>
<h3>Sinal do dia e síntese de 7 dias</h3>
<p class="mut" style="margin:0 0 6px;">A de 7 dias troca o Altini do dia pela média de 7 dias contra a faixa de 60 dias, o β pela sua média de 7 dias, e o <abbr title="Potência da banda de alta frequência do HRV (actividade parassimpática)">HF power</abbr> e o wellness pela média dos votos de 7 dias. Reage menos a um dia mau isolado, por isso é a recomendação.</p>
<div id="rcS7k" class="kp"></div>
<div class="chartbox"><svg id="rcS7" role="img" aria-label="Estado e score da síntese do dia e da síntese de 7 dias"></svg></div>

<h2><abbr title="Logaritmo natural do rMSSD, a variabilidade da frequência cardíaca da manhã">LnRMSSD</abbr> e a banda</h2>
<div class="chartbox">
  <canvas id="rcCanvas" height="300" role="img" aria-label="LnRMSSD média de 7 dias com a banda SWC"></canvas>
</div>
<div id="rcLegenda"></div>
<details><summary>Ver os últimos 14 dias em tabela</summary><div id="rcCanvasTab" class="tsc"></div></details>

<h2>Os modelos, um a um</h2>
<details><summary>Glossário dos termos</summary><div id="rcGlossario"></div></details>
<div id="rcModelos"></div>

<!-- 5. análise de fundo: não é para todas as manhãs -->
<details id="rcAnalise" style="margin-top:28px;border-top:1px solid #21262d;">
<summary>Análise: correlações entre treino, hábitos e HRV</summary>
<h3>Do dia e em médias de 7 dias</h3>
<div id="rcCorr7" class="tsc"></div>
<h3>Treino e hábitos contra o HRV, por atraso</h3>
<div id="rcCorrelacoes"></div>
<h3>Qual dos modelos acompanha melhor o treino?</h3>
<div id="rcCorrModelos"></div>
</details>

<h3>Qualidade dos dados</h3>
<div id="rcCobertura"></div>
</div>

</div>
"""

JS = r"""
let RC = null;

// ── vocabulário único da decisão ─────────────────────────────────────
// Um só conjunto de três estados para TODA a tab. Os modelos têm os seus
// nomes nativos (HIGH, pico, Fadiga…), que aparecem como texto secundário.
const RC_COR = {carga:'var(--grn)', moderado:'var(--amb)', recuar:'var(--red)'};
const RC_ROT = {carga:'Treinar forte', moderado:'Treino moderado', recuar:'Recuar'};
const RC_CURTO = {carga:'Forte', moderado:'Moderado', recuar:'Recuar'};
const RC_JAV = {HIGH:'Forte', LOW:'Leve', REST:'Descanso'};
// cores para canvas (não lê variáveis CSS)
const RC_HEX = {mel:'#58A6FF', pio:'#F47067', red:'#F85149', grn:'#3FB950',
  amb:'#D29922', mut:'#9198a1', ink:'#c9d1d9', roxo:'#BC8CFF'};

function rcN(v, d){ return v==null||isNaN(v) ? '—' : (+v).toFixed(d==null?2:d).replace('.',','); }
function rcSinal(v, d){ return v==null ? '—' : (v>0?'+':'')+rcN(v,d); }
function rcEstadoDoVoto(v){ return v==null ? null : v>0.3 ? 'carga' : v<-0.3 ? 'recuar' : 'moderado'; }
function rcDot(cor){ return '<span class="dot" style="background:'+cor+'"></span>'; }
function rcHojeISO(){ const d=new Date(); const z=n=>(n<10?'0':'')+n;
  return d.getFullYear()+'-'+z(d.getMonth()+1)+'-'+z(d.getDate()); }
function rcMetodo(textos){
 const t=(textos||[]).filter(Boolean);
 if(!t.length) return '';
 return '<details><summary>Método</summary>'
  +t.map(x=>'<p class="mut" style="margin:0 0 8px">'+x+'</p>').join('')+'</details>';
}
function rcAlerta(txt){ return '<p class="alerta"><b>Atenção:</b> '+txt+'</p>'; }

// Ícones desenhados (o mesmo traço nos três), em vez de glifos.
function rcIcone(e){
 const p = e==='carga' ? '<path d="M6 14.5l5 5L22 8"/>'
         : e==='recuar' ? '<path d="M14 5v17M7.5 15.5L14 22l6.5-6.5"/>'
         : '<path d="M6 14h16"/>';
 return '<svg viewBox="0 0 28 28" fill="none" stroke="'+(RC_COR[e]||'var(--mut)')
  +'" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+p+'</svg>';
}

// Marcas do eixo X por espaço em píxeis: de trás para a frente, a partir
// de hoje, com pelo menos minPx entre elas.
function rcTicks(n, gw, minPx){
 const porDia=gw/Math.max(1,n-1);
 const passo=Math.max(1, Math.ceil((minPx||56)/porDia));
 const r=[]; for(let i=n-1;i>=0;i-=passo) r.push(i);
 return r;
}

// Nomes legíveis para as séries que a API devolve com o nome da coluna.
const RC_NOME_BASE = {
 kj:'Trabalho (kJ)', tss:'Carga (TSS)', horas:'Horas de treino',
 distancia_km:'Distância (km)', n_sessoes:'Nº de sessões',
 atl:'Fadiga aguda (ATL)', ctl:'Forma crónica (CTL)', tsb:'Frescura (TSB)',
 atl_pmc:'Fadiga aguda (ATL, PMC)', ctl_pmc:'Forma crónica (CTL, PMC)',
 tsb_pmc:'Frescura (TSB, PMC)', hf_power:'HF power', rhr:'FC de repouso',
 sono_h:'Horas de sono', sono_qualidade:'Qualidade do sono',
 fadiga:'Cansaço / vontade de treinar', dores:'Cansaço muscular',
 stress:'Stress do dia', humor:'Humor', wellness:'Wellness (voto)', peso:'Peso',
 lnrmssd:'LnRMSSD', plews:'Plews', altini:'Altini', javaloyes:'Javaloyes',
 kiviniemi:'Kiviniemi', pslope:'PSlope', beta:'Modelo β'
};
function rcNome(k){
 k=String(k);
 if(RC_NOME_BASE[k]) return RC_NOME_BASE[k];
 let m=k.match(/^ftlm_g([\d.]+)$/);
 if(m) return 'Memória de carga (FTLM, γ '+m[1].replace('.',',')+')';
 m=k.match(/^(.+)_media_(\d+)d$/);
 if(m && RC_NOME_BASE[m[1]]) return RC_NOME_BASE[m[1]]+', média '+m[2]+' d';
 return k;
}
// troca os nomes de coluna dentro das frases geradas pela API
function rcHumano(txt){
 return String(txt).replace(/\b(ftlm_g[\d.]+|[a-z]+(?:_[a-z]+)*_media_\d+d|atl_pmc|ctl_pmc|tsb_pmc|hf_power|sono_h|sono_qualidade|n_sessoes|distancia_km|lnrmssd|rhr|kj|tss|atl|ctl|tsb|wellness|stress|humor|dores|fadiga|peso|plews|altini|javaloyes|kiviniemi|pslope)\b/g,
  function(k){ return rcNome(k); });
}

// ── janela: guardada no endereço e no browser ────────────────────────
function rcIniJanela(){
 const sel=document.getElementById('rcDias');
 let v=null;
 try{ v=new URLSearchParams(location.search).get('dias') || localStorage.getItem('rcDias'); }catch(e){}
 if(v && sel.querySelector('option[value="'+v+'"]')) sel.value=v;
}
function rcMudaJanela(){
 const v=document.getElementById('rcDias').value;
 try{ localStorage.setItem('rcDias', v);
  const u=new URL(location.href); u.searchParams.set('dias', v);
  history.replaceState(null,'',u); }catch(e){}
 rcCarregar();
}

function rcCarregar(){
 const est=document.getElementById('rcEstado');
 est.textContent='a carregar…';
 const d=document.getElementById('rcDias').value;
 fetch('/api/recovery/dados?dias='+d).then(function(r){
  if(!r.ok) throw new Error('o servidor respondeu '+r.status);
  return r.json();
 }).then(function(x){
  RC=x;
  if(x.status!=='ok'){
   est.textContent='';
   document.getElementById('rcCorpo').hidden=true;
   document.getElementById('rcDecisao').innerHTML='<p class="q">Sem dados para decidir</p>'
    +'<p class="por">'+rc7Esc(x.motivo||x.mensagem||'A API não devolveu dados de HRV para esta janela.')+'</p>';
   return;
  }
  const p=x.periodo;
  est.textContent=p.n_com_hrv+' de '+p.n_dias+' dias com HRV ('
   +rcN(p.cobertura_pct,1)+' %) · de '+rc7D(p.de)+' a '+rc7D(p.ate);
  document.getElementById('rcCorpo').hidden=false;
  const passos=[rcDecisao, rcSintese, rcGrafico, rcModelos,
   rcGlossario, rcCorrelacoes, rcCobertura, rc7Tudo];
  passos.forEach(function(f){ try{ f(); }catch(e){ console.error(f.name, e); } });
 }).catch(function(e){ est.textContent=''; rcErro(e.message); });
}

// ── 1. a decisão ─────────────────────────────────────────────────────
// Uma resposta: a síntese de 7 dias. Tudo o que discorda dela aparece
// por baixo, escrito, como sinal — não como outro veredicto.
function rcDecisao(){
 const box=document.getElementById('rcDecisao');
 box.classList.remove('erro');
 const S=RC.sintese_series, s=RC.sintese||{}, P=RC.painel||{}, ps=RC.pslope||{};
 const N=(RC.datas||[]).length, L=N-1, dUlt=RC.datas[L];
 const atraso = dUlt!==rcHojeISO();
 const linhaData='<p class="q">Hoje, '+rc7D(rcHojeISO())+' · última medição '+rc7D(dUlt)+'</p>';
 const avisoData = atraso ? rcAlerta('a medição de hoje ainda não chegou. O veredicto usa os dados até '+rc7D(dUlt)+'.') : '';

 if(s.sem_dados || !S || !S.estado_sete[L]){
  const q=s.qualidade||{};
  box.innerHTML=linhaData
   +'<div class="ver" style="color:var(--amb)">'+rcIcone('moderado')+'Sem prescrição para hoje</div>'
   +'<p class="por">'+rc7Esc(s.leitura||'Não há medições recentes suficientes.')+'</p>'
   +(q.janela?'<p class="mut">'+q.n_recentes+' de '+q.janela+' dias com medição'
     +(q.dias_desde_ultima!=null?' · última há '+q.dias_desde_ultima+' dia(s)':'')+'</p>':'')
   +(s.motivos||[]).map(m=>rcAlerta(rc7Esc(m))).join('')
   +(s.o_que_fazer?'<p class="por" style="margin-top:8px"><b>'+rc7Esc(s.o_que_fazer)+'</b></p>':'')
   +avisoData;
  return;
 }

 const e7=S.estado_sete[L], sc=S.sete[L], eD=S.estado_dia[L];
 const sinais=[];   // [rótulo, estado ou null, texto, discorda?]
 sinais.push(['Sinal do dia', eD, (RC_CURTO[eD]||'—')+' · score '+rcSinal(S.dia[L])
   +(eD&&eD!==e7?'. Mais nervoso que o de 7 dias: mudou '+rcTrocas(S.estado_dia)+' vezes nesta janela.':''),
   !!eD && eD!==e7]);
 if(P.ok && P.conselho){
  const c=P.conselho;
  const est={verde:'carga', laranja:'moderado', vermelho:'recuar'}[c.nivel]||null;
  const disc = (est==='recuar' && e7!=='recuar') || (est!=='recuar' && est && e7==='recuar');
  sinais.push(['HRV e FC contra a tua faixa', est==='carga'?'carga':est,
   rc7Esc(c.texto), disc]);
 }
 if(ps.ok){
  const z=ps.zona_actual;
  const est = ['Fadiga','NFOR crítico'].indexOf(z)>=0 ? 'recuar'
            : z==='Declínio leve' ? 'moderado'
            : ['Recuperação','Supercompensação'].indexOf(z)>=0 ? 'carga' : null;
  const disc = (est==='recuar' && e7!=='recuar') || (est==='carga' && e7==='recuar');
  sinais.push(['Persistência (PSlope)', est, rc7Esc(z)+' há '+ps.dias_na_zona+' dia(s)'
   +(ps.vs_media_historica?' ('+rcN(ps.vs_media_historica,1)+'× a tua média)':'')+': '
   +rc7Esc((ps.leitura||{}).significa||'')+(disc&&est==='recuar'?'. Vigiar amanhã.':''), disc]);
 }
 if(P.ok && P.conselho && P.conselho.doente)
  sinais.push(['Doente', 'recuar', 'marcaste doente na folha', e7!=='recuar']);

 const nDisc=sinais.filter(x=>x[3]).length;
 const conf = nDisc===0 ? 'Confiança alta: os outros sinais concordam.'
            : nDisc===1 ? 'Confiança média: 1 sinal discorda (em baixo).'
            : 'Confiança baixa: '+nDisc+' sinais discordam (em baixo).';

 // perto de um limiar?
 let perto='';
 if(sc!=null){
  if(e7!=='carga' && 0.5-sc<=0.1) perto=' Perto do limiar de Forte (0,5).';
  else if(e7!=='recuar' && sc-(-0.2)<=0.1) perto=' Perto do limiar de Recuar (−0,2).';
 }

 box.innerHTML='<div class="grade"><div class="cab">'+linhaData
  +'<div class="ver" style="color:'+RC_COR[e7]+'">'+rcIcone(e7)+RC_ROT[e7]+'</div>'
  +'<p class="por">Pela síntese de 7 dias dos modelos de HRV (score '+rcSinal(sc)+').'+perto+' '+conf+'</p>'
  +avisoData+'</div>'
  +'<div class="lado"><svg id="rcGauge" role="img" aria-label="Score '+rcSinal(sc)+' entre −1 e +1; recuar abaixo de −0,2, forte acima de 0,5"></svg>'
  +'<div class="faixas"><p class="mut" style="margin:0 0 2px">Últimos 21 dias da recomendação</p>'
  +'<svg id="rcFaixas" role="img" aria-label="Recomendação de cada um dos últimos 21 dias"></svg></div></div>'
  +'<ul class="sinais">'+sinais.map(function(x){
    const chip = x[1] ? '<span class="chip" style="color:'+RC_COR[x[1]]+'">'+rcIcone(x[1])+RC_CURTO[x[1]]+'</span>'
                      : '<span class="chip" style="color:var(--mut)">—</span>';
    return '<li><span class="k">'+x[0]+'</span>'+chip+'<span>'
     +(x[3]?'<b>Discorda.</b> ':'<b>Concorda.</b> ')+x[2]+'</span></li>'; }).join('')+'</ul></div>';
 rcDesenhaDecisao();
 try{ localStorage.setItem('rcUltimo', JSON.stringify({d:dUlt, e:e7, sc:sc})); }catch(e){}
}

function rcTrocas(e){ let c=0,a=null; (e||[]).forEach(v=>{ if(v){ if(a&&v!==a) c++; a=v; } }); return c; }

// o mostrador do score e as três faixas dos últimos 21 dias
function rcDesenhaDecisao(){
 if(!RC||!RC.sintese_series) return;
 const S=RC.sintese_series, N=RC.datas.length, L=N-1;
 const g=document.getElementById('rcGauge');
 if(g){
  const W=g.clientWidth||300, pl=8, pr=8, gw=W-pl-pr, x=v=>pl+(v+1)/2*gw, sc=S.sete[L];
  let o='';
  [[-1,-0.2,'var(--red)'],[-0.2,0.5,'var(--amb)'],[0.5,1,'var(--grn)']].forEach(function(z){
   o+='<rect x="'+x(z[0])+'" y="22" width="'+(x(z[1])-x(z[0])-2)+'" height="10" rx="3" fill="'+z[2]+'" opacity="0.35"/>'; });
  [['Recuar',-0.6],['Moderado',0.15],['Forte',0.75]].forEach(function(t){
   o+='<text x="'+x(t[1])+'" y="14" font-size="12" text-anchor="middle" fill="var(--mut)">'+t[0]+'</text>'; });
  [[-0.2,'−0,2'],[0.5,'0,5']].forEach(function(t){
   o+='<text x="'+x(t[0])+'" y="48" font-size="11" text-anchor="middle" fill="var(--mut)">'+t[1]+'</text>'; });
  if(sc!=null){
   const cx=x(Math.max(-1,Math.min(1,sc)));
   o+='<line x1="'+cx+'" x2="'+cx+'" y1="18" y2="36" stroke="var(--ink)" stroke-width="3" stroke-linecap="round"/>';
  }
  g.setAttribute('viewBox','0 0 '+W+' 52'); g.setAttribute('height',52); g.innerHTML=o;
 }
 const f=document.getElementById('rcFaixas');
 if(f){
  const D=Math.min(21,N), i0=N-D, W=f.clientWidth||320, pl=70, gw=W-pl-8;
  const x=i=>pl+(i-i0+0.5)/D*gw, lane={carga:10,moderado:28,recuar:46};
  let o='';
  [['carga','Forte'],['moderado','Moderado'],['recuar','Recuar']].forEach(function(r){
   o+='<text x="0" y="'+(lane[r[0]]+4)+'" font-size="12" fill="var(--mut)">'+r[1]+'</text>'
    +'<line x1="'+pl+'" x2="'+(pl+gw)+'" y1="'+lane[r[0]]+'" y2="'+lane[r[0]]+'" stroke="#21262d"/>'; });
  let p='';
  for(let i=i0;i<N;i++){ const e=S.estado_sete[i]; if(!e) continue;
   p+=(p?'L':'M')+x(i).toFixed(1)+','+lane[e]; }
  if(p) o+='<path d="'+p+'" fill="none" stroke="var(--mut)" stroke-width="1" opacity="0.5"/>';
  for(let i=i0;i<N;i++){ const e=S.estado_sete[i]; if(!e) continue;
   const hoje=i===N-1;
   o+='<circle cx="'+x(i).toFixed(1)+'" cy="'+lane[e]+'" r="'+(hoje?6:4)+'" fill="'+RC_COR[e]+'"'
    +(hoje?' stroke="var(--ink)" stroke-width="2"':' stroke="var(--sup)" stroke-width="2"')
    +'><title>'+rc7D(RC.datas[i])+': '+RC_CURTO[e]+'</title></circle>'; }
  o+='<text x="'+x(i0)+'" y="70" font-size="11" text-anchor="middle" fill="var(--mut)">'+rc7D(RC.datas[i0])+'</text>'
   +'<text x="'+x(N-1)+'" y="70" font-size="11" text-anchor="end" fill="var(--ink)">hoje</text>';
  f.setAttribute('viewBox','0 0 '+W+' 74'); f.setAttribute('height',74); f.innerHTML=o;
 }
}

function rcErro(msg){
 const box=document.getElementById('rcDecisao');
 box.classList.add('erro');
 let ult=null; try{ ult=JSON.parse(localStorage.getItem('rcUltimo')||'null'); }catch(e){}
 box.innerHTML='<p class="por"><b>Não consegui carregar os dados de recuperação.</b></p>'
  +'<p class="mut">'+rc7Esc(msg||'')+'</p>'
  +(ult&&ult.e?'<p class="por">Último veredicto conhecido: <b style="color:'+RC_COR[ult.e]+'">'
    +RC_ROT[ult.e]+'</b>, com dados até '+rc7D(ult.d)+'.</p>':'')
  +'<p style="margin-top:10px"><button type="button" onclick="rcCarregar()">Tentar de novo</button></p>';
}

// ── 4. como os modelos chegam lá (o sinal do dia) ────────────────────
const RC_FAM = {lnrmssd:'LnRMSSD (rMSSD da manhã)', hf:'HF power', subjectivo:'Wellness (folha)'};
function rcSintese(){
 const box=document.getElementById('rcSintese');
 const s=(RC||{}).sintese||{};
 if(!s.ok){ box.innerHTML='<p class="mut">'+rc7Esc(s.motivo||'')+'</p>'; return; }
 if(s.sem_dados){ box.innerHTML='<p class="mut">Sem sinal do dia: '+rc7Esc(s.leitura||'')+'</p>'; return; }
 const e=s.estado;
 let h='<p style="font-size:14px;margin:0 0 4px">Sinal do dia: '
  +'<b style="color:'+RC_COR[e]+'">'+RC_CURTO[e]+'</b> <span class="mut">score '+rcSinal(s.score)+'</span></p>'
  +'<p class="mut" style="margin:0 0 8px">'+rc7Esc(s.leitura||'')+'</p>';

 // as famílias, com o peso de cada uma à vista
 h+='<div class="tsc"><table style="max-width:640px"><thead><tr><th>Família</th><th>Voto</th><th>Peso</th><th>Modelos</th></tr></thead><tbody>';
 Object.keys(s.familias||{}).forEach(function(k){
  const f=s.familias[k], st=rcEstadoDoVoto(f.voto);
  h+='<tr><td>'+(RC_FAM[k]||k)+'</td>'
   +'<td>'+rcDot(RC_COR[st])+'<b>'+rcSinal(f.voto)+'</b></td>'
   +'<td class="mut">'+Math.round((s.pesos_usados[k]||0)*100)+' %</td>'
   +'<td class="mut">'+f.n_modelos+(f.unanime?' · unânime':' · dispersão '+rcN(f.dispersao,2))+'</td></tr>';
 });
 h+='</tbody></table></div>';
 (s.avisos||[]).forEach(function(a){ h+=rcAlerta(rc7Esc(a)); });

 // cada modelo, agrupado pela família; o estado no vocabulário comum e o
 // nome nativo do modelo como texto secundário
 const det=(s.detalhe||[]).slice().sort(function(a,b){
  return (a.familia||'').localeCompare(b.familia||''); });
 let fAnt=null;
 h+='<div class="tsc" style="margin-top:10px"><table><thead><tr><th>Modelo</th><th>Hoje</th><th>Valor</th><th>Voto</th></tr></thead><tbody>';
 det.forEach(function(d){
  if(d.familia!==fAnt){ fAnt=d.familia;
   h+='<tr><td colspan="4" class="mut" style="padding-top:12px">'+(RC_FAM[d.familia]||d.familia)+'</td></tr>'; }
  const st=rcEstadoDoVoto(d.voto);
  h+='<tr><td>'+rc7Esc(d.modelo)+'</td>'
   +'<td style="white-space:nowrap">'+rcDot(RC_COR[st])+RC_CURTO[st]+' <span class="mut">('+rc7Esc(d.estado)+')</span></td>'
   +'<td class="mut">'+rcValorHoje(d.modelo)+'</td>'
   +'<td>'+rcSinal(d.voto,1)+'</td></tr>';
 });
 h+='</tbody></table></div>';
 h+=rcMetodo([rc7Esc(s.nota||'')]);
 box.innerHTML=h;
}

// O número que produziu o estado de hoje. Sem isto a tabela diz "abaixo"
// e não diz abaixo de quê, nem por quanto.
function rcValorHoje(modelo){
 const ult=rc7Ult;
 const f=(v,d)=>rcN(v, d==null?2:d);
 if(modelo==='Plews'){
  const m=RC.swc||{};
  return f(ult(m.ln7))+' vs '+f(ult(m.swc_inf))+'–'+f(ult(m.swc_sup));
 }
 if(modelo==='Altini'){
  const a=RC.altini||{};
  const v=ult(RC.lnrmssd), b=ult(a.baseline), s=ult(a.sd);
  return (v!=null&&b!=null&&s) ? f(v)+' vs '+f(b)+' ('+rcSinal((v-b)/s,1)+' SD)' : '—';
 }
 if(modelo==='Javaloyes'){
  const j=RC.javaloyes||{};
  return f(ult(j.ln7))+' vs '+f(ult(j.swc_inf))+'–'+f(ult(j.swc_sup));
 }
 if(modelo==='Kiviniemi'){
  const k=RC.kiviniemi||{};
  return f(ult(k.hf))+' vs ref. '+f(ult(k.referencia));
 }
 if(modelo==='PSlope'){
  const p=RC.pslope||{};
  return 'declive '+f(p.declive_actual,3)+' · '+p.dias_na_zona+' d na zona';
 }
 if(modelo==='Modelo β'){
  const b=RC.beta||{};
  return 'agudo '+f(b.agudo_hoje,1)+' · crónico '+f(b.cronico_hoje,1);
 }
 if(modelo==='Wellness'){
  const wl=RC.wellness||{};
  return (wl.n_campos||0)+' campos';
 }
 return '—';
}

// tabela de texto com os últimos 14 dias (a alternativa ao hover)
function rcTabela14(cols){
 const N=(RC.datas||[]).length;
 let h='<table style="max-width:760px"><thead><tr><th>Data</th>'
  +cols.map(c=>'<th>'+c[0]+'</th>').join('')+'</tr></thead><tbody>';
 for(let i=N-1;i>=Math.max(0,N-14);i--)
  h+='<tr><td>'+rc7D(RC.datas[i])+'</td>'+cols.map(c=>'<td>'+c[1](i)+'</td>').join('')+'</tr>';
 return h+'</tbody></table>';
}

// ── gráfico principal: LnRMSSD, banda SWC e estados ─────────────────
// Uma só figura para a família do LnRMSSD: é o mesmo número visto com
// várias janelas, e lê-se melhor sobreposto.
function rcGrafico(){
 const cv=document.getElementById('rcCanvas');
 if(!cv) return;
 const dpr=window.devicePixelRatio||1;
 const larg=cv.parentNode.clientWidth||820;
 cv.width=larg*dpr; cv.height=300*dpr;
 cv.style.width='100%'; cv.style.height='300px';
 const g=cv.getContext('2d'); g.setTransform(dpr,0,0,dpr,0,0);
 const W=larg, H=300, PL=48, PR=14, PT=12, PB=26;
 const w=W-PL-PR, h=H-PT-PB;
 g.clearRect(0,0,W,H);

 const sw=(RC||{}).swc||{};
 const ln7=sw.ln7||[], sup=sw.swc_sup||[], inf=sw.swc_inf||[];
 const datas=RC.datas||[];
 const n=datas.length;
 if(!n) return;

 let mn=null, mx=null;
 [ln7,sup,inf].forEach(function(s2){ (s2||[]).forEach(function(v){
   if(v==null) return; if(mn===null||v<mn) mn=v; if(mx===null||v>mx) mx=v; }); });
 if(mn===null) return;
 const marg=(mx-mn)*0.12||0.1; mn-=marg; mx+=marg;
 const X=i=>PL+w*i/(n-1);
 const Y=v=>PT+h-(v-mn)/(mx-mn)*h;

 // a prescrição do Javaloyes como fundo: é o contexto em que a linha se lê
 const jpF=((RC||{}).javaloyes||{}).prescricao||[];
 if(jpF.length===n){
  const larguraCol=w/(n-1);
  let ini=0;
  for(let i=1;i<=n;i++){
   if(i<n && jpF[i]===jpF[ini]) continue;
   const p=jpF[ini];
   if(p){
    const c = p==='HIGH'?'rgba(63,185,80,' : p==='REST'?'rgba(248,81,73,' : 'rgba(145,152,161,';
    g.fillStyle=c+(p==='LOW'?'0.06':'0.13')+')';
    g.fillRect(X(ini)-larguraCol/2, PT, (i-ini)*larguraCol, h);
   }
   ini=i;
  }
 }

 g.strokeStyle='#21262d'; g.lineWidth=1;
 for(let i=0;i<=4;i++){ const y=PT+h*i/4;
  g.beginPath(); g.moveTo(PL,y); g.lineTo(PL+w,y); g.stroke(); }

 let st=false;
 g.beginPath();
 for(let i=0;i<n;i++){ const v=sup[i];
  if(v==null){ st=false; continue; }
  st?g.lineTo(X(i),Y(v)):(g.moveTo(X(i),Y(v)),st=true); }
 for(let i=n-1;i>=0;i--){ const v=inf[i];
  if(v==null) continue; g.lineTo(X(i),Y(v)); }
 g.closePath(); g.fillStyle='rgba(145,152,161,0.12)'; g.fill();

 [sup,inf].forEach(function(serie){
  g.strokeStyle=RC_HEX.mut; g.globalAlpha=0.6; g.lineWidth=1;
  g.setLineDash([4,3]); g.beginPath(); let s3=false;
  for(let i=0;i<n;i++){ const v=serie[i];
   if(v==null){ s3=false; continue; }
   s3?g.lineTo(X(i),Y(v)):(g.moveTo(X(i),Y(v)),s3=true); }
  g.stroke(); g.setLineDash([]); g.globalAlpha=1; });

 g.strokeStyle=RC_HEX.ink; g.lineWidth=2; g.beginPath(); st=false;
 for(let i=0;i<n;i++){ const v=ln7[i];
  if(v==null){ st=false; continue; }
  st?g.lineTo(X(i),Y(v)):(g.moveTo(X(i),Y(v)),st=true); }
 g.stroke();

 g.fillStyle=RC_HEX.mut; g.font='11px sans-serif'; g.textAlign='right';
 for(let i=0;i<=4;i++){ const v=mx-(mx-mn)*i/4;
  g.fillText(rcN(v,2), PL-6, PT+h*i/4+4); }
 _rcEixoX(g, X, n, w, H);

 const javRot=jpF.map(p=>p?RC_JAV[p]||p:null);
 rcHover('rcCanvas', PL, w, n, [
  {rot:'LnRMSSD 7 d', v:ln7, cor:RC_HEX.ink, dec:2},
  {rot:'banda sup.', v:sup, cor:RC_HEX.mut, dec:2},
  {rot:'banda inf.', v:inf, cor:RC_HEX.mut, dec:2},
  {rot:'Javaloyes', v:javRot, cor:RC_HEX.mut}]);
 const L=n-1;
 cv.setAttribute('aria-label','LnRMSSD média de 7 dias: '+rcN(rc7Ult(ln7),2)
  +', banda '+rcN(rc7Ult(inf),2)+' a '+rcN(rc7Ult(sup),2)+'. Javaloyes hoje: '+(javRot[L]||'—'));

 document.getElementById('rcLegenda').innerHTML='<div class="legend">'
  +'<span><i style="background:'+RC_HEX.ink+';height:2px;vertical-align:3px"></i>LnRMSSD, média de 7 dias</span>'
  +'<span><i style="background:rgba(145,152,161,.35)"></i>banda <abbr title="Smallest worthwhile change: a variação que se espera de ti quando nada mudou">SWC</abbr> (média de 28 d ± 0,5 SD)</span>'
  +'<span>fundo, Javaloyes:</span>'
  +'<span><i style="background:rgba(63,185,80,.5)"></i>Forte</span>'
  +'<span><i style="background:rgba(145,152,161,.3)"></i>Leve</span>'
  +'<span><i style="background:rgba(248,81,73,.5)"></i>Descanso</span></div>';
 document.getElementById('rcCanvasTab').innerHTML=rcTabela14([
  ['LnRMSSD 7 d', i=>rcN(ln7[i],2)], ['Banda', i=>inf[i]==null?'—':rcN(inf[i],2)+'–'+rcN(sup[i],2)],
  ['Javaloyes', i=>javRot[i]||'—']]);
}

// ── hover e toque ────────────────────────────────────────────────────
const RC_ESC={};
function rcHover(id, PL, w, n, linhas){
 RC_ESC[id]={PL:PL, w:w, n:n, linhas:linhas};
 const cv=document.getElementById(id);
 if(!cv || cv.__hv) return;
 cv.__hv=true;
 cv.style.touchAction='pan-y';
 let tip=document.getElementById(id+'Tip');
 if(!tip){
  tip=document.createElement('div');
  tip.id=id+'Tip';
  tip.style.cssText='display:none;position:absolute;pointer-events:none;'
   +'background:#0d1117;border:1px solid #30363d;border-radius:6px;'
   +'padding:6px 9px;font-size:12px;color:#c9d1d9;z-index:5;white-space:nowrap;';
  (cv.parentNode||document.body).appendChild(tip);
  if(cv.parentNode) cv.parentNode.style.position='relative';
 }
 const mostra=function(ev){
  const e=RC_ESC[id]; if(!e){ tip.style.display='none'; return; }
  const r=cv.getBoundingClientRect();
  const esc=(cv.width/r.width)/(window.devicePixelRatio||1);
  const mx=(ev.clientX-r.left)*esc;
  if(mx<e.PL||mx>e.PL+e.w){ tip.style.display='none'; return; }
  const i=Math.round((mx-e.PL)/e.w*(e.n-1));
  let h='<b>'+rc7D((RC.datas||[])[i]||'')+'</b>';
  e.linhas.forEach(function(l){
   const v=(l.v||[])[i];
   if(v==null) return;
   const txt = typeof v==='number' ? (l.dec!=null ? rcN(v,l.dec) : v) : v;
   h+='<br><span style="color:'+(l.cor||RC_HEX.mut)+';">'+l.rot+'</span> '+txt+(l.un||'');
  });
  tip.innerHTML=h; tip.style.display='block';
  tip.style.left=Math.max(0,Math.min(ev.clientX-r.left+12, r.width-190))+'px';
  tip.style.top=Math.max(4, ev.clientY-r.top-34)+'px';
 };
 cv.addEventListener('pointermove', mostra);
 cv.addEventListener('pointerdown', mostra);
 cv.addEventListener('pointerleave', function(){ tip.style.display='none'; });
}

function _rcCtx(id, alt){
 const cv=document.getElementById(id);
 if(!cv) return null;
 const dpr=window.devicePixelRatio||1;
 const larg=(cv.parentNode&&cv.parentNode.clientWidth)||760;
 if(larg<50) return null;                    // dropdown fechado
 cv.width=larg*dpr; cv.height=alt*dpr;
 cv.style.width='100%'; cv.style.height=alt+'px';
 const g=cv.getContext('2d'); g.setTransform(dpr,0,0,dpr,0,0);
 g.clearRect(0,0,larg,alt);
 return {g:g, W:larg, H:alt};
}

function _rcEixoX(g, X, n, w, H){
 const datas=RC.datas||[];
 g.fillStyle=RC_HEX.mut; g.font='11px sans-serif';
 rcTicks(n, w, 60).forEach(function(k, j){
  g.textAlign = j===0 ? 'right' : 'center';
  g.fillText(rc7D(datas[k]||''), X(k), H-6); });
 g.textAlign='left';
}

// ── β: escala fixa 0–100 ─────────────────────────────────────────────
// β é um percentil: escalar ao min-max faria 48 e 52 parecerem extremos.
function rcGraficoBeta(){
 const o=_rcCtx('rcBeta',150); if(!o) return;
 const b=(RC||{}).beta||{}; if(!b.ok) return;
 const g=o.g, W=o.W, H=o.H, PL=40, PR=60, PT=10, PB=20;
 const w=W-PL-PR, h=H-PT-PB, n=(RC.datas||[]).length;
 const X=i=>PL+w*i/(n-1);
 const Y=v=>PT+h-(v/100)*h;
 g.fillStyle='rgba(88,166,255,0.10)'; g.fillRect(PL,Y(100),w,Y(60)-Y(100));
 g.fillStyle='rgba(244,112,103,0.10)'; g.fillRect(PL,Y(40),w,Y(0)-Y(40));
 g.strokeStyle='#21262d'; g.lineWidth=1;
 [0,25,50,75,100].forEach(function(v){
  g.beginPath(); g.moveTo(PL,Y(v)); g.lineTo(PL+w,Y(v)); g.stroke(); });
 g.strokeStyle=RC_HEX.mut; g.setLineDash([4,3]); g.lineWidth=1.5;
 g.beginPath(); g.moveTo(PL,Y(50)); g.lineTo(PL+w,Y(50)); g.stroke();
 g.setLineDash([]);
 g.strokeStyle=RC_HEX.roxo; g.lineWidth=2; g.beginPath(); let st=false;
 for(let i=0;i<n;i++){ const v=(b.beta||[])[i];
  if(v==null){ st=false; continue; }
  st?g.lineTo(X(i),Y(v)):(g.moveTo(X(i),Y(v)),st=true); }
 g.stroke();
 for(let i=n-1;i>=0;i--){ const v=(b.beta||[])[i];
  if(v==null) continue;
  g.fillStyle=RC_HEX.roxo; g.beginPath(); g.arc(X(i),Y(v),4,0,6.284); g.fill(); break; }
 g.fillStyle=RC_HEX.mut; g.font='11px sans-serif'; g.textAlign='right';
 [0,25,50,75,100].forEach(function(v){ g.fillText(v, PL-5, Y(v)+4); });
 g.textAlign='left';
 g.fillText('fresco', PL+w+6, Y(80)+4);
 g.fillText('mediana', PL+w+6, Y(50)+4);
 g.fillText('fadiga?', PL+w+6, Y(20)+4);
 _rcEixoX(g, X, n, w, H);
 rcHover('rcBeta', PL, w, n, [{rot:'β', v:b.beta, cor:RC_HEX.roxo, dec:0}]);
}

// β agudo e crónico: são diferenças, por isso barras a partir do zero
function rcGraficoBetaTend(){
 const o=_rcCtx('rcBetaTend',120); if(!o) return;
 const b=(RC||{}).beta||{}; if(!b.ok) return;
 const g=o.g, W=o.W, H=o.H, PL=40, PR=14, PT=10, PB=20;
 const w=W-PL-PR, h=H-PT-PB, n=(RC.datas||[]).length;
 let mx=0;
 [b.agudo,b.cronico].forEach(function(s2){ (s2||[]).forEach(function(v){
  if(v!=null && Math.abs(v)>mx) mx=Math.abs(v); }); });
 if(mx<3) mx=3;
 const X=i=>PL+w*i/(n-1);
 const Y=v=>PT+h/2-(v/mx)*(h/2);
 g.strokeStyle='#30363d'; g.lineWidth=1;
 g.beginPath(); g.moveTo(PL,Y(0)); g.lineTo(PL+w,Y(0)); g.stroke();
 const lc=w/n;
 [[b.agudo,RC_HEX.mel,0],[b.cronico,RC_HEX.roxo,1]].forEach(function(par){
  g.fillStyle=par[1]; g.globalAlpha=0.7;
  for(let i=0;i<n;i++){ const v=(par[0]||[])[i];
   if(v==null) continue;
   const y=Y(v), y0=Y(0);
   g.fillRect(X(i)-lc/2+par[2]*lc/2, Math.min(y,y0), Math.max(1,lc/2), Math.abs(y-y0));
  }
  g.globalAlpha=1;
 });
 g.fillStyle=RC_HEX.mut; g.font='11px sans-serif'; g.textAlign='right';
 [mx,0,-mx].forEach(function(v){ g.fillText(v.toFixed(0), PL-5, Y(v)+4); });
 g.textAlign='left';
 _rcEixoX(g, X, n, w, H);
 rcHover('rcBetaTend', PL, w, n, [
  {rot:'agudo', v:b.agudo, cor:RC_HEX.mel, dec:1},
  {rot:'crónico', v:b.cronico, cor:RC_HEX.roxo, dec:1}]);
}

// ── PSlope: declive com as seis zonas pintadas ──────────────────────
const RC_ZONAS=['Supercompensação','Recuperação','Estável','Declínio leve','Fadiga','NFOR crítico'];
function rcGraficoSlope(){
 const o=_rcCtx('rcSlope',170); if(!o) return;
 const p=(RC||{}).pslope||{}; if(!p.ok) return;
 const g=o.g, W=o.W, H=o.H, PL=56, PR=116, PT=10, PB=20;
 const w=W-PL-PR, h=H-PT-PB, n=(RC.datas||[]).length;
 const m=p.media, sd=p.sd;
 const lim=[3,1,0.5,-0.5,-1,-2,-3].map(z=>m+z*sd);
 const mn=lim[lim.length-1], mx=lim[0];
 const X=i=>PL+w*i/(n-1);
 const Y=v=>PT+h-(v-mn)/(mx-mn)*h;
 const zonas=[
  ['Supercompensação','rgba(63,185,80,0.20)',1,3],
  ['Recuperação','rgba(63,185,80,0.12)',0.5,1],
  ['Estável','rgba(145,152,161,0.08)',-0.5,0.5],
  ['Declínio leve','rgba(210,153,34,0.12)',-1,-0.5],
  ['Fadiga','rgba(248,81,73,0.14)',-2,-1],
  ['NFOR crítico','rgba(248,81,73,0.26)',-3,-2]];
 zonas.forEach(function(z){
  const y1=Y(m+z[3]*sd), y2=Y(m+z[2]*sd);
  g.fillStyle=z[1]; g.fillRect(PL,y1,w,y2-y1);
  g.fillStyle=RC_HEX.mut; g.font='11px sans-serif'; g.textAlign='left';
  if(y2-y1>12) g.fillText(z[0], PL+w+6, (y1+y2)/2+4);
 });
 g.strokeStyle='#30363d'; g.setLineDash([4,3]);
 g.beginPath(); g.moveTo(PL,Y(m)); g.lineTo(PL+w,Y(m)); g.stroke();
 g.setLineDash([]);
 g.strokeStyle=RC_HEX.roxo; g.lineWidth=2; g.beginPath(); let st=false;
 for(let i=0;i<n;i++){ const v=(p.declive||[])[i];
  if(v==null){ st=false; continue; }
  const vv=Math.max(mn,Math.min(mx,v));
  st?g.lineTo(X(i),Y(vv)):(g.moveTo(X(i),Y(vv)),st=true); }
 g.stroke();
 for(let i=n-1;i>=0;i--){ const v=(p.declive||[])[i];
  if(v==null) continue;
  g.fillStyle=RC_HEX.roxo; g.beginPath();
  g.arc(X(i),Y(Math.max(mn,Math.min(mx,v))),4,0,6.284); g.fill(); break; }
 g.fillStyle=RC_HEX.mut; g.font='11px sans-serif'; g.textAlign='right';
 [mx,m,mn].forEach(function(v){ g.fillText(rcN(v,3), PL-5, Y(v)+4); });
 g.textAlign='left';
 _rcEixoX(g, X, n, w, H);
 rcHover('rcSlope', PL, w, n, [
  {rot:'declive', v:p.declive, cor:RC_HEX.roxo, dec:3},
  {rot:'zona', v:p.zonas, cor:RC_HEX.mut}]);
}

// ── SWC: os dias soltos, a média de 7 d e a banda ───────────────────
// Barras a partir da média de 28 dias: mostram QUANTO cada dia se afastou.
function rcGraficoSwc(){
 const o=_rcCtx('rcSwc',180); if(!o) return;
 const m=(RC||{}).swc||{}; if(m.ok===false) return;
 const g=o.g, W=o.W, H=o.H, PL=48, PR=14, PT=10, PB=20;
 const w=W-PL-PR, h=H-PT-PB, n=(RC.datas||[]).length;
 const ln=(RC||{}).lnrmssd||[];
 const ln7=m.ln7||[], sup=m.swc_sup||[], inf=m.swc_inf||[];
 let mn=null, mx=null;
 [ln, ln7, sup, inf].forEach(function(s2){ (s2||[]).forEach(function(v){
  if(v==null) return; if(mn===null||v<mn) mn=v; if(mx===null||v>mx) mx=v; }); });
 if(mn===null) return;
 const marg=(mx-mn)*0.08||0.1; mn-=marg; mx+=marg;
 const X=i=>PL+w*i/(n-1), Y=v=>PT+h-(v-mn)/(mx-mn)*h;
 let st=false; g.beginPath();
 for(let i=0;i<n;i++){ const v=sup[i];
  if(v==null){ st=false; continue; }
  st?g.lineTo(X(i),Y(v)):(g.moveTo(X(i),Y(v)),st=true); }
 for(let i=n-1;i>=0;i--){ const v=inf[i];
  if(v==null) continue; g.lineTo(X(i),Y(v)); }
 g.closePath(); g.fillStyle='rgba(145,152,161,0.14)'; g.fill();
 g.strokeStyle='#21262d'; g.lineWidth=1;
 for(let i=0;i<=3;i++){ const y=PT+h*i/3;
  g.beginPath(); g.moveTo(PL,y); g.lineTo(PL+w,y); g.stroke(); }
 const m28=m.media28||[];
 const lb=Math.max(1, Math.min(6, w/n*0.7));
 for(let i=0;i<n;i++){
  const v=ln[i]; if(v==null) continue;
  const centro = m28[i]!=null ? m28[i] : (ln7[i]!=null?ln7[i]:v);
  const lo=inf[i], hi=sup[i];
  let c=RC_HEX.mut;
  if(lo!=null) c = v>hi ? RC_HEX.mel : (v<lo ? RC_HEX.pio : RC_HEX.mut);
  const y=Y(v), y0=Y(centro);
  g.fillStyle=c; g.globalAlpha=0.6;
  g.fillRect(X(i)-lb/2, Math.min(y,y0), lb, Math.max(1,Math.abs(y-y0)));
 }
 g.globalAlpha=1;
 g.strokeStyle=RC_HEX.ink; g.lineWidth=2; g.beginPath(); st=false;
 for(let i=0;i<n;i++){ const v=ln7[i];
  if(v==null){ st=false; continue; }
  st?g.lineTo(X(i),Y(v)):(g.moveTo(X(i),Y(v)),st=true); }
 g.stroke();
 g.fillStyle=RC_HEX.mut; g.font='11px sans-serif'; g.textAlign='right';
 for(let i=0;i<=3;i++){ const v=mx-(mx-mn)*i/3;
  g.fillText(rcN(v,2), PL-5, PT+h*i/3+4); }
 g.textAlign='left';
 _rcEixoX(g, X, n, w, H);
 rcHover('rcSwc', PL, w, n, [
  {rot:'LnRMSSD', v:ln, cor:RC_HEX.ink, dec:2},
  {rot:'média 7 d', v:ln7, cor:RC_HEX.ink, dec:2},
  {rot:'Plews', v:m.estado, cor:RC_HEX.mut},
  {rot:'Altini', v:((RC||{}).altini||{}).estado, cor:RC_HEX.roxo}]);
}

// ── Altini: desvio face à baseline, em SD ────────────────────────────
function rcGraficoAltini(){
 const o=_rcCtx('rcAltini',160); if(!o) return;
 const a=(RC||{}).altini||{}; if(!a.ok) return;
 const g=o.g, W=o.W, H=o.H, PL=48, PR=14, PT=10, PB=20;
 const w=W-PL-PR, h=H-PT-PB, n=(RC.datas||[]).length;
 const ln=(RC||{}).lnrmssd||[];
 const z=[];
 for(let i=0;i<n;i++){
  const v=ln[i], b=(a.baseline||[])[i], s2=(a.sd||[])[i];
  z.push((v==null||b==null||!s2) ? null : (v-b)/s2);
 }
 let mx=1.5;
 z.forEach(function(v){ if(v!=null && Math.abs(v)>mx) mx=Math.abs(v); });
 mx=Math.min(mx,4);
 const X=i=>PL+w*i/(n-1), Y=v=>PT+h/2-(Math.max(-mx,Math.min(mx,v))/mx)*(h/2);
 g.fillStyle='rgba(145,152,161,0.10)';
 g.fillRect(PL, Y(a.k), w, Y(-a.k)-Y(a.k));
 g.strokeStyle='#30363d'; g.lineWidth=1;
 g.beginPath(); g.moveTo(PL,Y(0)); g.lineTo(PL+w,Y(0)); g.stroke();
 g.strokeStyle=RC_HEX.mut; g.lineWidth=1.5; g.setLineDash([4,3]);
 g.beginPath(); g.moveTo(PL,Y(-a.k)); g.lineTo(PL+w,Y(-a.k)); g.stroke();
 g.setLineDash([]);
 const lb=Math.max(1, Math.min(6, w/n*0.7));
 for(let i=0;i<n;i++){
  const v=z[i]; if(v==null) continue;
  const e=(a.estado||[])[i];
  const c = e==='pico' ? RC_HEX.mel : e==='supressão multi-dia' ? RC_HEX.red
          : e==='supressão' ? RC_HEX.pio : RC_HEX.mut;
  const y=Y(v), y0=Y(0);
  g.fillStyle=c; g.globalAlpha=e==='supressão'?0.55:0.8;
  g.fillRect(X(i)-lb/2, Math.min(y,y0), lb, Math.max(1,Math.abs(y-y0)));
 }
 g.globalAlpha=1;
 g.fillStyle=RC_HEX.mut; g.font='11px sans-serif'; g.textAlign='right';
 [mx,0,-mx].forEach(function(v){ g.fillText(rcN(v,1)+' SD', PL-5, Y(v)+4); });
 g.textAlign='left';
 _rcEixoX(g, X, n, w, H);
 rcHover('rcAltini', PL, w, n, [
  {rot:'desvio', v:z, cor:RC_HEX.ink, dec:2, un:' SD'},
  {rot:'estado', v:a.estado, cor:RC_HEX.roxo}]);
}

function rcRedesenhar(){
 rcGraficoSwc(); rcGraficoAltini();
 rcGraficoBeta(); rcGraficoBetaTend(); rcGraficoSlope();
}

function rcMini(id, altura, rotulo){
 return '<div class="chartbox" style="margin-top:6px;">'
  +'<canvas id="'+id+'" height="'+(altura||150)+'" role="img" aria-label="'+rotulo+'"></canvas></div>';
}

// ── os modelos, um a um ──────────────────────────────────────────────
function rcHojeModelo(est, nativo){
 return '<p style="font-size:13px">Hoje: '+rcDot(RC_COR[est]||'var(--mut)')+'<b>'+(RC_CURTO[est]||'—')+'</b>'
  +(nativo?' <span class="mut">('+rc7Esc(nativo)+')</span>':'')+'</p>';
}
function rcModelos(){
 const box=document.getElementById('rcModelos');
 let h='';

 h+=rcBloco('Altini: o dia de hoje', RC.altini, function(m){
  const e=m.estado_hoje;
  const est = e==='pico' ? 'carga' : e==='normal' ? 'moderado' : e ? 'recuar' : null;
  return '<p class="mut">'+rc7Esc(m.metodo)+'</p>'
   +rcHojeModelo(est, (e||'—')+(m.dias_seguidos_suprimido?', '+m.dias_seguidos_suprimido+' dia(s) seguido(s)':''))
   +'<p style="font-size:13px">'+rc7Esc(m.leitura||'')+'</p>'
   +rcMini('rcAltini', 160, 'Desvio do LnRMSSD de cada dia face à baseline do Altini, em SD')
   +'<div class="legend"><span><i style="background:'+RC_HEX.mel+'"></i>pico</span><span><i style="background:'+RC_HEX.pio+'"></i>supressão</span><span><i style="background:'+RC_HEX.red+'"></i>supressão de vários dias</span><span>tracejado: limite da supressão</span></div>'
   +rcMetodo([rc7Esc(m.diferenca_do_plews||'')]);
 });

 h+=rcBloco('Plews: a tendência da semana', RC.swc, function(m){
  const e=m.estado||[];
  const hoje=e[e.length-1];
  const est = hoje==='acima' ? 'carga' : hoje==='abaixo' ? 'recuar' : hoje ? 'moderado' : null;
  return '<p class="mut">'+rc7Esc(m.metodo)+'</p>'
   +rcHojeModelo(est, (hoje||'—')+' da banda, média de 28 d ± '+rcN(m.k_swc,1)+' SD')
   +rcMini('rcSwc', 180, 'LnRMSSD de cada dia, média de 7 dias e banda SWC')
   +'<div class="legend"><span><i style="background:'+RC_HEX.mel+'"></i>dia acima da banda</span><span><i style="background:'+RC_HEX.pio+'"></i>dia abaixo da banda</span><span><i style="background:'+RC_HEX.ink+';height:2px;vertical-align:3px"></i>média de 7 dias</span></div>'
   +'<p class="mut">As barras são o LnRMSSD de cada dia, a partir da média de 28 dias. A banda vem da média e do desvio dos últimos 28: é a variação que se espera de ti quando nada mudou.</p>';
 });

 h+=rcBloco('Javaloyes: máquina de estados', RC.javaloyes, function(m){
  const p=m.prescricao||[], hoje=p[p.length-1];
  const est={HIGH:'carga', LOW:'moderado', REST:'recuar'}[hoje]||null;
  return '<p class="mut">'+rc7Esc(m.metodo)+'</p>'
   +rcHojeModelo(est, (hoje||'—')+' · sinal '+((m.sinal||[]).slice(-1)[0]||'—'))
   +rcEstados(p)+rcMetodo([rc7Esc(m.nota_baseline||'')]);
 });

 h+=rcBloco('Kiviniemi: HF power', RC.kiviniemi, function(m){
  const p=m.prescricao||[], hoje=p[p.length-1];
  const est={HIGH:'carga', LOW:'moderado', REST:'recuar'}[hoje]||null;
  return '<p class="mut">'+rc7Esc(m.metodo)+'</p>'
   +rcHojeModelo(est, (hoje||'—')+' · sinal '+((m.sinal||[]).slice(-1)[0]||'—'))
   +rcEstados(p)+rcMetodo([rc7Esc(m.nota_log||'')]);
 });

 h+=rcBloco('Modelo β: três horizontes', RC.beta, function(m){
  return '<p class="mut">'+rc7Esc(m.metodo)+'</p>'
   +'<table style="max-width:420px"><tbody>'
   +'<tr><td>β frescura</td><td><b>'+m.beta_hoje+'</b> <span class="mut">/100</span></td></tr>'
   +'<tr><td>agudo (3 d − 7 d)</td><td>'+rcN(m.agudo_hoje,1)+'</td></tr>'
   +'<tr><td>crónico (7 d − 28 d)</td><td>'+rcN(m.cronico_hoje,1)+'</td></tr>'
   +'</tbody></table>'
   +rcMini('rcBeta', 150, 'β de cada dia, percentil de 0 a 100')
   +'<p class="mut">β de cada dia: percentil do LnRMSSD na distribuição dos 28 dias anteriores.</p>'
   +'<div class="legend"><span><i style="background:'+RC_HEX.mel+'"></i>agudo (3 d − 7 d)</span><span><i style="background:'+RC_HEX.roxo+'"></i>crónico (7 d − 28 d)</span></div>'
   +rcMini('rcBetaTend', 120, 'β agudo e crónico, diferenças em torno de zero')
   +rcMetodo([rc7Esc(m.nota||'')]);
 });

 h+=rcBloco('PSlope: declive e zonas', RC.pslope, function(m){
  const hist=m.historico||{};
  const zonas=RC_ZONAS.filter(k=>hist[k]).concat(Object.keys(hist).filter(k=>RC_ZONAS.indexOf(k)<0));
  const corZ = z => ['Fadiga','NFOR crítico'].indexOf(z)>=0 ? 'var(--red)'
     : z==='Declínio leve' ? 'var(--amb)' : ['Recuperação','Supercompensação'].indexOf(z)>=0 ? 'var(--grn)' : 'var(--mut)';
  return '<p class="mut">'+rc7Esc(m.metodo)+'</p>'
   +'<p style="font-size:13px">Declive hoje: <b>'+rcN(m.declive_actual,3)+'</b> '
   +'<span class="mut">(média '+rcN(m.media,3)+' · SD '+rcN(m.sd,3)+')</span></p>'
   +(m.leitura&&m.leitura.significa?'<p style="font-size:13px"><b>'+rc7Esc(m.zona_actual)+'</b> há '+m.dias_na_zona+' dia(s): '+rc7Esc(m.leitura.significa)+'</p>':'')
   +(m.leitura&&m.leitura.contexto?'<p class="mut">'+rc7Esc(m.leitura.contexto)+'</p>':'')
   +(m.leitura&&m.leitura.aviso?rcAlerta(rc7Esc(m.leitura.aviso)):'')
   +rcMini('rcSlope', 170, 'Declive do LnRMSSD com as seis zonas')
   +'<div class="tsc"><table style="max-width:520px;margin-top:8px"><thead><tr><th>Zona</th><th>Vezes</th><th>Média</th><th>Máximo</th></tr></thead><tbody>'
   +zonas.map(function(k){
     const x=hist[k], aq=k===m.zona_actual;
     return '<tr><td>'+(aq?rcDot(corZ(k))+'<b>'+rc7Esc(k)+'</b> <span class="mut">← hoje</span>':rc7Esc(k))+'</td>'
      +'<td>'+x.n_vezes+'</td><td>'+rcN(x.media,1)+' d</td><td>'+x.max+' d</td></tr>'; }).join('')
   +'</tbody></table></div>';
 });

 h+=rcBloco('Wellness: folha diária', RC.wellness, function(m){
  return '<p class="mut">'+rc7Esc(m.nota||'')+'</p>'
   +'<p id="rcWlEst" style="font-size:13px;margin:4px 0;"></p>'
   +'<svg id="rcWlSvg" role="img" aria-label="Voto do wellness dia a dia com a banda"></svg>'
   +'<div class="tsc"><table style="max-width:560px"><thead><tr><th>Campo</th><th>Hoje</th><th>Média 28 d</th><th>z</th></tr></thead><tbody>'
   +Object.keys(m.campos||{}).map(function(k){
     const c=m.campos[k];
     const cor = c.z>0.5?'var(--mel)':(c.z<-0.5?'var(--pio)':'var(--mut)');
     return '<tr><td>'+rc7Esc(rcNome(k))+'</td><td>'+c.hoje+'</td>'
      +'<td class="mut">'+rcN(c.media28,1)+'</td>'
      +'<td>'+rcDot(cor)+rcSinal(c.z,1)+'</td></tr>';
    }).join('')+'</tbody></table></div>';
 });
 box.innerHTML=h;
 rcRedesenhar();
 // um canvas escondido tem largura zero: redesenhar quando o bloco abre
 Array.prototype.forEach.call(document.querySelectorAll('#rcModelos details'), function(d){
  d.addEventListener('toggle', function(){
   if(d.open){ rcRedesenhar(); try{ rc7Wellness(); }catch(e){} } });
 });
}

function rcBloco(titulo, m, render){
 if(!m) return '';
 if(m.ok===false)
  return '<p class="mut" style="margin:4px 0;"><b>'+titulo+':</b> '+rc7Esc(m.motivo||'indisponível')+'</p>';
 let corpo='';
 try{ corpo=render(m); }catch(e){ console.error(titulo, e); corpo='<p class="mut">Não foi possível mostrar este modelo com os dados desta janela.</p>'; }
 return '<details><summary>'+titulo+'</summary><div style="margin:0 0 12px;">'+corpo+'</div></details>';
}

// últimos 21 estados do Javaloyes/Kiviniemi, como uma tira
function rcEstados(pres){
 const datas=RC.datas||[];
 const n=pres.length;
 const cor={HIGH:'var(--grn)', LOW:'var(--mut)', REST:'var(--red)'};
 let h='<div style="display:flex;gap:2px;flex-wrap:wrap;margin-top:6px;">';
 for(let i=Math.max(0,n-21);i<n;i++){
  const p=pres[i], c=cor[p]||'var(--mut)', r=RC_JAV[p]||p||'—';
  h+='<span title="'+rc7D(datas[i]||'')+': '+r+'" aria-label="'+rc7D(datas[i]||'')+': '+r+'" style="width:26px;'
   +'text-align:center;font-size:12px;padding:3px 0;border-radius:3px;'
   +'border:1px solid '+c+';color:var(--ink);">'+(r||'').charAt(0)+'</span>';
 }
 return h+'</div><p class="mut">Últimos 21 dias · F forte · L leve · D descanso</p>';
}

function rcGlossario(){
 const t=[
  ['rMSSD / LnRMSSD','Variabilidade da frequência cardíaca medida de manhã, e o seu logaritmo natural. Mais alto costuma querer dizer sistema nervoso mais recuperado.'],
  ['SWC','Smallest worthwhile change: a faixa de variação normal à volta da tua média. Fora dela, a mudança conta.'],
  ['SD','Desvio-padrão: quanto os teus valores costumam variar. "+1 SD" é um dia invulgarmente alto para ti.'],
  ['CV','Coeficiente de variação do HRV em 7 dias. Alto = HRV instável de dia para dia.'],
  ['HF power','Potência da banda de alta frequência do HRV, ligada à actividade parassimpática.'],
  ['β','Percentil do HRV de hoje entre os 28 dias anteriores (0 a 100).'],
  ['PSlope','Declive do LnRMSSD em 7 dias, classificado em zonas pelo desvio face à tua média.'],
  ['NFOR','Non-functional overreaching: fadiga acumulada que já não se resolve com poucos dias de descanso.'],
  ['rho, p','Correlação de Spearman (−1 a +1) e a probabilidade de ela ser acaso.'],
  ['Benjamini-Hochberg','Correcção para muitos testes ao mesmo tempo: evita tomar acasos por relações.']];
 document.getElementById('rcGlossario').innerHTML='<dl style="margin:0 0 12px;font-size:13px">'
  +t.map(x=>'<dt style="font-weight:600;margin-top:8px">'+x[0]+'</dt><dd class="mut" style="margin:2px 0 0">'+x[1]+'</dd>').join('')+'</dl>';
}

// ── análise: correlações (recolhida no fim) ──────────────────────────
function rcCorrelacoes(){
 const box=document.getElementById('rcCorrelacoes');
 const c=(RC||{}).correlacoes||{};
 if(!c.ok){ box.innerHTML='<p class="mut">'+rc7Esc(c.motivo||c.erro||'sem dados')+'</p>'; return; }
 let h='<p class="mut">Cada série de carga, volume e hábitos contra o HRV, com atrasos de 0 a 28 dias. A pergunta: o que fizeste tem eco na recuperação, e a que prazo?</p>';
 const notas=(c.notas||[]).map(rcHumano);
 if(notas.length){
  h+='<ul class="notas">'+notas.slice(0,3).map(n=>'<li>'+rc7Esc(n)+'</li>').join('')+'</ul>';
  if(notas.length>3)
   h+='<details><summary>Mais '+(notas.length-3)+' relações</summary><ul class="notas">'
    +notas.slice(3).map(n=>'<li>'+rc7Esc(n)+'</li>').join('')+'</ul></details>';
 } else {
  h+='<p class="mut">Nenhuma relação sobrevive à correcção para comparações múltiplas. Não é falta de relação: é falta de dias para a demonstrar.</p>';
 }

 const mel=c.melhores||{};
 const grupo=function(k){
  if(/^kj|^tss/.test(k)) return 'Carga';
  if(/^horas|^distancia|^n_sessoes/.test(k)) return 'Volume';
  if(/^ctl|^atl|^tsb|^ftlm/.test(k)) return 'PMC e memória de carga';
  if(/^hf_power|^rhr/.test(k)) return 'Fisiológico';
  return 'Wellness';
 };
 if(Object.keys(mel).length){
  const ordenadas=Object.keys(mel).sort(function(a,b){
   const ga=grupo(a), gb=grupo(b);
   if(ga!==gb) return ga.localeCompare(gb);
   return Math.abs(mel[b].rho)-Math.abs(mel[a].rho); });
  let gAnt=null;
  h+='<div class="tsc"><table style="margin-top:8px"><thead><tr><th>Série</th><th>Atraso</th><th>Escala</th><th>rho</th><th>n</th><th>p</th></tr></thead><tbody>';
  ordenadas.forEach(function(k){
   const gr=grupo(k), e=mel[k];
   if(gr!==gAnt){ gAnt=gr; h+='<tr><td colspan="6" class="mut" style="padding-top:12px">'+gr+'</td></tr>'; }
   h+='<tr><td>'+rc7Esc(rcNome(k))+'</td>'
    +'<td class="mut">'+(e.lag?e.lag+' d':'mesmo dia')+'</td>'
    +'<td class="mut">'+rc7Esc(e.escala||'')+'</td>'
    +'<td><b>'+rcSinal(e.rho,2)+'</b></td>'
    +'<td class="mut">'+e.n+'</td><td class="mut">'+e.p+'</td></tr>';
  });
  h+='</tbody></table></div>';
 }

 h+='<details><summary>Todos os '+c.n_testes+' testes, por atraso</summary><div class="tsc">'
  +'<table><thead><tr><th>Série</th><th>Atraso</th><th>Escala</th><th>rho</th><th>p</th><th>n</th></tr></thead><tbody>'
  +(c.pares||[]).map(function(e){
    const cl=e.significativa?'':' class="mut"';
    return '<tr><td'+cl+'>'+rc7Esc(rcNome(e.serie))+(e.significativa?'':' <span class="mut">(não significativa)</span>')+'</td>'
     +'<td'+cl+'>'+e.lag+'</td><td class="mut">'+rc7Esc(e.escala||'')+'</td>'
     +'<td'+cl+'>'+e.rho+'</td><td'+cl+'>'+e.p+'</td><td'+cl+'>'+e.n+'</td></tr>'; }).join('')
  +'</tbody></table></div>';
 if((c.saltados_por_circularidade||[]).length){
  h+='<p class="alerta"><b>Não testados, por serem circulares:</b></p>'
   +'<ul class="notas">'+c.saltados_por_circularidade.map(function(s2){
     return '<li class="mut">'+rc7Esc(rcHumano(s2.par))+': '+rc7Esc(s2.motivo)+'</li>'; }).join('')+'</ul>';
 }
 h+=rcMetodo([rc7Esc(c.metodo||''), rc7Esc(c.aviso||'')])+'</details>';
 box.innerHTML=h;
 rcCorrModelos();
}

// qual dos modelos acompanha melhor o que treinaste
function rcCorrModelos(){
 const box=document.getElementById('rcCorrModelos');
 if(!box) return;
 const c=(RC||{}).correlacoes_modelos||{};
 if(!c.ok){ box.innerHTML='<p class="mut">'+rc7Esc(c.motivo||c.erro||'sem dados')+'</p>'; return; }
 let h='';
 const pu=(RC||{}).preditoras_usadas||[];
 const er=(RC||{}).erros_series_treino;
 if(pu.length)
  h+='<p class="mut">Séries de treino testadas ('+pu.length+'): '+pu.map(k=>rc7Esc(rcNome(k))).join(', ')+'</p>';
 if(er){
  const dg=(RC||{}).diagnostico_series_treino||{};
  h+=rcAlerta('não foi possível construir algumas séries: '
   +Object.keys(er).map(function(k){ return rc7Esc(rcNome(k))+' ('+rc7Esc(er[k])+')'; }).join(' · ')
   +'. As que faltam não aparecem abaixo: a ausência não significa ausência de relação.');
  if(dg.colunas_usadas)
   h+='<p class="mut">Colunas usadas: '+Object.keys(dg.colunas_usadas).map(function(k){
      return rc7Esc(k)+' = '+rc7Esc(dg.colunas_usadas[k]||'—'); }).join(' · ')+'</p>';
  if(dg.colunas_encontradas)
   h+='<details><summary>Colunas existentes na tabela ('+dg.colunas_encontradas.length+')</summary>'
    +'<p class="mut">'+dg.colunas_encontradas.map(rc7Esc).join(', ')+'</p></details>';
 }
 if(c.conclusao) h+='<p style="font-size:13px;margin:6px 0">'+rc7Esc(rcHumano(c.conclusao))+'</p>';

 const pa=c.por_alvo||{};
 if(Object.keys(pa).length){
  h+='<div class="tsc"><table><thead><tr><th>Modelo</th><th>Relações</th><th>Mais forte com</th><th>Atraso</th><th>rho</th></tr></thead><tbody>'
   +(c.ranking||[]).map(function(k){
     const d=pa[k]; if(!d) return '';
     const sem = d.n_relacoes===0, cl=sem?' class="mut"':'';
     return '<tr><td'+cl+'><b>'+rc7Esc(rcNome(k))+'</b></td>'
      +'<td class="mut">'+d.n_relacoes+' de '+d.n_testado+'</td>'
      +'<td'+cl+'>'+(sem?'nenhuma relação encontrada':rc7Esc(rcNome(d.melhor_serie||'—')))+'</td>'
      +'<td class="mut">'+(sem?'—':(d.melhor_lag?d.melhor_lag+' d':'mesmo dia'))+'</td>'
      +'<td'+cl+'><b>'+(sem?'—':rcSinal(d.melhor_rho,2))+'</b></td></tr>';
    }).join('')+'</tbody></table></div>';
 } else {
  h+='<p class="mut">Nenhuma relação sobrevive à correcção. Com '+c.n_testes+' testes, o corte é exigente, e é isso que impede a tabela de se encher de achados falsos.</p>';
 }
 const mel=c.melhores||[];
 if(mel.length){
  h+='<details><summary>Todas as relações encontradas ('+mel.length+')</summary><div class="tsc">'
   +'<table><thead><tr><th>Modelo</th><th>Série</th><th>Atraso</th><th>Escala</th><th>rho</th><th>n</th></tr></thead><tbody>'
   +mel.slice().sort(function(a,b){ return Math.abs(b.rho)-Math.abs(a.rho); }).map(function(e){
     return '<tr><td>'+rc7Esc(rcNome(e.alvo))+'</td><td>'+rc7Esc(rcNome(e.serie))+'</td>'
      +'<td class="mut">'+e.lag+' d</td><td class="mut">'+rc7Esc(e.escala||'')+'</td>'
      +'<td>'+rcSinal(e.rho,2)+'</td><td class="mut">'+e.n+'</td></tr>'; }).join('')
   +'</tbody></table></div>'
   +rcMetodo([rc7Esc(c.metodo||''), rc7Esc(c.nota_ordinal||'')])+'</details>';
 }
 box.innerHTML=h;
}

// ── qualidade dos dados: cobertura e origem da FC de repouso ─────────
function rcCobertura(){
 const p=(RC||{}).periodo||{};
 const box=document.getElementById('rcCobertura');
 let h='<p class="mut">'+p.n_com_hrv+' de '+p.n_dias+' dias com HRV ('+rcN(p.cobertura_pct,1)+' %).</p>';
 if(p.cobertura_pct<80)
  h+=rcAlerta('só '+rcN(p.cobertura_pct,1)+' % dos dias têm HRV. As janelas de 7 e 28 dias contam dias de calendário, não medições: com buracos, uma "média de 28 dias" pode assentar em muito menos pontos do que parece.');
 const rq=(RC||{}).rhr_qualidade;
 if(rq && rq.n_com_rhr){
  const misturado=(rq.fontes||[]).length>1;
  h+='<p class="mut">FC de repouso: '+rq.n_mesma_medicao+' de '+rq.n_com_rhr
   +' dias vieram do mesmo registo que o HRV. '+rc7Esc(rq.nota||'')+'</p>';
  if(misturado) h+=rcAlerta('a FC de repouso vem de fontes misturadas: '+rq.fontes.map(rc7Esc).join(', ')+'.');
 }
 box.innerHTML=h;
}

// ══ painel de 7 dias, o que muda o HRV, síntese de 7 dias ══════════════
// Os números vêm todos da API (utils/hrv_recovery.py). Aqui só se desenha.
const RC7_TEND = {estavel:'var(--neu)', bem:'var(--grn)', ma:'var(--amb)',
                  fadiga:'var(--red)', sat:'#BC8CFF'};
// o CV lê-se como melhor/pior que o habitual: a mesma escala azul ↔ vermelho
const RC7_CV = {bom:'var(--mel)', instavel:'var(--pio)', mau:'var(--red)',
                suprimido:'var(--red)', normal:'var(--neu)'};
const RC7_SERIE = {rhr:'FC de repouso', hf_power:'HF power',
  wellness:'Wellness (voto)', sono_h:'Horas de sono',
  sono_qualidade:'Qualidade do sono', fadiga:'Cansaço / vontade de treinar',
  dores:'Cansaço muscular', stress:'Stress do dia', humor:'Humor',
  tss:'Carga do treino (TSS)', kj:'Carga do treino (kJ)'};

function rc7Esc(s){ return String(s==null?'':s).replace(/[&<>"']/g, function(c){
  return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
function rc7D(s){ const p=String(s||'').split('-'); return p.length<3?String(s||''):p[2]+'/'+p[1]; }
function rc7Ult(a){ for(let i=(a||[]).length-1;i>=0;i--) if(a[i]!=null) return a[i]; return null; }
function rc7Barra(z, max, cor){
 const w=Math.min(Math.abs(z),max)/max*50;
 return '<div class="trk"><div class="z"></div><div class="b" style="'
  +(z>=0?'left:50%':'left:'+(50-w)+'%')+';width:'+w+'%;background:'+cor+'"></div></div>';
}

function rc7Tudo(){
 try{ rc7Painel(); }catch(e){ console.error(e); document.getElementById('rcKpis').innerHTML='<p class="mut">Painel de 7 dias indisponível.</p>'; }
 try{ rc7Fis(); }catch(e){ console.error(e); }
 try{ rc7Anda(); }catch(e){ console.error(e); }
 try{ rc7Sintese(); }catch(e){ console.error(e); }
 try{ rc7Corr(); }catch(e){ console.error(e); }
 try{ rc7Wellness(); }catch(e){ console.error(e); }
}

function rc7Painel(){
 const P=(RC||{}).painel||{};
 if(!P.ok){
  document.getElementById('rcKpis').innerHTML='<p class="mut">Painel de 7 dias: '+rc7Esc(P.motivo||'sem dados')+'</p>';
  ['rcPuxa','rcMapa','rcLegFis'].forEach(function(i){ document.getElementById(i).innerHTML=''; });
  return;
 }
 const c=P.conselho, L=RC.datas.length-1, dH=rc7D(RC.datas[L]);
 const ms=v=>v==null?'—':Math.round(Math.exp(v));
 const b7=P.b7[L], m=P.m60[L], s=P.s60[L], r7=P.r7[L], rm=P.rm60[L], rs=P.rs60[L];
 const cv=P.cv7[L], cm=P.cm60[L], cs=P.cs60[L];
 const hrvH=RC.rmssd[L]!=null?Math.round(RC.rmssd[L])+' ms':'sem medição';
 const rhrH=RC.rhr[L]!=null?Math.round(RC.rhr[L])+' bpm':'sem medição';
 const tl=P.tendencia[L], cl=P.classe_cv[L];
 const kp=[
  ['HRV, média de 7 dias', ms(b7), 'ms',
   dH+': '+hrvH+(m!=null&&s!=null?' · faixa '+ms(m-s)+'–'+ms(m+s)+' ms':''),
   c.hrv_baixo?['abaixo da faixa','var(--red)']:c.hrv_muito_alto?['muito acima: atenção','var(--amb)']:(m!=null?['dentro da faixa','var(--grn)']:['sem faixa (30 dias)','var(--mut)'])],
  ['FC de repouso, média de 7 dias', r7==null?'—':Math.round(r7), 'bpm',
   dH+': '+rhrH+(rm!=null&&rs!=null?' · faixa '+Math.round(rm-rs)+'–'+Math.round(rm+rs)+' bpm':''),
   c.fc_alta?['acima da faixa','var(--red)']:(rm!=null?['dentro da faixa','var(--grn)']:['sem faixa (30 dias)','var(--mut)'])],
  ['Estabilidade do HRV (CV de 7 dias)', rcN(cv,1), '%',
   cm!=null&&cs!=null?'faixa habitual '+rcN(cm-cs,1)+'–'+rcN(cm+cs,1)+' %':'sem faixa',
   cl?[P.nomes_cv[cl], cl==='normal'?'var(--mut)':RC7_CV[cl]]:['—','var(--mut)']],
  ['Tendência dos últimos 14 dias', tl?P.nomes_tendencia[tl]:'—', null,
   'HRV, FC de repouso e CV do HRV juntos, contra há 14 dias',
   tl?[tl==='estavel'?'sem mudança clara':tl==='bem'?'a favor':'a vigiar', tl==='estavel'?'var(--mut)':RC7_TEND[tl]]:['—','var(--mut)']]
 ];
 document.getElementById('rcKpis').innerHTML=kp.map(function(k){
  return '<div><div class="l">'+k[0]+'</div>'
   +(k[2]===null?'<div class="v t">'+rc7Esc(k[1])+'</div>'
     :'<div class="v">'+k[1]+' <small>'+k[2]+'</small></div>')
   +'<div class="s">'+rc7Esc(k[3])+'</div>'
   +'<div class="e">'+rcDot(k[4][1])+'<span style="color:'+(k[4][1]==='var(--neu)'?'var(--mut)':k[4][1])+'">'+rc7Esc(k[4][0])+'</span></div></div>';
 }).join('');

 document.getElementById('rcPuxa').innerHTML=P.puxa.map(function(x){
  if(x.z==null) return '<div class="row"><span>'+rc7Esc(x.nome)+'</span><span class="mut">sem dados</span><span></span></div>';
  const cor=x.z>=0.5?'var(--mel)':x.z<=-0.5?'var(--pio)':'var(--mut)';
  return '<div class="row"><span>'+rc7Esc(x.nome)+'</span>'+rc7Barra(x.z,2.5,cor)
   +'<span class="num">'+rcSinal(x.z,1)+'</span></div>';
 }).join('');

 // mapa de calor: últimos 60 dias
 const box=document.getElementById('rcMapa');
 const N=RC.datas.length, H=Math.min(60,N), i0=N-H;
 const larg=Math.max(120,(box.clientWidth||700)-(window.innerWidth>600?210:0));
 const passo=Math.max(7, Math.ceil(46/(larg/H)/7)*7);
 const linha=function(nome, cls, titulo, doente){
  const cel=[];
  for(let i=i0;i<N;i++){
   const v=cls[i];
   let st;
   if(doente) st=v===1?'background:var(--red);clip-path:polygon(50% 100%,0 0,100% 0)':'background:transparent';
   else st='background:'+(v===1?'var(--mel)':v===-1?'var(--pio)':v===0?'var(--neu)':'transparent')+(v==null?';outline:1px solid #21262d':'');
   cel.push('<span title="'+rc7D(RC.datas[i])+': '+titulo(v)+'" style="'+st+'"></span>');
  }
  return '<span>'+rc7Esc(nome)+'</span><div class="cells" role="img" aria-label="'+rc7Esc(nome)+', últimos '+H+' dias" style="grid-template-columns:repeat('+H+',minmax(0,1fr))">'+cel.join('')+'</div>';
 };
 const tit=v=>v===1?'melhor que o habitual':v===-1?'pior que o habitual':v===0?'habitual':'sem resposta';
 let h='<span></span><div class="datas">';
 for(let i=N-1;i>=i0;i-=passo) h+='<span style="left:'+((i-i0+1)/H*100).toFixed(2)+'%">'+rc7D(RC.datas[i])+'</span>';
 h+='</div>';
 h+=linha('Doente', P.doente, v=>v===1?'doente':'não', true);
 Object.keys(P.mapa).forEach(function(k){ h+=linha(k, P.mapa[k], tit); });
 box.innerHTML=h;

 // legendas separadas: tendência (tira e fundo) e CV (fundo do CV)
 const lt=Object.keys(P.nomes_tendencia).map(k=>'<span><i style="background:'+RC7_TEND[k]+'"></i>'+rc7Esc(P.nomes_tendencia[k])+'</span>').join('');
 const lc=Object.keys(P.nomes_cv).filter(k=>k!=='normal').map(k=>'<span><i style="background:'+RC7_CV[k]+';opacity:.7"></i>'+rc7Esc(P.nomes_cv[k])+'</span>').join('');
 document.getElementById('rcLegFis').innerHTML=
  '<div class="legend"><span style="color:var(--ink)">Tendência de 14 dias (tira do topo e fundo dos gráficos):</span>'+lt+'</div>'
  +'<div class="legend"><span style="color:var(--ink)">CV (fundo do gráfico do CV):</span>'+lc
  +'<span><i style="background:var(--red);clip-path:polygon(50% 100%,0 0,100% 0)"></i>dia marcado doente</span></div>';

 document.getElementById('rcFisTab').innerHTML=rcTabela14([
  ['HRV 7 d (ms)', i=>ms(P.b7[i])],
  ['Faixa (ms)', i=>P.m60[i]!=null&&P.s60[i]!=null?ms(P.m60[i]-P.s60[i])+'–'+ms(P.m60[i]+P.s60[i]):'—'],
  ['FC 7 d (bpm)', i=>P.r7[i]==null?'—':rcN(P.r7[i],1)],
  ['CV 7 d (%)', i=>rcN(P.cv7[i],1)],
  ['Tendência', i=>P.tendencia[i]?rc7Esc(P.nomes_tendencia[P.tendencia[i]]):'—'],
  ['Doente', i=>P.doente[i]===1?'sim':'']]);
}

function rc7Fis(){
 const P=(RC||{}).painel||{}, svg=document.getElementById('rcFis');
 if(!P.ok){ svg.innerHTML=''; svg.setAttribute('height',0); return; }
 const N=RC.datas.length, ln=RC.lnrmssd;
 const W=svg.clientWidth||800, pl=46, gw=W-pl-10;
 const x=i=>pl+i/Math.max(1,N-1)*gw, cw=(gw/N+0.6).toFixed(1);
 const strips=[
  ['HRV (ln rMSSD)', ln, P.b7, P.m60, P.s60, 150, 2],
  ['FC de repouso (bpm)', RC.rhr, P.r7, P.rm60, P.rs60, 100, 0],
  ['CV do HRV, 7 dias (%)', null, P.cv7, P.cm60, P.cs60, 80, 1, P.classe_cv.map(c=>c&&c!=='normal'?RC7_CV[c]:null)],
  ['HRV normalizado (rMSSD ÷ RR médio)', P.nh, P.n7, P.nm60, P.ns60, 80, 1]
 ];
 let out='', y0=50;
 if(N>14) out+='<rect x="'+x(N-14)+'" y="0" width="'+(x(N-1)-x(N-14)+4)+'" height="9999" fill="var(--sh)"/>';
 const tHoje=P.tendencia[N-1];
 out+='<text x="0" y="12" font-size="13" font-weight="600" fill="var(--ink)">Tendência de 14 dias</text>';
 out+='<text x="'+(pl+gw)+'" y="12" font-size="13" font-weight="600" text-anchor="end" fill="'
  +(tHoje&&tHoje!=='estavel'?RC7_TEND[tHoje]:'var(--mut)')+'">hoje: '
  +(tHoje?rc7Esc(P.nomes_tendencia[tHoje]):'—')+'</text>';
 for(let i=0;i<N;i++) if(P.tendencia[i]) out+='<rect x="'+x(i).toFixed(1)+'" y="20" width="'+cw+'" height="14" fill="'+RC7_TEND[P.tendencia[i]]+'"/>';
 for(let i=0;i<N;i++) if(P.doente[i]===1) out+='<path d="M'+(x(i)-4).toFixed(1)+',36 l8,0 l-4,7 Z" fill="var(--red)"/>';
 strips.forEach(function(st){
  const nome=st[0], dia=st[1], base=st[2], m=st[3], s=st[4], h=st[5], dc=st[6], fundo=st[7];
  const vals=[];
  for(let i=0;i<N;i++){
   [dia&&dia[i], base[i], m[i]!=null&&s[i]!=null?m[i]-s[i]:null, m[i]!=null&&s[i]!=null?m[i]+s[i]:null]
    .forEach(function(v){ if(v!=null&&v!==false) vals.push(v); });
  }
  if(!vals.length) return;
  const lo=Math.min.apply(null,vals), hi=Math.max.apply(null,vals), pad=(hi-lo)*0.08||1;
  const top=y0+30, bot=y0+h+12;
  const y=v=>bot-(v-(lo-pad))/((hi+pad)-(lo-pad))*(bot-top);
  out+='<text x="0" y="'+(y0+12)+'" font-size="13" font-weight="600" fill="var(--ink)">'+nome+'</text>';
  out+='<text x="'+(pl-6)+'" y="'+(top+4)+'" font-size="11" text-anchor="end" fill="var(--mut)">'+rcN(hi+pad,dc)+'</text>';
  out+='<text x="'+(pl-6)+'" y="'+bot+'" font-size="11" text-anchor="end" fill="var(--mut)">'+rcN(lo-pad,dc)+'</text>';
  if(fundo) for(let i=0;i<N;i++) if(fundo[i]) out+='<rect x="'+x(i).toFixed(1)+'" y="'+top+'" width="'+cw+'" height="'+(bot-top)+'" fill="'+fundo[i]+'" opacity="0.3"/>';
  if(!fundo) for(let i=0;i<N;i++){ const t=P.tendencia[i];
   if(t&&t!=='estavel') out+='<rect x="'+x(i).toFixed(1)+'" y="'+top+'" width="'+cw+'" height="'+(bot-top)+'" fill="'+RC7_TEND[t]+'" opacity="0.13"/>'; }
  let up='', dn='';
  for(let i=0;i<N;i++) if(m[i]!=null&&s[i]!=null){
   up+=(up?'L':'M')+x(i).toFixed(1)+','+y(m[i]+s[i]).toFixed(1);
   dn='L'+x(i).toFixed(1)+','+y(m[i]-s[i]).toFixed(1)+dn; }
  if(up) out+='<path d="'+up+dn+'Z" fill="var(--band)"/>';
  if(dia) for(let i=0;i<N;i++) if(dia[i]!=null){
   const alto=dia===ln&&m[i]!=null&&s[i]!=null&&dia[i]>m[i]+1.5*s[i];
   out+='<circle cx="'+x(i).toFixed(1)+'" cy="'+y(dia[i]).toFixed(1)+'" r="'+(alto?3.2:2)+'" fill="'+(alto?'var(--amb)':'var(--mut)')+'" opacity="'+(alto?1:0.6)+'"/>';
  }
  let p='';
  for(let i=0;i<N;i++) if(base[i]!=null) p+=(p?'L':'M')+x(i).toFixed(1)+','+y(base[i]).toFixed(1);
  if(p) out+='<path d="'+p+'" fill="none" stroke="var(--ink)" stroke-width="2"/>';
  y0=bot+16;
 });
 rcTicks(N, gw, 60).forEach(function(i,j){
  out+='<text x="'+x(i)+'" y="'+(y0+8)+'" font-size="11" text-anchor="'+(j===0?'end':'middle')+'" fill="var(--mut)">'+rc7D(RC.datas[i])+'</text>'; });
 svg.setAttribute('viewBox','0 0 '+W+' '+(y0+14)); svg.setAttribute('height',y0+14);
 svg.innerHTML=out;
}

// ponto (diferença) e linha (intervalo de 90 %), em vez de barra + linha
function rc7Anda(){
 const a=(RC||{}).o_que_anda||{}, box=document.getElementById('rcAnda');
 if(!a.ok){ box.innerHTML='<p class="mut">'+rc7Esc(a.motivo||'sem dados')+'</p>'; return; }
 const fs=a.fatores.filter(f=>f.ok);
 const mx=Math.max.apply(null,[10].concat(fs.map(f=>Math.max(Math.abs(f.ic_inf),Math.abs(f.ic_sup)))))*1.05;
 const pos=v=>Math.max(0,Math.min(100,50+v/mx*50));
 box.innerHTML='<p class="mut" style="margin:0 0 6px">Diferença no rMSSD entre manhãs com e sem cada fator. Ponto: diferença média. Linha: intervalo de 90 %. Colorido só quando o intervalo não cruza o zero. Entre parênteses: manhãs com o fator.</p>'
  +a.fatores.map(function(f){
  if(!f.ok) return '<div class="row"><span>'+rc7Esc(f.fator)+'</span><span class="mut">poucos dias ('+f.n_com+' com, '+f.n_sem+' sem)</span><span></span></div>';
  const cor=!f.claro?'var(--mut)':f.pct<0?'var(--pio)':'var(--mel)';
  return '<div class="row"><span>'+rc7Esc(f.fator)+' <span class="mut">('+f.n_com+')</span></span>'
   +'<div class="trk" title="'+rcSinal(f.pct,1)+' % (90 %: '+rcN(f.ic_inf,1)+' a '+rcN(f.ic_sup,1)+' %)"><div class="z"></div>'
   +'<div class="ci" style="left:'+pos(f.ic_inf)+'%;width:'+(pos(f.ic_sup)-pos(f.ic_inf))+'%;background:'+cor+'"></div>'
   +'<div class="pt" style="left:'+pos(f.pct)+'%;background:'+cor+'"></div></div>'
   +'<span class="num">'+rcSinal(f.pct,1)+' %</span></div>';
 }).join('')+'<p class="mut" style="margin-top:8px">'+rc7Esc(a.metodo)+'.</p>';
}

function rc7Sintese(){
 const S=(RC||{}).sintese_series, svg=document.getElementById('rcS7');
 if(!S){ svg.innerHTML=''; return; }
 const N=RC.datas.length, L=N-1, eD=S.estado_dia, e7=S.estado_sete;
 const rec=e=>e.filter(v=>v==='recuar').length;
 let ig=0, tot=0; eD.forEach((v,i)=>{ if(v&&e7[i]){ tot++; if(v===e7[i]) ig++; } });
 const k=[
  ['Recomendação (síntese de 7 dias)', RC_CURTO[e7[L]]||'—', 'score '+rcSinal(S.sete[L]), RC_COR[e7[L]]],
  ['Sinal do dia', RC_CURTO[eD[L]]||'—', 'score '+rcSinal(S.dia[L]), RC_COR[eD[L]]],
  ['Mudanças de estado em '+N+' dias', 'de 7 dias '+rcTrocas(e7)+' · do dia '+rcTrocas(eD), '', 'var(--ink)'],
  ['Dias em "Recuar"', 'de 7 dias '+rec(e7)+' · do dia '+rec(eD), tot?'concordam em '+Math.round(ig/tot*100)+' % dos dias':'', 'var(--ink)']
 ];
 document.getElementById('rcS7k').innerHTML=k.map(function(x,j){
  return '<div><div class="l">'+x[0]+'</div><div class="v'+(j>1?' t':'')+'" style="color:'+(x[3]||'var(--mut)')+'">'+rc7Esc(x[1])+'</div><div class="s">'+rc7Esc(x[2])+'</div></div>';
 }).join('');
 const W=svg.clientWidth||800, pl=92, gw=W-pl-10, x=i=>pl+i/Math.max(1,N-1)*gw, cw=(gw/N+0.6).toFixed(1);
 let out='';
 [['de 7 dias',e7,4],['do dia',eD,26]].forEach(function(r){
  out+='<text x="0" y="'+(r[2]+13)+'" font-size="13" fill="var(--ink)">'+r[0]+'</text>';
  const dy={carga:0, moderado:6, recuar:12};
  out+='<rect x="'+pl+'" y="'+r[2]+'" width="'+gw+'" height="18" fill="#21262d" opacity="0.5"/>';
  for(let i=0;i<N;i++) if(r[1][i]) out+='<rect x="'+x(i).toFixed(1)+'" y="'+(r[2]+dy[r[1][i]])+'" width="'+cw+'" height="6" fill="'+RC_COR[r[1][i]]+'" opacity="'+(r[0]==='do dia'?0.7:1)+'"/>';
 });
 const top=64, bot=194, y=v=>bot-(v+1)/2*(bot-top);
 out+='<text x="0" y="'+(top+10)+'" font-size="13" fill="var(--ink)">score</text>';
 [[1,'+1'],[0,'0'],[-1,'−1']].forEach(function(g){
  out+='<line x1="'+pl+'" x2="'+(pl+gw)+'" y1="'+y(g[0])+'" y2="'+y(g[0])+'" stroke="#21262d" stroke-width="1"/>'
   +'<text x="'+(pl-6)+'" y="'+(y(g[0])+4)+'" font-size="11" text-anchor="end" fill="var(--mut)">'+g[1]+'</text>'; });
 [[0.5,'Forte 0,5'],[-0.2,'Recuar −0,2']].forEach(function(g){
  out+='<line x1="'+pl+'" x2="'+(pl+gw)+'" y1="'+y(g[0])+'" y2="'+y(g[0])+'" stroke="var(--mut)" stroke-dasharray="6 4" stroke-width="1.5"/>'
   +'<text x="'+(pl-6)+'" y="'+(y(g[0])+4)+'" font-size="11" text-anchor="end" fill="var(--mut)">'+g[1].split(' ')[1]+'</text>'; });
 [[S.dia,'var(--mut)',1.2],[S.sete,'var(--ink)',2]].forEach(function(r){
  let p=''; for(let i=0;i<N;i++) if(r[0][i]!=null) p+=(p?'L':'M')+x(i).toFixed(1)+','+y(r[0][i]).toFixed(1);
  out+='<path d="'+p+'" fill="none" stroke="'+r[1]+'" stroke-width="'+r[2]+'"/>';
 });
 rcTicks(N, gw, 60).forEach(function(i,j){
  out+='<text x="'+x(i)+'" y="'+(bot+18)+'" font-size="11" text-anchor="'+(j===0?'end':'middle')+'" fill="var(--mut)">'+rc7D(RC.datas[i])+'</text>'; });
 svg.setAttribute('viewBox','0 0 '+W+' '+(bot+26)); svg.setAttribute('height',bot+26);
 svg.innerHTML=out;
 const lg=document.getElementById('rcS7Leg');
 const html='<div class="legend" id="rcS7Leg"><span><i style="background:var(--ink);height:2px;vertical-align:3px"></i>síntese de 7 dias (a recomendação)</span><span><i style="background:var(--mut);height:2px;vertical-align:3px"></i>sinal do dia</span><span>tracejado: limiares de Forte (0,5) e Recuar (−0,2)</span><span>faixas: Forte em cima, Moderado no meio, Recuar em baixo</span></div>';
 if(lg) lg.outerHTML=html; else svg.parentNode.insertAdjacentHTML('afterend', html);
}

function rc7Corr(){
 const c=(RC||{}).correlacoes_7d||{}, box=document.getElementById('rcCorr7');
 if(!c.ok||!(c.linhas||[]).length){ box.innerHTML='<p class="mut">Sem dados suficientes.</p>'; return; }
 const bar=t=>{
  if(!t) return '<div class="trk"></div>';
  const w=Math.abs(t.rho)*50, cor=t.rho>0?'var(--mel)':'var(--pio)';
  return '<div class="trk"><div class="z"></div><div class="b" style="'+(t.rho>=0?'left:50%':'left:'+(50-w)+'%')
   +';width:'+w+'%;'+(t.significativa?'background:'+cor:'background:transparent;border:1.5px solid var(--mut)')+'"></div></div>';
 };
 const txt=t=>t?rcSinal(t.rho,2)+' · '+t.lag+' d':'—';
 box.innerHTML='<p class="mut" style="margin:0 0 6px;">Contra o LnRMSSD, do dia e entre médias de 7 dias. '
  +rc7Esc(c.metodo)+'. Azul: sobem juntos. Vermelho: movem-se ao contrário. Barra cheia: significativa; vazada: não. "Usar" indica a mais forte entre as significativas.</p>'
  +'<table style="min-width:520px"><thead><tr><th>Série</th><th style="width:32%">do dia</th><th style="width:32%">médias de 7 dias</th><th>usar</th></tr></thead><tbody>'
  +c.linhas.map(function(l){
   return '<tr><td>'+rc7Esc(RC7_SERIE[l.serie]||rcNome(l.serie))+'</td>'
    +'<td>'+bar(l.dia)+'<span class="mut">'+txt(l.dia)+'</span></td>'
    +'<td>'+bar(l.sete)+'<span class="mut">'+txt(l.sete)+'</span></td>'
    +'<td><b>'+(l.usar==='7d'?'7 dias':l.usar==='dia'?'do dia':'—')+'</b></td></tr>';
  }).join('')+'</tbody></table>';
}

// tira do wellness com a banda, dentro do bloco "Wellness: folha diária"
function rc7Wellness(){
 const w=(RC||{}).wellness_serie, box=document.getElementById('rcWlSvg');
 if(!w||!box) return;
 const N=w.length, W05=0.5/1.5, W1=1/1.5;
 const W=box.clientWidth||800, pl=46, gw=W-pl-10, x=i=>pl+i/Math.max(1,N-1)*gw, cw=(gw/N+0.6).toFixed(1);
 const top=8, bot=130, y=v=>bot-(v+1)/2*(bot-top);
 let out='';
 for(let i=0;i<N;i++) if(w[i]!=null){
  const c=w[i]>W05?'var(--mel)':w[i]<-W05?'var(--pio)':null;
  if(c) out+='<rect x="'+x(i).toFixed(1)+'" y="'+top+'" width="'+cw+'" height="'+(bot-top)+'" fill="'+c+'" opacity="0.2"/>';
 }
 out+='<rect x="'+pl+'" y="'+y(W05)+'" width="'+gw+'" height="'+(y(-W05)-y(W05))+'" fill="var(--band)"/>';
 [[W1,'+1 SD'],[0,'0'],[-W1,'−1 SD']].forEach(function(g){
  out+='<line x1="'+pl+'" x2="'+(pl+gw)+'" y1="'+y(g[0])+'" y2="'+y(g[0])+'" stroke="var(--mut)" stroke-dasharray="6 4" stroke-width="1"/>'
   +'<text x="'+(pl-4)+'" y="'+(y(g[0])+4)+'" font-size="11" text-anchor="end" fill="var(--mut)">'+g[1]+'</text>';
 });
 let p=''; for(let i=0;i<N;i++) if(w[i]!=null) p+=(p?'L':'M')+x(i).toFixed(1)+','+y(w[i]).toFixed(1);
 out+='<path d="'+p+'" fill="none" stroke="var(--ink)" stroke-width="1.5"/>';
 box.setAttribute('viewBox','0 0 '+W+' '+(bot+6)); box.setAttribute('height',bot+6);
 box.innerHTML=out;
 const v=rc7Ult(w), est=document.getElementById('rcWlEst');
 if(est&&v!=null) est.innerHTML='Hoje: '+rcDot(v>W05?'var(--mel)':v<-W05?'var(--pio)':'var(--mut)')+'<b>'
  +(v>W1?'acima de 1 SD':v>W05?'acima da banda':v<-W1?'abaixo de 1 SD':v<-W05?'abaixo da banda':'dentro da banda')
  +'</b> <span class="mut">(voto '+rcN(v,2)+'; banda ± 0,5 SD = ±'+rcN(W05,2)+', tracejado ± 1 SD)</span>';
}

let rcRz=null;
window.addEventListener('resize', function(){
 if(!RC) return;
 clearTimeout(rcRz);
 rcRz=setTimeout(function(){
  try{ rcDesenhaDecisao(); rcGrafico(); rc7Fis(); rc7Sintese(); rc7Wellness(); rc7Painel(); rcRedesenhar(); }catch(e){ console.error(e); }
 }, 150);
});

rcIniJanela();
rcCarregar();
"""


def render():
    from flask import render_template_string
    return render_template_string(page('Recovery', SLUG, BODY, JS))
