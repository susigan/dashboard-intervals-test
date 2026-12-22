import Toybox.Application;
import Toybox.Background;
import Toybox.Graphics;
import Toybox.Lang;
import Toybox.Sensor;
import Toybox.System;
import Toybox.Time;
import Toybox.Time.Gregorian;
import Toybox.WatchUi;

// Ecrã da app:
//  - hora e data
//  - TESTE AO VIVO: com a app aberta, liga o leitor de batimentos e mostra
//    quantos RR chegam (responde se o pulso dá RR ao Connect IQ)
//  - resultado da última medição em segundo plano
class HrvBgView extends WatchUi.View {

    private var _rrAoVivo as Number = 0;
    private var _ultimoRr as Number? = null;
    private var _leituras as Number = 0;
    private var _erro as String? = null;

    function initialize() {
        View.initialize();
    }

    function onShow() as Void {
        // o serviço em segundo plano regista se a app estava aberta
        Application.Storage.setValue("fg", 1);
        _rrAoVivo = 0;
        _leituras = 0;
        _erro = null;
        try {
            Sensor.setEnabledSensors([Sensor.SENSOR_ONBOARD_HEARTRATE] as Array<Sensor.SensorType>);
            Sensor.registerSensorDataListener(method(:onDados), {
                :period => 1,
                :heartBeatIntervals => { :enabled => true }
            });
        } catch (e) {
            _erro = e.getErrorMessage();
        }
    }

    function onHide() as Void {
        Application.Storage.setValue("fg", 0);
        try {
            Sensor.unregisterSensorDataListener();
        } catch (e) {
        }
    }

    function onDados(dados as Sensor.SensorData) as Void {
        _leituras += 1;
        var hrd = dados.heartRateData;
        if (hrd != null) {
            var ints = hrd.heartBeatIntervals;
            if (ints != null) {
                _rrAoVivo += ints.size();
                if (ints.size() > 0) {
                    _ultimoRr = ints[ints.size() - 1];
                }
            }
        }
        WatchUi.requestUpdate();
    }

    private function _linha(dc as Graphics.Dc, y as Number, txt as String) as Number {
        dc.drawText(dc.getWidth() / 2, y, Graphics.FONT_XTINY, txt, Graphics.TEXT_JUSTIFY_CENTER);
        return y + dc.getFontHeight(Graphics.FONT_XTINY);
    }

    function onUpdate(dc as Graphics.Dc) as Void {
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
        dc.clear();
        var cx = dc.getWidth() / 2;
        var agora = Gregorian.info(Time.now(), Time.FORMAT_MEDIUM);
        var y = dc.getHeight() / 8;
        dc.drawText(cx, y, Graphics.FONT_MEDIUM,
                    agora.hour.format("%02d") + ":" + agora.min.format("%02d"),
                    Graphics.TEXT_JUSTIFY_CENTER);
        y += dc.getFontHeight(Graphics.FONT_MEDIUM);
        y = _linha(dc, y, agora.day_of_week + " " + agora.day + " " + agora.month);

        // teste ao vivo (app aberta)
        dc.setColor(Graphics.COLOR_GREEN, Graphics.COLOR_TRANSPARENT);
        if (_erro != null) {
            y = _linha(dc, y, "ao vivo: " + _erro);
        } else {
            y = _linha(dc, y, "ao vivo RR " + _rrAoVivo + " em " + _leituras + "s");
            if (_ultimoRr != null) {
                y = _linha(dc, y, "ultimo RR " + _ultimoRr + " ms");
            }
        }

        // segundo plano
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
        var reg = Background.getTemporalEventRegisteredTime() != null;
        y = _linha(dc, y, reg ? "fundo: a cada 5 min" : "fundo: NAO registado");
        var u = Application.Storage.getValue("ultimo");
        if (u instanceof Dictionary) {
            var t = u["t"];
            if (t instanceof Number) {
                var g = Gregorian.info(new Time.Moment(t), Time.FORMAT_SHORT);
                var http = (u["http"] != null) ? (" HTTP " + u["http"]) : " (guardada)";
                y = _linha(dc, y, "ultima " + g.hour.format("%02d") + ":" + g.min.format("%02d") + http);
            }
            y = _linha(dc, y, "RR " + u["n"] + " cb " + u["cb"] + " fc " + u["cbfc"]);
            var hora = Application.Properties.getValue("hora_envio");
            var envio = (u["enviado_hoje"] == true) ? "enviado hoje" : ("envio as " + hora + "h");
            y = _linha(dc, y, "na fila: " + u["fila"] + " | " + envio);
            if (u["erro"] != null) {
                y = _linha(dc, y, u["erro"].toString());
            }
        } else {
            y = _linha(dc, y, "sem medicoes ainda");
        }
    }
}
