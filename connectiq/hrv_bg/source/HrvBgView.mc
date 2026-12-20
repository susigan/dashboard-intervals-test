import Toybox.Application;
import Toybox.Background;
import Toybox.Graphics;
import Toybox.Lang;
import Toybox.Time;
import Toybox.Time.Gregorian;
import Toybox.WatchUi;

// Ecrã de estado: se o serviço está registado e o resultado da última
// medição (hora, quantos RR, resposta HTTP do servidor).
class HrvBgView extends WatchUi.View {

    function initialize() {
        View.initialize();
    }

    function onUpdate(dc as Graphics.Dc) as Void {
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
        dc.clear();
        var cx = dc.getWidth() / 2;
        var y = dc.getHeight() / 4;
        var f = Graphics.FONT_SMALL;
        var reg = Background.getTemporalEventRegisteredTime() != null;
        dc.drawText(cx, y, f, "HRV 24h", Graphics.TEXT_JUSTIFY_CENTER);
        y += dc.getFontHeight(f) + 4;
        dc.drawText(cx, y, Graphics.FONT_XTINY,
                    reg ? "a medir a cada 5 min" : "NAO registado",
                    Graphics.TEXT_JUSTIFY_CENTER);
        y += dc.getFontHeight(Graphics.FONT_XTINY) + 8;
        var u = Application.Storage.getValue("ultimo");
        if (u instanceof Dictionary) {
            var t = u["t"];
            if (t instanceof Number) {
                var g = Gregorian.info(new Time.Moment(t), Time.FORMAT_SHORT);
                dc.drawText(cx, y, Graphics.FONT_XTINY,
                            "ultima " + g.hour.format("%02d") + ":" + g.min.format("%02d"),
                            Graphics.TEXT_JUSTIFY_CENTER);
                y += dc.getFontHeight(Graphics.FONT_XTINY) + 2;
            }
            dc.drawText(cx, y, Graphics.FONT_XTINY,
                        "RR " + u["n"] + "  HTTP " + u["http"],
                        Graphics.TEXT_JUSTIFY_CENTER);
            y += dc.getFontHeight(Graphics.FONT_XTINY) + 2;
            if (u["erro"] != null) {
                dc.drawText(cx, y, Graphics.FONT_XTINY, u["erro"].toString(),
                            Graphics.TEXT_JUSTIFY_CENTER);
            }
        } else {
            dc.drawText(cx, y, Graphics.FONT_XTINY, "sem medicoes ainda",
                        Graphics.TEXT_JUSTIFY_CENTER);
        }
    }
}
