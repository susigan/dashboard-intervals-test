"""tab_cp_model.py — Critical Power, W' e histórico do perfil.

Os MMP vêm da tabela power_curves, sincronizada da API da Intervals.icu —
a mesma fonte do perfil metabólico, para o CP e o MLSS não assentarem em
números diferentes.

Secções: modelos de CP com SEE% e curva P(t), gravação de instantâneos
(com data de referência) e histórico.
"""

from tabs.base import page

SLUG = 'cp'

BODY = """
<style>
 /* Estrutura de «figura de laboratorio» no tema escuro e nos tamanhos do resto do dashboard */
 #cpw input[type=checkbox]{min-width:0;width:auto;margin:0}
 #cpw input[type=number]{min-width:0;font-variant-numeric:tabular-nums}
 #cpw button{background:#1c2331;border:1px solid #30363d;color:#c9d1d9;border-radius:6px;padding:5px 10px;font:inherit;font-size:12px;cursor:pointer}
 #cpw button:hover{background:#22304a}
 #cpw :is(button,select,input,a,summary):focus-visible{outline:2px solid #58A6FF;outline-offset:2px}
 #cpw button:disabled{opacity:.6;cursor:wait}
 #cpw table{font-variant-numeric:tabular-nums}
 #cpw p, #cpw .aviso, #cpw figcaption{text-wrap:pretty}
 #cpw p{max-width:78ch}
 #cpw h2, #cpw h3{text-wrap:balance}
 #cpw h3.sub{font-size:12px;color:#8b949e;font-weight:600;margin:16px 0 6px;text-transform:none;letter-spacing:0}
 #cpw details summary{cursor:pointer;font-size:12px;color:#8b949e}
 #cpw .cap{font-size:12px;line-height:1.5;color:#8b949e;margin:6px 0 0}
 #cpw .tcap{font-size:12px;margin:0 0 6px;color:#8b949e}
 #cpw .cap b, #cpw .tcap b{color:#c9d1d9}
 #cpw ol.notas{margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:0 24px}
 #cpw .aviso{list-style:none;display:flex;gap:8px;padding:6px 0;margin:0;border-bottom:1px solid #21262d;font-size:12.5px;line-height:1.45;color:#c9d1d9}
 #cpw .aviso .n{flex:none;font-weight:600}
 #cpw .hero{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:28px;align-items:start;margin-top:14px}
 #cpw .big{font-size:40px;line-height:1.05;font-weight:600;font-variant-numeric:tabular-nums;color:#e6e6e6}
 #cpw .big small{font-size:16px;font-weight:400;margin-left:4px;color:#8b949e}
 #cpw .kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-top:1px solid #21262d;border-bottom:1px solid #21262d}
 #cpw .kpis div{padding:8px 0}
 #cpw .kpis span{display:block;font-size:11.5px;color:#8b949e}
 #cpw .kpis b{font-size:12.5px;color:#c9d1d9}
 #cpw .alvos{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}
 #cpw .alvo{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:10px 12px}
 #cpw .alvo .d{font-size:12px;color:#8b949e}
 #cpw .alvo .w{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums;color:#e6e6e6;margin:2px 0}
 #cpw .alvo .w small{font-size:12px;color:#8b949e;font-weight:400}
 #cpw .alvo p{font-size:12px;color:#c9d1d9;margin:0}
 #cpw .proxtab td, #cpw .proxtab th{white-space:nowrap}
 #cpw .ord{display:inline-block;font-size:11px;padding:0 6px;border-radius:10px;border:1px solid #30363d;margin-right:4px}
 #cpw .reserva{padding:10px 12px;background:#2d2107;border:1px solid #9e6a03;border-radius:6px;font-size:12.5px;color:#c9d1d9}
 #cpw .two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:24px}
 #cpw .two.seas{grid-template-columns:minmax(0,5fr) minmax(0,7fr)}
 @media (max-width:820px){ #cpw .hero, #cpw .two, #cpw .two.seas{grid-template-columns:minmax(0,1fr)} }
 /* toque: alvos com pelo menos 36 px de altura */
 @media (pointer:coarse){
  #cpw button, #cpw select, #cpw input[type=number], #cpw input[type=date]{min-height:36px}
  #cpw input[type=checkbox]{width:20px;height:20px}
  #cpw label:has(> input[type=checkbox]){display:inline-flex;align-items:center;gap:6px;min-height:36px}
 }
</style>
<div id="cpw">

  <div class="controls" style="margin-bottom:0;">
    <h1>CP Model</h1>
    <label class="sel">Modalidade
      <select id="cpModalidade" onchange="cpPeriodos().then(cpCarregar); cpHistorico(); cpSeasonsCarregar();">
        <option>Bike</option><option>Row</option>
        <option>Ski</option><option>Run</option>
      </select>
    </label>
    <label class="sel">Período
      <select id="cpPeriodo" onchange="cpCarregar()"></select>
    </label>
    <button onclick="cpCarregar()">Recalcular</button>
    <span id="cpEstado" role="status" style="color:#8b949e;font-size:12px;"></span>
  </div>

  <section class="hero" id="cpHero">
    <div style="display:flex;flex-direction:column;gap:18px;">
      <p id="cpHeroMeta" style="margin:0;color:#8b949e;font-size:13px;">a calcular…</p>
      <div style="display:flex;flex-wrap:wrap;gap:18px 40px;">
        <div><div style="font-size:12.5px;color:#8b949e;">Critical Power</div>
          <div class="big" id="cpHeroCp">—</div>
          <div id="cpHeroCpD" style="font-size:12.5px;margin-top:6px;color:#8b949e;"></div></div>
        <div><div style="font-size:12.5px;color:#8b949e;">W′</div>
          <div class="big" id="cpHeroWp">—</div>
          <div id="cpHeroWpD" style="font-size:12.5px;margin-top:6px;color:#8b949e;"></div></div>
      </div>
      <div id="cpProxTeste"></div>
      <div class="kpis" id="cpHeroKpis"></div>
      <div id="cpHeroAviso"></div>
    </div>
    <figure style="margin:0;">
      <div class="chartbox"><svg id="cpFig1" viewBox="0 0 640 400" role="img" aria-label="Fig. 1" style="width:100%;height:auto;display:block;"></svg></div>
      <figcaption class="cap"><b>Fig. 1</b> O CP é o declive e o W′ a ordenada na origem: trabalho = CP × t + W′. Pontos: os MMP que entram no ajuste do modelo escolhido.</figcaption>
    </figure>
  </section>

  <h2>Notas do ajuste</h2>
  <div class="controls" style="margin-bottom:8px;">
    <span style="color:#8b949e;font-size:12.5px;">Durações:</span>
    <span id="cpDurs" style="display:flex;flex-wrap:wrap;align-items:center;gap:6px 4px;"></span>
  </div>
  <div id="cpValidacao"></div>

  <div style="display:none;">
    <input type="checkbox" id="cpUsarPmax" checked>
    <input type="checkbox" id="cpExclDup" checked>
    <select id="cpModo"><option value="margem" selected>margem</option></select>
    <select id="cpMinPts"><option value="3" selected>3</option></select>
  </div>

  <div id="cpRun" style="display:none;">
   <h2>Velocidade crítica (pace)</h2>
   <p style="color:#8b949e;font-size:12.5px;margin:-4px 0 10px;">CS e D′ dos melhores paces de 2 a 20 min, no mesmo período do CP.</p>
   <div id="cpRunCards" style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:10px;"></div>
   <div id="cpRunTxt" style="font-size:12.5px;margin-bottom:10px;"></div>
   <div style="overflow-x:auto;"><table class="cpt" id="cpRunTab" style="min-width:620px;"></table></div>
   <h3 class="sub">Custo (W/kg ÷ m/s) de cada corrida</h3>
   <p style="color:#8b949e;font-size:12.5px;margin:0 0 6px;">Um ponto fora da linha costuma ser GPS, vento ou calibração.</p>
   <svg id="cpRunSerie" width="100%" height="150" style="background:#0d1117;border:1px solid #30363d;border-radius:6px;"></svg>
  </div>

  <h2>Curva de potência</h2>
  <div class="controls" style="margin:0 0 6px;">
    <button id="cpZoomBt" onclick="cpZoom()" aria-pressed="false">Ver de 1 s a 60 min</button>
    <span style="color:#8b949e;font-size:12px;">A vista de 1–20 min é a do ajuste e dos testes sugeridos.</span>
  </div>
  <figure style="margin:0;">
  <div class="chartbox" style="position:relative;">
    <canvas id="chCP" height="320"></canvas>
    <div id="cpTip" style="display:none;position:absolute;pointer-events:none;
      background:#161b22;border:1px solid #30363d;border-radius:6px;
      padding:6px 9px;font-size:12px;color:#c9d1d9;z-index:5;max-width:230px;"></div>
  </div>
  <figcaption class="cap" id="cpFig2Cap" style="max-width:110ch;"><b>Fig. 2</b> Curva de potência de 1 a 20 min. Linha azul: o modelo escolhido; faixa: entre os modelos M1, M2 e M3. Pontos: os melhores actuais, com a idade em dias; ◆ juntados das atividades. Traços laranja e amarelo: os testes sugeridos e a potência-alvo. Abaixo de 2 min o modelo não dá alvo. Toca ou passa o rato num ponto para ver a data e o erro.</figcaption>
  </figure>
  <div id="cpLegenda" style="margin-top:6px;"></div>
  <div id="cpTeto" style="margin-top:8px;"></div>
  <details style="margin-top:10px;">
    <summary style="padding:4px 0;">O que significa cada linha do gráfico</summary>
    <div id="cpGlossario" style="margin-top:6px;"></div>
  </details>

  <h2>Análise do ajuste</h2>
  <div class="two">
    <figure style="margin:0;">
      <div style="font-size:12.5px;color:#8b949e;margin-bottom:4px;min-height:34px;display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
        Resíduos do modelo
        <select id="cpResidModelo" aria-label="Modelo dos resíduos" onchange="cpResidDraw(); cpAnalise();"></select></div>
      <div class="chartbox"><canvas id="chResid" height="240"></canvas></div>
      <figcaption class="cap"><b>Fig. 3</b> Resíduos, observado menos previsto, em cada duração. Vazios ficaram fora do ajuste.</figcaption>
    </figure>
    <figure style="margin:0;">
      <div style="font-size:12.5px;color:#8b949e;margin-bottom:4px;min-height:34px;display:flex;align-items:center;">W′ ponto a ponto</div>
      <div class="chartbox"><canvas id="chVelo" height="240"></canvas></div>
      <figcaption class="cap"><b>Fig. 4</b> W′ = t × (P − CP) em cada ponto; devia ser constante. Verde dentro de 2–20 min, laranja fora.</figcaption>
    </figure>
  </div>
  <div id="cpAnaliseTexto" style="margin-top:10px;"></div>
  <details style="margin-top:10px;">
    <summary style="padding:4px 0;">Diagnóstico Veloclinic em detalhe</summary>
    <div id="cpDetalhe" style="margin-top:6px;overflow-x:auto;"></div>
  </details>

  <h2>Modelos e concordância</h2>
  <div class="two" style="align-items:start;">
    <div>
      <p class="tcap"><b>Tabela 1</b> Modelos ajustados. Só M1, M2 e M3 disputam o escolhido; o SEE mede a distância aos pontos, não se o CP está certo.</p>
      <div id="cpModelos" style="overflow-x:auto;"></div>
    </div>
    <div>
      <p class="tcap"><b>Tabela 2</b> Concordância com o Moxy e o perfil metabólico.</p>
      <div id="cpConc"><span style="color:#8b949e;font-size:12.5px;">a carregar o perfil e o Moxy...</span></div>
    </div>
  </div>

  <h2>Pontos do ajuste</h2>
  <div id="cpSensib"></div>
  <div id="cpMMP" style="margin-top:10px;"></div>
  <div id="cpPontosAtv" style="margin-top:14px;overflow-x:auto;"></div>

  <h2>CP de cada season</h2>
  <div class="two seas" style="align-items:start;">
    <figure style="margin:0;">
      <div class="chartbox"><svg id="cpFig5" viewBox="0 0 480 280" role="img" aria-label="Fig. 5" style="width:100%;height:auto;display:block;"></svg></div>
      <figcaption class="cap"><b>Fig. 5</b> CP no fim de cada season, com os esforços até esse dia.</figcaption>
    </figure>
    <div>
      <p class="tcap"><b>Tabela 4</b> CP de cada season, com os esforços até ao seu último dia (a actual até hoje). Só se gravam as novas ou diferentes.</p>
      <div id="cpSeasons" style="overflow-x:auto;"></div>
      <div class="controls" style="margin-top:10px;">
        <button id="cpSeasBtn" onclick="cpSeasonsGravar(false)">Gravar</button>
        <button onclick="cpSeasonsGravar(true)">Gravar todas as modalidades</button>
        <span id="cpSeasEstado" style="color:#8b949e;font-size:12px;"></span>
      </div>
    </div>
  </div>

  <h2>Fiabilidade dos campos</h2>
  <div id="cpFiab" style="overflow-x:auto;"></div>

  <h2>Guardar instantâneo</h2>
  <div class="controls">
    <label class="sel">Modelo de CP
      <select id="cpModeloEscolhido" style="min-width:160px" onchange="cpDraw(); cpConcRender(); cpHeroRender();"></select></label>
    <label class="sel">Data de referência
      <input type="date" id="cpDataRef" style="width:160px"></label>
    <label class="sel"><input type="checkbox" id="cpGravaCp" checked> CP</label>
    <label class="sel"><input type="checkbox" id="cpGravaPerfil" checked> perfil metabólico</label>
    <label class="sel"><input type="checkbox" id="cpGravaLim" checked> intervalos dos campos</label>
    <button id="cpBtGuardar" onclick="cpGuardar()">Guardar</button>
    <span id="cpGuardarEstado" style="color:#8b949e;font-size:12px;"></span>
  </div>
  <p style="color:#8b949e;font-size:12.5px;">Grava o modelo escolhido com as durações, os valores editados e o período que estão na página. A mesma data substitui a gravação anterior.</p>

  <h2>Histórico</h2>
  <div class="controls">
    <label class="sel">De <input type="date" id="cpHistDe" style="width:160px"></label>
    <label class="sel">Até <input type="date" id="cpHistAte" style="width:160px"></label>
    <button onclick="cpHistorico()">Ver</button>
    <span id="cpHistEstado" role="status" style="color:#8b949e;font-size:12px;"></span>
  </div>
  <figure style="margin:0;">
    <div class="chartbox"><canvas id="chHist" height="280"></canvas></div>
    <figcaption class="cap"><b>Fig. 6</b> Evolução dos instantâneos gravados.</figcaption>
  </figure>
  <div id="cpHistTabela" style="overflow-x:auto;margin-top:8px;"></div>

</div>
"""

JS = """
let CP = null, HIST = null, CP_AJUSTES = '', CP_OPCOES = {};
let CP_ESCALA = null, CP_PONTOS = [], CP_DURS = [];
// Corrida: pace equivalente de uma potencia, em plano (custo habitual e peso)
let RUNEQ = null;
function paceEq(w){
 if(!RUNEQ||!w||w<=0) return null;
 const v=w/(RUNEQ.peso*RUNEQ.hab); if(!(v>0)) return null;
 const s=Math.round(1000/v); return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');
}

// Corrida: cartoes, texto e tabela da velocidade critica. O CP de potencia e'
// o do grafico (mesmo periodo, mesmo modelo escolhido); o instantaneo gravado
// que manda no W' aparece a parte quando e' diferente.
let RUNCS=null;
function cpRunCPEscolhido(){
 if(!CP||!CP.ok) return null;
 const sel=document.getElementById('cpModeloEscolhido');
 const n=(sel&&sel.value)||(CP.melhor||{}).nome;
 const m=(CP.modelos||{})[n]||CP.melhor;
 if(!m||!m.cp) return null;
 return {cp:m.cp, wp:m.wp, nome:n||m.nome};
}
function cpRunRender(){
 const d=RUNCS; if(!d) return;
 const nf=x=>String(x).replace('.',',');
 const card=(l,v,sub)=>'<div style="background:#161b22;border:1px solid #30363d;border-radius:8px;padding:8px 12px;min-width:150px;"><div style="font-size:11.5px;color:#8b949e;">'+l+'</div><div style="font-size:19px;font-weight:600;">'+v+'</div>'+(sub?'<div style="font-size:11.5px;color:#8b949e;">'+sub+'</div>':'')+'</div>';
 const m=(d.vel||{}).modelo, g=(d.gap||{}).modelo, cp=cpRunCPEscolhido(), inst=d.cp_potencia||{};
 const emVigor=inst.cp_w&&String(inst.origem||'').indexOf('instant')===0&&(!cp||Math.abs(inst.cp_w-cp.cp)>1);
 const seaAtual=String(d.ambito||'').replace(/^season /,'');
 const outras=[...new Set(Object.values(d.seasons_dos_pontos||{}))].filter(x=>x&&x!==seaAtual);
 document.getElementById('cpRunCards').innerHTML=
  card('Velocidade crítica', m?m.pace+' /km':'—', m?nf(m.kmh)+' km/h · '+d.ambito:'')
  +card('D′ (reserva de distância)', m?Math.round(m.d_linha)+' m':'—', m?'SEE '+nf(m.see_pct)+'% · '+m.n_pts+' pontos':'')
  +card('CS ajustada à inclinação', g?g.pace+' /km':'—', g?nf(g.kmh)+' km/h (GAP)':'')
  +card('CP de potência', cp?Math.round(cp.cp)+' W':'a calcular…', cp?cp.nome+' · o do gráfico':'')
  +card('CP que o pace prevê', d.cp_pelo_pace_w?d.cp_pelo_pace_w+' W':'—', d.custo_habitual?'CS × custo '+nf(d.custo_habitual.toFixed(2))+' × '+nf(d.peso)+' kg':'')
  +(emVigor?card('CP em vigor hoje no W′', Math.round(inst.cp_w)+' W', 'instantâneo gravado '+(inst.data_referencia||'')+(inst.wp_j?' · W′ '+nf((inst.wp_j/1000).toFixed(1))+' kJ':'')):'');
 let t='';
 if(outras.length) t+='Pontos de pace da season '+outras.join(', ')+': a season '+seaAtual+' ainda não chegou a menos de 5% dela (a mesma regra do CP). ';
 if(!m) t+='Faltam melhores de pace entre 2 e 20 min neste período ('+d.n_sessoes+' corridas com pace calculado).';
 else if(cp&&d.cp_pelo_pace_w){
  const dif=(cp.cp-d.cp_pelo_pace_w)/d.cp_pelo_pace_w*100;
  t+=Math.abs(dif)<=6?'O CP de potência e a velocidade crítica concordam ('+(dif>0?'+':'')+nf(dif.toFixed(1))+'%).'
   :'O CP de potência está '+nf(Math.abs(dif).toFixed(0))+'% '+(dif>0?'acima':'abaixo')+' do que o pace prevê: '+(dif>0?'há recordes de potência sem pace que os acompanhe (GPS, calibração, subidas). Vê a tab Recordes.':'a potência do relógio está a ler baixo, ou o CP tem poucos esforços.');
 }
 if(emVigor) t+=' O W′ das sessões usa o instantâneo gravado em '+inst.data_referencia+' até ele ser apagado no histórico.';
 if(d.faltam) t+=' Faltam '+d.faltam+' corridas por calcular (em segundo plano).';
 document.getElementById('cpRunTxt').textContent=t;
 const pts=(d.vel||{}).pontos||[], gp={};((d.gap||{}).pontos||[]).forEach(p=>gp[p.secs]=p);
 const fmt=s=>s<60?s+' s':(s%60?Math.floor(s/60)+':'+String(s%60).padStart(2,'0'):s/60+' min');
 const th='style="text-align:left;padding:4px 8px;color:#8b949e;border-bottom:1px solid #30363d;"', td='style="padding:4px 8px;border-bottom:1px solid #21262d;"';
 const pcp=s=>(cp&&cp.wp&&paceEq(cp.cp+cp.wp/s))||'—';
 document.getElementById('cpRunTab').innerHTML='<tr><th '+th+'>Duração</th><th '+th+'>Melhor pace</th><th '+th+'>km/h</th><th '+th+'>Modelo CS</th><th '+th+'>Pace do CP</th><th '+th+'>GAP</th><th '+th+'>Data</th></tr>'
  +pts.map(p=>'<tr><td '+td+'>'+fmt(p.secs)+'</td><td '+td+'>'+p.pace+'</td><td '+td+'>'+nf(p.kmh)+'</td><td '+td+'>'+(p.previsto_pace||'—')+'</td><td '+td+' title="pace equivalente de CP + W′/t, em plano">'+pcp(p.secs)+'</td><td '+td+'>'+((gp[p.secs]||{}).pace||'—')+'</td><td '+td+'><a href="/activity/'+p.activity_id+'">'+p.date+'</a></td></tr>').join('');
}

function cpRunCS(){
 const box=document.getElementById('cpRun');
 if(document.getElementById('cpModalidade').value!=='Run'){box.style.display='none';
  RUNCS=null; if(RUNEQ){RUNEQ=null; if(CP&&CP.ok) cpDraw();} return;}
 box.style.display='';
 const per=document.getElementById('cpPeriodo').value.split(':');
 let q='';
 if(per[0]==='janela'){const d=new Date(Date.now()-per[1]*864e5);q='?desde='+d.toISOString().slice(0,10);}
 else if(per[0]==='ano') q='?desde='+per[1]+'-01-01&ate='+per[1]+'-12-31';
 else if(per[1]) q='?season='+encodeURIComponent(per[1]);
 const nf=x=>String(x).replace('.',',');
 const card=(l,v,sub)=>'<div style="background:#161b22;border:1px solid #30363d;border-radius:8px;padding:8px 12px;min-width:150px;"><div style="font-size:11.5px;color:#8b949e;">'+l+'</div><div style="font-size:19px;font-weight:600;">'+v+'</div>'+(sub?'<div style="font-size:11.5px;color:#8b949e;">'+sub+'</div>':'')+'</div>';
 document.getElementById('cpRunTxt').textContent='a calcular…';
 fetch('/api/run/velocidade_critica'+q).then(cpJson).then(function(d){
  if(d.status!=='ok'){document.getElementById('cpRunTxt').textContent='Erro: '+(d.mensagem||'');return;}
  RUNEQ=(d.custo_habitual&&d.peso)?{hab:d.custo_habitual,peso:d.peso}:null;
  if(CP&&CP.ok) cpDraw();
  RUNCS=d; cpRunRender();
  const sv=document.getElementById('cpRunSerie'), se=(d.serie_custo||[]).filter(x=>x.custo>0.6&&x.custo<3);
  if(se.length<2){sv.innerHTML='<text x="12" y="80" fill="#8b949e" font-size="12">Ainda sem corridas com potência e pace calculados.</text>';return;}
  const W=sv.clientWidth||700,H=150,L=40,R=10,T=10,B=22;
  const ys=se.map(x=>x.custo),mn=Math.min(...ys)-0.05,mx=Math.max(...ys)+0.05;
  const X=i=>L+i*(W-L-R)/(se.length-1),Y=v=>T+(mx-v)/(mx-mn)*(H-T-B);
  let h='';
  if(d.custo_habitual){const y=Y(d.custo_habitual);h+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y+'" y2="'+y+'" stroke="#2ECC71" stroke-dasharray="4 3" opacity=".6"/><text x="'+(W-R-4)+'" y="'+(y-4)+'" fill="#2ECC71" font-size="11" text-anchor="end">habitual '+nf(d.custo_habitual.toFixed(2))+'</text>';}
  [mn+0.05,(mn+mx)/2,mx-0.05].forEach(v=>h+='<text x="4" y="'+(Y(v)+4)+'" fill="#8b949e" font-size="10">'+nf(v.toFixed(2))+'</text>');
  h+=se.map((x,i)=>{const fora=d.custo_habitual&&Math.abs(x.custo-d.custo_habitual)/d.custo_habitual>0.12;
   return '<a href="/activity/'+x.activity_id+'"><circle cx="'+X(i)+'" cy="'+Y(x.custo)+'" r="3.5" fill="'+(fora?'#F0883E':'#5DADE2')+'"><title>'+x.date+' · '+nf(x.custo.toFixed(2))+'</title></circle></a>';}).join('');
  h+='<text x="'+L+'" y="'+(H-6)+'" fill="#8b949e" font-size="10">'+se[0].date+'</text><text x="'+(W-R)+'" y="'+(H-6)+'" fill="#8b949e" font-size="10" text-anchor="end">'+se[se.length-1].date+'</text>';
  sv.innerHTML=h;
 }).catch(e=>{document.getElementById('cpRunTxt').textContent='Erro: '+e.message;});
}

// Resposta da API: JSON, ou um erro legivel quando o servidor devolve HTML
// (502/504 da Railway) ou nada -- antes dava «Unexpected token <».
function cpJson(r){
 return r.json().catch(function(){
  return {status:'erro', ok:false, mensagem:'resposta inválida do servidor (HTTP '+r.status+'). Tenta outra vez daqui a pouco.'};
 });
}
// Mensagem junto do controlo (substitui os alert(): nao bloqueia a pagina
// e fica visivel ao lado do botao que a causou).
function cpMsg(el, txt, erro){
 if(!el) return;
 let s = el.id==='cpEstado'||el.id==='cpHistEstado' ? el : el.parentNode.querySelector('.cpMsg');
 if(!s){ s=document.createElement('span'); s.className='cpMsg'; s.style.marginLeft='8px'; s.style.fontSize='12px'; el.parentNode.appendChild(s); }
 s.setAttribute('role', erro ? 'alert' : 'status');
 s.textContent = txt; s.style.color = erro ? '#FF7B72' : '#8b949e';
}
function cpRotular(id, txt){ const c=document.getElementById(id); if(c){ c.setAttribute('role','img'); c.setAttribute('aria-label', txt); } }

// ── Primeiro ecra: CP e W' de hoje, fiabilidade e Fig. 1 (trabalho x tempo) ──
const CP_F = (v,d)=>v==null||isNaN(v)?'—':Number(v).toFixed(d).replace('.',',');
function cpEsc(t){ return String(t==null?'':t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function cpHeroRender(){
 if(!CP || !CP.ok) return;
 const sel = document.getElementById('cpModeloEscolhido');
 const nome = (sel && sel.value) || (CP.melhor||{}).nome;
 const m = (CP.modelos||{})[nome] || CP.melhor || {};
 if(!m.cp) return;
 const mod = document.getElementById('cpModalidade').value;
 document.getElementById('cpHeroMeta').textContent = mod + ' · ' + (CP.ambito||'') + ' · modelo ' + (nome||'');
 document.getElementById('cpHeroCp').innerHTML = CP_F(m.cp, m.cp%1?1:0) + '<small>W</small>';
 document.getElementById('cpHeroWp').innerHTML = CP_F(m.wp/1000, 1) + '<small>kJ</small>';
 // mudanca face a' season anterior gravada
 let dCp = '', dWp = '';
 const ls = (SEAS && SEAS.seasons) || [];
 const i = ls.findIndex(l=>l.season===CP.season);
 const ant = i>0 ? ls[i-1] : null;
 if(ant && ant.cp_w){
  const dc = m.cp - ant.cp_w, dw = (m.wp - ant.wp_j)/1000;
  dCp = '<span style="color:'+(dc>=0?'#3FB950':'#F85149')+';">'+(dc>=0?'+':'−')+CP_F(Math.abs(dc),1)+' W</span> desde '+cpEsc(ant.season);
  dWp = (dw>=0?'+':'−')+CP_F(Math.abs(dw),1)+' kJ desde '+cpEsc(ant.season);
 }
 document.getElementById('cpHeroCpD').innerHTML = dCp;
 document.getElementById('cpHeroWpD').innerHTML = dWp;
 const pts = m.pontos_usados || CP.mmp_pts || [];
 const durs = pts.map(p=>p.t).sort((a,b)=>a-b);
 const mm = t=>t<90?t+' s':Math.round(t/60)+' min';
 const wkg = CONC && CONC.indices_curva && CONC.indices_curva.wp_j_kg;
 document.getElementById('cpHeroKpis').innerHTML =
   '<div><span>SEE</span><b>'+CP_F(m.see_pct,2)+' %</b></div>'
  +'<div><span>Pontos no ajuste</span><b>'+pts.length+(durs.length?' · '+mm(durs[0])+'–'+mm(durs[durs.length-1]):'')+'</b></div>'
  +'<div><span>'+(wkg?'W′/kg':'Pmax')+'</span><b>'+(wkg?Math.round(wkg)+' J/kg':(CP.pmax?Math.round(CP.pmax)+' W':'—'))+'</b></div>';
 // reserva: sensibilidade ou avisos de gravidade media/alta
 const sb = CP.sensibilidade || {};
 const graves = (CP.validacao||[]).filter(a=>a.gravidade==='alto'||a.gravidade==='medio');
 let av = '';
 if(sb.suficiente && sb.amplitude_pct >= 10)
  av = 'O CP muda '+CP_F(sb.amplitude_w,1)+' W ('+CP_F(sb.amplitude_pct,1)+' %) conforme as durações usadas. '+cpEsc(sb.veredicto||'');
 if(graves.length) av += (av?' ':'') + graves.map(a=>cpEsc(a.texto)).join(' ');
 document.getElementById('cpHeroAviso').innerHTML = av
  ? '<div class="reserva"><p style="margin:0 0 4px;font-weight:600;color:#E3B341;">Usa com reserva</p><p style="margin:0;">'+av+'</p></div>'
  : '<div class="reserva" style="background:#0f2a17;border-color:#238636;"><p style="margin:0;font-weight:700;color:#3FB950;">Ajuste estável: as durações concordam entre si.</p></div>';
 cpFig1(m, pts);
 cpProxRender();
}
// ── Proximo teste para validar a curva (1 a 20 min), calculado no servidor ──
const CP_ORD_COR = ['#F0883E','#E3B341','#8b949e'];
function cpDurTxt(t){ return t<60 ? Math.round(t)+' s' : Math.round(t/60)+' min'; }
function cpProxRender(){
 const box = document.getElementById('cpProxTeste'); if(!box) return;
 const pt = CP && CP.proximo_teste;
 if(!pt || !pt.suficiente){ box.innerHTML = pt && pt.erro ? '<p style="color:#F0883E;font-size:12px;">Próximo teste: '+cpEsc(pt.erro)+'</p>' : ''; return; }
 const sg = pt.sugestoes || [];
 let h = '<p style="margin:0 0 8px;font-size:13px;font-weight:600;color:#c9d1d9;">Próximo teste para validar a curva <span style="color:#8b949e;font-weight:400;">· 1 a 20 min · recalculado a cada ajuste</span></p>';
 if(!sg.length) h += '<p style="font-size:12px;color:#3FB950;margin:0;">Os pontos do ajuste são recentes e batem com a curva: nenhum teste em falta.</p>';
 else h += '<div class="alvos">' + sg.map(function(s,i){
   const alvo = s.alvo_w ? s.alvo_w[0]+'–'+s.alvo_w[1] : (s.alvo_acima_de ? '> '+Math.round(s.alvo_acima_de) : '—');
   return '<div class="alvo"><div class="d"><span class="ord" style="color:'+CP_ORD_COR[Math.min(i,2)]+';border-color:'+CP_ORD_COR[Math.min(i,2)]+';">'+(i+1)+'.º</span>'
    + cpDurTxt(s.t)+' máximo</div><div class="w">'+alvo+' <small>W</small></div><p>'+cpEsc(s.motivo||'')+'</p></div>';
  }).join('') + '</div>';
 const ls = pt.linhas || [];
 if(ls.length){
  const f = (v,d)=>v==null?'—':CP_F(v,d);
  h += '<details style="margin-top:8px;"><summary>Porque estas durações</summary><div style="overflow-x:auto;margin-top:6px;"><table class="proxtab" style="min-width:640px;">'
   + '<tr><th>Duração</th><th style="text-align:right;">Melhor</th><th>Data · idade</th>'
   + Object.keys((ls.find(l=>Object.keys(l.previsto||{}).length)||{}).previsto||{}).map(n=>'<th style="text-align:right;">'+cpEsc(n.split(' ')[0])+' prevê</th>').join('')
   + '<th style="text-align:right;">Desvio</th><th style="text-align:right;">Peso no CP</th><th style="text-align:right;">Prioridade</th></tr>'
   + ls.map(function(l){
      const nomes = Object.keys((ls.find(x=>Object.keys(x.previsto||{}).length)||{}).previsto||{});
      const ci = l.idade_dias==null?'#8b949e':l.idade_dias>180?'#F0883E':l.idade_dias>60?'#E3B341':'#3FB950';
      const k = sg.findIndex(s=>s.t===l.t);
      return '<tr><td>'+(l.no_ajuste?'<b>'+cpDurTxt(l.t)+'</b>':cpDurTxt(l.t))+'</td><td style="text-align:right;">'+Math.round(l.w)+' W</td>'
       + '<td>'+(l.data||'—')+' · <span style="color:'+ci+';">'+(l.idade_dias==null?'—':l.idade_dias+' d')+'</span>'+(l.outra_season?' <span style="color:#8b949e;">('+cpEsc(l.season)+')</span>':'')+'</td>'
       + nomes.map(n=>'<td style="text-align:right;">'+(l.previsto&&l.previsto[n]!=null?Math.round(l.previsto[n])+' W':'—')+'</td>').join('')
       + '<td style="text-align:right;color:'+(l.desvio_pct!=null&&l.desvio_pct<-3?'#E3B341':'#c9d1d9')+';">'+(l.desvio_pct==null?'—':(l.desvio_pct>0?'+':'−')+f(Math.abs(l.desvio_pct),1)+' %')+'</td>'
       + '<td style="text-align:right;">'+(l.peso_w==null?'—':f(l.peso_w,0)+' W')+'</td>'
       + '<td style="text-align:right;">'+(k>=0?'<span class="ord" style="color:'+CP_ORD_COR[Math.min(k,2)]+';border-color:'+CP_ORD_COR[Math.min(k,2)]+';">'+(k+1)+'.º</span> ':'')+(l.prioridade==null?(l.no_ajuste?'—':'info'):f(l.prioridade,0))+'</td></tr>';
     }).join('') + '</table></div>'
   + '<p class="cap">Peso no CP: quanto o CP do M1 muda sem essa duração. Prioridade = peso × idade (1 até 60 dias, 1,5 até 180, 2 acima ou de outra season) + o desvio quando o melhor está mais de 3 % abaixo do previsto. Só entram as durações do ajuste; 1 e 2 min ficam como informação. Nada acima de 20 min.</p></details>';
 }
 box.innerHTML = '<div style="margin-top:2px;">'+h+'</div>';
}

function cpFig1(m, pts){
 const svg = document.getElementById('cpFig1'); if(!svg) return;
 const cp = m.cp, wp = m.wp/1000;
 if(!pts.length){ svg.innerHTML=''; return; }
 const tmax = Math.max.apply(null, pts.map(p=>p.t)) * 1.08;
 const kmax = Math.max(cp*tmax/1000 + wp, Math.max.apply(null, pts.map(p=>p.w*p.t/1000))) * 1.08;
 const W = Math.max(340, Math.min(1200, Math.round(svg.getBoundingClientRect().width) || 640));
 svg.setAttribute('viewBox', '0 0 '+W+' 400');
 const X = t=>56 + t/tmax*(W-76), Y = k=>356 - k/kmax*336;
 const passo = (mx,n)=>{ const r=mx/n, e=Math.pow(10,Math.floor(Math.log10(r))), f=r/e; return (f<1.5?1:f<3.5?2:f<7.5?5:10)*e; };
 const st = passo(tmax, W<500?4:W>800?10:6), sk = passo(kmax,6);
 let h = '';
 for(let k=0;k<=kmax;k+=sk) h += '<line x1="56" x2="'+(W-20)+'" y1="'+Y(k)+'" y2="'+Y(k)+'" stroke="#21262d"/><text x="48" y="'+(Y(k)+4)+'" text-anchor="end" font-size="11" fill="#8b949e">'+Math.round(k)+'</text>';
 for(let t=0;t<=tmax;t+=st) h += '<text x="'+X(t)+'" y="376" text-anchor="middle" font-size="11" fill="#8b949e">'+Math.round(t)+'</text>';
 h += '<line x1="56" x2="'+(W-20)+'" y1="356" y2="356" stroke="#c9d1d9" stroke-width="1.5"/><line x1="56" x2="56" y1="20" y2="356" stroke="#c9d1d9" stroke-width="1.5"/>';
 h += '<path d="M'+X(0)+' '+Y(wp)+' L'+X(tmax)+' '+Y(cp*tmax/1000+wp)+'" stroke="#58A6FF" stroke-width="2.5" fill="none"/>';
 h += '<line x1="56" x2="56" y1="356" y2="'+Y(wp)+'" stroke="#58A6FF" stroke-width="5"/>';
 h += '<text x="68" y="40" font-size="12" font-weight="700" fill="#58A6FF">W′ = '+CP_F(wp,1)+' kJ</text><text x="68" y="57" font-size="12" fill="#58A6FF">ordenada na origem (barra azul no eixo)</text>';
 const tm = tmax*(W<500?0.35:0.6), cx = X(tm), cy = Y(cp*tm/1000+wp) - 12;
 const ang = Math.atan2(Y(cp*tmax/1000+wp)-Y(wp), X(tmax)-X(0))*180/Math.PI;
 h += '<text x="'+cx+'" y="'+cy+'" font-size="12" font-weight="700" fill="#58A6FF" transform="rotate('+ang.toFixed(1)+' '+cx+' '+cy+')">declive = CP = '+CP_F(cp,cp%1?1:0)+' W</text>';
 const jun = {}; (CP.pontos_atividade||[]).forEach(p=>{ if(p.no_ajuste) jun[p.t]=1; });
 pts.forEach(function(p){
  const x = X(p.t), y = Y(p.w*p.t/1000), dir = p.t > tmax*0.75;
  h += '<circle cx="'+x+'" cy="'+y+'" r="6" fill="#c9d1d9" stroke="#0d1117" stroke-width="2"/>'
     + '<text x="'+(dir?x-10:x+10)+'" y="'+(y+(dir?26:18))+'" font-size="12" fill="#c9d1d9" text-anchor="'+(dir?'end':'start')+'">'
     + (p.t<90?p.t+' s':CP_F(p.t/60,p.t%60?1:0)+' min')+(jun[p.t]?' ◆':'')+'</text>';
 });
 h += '<text x="'+(W/2+28)+'" y="396" text-anchor="middle" font-size="11" fill="#8b949e">tempo (s)</text>'
    + '<text x="14" y="188" font-size="11" fill="#8b949e" transform="rotate(-90 14 188)" text-anchor="middle">trabalho (kJ)</text>';
 svg.innerHTML = h;
 svg.setAttribute('aria-label', 'Fig. 1. Trabalho contra tempo de '+pts.length+' pontos; declive '+CP_F(cp,1)+' W (CP), ordenada na origem '+CP_F(wp,1)+' kJ (W′).');
}
function cpFig5(){
 const svg = document.getElementById('cpFig5'); if(!svg) return;
 const ls = ((SEAS && SEAS.seasons) || []).filter(l=>l.cp_w);
 if(ls.length < 2){ svg.innerHTML = '<text x="20" y="40" font-size="14" fill="#8b949e">Precisa de pelo menos duas seasons com CP.</text>'; return; }
 const vs = ls.map(l=>l.cp_w), lo = Math.min.apply(null,vs), hi = Math.max.apply(null,vs), amp = Math.max(hi-lo, 10);
 const W = Math.max(320, Math.min(1200, Math.round(svg.getBoundingClientRect().width) || 480));
 svg.setAttribute('viewBox', '0 0 '+W+' 280');
 const X = i=>50 + i*((W-70)/(ls.length-1)), Y = w=>230 - (w-lo)/amp*180;
 let h = '<line x1="40" x2="'+(W-10)+'" y1="240" y2="240" stroke="#c9d1d9" stroke-width="1.5"/>';
 h += '<path d="'+ls.map((l,i)=>(i?'L':'M')+X(i)+' '+Y(l.cp_w)).join(' ')+'" stroke="#58A6FF" stroke-width="2.5" fill="none"/>';
 ls.forEach(function(l,i){
  h += '<circle cx="'+X(i)+'" cy="'+Y(l.cp_w)+'" r="5" fill="#58A6FF" stroke="#0d1117" stroke-width="2"/>'
     + '<text x="'+X(i)+'" y="'+(Y(l.cp_w)-12)+'" text-anchor="middle" font-size="12" fill="#c9d1d9">'+CP_F(l.cp_w,l.cp_w%1?1:0)+'</text>'
     + '<text x="'+X(i)+'" y="262" text-anchor="middle" font-size="11" fill="#8b949e">'+cpEsc(String(l.season).replace(/^([A-Za-z]{3})[A-Za-z]* [0-9]{2}([0-9]{2})$/,'$1 $2'))+'</text>';
 });
 svg.innerHTML = h;
 svg.setAttribute('aria-label', 'Fig. 5. CP de cada season: '+ls.map(l=>l.season+' '+CP_F(l.cp_w,1)+' W').join(', '));
}

function cpCarregar(){
 cpRunCS();
 const mod = document.getElementById('cpModalidade').value;
 const mp  = document.getElementById('cpMinPts').value;
 const est = document.getElementById('cpEstado');
 est.textContent = 'a calcular...';
 const per = document.getElementById('cpPeriodo').value.split(':');
 let q = '?min_pts=' + mp;
 if(per[0] === 'janela') q += '&janela=' + per[1];
 else if(per[0] === 'ano') q += '&ano=' + per[1];
 else if(per[1]) q += '&season=' + encodeURIComponent(per[1]);
 if(CP_DURS.length) q += '&classicas=' + CP_DURS.join(',');
 q += '&modo=' + document.getElementById('cpModo').value;
 if(!document.getElementById('cpUsarPmax').checked) q += '&usar_pmax=0';
 if(!document.getElementById('cpExclDup').checked) q += '&duplicados=manter';
 q += CP_AJUSTES;
 CP_OPCOES = Object.fromEntries(new URLSearchParams(q.slice(1)));
 fetch('/api/cp/modelos/' + mod + q).then(cpJson).then(function(d){
  CP = d;
  if(d.status !== 'ok' || !d.ok){
   // mesmo sem ajuste, mostrar as durações e os MMP: é com eles que o
   // utilizador corrige a situação, e uma página vazia não diz o que fazer
   est.textContent = d.motivo || d.mensagem || 'sem dados';
   document.getElementById('cpModelos').innerHTML =
     '<p style="color:#F0883E;font-size:12px;">' + (d.motivo||'Sem modelos.') + '</p>';
   cpDursEdit(); cpMMPEdit(); cpDraw();
   const sb=document.getElementById('cpSensib'); if(sb) sb.innerHTML='';
   ['cpAnaliseTexto','cpDetalhe','cpGlossario','cpLegenda'].forEach(function(id){
    const el = document.getElementById(id); if(el) el.innerHTML = '';
   });
   return;
  }
  est.textContent = d.n_mmp + ' MMP · ' + (d.ambito||'')
    + ' · ' + (d.n_registos||0) + ' curvas'
    + (d.melhor ? ' · menor SEE%: ' + d.melhor.nome : '')
    + (d.season_do_conjunto ? ' · conjunto de ' + d.season_do_conjunto : '')
    + (d.dispersao_datas_dias!=null ? ' · ' + d.dispersao_datas_dias + 'd de dispersão' : '')
    + (d.pmax_origem ? ' · Pmax ' + Math.round(d.pmax) + 'W ('
        + d.pmax_origem.campo + ', ' + d.pmax_origem.data + ')' : '')
    + (Object.keys(d.overrides_aplicados||{}).length ? ' · VALORES EDITADOS' : '');
  cpDursEdit(); cpSensib(); cpValidacao(); cpMMPEdit(); cpTabela(); cpHeroRender(); cpDraw();
  cpResidMenu(); cpVeloDraw(); cpResidDraw(); cpAnalise(); cpGloss(); cpDetalhe();
  cpConcordancia(); cpTetoRender(); cpPontosAtvRender();
 }).catch(e=>{ est.textContent = 'Não carregou o modelo (' + e.message + '). Carrega em Recalcular para tentar outra vez.'; });
}

function cpPeriodos(){
 const sel = document.getElementById('cpPeriodo');
 const mod = document.getElementById('cpModalidade').value;
 sel.innerHTML = '<option value="season:">season actual</option>';
 return fetch('/api/cp/periodos/' + mod).then(cpJson).then(function(d){
  if(d.status !== 'ok') return;
  (d.seasons||[]).forEach(function(p, i){
   if(p.actual) return;
   const o = document.createElement('option');
   o.value = p.valor;
   o.textContent = (i === 1 ? 'season anterior — ' : '') + p.rotulo
     + ' (' + p.n + ')';
   sel.appendChild(o);
  });
  (d.anos||[]).forEach(function(p){
   const o = document.createElement('option');
   o.value = p.valor;
   o.textContent = 'ano civil ' + p.rotulo + ' (' + p.n + ')';
   sel.appendChild(o);
  });
 }).catch(function(){});
}


function cpSensib(){
 const box = document.getElementById('cpSensib');
 if(!box) return;
 const sv = CP && CP.sensibilidade;
 if(!sv || !sv.suficiente){ box.innerHTML=''; return; }
 const bem = sv.amplitude_pct != null && sv.amplitude_pct < 8;
 const cor = bem ? '#3FB950' : '#F85149';
 let h = '<p style="font-size:12px;">CP entre <b>' + sv.cp_min + '</b> e <b>'
  + sv.cp_max + ' W</b> conforme as durações usadas — '
  + '<span style="color:' + cor + ';">' + sv.amplitude_w + ' W ('
  + sv.amplitude_pct + '%)</span>. Mediana ' + sv.cp_mediana + ' W.'
  + (sv.n_com_wprime_plausivel
     ? ' Só ' + sv.n_com_wprime_plausivel + ' de ' + sv.n_combinacoes
       + ' combinações dão W\u2032 fisiologicamente possível ('
       + sv.cp_min_plausivel + '–' + sv.cp_max_plausivel + ' W).'
     : ' Nenhuma combinação dá W\u2032 fisiologicamente possível.')
  + '</p>';
 h += '<p style="font-size:12px;color:' + cor + ';">' + sv.veredicto + '</p>';
 h += '<details><summary style="cursor:pointer;font-size:12px;color:#8b949e;">'
  + 'Ver as ' + sv.n_combinacoes + ' combinações</summary>'
  + '<table style="border-collapse:collapse;font-size:12px;margin-top:6px;">'
  + '<tr style="color:#8b949e;text-align:left;"><th style="padding-right:14px;">Durações</th>'
  + '<th style="padding-right:14px;">CP</th><th style="padding-right:14px;">W\u2032</th>'
  + '<th>SEE%</th></tr>';
 sv.combinacoes.forEach(function(c){
  const wpOk = c.wp_kj != null && c.wp_kj >= 5 && c.wp_kj <= 30;
  h += '<tr><td style="padding-right:14px;color:#8b949e;">'
   + c.duracoes.map(function(t){ return t>=60 ? (Math.round(t/60*10)/10)+'min' : t+'s'; }).join(' + ')
   + '</td><td style="padding-right:14px;">' + c.cp + ' W</td>'
   + '<td style="padding-right:14px;color:' + (wpOk?'#c9d1d9':'#F85149') + ';">'
   + (c.wp_kj!=null ? c.wp_kj + ' kJ' : '—') + '</td>'
   + '<td style="color:#8b949e;">' + (c.see_pct!=null ? c.see_pct + '%' : '—')
   + '</td></tr>';
 });
 h += '</table></details>';
 box.innerHTML = h;
}

function cpDursEdit(){
 // caixas para escolher que durações entram no ajuste principal
 const box = document.getElementById('cpDurs');
 if(!box || !CP) return;
 const disp = CP.duracoes_disponiveis || [];
 const usadas = CP_DURS.length ? CP_DURS : (CP.duracoes_classicas || []);
 box.innerHTML = disp.map(function(t){
  const on = usadas.indexOf(t) >= 0;
  const rot = t >= 60 ? (Math.round(t/60*10)/10) + ' min' : t + ' s';
  return '<label class="sel" style="margin-right:8px;">'
   + '<input type="checkbox" class="cpDur" value="' + t + '"'
   + (on ? ' checked' : '') + '> ' + rot + '</label>';
 }).join('') + '<button onclick="cpDursAplicar()">Aplicar</button>'
  + ' <button onclick="cpDursRepor()">Repor</button>';
}

function cpDursAplicar(){
 CP_DURS = Array.prototype.slice.call(document.querySelectorAll('.cpDur'))
   .filter(function(c){ return c.checked; })
   .map(function(c){ return parseInt(c.value); });
 if(CP_DURS.length < 2){ cpMsg(document.querySelector('#cpDurs button'), 'Marca pelo menos duas durações para o ajuste.', true); return; }
 cpCarregar();
}

function cpDursRepor(){ CP_DURS = []; cpCarregar(); }



// ── quadro editável dos MMP ──────────────────────────────────────────────
function cpMMPEdit(){
 const box = document.getElementById('cpMMP');
 if(!box) return;
 const todas = (CP && CP.todas_as_duracoes) || [];
 const usados = {};
 (CP.mmp_pts_full||[]).forEach(p=>{ usados[p.t] = true; });
 const ov = CP.overrides_aplicados || {};
 const pc = CP.pace_dos_mmp || {};
 if(!todas.length){ box.innerHTML=''; return; }
 let h = '<div style="color:#8b949e;font-size:12px;margin-bottom:6px;">'
  + 'Edita um valor para ver quanto o CP depende dele. Apagado = fora do ajuste.</div>'
  + '<div style="display:flex;flex-wrap:wrap;align-items:flex-end;">';
 todas.forEach(function(p){
  const dentro = !!usados[p.t];
  const editado = ov[String(p.t)] != null;
  const dt = (CP.datas_dos_mmp||{})[String(p.t)] || '';
  const sea = (CP.seasons_dos_mmp||{})[String(p.t)] || '';
  const cor = editado ? '#E3B341' : '#8b949e';
  h += '<div style="margin-right:14px;margin-bottom:6px;">'
   + '<div style="color:' + cor + ';font-size:12px;">'
   + (editado ? 'editado' : (dt || '—')) + (sea ? ' · ' + sea : '')
   + (dentro ? '' : ' · <span style="color:#F0883E;">fora do ajuste</span>') + '</div>'
   + '<input type="number" class="cpSec" value="' + p.t + '" style="width:76px" title="segundos" aria-label="Duração em segundos do ponto de ' + p.t + ' s">'
   + ' <input type="number" class="cpW" data-sec="' + p.t + '" value="'
   + Math.round(p.w) + '" style="width:70px" title="watts" aria-label="Potência em W do ponto de ' + p.t + ' s"> W'
   + (pc[String(p.t)] && pc[String(p.t)].texto
      ? '<div style="color:#79C0FF;font-size:12px;" title="'
        + (pc[String(p.t)].origem==='real' ? 'pace real da corrida nessa janela' : 'pace equivalente em plano (custo habitual × peso)') + '">'
        + pc[String(p.t)].texto + (pc[String(p.t)].origem==='real' ? ' real' : ' eq.')
        + '</div>' : '')
   + '</div>';
 });
 h += '</div><div style="margin-top:6px;">'
  + '<button onclick="cpAplicarMMP()">Aplicar</button> '
  + '<button onclick="cpReporMMP()">Repor automáticos</button>'
  + '</div>';
 // conjunto de cada season, para se ver o que se ganha e perde em cada modo
 const cj = CP.conjuntos_por_season || {};
 const seasons = Object.keys(cj);
 if(seasons.length > 1){
  const durs = Object.keys(cj[seasons[0]].valores)
    .map(Number).sort(function(a,b){return a-b;});
  h += '<details style="margin-top:8px;"><summary style="cursor:pointer;'
   + 'font-size:12px;color:#8b949e;">Conjunto completo de cada season</summary>'
   + '<table style="border-collapse:collapse;font-size:12px;margin-top:6px;">'
   + '<tr style="color:#8b949e;text-align:left;"><th style="padding-right:14px;">Season</th>'
   + durs.map(function(d){ return '<th style="padding-right:14px;">'
       + (Math.round(d/60*10)/10) + 'min</th>'; }).join('')
   + '<th>Completo</th></tr>';
  seasons.forEach(function(sea){
   const c = cj[sea];
   const usada = sea === CP.season_do_conjunto;
   h += '<tr style="' + (usada?'background:rgba(88,166,255,0.08);':'') + '">'
    + '<td style="padding:4px 14px 4px 0;color:' + (usada?'#58A6FF':'#c9d1d9') + ';">'
    + sea + (usada?' ←':'') + '</td>'
    + durs.map(function(d){
       const v = c.valores[String(d)];
       return '<td style="padding-right:14px;color:' + (v?'#c9d1d9':'#8b949e') + ';">'
         + (v ? Math.round(v)+'W' : '—') + '</td>'; }).join('')
    + '<td style="color:#8b949e;">' + c.n_duracoes + '/' + durs.length + '</td></tr>';
  });
  h += '</table></details>';
 }
 box.innerHTML = h;
}

function cpReporMMP(){
 CP_AJUSTES = '';
 cpCarregar();
}

function cpAplicarMMP(){
 const secs = Array.from(document.querySelectorAll('.cpSec')).map(i=>parseInt(i.value));
 const ws = Array.from(document.querySelectorAll('.cpW')).map(i=>parseFloat(i.value));
 const originais = {};
 (CP.todas_as_duracoes||[]).forEach(p=>{ originais[p.t] = p.w; });
 let q = '&duracoes=' + secs.filter(s=>s>0).join(',');
 secs.forEach(function(sec, i){
  if(!sec || !ws[i]) return;
  // só manda como override o que foi mesmo alterado
  if(originais[sec] == null || Math.abs(originais[sec] - ws[i]) > 0.5)
   q += '&mmp_' + sec + '=' + ws[i];
 });
 CP_AJUSTES = q;
 cpCarregar();
}

function cpValidacao(){
 const av = (CP && CP.validacao) || [];
 const ret = (CP && CP.duplicados_retidos) || [];
 const box = document.getElementById('cpValidacao');
 if(!av.length && !ret.length){ box.innerHTML=''; return; }
 const cores = {alto:'#F85149', medio:'#F0883E', baixo:'#8b949e', ok:'#3FB950'};
 const icones = {alto:'\u25CF', medio:'\u25CF', baixo:'\u25CB', ok:'\u2713'};
 const ordem = {alto:0, medio:1, baixo:2, ok:3};
 let k = 0;
 const nomes = {alto:'Problema', medio:'Atenção', baixo:'Nota', ok:'Bem'};
 const linha = (g,t)=>'<li class="aviso"><span class="n" style="color:'+cores[g]+'">'+(++k)+'</span><span><b style="color:'+cores[g]+'">'+icones[g]+' '+nomes[g]+'.</b> '+t+'</span></li>';
 let h = ret.map(r=>linha('medio', Math.round(r.t/60*10)/10 + ' e ' + Math.round(r.igual_a_t/60*10)/10
    + ' min com a mesma potência (' + Math.round(r.w) + ' W): contam como um ponto só.')).join('');
 av.slice().sort((a,b)=>ordem[a.gravidade]-ordem[b.gravidade]).forEach(a=>{ h += linha(a.gravidade in cores ? a.gravidade : 'baixo', a.texto); });
 box.innerHTML = '<ol class="notas">' + h + '</ol>';
}

function cpTabela(){
 const ms = (CP && CP.modelos) || {};
 const nomes = Object.keys(ms).sort(function(a,b){
  if(!!ms[a].classico !== !!ms[b].classico) return ms[a].classico ? -1 : 1;
  return ms[a].see_pct - ms[b].see_pct;
 });
 const temPace = !!(CP.pace_dos_mmp);
 const sel = document.getElementById('cpModeloEscolhido');
 sel.innerHTML = nomes.filter(n=>ms[n].wp_kj>=5 && ms[n].wp_kj<=30)
   .map(n=>'<option>'+n+'</option>').join('');
 let h = '<table style="width:100%;border-collapse:collapse;font-size:12px;">'
  +'<tr style="color:#8b949e;text-align:left;border-bottom:1px solid #21262d;">'
  +'<th style="padding:6px;">Modelo</th><th>CP</th>'+(temPace?'<th>Pace do CP</th>':'')+'<th>W\\u2032</th>'
  +'<th>SEE%</th><th>df</th><th>Pontos</th><th>Durações usadas</th></tr>';
 nomes.forEach(function(n,i){
  const m = ms[n];
  const df = m.n_pts - m.k_params;
  const inf = !m.classico;
  const wpOk = m.wp_kj==null || (m.wp_kj>=5 && m.wp_kj<=30);
  const cor = m.see_pct<2 ? '#3FB950' : m.see_pct<5 ? '#F0883E' : '#F85149';
  h += '<tr style="border-bottom:1px solid #161b22;'
    + (i===0&&!inf?'background:rgba(88,166,255,0.06);':'')
    + '">'
    + '<td style="padding:6px;color:' + (inf?'#8b949e':'#c9d1d9') + ';">' + n
    + (i===0&&!inf?' <span style="color:#58A6FF;font-size:11px;">escolhido</span>':'')
    + (inf?' <span style="color:#8b949e;font-size:11px;">informativo</span>':'') + '</td>'
    + '<td><b>' + m.cp + ' W</b></td>'
    + (temPace ? '<td style="color:#79C0FF;">' + (m.pace||'—') + '</td>' : '')
    + '<td style="color:' + (wpOk?'#c9d1d9':'#F85149') + ';">'
    + (m.wp_kj!=null ? m.wp_kj + ' kJ' : '—')
    + (wpOk?'':' <span style="font-size:11px;">implausível</span>') + '</td>'
    + '<td style="color:' + cor + ';">' + m.see_pct + '%</td>'
    + '<td style="color:' + (df<=1?'#F0883E':'#8b949e') + ';">' + df + '</td>'
    + '<td style="color:#8b949e;">' + m.n_pts + '</td>'
    + '<td style="color:#8b949e;">'
    + (m.pontos_usados||[]).map(p=>Math.round(p.t/60*10)/10+'min').join(', ')
    + '</td></tr>';
 });
 h += '</table>';
 const rp = CP.relacao_pace_watts;
 if(rp) h += '<p style="color:#79C0FF;font-size:12px;margin-top:6px;">'
   + (rp.suficiente && rp.metodo==='custo'
      ? 'Pace do CP de cada modelo: o equivalente em plano, com o teu custo habitual ('
        + String(rp.custo_habitual).replace('.',',') + ' W/kg ÷ m/s, ' + rp.n + ' corridas) e '
        + String(rp.peso).replace('.',',') + ' kg. O pace de cada ponto é o real da sessão '
        + 'nessa janela, quando já foi calculado.'
      : rp.suficiente
      ? 'Pace convertido a partir dos teus próprios pares potência–velocidade '
        + '(r²=' + rp.r2 + ', n=' + rp.n + ' sessões, ' + rp.watts_min + '–'
        + rp.watts_max + ' W). Depende da tua economia de corrida, não de '
        + 'fórmula genérica — e por isso só é fiável dentro desse intervalo '
        + 'de potências.'
      : 'Sem pace: ' + (rp.nota || rp.erro || 'dados insuficientes'))
   + '</p>';
 if((CP.modelos_no_limite||[]).length) h += '<p style="color:#8b949e;font-size:12px;margin-top:6px;">Sem solução (CP preso ao limite do ajuste): '
   + CP.modelos_no_limite.join(', ') + '.</p>';
 h += '<p style="color:#8b949e;font-size:12px;margin-top:6px;">Só o M1, o M2 e o M3 disputam o escolhido; os outros são informativos. '
  + (CP.nota_see||'') + '</p>';
 document.getElementById('cpModelos').innerHTML = h;
}

const CP_CORES = ['#58A6FF','#3FB950','#F0883E','#F85149','#A371F7',
                  '#E3B341','#79C0FF','#D2A8FF'];

let CP_ZOOM = true;   // true: 1 a 20 min (ajuste e testes); false: 1 s a 60 min
function cpZoom(){
 CP_ZOOM = !CP_ZOOM;
 const b = document.getElementById('cpZoomBt');
 b.textContent = CP_ZOOM ? 'Ver de 1 s a 60 min' : 'Ver só 1 a 20 min';
 b.setAttribute('aria-pressed', String(!CP_ZOOM));
 document.getElementById('cpFig2Cap').innerHTML = CP_ZOOM
  ? '<b>Fig. 2</b> Curva de potência de 1 a 20 min. Linha azul: o modelo escolhido; faixa: entre os modelos M1, M2 e M3. Pontos: os melhores actuais, com a idade em dias; ◆ juntados das atividades. Traços laranja e amarelo: os testes sugeridos e a potência-alvo. Abaixo de 2 min o modelo não dá alvo. Toca ou passa o rato num ponto para ver a data e o erro.'
  : '<b>Fig. 2</b> Curva de potência de 1 s a 60 min, com os domínios moderado, pesado e severo, a janela de 2–20 min e as curvas de todos os modelos. Cheios: pontos no ajuste; ◆ pontos juntados das atividades.';
 cpDraw();
}
function cpDraw(){
 if(CP_ZOOM) return cpDrawTeste();
 const o = ctx('chCP', 320); if(!o) return;
 const g=o.g, W=o.W, H=o.H;
 if(!CP || !CP.ok){ noData(g,W,H,'Sem modelos para desenhar'); return; }
 const pts = CP.mmp_pts_full && CP.mmp_pts_full.length ? CP.mmp_pts_full : CP.mmp_pts;
 const curvas = CP.curvas || {};
 const nomes = Object.keys(CP.modelos||{}).sort((a,b)=>
   CP.modelos[a].see_pct - CP.modelos[b].see_pct);

 let tmin=1e9, tmax=0, pmin=1e9, pmax=0;
 pts.forEach(function(p){ tmin=Math.min(tmin,p.t); tmax=Math.max(tmax,p.t);
   pmin=Math.min(pmin,p.w); pmax=Math.max(pmax,p.w); });
 if(CP.mmp60_val){ tmax=Math.max(tmax,3600); pmin=Math.min(pmin,CP.mmp60_val); }
 const CURVA = CP.curva_mmp || [];
 if(CURVA.length){
  // a curva das 9 duracoes guardadas (1 s a 60 min); o eixo vertical acompanha os
  // esforcos de 30 s para cima e o sprint fica cortado no topo
  tmin=1; tmax=Math.max(tmax, CURVA[CURVA.length-1].t)*1.1;
  CURVA.forEach(function(p){ if(p.t>=30) pmax=Math.max(pmax,p.w); pmin=Math.min(pmin,p.w); });
 } else { tmin=Math.max(30,tmin*0.7); tmax=tmax*1.4; }
 pmin=pmin*0.80; pmax=pmax*1.06;

 const PL=56, PR=RUNEQ?154:104, PT=14, PB=42, w=W-PL-PR, h=H-PT-PB;
 const XR=PL+w+(RUNEQ?50:0);   // rotulos a direita, depois do eixo do pace
 const lt=Math.log(tmin), lT=Math.log(tmax);
 const X = t => PL + (Math.log(t)-lt)/((lT-lt)||1)*w;
 const Y = p => PT + h - (p-pmin)/((pmax-pmin)||1)*h;
 CP_ESCALA = {X:X, Y:Y, PL:PL, PT:PT, w:w, h:h,
              tmin:tmin, tmax:tmax, pmin:pmin, pmax:pmax, lt:lt, lT:lT};

 g.strokeStyle='#21262d'; g.fillStyle='#8b949e'; g.font='11px sans-serif';
 for(let i=0;i<=4;i++){
  const pv=pmin+(pmax-pmin)*i/4, y=Y(pv);
  g.beginPath(); g.moveTo(PL,y); g.lineTo(PL+w,y); g.stroke();
  g.textAlign='right'; g.fillText(Math.round(pv)+'W', PL-6, y+4);
  if(paceEq(pv)){ g.fillStyle='#E3B341'; g.textAlign='left';
   g.fillText(paceEq(pv), PL+w+6, y+4); g.fillStyle='#8b949e'; }
 }
 if(RUNEQ){ g.textAlign='left'; g.fillStyle='#E3B341'; g.font='11px sans-serif';
  g.fillText('pace eq. /km', PL+w+6, PT+h+18); g.fillStyle='#8b949e'; g.font='11px sans-serif'; }
 [1,10,60,180,300,720,1200,3600,7200].forEach(function(t){
  if(t<tmin||t>tmax) return;
  const x=X(t);
  g.strokeStyle='#161b22'; g.beginPath(); g.moveTo(x,PT); g.lineTo(x,PT+h); g.stroke();
  g.fillStyle='#8b949e'; g.textAlign='center';
  g.fillText(t<60 ? t+'s' : t<3600 ? (t/60)+'min' : (t/3600)+'h', x, PT+h+18);
 });
 const escolhido0 = document.getElementById('cpModeloEscolhido').value || (CP.melhor||{}).nome;
 const cp0 = ((CP.modelos||{})[escolhido0]||{}).cp;
 const bp1 = CONC && CONC.moxy && CONC.moxy.bp1_w;
 g.save(); g.beginPath(); g.rect(PL,PT,w,h); g.clip();
 // dominios: moderado abaixo do BP1 do Moxy, pesado ate' ao CP, severo acima
 const faixa = function(a,b,cor,rot){
  const ya=Y(Math.max(a,pmin)), yb=Y(Math.min(b,pmax)); if(ya<=yb) return;
  g.fillStyle=cor; g.globalAlpha=0.07; g.fillRect(PL,yb,w,ya-yb); g.globalAlpha=1;
  g.font='11px sans-serif'; g.textAlign='right'; g.fillText(rot, PL+w-4, yb+12); g.globalAlpha=1;
 };
 if(cp0){
  faixa(cp0, pmax, '#F85149', 'severo');
  if(bp1 && bp1<cp0){ faixa(bp1, cp0, '#E3B341', 'pesado'); faixa(pmin, bp1, '#3FB950', 'moderado'); }
  else faixa(pmin, cp0, '#E3B341', 'abaixo do CP');
 }
 // janela onde o modelo de 2 parametros vale
 const jn = CP.janela_cp || [120,1200];
 if(jn[0]>=tmin){
  g.fillStyle='#58A6FF'; g.globalAlpha=0.05; g.fillRect(X(jn[0]),PT,X(jn[1])-X(jn[0]),h);
  g.globalAlpha=1; g.font='11px sans-serif'; g.textAlign='center';
  g.fillText('janela 2–20 min', (X(jn[0])+X(jn[1]))/2, PT+12); g.globalAlpha=1;
 }
 // curva completa da season
 if(CURVA.length){
  g.strokeStyle='#c9d1d9'; g.globalAlpha=0.55; g.lineWidth=1.5; g.beginPath();
  CURVA.forEach(function(p,i){ const x=X(p.t), y=Y(p.w); if(i) g.lineTo(x,y); else g.moveTo(x,y); });
  g.stroke(); g.globalAlpha=1; g.lineWidth=1;
 }
 g.font='11px sans-serif';

 // curvas dos modelos
 nomes.forEach(function(n,i){
  const c = curvas[n]; if(!c || !c.length) return;
  g.strokeStyle=CP_CORES[i%CP_CORES.length];
  g.lineWidth = i===0 ? 2.5 : 1;
  g.globalAlpha = i===0 ? 1 : 0.45;
  g.beginPath();
  let primeiro=true;
  c.forEach(function(p){
   if(p.t<tmin||p.t>tmax) return;
   const x=X(p.t), y=Y(p.p);
   if(primeiro){ g.moveTo(x,y); primeiro=false; } else g.lineTo(x,y);
  });
  g.stroke(); g.globalAlpha=1; g.lineWidth=1;
 });

 g.restore();
 // linha horizontal do CP do modelo escolhido
 const escolhido = document.getElementById('cpModeloEscolhido').value
   || (CP.melhor||{}).nome;
 const m = (CP.modelos||{})[escolhido];
 if(m && m.cp){
  const y=Y(m.cp);
  g.strokeStyle='#58A6FF'; g.setLineDash([6,4]); g.lineWidth=1.5;
  g.beginPath(); g.moveTo(PL,y); g.lineTo(PL+w,y); g.stroke();
  g.setLineDash([]); g.lineWidth=1;
  g.fillStyle='#58A6FF'; g.textAlign='left';
  g.fillText('CP ' + Math.round(m.cp) + 'W', XR+6, y+4);
 }
 // MMP60 como validação
 if(CP.mmp60_val){
  const y=Y(CP.mmp60_val);
  g.strokeStyle='#8b949e'; g.setLineDash([2,4]);
  g.beginPath(); g.moveTo(PL,y); g.lineTo(PL+w,y); g.stroke(); g.setLineDash([]);
  g.fillStyle='#8b949e'; g.textAlign='left';
  g.fillText('MMP60 ' + Math.round(CP.mmp60_val) + 'W', XR+6, y+4);
 }

 // pontos MMP reais
 CP_PONTOS = [];
 pts.forEach(function(p){
  const x=X(p.t), y=Y(p.w);
  const usado = m && (m.pontos_usados||[]).some(u=>Math.abs(u.t-p.t)<1);
  g.fillStyle = usado ? '#c9d1d9' : '#6e7681';
  g.beginPath(); g.arc(x,y,usado?5:4,0,Math.PI*2); g.fill();
  g.strokeStyle='#0d1117'; g.stroke();
  CP_PONTOS.push({x:x, y:y, t:p.t, w:p.w, usado:usado});
 });
 // pontos juntados das actividades (losangos)
 CP_PONTOS_ATV = [];
 (CP.pontos_atividade||[]).forEach(function(p){
  if(p.t<tmin||p.t>tmax) return;
  const x=X(p.t), y=Y(p.w), r=7;
  g.fillStyle = p.excluido ? '#6e7681' : p.no_ajuste ? '#3FB950' : '#E3B341';
  g.beginPath(); g.moveTo(x,y-r); g.lineTo(x+r,y); g.lineTo(x,y+r); g.lineTo(x-r,y); g.closePath();
  g.fill(); g.strokeStyle='#0d1117'; g.lineWidth=2; g.stroke(); g.lineWidth=1;
  CP_PONTOS_ATV.push({x:x, y:y, p:p});
 });

 cpRotular('chCP', 'Curva de potência. '+(m&&m.cp?'CP '+Math.round(m.cp)+' W pelo modelo '+escolhido+'. ':'')
  +pts.length+' pontos MMP, de '+Math.round(pts[0].t)+' s a '+Math.round(pts[pts.length-1].t)+' s'
  +((CP.pontos_atividade||[]).length?'; '+CP.pontos_atividade.length+' pontos juntados das atividades':'')
  +'. Os valores estão nas tabelas «MMP usados» e «Pontos juntados».');
 // legenda
 g.textAlign='left'; g.font='11px sans-serif';
 nomes.slice(0,6).forEach(function(n,i){
  g.fillStyle=CP_CORES[i%CP_CORES.length];
  g.fillText(n, XR+6, PT+14+i*13);
 });
 g.font='11px sans-serif';
 cpLigarTip();
 if(RUNCS) cpRunRender();
}

// Fig. 2, vista de 1 a 20 min: modelo escolhido, faixa entre os classicos,
// melhores actuais com a idade e os testes sugeridos (como no artifact)
function cpDrawTeste(){
 const o = ctx('chCP', 320); if(!o) return;
 const g=o.g, W=o.W, H=o.H;
 if(!CP || !CP.ok){ noData(g,W,H,'Sem modelos para desenhar'); return; }
 const escolhido = document.getElementById('cpModeloEscolhido').value || (CP.melhor||{}).nome;
 const m = (CP.modelos||{})[escolhido] || CP.melhor || {};
 const cls = Object.keys(CP.modelos||{}).filter(n=>CP.modelos[n].classico && CP.modelos[n].cp && CP.modelos[n].wp);
 const pt = CP.proximo_teste || {};
 const linhas = pt.linhas || [];
 const pts = (CP.mmp_pts_full && CP.mmp_pts_full.length ? CP.mmp_pts_full : CP.mmp_pts || []).filter(p=>p.t>=60 && p.t<=1260);
 const tmin=55, tmax=1300;
 const prevs = t => cls.map(n=>CP.modelos[n].cp + CP.modelos[n].wp/t);
 let pmin=m.cp||1e9, pmax=0;
 pts.forEach(p=>{ pmin=Math.min(pmin,p.w); pmax=Math.max(pmax,p.w); });
 prevs(120).concat(prevs(1200)).forEach(v=>{ pmin=Math.min(pmin,v); pmax=Math.max(pmax,v); });
 (pt.sugestoes||[]).forEach(s=>{ if(s.alvo_w) pmax=Math.max(pmax,s.alvo_w[1]); });
 const pad=(pmax-pmin)*0.12; pmin-=pad; pmax+=pad*1.6;
 const estreito = W < 560;   // telemovel: sem legenda a direita, rotulos curtos
 const PL=44, PR=estreito?14:(RUNEQ?154:104), PT=estreito?30:14, PB=42, w=W-PL-PR, h=H-PT-PB;
 const XR=PL+w+(RUNEQ&&!estreito?50:0);
 const lt=Math.log(tmin), lT=Math.log(tmax);
 const X = t => PL + (Math.log(t)-lt)/(lT-lt)*w;
 const Y = p => PT + h - (p-pmin)/((pmax-pmin)||1)*h;
 CP_ESCALA = {X:X, Y:Y, PL:PL, PT:PT, w:w, h:h, tmin:tmin, tmax:tmax, pmin:pmin, pmax:pmax, lt:lt, lT:lT};
 g.font='11px sans-serif';
 // grelha
 const passo = (pmax-pmin)>240?100:(pmax-pmin)>120?50:25;
 for(let v=Math.ceil(pmin/passo)*passo; v<=pmax; v+=passo){
  const y=Y(v); g.strokeStyle='#21262d'; g.beginPath(); g.moveTo(PL,y); g.lineTo(PL+w,y); g.stroke();
  g.fillStyle='#8b949e'; g.textAlign='right'; g.fillText(v+'', PL-6, y+4);
  if(!estreito && paceEq(v)){ g.fillStyle='#E3B341'; g.textAlign='left'; g.fillText(paceEq(v), PL+w+6, y+4); }
 }
 g.strokeStyle='#8b949e'; g.beginPath(); g.moveTo(PL,PT+h); g.lineTo(PL+w,PT+h); g.stroke();
 (estreito ? [[60,'1'],[120,'2'],[180,'3'],[300,'5'],[720,'12'],[1200,'20 min']] : [[60,'1 min'],[120,'2 min'],[180,'3 min'],[300,'5 min'],[720,'12 min'],[1200,'20 min']]).forEach(function(a){
  g.fillStyle='#8b949e'; g.textAlign='center'; g.fillText(a[1], X(a[0]), PT+h+18); });
 g.fillText('duração (escala logarítmica) · potência em W', PL+w/2, PT+h+34);
 // abaixo de 2 min o modelo de 2 parametros nao preve
 g.fillStyle='rgba(139,148,158,0.07)'; g.fillRect(PL, PT, X(120)-PL, h);
 if(!estreito){ g.fillStyle='#8b949e'; g.textAlign='center'; g.fillText('< 2 min: sem alvo', (PL+X(120))/2, PT+12); }
 // faixa entre os modelos classicos e linha do escolhido
 const ts=[]; for(let t=120; t<=1260; t*=1.08) ts.push(t); ts.push(1260);
 if(cls.length>1){
  g.fillStyle='rgba(88,166,255,0.14)'; g.beginPath();
  ts.forEach((t,i)=>{ const v=Math.max.apply(null,prevs(t)); i?g.lineTo(X(t),Y(v)):g.moveTo(X(t),Y(v)); });
  ts.slice().reverse().forEach(t=>g.lineTo(X(t),Y(Math.min.apply(null,prevs(t)))));
  g.closePath(); g.fill();
 }
 if(m.cp && m.wp){
  g.strokeStyle='#58A6FF'; g.lineWidth=2; g.beginPath();
  ts.forEach((t,i)=>{ const y=Y(m.cp+m.wp/t); i?g.lineTo(X(t),y):g.moveTo(X(t),y); }); g.stroke(); g.lineWidth=1;
  const y=Y(m.cp); g.setLineDash([4,4]); g.globalAlpha=0.7; g.beginPath(); g.moveTo(PL,y); g.lineTo(PL+w,y); g.stroke();
  g.setLineDash([]); g.globalAlpha=1; g.fillStyle='#58A6FF'; g.textAlign='left';
  g.fillText('CP '+Math.round(m.cp)+' W', X(120)+6, y-6);
 }
 // testes sugeridos: traco entre o minimo e o maximo do alvo
 (pt.sugestoes||[]).forEach(function(s,i){
  if(!s.alvo_w) return;
  const x=X(s.t), cor=CP_ORD_COR[Math.min(i,2)];
  g.strokeStyle=cor; g.lineWidth=4; g.beginPath(); g.moveTo(x,Y(s.alvo_w[1])); g.lineTo(x,Y(s.alvo_w[0])); g.stroke(); g.lineWidth=1;
  g.fillStyle=cor; g.font='600 11px sans-serif'; const txt='testar '+cpDurTxt(s.t)+' · '+s.alvo_w[0]+'–'+s.alvo_w[1]+' W';
  if(estreito){ g.textAlign='left'; g.fillText(txt, PL+4, 12+i*14); }
  else { const dir = x > PL+w*0.6; g.textAlign = dir ? 'right' : 'left';
   g.fillText(txt, dir ? x : x+8, Y(s.alvo_w[1]) - (dir ? 44 : 6)); }
  g.font='11px sans-serif';
 });
 // melhores actuais com a idade
 const idade = function(t){ const l=linhas.find(x=>Math.abs(x.t-t)<=0.05*t); return l&&l.idade_dias!=null ? ' · '+l.idade_dias+' d' : ''; };
 CP_PONTOS = [];
 pts.forEach(function(p){
  const x=X(p.t), y=Y(p.w);
  const usado = (m.pontos_usados||[]).some(u=>Math.abs(u.t-p.t)<1);
  g.fillStyle = usado ? '#c9d1d9' : '#6e7681';
  g.beginPath(); g.arc(x,y,5,0,Math.PI*2); g.fill(); g.strokeStyle='#0d1117'; g.lineWidth=2; g.stroke(); g.lineWidth=1;
  const acima = m.cp && p.t>=120 && p.w > m.cp+m.wp/p.t;
  g.fillStyle='#c9d1d9'; g.textAlign = p.t>900 ? 'right' : 'left';
  g.fillText(Math.round(p.w)+(estreito?'':idade(p.t)), p.t>900 ? x-9 : x+9, acima ? y-8 : y+16);
  CP_PONTOS.push({x:x, y:y, t:p.t, w:p.w, usado:usado});
 });
 CP_PONTOS_ATV = [];
 (CP.pontos_atividade||[]).forEach(function(p){
  if(p.t<tmin||p.t>tmax) return;
  const x=X(p.t), y=Y(p.w), r=7;
  g.fillStyle = p.excluido ? '#6e7681' : p.no_ajuste ? '#3FB950' : '#E3B341';
  g.beginPath(); g.moveTo(x,y-r); g.lineTo(x+r,y); g.lineTo(x,y+r); g.lineTo(x-r,y); g.closePath();
  g.fill(); g.strokeStyle='#0d1117'; g.lineWidth=2; g.stroke(); g.lineWidth=1;
  CP_PONTOS_ATV.push({x:x, y:y, p:p});
 });
 // legenda
 if(!estreito){ g.textAlign='left'; g.fillStyle='#58A6FF'; g.fillText(escolhido||'', XR+6, PT+14); }
 if(!estreito && cls.length>1){ g.fillStyle='#8b949e'; g.fillText('faixa: '+cls.map(n=>n.split(' ')[0]).join(', '), XR+6, PT+28); }
 cpRotular('chCP', 'Curva de potência de 1 a 20 min. '+(m.cp?'CP '+Math.round(m.cp)+' W pelo modelo '+escolhido+'. ':'')
  +((pt.sugestoes||[]).length ? 'Testes sugeridos: '+pt.sugestoes.map(s=>cpDurTxt(s.t)+(s.alvo_w?' a '+s.alvo_w[0]+'–'+s.alvo_w[1]+' W':'')).join('; ')+'. ' : '')
  +'Os valores estão na tabela «Porque estas durações».');
 cpLigarTip();
 if(RUNCS) cpRunRender();
}

function cpLigarTip(){
 const cv=document.getElementById('chCP');
 const tip=document.getElementById('cpTip');
 if(!cv||!tip||cv._tipCP) return;
 cv._tipCP=true;
 // pointer em vez de mouse: um toque no telemovel tambem mostra o tooltip
 const mostrar = function(ev){
  if(!CP_ESCALA || !CP){ tip.style.display='none'; return; }
  const r=cv.getBoundingClientRect();
  const esc=(cv.width/r.width)/(window.devicePixelRatio||1);
  const mx=(ev.clientX-r.left)*esc, my=(ev.clientY-r.top)*esc;
  const e=CP_ESCALA;

  let pa=null, da=14;
  (CP_PONTOS_ATV||[]).forEach(function(q){ const d=Math.hypot(q.x-mx,q.y-my); if(d<da){ da=d; pa=q; } });
  if(pa){
   const p=pa.p;
   let h='<b>◆ '+cpMmss(p.t)+' · '+Math.round(p.w)+' W</b><br><span style="color:#8b949e;">juntado da sessão de '+p.data+' · '+(p.season||'—')+'</span>'
    +'<br><span style="color:'+(p.excluido?'#8b949e':p.no_ajuste?'#3FB950':'#E3B341')+';">'
    +(p.excluido?'sessão marcada «Não conta»':p.no_ajuste?'no ajuste':p.uso==='ajuste'?'no ajuste, mas de outra season':'só validação')+'</span>';
   tip.innerHTML=h; tip.style.display='block';
   tip.style.left=Math.min(ev.clientX-r.left+14, r.width-230)+'px';
   tip.style.top=Math.max(4, ev.clientY-r.top-46)+'px';
   return;
  }
  let perto=null, dmin=14;
  CP_PONTOS.forEach(function(p){
   const d=Math.hypot(p.x-mx,p.y-my);
   if(d<dmin){ dmin=d; perto=p; }
  });
  if(perto){
   const k=String(perto.t);
   const rs=(CP.residuos||[]).find(x=>x.t===perto.t) || {};
   const pcp=(CP.pace_dos_mmp||{})[k];
   let h='<b>'+(Math.round(perto.t/60*10)/10)+' min · '+Math.round(perto.w)+' W'
    +(pcp&&pcp.texto&&pcp.origem==='real'?' · '+pcp.texto+' real'+(pcp.grade_pct?' ('+String(pcp.grade_pct).replace('.',',')+'%)':''):'')+'</b>'
    +(paceEq(perto.w)?'<br><span style="color:#E3B341;">pace equivalente '+paceEq(perto.w)+'/km</span>':'')
    +'<br><span style="color:#8b949e;">'+((CP.datas_dos_mmp||{})[k]||'—')
    +' · '+((CP.seasons_dos_mmp||{})[k]||'—')+'</span>'
    +'<br><span style="color:'+(perto.usado?'#3FB950':'#8b949e')+';">'
    +(perto.usado?'usado no ajuste':'fora do ajuste')+'</span>';
   if(rs.previsto!=null) h+='<br><span style="color:#8b949e;">previsto '
    +rs.previsto+' W · erro '+(rs.erro_w>0?'+':'')+rs.erro_w+' W ('+rs.erro_pct+'%)</span>';
   tip.innerHTML=h; tip.style.display='block';
   tip.style.left=Math.min(ev.clientX-r.left+14, r.width-230)+'px';
   tip.style.top=Math.max(4, ev.clientY-r.top-46)+'px';
   return;
  }

  if(mx<e.PL||mx>e.PL+e.w||my<e.PT||my>e.PT+e.h){ tip.style.display='none'; return; }
  const t = Math.exp(e.lt + (mx-e.PL)/e.w*(e.lT-e.lt));
  const nomes = Object.keys(CP.modelos||{}).sort(function(a,b){
    return CP.modelos[a].see_pct - CP.modelos[b].see_pct; }).slice(0,4);
  const mm = Math.floor(t/60), ss = Math.round(t%60);
  let h='<b>'+(mm?mm+' min ':'')+ss+' s</b>';
  // melhor real da season na duracao guardada mais proxima (escala log)
  let cr=null;
  (CP.curva_mmp||[]).forEach(function(p){
   if(!cr || Math.abs(Math.log(p.t/t)) < Math.abs(Math.log(cr.t/t))) cr=p; });
  if(cr && Math.abs(Math.log(cr.t/t)) < 0.25){
   const dur = cr.t<60 ? cr.t+' s' : (Math.round(cr.t/60*10)/10)+' min';
   h+='<br><span style="color:#c9d1d9;">melhor real '+dur+': <b>'+cr.w+' W</b></span>'
    +' <span style="color:#8b949e;">'+(cr.data||'')+'</span>';
  }
  nomes.forEach(function(n,i){
   // valor da curva desenhada (cada modelo com a sua formula); fora do
   // intervalo dela (2 parametros abaixo de 2 min) nao se mostra
   const cu=(CP.curvas||{})[n]||[];
   if(!cu.length || t<cu[0].t || t>cu[cu.length-1].t) return;
   let k=0; while(k<cu.length-1 && cu[k+1].t<t) k++;
   const a=cu[k], z=cu[Math.min(k+1,cu.length-1)];
   const f=(z.t>a.t)?Math.log(t/a.t)/Math.log(z.t/a.t):0;
   const pw=a.p+(z.p-a.p)*f;
   h+='<br><span style="color:'+CP_CORES[i%CP_CORES.length]+';">'+n+'</span> <b>'
    +Math.round(pw)+' W</b>'
    +(paceEq(pw)?' <span style="color:#E3B341;">'+paceEq(pw)+'/km</span>':'');
  });
  const temPace = !!(CP.pace_dos_mmp);
 const sel = document.getElementById('cpModeloEscolhido');
  const mo = (CP.modelos||{})[sel ? sel.value : ''] || CP.melhor;
  if(mo && mo.cp && mo.wp && t>=120){
   h+='<br><span style="color:#8b949e;">'+Math.round(mo.wp/t)
    +' W acima do CP — esgota o W\u2032 exactamente neste tempo</span>';
  }
  tip.innerHTML=h; tip.style.display='block';
  tip.style.left=Math.min(ev.clientX-r.left+14, r.width-230)+'px';
  tip.style.top=Math.max(4, ev.clientY-r.top-30)+'px';
 };
 cv.addEventListener('pointermove', mostrar);
 cv.addEventListener('pointerdown', mostrar);
 cv.addEventListener('pointerleave', function(ev){ if(ev.pointerType==='mouse') tip.style.display='none'; });
}

// ── W' ponto a ponto ─────────────────────────────────────────────────────
function cpVeloDraw(){
 const o = ctx('chVelo', 240); if(!o) return;
 cpRotular('chVelo', 'W′ calculado em cada ponto MMP: deveria ser constante. '+(((CP||{}).veloclinic||{}).pontos||[])
  .map(p=>Math.round(p.p)+' W → '+(p.wp/1000).toFixed(1)+' kJ').join(', '));
 const g=o.g, W=o.W, H=o.H;
 const v = CP && CP.veloclinic;
 if(!v || !v.pontos || v.pontos.length<2){ noData(g,W,H,'Sem diagnóstico'); return; }
 const jn = CP.janela_cp || [120,1200];
 const pts = v.pontos.map(function(p){
  const mp = (CP.mmp_pts_full||[]).find(x=>Math.abs(x.w-p.p)<0.5) || {};
  return {p:p.p, wp:p.wp, t:mp.t, dentro: mp.t>=jn[0] && mp.t<=jn[1]};
 });
 const ps=pts.map(x=>x.p), ws=pts.map(x=>x.wp);
 const xa=Math.min.apply(null,ps)*0.95, xb=Math.max.apply(null,ps)*1.05;
 const ya=Math.min.apply(null,ws)*0.85, yb=Math.max.apply(null,ws)*1.12;
 const PL=58,PR=16,PT=14,PB=34,w=W-PL-PR,h=H-PT-PB;
 const X=v2=>PL+(v2-xa)/((xb-xa)||1)*w, Y=v2=>PT+h-(v2-ya)/((yb-ya)||1)*h;

 g.strokeStyle='#21262d'; g.fillStyle='#8b949e'; g.font='11px sans-serif';
 for(let i=0;i<=4;i++){
  const vv=ya+(yb-ya)*i/4, y=Y(vv);
  g.beginPath(); g.moveTo(PL,y); g.lineTo(PL+w,y); g.stroke();
  g.textAlign='right'; g.fillText((vv/1000).toFixed(1)+'kJ', PL-6, y+4);
 }
 // média e banda de ±10%
 const dentro = pts.filter(x=>x.dentro);
 const base = dentro.length>=2 ? dentro : pts;
 const media = base.reduce((a,b)=>a+b.wp,0)/base.length;
 g.fillStyle='rgba(88,166,255,0.12)';
 g.fillRect(PL, Y(media*1.1), w, Math.abs(Y(media*0.9)-Y(media*1.1)));
 g.strokeStyle='#58A6FF'; g.setLineDash([5,4]);
 g.beginPath(); g.moveTo(PL,Y(media)); g.lineTo(PL+w,Y(media)); g.stroke();
 g.setLineDash([]);
 g.fillStyle='#58A6FF'; g.textAlign='left'; g.font='11px sans-serif';
 g.fillText('média ' + (media/1000).toFixed(2) + ' kJ ±10%', PL+4, Y(media)-5);

 g.font='11px sans-serif';
 pts.forEach(function(x){
  const px=X(x.p), py=Y(x.wp);
  g.fillStyle = x.dentro ? '#3FB950' : '#F0883E';
  g.beginPath(); g.arc(px,py,5,0,Math.PI*2); g.fill();
  g.strokeStyle='#0d1117'; g.stroke();
  g.fillStyle='#8b949e'; g.textAlign='center';
  g.fillText((x.t? Math.round(x.t/60*10)/10+'min' : Math.round(x.p)+'W'), px, py-10);
 });
 g.textAlign='center'; g.fillStyle='#8b949e';
 g.fillText('Potência (W)', PL+w/2, PT+h+22);
 g.textAlign='left'; g.font='11px sans-serif';
 g.fillStyle='#3FB950'; g.fillText('\u25CF dentro da janela', PL+4, PT+12);
 g.fillStyle='#F0883E'; g.fillText('\u25CF fora', PL+124, PT+12);
}

// ── concordância: CP × Moxy × perfil metabólico ─────────────────────────
let CONC = null; const CONC_CACHE = {};
// Pontos juntados a partir da pagina de cada actividade: esforcos maximos
// de 1 a 60 min. 'validacao' so' mostra o erro de cada modelo; 'ajuste'
// junta-o aos pontos do ajuste da season dele.
let CP_PONTOS_ATV = [];
function cpMmss(t){ return Math.floor(t/60)+':'+String(Math.round(t%60)).padStart(2,'0'); }
function cpModeloEm(n, t){
 const cu=(CP.curvas||{})[n]||[];
 if(!cu.length || t<cu[0].t || t>cu[cu.length-1].t) return null;
 let k=0; while(k<cu.length-1 && cu[k+1].t<t) k++;
 const a=cu[k], z=cu[Math.min(k+1,cu.length-1)];
 const f=(z.t>a.t)?Math.log(t/a.t)/Math.log(z.t/a.t):0;
 return a.p+(z.p-a.p)*f;
}
function cpPontosAtvRender(){
 const box=document.getElementById('cpPontosAtv'); if(!box) return;
 const ps=(CP||{}).pontos_atividade||[];
 if(!ps.length){ box.innerHTML=''; return; }
 const nomes=Object.keys(CP.modelos||{}).sort((a,b)=>CP.modelos[a].see_pct-CP.modelos[b].see_pct).slice(0,4);
 const nf=x=>String(x).replace('.',',');
 const nAj=ps.filter(p=>p.no_ajuste).length;
 let h='<p class="tcap"><b>Tabela 3</b> Pontos juntados das atividades ◆</p>'
  +'<div style="font-size:12px;color:#8b949e;">Esforços máximos de 1 a 60 min que juntaste a partir da página de cada sessão. «Só validação» mostra o erro de cada modelo fora dos pontos do ajuste; «entra no ajuste» junta-o aos pontos do ajuste da season dele (na mesma duração fica o maior; a regra dos duplicados aplica-se). '
  +nAj+' no ajuste agora.</div>'
  +'<table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:4px;"><tr style="color:#8b949e;text-align:left;border-bottom:1px solid #21262d;">'
  +'<th style="padding:5px;">Sessão</th><th>Duração</th><th>Potência</th>'+nomes.map(n=>'<th>'+n+'</th>').join('')+'<th>Uso</th><th></th></tr>';
 ps.forEach(function(p){
  const risc=p.excluido?'text-decoration:line-through;color:#8b949e;':'';
  h+='<tr style="border-bottom:1px solid #161b22;'+risc+'"><td style="padding:5px;"><a href="/activity/'+p.activity_id+'" style="color:inherit;">'+p.data+'</a>'
   +' <span style="color:#8b949e;font-size:12px;">'+(p.season||'')+'</span></td><td>'+cpMmss(p.t)+'</td><td><b>'+Math.round(p.w)+' W</b></td>'
   +nomes.map(function(n){const v=cpModeloEm(n,p.t); if(v==null) return '<td style="color:#8b949e;">—</td>';
     const e=(p.w/v-1)*100; const c=Math.abs(e)<=2?'#3FB950':Math.abs(e)<=5?'#E3B341':'#F0883E';
     return '<td>'+Math.round(v)+' W · <span style="color:'+c+';">'+(e>0?'+':'')+nf(e.toFixed(1))+' %</span></td>';}).join('')
   +'<td>'+(p.excluido?'sessão «Não conta»':'<select data-aid="'+p.activity_id+'" data-t="'+p.t+'" data-acao="uso" onchange="cpPontoAtv(this)">'
     +'<option value="validacao"'+(p.uso!=='ajuste'?' selected':'')+'>só validação</option>'
     +'<option value="ajuste"'+(p.uso==='ajuste'?' selected':'')+'>entra no ajuste</option></select>'
     +(p.uso==='ajuste'&&!p.no_ajuste?' <span style="color:#8b949e;font-size:12px;">(outra season)</span>':''))+'</td>'
   +'<td><button data-aid="'+p.activity_id+'" data-t="'+p.t+'" data-acao="tirar" onclick="cpPontoAtv(this)">Tirar</button></td></tr>';
 });
 box.innerHTML=h+'</table><div style="font-size:12px;color:#8b949e;margin-top:3px;">Erro = observado ÷ modelo − 1. Verde até 2 %, amarelo até 5 %.</div>';
}
function cpPontoAtv(el){
 const acao=el.dataset.acao, mod=document.getElementById('cpModalidade').value;
 if(acao==='tirar' && !confirm('Tirar este ponto do CP Model?')) return;
 el.disabled=true;
 fetch('/api/cp/pontos_atividade/'+mod,{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({acao:acao, activity_id:el.dataset.aid, t:Number(el.dataset.t), uso:el.value})})
 .then(cpJson).then(function(d){ el.disabled=false; if(d.status!=='ok'){ cpMsg(el, 'Não gravou: '+(d.mensagem||'erro do servidor')+'.', true); return; } cpCarregar(); })
 .catch(e=>{ el.disabled=false; cpMsg(el, 'Sem ligação ao servidor ('+e.message+'). Tenta outra vez.', true); });
}

// Sessoes acima do teto de 1 s: ficam fora da curva ate' o atleta decidir
// se o valor era real (o teto sobe) ou pico do sensor (deixa de ser apontada)
function cpTetoRender(){
 const box=document.getElementById('cpTeto'); if(!box) return;
 const tp=(CP||{}).teto_pmax||{};
 const mod=document.getElementById('cpModalidade').value;
 const nota='<div style="font-size:12px;color:#8b949e;">Teto da potência de 1 s no '+mod+': <b>'
   +Math.round(tp.teto_w||0)+' W</b>'+(tp.gravado?' (actualizado por ti)':' (padrão)')
   +'. Uma sessão com um valor acima fica fora da curva.</div>';
 const ac=tp.acima||[];
 if(!ac.length){ box.innerHTML=tp.teto_w?nota:''; return; }
 box.innerHTML=ac.map(function(a){
  const dur=a.t<60?a.t+' s':(Math.round(a.t/60*10)/10)+' min';
  const pc=(mod==='Run'&&typeof paceEq==='function'&&paceEq(a.w))?' · pace equivalente '+paceEq(a.w)+'/km':'';
  return '<div style="border:1px solid #9e6a03;background:#2d2107;border-radius:6px;padding:8px 10px;margin-bottom:6px;font-size:12px;color:#e3b341;">'
   +'⚠ A sessão de <a href="/activity/'+a.activity_id+'" style="color:#e3b341;text-decoration:underline;">'+a.data+'</a>'
   +' tem '+dur+' = <b>'+a.w+' W</b>, acima do teto do '+mod+' ('+Math.round(tp.teto_w)+' W)'+pc+'. Ficou fora da curva.'
   +'<div style="margin-top:6px;">'
   +'<button data-acao="actualizar" data-aid="'+a.activity_id+'" data-w="'+a.w+'" data-data="'+a.data+'" onclick="cpTetoDecidir(this)">Era real: actualizar o teto para '+a.w+' W</button> '
   +'<button data-acao="ignorar" data-aid="'+a.activity_id+'" data-w="'+a.w+'" data-data="'+a.data+'" onclick="cpTetoDecidir(this)">Era pico: ignorar</button>'
   +'</div></div>';
 }).join('')+nota;
}
function cpTetoDecidir(bt){
 const acao=bt.dataset.acao, aid=bt.dataset.aid, w=Number(bt.dataset.w), data=bt.dataset.data;
 const mod=document.getElementById('cpModalidade').value;
 if(acao==='actualizar' && !confirm('Actualizar o teto de 1 s do '+mod+' para '+w+' W?')) return;
 bt.disabled=true;
 fetch('/api/cp/teto_pmax/'+mod, {method:'POST', headers:{'Content-Type':'application/json'},
   body: JSON.stringify({acao:acao, activity_id:aid, w:w, data:data})})
 .then(cpJson).then(function(d){
  bt.disabled=false;
  if(d.status!=='ok'){ cpMsg(bt, 'Não gravou: '+(d.mensagem||'erro do servidor')+'.', true); return; }
  cpCarregar();
 }).catch(e=>{ bt.disabled=false; cpMsg(bt, 'Sem ligação ao servidor ('+e.message+'). Tenta outra vez.', true); });
}

function cpConcordancia(){
 const mod = document.getElementById('cpModalidade').value;
 const usar = function(d){ CONC = d; cpConcRender(); cpDraw(); cpHeroRender(); };
 if(CONC_CACHE[mod]){ usar(CONC_CACHE[mod]); return; }
 CONC = null; cpConcRender();
 fetch('/api/cp/concordancia/' + mod).then(cpJson)
  .then(function(d){ CONC_CACHE[mod] = d; if(document.getElementById('cpModalidade').value===mod) usar(d); })
  .catch(e=>{ document.getElementById('cpConc').innerHTML = '<span style="color:#F85149;font-size:12px;">erro: ' + e.message + '</span>'; });
}
function cpConcRender(){
 const el = document.getElementById('cpConc'); if(!el) return;
 const mo = (CP && CP.modelos || {})[document.getElementById('cpModeloEscolhido').value] || (CP && CP.melhor);
 if(!mo || !mo.cp){ el.innerHTML = ''; return; }
 if(!CONC){ el.innerHTML = '<span style="color:#8b949e;font-size:12px;">a carregar o perfil e o Moxy...</span>'; return; }
 if(CONC.status !== 'ok'){ el.innerHTML = '<span style="color:#8b949e;font-size:12px;">' + (CONC.mensagem||'sem perfil metabólico') + '</span>'; return; }
 const f = v => v==null ? '—' : String(Math.round(v*10)/10).replace('.',',');
 const cp = mo.cp, d = CONC.cp_menos_mlss_w || 12, lc = CONC.limites_concordancia_w || [-19,44];
 const pt = t => ((CP.mmp_pts_full||[]).find(p=>p.t===t)||{}).w;
 const mmp20 = pt(1200), mmp5 = pt(300), mmp60 = CP.mmp60_val;
 const md = CONC.mader || {}, mx = CONC.moxy || {};
 const cor = (bom) => bom==null ? '#c9d1d9' : bom ? '#3FB950' : '#F85149';
 const al = [];
 if(md.mlss_w && md.mlss_w > cp) al.push('MLSS de Mader (' + md.mlss_w + ' W) acima do CP');
 if(md.mlss_w && mmp20 && md.mlss_w > mmp20) al.push('MLSS de Mader acima do melhor de 20 min (' + mmp20 + ' W): impossível, o MLSS aguenta-se 30 a 60 min');
 const usados = (mo.pontos_usados||[]);
 const maisLongo = usados.length ? usados.reduce((a,b)=>b.t>a.t?b:a) : null;
 if(maisLongo && cp > maisLongo.w) al.push('CP (' + f(cp) + ' W) acima do esforço mais longo usado (' + Math.round(maisLongo.t/60) + ' min: ' + maisLongo.w + ' W)');
 if(mmp20 && cp > mmp20 && !(maisLongo && maisLongo.t===1200)) al.push('CP acima do melhor de 20 min (' + mmp20 + ' W)');
 if(mx.bp2_w && Math.abs(mx.bp2_w - cp) > 20) al.push('BP2 do Moxy a ' + Math.round(mx.bp2_w - cp) + ' W do CP');
 (CP.pontos_acima_da_curva||[]).forEach(t=>al.push(Math.round(t/60*10)/10 + ' min mais de 5% acima da curva'));
 const peso = CONC.peso, pmax = CP.pmax || CONC.pmax_w;
 let h = '<table style="width:100%;border-collapse:collapse;font-size:12.5px;">'
  + '<tr style="color:#8b949e;text-align:left;border-bottom:1px solid #21262d;"><th style="padding:6px;">CP</th><th>MLSS ≈ CP − ' + d + ' W</th><th>BP2 Moxy</th><th>MLSS Mader</th><th>MMP 20 min</th><th>MMP 60 min</th></tr>'
  + '<tr><td style="padding:6px;"><b>' + f(cp) + ' W</b></td>'
  + '<td>' + f(cp-d) + ' W <span style="color:#8b949e;">(' + f(cp-lc[1]) + '–' + f(cp-lc[0]) + ')</span></td>'
  + '<td style="color:' + cor(mx.bp2_w ? Math.abs(mx.bp2_w-cp)<=20 : null) + ';">' + (mx.bp2_w ? f(mx.bp2_w) + ' W' : '—') + (mx.data ? ' <span style="color:#8b949e;">' + mx.data + '</span>' : '') + '</td>'
  + '<td style="color:' + cor(md.mlss_w ? md.mlss_w<=cp : null) + ';">' + (md.mlss_w ? md.mlss_w + ' W' : '—') + '</td>'
  + '<td>' + (mmp20 ? mmp20 + ' W' : '—') + '</td><td>' + (mmp60 ? Math.round(mmp60) + ' W' : '—') + '</td></tr>'
  + '<tr style="color:#8b949e;text-align:left;border-bottom:1px solid #21262d;"><th style="padding:6px;">BP1 Moxy</th><th>LT1 Mader</th><th>FatMax Mader</th><th>VO\u2082max 5 min</th><th>W\u2032/kg</th><th>Pmax/CP · reserva anaeróbia</th></tr>'
  + '<tr><td style="padding:6px;">' + (mx.bp1_w ? f(mx.bp1_w) + ' W' : '—') + '</td>'
  + '<td style="color:' + cor(md.lt1_w ? md.lt1_w<cp : null) + ';">' + (md.lt1_w ? md.lt1_w + ' W' : '—') + '</td>'
  + '<td style="color:' + cor(md.fatmax_w ? md.fatmax_w<cp : null) + ';">' + (md.fatmax_w ? md.fatmax_w + ' W' : '—') + '</td>'
  + '<td>' + f((CONC.vo2max||{}).hawley) + ' <span style="color:#8b949e;">Hawley</span> · ' + f((CONC.vo2max||{}).sitko) + ' <span style="color:#8b949e;">Sitko</span></td>'
  + '<td>' + (mo.wp && peso ? Math.round(mo.wp/peso) + ' J/kg' : '—') + '</td>'
  + '<td>' + (pmax ? f(pmax/cp) + '× · ' + (mmp5 ? Math.round(pmax-mmp5) + ' W' : '—') : '—') + '</td></tr></table>';
 h += al.length
  ? '<p style="color:#F0883E;font-size:12px;margin:6px 0 0;">⚠ ' + al.join(' · ') + '</p>'
  : '<p style="color:#3FB950;font-size:12px;margin:6px 0 0;">Sem incoerências.</p>';
 h += '<p style="color:#8b949e;font-size:12px;margin:4px 0 0;">Em média o CP fica ' + d + ' W acima do MLSS, com limites de '
  + lc[0] + ' a +' + lc[1] + ' W entre pessoas (meta-análise de Micheli et al., 2025). Perfil gravado: MLSS = '
  + ((CONC.mlss||{}).fonte||'—') + '; FatMax = ' + ((CONC.fatmax||{}).fonte||'—')
  + '. VO\u2082max pela potência de 5 min (Sitko: ciclismo, subestima ~6,6).</p>';
 el.innerHTML = h;
}

// ── resíduos ─────────────────────────────────────────────────────────────
function cpResidMenu(){
 const sel = document.getElementById('cpResidModelo'); if(!sel) return;
 const ms = (CP && CP.modelos) || {};
 const nomes = Object.keys(ms).filter(n=>(ms[n].residuos||[]).length);
 const m = (CP.melhor||{}).nome;
 sel.innerHTML = nomes.map(n=>'<option'+(n===m?' selected':'')+'>'+n+'</option>').join('');
}
function cpResiduos(){
 const sel = document.getElementById('cpResidModelo');
 const mo = sel && sel.value && ((CP && CP.modelos) || {})[sel.value];
 return (mo && mo.residuos) || (CP && CP.residuos) || [];
}
function cpResidDraw(){
 const o = ctx('chResid', 240); if(!o) return;
 const g=o.g, W=o.W, H=o.H;
 const rs = cpResiduos();
 cpRotular('chResid', 'Resíduos do modelo '+((document.getElementById('cpResidModelo')||{}).value||'')+': '
  +rs.map(r=>Math.round(r.t/60*10)/10+' min '+(r.erro_w>0?'+':'')+r.erro_w+' W').join(', '));
 if(!rs.length){ noData(g,W,H,'Sem resíduos'); return; }
 const maxE = Math.max(2, Math.max.apply(null, rs.map(r=>Math.abs(r.erro_w)))*1.3);
 const PL=52,PR=16,PT=14,PB=34,w=W-PL-PR,h=H-PT-PB;
 const passo = w/rs.length;
 const Y = e => PT + h/2 - e/maxE*(h/2);

 g.strokeStyle='#21262d'; g.fillStyle='#8b949e'; g.font='11px sans-serif';
 [-maxE,-maxE/2,0,maxE/2,maxE].forEach(function(e){
  const y=Y(e);
  g.beginPath(); g.moveTo(PL,y); g.lineTo(PL+w,y); g.stroke();
  g.textAlign='right'; g.fillText((e>0?'+':'')+e.toFixed(1)+'W', PL-6, y+4);
 });
 g.strokeStyle='#8b949e'; g.beginPath();
 g.moveTo(PL,Y(0)); g.lineTo(PL+w,Y(0)); g.stroke();

 rs.forEach(function(r,i){
  const cx=PL+passo*i+passo/2, bw=Math.min(38, passo*0.55);
  const y=Y(r.erro_w), y0=Y(0);
  g.fillStyle = r.validacao ? 'rgba(88,166,255,0.45)' : r.no_ajuste
    ? (r.erro_w>=0 ? 'rgba(63,185,80,0.65)' : 'rgba(248,81,73,0.65)')
    : 'rgba(139,148,158,0.45)';
  g.fillRect(cx-bw/2, Math.min(y,y0), bw, Math.abs(y-y0)||1);
  g.fillStyle='#c9d1d9'; g.textAlign='center'; g.font='11px sans-serif';
  g.fillText((r.erro_w>0?'+':'')+r.erro_w, cx, y + (r.erro_w>=0?-6:14));
  g.fillStyle='#8b949e';
  g.fillText(Math.round(r.t/60*10)/10+'min', cx, PT+h+16);
  if(r.validacao) g.fillText('(validação)', cx, PT+h+28);
  else if(!r.no_ajuste) g.fillText('(fora)', cx, PT+h+28);
 });
 g.font='11px sans-serif';
}

function cpAnalise(){
 const el = document.getElementById('cpAnaliseTexto');
 if(!el) return;
 const v = CP && CP.veloclinic, vj = CP && CP.veloclinic_janela;
 const rs = cpResiduos();
 const jn = CP.janela_cp || [120,1200];
 const noAjuste = rs.filter(r=>r.no_ajuste);
 const maxErro = noAjuste.length
   ? Math.max.apply(null, noAjuste.map(r=>Math.abs(r.erro_pct))) : null;
 let h = '<p style="font-size:12px;color:#8b949e;"><b style="color:#c9d1d9;">W\u2032 ponto a ponto</b>: '
  + 't × (P − CP) em cada duração; devia ser constante. Verde dentro de '
  + Math.round(jn[0]/60) + '–' + Math.round(jn[1]/60) + ' min, laranja fora.'
  + (v && vj ? ' Varia ' + v.metricas.cv + '% em todos e ' + vj.metricas.cv + '% na janela.' : '')
  + '</p><p style="font-size:12px;color:#8b949e;"><b style="color:#c9d1d9;">Resíduos</b>: '
  + 'observado menos previsto. Cinzentos ficaram fora do ajuste.'
  + (maxErro!=null ? ' Maior erro no ajuste ' + maxErro + '%.' : '');
 const fora = rs.filter(r=>!r.no_ajuste && !r.validacao);
 const val = rs.find(r=>r.validacao);
 if(val) h += ' 60 min (validação): previsto ' + val.previsto + ' W, real ' + val.observado + ' W.';
 const acima = rs.filter(r=>!r.validacao && r.t>=jn[0] && r.t<=jn[1] && r.erro_pct>5);
 if(acima.length) h += ' <span style="color:#F0883E;">' + acima.map(r=>Math.round(r.t/60*10)/10+' min').join(', ')
   + ' mais de 5% acima da curva: um esforço de outra duração provavelmente não foi máximo.</span>';
 if(fora.length) h += ' Fora: ' + fora.map(r=>Math.round(r.t/60*10)/10+' min '
      +(r.erro_w>0?'+':'')+r.erro_w+' W').join(', ') + '.';
 h += '</p>';
 el.innerHTML = h;
}

function cpGloss(){
 const m = (CP.modelos||{})[(CP.melhor||{}).nome] || {};
 const li = (t,d)=>'<p style="font-size:12px;color:#8b949e;margin:3px 0;"><b style="color:#c9d1d9;">'+t+'</b>: '+d+'</p>';
 document.getElementById('cpGlossario').innerHTML =
  li('Pontos','os MMP das power curves da Intervals.icu')
  + li('Curvas','P(t) = CP + W\u2032/t de cada modelo; a mais grossa é o escolhido')
  + li('Linha CP','a assímptota do modelo escolhido')
  + li('Linha MMP60','o melhor de 60 min, fora de todos os ajustes')
  + li('W\u2032','trabalho acima do CP; tempo até à exaustão = W\u2032/(P − CP)'
     + (m.cp&&m.wp ? ', a ' + Math.round(m.cp+50) + ' W dá ' + Math.round(m.wp/50) + ' s' : ''));
}

function cpDetalhe(){
 let h = '';
 const jn = CP.janela_cp || [120,1200];
 [['Todos os pontos', CP.veloclinic],
  ['Só ' + Math.round(jn[0]/60) + '–' + Math.round(jn[1]/60) + ' min',
   CP.veloclinic_janela]].forEach(function(par){
  const v = par[1]; if(!v) return;
  h += '<p style="font-size:12px;margin:4px 0;"><b style="color:#8b949e;">'
    + par[0] + ' (n=' + v.n + ')</b> — ' + v.classificacao
    + '<br><span style="color:#8b949e;font-size:12px;">CV do W\u2032 = '
    + v.metricas.cv + '% · média ' + Math.round(v.metricas.mean/1000*100)/100
    + ' kJ · a tendência contra a potência explica '
    + v.metricas.efeito_declive_pct + '% do W\u2032</span></p>';
 });
 h += '<p style="color:#8b949e;font-size:12px;">Veloclinic: se o modelo de CP'
   + ' descrevesse bem o atleta, o W\u2032 calculado em cada ponto'
   + ' (t × (P − CP)) seria constante. A dispersão é o diagnóstico. Comparar'
   + ' as duas linhas diz se a inconsistência vem do modelo ou apenas dos'
   + ' pontos fora da janela onde ele é válido.</p>';
 h += '<table style="border-collapse:collapse;font-size:12px;">'
  +'<tr style="color:#8b949e;text-align:left;"><th style="padding-right:16px;">Duração</th>'
  +'<th style="padding-right:16px;">Watts</th><th style="padding-right:16px;">Data</th>'
  +'<th>Season</th></tr>';
 (CP.mmp_pts_full||[]).forEach(function(p){
  const k=String(p.t), rc=(CP.recuou_de_season||{})[k];
  h += '<tr><td style="padding-right:16px;">' + Math.round(p.t/60*10)/10 + ' min</td>'
    + '<td style="padding-right:16px;">' + p.w + ' W</td>'
    + '<td style="color:#8b949e;padding-right:16px;">'
    + ((CP.datas_dos_mmp||{})[k] || '—') + '</td>'
    + '<td style="color:' + (rc?'#F0883E':'#8b949e') + ';">'
    + ((CP.seasons_dos_mmp||{})[k] || '—') + (rc?' (recuou)':'') + '</td></tr>';
 });
 h += '</table>';
 document.getElementById('cpDetalhe').innerHTML = h;
}


function cpGuardar(){
 const est = document.getElementById('cpGuardarEstado');
 const quais = [];
 if(document.getElementById('cpGravaCp').checked) quais.push('cp');
 if(document.getElementById('cpGravaPerfil').checked) quais.push('perfil');
 if(document.getElementById('cpGravaLim').checked) quais.push('limiares');
 if(!quais.length){ est.textContent = 'nada seleccionado'; return; }
 est.textContent = 'a guardar...';
 // um segundo clique durante a gravacao gravava duas vezes
 const bt = document.getElementById('cpBtGuardar'); if(bt) bt.disabled = true;
 const fim = function(){ if(bt) bt.disabled = false; };
 fetch('/api/perfil/guardar', {method:'POST',
   headers:{'Content-Type':'application/json'},
   body: JSON.stringify({
     modalidade: document.getElementById('cpModalidade').value,
     season: (CP||{}).season,
     data_referencia: document.getElementById('cpDataRef').value || null,
     modelo_cp: document.getElementById('cpModeloEscolhido').value || null,
     opcoes: CP_OPCOES,
     guardar: quais})})
 .then(cpJson).then(function(d){
  fim();
  if(d.status==='erro'){ est.textContent = 'Não guardou: ' + (d.mensagem||'erro do servidor') + '.'; return; }
  const c = (d.escrito||{}).cp;
  est.textContent = 'guardado em ' + d.data_referencia
    + (c ? ' · ' + c.modelo + ' · CP ' + Math.round(c.cp_w) + ' W · W\u2032 ' + (c.wp_j/1000).toFixed(1) + ' kJ' : '')
    + (d.status==='gravado_sem_upload' ? ' (local; Drive falhou: '+d.drive+')' : '');
  cpHistorico();
 }).catch(e=>{ fim(); est.textContent = 'Sem ligação ao servidor (' + e.message + '). Nada foi guardado; tenta outra vez.'; });
}

function cpHistorico(aviso){
 const mod = document.getElementById('cpModalidade').value;
 const de = document.getElementById('cpHistDe').value;
 const ate = document.getElementById('cpHistAte').value;
 const est = document.getElementById('cpHistEstado');
 est.textContent = 'a carregar...';
 let q = [];
 if(de) q.push('de=' + de);
 if(ate) q.push('ate=' + ate);
 fetch('/api/perfil/historico/' + mod + (q.length?'?'+q.join('&'):''))
 .then(cpJson).then(function(d){
  HIST = d;
  if(d.status!=='ok'){ est.textContent = d.mensagem || 'sem dados'; histDraw(); return; }
  est.textContent = (aviso ? aviso + ' ' : '') + d.n_instantaneos + ' instantâneos · '
    + (d.cp||[]).length + ' registos de CP';
  histDraw(); histTabela();
 }).catch(e=>{ est.textContent = 'Não carregou o histórico (' + e.message + '). Tenta outra vez.'; });
 cpFiabilidade();
}

// Fiabilidade dos campos da Intervals.icu: backtest de cada campo contra os
// testes Moxy gravados e o CP de cada season, recalculado a cada pedido
// (os campos com erro continuam a ser lidos e voltam a contar quando
// passarem a regra). Substitui a comparacao entre instantaneos gravados.
function cpFiabilidade(){
 const box=document.getElementById('cpFiab'); if(!box) return;
 const mod=document.getElementById('cpModalidade').value;
 box.innerHTML='<span style="color:#8b949e;font-size:12px;">a calcular a fiabilidade dos campos…</span>';
 fetch('/api/metabol/limiares_externos/'+mod+'?todas=1').then(cpJson).then(function(d){
  const f=d.fiabilidade||{};
  if(!f.ok){ box.innerHTML='<span style="color:#8b949e;font-size:12px;">fiabilidade indisponível'+(f.erro?': '+f.erro:'')+'</span>'; return; }
  const COR={fidedigno:'#3FB950',possivel:'#E3B341',erro:'#F85149',configuracao:'#8b949e',sem_teste:'#8b949e',sem_referencia:'#8b949e'};
  const ORD={fidedigno:0,possivel:1,erro:2,sem_teste:3,configuracao:4,sem_referencia:5};
  const tag=c=>'<span style="font-size:12px;padding:1px 7px;border-radius:10px;border:1px solid '+COR[c.veredicto]+';color:'+COR[c.veredicto]+';">'+(c.rotulo_veredicto||c.veredicto)+'</span>';
  const vs=c=>c.vies==null?'—':(c.vies>0?'+':'')+String(c.vies).replace('.',',')+(c.unidade==='bpm'?' bpm':' %');
  const uv=(v,c)=>v==null?'—':Math.round(v)+(c.unidade==='bpm'?' bpm':' W');
  const cs=(f.campos||[]).slice().sort((a,b)=>(ORD[a.veredicto]-ORD[b.veredicto])||(a.rotulo<b.rotulo?-1:1));
  const th='style="padding:6px;"';
  let h='<p class="tcap"><b>Tabela 5</b> Fiabilidade dos campos da Intervals.icu contra o Moxy.</p>'
   +'<div style="font-size:12px;color:#8b949e;">Moxy/VST: média do BP1 ou do BP2 dos testes. Observado: média, nessas mesmas seasons, da mediana do campo nas sessões. Mediana de cada campo na season de cada teste Moxy, contra o BP1 (limiar aeróbio) ou o BP2 (limiar) desse teste; os campos em FC comparam-se em bpm. '
   +f.n_testes_moxy+' teste'+(f.n_testes_moxy===1?'':'s')+' Moxy nesta modalidade. Recalculado a cada visita: um campo com erro continua a ser lido e volta a contar quando passar a regra.</div>'
   +'<table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:6px;">'
   +'<tr style="color:#8b949e;text-align:left;border-bottom:1px solid #21262d;"><th '+th+'>Campo</th><th>Moxy/VST</th><th>Observado</th><th>Contra o Moxy</th><th>DP</th><th>Contra o CP</th><th>Testes</th><th>Acompanha o CP</th><th>Veredicto</th><th>Porquê</th></tr>';
  cs.forEach(function(c){
   h+='<tr style="border-bottom:1px solid #161b22;"><td style="padding:6px;"><b>'+c.rotulo+'</b></td>'
    +'<td>'+uv(c.moxy,c)+'</td><td>'+uv(c.observado,c)+'</td>'
    +'<td>'+vs(c)+'</td><td style="color:#8b949e;">'+(c.dp==null?'—':String(c.dp).replace('.',','))+'</td>'
    +'<td>'+(c.vies_cp_pct==null?'—':(c.vies_cp_pct>0?'+':'')+String(c.vies_cp_pct).replace('.',',')+' %')+'</td>'
    +'<td>'+(c.n||0)+'</td><td style="color:#8b949e;">'+(c.r_cp==null?'—':'r = '+String(c.r_cp).replace('.',','))+'</td>'
    +'<td>'+tag(c)+'</td><td style="color:#8b949e;font-size:12px;">'+(c.motivo||'')+'</td></tr>';
  });
  h+='</table><div style="font-size:12px;color:#8b949e;margin-top:4px;">Fidedigno: |viés| ≤ '+f.regras.fidedigno_pct+' % (ou '+f.regras.fidedigno_bpm+' bpm) em 2 ou mais testes · Possível: ≤ '
   +f.regras.possivel_pct+' % (ou '+f.regras.possivel_bpm+' bpm), ou só 1 teste · Erro: acima disso. No consenso entram só os fidedignos e o Moxy; os possíveis só no limiar aeróbio, quando não há Moxy.</div>';
  // evolucao por season
  const ev=f.evolucao||[];
  const nomes=cs.filter(c=>['configuracao','sem_referencia'].indexOf(c.veredicto)<0).map(c=>c.rotulo)
   .filter(n=>ev.some(e=>e.campos[n]));
  if(ev.length && nomes.length){
   const vc={}; cs.forEach(c=>vc[c.rotulo]=c.veredicto);
   h+='<p class="tcap" style="margin-top:20px;"><b>Tabela 6</b> Evolução dos campos por season.</p>'
    +'<table style="width:100%;border-collapse:collapse;font-size:12px;">'
    +'<tr style="color:#8b949e;text-align:left;border-bottom:1px solid #21262d;"><th '+th+'>Season</th><th>CP</th><th>BP1</th><th>BP2</th>'
    +nomes.map(n=>'<th style="color:'+COR[vc[n]]+';">'+n+'</th>').join('')+'</tr>';
   ev.slice().reverse().forEach(function(e){
    const r=v=>v==null?'—':Math.round(v);
    h+='<tr style="border-bottom:1px solid #161b22;"><td style="padding:6px;">'+e.season+(e.teste?' <span style="color:#8b949e;font-size:12px;">(teste '+e.teste+')</span>':'')+'</td>'
     +'<td><b>'+r(e.cp_w)+'</b></td><td>'+r(e.bp1_w)+'</td><td>'+r(e.bp2_w)+'</td>'
     +nomes.map(n=>{const x=e.campos[n]; return '<td style="color:'+(x?COR[vc[n]]:'#8b949e')+';">'+(x?Math.round(x.v)+(x.un==='bpm'?' bpm':''):'—')+'</td>';}).join('')+'</tr>';
   });
   h+='</table><div style="font-size:12px;color:#8b949e;margin-top:4px;">Watts, menos onde diz bpm. A cor de cada campo é o seu veredicto.</div>';
  }
  box.innerHTML=h;
 }).catch(e=>{ box.innerHTML='<span style="color:#8b949e;font-size:12px;">erro: '+e.message+'</span>'; });
}

function histDraw(){
 const o = ctx('chHist', 280); if(!o) return;
 cpRotular('chHist', 'Evolução do CP e do perfil guardados: '+((HIST&&HIST.cp)||[]).length+' registos de CP e '
  +((HIST&&HIST.perfil)||[]).length+' instantâneos. Os valores estão nas tabelas por baixo.');
 const g=o.g, W=o.W, H=o.H;
 const ps = (HIST && HIST.perfil) || [];
 const cps = (HIST && HIST.cp) || [];
 if(ps.length + cps.length < 2){
  noData(g,W,H,'Guarda pelo menos dois instantâneos para ver a evolução'); return; }

 const series = [
  {k:'lt1_w',    rot:'LT1',    cor:'#3FB950', dados:ps},
  {k:'fatmax_w', rot:'FatMax', cor:'#A371F7', dados:ps},
  {k:'mlss_w',   rot:'MLSS',   cor:'#F0883E', dados:ps},
  {k:'lt2_w',    rot:'LT2',    cor:'#F85149', dados:ps},
  {k:'pvo2max_w',rot:'Pvo\\u2082max', cor:'#79C0FF', dados:ps},
  {k:'cp_w',     rot:'CP',     cor:'#58A6FF', dados:cps},
 ];
 let datas = [];
 series.forEach(s=> s.dados.forEach(r=>{ if(r[s.k]!=null) datas.push(r.data_referencia); }));
 datas = Array.from(new Set(datas)).sort();
 if(datas.length < 2){ noData(g,W,H,'Guarda instantâneos em datas diferentes'); return; }

 let vmin=1e9, vmax=0;
 series.forEach(s=> s.dados.forEach(r=>{
   if(r[s.k]!=null){ vmin=Math.min(vmin,r[s.k]); vmax=Math.max(vmax,r[s.k]); }}));
 vmin=vmin*0.9; vmax=vmax*1.06;

 const PL=54, PR=86, PT=14, PB=42, w=W-PL-PR, h=H-PT-PB;
 const X = d => PL + datas.indexOf(d)/((datas.length-1)||1)*w;
 const Y = v => PT + h - (v-vmin)/((vmax-vmin)||1)*h;

 g.strokeStyle='#21262d'; g.fillStyle='#8b949e'; g.font='11px sans-serif';
 for(let i=0;i<=4;i++){
  const vv=vmin+(vmax-vmin)*i/4, y=Y(vv);
  g.beginPath(); g.moveTo(PL,y); g.lineTo(PL+w,y); g.stroke();
  g.textAlign='right'; g.fillText(Math.round(vv)+'W', PL-6, y+4);
 }
 datas.forEach(function(d,i){
  if(datas.length>8 && i%Math.ceil(datas.length/8)) return;
  g.fillStyle='#8b949e'; g.textAlign='center';
  g.fillText(d.slice(5), X(d), PT+h+18);
 });

 series.forEach(function(s,i){
  const pts = s.dados.filter(r=>r[s.k]!=null)
    .map(r=>({d:r.data_referencia, v:r[s.k]}))
    .sort((a,b)=> a.d<b.d?-1:1);
  if(!pts.length) return;
  g.strokeStyle=s.cor; g.lineWidth=2; g.beginPath();
  pts.forEach(function(p,j){
   const x=X(p.d), y=Y(p.v);
   if(j===0) g.moveTo(x,y); else g.lineTo(x,y);
  });
  g.stroke(); g.lineWidth=1;
  g.fillStyle=s.cor;
  pts.forEach(function(p){
   g.beginPath(); g.arc(X(p.d), Y(p.v), 3, 0, Math.PI*2); g.fill(); });
  g.textAlign='left';
  g.fillText(s.rot, PL+w+6, PT+14+i*14);
 });
}

function histTabela(){
 const ps = (HIST && HIST.perfil) || [];
 const cps = (HIST && HIST.cp) || [];
 const porData = {};
 ps.forEach(r=>{ porData[r.data_referencia] = Object.assign(
   porData[r.data_referencia]||{}, r); });
 cps.forEach(r=>{ porData[r.data_referencia] = Object.assign(
   porData[r.data_referencia]||{}, {cp_w:r.cp_w, wp_j:r.wp_j,
   modelo_escolhido:r.modelo_escolhido, see_pct:r.see_pct},
   r.season&&!(porData[r.data_referencia]||{}).season?{season:r.season}:{}); });
 const datas = Object.keys(porData).sort().reverse();
 if(!datas.length){
  document.getElementById('cpHistTabela').innerHTML =
   '<span style="color:#8b949e;font-size:12px;">Ainda não há instantâneos guardados.</span>';
  return;
 }
 let h = '<table style="width:100%;border-collapse:collapse;font-size:12px;">'
  +'<tr style="color:#8b949e;text-align:left;border-bottom:1px solid #21262d;">'
  +'<th style="padding:6px;">Data</th><th>Season</th><th>CP</th><th>Modelo</th>'
  +'<th>LT1</th><th>FatMax</th><th>MLSS</th><th>LT2</th><th>Pvo\\u2082max</th>'
  +'<th>VO\\u2082max</th><th>Peso</th><th></th></tr>';
 datas.forEach(function(dt){
  const r = porData[dt];
  const c = v => v==null ? '—' : Math.round(v*10)/10;
  h += '<tr style="border-bottom:1px solid #161b22;">'
   + '<td style="padding:6px;">' + dt + '</td>'
   + '<td style="color:#8b949e;">' + (r.season||'—') + '</td>'
   + '<td><b>' + c(r.cp_w) + '</b></td>'
   + '<td style="color:#8b949e;">' + (r.modelo_escolhido||'—') + '</td>'
   + '<td>' + c(r.lt1_w) + '</td><td>' + c(r.fatmax_w) + '</td>'
   + '<td>' + c(r.mlss_w) + '</td><td>' + c(r.lt2_w) + '</td>'
   + '<td>' + c(r.pvo2max_w) + '</td>'
   + '<td>' + c(r.vo2max) + '</td>'
   + '<td style="color:#8b949e;">' + c(r.peso_kg) + '</td>'
   + '<td><button class="cpDel" data-dt="' + dt + '" data-sea="'
   + (r.season||'') + '" style="background:none;border:none;color:#F85149;'
   + 'font-size:12px;cursor:pointer;padding:0;">apagar</button></td>'
   + '</tr>';
 });
 h += '</table>';

 document.getElementById('cpHistTabela').innerHTML = h;
 document.querySelectorAll('#cpHistTabela .cpDel').forEach(function(b){
  b.onclick = function(){ cpApagar(b.dataset.dt, b.dataset.sea); };
 });
}

function cpApagar(data, season){
 if(!confirm('Apagar o instantâneo de ' + data + '?')) return;
 fetch('/api/perfil/apagar', {method:'POST',
   headers:{'Content-Type':'application/json'},
   body: JSON.stringify({
     modalidade: document.getElementById('cpModalidade').value,
     season: season, data_referencia: data})})
 .then(cpJson).then(function(d){
   const est = document.getElementById('cpHistEstado');
   if(d.status==='erro'){ cpMsg(est, 'Não apagou ' + data + ': ' + (d.mensagem||'erro do servidor') + '.', true); return; }
   let txt = 'Apagado o instantâneo de ' + data + '.';
   if(d.apagadas && !Object.values(d.apagadas).some(n=>n>0)) txt = 'Nada encontrado para apagar em ' + data + '.';
   else if(d.apagadas && d.apagadas.sessoes_a_refazer) txt += ' O W′ de ' + d.apagadas.sessoes_a_refazer + ' sessões desde ' + data + ' vai ser recalculado em segundo plano.';
   cpHistorico(txt); cpCarregar();
 }).catch(e=>cpMsg(document.getElementById('cpHistEstado'), 'Sem ligação ao servidor ('+e.message+'). Nada foi apagado.', true));
}

// ── CP de cada season ──
const SEAS_EST = {novo:['por gravar','#58A6FF'], diferente:['mudou','#F0883E'], gravado:['gravado','#3FB950'], sem_dados:['sem dados','#8b949e']};
let SEAS = null;
function cpSeasonsRender(d){
 SEAS = d; cpHeroRender(); cpFig5();
 const box = document.getElementById('cpSeasons'), btn = document.getElementById('cpSeasBtn');
 const mod = document.getElementById('cpModalidade').value;
 if(d.status !== 'ok'){ box.innerHTML = '<p style="color:#F0883E;font-size:12px;">' + (d.mensagem||'sem dados') + '</p>'; return; }
 const n = (d.seasons||[]).filter(l=>l.estado==='novo'||l.estado==='diferente').length;
 btn.textContent = n ? 'Gravar ' + n + (n===1?' season':' seasons') + ' do ' + mod : 'Nada por gravar no ' + mod;
 btn.disabled = !n;
 const f = (v,dec)=>v==null?'—':Number(v).toFixed(dec).replace('.',',');
 box.innerHTML = '<table style="width:100%;">'
  + '<tr style="text-align:left;"><th style="padding:6px;">Season</th><th>Data de referência</th><th>CP</th><th>W\u2032</th><th>SEE%</th><th>Modelo</th><th>Estado</th></tr>'
  + d.seasons.slice().reverse().map(function(l){
     const e = SEAS_EST[l.estado] || [l.estado,'#8b949e'];
     return '<tr style="border-bottom:1px solid #161b22;"><td style="padding:6px;">' + l.season + '</td>'
      + '<td style="color:#8b949e;">' + l.data_referencia + '</td>'
      + '<td><b>' + (l.cp_w!=null ? f(l.cp_w,1) + ' W' : '—') + '</b>'
      + (l.gravado_cp_w!=null ? ' <span style="color:#8b949e;font-size:12px;">era ' + f(l.gravado_cp_w,1) + '</span>' : '') + '</td>'
      + '<td>' + (l.wp_j!=null ? f(l.wp_j/1000,1) + ' kJ' : '—') + '</td>'
      + '<td style="color:#8b949e;">' + (l.see_pct!=null ? f(l.see_pct,2) + '%' : '—') + '</td>'
      + '<td style="color:#8b949e;">' + (l.modelo||'') + '</td>'
      + '<td><span style="color:' + e[1] + ';" title="' + (l.motivo||'') + '">' + e[0] + '</span></td></tr>';
    }).join('') + '</table>';
}
function cpSeasonsCarregar(){
 const mod = document.getElementById('cpModalidade').value;
 document.getElementById('cpSeasons').innerHTML = '<p style="color:#8b949e;font-size:12px;">a calcular as seasons do ' + mod + '...</p>';
 fetch('/api/cp/seasons/' + mod).then(cpJson).then(cpSeasonsRender)
  .catch(e=>{ document.getElementById('cpSeasons').innerHTML = '<p style="color:#F85149;font-size:12px;">erro: ' + e.message + '</p>'; });
}
async function cpSeasonsGravar(todas){
 const est = document.getElementById('cpSeasEstado');
 const atual = document.getElementById('cpModalidade').value;
 const mods = todas ? ['Bike','Row','Ski','Run'] : [atual];
 const feito = [];
 for(let i=0; i<mods.length; i++){
  est.textContent = 'a gravar ' + mods[i] + (mods.length>1 ? ' (' + (i+1) + ' de ' + mods.length + ')' : '') + '...';
  try{
   const d = await (await fetch('/api/cp/seasons/' + mods[i] + '/gravar', {method:'POST',
     headers:{'Content-Type':'application/json'}, body:'{}'})).json();
   if(d.status !== 'ok'){ feito.push(mods[i] + ': erro ' + (d.mensagem||'')); continue; }
   feito.push(mods[i] + ' ' + d.gravadas + (d.sessoes_a_refazer ? ' (W\u2032 de ' + d.sessoes_a_refazer + ' sessões a refazer)' : ''));
   if(mods[i] === atual) cpSeasonsRender(d);
  }catch(e){ feito.push(mods[i] + ': erro ' + e.message); }
 }
 est.textContent = 'gravadas: ' + feito.join(' · ');
 cpHistorico();
}

document.addEventListener('DOMContentLoaded', function(){
 const hoje = new Date().toISOString().slice(0,10);
 document.getElementById('cpDataRef').value = hoje;
 document.getElementById('cpHistAte').value = hoje;
 cpPeriodos().then(cpCarregar); cpHistorico(); cpSeasonsCarregar();
});
window.addEventListener('resize', function(){
 cpDraw(); cpVeloDraw(); cpResidDraw(); histDraw(); cpHeroRender(); cpFig5(); });
"""


def render():
    from flask import render_template_string
    return render_template_string(page('CP Model', SLUG, BODY, JS))
