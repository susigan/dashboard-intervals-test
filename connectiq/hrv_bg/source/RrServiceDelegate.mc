import Toybox.Application;
import Toybox.Background;
import Toybox.Communications;
import Toybox.Lang;
import Toybox.PersistedContent;
import Toybox.Sensor;
import Toybox.SensorHistory;
import Toybox.System;
import Toybox.Time;

(:background)
class RrServiceDelegate extends System.ServiceDelegate {

    private var _rr as Array<Number> = [] as Array<Number>;
    private var _chamadas as Number = 0;
    private var _segundos as Number = 20;
    private var _inicio as Number = 0;
    private var _enviado as Boolean = false;

    function initialize() {
        ServiceDelegate.initialize();
    }

    function onTemporalEvent() as Void {
        _inicio = Time.now().value();
        var s = Application.Properties.getValue("segundos");
        if (s instanceof Number && s >= 10 && s <= 25) {
            _segundos = s;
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

    private function _enviar(erro as String?) as Void {
        if (_enviado) {
            return;
        }
        _enviado = true;
        var fc = null;
        var stress = null;
        try {
            fc = _ultimo(SensorHistory.getHeartRateHistory({:period => 1}));
            stress = _ultimo(SensorHistory.getStressHistory({:period => 1}));
        } catch (e) {
        }
        var servidor = Application.Properties.getValue("servidor");
        var token = Application.Properties.getValue("token");
        var corpo = {
            "v" => 1,
            "t" => _inicio,
            "rr" => _rr,
            "chamadas" => _chamadas,
            "fc" => fc,
            "stress" => stress,
            "bateria" => System.getSystemStats().battery.toNumber(),
            "erro" => erro
        };
        if (!(servidor instanceof String) || servidor.length() == 0) {
            Background.exit({"t" => _inicio, "n" => _rr.size(), "erro" => "sem servidor"});
            return;
        }
        Communications.makeWebRequest(
            servidor + "/api/garmin-ciq/rr?token=" + token,
            corpo,
            {
                :method => Communications.HTTP_REQUEST_METHOD_POST,
                :headers => {"Content-Type" => Communications.REQUEST_CONTENT_TYPE_JSON},
                :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
            },
            method(:onResposta)
        );
    }

    function onResposta(codigo as Number, dados as Dictionary or String or PersistedContent.Iterator or Null) as Void {
        Background.exit({"t" => _inicio, "n" => _rr.size(), "http" => codigo});
    }
}
