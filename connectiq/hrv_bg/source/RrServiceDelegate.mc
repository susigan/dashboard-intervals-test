import Toybox.Application;
import Toybox.Background;
import Toybox.Communications;
import Toybox.Lang;
import Toybox.PersistedContent;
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
(:background)
class RrServiceDelegate extends System.ServiceDelegate {

    const FILA_ALIVIAR = 600;   // ~30 h de janelas
    const LOTE = 40;            // janelas por pedido (cada uma tem ~9 números)
    const LIMITE_MS = 25000;    // o serviço tem 30 s no total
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
