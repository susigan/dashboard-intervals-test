import Toybox.ActivityMonitor;
import Toybox.Application;
import Toybox.Background;
import Toybox.Graphics;
import Toybox.Lang;
import Toybox.Math;
import Toybox.Sensor;
import Toybox.SensorHistory;
import Toybox.System;
import Toybox.Time;
import Toybox.Time.Gregorian;
import Toybox.Timer;
import Toybox.WatchUi;

// A app aberta é quem grava: o Fenix só entrega os intervalos entre
// batimentos (RR) com uma app aberta a pedi-los. Fica no ecrã como um
// mostrador (hora e data) e, para gastar pouco:
//  - não guarda os RR: vai somando o que o rMSSD precisa;
//  - fecha uma janela a cada 3 min do relógio (00:00, 00:03, ...), a grade
//    do Beta Model, e guarda só o resumo na fila;
//  - redesenha o ecrã uma vez por minuto.
class HrvBgView extends WatchUi.View {

    const JANELA = 180;               // s
    const RR_MIN = 300;
    const RR_MAX = 2000;

    private var _jIni as Number = 0;  // início da janela (múltiplo de 3 min)
    private var _gIni as Number = 0;  // quando começou a gravar nesta janela
    private var _n as Number = 0;     // batimentos recebidos
    private var _nl as Number = 0;    // batimentos limpos
    private var _nd as Number = 0;    // diferenças válidas
    private var _sq as Number = 0;    // soma dos quadrados das diferenças
    private var _sr as Number = 0;    // soma dos RR limpos
    private var _ant as Number = 0;   // RR limpo anterior (0 = nenhum)
    private var _ultRmssd as Float? = null;
    private var _ultFc as Number? = null;
    private var _erro as String? = null;
    // modo teste: guarda também cada batimento cru da janela (para testar
    // filtros contra a cinta). Liga/desliga com START; desliga-se sozinho.
    // Cada leitura do sensor (~4 s) entra como uma marca negativa,
    // -(1 + ms desde o início da janela), seguida dos seus RR: assim o
    // servidor sabe onde o relógio perdeu batimentos.
    private var _cru as Array<Number> = [] as Array<Number>;
    const CRU_MAX = 700;              // marcas + batimentos por janela
    private var _testeAte as Number = 0;  // modo teste ligado até (s Unix)
    private var _tIni as Number = 0;      // System.getTimer() no início da janela
    private var _ultCob as Number? = null; // % do tempo coberto por batimentos
    private var _timer as Timer.Timer? = null;
    private var _passosIni as Number? = null; // passos do dia no início da janela

    function initialize() {
        View.initialize();
    }

    function onShow() as Void {
        Application.Storage.setValue("fg", 1);
        var ate = Application.Storage.getValue("cru_ate");
        _testeAte = (ate instanceof Number) ? ate : 0;
        _erro = null;
        _novaJanela(Time.now().value());
        try {
            Sensor.setEnabledSensors([Sensor.SENSOR_ONBOARD_HEARTRATE] as Array<Sensor.SensorType>);
        } catch (e) {
        }
        // 4 s por chamada gasta menos; se o relógio não aceitar, 1 s
        if (!_registar(4) && !_registar(1)) {
            _erro = "sem leitor";
        }
        _timer = new Timer.Timer();
        _agendarMinuto();
    }

    private function _registar(periodo as Number) as Boolean {
        try {
            Sensor.registerSensorDataListener(method(:onDados), {
                :period => periodo,
                :heartBeatIntervals => { :enabled => true }
            });
            return true;
        } catch (e) {
            return false;
        }
    }

    function onHide() as Void {
        Application.Storage.setValue("fg", 0);
        try {
            Sensor.unregisterSensorDataListener();
        } catch (e) {
        }
        if (_timer != null) {
            (_timer as Timer.Timer).stop();
            _timer = null;
        }
        // guarda o pedaço da janela que ficou a meio (o servidor vê a duração)
        _fecharJanela(Time.now().value());
    }

    // Modo teste ligado até ao instante guardado em "cru_ate" (s Unix).
    function modoTeste() as Boolean {
        return Time.now().value() < _testeAte;
    }

    // START: liga o modo teste por 1 h, ou desliga-o
    function alternarTeste() as Void {
        _testeAte = modoTeste() ? 0 : Time.now().value() + 3600;
        Application.Storage.setValue("cru_ate", _testeAte);
        WatchUi.requestUpdate();
    }

    // redesenha quando o minuto muda (e só aí)
    private function _agendarMinuto() as Void {
        var falta = 60 - System.getClockTime().sec;
        if (_timer != null) {
            (_timer as Timer.Timer).start(method(:onMinuto), falta * 1000 + 50, false);
        }
    }

    function onMinuto() as Void {
        WatchUi.requestUpdate();
        _agendarMinuto();
    }

    private function _novaJanela(agora as Number) as Void {
        _jIni = agora - (agora % JANELA);
        _gIni = agora;
        _n = 0;
        _nl = 0;
        _nd = 0;
        _sq = 0;
        _sr = 0;
        _ant = 0;
        _tIni = System.getTimer();
        _cru = [] as Array<Number>;
        _passosIni = _passos();
    }

    // passos do dia até agora (o relógio já conta; zera à meia-noite)
    private function _passos() as Number? {
        var info = ActivityMonitor.getInfo();
        return (info has :steps) ? info.steps : null;
    }

    private function _fecharJanela(agora as Number) as Void {
        if (_n == 0) {
            return;
        }
        var fim = (agora < _jIni + JANELA) ? agora : _jIni + JANELA;
        var j = {"t" => _jIni, "d" => fim - _gIni, "n" => _n, "nl" => _nl,
                 "nd" => _nd, "sq" => _sq, "sr" => _sr,
                 "bat" => System.getSystemStats().battery.toNumber()}
                as Dictionary<String, Application.PropertyValueType>;
        // passos dados na janela: separa andar de estar parado
        var p = _passos();
        if (p != null && _passosIni != null) {
            j["ps"] = (p >= _passosIni) ? p - _passosIni : p;
        }
        try {
            var it = SensorHistory.getStressHistory({:period => 1});
            if (it != null) {
                var a = it.next();
                if (a != null && a.data != null) {
                    j["st"] = (a.data as Numeric).toNumber();
                }
            }
        } catch (e) {
        }
        if (_cru.size() > 0) {
            j["rr"] = _cru as Array<Application.PropertyValueType>;
            _cru = [] as Array<Number>;
        }
        Fila.enfileirar(j);
        _ultRmssd = (_nd >= 30) ? Math.sqrt(_sq.toFloat() / _nd).toFloat() : null;
        _ultFc = (_nl > 0) ? (60000 * _nl / _sr) : null;
        var dur = fim - _gIni;
        _ultCob = (dur > 0) ? (_sr / (dur * 10)) : null;
        _n = 0;
    }

    function onDados(dados as Sensor.SensorData) as Void {
        var agora = Time.now().value();
        if (agora >= _jIni + JANELA) {
            _fecharJanela(agora);
            _novaJanela(agora);
        }
        var hrd = dados.heartRateData;
        if (hrd == null) {
            return;
        }
        var ints = hrd.heartBeatIntervals;
        if (ints == null) {
            return;
        }
        var cru = modoTeste() && _cru.size() < CRU_MAX;
        if (cru && ints.size() > 0) {
            _cru.add(-(1 + System.getTimer() - _tIni));
        }
        for (var i = 0; i < ints.size(); i++) {
            var rr = ints[i];
            _n += 1;
            if (cru && _cru.size() < CRU_MAX) {
                _cru.add(rr);
            }
            if (rr < RR_MIN || rr > RR_MAX) {
                _ant = 0;
                continue;
            }
            _nl += 1;
            _sr += rr;
            if (_ant > 0) {
                var d = rr - _ant;
                if ((d < 0 ? -d : d) * 5 <= _ant) {   // salto <= 20%
                    _nd += 1;
                    _sq += d * d;
                }
            }
            _ant = rr;
        }
    }

    // Ecrã: bateria, hora grande e data; o resto pequeno, em cinzento, no fundo.
    // Só é redesenhado uma vez por minuto (o temporizador de onShow).
    function onUpdate(dc as Graphics.Dc) as Void {
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
        dc.clear();
        var w = dc.getWidth();
        var h = dc.getHeight();
        var cx = w / 2;
        var agora = Gregorian.info(Time.now(), Time.FORMAT_MEDIUM);

        var fHora = Graphics.FONT_NUMBER_HOT;
        var yHora = h / 2 - dc.getFontHeight(fHora) / 2 - h / 12;
        // bateria acima da hora
        var bat = System.getSystemStats().battery;
        dc.drawText(cx, yHora - dc.getFontHeight(Graphics.FONT_SMALL), Graphics.FONT_SMALL,
                    bat.format("%.0f") + "%", Graphics.TEXT_JUSTIFY_CENTER);
        dc.drawText(cx, yHora, fHora,
                    agora.hour.format("%02d") + ":" + agora.min.format("%02d"),
                    Graphics.TEXT_JUSTIFY_CENTER);
        var yData = yHora + dc.getFontHeight(fHora);
        dc.drawText(cx, yData, Graphics.FONT_SMALL,
                    agora.day_of_week + " " + agora.day + " " + agora.month,
                    Graphics.TEXT_JUSTIFY_CENTER);

        dc.setColor(Graphics.COLOR_LT_GRAY, Graphics.COLOR_TRANSPARENT);
        var fp = Graphics.FONT_XTINY;
        var y = h - 2 * dc.getFontHeight(fp) - h / 14;
        var linha1;
        if (_erro != null) {
            linha1 = "sensor: " + _erro;
        } else if (_ultRmssd != null) {
            linha1 = "rMSSD " + (_ultRmssd as Float).format("%.0f") + "  FC " + _ultFc;
        } else {
            linha1 = "HRV: a medir";
        }
        dc.drawText(cx, y, fp, linha1, Graphics.TEXT_JUSTIFY_CENTER);
        y += dc.getFontHeight(fp);
        if (modoTeste()) {
            // cobertura ~100% = o relógio está a receber uma cinta, não o pulso
            var ate = Gregorian.info(new Time.Moment(_testeAte), Time.FORMAT_SHORT);
            var txt = "TESTE ate " + ate.hour.format("%02d") + ":" + ate.min.format("%02d");
            if (_ultCob != null) {
                txt += ((_ultCob as Number) >= 95 ? " | CINTA? " : " | pulso ") + _ultCob + "%";
            }
            dc.setColor(Graphics.COLOR_ORANGE, Graphics.COLOR_TRANSPARENT);
            dc.drawText(cx, y - 2 * dc.getFontHeight(fp), fp, txt, Graphics.TEXT_JUSTIFY_CENTER);
            dc.setColor(Graphics.COLOR_LT_GRAY, Graphics.COLOR_TRANSPARENT);
        } else {
            // o que o processo de fundo leu (stress 24 h) na última vez
            var diag = Application.Storage.getValue("bg_diag");
            if (diag instanceof String) {
                dc.drawText(cx, y - 2 * dc.getFontHeight(fp), fp, diag, Graphics.TEXT_JUSTIFY_CENTER);
            }
        }
        var env = Application.Storage.getValue("enviado_dia");
        var u = Application.Storage.getValue("ultimo");
        var linha2 = "fila " + Fila.tamanho();
        if (env instanceof Number && env == Fila.hoje()) {
            linha2 += " | enviado";
        } else if (u instanceof Dictionary && u["http"] != null) {
            linha2 += " | http " + u["http"];
        }
        dc.drawText(cx, y, fp, linha2, Graphics.TEXT_JUSTIFY_CENTER);
    }
}

// START (ou toque) liga/desliga o modo teste
class HrvBgDelegate extends WatchUi.BehaviorDelegate {
    private var _vista as HrvBgView;

    function initialize(vista as HrvBgView) {
        BehaviorDelegate.initialize();
        _vista = vista;
    }

    function onSelect() as Boolean {
        _vista.alternarTeste();
        return true;
    }
}
