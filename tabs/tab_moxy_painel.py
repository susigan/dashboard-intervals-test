"""Painel da tab Moxy: Limiares, Comparar testes, Verificação VST, Perfil e
limitador, DFA-α1.

Tudo o que se vê aqui vem de rotas SÓ DE LEITURA (/api/moxy/painel/...,
/api/moxy/sessoes, /api/moxy/vst/lista, /api/moxy/vst/conjuntos_salvos).
Abrir a tab não grava nada. Gravar, emparelhar, trocar o par e apagar são
botões, e os que apagam ou trocam pedem confirmação.

A Sessão lê /api/moxy/dados (só leitura). As análises antigas que repetiam
o que está aqui saíram; o que ficou de útil (Dmax, DFA-α1 por degrau, 5-1-5,
plano por zona, rede causal) está nas sub-abas, no mesmo estilo.
"""

PAINEL_CSS = r"""
@font-face{font-family:"Barlow Condensed";font-weight:400;font-display:swap;src:url("/static/fonts/barlow-condensed-400-latin.woff2") format("woff2")}
@font-face{font-family:"Barlow Condensed";font-weight:700;font-display:swap;src:url("/static/fonts/barlow-condensed-700-latin.woff2") format("woff2")}
@font-face{font-family:"Barlow";font-weight:400;font-display:swap;src:url("/static/fonts/barlow-400-latin.woff2") format("woff2")}
@font-face{font-family:"Barlow";font-weight:700;font-display:swap;src:url("/static/fonts/barlow-700-latin.woff2") format("woff2")}
#mxPn,.pnsub,#pnAviso{--asf:#16181b;--asf2:#1e2125;--risca:#2b2f35;--linha:#f2c230;--pedra:#ece6da;--ptx:#1c1d1f;
 --psub:#5a574f;--tx:#e8e6e1;--tx2:#a9a69e;--tx3:#8f8b83;--bp1:#d28e05;--bp2:#eb6263;--a:#338ced;--b:#e76624;--ok:#0aac23;
 --av:#f4d27a;--avf:#2a2415;--avb:#5c4a14;--okt:#8fe0a0;--okf:#14241a;--okb:#1f5a2c;--perigo:#f2a0a0;
 font-family:"Barlow",system-ui,sans-serif;font-variant-numeric:tabular-nums}
.pnsub{display:flex;flex-wrap:wrap;align-items:center;gap:4px;padding:8px 10px;margin-bottom:14px;
 border:1px solid var(--risca);border-radius:8px;background:var(--asf2)}
.pnsub button.t{font:700 15px "Barlow Condensed",system-ui,sans-serif;letter-spacing:.02em;background:none;
 border:1px solid transparent;color:var(--tx2);padding:6px 12px;border-radius:6px;cursor:pointer;position:relative}
.pnsub button.t.on{background:var(--pedra);color:var(--ptx)}
.pnsub button.t:hover:not(.on){border-color:var(--risca);color:var(--tx)}
.pnsub button.t .pend{position:absolute;top:2px;right:2px;width:8px;height:8px;border-radius:50%;background:var(--linha)}
.pnsub .dir{margin-left:auto;display:flex;gap:8px;align-items:center;font-size:12.5px;color:var(--tx3)}
#mxPn{color:var(--tx);font-size:14.5px;line-height:1.5}
#mxPn h2,#mxPn h3{font:700 19px/1.15 "Barlow Condensed",system-ui,sans-serif;margin:0 0 4px;color:var(--tx);
 text-transform:none;letter-spacing:0}
#mxPn p{margin:0 0 10px;color:var(--tx2)}
#mxPn .mut{color:var(--tx3);font-size:12.5px}
.pnbtn{font:700 13.5px "Barlow",system-ui,sans-serif;border-radius:6px;padding:6px 13px;cursor:pointer;
 border:1px solid var(--risca);background:var(--asf);color:var(--tx);white-space:nowrap}
.pnbtn:hover{border-color:var(--tx3)}
.pnbtn.pri{background:var(--linha);border-color:var(--linha);color:#1a1600}
.pnbtn.perigo{color:var(--perigo,#f2a0a0)}
.pnbtn:disabled{opacity:.5;cursor:default}
.pnbtn:focus-visible,.pnsub .t:focus-visible,#mxPn select:focus-visible,#mxPn a.pnlink:focus-visible,#mxPn .chips button:focus-visible{outline:2px solid var(--linha);outline-offset:2px}
#pnCorpo:focus{outline:none}
#mxPn select{font:14px "Barlow",system-ui,sans-serif;background:var(--asf);color:var(--tx);border:1px solid var(--risca);
 border-radius:6px;padding:5px 8px;min-width:0}
#mxPn a.pnlink{color:var(--linha);font-size:inherit;display:inline-block;padding:4px 2px;min-height:24px;text-underline-offset:3px}
#mxPn .aviso{display:flex;gap:12px;align-items:center;background:#2a2415;border:1px solid #5c4a14;border-radius:8px;
 padding:10px 14px;margin-bottom:16px;font-size:14px}
#mxPn .aviso b{color:#f4d27a}
#mxPn .aviso .pnbtn{margin-left:auto}
#mxPn .g3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
#mxPn .g2{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:16px;align-items:start}
#mxPn .pn{background:var(--asf2);border:1px solid var(--risca);border-radius:8px;padding:14px;min-width:0}
#mxPn .pn header{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:10px;gap:8px}
#mxPn .pn header b{font:700 22px "Barlow Condensed",system-ui,sans-serif}
#mxPn .pn header span{font-size:12px;color:var(--tx3);text-align:right}
#mxPn .marcos{display:flex;gap:12px;align-items:flex-end;position:relative;padding-bottom:12px}
#mxPn .marcos::after{content:"";position:absolute;left:-14px;right:-14px;bottom:0;height:6px;border-top:1px solid var(--risca);
 background:var(--asf) linear-gradient(90deg,var(--linha) 0 18px,transparent 18px 34px) 0 2px/34px 2px repeat-x}
#mxPn .borne{flex:1;background:var(--pedra);color:var(--ptx);border-radius:14px 14px 3px 3px;overflow:hidden;box-shadow:0 2px 6px #0008}
#mxPn .borne .cap{font:700 14px "Barlow Condensed",system-ui,sans-serif;letter-spacing:.06em;text-align:center;padding:3px 0;color:#16181b}
#mxPn .borne .w{font:700 34px/1 "Barlow Condensed",system-ui,sans-serif;text-align:center;padding:9px 0 0}
#mxPn .borne .w small{font-size:16px;font-weight:400}
#mxPn .borne .bpm{text-align:center;font-size:13px;color:var(--psub);padding:2px 0 7px}
#mxPn .borne .fx{font-size:11.5px;text-align:center;color:var(--psub);border-top:1px solid #d6cfc0;padding:4px 4px 6px}
#mxPn .borne .d{font-size:12px;text-align:center;padding:0 0 6px;font-weight:700}
#mxPn .ver{display:flex;gap:8px;align-items:flex-start;margin-top:10px;font-size:13px}
#mxPn .ver svg{flex:none;margin-top:2px}
#mxPn .zonas{display:grid;grid-template-columns:1fr 1fr 1fr;margin-top:12px;border-radius:5px;overflow:hidden;font-size:12px}
#mxPn .zonas div{padding:6px 8px;color:#fff}
#mxPn .zonas b{display:block;font:700 15px "Barlow Condensed",system-ui,sans-serif}
#mxPn table{border-collapse:collapse;width:100%;font-size:13px}
#mxPn th{font-weight:400;color:var(--tx3);text-align:left;padding:5px 7px;border-bottom:1px solid var(--risca);
 background:none;text-transform:none;letter-spacing:0;font-size:12.5px;position:static;cursor:default}
#mxPn td{padding:5px 7px;border-bottom:1px solid var(--risca)}
#mxPn tbody tr:hover td{background:#262a30}
#mxPn .n{text-align:right}
#mxPn tr.sel td{background:#262a30}
#mxPn .chips{display:flex;gap:6px;flex-wrap:wrap}
#mxPn .chips button{font:700 15px "Barlow Condensed",system-ui,sans-serif;background:var(--asf);border:1px solid var(--risca);
 color:var(--tx2);padding:5px 14px;border-radius:6px;cursor:pointer}
#mxPn .chips button.on{background:var(--pedra);color:var(--ptx);border-color:var(--pedra)}
#mxPn .row{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-bottom:14px}
#mxPn .leg{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--tx2);margin-top:6px}
#mxPn .leg i{display:inline-block;width:14px;height:3px;margin-right:5px;vertical-align:middle}
#mxPn .passos{display:flex;margin:8px 0 12px}
#mxPn .passo{flex:1;text-align:center;font-size:12px;color:var(--tx3);position:relative;padding-top:22px}
#mxPn .passo::before{content:"";position:absolute;top:6px;left:50%;width:12px;height:12px;margin-left:-6px;border-radius:50%;
 border:2px solid var(--risca);background:var(--asf)}
#mxPn .passo::after{content:"";position:absolute;top:11px;left:calc(50% + 8px);right:calc(-50% + 8px);height:2px;background:var(--risca)}
#mxPn .passo:last-child::after{display:none}
#mxPn .passo.f{color:var(--tx)}
#mxPn .passo.f::before{background:#0aac23;border-color:#0aac23}
#mxPn .passo.a{color:#f4d27a}
#mxPn .passo.a::before{border-color:var(--linha);background:var(--linha)}
#mxPn .passo b{display:block;font-weight:700}
#mxPn .vazio{border:1px dashed var(--risca);border-radius:8px;padding:18px;text-align:center;color:var(--tx2);font-size:14px}
#mxPn .it{display:flex;gap:12px;align-items:center;flex-wrap:wrap;background:var(--asf);border:1px solid var(--risca);
 border-radius:7px;padding:9px 12px;font-size:13.5px}
#mxPn .it .pnbtn{margin-left:auto}
#mxPn .tag{font-size:12px;font-weight:600;border-radius:4px;padding:0 6px}
#mxPn .dif{font:700 13px "Barlow",system-ui,sans-serif}
#mxPn .carrega{color:var(--tx3);font-size:13px;padding:18px 0}
/* aviso das acções: fixo, perto de onde se olha; em baixo no telemóvel */
#pnAviso{position:fixed;top:72px;right:20px;z-index:60;max-width:min(460px,calc(100vw - 40px));display:none;
 align-items:flex-start;gap:10px;padding:11px 12px 11px 14px;border-radius:8px;border:1px solid #2b2f35;background:#1e2125;
 color:#e8e6e1;font:14px/1.45 "Barlow",system-ui,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.45);
 opacity:0;transform:translateY(-6px);transition:opacity .18s ease-out,transform .22s cubic-bezier(.2,.8,.2,1)}
#pnAviso.on{display:flex;opacity:1;transform:none}
#pnAviso svg{flex:none;margin-top:2px}
#pnAviso .tx{flex:1;min-width:0}
#pnAviso.ok{background:#14261a;border-color:#1f5a2c}
#pnAviso.aviso{background:#2a2415;border-color:#5c4a14}
#pnAviso.erro{background:#2b1718;border-color:#6b2a2c}
#pnAviso.trab{color:#e8e6e1}
#pnAviso.pergunta{flex-wrap:wrap;border-color:#5c4a14}
#pnAviso.pergunta .tx{flex-basis:100%}
#pnAviso .bt{display:flex;gap:8px;margin-left:auto}
#pnAviso select{font:14px "Barlow",system-ui,sans-serif;background:#16181b;color:#e8e6e1;border:1px solid #2b2f35;border-radius:6px;padding:3px 6px;margin:0 4px}
#pnAviso .x{background:none;border:0;color:#a9a69e;cursor:pointer;padding:4px;margin:-2px -4px 0 0;min-width:24px;min-height:24px;border-radius:4px}
#pnAviso .x:hover{color:#e8e6e1}
#pnAviso button:focus-visible,#pnAviso select:focus-visible{outline:2px solid #f2c230;outline-offset:2px}
@media (max-width:640px){#pnAviso{top:auto;bottom:14px;left:12px;right:12px;max-width:none}}
.roda{animation:pnRoda .9s linear infinite}
@keyframes pnRoda{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){.roda{animation:none}#pnAviso{transition:none}}
/* botões durante e depois de uma acção */
.pnbtn{display:inline-flex;align-items:center;gap:6px}
.pnbtn.ocup{opacity:1;cursor:progress}
.pnbtn.feito{border-color:#1f5a2c;background:#14261a;color:#cfeed6}
.pnbtn.falhou{border-color:#6b2a2c;background:#2b1718;color:#f2c0c0}
#mxPn .agora{color:#cfeed6}
#pnTip{position:fixed;pointer-events:none;background:#ece6da;color:#1c1d1f;font:12px "Barlow",system-ui,sans-serif;
 padding:5px 8px;border-radius:5px;box-shadow:0 3px 10px #000a;display:none;white-space:nowrap;z-index:50}
#mxPn .graf{width:100%;display:block;touch-action:pan-y}
#mxPn .graf [data-pega]:focus-visible line{stroke:#fff}
#mxPn .pncan{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px}
#mxPn .canal{display:inline-flex;align-items:center;gap:7px;font:13.5px "Barlow",system-ui,sans-serif;background:var(--asf);
 border:1px solid var(--risca);border-radius:999px;padding:5px 12px 5px 9px;cursor:pointer;color:var(--tx2);min-height:32px}
#mxPn .canal i{width:11px;height:11px;border-radius:50%;border:2px solid currentColor;flex:none}
#mxPn .canal.on{color:var(--tx);border-color:#4a4f57}
#mxPn .canal.on i{background:var(--c);border-color:var(--c)}
#mxPn .canal:focus-visible{outline:2px solid var(--linha);outline-offset:2px}
#mxPn .tag.inval{color:#f4d27a;border:1px solid #5c4a14}
#mxPn .corte{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;background:var(--asf);border:1px solid var(--risca);
 border-radius:8px;padding:9px 12px;margin-bottom:10px;font-size:14px}
#mxPn .corte b{font:700 18px "Barlow Condensed",system-ui,sans-serif}
#mxPn .corte .dir{margin-left:auto;display:flex;gap:6px;flex-wrap:wrap}
#mxPn .qual{display:flex;gap:6px;flex-wrap:wrap}
#mxPn .qual span{font-size:12.5px;border-radius:5px;padding:3px 9px;background:var(--asf);border:1px solid var(--risca);color:var(--tx2)}
#mxPn .qual span.mau{border-color:#5c2626;color:#f2a0a0}
#mxPn .zc{display:inline-block;font:700 12px "Barlow",system-ui,sans-serif;border-radius:4px;padding:1px 7px;color:#fff}
#mxPn .aviso.bom{background:#14241a;border-color:#1f5a2c}
#mxPn .aviso.bom b{color:#8fe0a0}
#mxPn .aviso.mau{background:#2a1a1a;border-color:#5c2626}
#mxPn .aviso.neutro{background:var(--asf);border-color:var(--risca)}#mxPn .aviso.neutro b{color:var(--tx)}
#mxPn .aviso.mau b{color:#f2a0a0}
#mxPn .voto{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;padding:8px 0;border-bottom:1px solid var(--risca)}
#mxPn .voto:last-child{border-bottom:0}
#mxPn .voto .res{font:700 17px "Barlow Condensed",system-ui,sans-serif;text-align:right}
#mxPn .grande{font:700 34px/1 "Barlow Condensed",system-ui,sans-serif;margin:6px 0 6px;color:var(--tx)}
#mxPn .wr{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 10px;background:var(--asf);border:1px solid var(--risca);border-radius:6px;padding:8px 10px;margin-bottom:8px}
#mxPn .wr b{font:700 20px "Barlow Condensed",system-ui,sans-serif;white-space:nowrap}
#mxPn .zona{background:var(--asf)}
#mxPn .zona header b{font-size:20px}
#mxPn .g2.igual{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
/* veredicto em faixa: a cor diz o estado, o texto diz o porquê */
#mxPn .selo{display:flex;gap:10px;align-items:flex-start;margin-top:12px;padding:10px 12px;border-radius:7px;border:1px solid var(--risca);background:var(--asf);font-size:13px}
#mxPn .selo svg{flex:none;margin-top:3px}
#mxPn .selo b{display:block;font:700 18px/1.15 "Barlow Condensed",system-ui,sans-serif;margin-bottom:2px}
#mxPn .selo.ok{background:var(--okf);border-color:var(--okb)}#mxPn .selo.ok b{color:var(--okt)}
#mxPn .selo.esp{background:var(--avf);border-color:var(--avb)}#mxPn .selo.esp b{color:var(--av)}
#mxPn .selo.no{background:#2a1a1a;border-color:#5c2626}#mxPn .selo.no b{color:var(--perigo)}
#mxPn .selo .mut{color:#c9c5bc;font-size:13px}
/* borne fora da faixa aprovada */
#mxPn .borne.fora{box-shadow:0 0 0 3px var(--av),0 2px 6px #0008}
#mxPn .borne .fx.fora{color:#6b4700;font-weight:700}
#mxPn .borne.padrao .w{color:#8a857a}
#mxPn .borne .w .sub{display:block;font:400 12px "Barlow",system-ui,sans-serif;color:var(--psub);margin-top:2px}
/* confiança: pontos cheios, não cor */
#mxPn .marcos.al{align-items:stretch}#mxPn .marcos.al .borne{display:flex;flex-direction:column}#mxPn .marcos.al .fx{margin-top:auto}
#mxPn .conf{display:inline-flex;align-items:center;gap:4px;font:600 12.5px "Barlow",system-ui,sans-serif;color:inherit}
#mxPn .conf i{width:7px;height:7px;border-radius:50%;border:1.5px solid currentColor;display:inline-block}
#mxPn .conf i.c{background:currentColor}
#mxPn .pn>p.mut,#mxPn .pn>.row+p.mut{max-width:82ch}
#mxPn .ctl{display:flex;gap:10px 18px;align-items:center;flex-wrap:wrap;margin:8px 0 4px}
#mxPn .ctl label{font-size:12.5px;color:var(--tx3);display:flex;gap:6px;align-items:center}
#mxPn .barra{display:grid;grid-template-columns:110px minmax(0,1fr) 48px;gap:10px;align-items:center;margin:5px 0;font-size:13.5px}
#mxPn .barra div{background:var(--asf);border-radius:3px;height:12px}
#mxPn .barra i{display:block;height:12px;border-radius:3px}
#mxPn .pndet2{margin-top:12px;border-top:1px solid var(--risca);padding-top:8px}
#mxPn .pndet2>summary{cursor:pointer;font:700 16px "Barlow Condensed",system-ui,sans-serif;color:var(--tx);padding:4px 0}
@media (max-width:1000px){#mxPn .g3,#mxPn .g2,#mxPn .g2.igual{grid-template-columns:1fr}}
"""

PAINEL_SUBTABS = r"""
  <div class="pnsub" role="tablist" id="pnTabs">
    <button class="t on" data-t="limiares" role="tab" aria-controls="pnCorpo" aria-selected="true" onclick="pnMostrar('limiares')">Limiares</button>
    <button class="t" data-t="sessao" role="tab" aria-controls="pnCorpo" tabindex="-1" aria-selected="false" onclick="pnMostrar('sessao')">Sessão</button>
    <button class="t" data-t="comparar" role="tab" aria-controls="pnCorpo" tabindex="-1" aria-selected="false" onclick="pnMostrar('comparar')">Comparar testes</button>
    <button class="t" data-t="verificacao" role="tab" aria-controls="pnCorpo" tabindex="-1" aria-selected="false" onclick="pnMostrar('verificacao')">Verificação VST</button>
    <button class="t" data-t="perfil" role="tab" aria-controls="pnCorpo" tabindex="-1" aria-selected="false" onclick="pnMostrar('perfil')">Perfil e limitador</button>
    <button class="t" data-t="dfa" role="tab" aria-controls="pnCorpo" tabindex="-1" aria-selected="false" onclick="pnMostrar('dfa')">DFA-α1</button>
    <div class="dir" id="pnDir"></div>
  </div>
  <div id="mxPn"><div id="pnCorpo" role="tabpanel" tabindex="-1"><p class="carrega">a carregar os testes…</p></div></div>
  <div id="pnTip"></div>
  <div id="pnAviso" aria-live="polite"></div>
"""

PAINEL_JS = r"""
// ══ Painel Moxy ═══════════════════════════════════════════════════════════
const PN={tab:'limiares',mod:null,A:null,B:null,sessoes:null,testes:{},pedidos:{},
 vstLista:[],pares:[],vst:{},vstPedidos:{},ocup:{},feito:{},vstAgora:{},pronto:false,
 dados:{},dadosPed:{},sesId:null,corte:{},on:{sessao:['smo2','heartrate'],vst:['smo2','heartrate']},xcanal:'smo2',cmpK:'smo2',derK:'smo2',plano:{}};
// cores do painel: as variáveis CSS de .pnsub/#mxPn são a fonte
const PN_COR=(function(){const cs=getComputedStyle(document.getElementById('pnTabs')),v=(k,f)=>(cs.getPropertyValue(k).trim()||f);
 return {bp1:v('--bp1','#d28e05'),bp2:v('--bp2','#eb6263'),smo2:v('--a','#338ced'),fc:v('--b','#e76624'),ok:v('--ok','#0aac23'),tx2:v('--tx2','#a9a69e')}})();
const PN_MODS_ORDEM=['Bike','Row','Ski','Run'];
function pnDd(s){return s?s.slice(8,10)+'-'+s.slice(5,7)+'-'+s.slice(0,4):'—'}
function pnR(v){return v==null||isNaN(v)?'—':Math.round(v)}
function pnEsc(s){return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function pnMods(){const ms=[...new Set((PN.sessoes||[]).map(s=>s.modalidade).filter(Boolean))];
 return ms.sort((a,b)=>(PN_MODS_ORDEM.indexOf(a)+99)%99-(PN_MODS_ORDEM.indexOf(b)+99)%99)}
function pnSessoesMod(m){return (PN.sessoes||[]).filter(s=>s.modalidade===m)}
function pnTeste(id){return PN.testes[id]||null}
function pnUltimo(m){return (pnSessoesMod(m)[0]||{}).id}
const PN_ICON={
 ok:'<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="none" stroke="#0aac23" stroke-width="1.6"/><path d="M4.5 8.3l2.2 2.2 4.6-4.8" fill="none" stroke="#0aac23" stroke-width="1.8" stroke-linecap="round"/></svg>',
 no:'<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="none" stroke="#eb6263" stroke-width="1.6"/><path d="M5.5 5.5l5 5M10.5 5.5l-5 5" stroke="#eb6263" stroke-width="1.8" stroke-linecap="round"/></svg>',
 esp:'<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="none" stroke="#d28e05" stroke-width="1.6"/><path d="M8 4.5V8l2.4 1.6" fill="none" stroke="#d28e05" stroke-width="1.8" stroke-linecap="round"/></svg>'};
function pnCor(k){return k==='ok'?PN_COR.ok:(k==='no'?PN_COR.bp2:'#f4d27a')}

// ── dados (só leitura) ────────────────────────────────────────────────────
function pnLer(r){return r.text().then(function(t){try{return JSON.parse(t)}catch(_){throw new Error(r.ok?'resposta inválida do servidor':'falha no servidor ('+r.status+')')}})}
function pnJson(u,o){return fetch(u,o).then(pnLer)}
function pnPost(u,b){return pnJson(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b||{})})}
function pnIniciar(){
 if(PN.sessoes) return Promise.resolve();
 return Promise.all([
  pnJson('/api/moxy/sessoes').then(d=>{PN.sessoes=(d.sessoes||d||[]).slice().sort((a,b)=>(b.data||'').localeCompare(a.data||''))}),
  pnJson('/api/moxy/vst/lista').then(d=>{PN.vstLista=d.actividades||[]}).catch(()=>{PN.vstLista=[]}),
  pnCarregarPares(),
 ]).then(()=>{PN.mod=PN.mod||pnMods()[0]||null;PN.pronto=true;
  // os 3 testes mais recentes (um por modalidade) primeiro: é o que os Limiares mostram
  return Promise.all(pnMods().map(m=>pnCarregarTeste(pnUltimo(m))));
 });
}
function pnCarregarPares(){return pnJson('/api/moxy/vst/conjuntos_salvos').then(d=>{PN.pares=d.conjuntos||[]}).catch(()=>{PN.pares=[]})}
function pnCarregarTeste(id){
 if(!id) return Promise.resolve(null);
 if(PN.testes[id]) return Promise.resolve(PN.testes[id]);
 if(PN.pedidos[id]) return PN.pedidos[id];
 const s=(PN.sessoes||[]).find(x=>x.id===id)||{};
 PN.pedidos[id]=pnJson('/api/moxy/painel/teste/'+encodeURIComponent(id)).then(function(d){
  const t=pnAdaptar(s,d); PN.testes[id]=t; delete PN.pedidos[id]; pnAgendar(); return t;
 }).catch(function(e){delete PN.pedidos[id]; PN.testes[id]={id:id,data:s.data,mod:s.modalidade,erro:e.message,blocos:[]}; pnAgendar(); return PN.testes[id];});
 return PN.pedidos[id];
}
// carrega vários testes, 3 de cada vez, e redesenha à medida que chegam
function pnCarregarVarios(ids){
 const fila=ids.filter(id=>!PN.testes[id]);let i=0;
 function prox(){if(i>=fila.length) return Promise.resolve();const id=fila[i++];return pnCarregarTeste(id).then(prox)}
 return Promise.all([prox(),prox(),prox()]);
}
function pnAdaptar(s,d){
 const ok=d&&d.status==='ok';
 const t={id:s.id||(d&&d.activity_id),data:s.data,nome:s.nome,mod:s.modalidade||(d&&d.modalidade),ok:ok,
  erro:ok?null:((d&&(d.mensagem||d.status))||'sem resposta'),blocos:[],est:[]};
 if(!ok) return t;
 t.bp1=[d.bp1.w,d.bp1.bpm]; t.bp2=[d.bp2.w,d.bp2.bpm]; t.consenso=!!d.consenso_ok; t.escada=d.escada;
 t.blocos=(d.blocos||[]).map(b=>[b.w==null?null:Math.round(b.w),b.smo2,b.bpm==null?null:Math.round(b.bpm),b.rpe,b.dfa]);
 t.est=(d.estimativas||[]).map(e=>[e.limiar,(e.sinal||'')+' · '+String(e.metodo||'').replace(' (último minuto)',''),e.w==null?null:Math.round(e.w),e.bpm,e.descartado,e.motivo]);
 t.hrvt1=[d.hrvt1c.w,d.hrvt1c.bpm]; t.hrvt1s=[d.hrvt1s.w,d.hrvt1s.bpm];
 t.rede=[(d.rede||{}).sistema,(d.rede||{}).leitura]; t.ctrl=(d.rede||{}).controlo_pct||{};
 t.peikon=d.peikon||[]; t.perfil=d.perfil; t.mlss=d.mlss_w; t.gravado=d.gravado; t.versao=d.versao_analise;
 t.corte=d.corte; t.faixa=d.faixa; t.sintese=d.sintese; t.cinco=d.cinco; t.dmax=d.dmax;
 return t;
}
function pnCarregarVst(vid){
 if(PN.vst[vid]) return Promise.resolve(PN.vst[vid]);
 if(PN.vstPedidos[vid]) return PN.vstPedidos[vid];
 PN.vstPedidos[vid]=pnJson('/api/moxy/painel/vst/'+encodeURIComponent(vid)).then(function(d){
  PN.vst[vid]=d; delete PN.vstPedidos[vid]; pnAgendar(); return d;
 }).catch(function(e){PN.vst[vid]={status:'erro',mensagem:e.message}; delete PN.vstPedidos[vid]; pnAgendar();});
 return PN.vstPedidos[vid];
}
let PN_RAF=null;
function pnAgendar(){if(PN_RAF) return; PN_RAF=requestAnimationFrame(function(){PN_RAF=null; pnRender();})}

// ── estado da VST de cada modalidade, para o teste mais recente ──────────
function pnVstDaMod(m){return PN.vstLista.filter(v=>pnModDe(v.type)===m).sort((a,b)=>(b.date||'').localeCompare(a.date||''))}
function pnModDe(tipo){const t=String(tipo||'').toLowerCase();
 if(/ski|nordic/.test(t)) return 'Ski'; if(/row/.test(t)) return 'Row'; if(/ride|bike|cycl/.test(t)) return 'Bike'; if(/run/.test(t)) return 'Run';
 return tipo}
function pnParDaVst(vid){return PN.pares.find(p=>p.vst_activity_id===vid)||null}
// Proposta: o último teste Moxy da mesma modalidade feito ATÉ ao dia da VST
function pnPropostaPara(v){const m=pnModDe(v.type);return pnSessoesMod(m).find(s=>(s.data||'')<=(v.date||''))||null}
function pnEstadoMod(m){
 const ult=pnSessoesMod(m)[0]; if(!ult) return {k:'sem'};
 const vsts=pnVstDaMod(m);
 const par=PN.pares.find(p=>p.moxy_activity_id===ult.id);
 if(par){const v=vsts.find(x=>x.id===par.vst_activity_id)||{id:par.vst_activity_id,date:null};
  return {k:par.analisado_em?'salvo':'emparelhado',vst:v,par:par,teste:ult}}
 const livre=vsts.find(v=>!pnParDaVst(v.id)&&(v.date||'')>=(ult.data||''));
 if(livre) return {k:'novo',vst:livre,teste:ult,proposta:pnPropostaPara(livre)};
 const antiga=vsts.find(v=>pnParDaVst(v.id));
 if(antiga){const p=pnParDaVst(antiga.id);const ta=(PN.sessoes||[]).find(s=>s.id===p.moxy_activity_id);
  return {k:'antiga',vst:antiga,par:p,teste:ult,testeVst:ta}}
 return {k:'falta',teste:ult};
}
// Veredicto: blocos abaixo do BP2 devem estabilizar e os do BP2 devem
// derivar. O servidor decide cada bloco pela maioria dos sinais que informam
// esta VST (b.estavel). Usa o grupo que marcaste no RPE da VST; sem grupo,
// compara a potência com o BP2.
const PN_MLSS_MARGEM=10;
function pnVeredicto(t,dv){
 if(!t||!t.ok||!dv||dv.status!=='ok') return null;
 const bp2=t.bp2[0]; const bl=(dv.blocos||[]).filter(b=>b.estavel!=null);
 const abaixo=bl.filter(b=>b.grupo?b.grupo==='bp1':(b.w<bp2-3)), acima=bl.filter(b=>b.grupo?b.grupo==='bp2':(b.w>=bp2-3));
 const est=abaixo.filter(b=>b.estavel).length, des=acima.filter(b=>!b.estavel).length;
 const sn=dv.sinais||{},nm={smo2:'SmO2',fc:'FC',fr:'fR'},inf=Object.keys(nm).filter(k=>(sn[k]||{}).informa),fora=Object.keys(nm).filter(k=>sn[k]&&!sn[k].informa);
 const porRpe=bl.some(b=>b.grupo);
 const txt=(porRpe?'pelo grupo que marcaste no RPE: ':'pela potência: ')+'abaixo do BP2 '+(est===abaixo.length?'estabiliza':'estabilizam')+' '+est+'/'+abaixo.length+' blocos; no BP2 derivam '+des+'/'+acima.length+' · pela maioria de '+(inf.map(k=>nm[k]).join(', ')||'nenhum sinal')+(fora.length?' ('+fora.map(k=>nm[k]).join(', ')+' não '+(fora.length>1?'informam':'informa')+' esta VST)':'');
 const ml=dv.mlss||{};
 const mlTxt=ml.ok&&ml.mlss_estimado?(' · MLSS desta VST ≈ '+pnR(ml.mlss_estimado)+' W'):(ml.limite_superior?' · MLSS abaixo de '+pnR(ml.limite_superior)+' W':'');
 // a MLSS da própria VST abaixo do BP2 (mais de PN_MLSS_MARGEM W) tira o «Confirma»
 const gap=ml.ok&&ml.mlss_estimado?bp2-ml.mlss_estimado:(ml.limite_superior?bp2-ml.limite_superior:null);
 if(abaixo.length&&est===abaixo.length&&acima.length&&des>=Math.ceil(acima.length*2/3)){
  if(gap!=null&&gap>PN_MLSS_MARGEM) return {k:'esp',txt:'A confirmar: o BP2 de '+pnR(bp2)+' W',sub:'A MLSS desta VST fica '+(ml.ok?pnR(gap)+' W abaixo do BP2 (≈ '+pnR(ml.mlss_estimado)+' W)':'pelo menos '+pnR(gap)+' W abaixo do BP2 (abaixo de '+pnR(ml.limite_superior)+' W)')+', embora os sinais confirmem. '+txt.charAt(0).toUpperCase()+txt.slice(1)+'.'};
  return {k:'ok',txt:'Confirma o BP2 de '+pnR(bp2)+' W',sub:txt+mlTxt};}
 if(abaixo.length&&est<abaixo.length/2) return {k:'no',txt:'Não confirma o BP2 de '+pnR(bp2)+' W',sub:txt+' — o BP2 real está mais baixo'+mlTxt};
 return {k:'esp',txt:'Inconclusivo para o BP2 de '+pnR(bp2)+' W',sub:txt+mlTxt};
}

// ── sub-abas ──────────────────────────────────────────────────────────────
function pnMostrar(nome){
 PN.tab=nome; if(!Object.keys(PN.ocup).length) pnMsg('');
 document.querySelectorAll('#pnTabs .t').forEach(b=>{const on=b.dataset.t===nome;b.classList.toggle('on',on);b.setAttribute('aria-selected',on);b.tabIndex=on?0:-1});
 if(!PN.pronto){document.getElementById('pnCorpo').innerHTML='<p class="carrega">a carregar os testes…</p>';
  pnIniciar().then(pnRender).catch(e=>{document.getElementById('pnCorpo').innerHTML='<p class="carrega">erro a carregar: '+pnEsc(e.message)+'</p>'});return}
 pnRender();
}
function pnDir(h){const d=document.getElementById('pnDir'); if(d) d.innerHTML=h}
function pnRender(){
 if(!PN.pronto) return;
 const c=document.getElementById('pnCorpo'); if(!c) return;
 const pend=pnMods().some(m=>pnEstadoMod(m).k==='novo');
 const bv=document.querySelector('#pnTabs .t[data-t="verificacao"]');
 if(bv) bv.innerHTML='Verificação VST'+(pend?'<span class="pend" title="há uma VST por emparelhar"></span>':'');
 pnDir(PN.tab==='limiares'?'<span style="white-space:nowrap">versão '+pnEsc(pnVersao())+'</span> <button class="pnbtn" data-acao="recalc" onclick="pnRecalcular()" title="lê de novo os dados e recalcula; não grava nada">Recalcular (sem gravar)</button><button class="pnbtn'+(pnPorGravar()?' pri':'')+'" data-acao="todas" onclick="pnGravarTodas()" title="'+(pnPorGravar()?pnPorGravar()+' teste(s) mais recente(s) por gravar nesta versão':'os testes mais recentes já estão gravados nesta versão')+'">Gravar todas</button>':'');
 const v={limiares:pnVLim,sessao:pnVSes,comparar:pnVCmp,verificacao:pnVVst,perfil:pnVPer,dfa:pnVDfa}[PN.tab];
 if(!v) return;
 // o foco volta ao mesmo controlo depois de redesenhar
 const fa=document.activeElement,ds=fa&&fa.dataset||{};
 const foco=ds.acao?'[data-acao="'+ds.acao+'"]':ds.canal?'[data-canal="'+ds.canal+'"][data-vista="'+ds.vista+'"]':ds.m?'[data-m="'+ds.m+'"]':(fa&&fa.id&&c.contains(fa)?'#'+fa.id:null);
 const y=window.scrollY; c.innerHTML=v(); window.scrollTo(0,y);
 c.querySelectorAll('[data-m]').forEach(b=>b.onclick=()=>{PN.mod=b.dataset.m;PN.A=null;PN.B=null;PN.sesId=null;pnRender()});
 c.querySelectorAll('[data-canal]').forEach(b=>b.onclick=()=>{const L=PN.on[b.dataset.vista],k=b.dataset.canal,i=L.indexOf(k);if(i>=0)L.splice(i,1);else L.push(k);pnRender()});
 c.querySelectorAll('[data-ir]').forEach(a=>a.onclick=e=>{e.preventDefault();PN.mod=a.dataset.mod||PN.mod;PN.A=null;PN.B=a.dataset.b||null;pnMostrar(a.dataset.ir)});
 if(PN.tab==='limiares'){pnMods().forEach(pnGrafRpe);const t=pnTeste(pnUltimo(PN.mod));if(t&&t.ok)pnGrafDegraus('pnGl',[{t:t,c:PN_COR.smo2,lab:pnDd(t.data)}],[[t.bp1[0],'BP1',PN_COR.bp1],[t.bp2[0],'BP2',PN_COR.bp2]])}
 if(PN.tab==='comparar') pnPosCmp();
 if(PN.tab==='sessao') pnPosSes();
 if(PN.tab==='verificacao') pnPosVst();
 if(PN.tab==='perfil') pnGrafLimitador();
 if(PN.tab==='dfa') pnPosDfa();
 pnBotoes();
 if(foco){const f=document.querySelector(foco);if(f)f.focus({preventScroll:true})}
}
function pnPorGravar(){return pnMods().filter(m=>{const t=pnTeste(pnUltimo(m));return t&&t.ok&&t.consenso&&!(t.gravado&&t.gravado.actual)}).length}
function pnVersao(){const t=pnTeste(pnUltimo(PN.mod));if(t&&t.versao)PN.versao=t.versao;return PN.versao||''}
function pnChips(){return '<div class="chips">'+pnMods().map(m=>'<button class="'+(m===PN.mod?'on':'')+'" data-m="'+m+'" aria-pressed="'+(m===PN.mod)+'">'+m+'</button>').join('')+'</div>'}
function pnBorne(lbl,w,bpm,fx,extra){const fora=fx&&w!=null&&(w<fx[0]-0.5||w>fx[1]+0.5);
 return '<div class="borne'+(fora?' fora':'')+'"><div class="cap" style="background:'+(lbl==='BP1'?PN_COR.bp1:PN_COR.bp2)+'">'+lbl+'</div><div class="w">'+pnR(w)+'<small> W</small></div><div class="bpm">'+(bpm==null?'sem FC':pnR(bpm)+' bpm')+'</div>'+(extra||'')+(fx?'<div class="fx'+(fora?' fora':'')+'">'+(fora?'fora da faixa '+fx[0]+'–'+fx[1]+' W':'faixa '+fx[0]+'–'+fx[1]+' W')+'</div>':'')+'</div>'}
function pnFaixa(t,i){const f=t&&t.faixa;const x=f&&f[i?'bp2_w':'bp1_w'];return Array.isArray(x)?x:null}
function pnGravadoTxt(t){const g=t.gravado;
 if(!g) return 'ainda não gravado';
 if(g.erro) return 'não foi possível ler o que está gravado';
 const em=g.em?' a '+pnDd(String(g.em).slice(0,10)):'';
 if(g.actual) return 'gravado'+em;
 const igual=g.bp1_w!=null&&Math.abs(g.bp1_w-t.bp1[0])<1&&Math.abs(g.bp2_w-t.bp2[0])<1;
 return 'gravado numa versão antiga ('+pnEsc(g.versao)+')'+em+(g.bp1_w==null?'':igual?': os valores são os mesmos':': '+pnR(g.bp1_w)+'/'+pnR(g.bp2_w)+' W → agora '+pnR(t.bp1[0])+'/'+pnR(t.bp2[0])+' W')}

// ── Limiares ──────────────────────────────────────────────────────────────
function pnVLim(){
 const mods=pnMods(); if(!mods.length) return '<div class="vazio">Ainda não há sessões com a tag Moxy.</div>';
 let h='';
 const novas=mods.filter(m=>pnEstadoMod(m).k==='novo');
 if(novas.length) h+='<div class="aviso">'+PN_ICON.esp+'<span><b>'+(novas.length===1?'1 VST nova por emparelhar':novas.length+' VST novas por emparelhar')+'</b> ('+novas.join(', ')+'). Cada uma já tem o teste Moxy proposto.</span><a href="#" class="pnbtn pri" data-ir="verificacao">Ver e emparelhar</a></div>';
 h+='<div class="g3">'+mods.map(pnCartao).join('')+'</div>';
 h+=pnRpeBloco();
 const t=pnTeste(pnUltimo(PN.mod));
 h+='<div class="g2" style="margin-top:18px"><div class="pn"><div class="row" style="margin-bottom:6px"><h2 style="margin:0">SmO2 no último minuto de cada degrau</h2>'+pnChips()+'</div>'
  +(t&&t.ok?'<svg id="pnGl" viewBox="0 0 660 260" width="100%" role="img" aria-label="SmO2 por degrau"></svg><div class="leg"><span><i style="background:#338ced"></i>SmO2 (%)</span><span><i style="background:#3a3f46;height:8px"></i>potência de cada degrau</span><span><i style="background:#d28e05"></i>BP1</span><span><i style="background:#eb6263"></i>BP2</span></div>':'<p class="carrega">a calcular…</p>')
  +'</div><div class="pn"><h2>Como se chegou ao BP1 e ao BP2 ('+pnEsc(PN.mod)+')</h2><p class="mut">Métodos por bloco, último minuto. Riscados: ficam fora da mediana.</p>'+(t&&t.ok?pnTabMetodos(t):'')+'</div></div>';
 return h;
}
function pnCartao(m){
 const id=pnUltimo(m), t=pnTeste(id), e=pnEstadoMod(m);
 if(!t) return '<section class="pn"><header><b>'+m+'</b><span>a calcular…</span></header><p class="carrega">a ler o teste mais recente…</p></section>';
 if(!t.ok||!t.consenso) return '<section class="pn"><header><b>'+m+'</b><span>teste de '+pnDd(t.data)+'</span></header><div class="vazio">'+(t.ok?'Sem consenso de BP1/BP2 neste teste.':'Não foi possível calcular: '+pnEsc(t.erro))+'<br><a href="#" class="pnlink" data-ir="sessao">abrir a sessão</a></div></section>';
 const v=pnTxtVst(m,e);
 return '<section class="pn"><header><b>'+m+'</b><span>teste de '+pnDd(t.data)+'</span></header>'
  +'<div class="marcos">'+pnBorne('BP1',t.bp1[0],t.bp1[1],pnFaixa(t,0))+pnBorne('BP2',t.bp2[0],t.bp2[1],pnFaixa(t,1))+'</div>'
  +pnSelo(v)
  +'<div class="zonas"><div style="background:#0f6b1e"><b>&lt; '+pnR(t.bp1[0])+' W</b>Z1'+(t.bp1[1]?' · &lt; '+pnR(t.bp1[1]):'')+'</div><div style="background:#8a5d03"><b>'+pnR(t.bp1[0])+'–'+pnR(t.bp2[0])+' W</b>Z2'+(t.bp1[1]&&t.bp2[1]?' · '+pnR(t.bp1[1])+'–'+pnR(t.bp2[1]):'')+'</div><div style="background:#9c3a3b"><b>&gt; '+pnR(t.bp2[0])+' W</b>Z3'+(t.bp2[1]?' · &gt; '+pnR(t.bp2[1]):'')+'</div></div>'
  +'<p class="mut" style="margin:8px 0 0">'+pnDifTxt(m)+' <a href="#" class="pnlink" data-ir="comparar" data-mod="'+m+'">Comparar ▸</a></p>'
  +'<p class="mut" style="margin:4px 0 0">'+pnGravadoTxt(t)+'</p></section>';
}
function pnSelo(v){const k=v.k==='ok'?'ok':(v.k==='no'?'no':'esp');return '<div class="selo '+k+'">'+PN_ICON[k]+'<span><b>'+v.txt+'</b><span class="mut">'+v.sub+'</span></span></div>'}
function pnTxtVst(m,e){
 const t=e.teste;
 if(e.k==='falta') return {k:'esp',txt:'Por confirmar — falta a VST',sub:'Faz a VST com a tag VST e ela aparece aqui para emparelhar.'};
 if(e.k==='novo') return {k:'esp',txt:'VST de '+pnDd(e.vst.date)+' por emparelhar',sub:'Proposta: o teste de '+pnDd((e.proposta||{}).data)+'.'};
 if(e.k==='antiga') return {k:'esp',txt:'Por confirmar — a VST de '+pnDd(e.vst.date)+' confirmou outro teste',sub:'Essa VST está ligada ao teste de '+pnDd((e.testeVst||{}).data)+', não a este.'};
 const dv=PN.vst[e.vst.id]; if(!dv){pnCarregarVst(e.vst.id);return {k:'esp',txt:'VST de '+pnDd(e.vst.date)+' emparelhada',sub:'a ler os blocos da VST…'}}
 const vd=pnVeredicto(pnTeste(t.id),dv); if(!vd) return {k:'esp',txt:'VST de '+pnDd(e.vst.date)+' emparelhada',sub:pnEsc(dv.mensagem||'sem blocos utilizáveis')};
 return {k:vd.k,txt:vd.txt+' (VST de '+pnDd(e.vst.date)+')',sub:vd.sub+(e.k==='salvo'?'':' · verificação ainda não gravada')};
}
function pnDifTxt(m){const ts=pnSessoesMod(m).map(s=>pnTeste(s.id)).filter(t=>t&&t.ok&&t.consenso);
 if(ts.length<2) return pnSessoesMod(m).length>1?'Os testes anteriores estão em Comparar.':'Primeiro teste desta modalidade.';
 const a=ts[1],b=ts[0];const d1=b.bp1[0]-a.bp1[0],d2=b.bp2[0]-a.bp2[0];
 const c=x=>'<span class="dif" style="color:'+(x>=0?'var(--okt)':'var(--av)')+'">'+(x>=0?'+':'')+pnR(x)+' W</span>';
 return 'Desde '+pnDd(a.data)+': BP1 '+c(d1)+', BP2 '+c(d2)+'.'}
function pnTabMetodos(t){const L=t.est||[];if(!L.length)return '<div class="vazio">Sem estimativas por bloco neste teste.</div>';
 return '<table><thead><tr><th></th><th>Método</th><th class="n">W</th><th class="n">bpm</th></tr></thead><tbody>'+L.map(e=>'<tr style="'+(e[4]?'color:#8f8b83;text-decoration:line-through':'')+'"><td style="color:'+(e[0]==='BP1'?PN_COR.bp1:PN_COR.bp2)+';font-weight:700">'+e[0]+'</td><td>'+pnEsc(e[1])+(e[5]?'<div style="text-decoration:none;display:inline-block;font-size:12px">'+pnEsc(e[5])+'</div>':'')+'</td><td class="n">'+pnR(e[2])+'</td><td class="n">'+pnR(e[3])+'</td></tr>').join('')
 +'<tr style="font-weight:700"><td></td><td>Gravado (mediana)</td><td class="n">'+pnR(t.bp1[0])+' / '+pnR(t.bp2[0])+'</td><td class="n">'+pnR(t.bp1[1])+' / '+pnR(t.bp2[1])+'</td></tr></tbody></table>'}

// ── gráficos (SVG, com tooltip) ──────────────────────────────────────────
function pnLigarTip(root){const tip=document.getElementById('pnTip');if(!root||!tip)return;
 root.querySelectorAll('[data-tip]').forEach(el=>{el.addEventListener('mousemove',e=>{tip.style.display='block';tip.style.left=(e.clientX+12)+'px';tip.style.top=(e.clientY-28)+'px';tip.textContent=el.dataset.tip});el.addEventListener('mouseleave',()=>tip.style.display='none')})}
// Pontos {w,v} de um teste para a métrica k: das colunas do degrau, ou da
// série (último minuto do bloco) quando a métrica não tem coluna. null = a ler.
function pnPontosDegrau(t,k){
 if(k in PN_COL_DEGRAU)return t.blocos.filter(b=>b[0]!=null&&b[PN_COL_DEGRAU[k]]!=null).map(b=>({w:b[0],v:b[PN_COL_DEGRAU[k]]}));
 const dt=PN.dados[t.id];if(!dt){pnCarregarDados(t.id);return null}
 if(dt.erro||(dt.inval||[]).includes(k))return [];
 return pnDegraus(t,dt,[-1e9,1e9]).map(x=>({w:x.b[0],v:x.bl?pnMedia(dt.serie,k,x.bl.t1-60,x.bl.t1):null})).filter(p=>p.w!=null&&p.v!=null);
}
// Escala Y com passos redondos. RPE fica em 0–10, de 2 em 2.
function pnEscalaY(vs,k){let a=Math.min(...vs),b=Math.max(...vs);
 if(k==='rpe'){a=Math.max(0,Math.floor(a/2)*2);b=Math.min(10,Math.ceil(b/2)*2);if(b-a<4)b=Math.min(10,a+4);return {y0:a,y1:b,yt:pnPassos(a,b,(b-a)/2)}}
 const r=(b-a)||1,e=Math.pow(10,Math.floor(Math.log10(r/4))),st=[1,2,2.5,5,10].map(m=>m*e).find(x=>r/x<=4)||10*e;
 a=Math.floor(a/st)*st;b=Math.ceil(b/st)*st;if(a===b)b=a+st;return {y0:a,y1:b,yt:pnPassos(a,b,Math.round((b-a)/st))}}
// series: [{t,c,lab}]; bps: [[w,rótulo,cor,tracejado]]; k: métrica do eixo Y
function pnChipsMet(id,cur){return '<div class="chips" id="'+id+'" role="group" aria-label="Métrica no eixo Y">'+['smo2','heartrate','respiration','dfa_a1','rpe'].map(k=>'<button data-x="'+k+'" class="'+(cur===k?'on':'')+'" aria-pressed="'+(cur===k)+'">'+PN_MET[k][0]+'</button>').join('')+'</div>'}
function pnGrafDegraus(id,series,bps,k){
 const svg=document.getElementById(id);if(!svg)return;k=k||'smo2';const M=PN_MET[k];
 const W=660,Hh=260,PL=40,PR=14,PT=34,PB=26;
 const P=series.map(s=>pnPontosDegrau(s.t,k));
 if(P.some(p=>p===null)){svg.innerHTML='<text x="330" y="130" fill="#8f8b83" text-anchor="middle">a ler as séries…</text>';return}
 const all=P.flat();
 if(!all.length){svg.innerHTML='<text x="330" y="130" fill="#8f8b83" text-anchor="middle">sem '+pnEsc(M[0])+' nestes degraus</text>';return}
 const ws=all.map(p=>p.w).concat((bps||[]).map(b=>b[0]).filter(w=>w!=null)),w0=Math.min(...ws)-10,w1=Math.max(...ws)+10;
 const e=pnEscalaY(all.map(p=>p.v),k),dec=M[3];
 const X=w=>PL+(w-w0)/(w1-w0)*(W-PL-PR),Y=v=>PT+(e.y1-v)/(e.y1-e.y0)*(Hh-PT-PB);let h='';
 e.yt.forEach(v=>h+='<line x1="'+PL+'" x2="'+(W-PR)+'" y1="'+Y(v)+'" y2="'+Y(v)+'" stroke="#2b2f35"/><text x="'+(PL-6)+'" y="'+(Y(v)+4)+'" fill="#8f8b83" font-size="11" text-anchor="end">'+pnF(v,k==='rpe'?0:dec)+'</text>');
 if(series.length===1)P[0].forEach(p=>{const x=X(p.w),hh=(p.w-w0)/(w1-w0)*(Hh-PT-PB)*0.8;h+='<rect x="'+(x-14)+'" y="'+(Hh-PB-hh)+'" width="28" height="'+hh+'" rx="3" fill="#2b2f35"/>'});
 let lx=-99;[...new Set(all.map(p=>p.w))].sort((p,q)=>p-q).forEach(w=>{if(X(w)-lx<26)return;lx=X(w);h+='<text x="'+X(w)+'" y="'+(Hh-8)+'" fill="#a9a69e" font-size="10.5" text-anchor="middle">'+pnR(w)+'</text>'});
 // marco contínuo: pastilha em cima; tracejado: pastilha em baixo, para não se taparem
 (bps||[]).forEach(([w,l,c,tr])=>{if(w==null)return;const x=X(w),lw=Math.max(36,l.length*6.6+10),y=tr?Hh-PB-26:4;
  h+='<line x1="'+x+'" x2="'+x+'" y1="'+(PT-6)+'" y2="'+(Hh-PB)+'" stroke="'+c+'" stroke-width="1.5"'+(tr?' stroke-dasharray="5 4"':'')+'/><g data-tip="'+pnEsc(l+' · '+pnR(w)+' W')+'"><rect x="'+(x-lw/2)+'" y="'+y+'" width="'+lw+'" height="22" rx="7" fill="#ece6da"/><rect x="'+(x-lw/2)+'" y="'+y+'" width="'+lw+'" height="7" rx="3" fill="'+c+'"/><text x="'+x+'" y="'+(y+18)+'" font-size="10.5" font-weight="700" text-anchor="middle" fill="#1c1d1f">'+pnEsc(l)+'</text></g>'});
 series.forEach((s,i)=>{const p=P[i].slice().sort((a,b)=>a.w-b.w);if(!p.length)return;
  h+='<polyline points="'+p.map(q=>X(q.w)+','+Y(q.v)).join(' ')+'" fill="none" stroke="'+s.c+'" stroke-width="2"/>';
  p.forEach(q=>h+='<circle data-tip="'+pnEsc(s.lab+': '+pnR(q.w)+' W · '+M[0]+' '+pnF(q.v,dec)+(M[1]?' '+M[1]:''))+'" cx="'+X(q.w)+'" cy="'+Y(q.v)+'" r="5" fill="'+s.c+'" stroke="#1e2125" stroke-width="2"/>')});
 svg.innerHTML=h;pnLigarTip(svg);
}
function pnRpeBloco(){const ms=pnMods();return '<div class="pn" style="margin-top:18px"><h2>RPE por zona, marcado por ti</h2><p class="mut" style="margin:0 0 8px">Cada ponto é o RPE que gravaste no fim de um degrau (●) ou de um bloco da VST (◆). Z1 abaixo do BP1, Z2 entre BP1 e BP2, Z3 acima do BP2.</p>'
 +'<div class="g3">'+ms.map(m=>'<div><svg id="pnRp_'+m+'" viewBox="0 0 360 250" width="100%" role="img" aria-label="RPE por zona '+m+'"></svg></div>').join('')+'</div>'
 +'<div class="leg"><span><i style="background:#0f6b1e;height:10px"></i>Z1</span><span><i style="background:#8a5d03;height:10px"></i>Z2</span><span><i style="background:#9c3a3b;height:10px"></i>Z3</span><span>● degrau do teste Moxy</span><span>◆ bloco da VST</span></div></div>'}
function pnGrafRpe(m){const svg=document.getElementById('pnRp_'+m);if(!svg)return;const t=pnTeste(pnUltimo(m));
 const W=360,Hh=250,PL=30,PR=8,PT=40,PB=26;
 if(!t||!t.ok||!t.consenso){svg.innerHTML='<text x="'+PL+'" y="14" fill="#e8e6e1" font-size="15" font-weight="700" font-family="Barlow Condensed">'+m+'</text><text x="180" y="125" fill="#a9a69e" font-size="12" text-anchor="middle">'+(t?'sem BP1/BP2 neste teste':'a calcular…')+'</text>';return}
 const e=pnEstadoMod(m);const dv=(e.vst&&(e.k==='salvo'||e.k==='emparelhado'))?PN.vst[e.vst.id]:null;
 const pts=t.blocos.filter(b=>b[3]!=null&&b[0]!=null).map(b=>({w:b[0],r:b[3],k:'moxy',hr:b[2]}));
 const pv=dv&&dv.status==='ok'?dv.blocos.filter(b=>b.rpe!=null&&b.w!=null).map(b=>({w:Math.round(b.w),r:b.rpe,k:'vst',hr:b.bpm_fim})):[];
 const all=[...pts,...pv].map(p=>p.w).concat(t.blocos.map(b=>b[0]).filter(x=>x!=null),[t.bp1[0],t.bp2[0]]);
 const w0=Math.floor((Math.min(...all)-10)/20)*20,w1=Math.ceil((Math.max(...all)+10)/20)*20;
 const X=w=>PL+(w-w0)/(w1-w0)*(W-PL-PR),Y=r=>PT+(10-r)/10*(Hh-PT-PB);const b1=t.bp1[0],b2=t.bp2[0];
 let h='<text x="'+PL+'" y="14" fill="#e8e6e1" font-size="15" font-weight="700" font-family="Barlow Condensed">'+m+'</text><text x="'+(W-PR)+'" y="14" fill="#8f8b83" font-size="11" text-anchor="end">teste '+pnDd(t.data)+'</text>';
 [[w0,b1,'#0f6b1e','Z1'],[b1,b2,'#8a5d03','Z2'],[b2,w1,'#9c3a3b','Z3']].forEach(([a,b,c,z])=>{h+='<rect x="'+X(a)+'" y="'+PT+'" width="'+Math.max(0,X(b)-X(a))+'" height="'+(Hh-PT-PB)+'" fill="'+c+'" fill-opacity=".28"/>';
  const rs=[...pts,...pv].filter(p=>p.w>=a&&p.w<b).map(p=>p.r);const txt=rs.length?(Math.min(...rs)===Math.max(...rs)?'RPE '+Math.min(...rs):'RPE '+Math.min(...rs)+'–'+Math.max(...rs)):'sem RPE';
  h+='<text x="'+((X(a)+X(b))/2)+'" y="'+(PT-6)+'" fill="#e8e6e1" font-size="11" text-anchor="middle"><tspan font-weight="700">'+z+'</tspan> '+txt+'</text>'});
 for(let r=0;r<=10;r+=2)h+='<line x1="'+PL+'" x2="'+(W-PR)+'" y1="'+Y(r)+'" y2="'+Y(r)+'" stroke="#2b2f35" stroke-opacity=".7"/><text x="'+(PL-5)+'" y="'+(Y(r)+4)+'" fill="#8f8b83" font-size="10.5" text-anchor="end">'+r+'</text>';
 for(let w=w0;w<=w1;w+=40)h+='<text x="'+X(w)+'" y="'+(Hh-8)+'" fill="#a9a69e" font-size="10.5" text-anchor="middle">'+w+'</text>';
 [[b1,'BP1',PN_COR.bp1],[b2,'BP2',PN_COR.bp2]].forEach(([w,l,c])=>h+='<line x1="'+X(w)+'" x2="'+X(w)+'" y1="'+PT+'" y2="'+(Hh-PB)+'" stroke="'+c+'" stroke-width="1.5"/><text x="'+(X(w)+3)+'" y="'+(PT+12)+'" fill="#e8e6e1" font-size="10.5" font-weight="700">'+l+' '+pnR(w)+'</text>');
 if(!pts.length&&!pv.length)h+='<text x="'+(W/2)+'" y="'+(Hh/2)+'" fill="#a9a69e" font-size="12" text-anchor="middle">sem RPE marcado — marca-o na aba da atividade</text>';
 const lp=pts.slice().sort((a,b)=>a.w-b.w);if(lp.length>1)h+='<polyline points="'+lp.map(p=>X(p.w)+','+Y(p.r)).join(' ')+'" fill="none" stroke="#ece6da" stroke-opacity=".55" stroke-width="1.5"/>';
 pts.forEach(p=>h+='<circle data-tip="'+pnEsc('Teste Moxy · '+p.w+' W · RPE '+p.r+(p.hr?' · FC '+p.hr:''))+'" cx="'+X(p.w)+'" cy="'+Y(p.r)+'" r="5" fill="#ece6da" stroke="#1e2125" stroke-width="2"/>');
 pv.forEach(p=>h+='<rect data-tip="'+pnEsc('VST '+pnDd(e.vst.date)+' · '+p.w+' W · RPE '+p.r+(p.hr?' · FC fim '+pnR(p.hr):''))+'" x="'+(X(p.w)-5)+'" y="'+(Y(p.r)-5)+'" width="10" height="10" transform="rotate(45 '+X(p.w)+' '+Y(p.r)+')" fill="#338ced" stroke="#1e2125" stroke-width="2"/>');
 svg.innerHTML=h;pnLigarTip(svg)}

// ── séries da sessão (só leitura: /api/moxy/dados) ───────────────────────
// Uma faixa por canal, todas com o mesmo tempo e cada uma com a sua escala:
// nada de dois eixos no mesmo gráfico.
const PN_CAN={smo2:['SmO2','%',PN_COR.smo2,1],heartrate:['FC','bpm',PN_COR.fc,0],respiration:['Respiração','/min',PN_COR.bp1,1],
 dfa_a1:['DFA-α1','','#9887ef',2],thb:['THb','g/dL','#00a888',2],hhb:['HHb','','#e24d8b',1]};
const PN_MET=Object.assign({},PN_CAN,{rpe:['RPE','','#c9a7ff',0]});
const PN_COLS=['watts','smo2','heartrate','respiration','dfa_a1','thb','hhb'];
const PN_ZC=['#0f6b1e','#8a5d03','#9c3a3b'];
function pnCol(k){return 1+PN_COLS.indexOf(k)}
function pnF(v,d){return v==null||isNaN(v)?'—':(+v).toFixed(d==null?1:d).replace('.',',')}
function pnMmss(s){s=Math.round(s);return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')}
function pnCarregarDados(id){
 if(!id) return Promise.resolve(null);
 if(PN.dados[id]) return Promise.resolve(PN.dados[id]);
 if(PN.dadosPed[id]) return PN.dadosPed[id];
 PN.dadosPed[id]=pnJson('/api/moxy/dados/'+encodeURIComponent(id)).then(function(d){
  delete PN.dadosPed[id];
  if(!d||d.status!=='ok'){PN.dados[id]={erro:(d&&(d.mensagem||d.status))||'sem dados'};pnAgendar();return PN.dados[id]}
  const t=d.tempo||[],c=d.canais||{},n=t.length,passo=Math.max(1,Math.round(n/900)),serie=[];
  for(let i=0;i<n;i+=passo)serie.push([t[i]].concat(PN_COLS.map(k=>{const v=(c[k]||[])[i];return v==null?null:+v})));
  PN.dados[id]={serie:serie,t0:t[0]||0,t1:t[n-1]||0,blocos:((d.blocos||{}).blocos||[]).filter(b=>b.on),
   proposto:d.corte_proposto||null,guardado:d.corte_guardado||null,inval:d.canais_invalidos||[],
   cong:(d.congelados||{}).canais_congelados||{}};
  pnAgendar(); return PN.dados[id];
 }).catch(function(e){delete PN.dadosPed[id];PN.dados[id]={erro:e.message};pnAgendar();return PN.dados[id]});
 return PN.dadosPed[id];
}
function pnMedia(S,k,a,b){const i=pnCol(k);let s=0,n=0;S.forEach(r=>{if(r[0]>=a&&r[0]<=b&&r[i]!=null){s+=r[i];n++}});return n?s/n:null}
function pnZona(w,t){return w<t.bp1[0]?0:(w<t.bp2[0]?1:2)}
function pnBotoesCanais(vista,inval){
 return '<div class="pncan" role="group" aria-label="Canais no gráfico"><span class="mut">Canais:</span>'+Object.keys(PN_CAN).map(k=>{const on=PN.on[vista].includes(k);
  return '<button class="canal'+(on?' on':'')+'" style="--c:'+PN_CAN[k][2]+'" data-canal="'+k+'" data-vista="'+vista+'" aria-pressed="'+on+'"><i></i>'+PN_CAN[k][0]+((inval||[]).includes(k)?' <span class="tag inval">inválido</span>':'')+'</button>'}).join('')
  +'<span class="mut">· a potência fica sempre em cima</span></div>';
}
// o: {serie, canais, blocos:[{t0,t1,cor,lab}], bp:[w1,w2], mlss:[a,b], mlssTxt, corte:[a,b], inval, onCorte}
function pnFaixas(svg,o){
 if(!svg) return;
 const S=o.serie; if(!S||S.length<2){svg.innerHTML='';return}
 const W=Math.max(320,svg.clientWidth||1000),PL=48,PR=12,LH=92,PH=84,GAP=12,top=6;
 const H=top+PH+GAP+o.canais.length*(LH+GAP)+20;
 svg.setAttribute('viewBox','0 0 '+W+' '+H); svg.setAttribute('height',H);
 const t0=S[0][0],t1=S[S.length-1][0],X=t=>PL+(t-t0)/((t1-t0)||1)*(W-PL-PR);
 const lanes=[{k:'watts',y:top,h:PH}].concat(o.canais.map((k,i)=>({k:k,y:top+PH+GAP+i*(LH+GAP),h:LH})));
 let h='';
 (o.blocos||[]).forEach(b=>lanes.forEach(l=>{h+='<rect x="'+X(b.t0)+'" y="'+l.y+'" width="'+Math.max(1,X(b.t1)-X(b.t0))+'" height="'+l.h+'" fill="'+b.cor+'"/>'}));
 lanes.forEach(l=>{
  const i=pnCol(l.k),vs=S.map(r=>r[i]).filter(v=>v!=null),nome=l.k==='watts'?'Potência (W)':PN_CAN[l.k][0]+(PN_CAN[l.k][1]?' ('+PN_CAN[l.k][1]+')':'');
  h+='<rect x="'+PL+'" y="'+l.y+'" width="'+(W-PL-PR)+'" height="'+l.h+'" fill="none" stroke="#2b2f35"/>';
  if(!vs.length){h+='<text x="'+(PL+6)+'" y="'+(l.y+16)+'" fill="#a9a69e" font-size="12">'+nome+': sem dados nesta sessão</text>';return}
  let lo=Math.min(...vs),hi=Math.max(...vs);
  if(l.k==='watts'){lo=0;hi=Math.max(hi,...(o.bp||[]).filter(Boolean))*1.08}
  if(hi-lo<1e-6)hi=lo+1;const pad=l.k==='watts'?0:(hi-lo)*.08;lo-=pad;hi+=pad;
  const Y=v=>l.y+(hi-v)/(hi-lo)*l.h,dec=l.k==='dfa_a1'?2:0;
  h+='<text x="'+(PL-6)+'" y="'+(l.y+11)+'" fill="#8f8b83" font-size="11" text-anchor="end">'+pnF(hi-pad,dec)+'</text><text x="'+(PL-6)+'" y="'+(l.y+l.h)+'" fill="#8f8b83" font-size="11" text-anchor="end">'+pnF(lo+pad,dec)+'</text>';
  if(l.k==='watts'){
   let p='M'+X(t0)+','+Y(0);S.forEach(r=>{if(r[i]!=null)p+='L'+X(r[0])+','+Y(r[i])});h+='<path d="'+p+'L'+X(t1)+','+Y(0)+'Z" fill="#6e7681" fill-opacity=".45" stroke="#8b949e" stroke-width="1"/>';
   if(o.mlss){const a=Math.max(lo,o.mlss[0]),b=Math.min(hi,o.mlss[1]);h+='<rect x="'+PL+'" y="'+Y(b)+'" width="'+(W-PL-PR)+'" height="'+Math.max(2,Y(a)-Y(b))+'" fill="#338ced" fill-opacity=".3"/><text x="'+((PL+W-PR)/2)+'" y="'+(l.y+12)+'" fill="#9ccbff" font-size="11" text-anchor="middle">'+pnEsc(o.mlssTxt||'')+'</text>'}
   (o.bp||[]).forEach((w,j)=>{if(!w)return;const c=j?PN_COR.bp2:PN_COR.bp1;h+='<line x1="'+PL+'" x2="'+(W-PR)+'" y1="'+Y(w)+'" y2="'+Y(w)+'" stroke="'+c+'" stroke-width="1.5" stroke-dasharray="6 4"/><text x="'+(W-PR-6-(1-j)*125)+'" y="'+(l.y+12)+'" fill="'+c+'" font-size="11" font-weight="700" text-anchor="end">'+(j?'BP2':'BP1')+' '+pnR(w)+' W (teste)</text>'});
  } else {
   if(l.k==='dfa_a1')[[.75,'α1 0,75'],[.5,'α1 0,50']].forEach(([v,tx])=>{if(v>lo&&v<hi)h+='<line x1="'+PL+'" x2="'+(W-PR)+'" y1="'+Y(v)+'" y2="'+Y(v)+'" stroke="#ece6da" stroke-opacity=".5" stroke-dasharray="3 4"/><text x="'+(W-PR-4)+'" y="'+(Y(v)-3)+'" fill="#a9a69e" font-size="10.5" text-anchor="end">'+tx+'</text>'});
   let p='',up=false;S.forEach(r=>{if(r[i]==null){up=false;return}p+=(up?'L':'M')+X(r[0])+','+Y(r[i]);up=true});
   const inv=(o.inval||[]).includes(l.k);
   h+='<path d="'+p+'" fill="none" stroke="'+PN_CAN[l.k][2]+'" stroke-width="1.6"'+(inv?' stroke-dasharray="4 3" stroke-opacity=".7"':'')+'/>';
   if(inv)h+='<text x="'+(PL+130)+'" y="'+(l.y+14)+'" fill="#f4d27a" font-size="11.5">canal inválido: fica fora das análises</text>';
  }
  h+='<text x="'+(PL+6)+'" y="'+(l.y+14)+'" fill="#e8e6e1" font-size="12" font-weight="700">'+nome+'</text>';
 });
 for(let m=Math.ceil(t0/300)*300;m<=t1;m+=300)h+='<text x="'+X(m)+'" y="'+(H-5)+'" fill="#8f8b83" font-size="11" text-anchor="middle">'+Math.round(m/60)+' min</text>';
 const yb=H-20;
 if(o.corte){const a=o.corte[0],b=o.corte[1];
  h+='<rect class="fora-a" x="'+PL+'" y="'+top+'" height="'+(yb-top)+'" fill="#0e1117" fill-opacity=".6"/><rect class="fora-b" y="'+top+'" height="'+(yb-top)+'" fill="#0e1117" fill-opacity=".6"/>';
  ['a','b'].forEach(k=>h+='<g data-pega="'+k+'" style="cursor:ew-resize" role="slider" aria-label="'+(k==='a'?'início':'fim')+' do intervalo" tabindex="0"><line y1="'+top+'" y2="'+yb+'" stroke="#f2c230" stroke-width="2"/><rect class="mao" y="'+(top+PH/2-14)+'" width="14" height="28" rx="4" fill="#f2c230"/><rect class="alvo" y="'+top+'" width="28" height="'+(yb-top)+'" fill="transparent"/></g>');
 }
 h+='<line class="cruz" x1="0" x2="0" y1="'+top+'" y2="'+yb+'" stroke="#ece6da" stroke-opacity=".6" visibility="hidden"/>';
 svg.innerHTML=h;
 const tip=document.getElementById('pnTip'),cruz=svg.querySelector('.cruz'),tParaX=e=>{const r=svg.getBoundingClientRect();return (e.clientX-r.left)*W/r.width};
 const xParaT=x=>Math.max(t0,Math.min(t1,t0+(x-PL)/(W-PL-PR)*(t1-t0)));
 svg.onmousemove=function(e){const x=tParaX(e);if(x<PL||x>W-PR){cruz.setAttribute('visibility','hidden');tip.style.display='none';return}
  const t=xParaT(x);let r=S[0];for(const q of S){if(Math.abs(q[0]-t)<Math.abs(r[0]-t))r=q}
  cruz.setAttribute('x1',X(r[0]));cruz.setAttribute('x2',X(r[0]));cruz.setAttribute('visibility','visible');
  const bl=(o.blocos||[]).find(b=>r[0]>=b.t0&&r[0]<=b.t1);
  let s='<b>'+pnMmss(r[0])+'</b>'+(bl&&bl.lab?' · '+pnEsc(bl.lab):'')+'<br>Potência '+pnR(r[pnCol('watts')])+' W';
  o.canais.forEach(k=>{s+='<br><span style="color:'+PN_CAN[k][2]+'">●</span> '+PN_CAN[k][0]+' '+pnF(r[pnCol(k)],PN_CAN[k][3])+' '+PN_CAN[k][1]});
  tip.innerHTML=s;tip.style.display='block';const w=tip.offsetWidth;tip.style.left=(e.clientX+14+w>innerWidth-8?e.clientX-w-14:e.clientX+14)+'px';tip.style.top=(e.clientY-12)+'px'};
 svg.onmouseleave=function(){cruz.setAttribute('visibility','hidden');tip.style.display='none'};
 if(o.corte&&o.onCorte)svg.querySelectorAll('[data-pega]').forEach(g=>{const k=g.dataset.pega;
  g.onpointerdown=function(ev){ev.preventDefault();g.setPointerCapture(ev.pointerId);
   g.onpointermove=e2=>o.onCorte(k,xParaT(tParaX(e2)));g.onpointerup=()=>{g.onpointermove=null}};
  g.onkeydown=function(ev){const d={ArrowLeft:-10,ArrowRight:10}[ev.key];if(!d)return;ev.preventDefault();o.onCorte(k,o.corte[k==='a'?0:1]+d*(ev.shiftKey?6:1))}});
 // mexe só no que o corte muda: redesenhar tudo largava a pega a meio do arrasto
 svg.pnCorte=function(c){if(!c)return;const xa=X(c[0]),xb=X(c[1]);
  svg.querySelector('.fora-a').setAttribute('width',Math.max(0,xa-PL));const fb=svg.querySelector('.fora-b');fb.setAttribute('x',xb);fb.setAttribute('width',Math.max(0,W-PR-xb));
  [['a',xa,c[0]],['b',xb,c[1]]].forEach(([k,x,t])=>{const g=svg.querySelector('[data-pega="'+k+'"]');g.setAttribute('aria-valuetext',pnMmss(t));g.setAttribute('aria-valuenow',Math.round(t));g.setAttribute('aria-valuemin',Math.round(t0));g.setAttribute('aria-valuemax',Math.round(t1));
   const ln=g.querySelector('line');ln.setAttribute('x1',x);ln.setAttribute('x2',x);g.querySelector('.mao').setAttribute('x',x-7);g.querySelector('.alvo').setAttribute('x',x-14)})};
 svg.pnCorte(o.corte);
}

// ── Sessão ────────────────────────────────────────────────────────────────
// o intervalo que o servidor usa: o gravado, senão a proposta (_corte_por_omissao)
function pnCorteRef(d){const g=d.guardado,p=d.proposto;
 if(g&&g.inicio_s!=null)return [g.inicio_s,g.fim_s];if(p&&p.ok&&p.inicio_s!=null)return [p.inicio_s,p.fim_s];return null}
function pnCorteSes(id,d){if(!PN.corte[id])PN.corte[id]=pnCorteRef(d)||[d.t0,d.t1];return PN.corte[id]}
function pnCorteMudou(id,d){const c=PN.corte[id],r=pnCorteRef(d)||[d.t0,d.t1];return !!c&&(Math.abs(c[0]-r[0])>2||Math.abs(c[1]-r[1])>2)}
function pnCorteTxt(c){return pnMmss(c[0])+' → '+pnMmss(c[1])+' ('+Math.round((c[1]-c[0])/60)+' min)'}
// liga cada degrau do teste ao bloco da sessão com a potência mais próxima
function pnDegraus(t,d,c){const livres=d.blocos.filter(b=>b.t1>c[0]&&b.t0<c[1]);
 return t.blocos.map(b=>{let m=null;livres.forEach(x=>{if(!m||Math.abs(x.watts_medio-b[0])<Math.abs(m.watts_medio-b[0]))m=x});
  if(m)livres.splice(livres.indexOf(m),1);return {b:b,bl:m}})}
function pnVSes(){
 const m=PN.mod,ss=pnSessoesMod(m);
 let h='<div class="row">'+pnChips();
 if(!ss.length) return h+'</div><div class="vazio">Ainda não há sessões Moxy de '+pnEsc(m||'')+'.</div>'+pnSincronizar();
 if(!PN.sesId||!ss.find(s=>s.id===PN.sesId)) PN.sesId=ss[0].id;
 const id=PN.sesId,t=pnTeste(id),d=PN.dados[id];
 pnCarregarTeste(id); pnCarregarDados(id);
 h+='<label class="mut">Teste <select id="pnSesSel">'+ss.map(x=>'<option value="'+pnEsc(x.id)+'"'+(x.id===id?' selected':'')+'>'+pnDd(x.data)+' · '+pnEsc(x.nome||'')+'</option>').join('')+'</select></label>'
  +(t&&t.ok&&t.consenso?'<span class="mut">BP1 '+pnR(t.bp1[0])+' W · '+pnR(t.bp1[1])+' bpm · BP2 '+pnR(t.bp2[0])+' W · '+pnR(t.bp2[1])+' bpm, os mesmos dos Limiares</span>':'')+'</div>';
 if(!d) return h+'<p class="carrega">a ler a sessão…</p>';
 if(d.erro) return h+'<div class="vazio">Não foi possível ler esta sessão: '+pnEsc(d.erro)+'</div>'+pnSincronizar();
 const c=pnCorteSes(id,d),mudou=pnCorteMudou(id,d),g=d.guardado&&d.guardado.inicio_s!=null;
 h+='<div class="corte"><span>Intervalo analisado</span><b id="pnCorteTxt">'+pnCorteTxt(c)+'</b><span class="mut" id="pnCorteOri">'+(mudou?'alterado, ainda não gravado':(g?'gravado por ti':'proposta automática'+(d.proposto&&d.proposto.motivo?': '+pnEsc(d.proposto.motivo):'')))+'</span>'
  +'<div class="dir"><button class="pnbtn" id="pnCRepor"'+(d.proposto?'':' disabled')+'>Repor proposta</button><button class="pnbtn" id="pnCTudo">Sessão inteira</button>'
  +'<button class="pnbtn'+(mudou||!g?' pri':'')+'" id="pnCGravar" data-acao="corte:'+id+'">Gravar intervalo</button><button class="pnbtn'+(mudou||!g?'':' pri')+'" id="pnAGravar" data-acao="analise:'+id+'"'+(mudou?' disabled title="grava primeiro o intervalo"':'')+'>Gravar análise</button></div></div>';
 h+=pnBotoesCanais('sessao',d.inval);
 h+='<div class="pn" style="padding:8px"><svg class="graf" id="pnGs" role="img" aria-label="Sessão por canal"></svg>'
  +'<div class="leg"><span><i style="background:rgba(10,172,35,.55);height:9px"></i>degraus abaixo do BP1</span><span><i style="background:rgba(210,142,5,.55);height:9px"></i>entre BP1 e BP2</span><span><i style="background:rgba(235,98,99,.55);height:9px"></i>acima do BP2</span><span><i style="background:#f2c230"></i>arrasta as pegas amarelas (ou setas do teclado) para mudar o intervalo</span></div></div>';
 let tab='<p class="carrega">a calcular os degraus…</p>';
 if(t&&t.ok){const L=pnDegraus(t,d,c);
  tab=L.length?'<table><thead><tr><th>#</th><th class="n">W</th><th>zona</th><th class="n">SmO2 %</th><th class="n">FC</th><th class="n">Resp</th><th class="n">DFA-α1</th><th class="n">RPE</th></tr></thead><tbody>'
   +L.map((x,i)=>{const b=x.b,z=t.consenso?pnZona(b[0],t):null,rs=x.bl?pnMedia(d.serie,'respiration',x.bl.t1-60,x.bl.t1):null;
    return '<tr><td>'+(i+1)+'</td><td class="n"><b>'+pnR(b[0])+'</b></td><td>'+(z==null?'—':'<span class="zc" style="background:'+PN_ZC[z]+'">Z'+(z+1)+'</span>')+'</td><td class="n">'+pnF(b[1])+'</td><td class="n">'+pnR(b[2])+'</td><td class="n">'+pnF(rs)+'</td><td class="n">'+pnF(b[4],2)+'</td><td class="n">'+(b[3]==null?'—':b[3])+'</td></tr>'}).join('')+'</tbody></table>'
   +'<p class="mut" style="margin-top:8px">Último minuto de cada degrau, dentro do intervalo. O RPE marca-se na aba da atividade.</p>'
   :'<div class="vazio">Sem degraus de trabalho dentro do intervalo.</div>'}
 else if(t) tab='<div class="vazio">Não foi possível calcular: '+pnEsc(t.erro)+'</div>';
 const cong=Object.entries(d.cong||{});
 h+='<div class="g2" style="margin-top:16px"><div class="pn"><h2>Degraus</h2>'+tab+'</div>'
  +'<div class="pn"><h2>Qualidade dos canais</h2><div class="qual">'+(cong.length?cong.map(([k,v])=>{const inv=d.inval.includes(k);return '<span class="'+(inv?'mau':'')+'">'+pnEsc((PN_CAN[k]||[k])[0])+' preso '+pnF(v.pct_da_serie)+'% da sessão'+(inv?' · inválido':' · troços apagados')+'</span>'}).join(''):'<span>nenhum canal preso</span>')
  +d.inval.filter(k=>!(d.cong||{})[k]).map(k=>'<span class="mau">'+pnEsc((PN_CAN[k]||[k])[0])+' · inválido</span>').join('')+'</div>'
  +'<p class="mut" style="margin-top:10px">Os troços presos são apagados, não interpolados. Um canal inválido fica fora de todas as análises, incluindo o 5-1-5.</p>'
  +'<details class="pndet2"><summary>Mais métodos deste teste</summary><svg class="graf" id="pnGdm" role="img" aria-label="Dmax do SmO2"></svg><svg class="graf" id="pnGdf" role="img" aria-label="DFA-α1 por degrau"></svg><p class="mut">A tabela com todos os métodos está em Limiares; o HRVT em DFA-α1.</p></details>'
  +pnSincronizar()+'</div></div>';
 return h;
}
function pnSincronizar(){return '<details class="pndet2"><summary>Sincronizar com a intervals.icu</summary><p class="mut">«Verificar» só compara. «Actualizar sessões» acrescenta as novas, actualiza as que mudaram e tira as que apagaste lá.</p><div style="display:flex;gap:6px;flex-wrap:wrap"><button class="pnbtn" data-acao="sinc-ver" onclick="pnSinc(true)">Verificar</button><button class="pnbtn" data-acao="sinc" onclick="pnSinc(false)">Actualizar sessões</button></div></details>'}
function pnSinc(soVer){
 return pnAcao(soVer?'sinc-ver':'sinc',soVer?'A verificar':'A actualizar',()=>pnJson('/api/moxy/actualizar?dias=1095'+(soVer?'&so_diagnostico=1':'')).then(function(d){
  if(d.status!=='ok') return {txt:'Não foi possível: '+(d.mensagem||d.status),tipo:'erro'};
  const txt=(soVer?'Verificação: ':'Actualizado: ')+d.na_api+' na intervals.icu, '+d.na_base_local+' locais, '+d.n_novas+' novas, '+d.n_orfas+(soVer?' por remover':' removidas')+((d.erros_api||[]).length?', '+d.erros_api.length+' erros da API':'')+'.';
  if(soVer) return {txt:txt,tipo:(d.erros_api||[]).length?'aviso':'ok',rot:'Verificado'};
  PN.sessoes=null;PN.pronto=false;PN.testes={};PN.dados={};
  return pnIniciar().then(pnRender).then(()=>({txt:txt,tipo:(d.erros_api||[]).length?'aviso':'ok',rot:'Actualizado'}));
 }));
}
function pnPosSes(){
 const sel=document.getElementById('pnSesSel');if(sel)sel.onchange=e=>{PN.sesId=e.target.value;pnRender()};
 const id=PN.sesId,t=pnTeste(id),d=PN.dados[id];if(!d||d.erro)return;
 const cores=['rgba(10,172,35,.14)','rgba(210,142,5,.14)','rgba(235,98,99,.14)'];
 const blocos=d.blocos.map((b,i)=>({t0:b.t0,t1:b.t1,cor:t&&t.ok&&t.consenso?cores[pnZona(b.watts_medio,t)]:'rgba(120,120,120,.16)',lab:'bloco '+(i+1)+' · '+pnR(b.watts_medio)+' W'}));
 const desenhar=()=>pnFaixas(document.getElementById('pnGs'),{serie:d.serie,canais:PN.on.sessao,blocos:blocos,bp:t&&t.ok&&t.consenso?[t.bp1[0],t.bp2[0]]:[],corte:PN.corte[id],inval:d.inval,onCorte:function(k,v){
  const c=PN.corte[id];if(k==='a')c[0]=Math.max(d.t0,Math.min(v,c[1]-60));else c[1]=Math.min(d.t1,Math.max(v,c[0]+60));
  document.getElementById('pnCorteTxt').textContent=pnCorteTxt(c);const mud=pnCorteMudou(id,d);
  document.getElementById('pnCorteOri').textContent=mud?'alterado, ainda não gravado':'como está gravado';
  const ga=document.getElementById('pnAGravar');ga.disabled=mud;ga.dataset.dis=mud?'1':'0';ga.title=mud?'grava primeiro o intervalo':'';
  const gc=document.getElementById('pnCGravar');gc.classList.toggle('pri',mud||!(d.guardado&&d.guardado.inicio_s!=null));ga.classList.toggle('pri',!gc.classList.contains('pri'));document.getElementById('pnGs').pnCorte(c)}});
 desenhar();
 const b=x=>document.getElementById(x);
 b('pnCRepor').onclick=()=>{PN.corte[id]=[d.proposto.inicio_s,d.proposto.fim_s];pnRender()};
 b('pnCTudo').onclick=()=>{PN.corte[id]=[d.t0,d.t1];pnRender()};
 b('pnCGravar').onclick=()=>pnGravarCorte(id);
 b('pnAGravar').onclick=()=>pnGravarAnalise(id);
 if(t&&t.ok){pnGrafDmax(t);pnGrafDfa(t)}
}
function pnGravarCorte(id){
 const s=(PN.sessoes||[]).find(x=>x.id===id)||{},d=PN.dados[id],c=PN.corte[id];
 return pnAcao('corte:'+id,'A gravar',()=>pnPost('/api/moxy/corte',{activity_id:id,inicio_s:Math.round(c[0]),fim_s:Math.round(c[1]),modalidade:s.modalidade,data:s.data,proposto_s:(d.proposto||{}).inicio_s}).then(function(r){
  if(r.status==='erro') return {txt:'O intervalo não foi gravado: '+r.mensagem,tipo:'erro'};
  // o corte muda o cálculo: o teste lê-se de novo
  d.guardado={inicio_s:Math.round(c[0]),fim_s:Math.round(c[1])};delete PN.testes[id];delete PN.corte[id];pnRender();
  const local=r.status==='gravado_sem_upload';
  return {txt:'Intervalo '+pnCorteTxt(c)+' gravado'+(local?', só neste servidor (o Drive falhou)':'')+'. Os Limiares já o usam. Para o guardar no histórico, carrega em «Gravar análise».',tipo:local?'aviso':'ok'};
 }));
}
function pnGravarAnalise(id){
 return pnAcao('analise:'+id,'A gravar',()=>pnJson('/api/moxy/analise/'+encodeURIComponent(id),{method:'POST'}).then(function(r){
  if(!(r.status==='gravado_sem_upload'||String(r.status||'').indexOf('ok')>=0)) return {txt:'A análise não foi gravada: '+(r.mensagem||r.status),tipo:'erro'};
  delete PN.testes[id];
  return pnCarregarTeste(id).then(pnRender).then(()=>({txt:'Análise gravada'+(r.versao?' na versão '+r.versao:'')+'.',tipo:'ok'}));
 }));
}
// gráficos pequenos por degrau, num eixo só
function pnEixo(svg,o){const W=Math.max(300,svg.clientWidth||520),H=220,PL=42,PR=12,PT=18,PB=26;
 svg.setAttribute('viewBox','0 0 '+W+' '+H);svg.setAttribute('height',H);
 const X=x=>PL+(x-o.x0)/((o.x1-o.x0)||1)*(W-PL-PR),Y=y=>PT+(o.y1-y)/((o.y1-o.y0)||1)*(H-PT-PB);
 let h='<text x="'+PL+'" y="12" fill="#e8e6e1" font-size="12.5" font-weight="700">'+pnEsc(o.tit)+'</text>';
 o.yt.forEach(v=>h+='<line x1="'+PL+'" x2="'+(W-PR)+'" y1="'+Y(v)+'" y2="'+Y(v)+'" stroke="#2b2f35"/><text x="'+(PL-6)+'" y="'+(Y(v)+4)+'" fill="#8f8b83" font-size="11" text-anchor="end">'+(o.yf?o.yf(v):pnR(v))+'</text>');
 let lx=-99;o.xt.forEach(v=>{if(X(v)-lx<32)return;lx=X(v);h+='<text x="'+X(v)+'" y="'+(H-8)+'" fill="#a9a69e" font-size="11" text-anchor="middle">'+pnR(v)+'</text>'});
 return {W:W,H:H,PL:PL,PR:PR,PT:PT,PB:PB,X:X,Y:Y,h:h}}
function pnPassos(a,b,n){const st=(b-a)/n;return [...Array(n+1)].map((_,i)=>a+i*st)}
function pnLinhaV(g,w,l,c){return '<line x1="'+g.X(w)+'" x2="'+g.X(w)+'" y1="'+g.PT+'" y2="'+(g.H-g.PB)+'" stroke="'+c+'" stroke-width="1.5"/><text x="'+(g.X(w)+4)+'" y="'+(g.PT+11)+'" fill="'+c+'" font-size="11" font-weight="700">'+l+'</text>'}
function pnGrafDmax(t){const svg=document.getElementById('pnGdm');if(!svg)return;const D=t.dmax;
 const P=D?(D.pontos||[]).filter(p=>p[0]!=null&&p[1]!=null):[];
 if(P.length<3){svg.innerHTML='<text x="10" y="20" fill="#a9a69e" font-size="12">Dmax: degraus insuficientes neste teste</text>';svg.setAttribute('height',30);return}
 const ws=P.map(p=>p[0]),ss=P.map(p=>p[1]),y0=Math.floor(Math.min(...ss)/5)*5,y1=Math.ceil((Math.max(...ss)+2)/5)*5;
 const g=pnEixo(svg,{tit:'Dmax — SmO2 médio por degrau',x0:Math.min(...ws)-10,x1:Math.max(...ws)+10,y0:y0,y1:y1,yt:pnPassos(y0,y1,4),xt:ws});
 const r=D.reta_referencia||{};let h=g.h;
 if(r.x1!=null)h+='<line x1="'+g.X(r.x1)+'" y1="'+g.Y(r.y1)+'" x2="'+g.X(r.x2)+'" y2="'+g.Y(r.y2)+'" stroke="#a9a69e" stroke-dasharray="4 4"/>';
 h+='<polyline points="'+P.map(p=>g.X(p[0])+','+g.Y(p[1])).join(' ')+'" fill="none" stroke="#338ced" stroke-width="2"/>';
 const mx=P.reduce((m,p)=>Math.abs(p[0]-D.bp_w)<Math.abs(m[0]-D.bp_w)?p:m,P[0]);
 P.forEach(p=>h+='<circle data-tip="'+pnEsc(pnR(p[0])+' W · SmO2 '+pnF(p[1])+'%')+'" cx="'+g.X(p[0])+'" cy="'+g.Y(p[1])+'" r="'+(p===mx?7:5)+'" fill="'+(p===mx?'#f2c230':PN_COR.smo2)+'" stroke="#1e2125" stroke-width="2"/>');
 h+='<text x="'+(g.X(mx[0])+11)+'" y="'+(g.Y(mx[1])+4)+'" fill="#f2c230" font-size="11.5" font-weight="700">Dmax '+pnR(D.bp_w)+' W</text>';
 svg.innerHTML=h;pnLigarTip(svg)}
function pnGrafDfa(t){const svg=document.getElementById('pnGdf');if(!svg)return;const P=t.blocos.filter(b=>b[0]!=null&&b[4]!=null);if(P.length<3){svg.innerHTML='';return}
 const ws=P.map(b=>b[0]);const g=pnEixo(svg,{tit:'DFA-α1 por degrau',x0:Math.min(...ws)-10,x1:Math.max(...ws)+10,y0:.2,y1:1.5,yt:[.25,.5,.75,1,1.25,1.5],yf:v=>pnF(v,2),xt:ws});
 let h=g.h;[[.75,'0,75 · HRVT1'],[.5,'0,50 · HRVT2']].forEach(([v,l])=>h+='<line x1="'+g.PL+'" x2="'+(g.W-g.PR)+'" y1="'+g.Y(v)+'" y2="'+g.Y(v)+'" stroke="#ece6da" stroke-opacity=".5" stroke-dasharray="4 4"/><text x="'+(g.W-g.PR-4)+'" y="'+(g.Y(v)-4)+'" fill="#a9a69e" font-size="10.5" text-anchor="end">α1 '+l+'</text>');
 if(t.hrvt1&&t.hrvt1[0])h+=pnLinhaV(g,t.hrvt1[0],'HRVT1c '+pnR(t.hrvt1[0])+' W','#9887ef');
 h+='<polyline points="'+P.map(p=>g.X(p[0])+','+g.Y(p[4])).join(' ')+'" fill="none" stroke="#9887ef" stroke-width="2"/>';
 P.forEach(p=>h+='<circle data-tip="'+pnEsc(p[0]+' W · α1 '+pnF(p[4],2))+'" cx="'+g.X(p[0])+'" cy="'+g.Y(p[4])+'" r="5" fill="#9887ef" stroke="#1e2125" stroke-width="2"/>');
 svg.innerHTML=h;pnLigarTip(svg)}

// ── Comparar testes ──────────────────────────────────────────────────────
function pnVCmp(){
 const m=PN.mod; const todos=pnSessoesMod(m);
 pnCarregarVarios(todos.map(s=>s.id));
 const ts=todos.map(s=>pnTeste(s.id)).filter(t=>t&&t.ok&&t.consenso);
 const faltam=todos.filter(s=>!pnTeste(s.id)).length;
 let h='<div class="row">'+pnChips();
 if(ts.length<2){
  return h+'</div>'+(faltam?'<p class="carrega">a calcular '+faltam+' de '+todos.length+' testes '+m+'…</p>':'<div class="vazio">Só há '+ts.length+' teste '+m+' com BP1/BP2. Com 2 ou mais, comparas aqui o mais antigo com o mais recente.</div>')+pnTabTodos(m,todos);
 }
 if(!PN.A||!ts.find(t=>t.id===PN.A)) PN.A=(ts.find(t=>t.id!==PN.B&&t.id!==ts[0].id)||ts[1]).id;
 if(!PN.B||!ts.find(t=>t.id===PN.B)) PN.B=ts[0].id;
 const ta=ts.find(t=>t.id===PN.A),tb=ts.find(t=>t.id===PN.B);
 const opt=sel=>ts.map(t=>'<option value="'+t.id+'" '+(t.id===sel?'selected':'')+'>'+pnDd(t.data)+(t.id===ts[0].id?' (último)':'')+'</option>').join('');
 const dl=(x,y)=>x==null||y==null?'':'<div class="d" style="color:'+(y-x>=0?'#0f6b1e':'#6b4700')+'">'+(y-x>=0?'+':'')+pnR(y-x)+' W</div>';
 h+='<label class="mut">Teste A <select id="pnSa">'+opt(PN.A)+'</select></label><label class="mut">Teste B <select id="pnSb">'+opt(PN.B)+'</select></label><span class="mut">'+ts.length+' testes '+m+' com BP1/BP2'+(faltam?' · a calcular '+faltam:'')+'</span></div>';
 h+='<div class="g2"><div class="pn"><h2>'+PN_MET[PN.cmpK][0]+' por degrau: A × B</h2>'+pnChipsMet('pnCk',PN.cmpK)+'<svg id="pnGc" viewBox="0 0 660 260" width="100%" style="margin-top:8px" role="img" aria-label="'+PN_MET[PN.cmpK][0]+' por degrau, A e B"></svg><div class="leg"><span><i style="background:#338ced"></i>A · '+pnDd(ta.data)+'</span><span><i style="background:#e76624"></i>B · '+pnDd(tb.data)+'</span><span><i style="background:none;border-top:2px dashed #d28e05;height:0"></i>BP de A</span><span><i style="background:#d28e05"></i>BP de B</span></div></div>'
  +'<div class="pn"><h2>Marcos lado a lado</h2><div style="display:grid;grid-template-columns:1fr 1fr;gap:14px"><div><p class="mut" style="text-align:center">A · '+pnDd(ta.data)+'</p><div class="marcos">'+pnBorne('BP1',ta.bp1[0],ta.bp1[1],null,'<div class="d">&nbsp;</div>')+pnBorne('BP2',ta.bp2[0],ta.bp2[1],null,'<div class="d">&nbsp;</div>')+'</div></div>'
  +'<div><p class="mut" style="text-align:center">B · '+pnDd(tb.data)+'</p><div class="marcos">'+pnBorne('BP1',tb.bp1[0],tb.bp1[1],null,dl(ta.bp1[0],tb.bp1[0]))+pnBorne('BP2',tb.bp2[0],tb.bp2[1],null,dl(ta.bp2[0],tb.bp2[0]))+'</div></div></div><p class="mut" style="margin-top:10px">Δ em B = B − A. A verde subiu, a âmbar desceu.</p></div></div>';
 h+='<div class="g2" style="margin-top:16px"><div class="pn"><h2>BP1 e BP2 ao longo do tempo ('+m+')</h2><svg id="pnGt" viewBox="0 0 660 230" width="100%" role="img" aria-label="BP1 e BP2 ao longo do tempo"></svg><div class="leg"><span><i style="background:#d28e05"></i>BP1</span><span><i style="background:#eb6263"></i>BP2</span><span>· clica num ponto para o pôr em B</span></div></div>'+pnTabTodos(m,todos)+'</div>';
 return h;
}
function pnTabTodos(m,todos){
 return '<div class="pn"><h2>Todos os testes '+m+'</h2><table><thead><tr><th>Data</th><th class="n">BP1</th><th class="n">BP2</th><th class="n">degraus</th><th>VST</th><th>Gravado</th></tr></thead><tbody>'+todos.map(s=>{const t=pnTeste(s.id);const par=PN.pares.find(p=>p.moxy_activity_id===s.id);
  const vst=par?'<span class="mut">VST '+pnDd((PN.vstLista.find(v=>v.id===par.vst_activity_id)||{}).date)+'</span>':'<span class="mut">—</span>';
  const grav=!t?'':(t.gravado&&!t.gravado.erro?'<span class="mut">'+(t.gravado.actual?'sim':'versão antiga')+'</span> <button class="pnbtn perigo" style="padding:2px 9px;font-size:12.5px;min-height:24px" data-acao="apagarA:'+s.id+'" onclick="pnApagarAnalise(\''+s.id+'\')">Apagar</button>':'<span class="mut">não</span>');
  return '<tr class="'+(s.id===PN.A||s.id===PN.B?'sel':'')+'"><td>'+pnDd(s.data)+(s.id===PN.A?' <span class="tag" style="background:#0c2240;color:#9ccbff">A</span>':'')+(s.id===PN.B?' <span class="tag" style="background:#3b2410;color:#ffb37a">B</span>':'')+'</td>'
   +'<td class="n">'+(!t?'…':(t.ok&&t.consenso?pnR(t.bp1[0]):'—'))+'</td><td class="n">'+(!t?'…':(t.ok&&t.consenso?pnR(t.bp2[0]):'—'))+'</td><td class="n">'+(t&&t.blocos.length?t.blocos.length:'—')+'</td><td>'+vst+'</td><td>'+grav+'</td></tr>'}).join('')
 +'</tbody></table><p class="mut" style="margin-top:8px">«—»: o cálculo não encontrou consenso nesse teste (poucos degraus ou sinal fraco).</p></div>'}
function pnPosCmp(){
 const ts=pnSessoesMod(PN.mod).map(s=>pnTeste(s.id)).filter(t=>t&&t.ok&&t.consenso);if(ts.length<2)return;
 const ta=ts.find(t=>t.id===PN.A),tb=ts.find(t=>t.id===PN.B);
 pnGrafDegraus('pnGc',[{t:ta,c:PN_COR.smo2,lab:'A '+pnDd(ta.data)},{t:tb,c:PN_COR.fc,lab:'B '+pnDd(tb.data)}],
  [[ta.bp1[0],'A BP1',PN_COR.bp1,1],[ta.bp2[0],'A BP2',PN_COR.bp2,1],[tb.bp1[0],'B BP1',PN_COR.bp1],[tb.bp2[0],'B BP2',PN_COR.bp2]],PN.cmpK);
 const ck=document.getElementById('pnCk');if(ck)ck.querySelectorAll('[data-x]').forEach(b=>b.onclick=()=>{PN.cmpK=b.dataset.x;pnRender()});
 pnGrafTempo(ts);
 const sa=document.getElementById('pnSa'),sb=document.getElementById('pnSb');
 if(sa)sa.onchange=e=>{PN.A=e.target.value;pnRender()}; if(sb)sb.onchange=e=>{PN.B=e.target.value;pnRender()};
}
function pnGrafTempo(ts0){
 const svg=document.getElementById('pnGt');if(!svg)return;const ts=ts0.slice().reverse();const W=660,Hh=230,PL=40,PR=20,PT=14,PB=26;
 const tm=d=>new Date(d).getTime();const t0=tm(ts[0].data),t1=tm(ts[ts.length-1].data);const vs=ts.flatMap(t=>[t.bp1[0],t.bp2[0]]);
 const v0=Math.floor((Math.min(...vs)-10)/20)*20,v1=Math.ceil((Math.max(...vs)+10)/20)*20;
 const X=d=>PL+((tm(d)-t0)/((t1-t0)||1))*(W-PL-PR),Y=v=>PT+(v1-v)/(v1-v0)*(Hh-PT-PB);let h='';
 for(let v=v0;v<=v1;v+=20)h+='<line x1="'+PL+'" x2="'+(W-PR)+'" y1="'+Y(v)+'" y2="'+Y(v)+'" stroke="#2b2f35"/><text x="'+(PL-6)+'" y="'+(Y(v)+4)+'" fill="#8f8b83" font-size="11" text-anchor="end">'+v+'</text>';
 let lx=-99;ts.forEach(t=>{if(X(t.data)-lx<34)return;lx=X(t.data);h+='<text x="'+X(t.data)+'" y="'+(Hh-8)+'" fill="#a9a69e" font-size="10.5" text-anchor="middle">'+t.data.slice(5,7)+'/'+t.data.slice(2,4)+'</text>'});
 [['bp1',PN_COR.bp1,'BP1'],['bp2',PN_COR.bp2,'BP2']].forEach(([k,c,l])=>{h+='<polyline points="'+ts.map(t=>X(t.data)+','+Y(t[k][0])).join(' ')+'" fill="none" stroke="'+c+'" stroke-width="2"/>';
  ts.forEach(t=>h+='<circle data-id="'+t.id+'" data-tip="'+pnEsc(pnDd(t.data)+' · '+l+' '+pnR(t[k][0])+' W'+(t[k][1]?' · '+pnR(t[k][1])+' bpm':''))+'" cx="'+X(t.data)+'" cy="'+Y(t[k][0])+'" r="'+(t.id===PN.B||t.id===PN.A?7:5)+'" fill="'+c+'" stroke="'+(t.id===PN.B?'#ece6da':'#1e2125')+'" stroke-width="2" style="cursor:pointer"/>')});
 svg.innerHTML=h;pnLigarTip(svg);svg.querySelectorAll('[data-id]').forEach(c=>c.onclick=()=>{if(c.dataset.id!==PN.B){PN.A=PN.B;PN.B=c.dataset.id}pnRender()});
}

// ── Verificação VST ───────────────────────────────────────────────────────
function pnVVst(){
 const mods=pnMods(); let h='';
 if(!PN.vstLista.length) h+='<div class="vazio" style="margin-bottom:16px"><b style="color:#e8e6e1">Ainda não há nenhuma VST.</b><br>Os limiares do teste já servem para treinar; ficam «por confirmar» até fazeres a VST.<br><span class="mut">Como fazer: 3–5 blocos de 6–8 min a potência constante, metade à volta do BP1 e metade à volta do BP2, com a tag <b>VST</b> na intervals.icu. Ela aparece aqui sozinha.</span></div>';
 h+='<div class="g3">'+mods.map(pnCartaoVst).join('')+'</div>';
 const comPar=mods.filter(m=>{const e=pnEstadoMod(m);return e.vst&&(e.k==='salvo'||e.k==='emparelhado'||e.k==='antiga')});
 if(comPar.length){
  if(!comPar.includes(PN.mod)) PN.mod=comPar[0];
  const e=pnEstadoMod(PN.mod);
  h+='<div class="row" style="margin-top:18px"><h2 style="margin:0">Gráficos da VST · '+PN.mod+' · '+pnDd(e.vst.date)+'</h2><div class="chips">'+comPar.map(m=>'<button class="'+(m===PN.mod?'on':'')+'" data-m="'+m+'" aria-pressed="'+(m===PN.mod)+'">'+m+'</button>').join('')+'</div></div>'+pnVstGraficos(e);
 }
 h+=pnHistoricoVst();
 return h;
}
function pnCartaoVst(m){
 const e=pnEstadoMod(m), t=e.teste?pnTeste(e.teste.id):null;
 const passos={falta:['f','a','','',''],novo:['f','f','a','',''],antiga:['f','a','','',''],emparelhado:['f','f','f','a',''],salvo:['f','f','f','f','f']}[e.k]||['','','','',''];
 let corpo='';
 if(e.k==='falta') corpo='<div class="vazio">Teste '+pnDd(e.teste.data)+(t&&t.ok&&t.consenso?' · BP2 '+pnR(t.bp2[0])+' W':'')+'<br><span class="mut">à espera de uma VST de '+m+'</span></div>';
 else if(e.k==='antiga') corpo='<div class="vazio">A VST de '+pnDd(e.vst.date)+' confirmou o teste de '+pnDd((e.testeVst||{}).data)+'.<br><span class="mut">Este teste ('+pnDd(e.teste.data)+') fica por confirmar até haver uma VST nova.</span></div>';
 else if(e.k==='novo'){const p=e.proposta||{};const outros=pnSessoesMod(m).filter(s=>s.id!==p.id&&(s.data||'')<=(e.vst.date||'')).slice(0,6);
  corpo='<div class="it"><span>VST <b>'+pnDd(e.vst.date)+'</b> → teste Moxy <b>'+pnDd(p.data)+'</b><br><span class="mut">último '+m+' antes da VST · '+Math.round((new Date(e.vst.date)-new Date(p.data))/864e5)+' dias de intervalo</span></span>'
   +'<button class="pnbtn pri" data-acao="par:'+e.vst.id+'" onclick="pnEmparelhar(\''+e.vst.id+'\',document.getElementById(\'pnOut_'+m+'\').value)">Emparelhar e verificar</button></div>'
   +'<p class="mut" style="margin-top:8px">Outro teste? <select id="pnOut_'+m+'"><option value="'+p.id+'">'+pnDd(p.data)+' (proposto)</option>'+outros.map(x=>'<option value="'+x.id+'">'+pnDd(x.data)+'</option>').join('')+'</select></p>'}
 else{const dv=PN.vst[e.vst.id];const vd=dv?pnVeredicto(t,dv):null;
  if(vd&&vd.k!=='ok')passos[3]=passos[3]==='f'?'a':passos[3];
  corpo=(vd?pnSelo(vd).replace('class="selo','style="margin-top:0" class="selo'):'<p class="carrega">'+(dv?pnEsc(dv.mensagem||'sem blocos utilizáveis'):'a ler os blocos da VST…')+'</p>')
   +'<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px">'+(e.k==='salvo'?'<button class="pnbtn" data-acao="vst:'+e.vst.id+'" onclick="pnSalvarVst(\''+e.vst.id+'\')">Gravar de novo</button>':'<button class="pnbtn pri" data-acao="vst:'+e.vst.id+'" onclick="pnSalvarVst(\''+e.vst.id+'\')">Gravar verificação</button>')
   +'<button class="pnbtn" data-acao="troca:'+e.vst.id+'" onclick="pnTrocarPar(\''+e.vst.id+'\',\''+m+'\')">Trocar par</button><button class="pnbtn perigo" data-acao="apagar:'+e.vst.id+'" onclick="pnApagarVst(\''+e.vst.id+'\')">Apagar</button></div>'
   +'<p class="mut" style="margin:8px 0 0">'+(PN.vstAgora[e.vst.id]?'<b class="agora">Gravado agora, às '+PN.vstAgora[e.vst.id]+'</b>':e.k==='salvo'?'Gravado a '+pnDd(String(e.par.analisado_em).slice(0,10))+(String(e.par.analisado_em).length>15?' às '+String(e.par.analisado_em).slice(11,16):''):'Emparelhado, ainda não gravado')+' · VST '+pnDd(e.vst.date)+' ↔ teste '+pnDd(e.teste.data)+'</p>'}
 const vdc=(e.k==='salvo'||e.k==='emparelhado')&&PN.vst[(e.vst||{}).id]?pnVeredicto(t,PN.vst[e.vst.id]):null;
 const tit={falta:'Por confirmar — falta a VST',novo:'VST de '+pnDd((e.vst||{}).date)+' por emparelhar',antiga:'Por confirmar',emparelhado:'Emparelhado',salvo:vdc&&vdc.k!=='ok'?'Gravado · '+(vdc.k==='no'?'não confirma':'a confirmar'):'Verificado e gravado'}[e.k]||'';
 return '<section class="pn"><header><b>'+m+'</b><span>'+tit+'</span></header><div class="passos">'+['Teste','VST','Emparelhado','Verificado','Gravado'].map((l,i)=>'<div class="passo '+passos[i]+'"><b>'+l+'</b></div>').join('')+'</div>'+corpo+'</section>';
}
// teste a que a VST está ligada (pode não ser o mais recente)
function pnTesteDaVst(e){const id=e.par?e.par.moxy_activity_id:e.teste.id;const t=pnTeste(id);if(!t)pnCarregarTeste(id);return t}
function pnMlssVst(dv){const ml=dv.mlss||{};
 if(ml.mlss_entre) return {r:ml.mlss_entre,txt:'MLSS da VST '+pnR(ml.mlss_entre[0])+'–'+pnR(ml.mlss_entre[1])+' W'};
 if(ml.limite_superior) return {r:[0,ml.limite_superior],txt:'MLSS da VST abaixo de '+pnR(ml.limite_superior)+' W'};
 return {r:null,txt:''}}
function pnVstGraficos(e){
 const dv=PN.vst[e.vst.id]; if(!dv){pnCarregarVst(e.vst.id);return '<p class="carrega">a ler os blocos da VST…</p>'}
 if(dv.status!=='ok') return '<div class="vazio">'+pnEsc(dv.mensagem||'sem dados nesta VST')+'</div>';
 const d=PN.dados[e.vst.id]; pnCarregarDados(e.vst.id);
 const bl=dv.blocos||[],t=pnTesteDaVst(e);
 return pnBotoesCanais('vst',d&&!d.erro?d.inval:[])
 +'<div class="pn" style="padding:8px">'+(d?(d.erro?'<div class="vazio">'+pnEsc(d.erro)+'</div>':'<svg class="graf" id="pnVs1" role="img" aria-label="VST por canal"></svg>'):'<p class="carrega">a ler a VST…</p>')
 +'<div class="leg"><span><i style="background:rgba(210,142,5,.55);height:9px"></i>blocos à volta do BP1</span><span><i style="background:rgba(235,98,99,.55);height:9px"></i>blocos à volta do BP2</span><span><i style="background:#d28e05"></i>BP1 do teste</span><span><i style="background:#eb6263"></i>BP2 do teste</span><span><i style="background:rgba(51,140,237,.5);height:9px"></i>MLSS que esta VST mostra</span></div></div>'
 +'<div class="g2" style="margin-top:16px"><div class="pn"><h2 style="font-size:16px">Deriva de cada bloco, contra a potência</h2>'+pnChipsDer()+'<svg class="graf" id="pnVs3" style="margin-top:8px" role="img" aria-label="Deriva de cada bloco por potência"></svg>'
 +'<p class="mut">Cada ponto é um bloco; verde estabiliza, vermelho deriva. '+pnDerSinal(dv)[PN.derK].nota+' BP1/BP2: do teste'+(t?' de '+pnDd(t.data):'')+'; faixa azul: o MLSS que esta VST mostra.</p>'+pnDerTabela(dv,t)+'</div>'
 +'<div class="pn"><h2 style="font-size:16px">Teste × VST à mesma potência</h2>'+pnChipsMet('pnXc',PN.xcanal)
 +'<svg class="graf" id="pnVs4" style="margin-top:8px" role="img" aria-label="Teste e VST por potência"></svg><div class="leg"><span>● degrau do teste (último minuto)</span><span>◆ bloco da VST (último minuto)</span><span>RPE: o que marcaste no fim de cada degrau e bloco</span></div></div></div>'
 +'<details class="pndet2"><summary>Blocos da VST</summary><table><thead><tr><th>#</th><th class="n">W</th><th>grupo</th><th class="n">SmO2 início→fim</th><th class="n">deriva %/min</th><th class="n">FC fim</th><th class="n">RPE</th></tr></thead><tbody>'
 +bl.map((b,i)=>'<tr><td>'+(i+1)+'</td><td class="n">'+pnR(b.w)+'</td><td>'+(b.grupo?String(b.grupo).toUpperCase():'—')+'</td><td class="n">'+pnF(b.smo2_ini)+' → '+pnF(b.smo2_fim)+'</td><td class="n" style="color:'+(b.declive==null?'':(b.padrao==='desce até ao fim'?PN_COR.bp2:PN_COR.ok))+'">'+pnF(b.declive,2)+'</td><td class="n">'+pnR(b.bpm_fim)+'</td><td class="n">'+(b.rpe??'—')+'</td></tr>').join('')
 +'</tbody></table></details>';
}
const PN_COL_DEGRAU={smo2:1,heartrate:2,rpe:3,dfa_a1:4},PN_COL_VST={smo2:'smo2_fim',heartrate:'bpm_fim',rpe:'rpe'};
function pnPosVst(){
 const e=pnEstadoMod(PN.mod); if(!e.vst) return; const dv=PN.vst[e.vst.id]; if(!dv||dv.status!=='ok') return;
 const t=pnTesteDaVst(e),bp=t&&t.ok&&t.consenso?[t.bp1[0],t.bp2[0]]:[],ml=pnMlssVst(dv),bl=dv.blocos||[],d=PN.dados[e.vst.id];
 const cor=g=>g==='bp2'?'rgba(235,98,99,.2)':(g==='bp1'?'rgba(210,142,5,.2)':'rgba(120,120,120,.14)');
 if(d&&!d.erro) pnFaixas(document.getElementById('pnVs1'),{serie:d.serie,canais:PN.on.vst,inval:d.inval,bp:bp,mlss:ml.r,mlssTxt:ml.txt,
  blocos:bl.map((b,i)=>({t0:b.t0,t1:b.t1,cor:cor(b.grupo),lab:'bloco '+(i+1)+' · '+pnR(b.w)+' W · '+(b.padrao||'curto demais')}))});
 const xc=document.getElementById('pnXc');if(xc)xc.querySelectorAll('[data-x]').forEach(b=>b.onclick=()=>{PN.xcanal=b.dataset.x;pnRender()});
 // deriva por potência: o sinal escolhido nos botões
 const dc=document.getElementById('pnDk');if(dc)dc.querySelectorAll('[data-x]').forEach(b=>b.onclick=()=>{PN.derK=b.dataset.x;pnRender()});
 const el=document.getElementById('pnVs3'); if(el){const S=pnDerSinal(dv)[PN.derK],B=bl.filter(b=>b[S.campo]!=null&&b.w!=null);
  if(!B.length) el.innerHTML='<text x="20" y="30" fill="#a9a69e">'+(PN.derK==='smo2'?'blocos curtos demais para medir a deriva':'sem '+S.nome+' válida nesta VST')+'</text>';
  else{const ws=B.map(b=>b.w).concat(bp),x0=Math.floor((Math.min(...ws)-15)/10)*10,x1=Math.ceil((Math.max(...ws)+15)/10)*10;
   const ey=pnEscalaY(B.map(b=>b[S.campo]).concat([S.corte,0]),'x');
   const g=pnEixo(el,{tit:S.nome+' ('+S.un+')',x0:x0,x1:x1,y0:ey.y0,y1:ey.y1,yt:ey.yt,yf:v=>pnF(v,1),xt:pnPassos(x0,x1,Math.max(1,Math.round((x1-x0)/20)))});let h=g.h;
   if(ml.r){const a=Math.max(x0,ml.r[0]),b=Math.min(x1,ml.r[1]);if(b>a)h+='<rect x="'+g.X(a)+'" y="'+g.PT+'" width="'+(g.X(b)-g.X(a))+'" height="'+(g.H-g.PT-g.PB)+'" fill="#338ced" fill-opacity=".16"/>'}
   h+='<line x1="'+g.PL+'" x2="'+(g.W-g.PR)+'" y1="'+g.Y(0)+'" y2="'+g.Y(0)+'" stroke="#6e7681"/><line x1="'+g.PL+'" x2="'+(g.W-g.PR)+'" y1="'+g.Y(S.corte)+'" y2="'+g.Y(S.corte)+'" stroke="#ece6da" stroke-dasharray="5 4"/><text x="'+(g.PL+4)+'" y="'+(g.Y(S.corte)-4)+'" fill="#ece6da" font-size="11">'+(S.corte>0?'+':'−')+pnF(Math.abs(S.corte),1)+' '+S.un+'</text>';
   if(bp.length)h+=pnLinhaV(g,bp[0],'BP1 '+pnR(bp[0]),PN_COR.bp1)+pnLinhaV(g,bp[1],'BP2 '+pnR(bp[1]),PN_COR.bp2);
   B.forEach(b=>{const ok=S.estavel(b[S.campo]);h+='<circle data-tip="'+pnEsc(pnR(b.w)+' W · '+S.nome+' '+pnF(b[S.campo],2)+' '+S.un+' · '+(ok?'estabiliza':'deriva'))+'" cx="'+g.X(b.w)+'" cy="'+g.Y(b[S.campo])+'" r="7" fill="'+(ok?PN_COR.ok:PN_COR.bp2)+'" stroke="#1e2125" stroke-width="2"/>'});
   el.innerHTML=h;pnLigarTip(el)}}
 // teste × VST à mesma potência
 const ex=document.getElementById('pnVs4'); if(!ex) return;
 const k=PN.xcanal,M=PN_MET[k];
 const tv=t&&t.ok?(pnPontosDegrau(t,k)||[]):[];
 const vv=bl.map(b=>({w:b.w,v:k in PN_COL_VST?b[PN_COL_VST[k]]:(d&&!d.erro&&!(d.inval||[]).includes(k)?pnMedia(d.serie,k,b.t1-60,b.t1):null)})).filter(p=>p.w!=null&&p.v!=null);
 const A=tv.concat(vv); if(!A.length){ex.innerHTML='<text x="20" y="30" fill="#a9a69e">sem '+M[0]+' para comparar</text>';ex.setAttribute('height',50);return}
 const ws=A.map(p=>p.w).concat(bp),ey=pnEscalaY(A.map(p=>p.v),k),dec=k==='dfa_a1'?2:0;
 const g=pnEixo(ex,{tit:M[0]+(M[1]?' ('+M[1]+')':''),x0:Math.min(...ws)-10,x1:Math.max(...ws)+10,y0:ey.y0,y1:ey.y1,yt:ey.yt,yf:v=>pnF(v,dec),xt:[...new Set(ws.map(w=>Math.round(w/20)*20))].sort((a,b)=>a-b)});
 let h=g.h; if(bp.length)h+=pnLinhaV(g,bp[0],'BP1',PN_COR.bp1)+pnLinhaV(g,bp[1],'BP2',PN_COR.bp2);
 const ts=tv.slice().sort((a,b)=>a.w-b.w);if(ts.length>1)h+='<polyline points="'+ts.map(p=>g.X(p.w)+','+g.Y(p.v)).join(' ')+'" fill="none" stroke="#ece6da" stroke-opacity=".5" stroke-width="1.5"/>';
 ts.forEach(p=>h+='<circle data-tip="'+pnEsc('Teste · '+pnR(p.w)+' W · '+M[0]+' '+pnF(p.v,M[3])+' '+M[1])+'" cx="'+g.X(p.w)+'" cy="'+g.Y(p.v)+'" r="5" fill="#ece6da" stroke="#1e2125" stroke-width="2"/>');
 vv.forEach(p=>h+='<rect data-tip="'+pnEsc('VST · '+pnR(p.w)+' W · '+M[0]+' '+pnF(p.v,M[3])+' '+M[1])+'" x="'+(g.X(p.w)-5)+'" y="'+(g.Y(p.v)-5)+'" width="10" height="10" transform="rotate(45 '+g.X(p.w)+' '+g.Y(p.v)+')" fill="'+M[2]+'" stroke="#1e2125" stroke-width="2"/>');
 ex.innerHTML=h;pnLigarTip(ex);
}
// Sinais de deriva da VST: SmO2 (desde 35% do bloco), FC e fR (desde 90 s).
// Cortes vindos do servidor (metodos_blocos); a fR é o 3.º sinal, a validar.
function pnDerSinal(dv){const c=dv.criterio||{},es=c.estavel_abaixo_de||0.5,fc=c.fc_max_por_min||2,fr=c.fr_max_por_min||2,d90=c.deriva_desde_s||90;
 return {smo2:{nome:'SmO2',campo:'declive',un:'%/min',corte:-es,estavel:v=>v>=-es,nota:'SmO2: acima da linha −'+pnF(es,1)+' %/min estabiliza; ignora os primeiros '+(c.transiente_pct||35)+'% do bloco.'},
  fc:{nome:'FC',campo:'fc_der',un:'bpm/min',corte:fc,estavel:v=>v<=fc,nota:'FC: abaixo de +'+pnF(fc,1)+' bpm/min estabiliza, desde os '+d90+' s do bloco. Em blocos de 4–6 min ainda entra parte da subida inicial.'},
  fr:{nome:'fR',campo:'fr_der',un:'resp/min por min',corte:fr,estavel:v=>v<fr,nota:'fR (3.º sinal): abaixo de +'+pnF(fr,1)+' resp/min por minuto estabiliza, desde os '+d90+' s. Corte tirado do backtest de 12/2026, ainda por validar; no Row e no Ski a fR acompanha a cadência.'}}}
function pnChipsDer(){return '<div class="chips" id="pnDk" role="group" aria-label="Sinal de deriva">'+[['smo2','SmO2'],['fc','FC'],['fr','fR']].map(([k,l])=>'<button data-x="'+k+'" class="'+(PN.derK===k?'on':'')+'" aria-pressed="'+(PN.derK===k)+'">'+l+'</button>').join('')+'</div>'}
// Por sinal: os blocos abaixo do BP2 estabilizam e os de cima derivam?
function pnDerTabela(dv,t){if(!t||!t.ok||!t.consenso)return '';const bp2=t.bp2[0],S=pnDerSinal(dv),sn=dv.sinais||{};
 const inf=k=>{const x=sn[k];return !x||x.rho==null?'<span class="mut">—</span>':(x.informa?'sim':'<span class="mut">não</span>')+' <span class="mut">ρ '+pnF(x.rho,2)+'</span>'};
 const lin=Object.keys(S).map(k=>{const s=S[k],B=(dv.blocos||[]).filter(b=>b[s.campo]!=null&&b.w!=null);if(!B.length)return '<tr><td>'+s.nome+'</td><td class="n mut" colspan="4">sem dados</td></tr>';
  const ab=B.filter(b=>b.w<bp2-3),ac=B.filter(b=>b.w>=bp2-3),e=ab.filter(b=>s.estavel(b[s.campo])).length,d=ac.filter(b=>!s.estavel(b[s.campo])).length;
  return '<tr><td>'+s.nome+'</td><td>'+inf(k)+'</td><td class="n">'+e+'/'+ab.length+'</td><td class="n">'+d+'/'+ac.length+'</td><td class="n"><b>'+(e+d)+'/'+B.length+'</b></td></tr>'}).join('');
 return '<table style="margin-top:8px"><thead><tr><th>Sinal</th><th>informa esta VST?</th><th class="n">abaixo do BP2 estabilizam <span class="mut">(pela potência)</span></th><th class="n">no BP2 ou acima derivam</th><th class="n">concordam</th></tr></thead><tbody>'+lin+'</tbody></table><p class="mut">Um sinal informa a VST quando a sua deriva cresce com a potência dos blocos (ρ ≥ '+pnF((dv.criterio||{}).rho_informa||0.5,1)+'); o veredicto é a maioria dos sinais que informam. Cortes a validar.</p>'}
function pnHistoricoVst(){if(!PN.pares.length) return '';
 return '<div class="pn" style="margin-top:16px"><h2>Verificações gravadas</h2><table><thead><tr><th>Modalidade</th><th>VST</th><th>Teste Moxy</th><th>Gravado</th><th>Gravado pelo método anterior (FC/RPE)</th></tr></thead><tbody>'
 +PN.pares.map(p=>{const v=PN.vstLista.find(x=>x.id===p.vst_activity_id)||{};const s=(PN.sessoes||[]).find(x=>x.id===p.moxy_activity_id)||{};
  return '<tr><td>'+pnEsc(p.modalidade||pnModDe(v.type)||'—')+'</td><td>'+pnDd(v.date)+'</td><td>'+pnDd(s.data)+'</td><td>'+(p.analisado_em?pnDd(String(p.analisado_em).slice(0,10)):'<span class="mut">não</span>')+'</td><td class="mut">'+(p.bp1_status?'BP1 '+pnEsc(String(p.bp1_status).toLowerCase())+' · BP2 '+pnEsc(String(p.bp2_status||'—').toLowerCase()):'—')+'</td></tr>'}).join('')
 +'</tbody></table><p class="mut" style="margin-top:8px">Cada «Gravar» só cria uma versão nova quando o resultado muda; as versões anteriores ficam no histórico (moxy_vst_historico.db).</p></div>'}

// ── acções (botões explícitos) ───────────────────────────────────────────
function pnHora(){return new Date().toTimeString().slice(0,5)}
const PN_AV_IC={trab:'<svg class="roda" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-opacity=".3" stroke-width="2"/><path d="M8 2a6 6 0 0 1 6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
 ok:PN_ICON.ok,erro:PN_ICON.no,aviso:PN_ICON.esp,
 x:'<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 2.5l7 7M9.5 2.5l-7 7" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>'};
let PN_AV=null;
// Aviso fixo no topo (em baixo no telemóvel). tipo: '' a trabalhar, ok, aviso, erro.
// O de sucesso some ao fim de 6 s; os outros ficam até se fecharem.
function pnMsg(t,tipo){
 const e=document.getElementById('pnAviso');if(!e)return;clearTimeout(PN_AV);
 if(!t){e.className='';e.innerHTML='';return}
 const k=tipo||'trab';e.setAttribute('aria-live',k==='erro'?'assertive':'polite');e.className='on '+k;
 e.innerHTML=PN_AV_IC[k]+'<span class="tx">'+pnEsc(t)+'</span>'+(k==='ok'||k==='trab'?'':'<button class="x" aria-label="fechar aviso">'+PN_AV_IC.x+'</button>');
 const x=e.querySelector('.x');if(x)x.onclick=()=>pnMsg('');
 if(k==='ok')PN_AV=setTimeout(()=>pnMsg(''),6000);
}
// Pergunta no lugar do aviso, em vez do confirm() do browser.
// Resolve com false, ou com o valor do <select> da pergunta (ou true).
function pnConfirmar(html,sim,perigo){return new Promise(function(res){
 const e=document.getElementById('pnAviso');clearTimeout(PN_AV);e.className='on pergunta';e.setAttribute('aria-live','polite');
 e.innerHTML='<span class="tx">'+html+'</span><span class="bt"><button class="pnbtn" data-r="0">Cancelar</button><button class="pnbtn '+(perigo?'perigo':'pri')+'" data-r="1">'+pnEsc(sim)+'</button></span>';
 const esc=ev=>{if(ev.key==='Escape')fim(false)};
 function fim(v){document.removeEventListener('keydown',esc);const sel=e.querySelector('select');const r=v?(sel?sel.value:true):false;pnMsg('');res(r)}
 document.addEventListener('keydown',esc);
 e.querySelectorAll('[data-r]').forEach(b=>b.onclick=()=>fim(b.dataset.r==='1'));
 (e.querySelector('select')||e.querySelector(perigo?'[data-r="0"]':'[data-r="1"]')).focus();
})}
// Uma acção de cada vez por botão: o botão fica «A gravar…» e desligado e,
// no fim, mostra «Gravado hh:mm» (ou «Falhou») durante 5 s.
// fn devolve {txt, tipo, rot}, ou nada quando foi cancelada.
function pnAcao(k,ocup,fn){
 if(PN.ocup[k]) return Promise.resolve();
 PN.ocup[k]=ocup;delete PN.feito[k];pnBotoes();pnMsg(ocup+'…');
 return Promise.resolve().then(fn).then(function(r){delete PN.ocup[k];
   if(!r){pnMsg('');return}
   PN.feito[k]={ok:r.tipo!=='erro',h:pnHora(),rot:r.rot};pnMsg(r.txt,r.tipo||'ok');
  },function(e){delete PN.ocup[k];PN.feito[k]={ok:false};pnMsg('Não foi possível: '+e.message,'erro')})
  .then(function(){pnBotoes();setTimeout(()=>{delete PN.feito[k];pnBotoes()},5000)});
}
function pnBotoes(){document.querySelectorAll('[data-acao]').forEach(function(b){const k=b.dataset.acao;
 if(b.dataset.rot==null){b.dataset.rot=b.textContent;if(b.dataset.dis==null)b.dataset.dis=b.disabled?'1':'0'}
 const o=PN.ocup[k],f=PN.feito[k];
 b.classList.toggle('ocup',!!o);b.classList.toggle('feito',!o&&!!(f&&f.ok));b.classList.toggle('falhou',!o&&!!(f&&!f.ok));
 if(o){b.disabled=true;b.setAttribute('aria-busy','true');b.innerHTML=PN_AV_IC.trab+' '+pnEsc(o)+'…';return}
 b.removeAttribute('aria-busy');b.disabled=b.dataset.dis==='1';
 if(f)b.innerHTML=(f.ok?PN_ICON.ok+' '+pnEsc(f.rot||'Gravado')+' '+f.h:PN_ICON.no+' Falhou, tentar de novo');else b.textContent=b.dataset.rot;
})}
// o veredicto antigo fica no ecrã até chegar o novo
function pnRefrescarVst(vid){return pnJson('/api/moxy/painel/vst/'+encodeURIComponent(vid)).then(d=>{PN.vst[vid]=d}).catch(()=>{})}
function pnInvalidarVst(vid){delete PN.vst[vid]}
function pnPostPar(vid,mid,forcar){return pnPost('/api/moxy/vst/conjunto',{vst_activity_id:vid,moxy_activity_id:mid,forcar_vinculo:!!forcar})}
function pnEmparelhar(vid,mid){
 if(!vid||!mid) return;
 return pnAcao('par:'+vid,'A emparelhar',()=>pnPostPar(vid,mid,false).then(function(d){
  if(d.status!=='vinculo_existente') return d;
  const s=(PN.sessoes||[]).find(x=>x.id===d.moxy_activity_id_atual)||{};
  return pnConfirmar('Esta VST já está ligada ao teste de '+pnDd(s.data)+'. Trocar para o teste escolhido? O resultado gravado do par antigo deixa de aparecer; as versões antigas ficam no histórico.','Trocar o par')
   .then(ok=>ok?pnPostPar(vid,mid,true):null);
 }).then(function(d){
  if(!d) return {txt:'O par ficou como estava.',tipo:'ok',rot:'Mantido'};
  if(d.status!=='ok'&&d.status!=='gravado_sem_upload') return {txt:'Não foi emparelhado: '+(d.mensagem||d.status),tipo:'erro'};
  pnInvalidarVst(vid);
  return pnCarregarPares().then(()=>{PN.mod=pnModDe((PN.vstLista.find(v=>v.id===vid)||{}).type)||PN.mod;pnRender()})
   .then(()=>({txt:(d.vinculo==='trocado'?'Par trocado.':'Emparelhado.')+' Confere os gráficos e carrega em «Gravar verificação».',tipo:'ok',rot:'Emparelhado'}));
 }));
}
function pnTrocarPar(vid,m){
 const v=PN.vstLista.find(x=>x.id===vid)||{};const par=pnParDaVst(vid)||{};
 const op=pnSessoesMod(m).filter(s=>s.id!==par.moxy_activity_id&&(s.data||'')<=(v.date||'9999'));
 if(!op.length){pnMsg('Não há outro teste '+m+' anterior a esta VST.','aviso');return}
 pnConfirmar('<label>Ligar a VST de '+pnDd(v.date)+' ao teste <select>'+op.slice(0,8).map(s=>'<option value="'+pnEsc(s.id)+'">'+pnDd(s.data)+'</option>').join('')+'</select></label>. O resultado gravado do par antigo deixa de aparecer.','Trocar o par').then(function(sid){
  if(!sid) return;
  pnAcao('troca:'+vid,'A trocar',()=>pnPostPar(vid,sid,true).then(function(d){
   if(d.status!=='ok'&&d.status!=='gravado_sem_upload') return {txt:'O par não foi trocado: '+(d.mensagem||d.status),tipo:'erro'};
   pnInvalidarVst(vid);
   return pnCarregarPares().then(pnRender).then(()=>({txt:'Par trocado. Falta gravar a verificação.',tipo:'ok',rot:'Trocado'}));
  }));
 });
}
function pnSalvarVst(vid){
 return pnAcao('vst:'+vid,'A calcular e gravar',function(){
  const ctl=new AbortController(); const to=setTimeout(()=>ctl.abort(),150000);
  pnMsg('A calcular e gravar a verificação. Pode demorar até 2 min…');
  return pnJson('/api/moxy/vst/comparar/'+encodeURIComponent(vid)+'?persistir=1',{signal:ctl.signal}).then(function(d){
   clearTimeout(to);
   if(d.status!=='ok'||d.persistido!==true) return {txt:'A verificação não foi gravada: '+(d.erro_persistencia||d.mensagem||'erro'),tipo:'erro'};
   PN.vstAgora[vid]=pnHora();
   const parcial=d.legado_gravado===false;
   return pnCarregarPares().then(()=>pnRefrescarVst(vid)).then(pnRender).then(()=>(parcial
    ?{txt:'Gravada no histórico, mas a lista de verificações não foi actualizada: '+(d.erro_legado||'sem detalhe'),tipo:'aviso'}
    :{txt:'Verificação gravada às '+PN.vstAgora[vid]+'.',tipo:'ok'}));
  },function(e){clearTimeout(to);throw e.name==='AbortError'?new Error('passaram 2 min sem resposta do servidor'):e});
 });
}
function pnApagarVst(vid){
 const v=PN.vstLista.find(x=>x.id===vid)||{};
 pnConfirmar('Apagar o par e as verificações gravadas da VST de '+pnDd(v.date)+'? O RPE que marcaste nos blocos fica. Depois podes emparelhar e gravar de novo.','Apagar',true).then(function(ok){
  if(!ok) return;
  pnAcao('apagar:'+vid,'A apagar',()=>pnPost('/api/moxy/apagar_vst/'+encodeURIComponent(vid),{confirmar:true}).then(function(d){
   if(d.status==='erro') return {txt:'Não foi apagado: '+d.mensagem,tipo:'erro'};
   const a=d.apagados||{}; pnInvalidarVst(vid); delete PN.vstAgora[vid];
   return pnCarregarPares().then(pnRender).then(()=>({txt:'Apagado: '+(a.vst_conjuntos_legado||0)+' par e '+(a.vst_results||0)+' versões de resultado'+(d.status!=='ok'?' (Drive: '+(d.upload_detalhe||'sem upload')+')':'')+'.',tipo:d.status!=='ok'?'aviso':'ok',rot:'Apagado'}));
  }));
 });
}
function pnApagarAnalise(id){
 const s=(PN.sessoes||[]).find(x=>x.id===id)||{};
 pnConfirmar('Apagar a análise gravada do teste de '+pnDd(s.data)+' (versão '+pnEsc(pnVersao())+')? O corte e o RPE ficam. Podes recalcular e gravar de novo.','Apagar',true).then(function(ok){
  if(!ok) return;
  pnAcao('apagarA:'+id,'A apagar',()=>pnPost('/api/moxy/apagar_analise/'+encodeURIComponent(id),{confirmar:true}).then(function(d){
   if(d.status==='erro') return {txt:'Não foi apagado: '+d.mensagem,tipo:'erro'};
   const a=d.apagados||{}; delete PN.testes[id];
   return pnCarregarTeste(id).then(pnRender).then(()=>({txt:'Apagado: '+((a.moxy_limiares||0)+(a.moxy_analyses||0)+(a.moxy_analises||0))+' registo(s) do teste de '+pnDd(s.data)+'.',tipo:'ok',rot:'Apagado'}));
  }));
 });
}
function pnRecalcular(){
 return pnAcao('recalc','A recalcular',function(){PN.testes={};
  return pnCarregarPares().then(()=>Promise.all(pnMods().map(m=>pnCarregarTeste(pnUltimo(m)))))
   .then(()=>Promise.all(Object.keys(PN.vst).map(pnRefrescarVst))).then(pnRender)
   .then(()=>({txt:'Recalculado com os dados de agora. Nada foi gravado.',tipo:'ok',rot:'Recalculado'}));
 });
}
function pnGravarTodas(){
 const ver=pnVersao();
 pnConfirmar('Gravar a análise dos testes Moxy na versão '+pnEsc(ver)+'? Gravar de novo a mesma versão substitui, não duplica.','Gravar todas').then(function(ok){
  if(!ok) return;
  pnAcao('todas','A gravar',()=>pnJson('/api/moxy/gravar_todas',{method:'POST'}).then(function(d){
   if(d.status!=='ok') return {txt:'Não foi gravado: '+(d.mensagem||d.status),tipo:'erro'};
   PN.testes={};
   const n=d.n_gravadas||0,sal=d.n_saltadas||0,err=d.n_erros||0;
   const txt=n===0&&!err?'Nada a gravar: os '+sal+' testes já estavam na versão '+ver+'.'
    :n+' análise(s) gravada(s) na versão '+ver+(sal?'; '+sal+' já estavam em dia':'')+(err?'; '+err+' com erro':'')+'.';
   return Promise.all(pnMods().map(m=>pnCarregarTeste(pnUltimo(m)))).then(pnRender)
    .then(()=>({txt:txt,tipo:err?'aviso':'ok',rot:n===0&&!err?'Em dia':'Gravado'}));
  }));
 });
}

// ── Perfil e limitador ───────────────────────────────────────────────────
const PN_LIMS={
 entrega:{en:'Delivery',pt:'Entrega de O₂',c:'Entrega',quem:'coração e circulação',o:'o coração e a circulação não levam O₂ suficiente ao músculo; o músculo ainda conseguia usar mais',cor:PN_COR.smo2},
 utilizacao:{en:'Utilization',pt:'Utilização de O₂',c:'Utilização',quem:'músculo',o:'o O₂ chega, mas o músculo não o extrai nem o usa todo',cor:'#00a888'},
 respiratorio:{en:'Respiratory',pt:'Ventilação',c:'Ventilação',quem:'pulmões',o:'a ventilação não chega: acumula-se CO₂ ou o O₂ não é trocado no pulmão',cor:'#9887ef'}};
// sistema (rede causal) ou leitura do 5-1-5 → limitador. Espelha
// _SISTEMA_PARA_CHAVE (api_moxy.py) e o _voto de intervencoes.sintetizar.
const PN_SIS2LIM={cardiaco:'entrega','cardíaco':'entrega',fornecimento:'entrega',periferico:'utilizacao','periférico':'utilizacao',
 'utilização':'utilizacao',utilizacao:'utilizacao',pulmonar:'respiratorio',respiratorio:'respiratorio','respiratório':'respiratorio'};
const PN_SIS_NOME={cardiaco:'cardíaco',periferico:'periférico',respiratorio:'respiratório',autonomico:'autonómico'};
function pnTreinos(lim,t){
 const b1=pnR(t.bp1[0]),b2=pnR(t.bp2[0]),f1=t.bp1[1],f2=t.bp2[1];
 if(lim==='entrega') return [
  {n:'HIIT longo (4×4)',wr:'4 min : 3 min',razao:'≈ 1 : 0,75',como:'4–5 séries de 3–5 min <b>acima de '+b2+' W</b>'+(f2?' (FC a subir acima de '+pnR(f2)+' bpm)':'')+'; 2–3 min de recuperação ativa <b>abaixo de '+b1+' W</b>.',porque:'Mantém o coração perto do débito máximo tempo suficiente para ser estímulo de volume, não só de intensidade.',fonte:'Helgerud 2007'},
  {n:'30/30 ou 40/20 em blocos',wr:'30 s : 30 s · 40 s : 20 s',razao:'1 : 1 ou 2 : 1',como:'2–3 blocos de 10 min: esforço muito alto <b>acima de '+b2+' W</b> / leve <b>abaixo de '+b1+' W</b>.',porque:'O descanso curto mantém a FC perto do teto durante o bloco inteiro, com menos fadiga muscular que o contínuo.',fonte:'família Billat / Rønnestad'},
  {n:'Tempo longo entre BP1 e BP2 (D2)',wr:'10–30 min : 30–90 s',razao:'≈ 10 : 1 a 20 : 1',como:'2–6 séries <b>'+b1+'–'+b2+' W</b>'+(f1&&f2?' ('+pnR(f1)+'–'+pnR(f2)+' bpm)':'')+'; pausa curta.',porque:'Volume de base para o coração: enchimento e volume de ejeção, sem a fadiga do Z3.',fonte:'Peikon, zonas D1–D2'}];
 if(lim==='utilizacao') return [
  {n:'SIT 20/10',wr:'20 s : 10 s',razao:'2 : 1',como:'esforço máximo absoluto, rondas de vários minutos.',porque:'Empilha stress metabólico no músculo, que é o que treina a extração.',fonte:'Peikon'},
  {n:'HIIT local O₂-dependente',wr:'< 30 s : até à linha de base',razao:'variável',como:'sprint até o SmO2 chegar ao mínimo; recuperar até o SmO2 voltar.',porque:'Obriga o músculo a extrair no limite.',fonte:'Peikon'},
  {n:'Força a cadência baixa',wr:'séries curtas',razao:'—',como:'torque alto, cadência baixa, '+b1+'–'+b2+' W.',porque:'Obriga o músculo a puxar O₂.',fonte:'Peikon'}];
 return [
  {n:'EDT — dessaturação prolongada',wr:'até o SmO2 assentar : recuperação',razao:'variável',como:'potência fixa e rápida mas não máxima; parar quando o SmO2 deixar de descer.',porque:'Tempo a alta % do VO2pico sem o volume que o corpo não toleraria.',fonte:'Peikon, EDT'},
  {n:'Trabalho respiratório dedicado',wr:'fora do treino',razao:'—',como:'SpiroTiger ou equivalente.',porque:'Treina os músculos respiratórios diretamente.',fonte:'Peikon'},
  {n:'Base contínua com foco técnico',wr:'contínuo',razao:'—',como:'postura de costelas, diafragma e pélvis antes de subir a carga; '+b1+'–'+b2+' W.',porque:'A mecânica respiratória vem antes da carga.',fonte:'Peikon'}];
}
const PN_EVITAR={entrega:'Sprints curtos com descanso muito longo (10 s : 3 min, 1 : 18): o coração nunca chega perto do máximo. Isometria perto da falha: a pressão sobe e o coração ejeta menos.',utilizacao:'Recuperações longas (> 60–90 s) entre séries: quebram a acumulação de stress no músculo.',respiratorio:'Sprints muito curtos como estímulo principal; apneia ou Valsalva.'};
function pnWrBar(wr){const m=wr.match(/(\d+)\s*(s|min)[^:]*:\s*(\d+)\s*(s|min)/);if(!m)return '';const a=+m[1]*(m[2]==='min'?60:1),b=+m[3]*(m[4]==='min'?60:1),tot=a+b;
 let h='<div style="display:flex;height:12px;border-radius:3px;overflow:hidden;gap:2px" title="proporção trabalho : descanso">';for(let i=0;i<3;i++)h+='<div style="flex:'+(a/tot)+';background:#eb6263"></div><div style="flex:'+(b/tot)+';background:#2b2f35"></div>';
 return h+'</div><div class="leg" style="margin-top:3px"><span><i style="background:#eb6263;height:8px"></i>trabalho</span><span><i style="background:#2b2f35;height:8px"></i>descanso</span></div>'}
function pnLimDe(x){return PN_SIS2LIM[String(x||'').toLowerCase()]||null}
const PN_RESP={'Clear increase':'sobe claramente','Slight increase':'sobe ligeiramente','Steady':'estável','Slight decrease':'desce ligeiramente','Clear decrease':'desce claramente','No Delay':'sem atraso','>3 seconds':'atraso > 3 s'};
function pnSeta(r){const s=String(r||''),c=/increase/i.test(s)?PN_COR.fc:(/decrease/i.test(s)?PN_COR.smo2:PN_COR.tx2);
 const p=/increase/i.test(s)?'M6 12V3M2.5 6.5L6 3l3.5 3.5':(/decrease/i.test(s)?'M6 1v9M2.5 6.5L6 10l3.5-3.5':(/Steady|No Delay/i.test(s)?'M1 6h9M7 2.5L10.5 6 7 9.5':''));
 if(!p) return '<svg width="22" height="12" aria-hidden="true"></svg>';
 const dois=/Clear/.test(s);return '<svg width="22" height="12" viewBox="0 0 22 12" aria-hidden="true" style="vertical-align:-1px"><path d="'+p+'" fill="none" stroke="'+c+'" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'+(dois?'<path d="'+p+'" transform="translate(8 0)" fill="none" stroke="'+c+'" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>':'')+'</svg>'}
function pnTab515(eixo){return '<table><tbody>'+(eixo.detalhe||[]).map(q=>{
 return '<tr><td>'+pnEsc(q.pergunta)+'</td><td>'+pnEsc(q.texto)+'</td><td style="white-space:nowrap">'+pnSeta(q.resposta)+' '+pnEsc(PN_RESP[q.resposta]||q.resposta||'sem resposta medível')+'</td><td class="n">'+(q.pontos==null?'—':pnF(q.pontos)+' / '+q.max)+'</td></tr>'}).join('')+'</tbody></table>'}
function pnPlanoZonas(lim,t){
 const k=[lim,pnR(t.bp1[0]),pnR(t.bp2[0])].join('|'),p=PN.plano[k];
 if(!p){PN.plano[k]='…';pnJson('/api/moxy/intervencoes?plano_limitador='+encodeURIComponent(lim)+'&bp1_w='+t.bp1[0]+'&bp2_w='+t.bp2[0]+(t.bp1[1]?'&bp1_bpm='+t.bp1[1]:'')+(t.bp2[1]?'&bp2_bpm='+t.bp2[1]:''))
  .then(d=>{PN.plano[k]=d;pnAgendar()}).catch(e=>{PN.plano[k]={status:'erro',mensagem:e.message};pnAgendar()});return '<p class="carrega">a preparar o plano…</p>'}
 if(p==='…') return '<p class="carrega">a preparar o plano…</p>';
 if(p.status!=='ok') return '<div class="vazio">Sem plano por zona: '+pnEsc(p.mensagem||p.status)+'</div>';
 const fx=(r,u)=>!r?'—':(r[0]==null?'até '+pnR(r[1])+' '+u:(r[1]==null?'acima de '+pnR(r[0])+' '+u:pnR(r[0])+'–'+pnR(r[1])+' '+u));
 return '<div class="g3">'+['zona1','zona2','zona3'].map((z,i)=>{const Z=(p.zonas||{})[z]||{};
  return '<section class="pn zona" style="border-color:'+PN_ZC[i]+'"><header><b>Z'+(i+1)+'</b><span>'+fx(Z.watts,'W')+' · '+fx(Z.bpm,'bpm')+'</span></header>'
  +(Z.protocolos||[]).map(x=>'<p style="margin:0 0 6px;color:#e8e6e1"><b>'+pnEsc(x.nome)+'</b>'+(String(x.nome||'').toLowerCase().includes(String(x.tipo||'').toLowerCase())?'':' <span class="mut">'+pnEsc(x.tipo)+'</span>')+'<br><span class="mut">'+pnEsc(x.como)+'</span></p>').join('')
  +((Z.evitar||[]).length?'<p style="margin:6px 0 0;color:var(--tx2);font-size:13px"><b style="color:var(--tx)">Evitar:</b> '+Z.evitar.map(x=>'<span title="'+pnEsc(x.porque||'')+'">'+pnEsc(x.o_que||x)+'</span>').join(' · ')+'</p>':'')+'</section>'}).join('')+'</div>'}
function pnVPer(){
 const m=PN.mod; const t=pnTeste(pnUltimo(m));
 pnCarregarVarios(pnSessoesMod(m).map(s=>s.id));
 let h='<div class="row">'+pnChips();
 if(!t) return h+'</div><p class="carrega">a calcular…</p>';
 if(!t.ok||!t.consenso) return h+'</div><div class="vazio">O teste mais recente de '+m+' não tem BP1/BP2: sem números para os treinos.</div>';
 const sn=t.sintese||{},c5=t.cinco||{},fora=(c5.excluidos||[]).includes('thb');
 const lim=sn.limitador||PN_SIS2LIM[(t.rede||[])[0]]||null,conc=!!sn.unanime;
 const hist=pnSessoesMod(m).map(s=>pnTeste(s.id)).filter(x=>x&&x.ok&&x.sintese&&x.sintese.limitador);
 const iguais=lim?hist.filter(x=>x.sintese.limitador===lim).length:0;
 h+='<span class="mut">teste de '+pnDd(t.data)+(lim?' · '+iguais+' de '+hist.length+' testes '+m+' dão o mesmo limitador':'')+'</span></div>';
 h+='<div class="g3" style="margin-bottom:16px">'+['entrega','utilizacao','respiratorio'].map(k=>{const X=PN_LIMS[k],on=k===lim;
  return '<section class="pn" style="'+(on?'border-color:'+X.cor+';background:color-mix(in srgb,'+X.cor+' 9%,#1e2125)':'background:var(--asf)')+'"><header><b style="'+(on?'':'color:var(--tx2)')+'">'+X.pt+'</b><span>'+(on?'<span style="color:'+X.cor+';font-weight:700">'+(conc?'limitador deste teste':'provável, a confirmar')+'</span>':'<span class="tag" style="border:1px solid var(--risca)">'+X.en+'</span>')+'</span></header><p style="margin:0 0 6px;color:'+(on?'#e8e6e1':'var(--tx2)')+'">'+X.quem+(on?' · <span class="mut">'+X.en+'</span>':'')+'</p><p class="mut" style="margin:0">'+X.o+'.</p></section>'}).join('')+'</div>';
 // os métodos votam
 const voto=(met,lido,nota)=>{const k=pnLimDe(lido);return '<div class="voto"><div><b>'+met+'</b><br><span class="mut">'+nota+'</span></div><div class="res" style="color:'+(k?PN_LIMS[k].cor:PN_COR.tx2)+'">'+(k?PN_LIMS[k].c:'sem voto'+(lido?' ('+pnEsc(lido)+')':''))+'</div></div>'};
 const ctrl=t.ctrl||{},us=c5.us||{},pc=c5.pc||{};
 const vt=sn.votos||{};
 h+='<div class="g2"><div class="pn"><h2>Os métodos votam</h2>'
  +voto('Rede causal (Granger)',(t.rede||[])[0],'que sinal muda primeiro e arrasta os outros'+(ctrl.cardiaco!=null?' · cardíaco '+pnR(ctrl.cardiaco)+'%':''))
  +voto('5-1-5 · eixo U/S',us.limitador,'SmO2 de trabalho e as suas tendências'+(us.pontos!=null?' · '+pnF(us.pontos,0)+'/'+us.max:''))
  +voto('5-1-5 · eixo P/C',pc.limitador,(fora?'sem as perguntas do THb (canal inválido) · ':'')+'THb, SmO2 e FC de repouso'+(pc.score!=null?' · '+pnF(pc.score,2):''))
  +'<div class="voto"><div><b>Padrão Peikon</b><br><span class="mut">SmO2 a descer até ao fim e FC sem platô; sem SpO2 não separa Entrega de Ventilação</span></div><div class="res" style="color:#a9a69e">não vota</div></div>'
  +'<div class="voto"><div><b>Perfil de resposta (Arnold)</b><br><span class="mut">'+pnEsc(t.perfil||'—')+(t.perfil==='monotónico'?': o BP1 ancora em potência e FC, não no SmO2':(t.perfil==='parabólico'?': o SmO2 sobe até ao BP1 e depois desce':''))+'</span></div><div class="res" style="color:#a9a69e">não vota</div></div></div>'
  +'<div class="pn"><h2>Resultado</h2>'+(lim?(conc?'<div class="grande" style="color:'+PN_LIMS[lim].cor+'">'+PN_LIMS[lim].pt+'</div>':'<div class="grande">Inconclusivo</div><p style="margin:-2px 0 6px;color:#e8e6e1">inclina para <b style="color:'+PN_LIMS[lim].cor+'">'+PN_LIMS[lim].pt+'</b> <span class="mut">('+PN_LIMS[lim].en+')</span></p>')+'<p>'+pnEsc(sn.concordancia||'')+' · confiança '+pnEsc(sn.confianca||'—')+'</p>':'<div class="grande">Sem limitador dominante</div>')
  +(sn.erro?'<div class="aviso">'+PN_ICON.esp+'<span>A síntese falhou ('+pnEsc(sn.erro)+'); o limitador vem só da rede causal.</span></div>':'')
  +(lim&&conc?'<div class="aviso bom">'+PN_ICON.ok+'<span><b>Os métodos concordam.</b> Os 3 treinos de '+PN_LIMS[lim].c+' abaixo valem para este teste.</span></div>':'')
  +(lim&&!conc&&Object.keys(vt).length>1?'<div class="aviso">'+PN_ICON.esp+'<span><b>Os métodos discordam</b> ('+Object.entries(vt).map(([k,n])=>(PN_LIMS[k]||{c:k}).c+' '+n).join(' · ')+'). Um teste não chega: trabalhar as fundações e repetir. Os treinos de '+PN_LIMS[lim].c+' ficam como «a confirmar».</span></div>':'')
  +(fora?'<div class="aviso">'+PN_ICON.esp+'<span><b>THb inválido neste teste.</b> As 4 perguntas do THb ficam fora do 5-1-5.</span></div>':'')
  +(!conc&&(sn.fundacoes||[]).length?'<details class="pndet2" open><summary>Fundações</summary><ul style="margin:4px 0 0 18px;padding:0">'+sn.fundacoes.map(f=>'<li><b>'+pnEsc(f.item)+'</b> <span class="mut">'+pnEsc(f.porque)+'</span></li>').join('')+'</ul></details>':'')
  +'</div></div>';
 if(lim){const L=PN_LIMS[lim],T=pnTreinos(lim,t);
  h+='<h2 style="margin:22px 0 4px">3 treinos que encaixam com '+L.pt+' · '+m+(conc?'':' <span class="tag inval">a confirmar</span>')+'</h2><p class="mut" style="margin:0 0 10px">Potências e FC do teste de '+pnDd(t.data)+'. Work : rest = trabalho : descanso.</p><div class="g3">'
   +T.map((x,i)=>'<section class="pn"><header><b style="font-size:19px">'+(i+1)+'. '+x.n+'</b></header><div class="wr"><span class="mut">work : rest</span><b>'+x.wr+'</b><span class="mut" style="margin-left:auto">'+x.razao+'</span></div>'+pnWrBar(x.wr)+'<p style="font-size:13.5px;color:#e8e6e1;margin:8px 0 6px">'+x.como+'</p><p class="mut" style="margin:0">'+x.porque+' <i>('+x.fonte+')</i></p></section>').join('')+'</div>';
  h+='<div class="aviso neutro" style="margin-top:14px">'+PN_ICON.esp+'<span><b>Evitar com '+L.c+':</b> '+PN_EVITAR[lim]+'</span></div>';
  h+='<h2 style="margin:22px 0 8px">Plano por zona · '+m+'</h2>'+pnPlanoZonas(lim,t);}
 else h+='<div class="vazio" style="margin-top:16px">Nenhum método aponta um sistema: sem treino específico. Trabalho de base (D1 e D2) e fundações.</div>';
 // 5-1-5
 if(us.detalhe||pc.detalhe) h+='<div class="pn" style="margin-top:18px"><h2>5-1-5: o que o SmO2, o THb e a FC fazem ao longo do teste</h2><p class="mut">Tendências de repouso, de trabalho e entre blocos, dentro do intervalo analisado.'+(fora?' As perguntas do THb (6A, 7A, 8A, 9) ficam fora: o THb é inválido neste teste.':'')+'</p>'
  +'<div class="g2 igual"><div><h3 style="font-size:15px">Eixo U/S → <span style="color:'+((PN_LIMS[pnLimDe(us.limitador)]||{}).cor||PN_COR.tx2)+'">'+pnEsc(us.limitador||'—')+'</span></h3>'+pnTab515(us)+'</div>'
  +'<div><h3 style="font-size:15px">Eixo P/C → <span style="color:'+((PN_LIMS[pnLimDe(pc.limitador)]||{}).cor||PN_COR.tx2)+'">'+pnEsc(pc.limitador||'—')+'</span> <span class="mut">('+pnF(pc.score,2)+'; cardíaco ≤ −0,15, pulmonar ≥ 0,35)</span></h3>'+pnTab515(pc)+'</div></div></div>';
 // rede causal
 h+='<div class="g2" style="margin-top:18px"><div class="pn"><h2>Rede causal: quanto cada sistema controla os outros</h2>'+Object.entries(ctrl).sort((a,b)=>b[1]-a[1]).map(([k,v])=>'<div class="barra"><span>'+pnEsc(PN_SIS_NOME[k]||k)+'</span><div><i style="width:'+Math.max(0,Math.min(100,v))+'%;background:'+((PN_LIMS[PN_SIS2LIM[k]]||{}).cor||'#6e7681')+'"></i></div><span class="n">'+pnR(v)+'%</span></div>').join('')
  +'<p class="mut" style="margin-top:8px">'+pnEsc((t.rede||[])[1]||'')+'</p><p class="mut">Um teste mostra o que está <i>limitado</i>; só a repetição em vários testes diz o que é <i>limitante</i>.</p></div>'
  +'<div class="pn"><h2>Limitador da rede causal, por teste ('+m+')</h2><svg id="pnGp" viewBox="0 0 420 '+(40+pnSessoesMod(m).length*22)+'" width="100%" role="img" aria-label="Limitador por teste"></svg></div></div>';
 return h;
}
function pnGrafLimitador(){const svg=document.getElementById('pnGp');if(!svg)return;const ss=pnSessoesMod(PN.mod);const cols=['entrega','utilizacao','respiratorio'];let h='';
 cols.forEach((k,i)=>h+='<text x="'+(150+i*90)+'" y="16" fill="#a9a69e" font-size="11" text-anchor="middle">'+PN_LIMS[k].c+'</text>');
 ss.forEach((s,j)=>{const t=pnTeste(s.id);const y=34+j*22;h+='<text x="8" y="'+(y+4)+'" fill="#a9a69e" font-size="11.5">'+pnDd(s.data)+'</text>';
  if(!t){h+='<text x="150" y="'+(y+4)+'" fill="#8f8b83" font-size="11">…</text>';return}
  const c=t.ctrl||{};cols.forEach((k,i)=>{const sis=Object.keys(PN_SIS2LIM).find(x=>PN_SIS2LIM[x]===k);const v=c[sis];const dom=t.rede&&PN_SIS2LIM[t.rede[0]]===k;
   h+='<circle data-tip="'+pnEsc(pnDd(s.data)+' · '+PN_LIMS[k].c+': '+(v==null?'sem leitura':pnR(v)+'%'))+'" cx="'+(150+i*90)+'" cy="'+y+'" r="'+(v==null?3:Math.max(3,Math.sqrt(v)*1.1))+'" fill="'+(v==null?'#2b2f35':PN_LIMS[k].cor)+'" fill-opacity="'+(dom?1:.45)+'" stroke="'+(dom?'#ece6da':'none')+'" stroke-width="1.5"/>'})});
 svg.innerHTML=h;pnLigarTip(svg)}

// ── DFA-α1 ───────────────────────────────────────────────────────────────
// ── DFA-α1 individual ────────────────────────────────────────────────────
// O α1 do atleta no BP1 e no BP2, tirado dos treinos (/api/moxy/dfa/individual).
const PN_DFA_FONTE={aquecimento:'Aquecimento',series:'Séries (sessões c/ aquecimento)',outros:'Outros treinos'};
const PN_DFA_CONF={alta:['alta',3],media:['média',2],baixa:['baixa',1]};
const PN_DFA_VER={ganha:['ganha','var(--okt)'],empata:['empata','var(--tx2)'],perde:['perde','var(--av)']};
function pnConf(k){const x=PN_DFA_CONF[k];if(!x)return '<span class="conf" style="color:var(--tx3)">sem dados</span>';return '<span class="conf" title="confiança '+x[0]+'">'+[1,2,3].map(i=>'<i'+(i<=x[1]?' class="c"':'')+'></i>').join('')+' confiança '+x[0]+'</span>'}
function pnF2(v){return v==null?'—':Number(v).toFixed(2).replace('.',',')}
function pnPc(v){return v==null?'—':Math.round(v*100)+'%'}
function pnTagCor(x){return x?'<span class="tag" style="border:1px solid '+x[1]+';color:'+x[1]+'">'+x[0]+'</span>':'<span class="tag" style="color:var(--tx3)">sem dados</span>'}
function pnDfaCarregar(){
 if(PN.dfaInd||PN.dfaPed) return;
 PN.dfaPed=pnJson('/api/moxy/dfa/individual').then(d=>{PN.dfaInd=d},e=>{PN.dfaInd={status:'erro',mensagem:e.message}}).then(()=>{PN.dfaPed=null;pnAgendar()});
}
function pnDfaLer(){
 pnConfirmar('Ler o α1 dos treinos de Bike, Row e Ski que ainda não foram lidos? Lê 15 de cada vez e grava na tabela do DFA-α1. Ler de novo substitui, não duplica; os testes e as análises gravadas não mudam.','Ler treinos').then(function(ok){
  if(!ok) return;
  let lidas=0,com=0,err=0;
  pnAcao('dfaler','A ler',function(){
   function lote(){return pnPost('/api/moxy/dfa/ler_treinos',{confirmar:true,lote:15}).then(function(d){
    if(d.status==='erro') throw new Error(d.mensagem||'erro');
    lidas+=d.lidas||0;com+=d.com_alfa1||0;err+=(d.erros||[]).length;
    pnMsg('A ler… '+lidas+' treinos lidos ('+com+' com α1), faltam '+d.faltam+'.');
    return d.faltam>0&&d.lidas>0?lote():d;
   })}
   return lote().then(function(d){PN.dfaInd=null;pnDfaCarregar();
    return {txt:(lidas?lidas+' treinos lidos, '+com+' com α1 válido':'Nada a ler: os treinos já estavam lidos')+(err?'; '+err+' não se conseguiram ler (tenta outra vez mais tarde)':'')+(d.status!=='ok'?' (gravado só neste servidor: '+(d.upload_detalhe||'o Drive falhou')+')':'')+'.',tipo:d.status==='ok'&&!err?'ok':'aviso',rot:lidas?'Lido':'Em dia'}});
  });
 });
}
function pnDfaCartao(m,r){
 // o mesmo borne dos Limiares, com o α1 no lugar dos W; «padrão» quando o individual não chega
 const L=r.limiares,bor=k=>{const x=L[k],pad=x.corte==null||x.confianca==='baixa';
  return '<div class="borne'+(pad?' padrao':'')+'"><div class="cap" style="background:'+(k==='BP1'?PN_COR.bp1:PN_COR.bp2)+'">α1 no '+k+'</div><div class="w">'+pnF2(x.usar)+(pad?'<span class="sub">padrão</span>':'<span class="sub">individual</span>')+'</div>'
  +'<div class="bpm" style="color:#3a3833">'+pnConf(x.corte==null?null:x.confianca)+'</div>'
  +'<div class="fx">'+(x.corte==null?'poucos blocos nos treinos':(pad?'medido '+pnF2(x.corte)+' · acerto '+pnPc(x.acerto):'acerto '+pnPc(x.acerto)+' (com '+pnF2(D_FIXO[k])+': '+pnPc(x.acerto_fixo)+')'))+'</div></div>'};
 const e=r.estados||{};
 return '<section class="pn"><header><b>'+m+'</b><span>'+r.n_sessoes+' treinos · '+r.n_blocos+' blocos</span></header><div class="marcos al">'+bor('BP1')+bor('BP2')+'</div>'
  +'<p class="mut" style="margin-top:10px">Lidos: '+((e.ok||0)+(e.sem_alfa1||0)+(e.sem_blocos||0)+(e.sem_dados||0))+' treinos, '+(e.ok||0)+' com α1'+(r.so_inicio?' · só os '+r.so_inicio+' primeiros blocos de cada sessão':'')+'</p></section>';
}
let D_FIXO={BP1:.75,BP2:.5};
function pnVDfa(){
 pnDfaCarregar();
 const D=PN.dfaInd;
 let h='<div class="pn"><div class="row" style="margin-bottom:6px"><h2 style="margin:0">O teu α1 no BP1 e no BP2</h2><button class="pnbtn" data-acao="dfaler" onclick="pnDfaLer()">Ler treinos novos</button></div>'
  +'<p class="mut" style="margin:0">Cada bloco de trabalho dos treinos (3 min ou mais) dá um ponto: a potência e o α1 entre os 2 e os 4 min. A zona vem do teste Moxy gravado antes do treino. O valor individual é o α1 que melhor separa as zonas. Só conta quando ganha ao 0,75/0,50 também nos treinos de onde não saiu (validação entre fontes). O consenso do BP1/BP2 continua a usar 0,75/0,50.</p></div>';
 if(!D) return h+'<p class="carrega">a calcular…</p>'+pnDfaHrvt();
 if(D.status!=='ok') return h+'<div class="vazio">Não foi possível calcular: '+pnEsc(D.mensagem||D.status)+'</div>'+pnDfaHrvt();
 D_FIXO=D.fixo||D_FIXO;
 const M=D.modalidades||{},ms=Object.keys(M);
 if(!ms.some(m=>M[m].n_blocos)) return h+'<div class="vazio">Ainda não há treinos lidos. Carrega em «Ler treinos novos»: lê os treinos de Bike, Row e Ski desde '+pnDd(D.desde)+'.</div>'+pnDfaHrvt();
 h+='<div class="g3" style="margin-top:14px">'+ms.map(m=>pnDfaCartao(m,M[m])).join('')+'</div>';
 const m=M[PN.mod]?PN.mod:ms[0],r=M[m],L=r.limiares,f=PN.dfaF||'todas';
 h+='<div class="pn" style="margin-top:18px"><h2 style="margin:0">α1 de cada bloco contra a potência · '+pnEsc(m)+'</h2>'
  +'<div class="ctl">'+pnChips()+'<label>Fonte <select id="pnDfaF">'+[['todas','Todas']].concat(Object.entries(PN_DFA_FONTE)).map(([k,v])=>'<option value="'+k+'"'+(k===f?' selected':'')+'>'+v+'</option>').join('')+'</select></label>'
  +'<div class="chips" id="pnDfaX" role="group" aria-label="Eixo X">'+[['w','Potência (W)'],['pct','% do BP2']].map(([k,v])=>'<button data-x="'+k+'" class="'+(k===(PN.dfaX||'w')?'on':'')+'" aria-pressed="'+(k===(PN.dfaX||'w'))+'">'+v+'</button>').join('')+'</div></div>'+'<svg class="graf" id="pnGdfa" role="img" aria-label="α1 por bloco contra a potência"></svg>'
  +'<div class="leg"><span><i style="background:#0aac23;height:8px;width:8px;border-radius:4px"></i>abaixo do BP1</span><span><i style="background:'+PN_COR.bp1+';height:8px;width:8px;border-radius:4px"></i>entre BP1 e BP2</span><span><i style="background:'+PN_COR.bp2+';height:8px;width:8px;border-radius:4px"></i>no BP2 ou acima</span><span><i style="background:#ece6da;opacity:.6"></i>0,75 e 0,50 (tracejado)</span></div><p class="mut" id="pnDfaNota" style="margin:6px 0 0"></p></div>';
 const cel=(c,a,n)=>c==null?'<td class="mut">poucos blocos</td>':'<td class="n"><b>'+pnF2(c)+'</b> <span class="mut">acerto '+pnPc(a)+' · n '+n.join('/')+'</span></td>';
 h+='<div class="g2" style="margin-top:18px"><div class="pn"><h2>Cortes · '+pnEsc(m)+'</h2><table><thead><tr><th>Limiar</th><th class="n">Zona pela potência</th><th class="n">Com 0,75 / 0,50</th><th class="n">Zona pela FC</th></tr></thead><tbody>'
  +['BP1','BP2'].map(k=>{const x=L[k];return '<tr><td>'+k+'</td>'+cel(x.corte,x.acerto,x.n)+'<td class="n">'+pnPc(x.acerto_fixo)+'</td>'+cel(x.corte_fc,x.acerto_fc,x.n_fc)+'</tr>'}).join('')
  +'</tbody></table><p class="mut" style="margin-top:8px">Acerto: média do acerto nas duas zonas. n: blocos abaixo / acima.</p></div>'
  +'<div class="pn"><h2>Validação entre fontes · '+pnEsc(m)+'</h2><table><thead><tr><th>Limiar</th><th>Fonte testada</th><th class="n">Corte das outras</th><th class="n">Acerto</th><th class="n">Com 0,75 / 0,50</th><th></th></tr></thead><tbody>'
  +['BP1','BP2'].map(k=>(L[k].cruzada||[]).map(c=>'<tr><td>'+k+'</td><td>'+PN_DFA_FONTE[c.fonte]+'</td><td class="n">'+pnF2(c.corte)+'</td><td class="n">'+pnPc(c.acerto)+'</td><td class="n">'+pnPc(c.acerto_fixo)+'</td><td>'+pnTagCor(PN_DFA_VER[c.veredicto])+'</td></tr>').join('')||'<tr><td>'+k+'</td><td colspan="5" class="mut">fontes com poucos blocos</td></tr>').join('')
  +'</tbody></table><p class="mut" style="margin-top:8px">Confiança alta: ganha em todas as fontes e há 10+ blocos em cada zona; média: ganha em pelo menos uma e não perde em nenhuma; baixa: no resto (fica 0,75/0,50).</p></div></div>';
 const fx=(lst,bp)=>'<table><thead><tr><th>Potência</th><th class="n">α1 (mediana)</th><th class="n">Blocos</th></tr></thead><tbody>'+(lst.length?lst.map(x=>'<tr><td>'+(x.de>=0?'+':'')+x.de+' a '+(x.ate>=0?'+':'')+x.ate+' W do '+bp+'</td><td class="n">'+pnF2(x.a1)+'</td><td class="n">'+x.n+'</td></tr>').join(''):'<tr><td colspan="3" class="mut">sem blocos</td></tr>')+'</tbody></table>';
 h+='<div class="g2" style="margin-top:18px"><div class="pn"><h2>α1 por faixas de potência à volta do BP1</h2>'+fx(r.faixas_bp1,'BP1')+'</div><div class="pn"><h2>α1 por faixas de potência à volta do BP2</h2>'+fx(r.faixas_bp2,'BP2')+'</div></div>';
 h+='<div class="aviso neutro" style="margin:18px 0 0">'+PN_ICON.esp+'<span><b>Porque há vários «BP1 pelo DFA».</b> No mesmo teste, o α1 dá BP1 diferentes conforme o alvo e a janela: <b>α1 individual</b> (o corte dos teus treinos) e <b>α1 0,75</b>, nos degraus aos 2–4 min (tabela abaixo); <b>HRVT1 0,75</b> e <b>HRVT1c</b> (alvo a meio entre o α1 do início do teste e 0,50), no método antigo (última tabela). O BP1 gravado não vem de nenhum deles sozinho: é a mediana dos métodos por bloco.</span></div>';
 h+='<div class="pn" style="margin-top:12px"><h2>Nos testes Moxy · '+pnEsc(m)+'</h2><table><thead><tr><th>Teste</th><th class="n">BP1 gravado</th><th class="n">α1 individual</th><th class="n">α1 0,75</th><th class="n">BP2 gravado</th><th class="n">α1 individual</th><th class="n">α1 0,50</th></tr></thead><tbody>'
  +(r.testes||[]).map(t=>{const ok=t.lido&&t.rho!=null&&t.rho<=-0.5,v=x=>ok?pnR(x):'—',nota=!t.lido?'não lido':(ok?'':'α1 não desce com a carga'+(t.rho!=null?' (ρ '+pnF2(t.rho)+')':''));
   return '<tr><td>'+pnDd(t.data)+(nota?' <span class="mut">· '+nota+'</span>':'')+'</td><td class="n">'+pnR(t.bp1)+' W</td><td class="n">'+v(t.bp1_alfa)+'</td><td class="n">'+v(t.bp1_fixo)+'</td><td class="n">'+pnR(t.bp2)+' W</td><td class="n">'+v(t.bp2_alfa)+'</td><td class="n">'+v(t.bp2_fixo)+'</td></tr>'}).join('')
  +'</tbody></table><p class="mut" style="margin-top:8px">Potência em que o α1 dos degraus (2–4 min) cruza cada valor. «—»: não cruza, ou o α1 não desce com a carga nesse teste (Spearman acima de −0,5). «não lido»: o teste é anterior a '+pnDd(D.desde)+' ou ainda não foi lido. Os testes não entram nos pontos dos treinos.</p></div>';
 return h+pnDfaHrvt();
}
function pnPosDfa(){
 const fb=document.getElementById('pnDfaF');if(fb)fb.onchange=()=>{PN.dfaF=fb.value;pnRender()};
 const xb=document.getElementById('pnDfaX');if(xb)xb.querySelectorAll('[data-x]').forEach(b=>b.onclick=()=>{PN.dfaX=b.dataset.x;pnRender()});
 const svg=document.getElementById('pnGdfa'),D=PN.dfaInd;if(!svg||!D||!D.modalidades)return;
 const M=D.modalidades,m=M[PN.mod]?PN.mod:Object.keys(M)[0],r=M[m],f=PN.dfaF||'todas',emW=(PN.dfaX||'w')==='w';
 const P=(r.pontos||[]).filter(p=>f==='todas'||p[5]===f);
 // em W: as linhas são o BP1 e o BP2 do teste mais recente; em %: a mediana do BP1 e o BP2 (100%)
 const t0=(r.testes||[])[0]||{},vx=p=>emW?p[4]:p[0];
 const bp1=emW?t0.bp1:(P.length?P.map(p=>p[8]).sort((a,b)=>a-b)[P.length>>1]:null),bp2=emW?t0.bp2:100;
 let x0=20,x1=130,xt=[20,30,40,50,60,70,80,90,100,110,120,130];
 if(emW){const ws=P.map(p=>p[4]).concat([bp1,bp2].filter(v=>v!=null));x0=Math.max(0,Math.floor((Math.min(...ws)-10)/20)*20);x1=Math.ceil((Math.max(...ws)+10)/20)*20;const st=(x1-x0)>240?40:20;xt=[];for(let v=x0;v<=x1;v+=st)xt.push(v)}
 const g=pnEixo(svg,{tit:'α1 aos 2–4 min · '+(emW?'potência (W)':'potência em % do BP2 do teste anterior')+' · '+P.length+' blocos',x0:x0,x1:x1,y0:0,y1:1.6,yt:[0,.4,.8,1.2,1.6],yf:pnF2,xt:xt});
 let h=g.h;const cl=v=>Math.min(Math.max(v,x0),x1),Z=[null,'#0aac23',PN_COR.bp1,PN_COR.bp2];
 const hl=(v,c,tr,t)=>'<line x1="'+g.PL+'" x2="'+(g.W-g.PR)+'" y1="'+g.Y(v)+'" y2="'+g.Y(v)+'" stroke="'+c+'"'+(tr?' stroke-dasharray="5 4" stroke-opacity=".6"':' stroke-width="2"')+'/><text x="'+(tr?g.W-g.PR-4:g.PL+4)+'" y="'+(g.Y(v)-4)+'" fill="'+c+'" font-size="11" text-anchor="'+(tr?'end':'start')+'">'+t+'</text>';
 h+=hl(.75,'#ece6da',1,'0,75')+hl(.5,'#ece6da',1,'0,50');
 ['BP1','BP2'].forEach(k=>{const x=r.limiares[k];if(x.corte!=null)h+=hl(x.usar,k==='BP1'?PN_COR.bp1:PN_COR.bp2,0,'α1 '+k+' '+pnF2(x.usar))});
 if(bp1!=null)h+=pnLinhaV(g,bp1,emW?'BP1 '+pnR(bp1)+' W':'BP1 (mediana)',PN_COR.bp1);
 if(bp2!=null)h+=pnLinhaV(g,bp2,emW?'BP2 '+pnR(bp2)+' W':'BP2',PN_COR.bp2);
 P.forEach(p=>h+='<circle data-tip="'+pnEsc(pnDd(p[3])+' · '+PN_DFA_FONTE[p[5]]+' · bloco '+p[7]+' · '+p[4]+' W ('+p[0]+'% do BP2) · α1 '+pnF2(p[1])+(p[6]!=null?' · RPE '+p[6]:''))+'" cx="'+g.X(cl(vx(p)))+'" cy="'+g.Y(Math.min(p[1],1.6))+'" r="4" fill="'+Z[p[2]]+'" fill-opacity=".8" stroke="#1e2125"/>');
 svg.innerHTML=h;pnLigarTip(svg);
 const nt=document.getElementById('pnDfaNota');
 if(nt)nt.textContent=emW?(t0.data?'Linhas verticais: BP1 e BP2 do teste mais recente ('+pnDd(t0.data)+'). A cor de cada ponto vem do teste anterior a esse treino, por isso treinos antigos podem ter outra cor à mesma potência.':''):'Cada treino em % do BP2 do teste anterior a ele: junta treinos de épocas com BP diferentes. BP1: mediana das razões BP1/BP2.';
}
function pnDfaHrvt(){
 const ids=(PN.sessoes||[]).map(s=>s.id); pnCarregarVarios(ids);
 const ts=(PN.sessoes||[]).map(s=>pnTeste(s.id)).filter(t=>t&&t.ok&&t.consenso);
 const faltam=ids.filter(id=>!pnTeste(id)).length;
 let h='<div class="pn" style="margin-top:18px"><h2>DFA-α1: HRVT1 (α1 individual e 0,75) contra o BP1 gravado</h2><table><thead><tr><th>Teste</th><th>Modalidade</th><th class="n">BP1 (W · bpm)</th><th class="n">HRVT1c (W · bpm)</th><th class="n">HRVT1 0,75 (W · bpm)</th><th class="n">Δ HRVT1c − BP1</th></tr></thead><tbody>';
 ts.forEach(t=>{const h1=t.hrvt1||[],h2=t.hrvt1s||[];const d=(h1[0]!=null)?h1[0]-t.bp1[0]:null;
  h+='<tr><td>'+pnDd(t.data)+'</td><td>'+pnEsc(t.mod)+'</td><td class="n">'+pnR(t.bp1[0])+' · '+pnR(t.bp1[1])+'</td><td class="n">'+pnR(h1[0])+' · '+pnR(h1[1])+'</td><td class="n">'+pnR(h2[0])+' · '+pnR(h2[1])+'</td><td class="n" style="color:'+(d==null?'':(Math.abs(d)<=15?'var(--okt)':'var(--tx)'))+'">'+(d==null?'—':(d>=0?'+':'')+pnR(d)+' W')+'</td></tr>'});
 return h+'</tbody></table><p class="mut" style="margin-top:8px">«—»: o α1 não atingiu o alvo nessa sessão ou a FC não foi gravada. A verde: a menos de 15 W do BP1.'+(faltam?' A calcular '+faltam+' testes…':'')+'</p></div>';
}

// ── arranque ─────────────────────────────────────────────────────────────
document.getElementById('pnTabs').addEventListener('keydown',function(ev){
 const ts=[...this.querySelectorAll('.t')],i=ts.indexOf(document.activeElement);if(i<0)return;
 const j={ArrowRight:i+1,ArrowLeft:i-1,Home:0,End:ts.length-1}[ev.key];if(j==null)return;ev.preventDefault();
 const b=ts[(j+ts.length)%ts.length];b.focus();pnMostrar(b.dataset.t)});
let PN_RS=null;window.addEventListener('resize',()=>{clearTimeout(PN_RS);PN_RS=setTimeout(pnAgendar,150)});
pnMostrar('limiares');
"""
