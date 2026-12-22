import Toybox.Application;
import Toybox.Background;
import Toybox.Communications;
import Toybox.Lang;
import Toybox.PersistedContent;
import Toybox.Sensor;
import Toybox.SensorHistory;
import Toybox.System;
import Toybox.Time;
import Toybox.Time.Gregorian;

(:background)
class RrServiceDelegate extends System.ServiceDelegate {

    private var _rr as Array<Number> = [] as Array<Number>;
    private var _chamadas as Number = 0;
    private var _comFc as Number = 0;      // leituras que traziam heartRateData
    private var _segundos as Number = 20;
    private var _inicio as Number = 0;
    private var _enviado as Boolean = false;
    private var _t0 as Number = 0;          // System.getTimer() no início (ms)

    function initialize() {
        ServiceDelegate.initialize();
    }

    function onTemporalEvent() as Void {
        _inicio = Time.now().value();
        _t0 = System.getTimer();
        var s = Application.Properties.getValue("segundos");
        if (s instanceof Number && s >= 10 && s <= 25) {
            _segundos = s;
        }
        try {
            // liga o sensor óptico do pulso antes de pedir os intervalos
            Sensor.setEnabledSensors([Sensor.SENSOR_ONBOARD_HEARTRATE] as Array<Sensor.SensorType>);
        } catch (e) {
        }
        try {
            // period = 1: um lote de dados por segundo
            Sensor.registerSensorDataListener(method(:onDados), {
                :period => 1,
                :heartBeatIntervals => { :enabled => true }
            });
        } catch (e) {
            _enviar("listener: " + e.getErrorMessage());
        }
    }

    function onDados(dados as Sensor.SensorData) as Void {
        _chamadas += 1;
        var hrd = dados.heartRateData;
        if (hrd != null) {
            _comFc += 1;
            var ints = hrd.heartBeatIntervals;
            if (ints != null) {
                for (var i = 0; i < ints.size(); i++) {
                    _rr.add(ints[i]);
                }
            }
        }
        if (_chamadas >= _segundos) {
            Sensor.unregisterSensorDataListener();
            _enviar(null);
        }
    }

    private function _ultimo(it as SensorHistory.SensorHistoryIterator?) as Number? {
        if (it == null) {
            return null;
        }
        var amostra = it.next();
        if (amostra == null || amostra.data == null) {
            return null;
        }
        return amostra.data.toNumber();
    }

    // Fila no relógio: cada medição fica guardada em Storage ("q" + índice)
    // até o servidor responder 200. Sem telemóvel (-104), nada se perde.
    // Envio uma vez por dia: a partir da hora "hora_envio" (6 h por defeito)
    // manda a fila toda, em lotes encadeados, e não volta a usar o Bluetooth
    // até ao dia seguinte. Se o telemóvel não estiver perto às 6 h, tenta de
    // novo a cada 5 min até conseguir. Só envia fora de hora para aliviar o
    // relógio, quando a fila passa de FILA_ALIVIAR.
    const FILA_MAX = 400;     // ~33 h a cada 5 min; passando disso, cai a mais antiga
    const FILA_ALIVIAR = 300; // ~25 h
    const LOTE = 12;          // medições por pedido
    const LIMITE_MS = 26000;  // o serviço tem 30 s no total
    private var _lote as Number = 0;
    private var _lotes as Number = 0;
    private var _servidor as String = "";
    private var _token as String = "";

    private function _idx(chave as String) as Number {
        var v = Application.Storage.getValue(chave);
        return (v instanceof Number) ? v : 0;
    }

    private function _hoje() as Number {
        var g = Gregorian.info(Time.now(), Time.FORMAT_SHORT);
        return (g.year as Number) * 10000 + (g.month as Number) * 100 + (g.day as Number);
    }

    private function _enfileirar(p as Dictionary) as Void {
        var ini = _idx("q_ini");
        var fim = _idx("q_fim");
        try {
            Application.Storage.setValue("q" + fim, p);
        } catch (e) {
            // memória da app cheia: larga as 12 mais antigas e tenta outra vez
            for (var k = ini; k < ini + LOTE && k < fim; k++) {
                Application.Storage.deleteValue("q" + k);
            }
            ini = (ini + LOTE < fim) ? ini + LOTE : fim;
            Application.Storage.setValue("q_ini", ini);
            Application.Storage.setValue("cheio", _hoje());
            Application.Storage.setValue("q" + fim, p);
        }
        fim += 1;
        while (fim - ini > FILA_MAX) {
            Application.Storage.deleteValue("q" + ini);
            ini += 1;
        }
        Application.Storage.setValue("q_ini", ini);
        Application.Storage.setValue("q_fim", fim);
    }

    private function _sair(extra as Dictionary) as Void {
        var r = {"t" => _inicio, "n" => _rr.size(), "cb" => _chamadas,
                 "cbfc" => _comFc, "fila" => _idx("q_fim") - _idx("q_ini")}
                as Dictionary<String, Application.PropertyValueType>;
        var ks = extra.keys();
        for (var i = 0; i < ks.size(); i++) {
            r[ks[i] as String] = extra[ks[i]] as Application.PropertyValueType;
        }
        r["lotes"] = _lotes;
        var env = Application.Storage.getValue("enviado_dia");
        r["enviado_hoje"] = (env instanceof Number && env == _hoje());
        try {
            Application.Storage.setValue("ultimo", r);
        } catch (e) {
        }
        Background.exit(r);
    }

    private function _enviar(erro as String?) as Void {
        if (_enviado) {
            return;
        }
        _enviado = true;
        var fc = null;
        var stress = null;
        var fcAgora = null;
        try {
            var info = Sensor.getInfo();
            if (info != null) {
                fcAgora = info.heartRate;
            }
        } catch (e) {
        }
        try {
            fc = _ultimo(SensorHistory.getHeartRateHistory({:period => 1}));
            stress = _ultimo(SensorHistory.getStressHistory({:period => 1}));
        } catch (e) {
        }
        // só valores presentes: nulos não vão para o Storage
        var p = {
            "t" => _inicio,
            "rr" => _rr,
            "chamadas" => _chamadas,
            "com_fc" => _comFc,
            "bateria" => System.getSystemStats().battery.toNumber()
        } as Dictionary<String, Application.PropertyValueType>;
        if (fcAgora != null) { p["fc_agora"] = fcAgora; }
        var fg = Application.Storage.getValue("fg");
        p["app_aberta"] = (fg instanceof Number) ? fg : 0;
        if (fc != null) { p["fc"] = fc; }
        if (stress != null) { p["stress"] = stress; }
        if (erro != null) { p["erro"] = erro; }
        _enfileirar(p);

        var servidor = Application.Properties.getValue("servidor");
        var token = Application.Properties.getValue("token");
        if (!(servidor instanceof String) || servidor.length() == 0) {
            _sair({"erro" => "sem servidor"});
            return;
        }
        _servidor = servidor;
        _token = (token instanceof String) ? token : "";

        var hora = 6;
        var hp = Application.Properties.getValue("hora_envio");
        if (hp instanceof Number && hp >= 0 && hp <= 23) {
            hora = hp;
        }
        var fila = _idx("q_fim") - _idx("q_ini");
        var g = Gregorian.info(Time.now(), Time.FORMAT_SHORT);
        var env = Application.Storage.getValue("enviado_dia");
        var jaHoje = (env instanceof Number && env == _hoje());
        var horaDeEnviar = (g.hour as Number) >= hora && !jaHoje;
        if (fila == 0 || !(horaDeEnviar || fila >= FILA_ALIVIAR)) {
            // fora da hora: não liga o Bluetooth
            _sair({"espera" => true});
            return;
        }
        _proximoLote();
    }

    // as mais antigas primeiro, até LOTE
    private function _proximoLote() as Void {
        var ini = _idx("q_ini");
        var fim = _idx("q_fim");
        var pacotes = [] as Array<Dictionary>;
        for (var k = ini; k < fim && pacotes.size() < LOTE; k++) {
            var item = Application.Storage.getValue("q" + k);
            if (item instanceof Dictionary) {
                pacotes.add(item);
            }
        }
        _lote = (fim - ini < LOTE) ? (fim - ini) : LOTE;
        Communications.makeWebRequest(
            _servidor + "/api/garmin-ciq/rr?token=" + _token,
            {"v" => 2, "pacotes" => pacotes},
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
            // sem telemóvel (-104) ou servidor em baixo: tenta na próxima medição
            _sair({"http" => codigo});
            return;
        }
        // o servidor guardou o lote: tira-o da fila
        var ini = _idx("q_ini");
        for (var k = ini; k < ini + _lote; k++) {
            Application.Storage.deleteValue("q" + k);
        }
        Application.Storage.setValue("q_ini", ini + _lote);
        _lotes += 1;
        if (_idx("q_fim") - _idx("q_ini") <= 0) {
            // fila vazia: não volta a usar o Bluetooth até amanhã
            Application.Storage.setValue("enviado_dia", _hoje());
            _sair({"http" => codigo});
        } else if (System.getTimer() - _t0 < LIMITE_MS) {
            _proximoLote();
        } else {
            _sair({"http" => codigo});
        }
    }
}
