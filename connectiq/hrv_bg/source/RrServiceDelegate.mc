import Toybox.ActivityMonitor;
import Toybox.Application;
import Toybox.Background;
import Toybox.Communications;
import Toybox.Lang;
import Toybox.Math;
import Toybox.PersistedContent;
import Toybox.SensorHistory;
import Toybox.System;
import Toybox.Time;
import Toybox.Time.Gregorian;

// Segundo plano: só envia. O relógio só entrega os batimentos com a app
// aberta no ecrã, por isso quem grava é a app (HrvBgView); aqui não se liga
// sensor nenhum. A cada 5 min vê se é hora de enviar:
//  - a partir de "hora_envio" (6 h por defeito), uma vez por dia;
//  - depois de se abrir a app (a app apaga a marca "enviado hoje");
//  - fora disso, só se a fila passar de FILA_ALIVIAR.
// Fora desses casos sai logo, sem Bluetooth.
// Antes disso, a cada 5 min e com a app fechada, lê o histórico do relógio
// (stress, FC, Body Battery) e a respiração, em caixas de 3 min (24 h).
(:background)
class RrServiceDelegate extends System.ServiceDelegate {

    const FILA_ALIVIAR = 600;   // ~30 h de janelas
    const LOTE = 40;            // janelas por pedido (cada uma tem ~9 números)
    const LIMITE_MS = 25000;    // o serviço tem 30 s no total
    const CAIXA = 180;          // s: a grade de 3 min
    const BLOCO = 20;           // caixas por bloco na fila (1 h)
    const BLOCO_MAX = 240;      // com a app aberta junta até 12 h
    const RECUO_MAX = 1800;     // no máximo 30 min de histórico por evento
    const RR_POR_LOTE = 400;    // RR crus por pedido (modo teste): ~1 janela,
                                // para caber na memória do segundo plano

    private var _t0 as Number = 0;
    private var _lote as Number = 0;
    private var _lotes as Number = 0;
    private var _servidor as String = "";
    private var _token as String = "";

    function initialize() {
        ServiceDelegate.initialize();
    }

    function onTemporalEvent() as Void {
        _t0 = System.getTimer();
        _limparFilaAntiga();
        try {
            _coletarFundo();
        } catch (e) {
            Application.Storage.setValue("bg_diag", "fundo ERRO " + e.getErrorMessage());
        }
        var fila = Fila.tamanho();
        var hora = 6;
        var hp = Application.Properties.getValue("hora_envio");
        if (hp instanceof Number && hp >= 0 && hp <= 23) {
            hora = hp;
        }
        var g = Gregorian.info(Time.now(), Time.FORMAT_SHORT);
        var env = Application.Storage.getValue("enviado_dia");
        var jaHoje = (env instanceof Number && env == Fila.hoje());
        var horaDeEnviar = (g.hour as Number) >= hora && !jaHoje;
        if (fila == 0 || !(horaDeEnviar || fila >= FILA_ALIVIAR)) {
            _sair({"espera" => 1});
            return;
        }
        var servidor = Application.Properties.getValue("servidor");
        var token = Application.Properties.getValue("token");
        if (!(servidor instanceof String) || servidor.length() == 0) {
            _sair({"erro" => "sem servidor"});
            return;
        }
        _servidor = servidor;
        _token = (token instanceof String) ? token : "";
        _proximoLote();
    }

    // Histórico desde a última leitura, em caixas de 3 min já fechadas.
    private function _coletarFundo() as Void {
        var agora = Time.now().value();
        var fim = agora - agora % CAIXA;
        var ult = Application.Storage.getValue("bg_ult");
        // sem leitura anterior (ou relógio acertado para trás): últimos 30 min
        var ini = (ult instanceof Number && ult <= fim) ? ult : fim - RECUO_MAX;
        if (fim - ini > RECUO_MAX) {
            ini = fim - RECUO_MAX;
        }
        if (fim <= ini) {
            return;
        }
        var n = (fim - ini) / CAIXA;
        var op = {:period => new Time.Duration(fim - ini + CAIXA),
                  :order => SensorHistory.ORDER_NEWEST_FIRST};
        // o compilador não aceita tipos explícitos em locais: começam como
        // listas de null e só são trocadas se o relógio tiver o histórico
        var st = new [n];
        var fc = new [n];
        var bb = new [n];
        if (SensorHistory has :getStressHistory) {
            st = _caixas(SensorHistory.getStressHistory(op), ini, fim, n, 0);
        }
        if (SensorHistory has :getHeartRateHistory) {
            fc = _caixas(SensorHistory.getHeartRateHistory(op), ini, fim, n, 1);
        }
        if (SensorHistory has :getBodyBatteryHistory) {
            bb = _caixas(SensorHistory.getBodyBatteryHistory(op), ini, fim, n, 0);
        }
        var info = ActivityMonitor.getInfo();
        var resp = (info has :respirationRate) ? info.respirationRate : null;
        // passos desde a leitura anterior (vão para a última caixa, como a
        // respiração); o contador do dia zera à meia-noite
        var passos = (info has :steps) ? info.steps : null;
        var pAnt = Application.Storage.getValue("bg_passos");
        var pa = (passos != null && pAnt instanceof Number)
            ? ((passos >= pAnt) ? passos - pAnt : passos) : null;
        if (passos != null) {
            Application.Storage.setValue("bg_passos", passos);
        }
        var comSt = 0;
        for (var i = 0; i < n; i++) {
            if (st[i] != null) {
                comSt++;
            }
        }

        // junta ao bloco aberto (se for a continuação dele)
        var b = _blocoNovo(ini);
        var v = Application.Storage.getValue("bg_bloco");
        if (v instanceof Dictionary) {
            var tam0 = (v["st"] as Array).size();
            if (tam0 > 0 && (v["t"] as Number) + CAIXA * tam0 == ini) {
                b = v;
                if (!(b["pa"] instanceof Array)) {   // bloco da versão anterior
                    b["pa"] = new [tam0] as Array<Application.PropertyValueType>;
                }
            } else if (tam0 > 0) {
                Fila.enfileirar(v);   // houve um salto: fecha o anterior
            }
        }
        var aberta = Application.Storage.getValue("fg") == 1;
        for (var i = 0; i < n; i++) {
            (b["st"] as Array).add(st[i]);
            (b["fc"] as Array).add(fc[i]);
            (b["bb"] as Array).add(bb[i]);
            (b["rs"] as Array).add(i == n - 1 ? resp : null);
            (b["pa"] as Array).add(i == n - 1 ? pa : null);
            var tam = (b["st"] as Array).size();
            // com a app aberta é ela que mexe na fila: o bloco espera
            if ((tam >= BLOCO && !aberta) || tam >= BLOCO_MAX) {
                Fila.enfileirar(b);
                b = _blocoNovo(ini + CAIXA * (i + 1));
            }
        }
        Application.Storage.setValue("bg_bloco", b as Dictionary<String, Application.PropertyValueType>);
        Application.Storage.setValue("bg_ult", fim);
        // diagnóstico para o ecrã: stress lido nesta leitura e bloco em espera
        Application.Storage.setValue("bg_diag", "fundo st " + comSt + "/" + n
            + " | bloco " + (b["st"] as Array).size());
    }

    private function _blocoNovo(t as Number) as Dictionary {
        return {"k" => "bg", "t" => t, "st" => [], "fc" => [], "bb" => [], "rs" => [], "pa" => []}
               as Dictionary<String, Application.PropertyValueType>;
    }

    // média das amostras de cada caixa [ini, fim); null onde não há
    private function _caixas(it, ini as Number, fim as Number, n as Number,
                             minimo as Number) as Array {
        var soma = new [n];
        var cont = new [n];
        for (var i = 0; i < n; i++) {
            soma[i] = 0.0;
            cont[i] = 0;
        }
        if (it != null) {
            var a = it.next();
            while (a != null) {
                if (a.when != null) {
                    var tv = (a.when as Time.Moment).value();
                    if (tv < ini) {
                        break;
                    }
                    if (tv < fim && a.data != null && (a.data as Numeric) >= minimo) {
                        var k = (tv - ini) / CAIXA;
                        soma[k] += (a.data as Numeric).toFloat();
                        cont[k] += 1;
                    }
                }
                a = it.next();
            }
        }
        var out = new [n];
        for (var i = 0; i < n; i++) {
            out[i] = (cont[i] > 0) ? Math.round(soma[i] / cont[i]).toNumber() : null;
        }
        return out;
    }

    // a fila da versão anterior (pacotes de 20 s) já não serve: apaga-a
    private function _limparFilaAntiga() as Void {
        var fim = Fila.idx("q_fim");
        if (fim == 0) {
            return;
        }
        for (var k = Fila.idx("q_ini"); k < fim; k++) {
            Application.Storage.deleteValue("q" + k);
        }
        Application.Storage.deleteValue("q_ini");
        Application.Storage.deleteValue("q_fim");
    }

    private function _proximoLote() as Void {
        var ini = Fila.idx("j_ini");
        var fim = Fila.idx("j_fim");
        // janelas do modo teste trazem os RR crus (~150-400 números cada):
        // o lote pára antes de passar de RR_POR_LOTE batimentos
        var janelas = [] as Array<Dictionary>;
        var nrr = 0;
        var k = ini;
        while (k < fim && janelas.size() < LOTE && (janelas.size() == 0 || nrr < RR_POR_LOTE)) {
            var j = Application.Storage.getValue("j" + k);
            if (j instanceof Dictionary) {
                janelas.add(j);
                var cru = j["rr"];
                if (cru instanceof Array) {
                    nrr += cru.size();
                }
            }
            k += 1;
        }
        _lote = k - ini;
        Communications.makeWebRequest(
            _servidor + "/api/garmin-ciq/rr?token=" + _token,
            {"v" => 3, "janelas" => janelas},
            {
                :method => Communications.HTTP_REQUEST_METHOD_POST,
                :headers => {"Content-Type" => Communications.REQUEST_CONTENT_TYPE_JSON},
                :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
            },
            method(:onResposta)
        );
    }

    function onResposta(codigo as Number, dados as Dictionary or String or PersistedContent.Iterator or Null) as Void {
        if (codigo != 200) {
            // sem telemóvel (-104) ou servidor em baixo: tenta daqui a 5 min
            _sair({"http" => codigo});
            return;
        }
        var ini = Fila.idx("j_ini");
        for (var k = ini; k < ini + _lote; k++) {
            Application.Storage.deleteValue("j" + k);
        }
        Application.Storage.setValue("j_ini", ini + _lote);
        _lotes += 1;
        if (Fila.tamanho() <= 0) {
            Application.Storage.setValue("enviado_dia", Fila.hoje());
            _sair({"http" => codigo});
        } else if (System.getTimer() - _t0 < LIMITE_MS) {
            _proximoLote();
        } else {
            _sair({"http" => codigo});
        }
    }

    private function _sair(extra as Dictionary) as Void {
        var r = {"t" => Time.now().value(), "fila" => Fila.tamanho(), "lotes" => _lotes}
                as Dictionary<String, Application.PropertyValueType>;
        var ks = extra.keys();
        for (var i = 0; i < ks.size(); i++) {
            r[ks[i] as String] = extra[ks[i]] as Application.PropertyValueType;
        }
        try {
            Application.Storage.setValue("ultimo", r);
        } catch (e) {
        }
        Background.exit(r);
    }
}
