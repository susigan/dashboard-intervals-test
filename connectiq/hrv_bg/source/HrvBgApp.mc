// HRV 24h: protótipo. Com a app aberta no ecrã (fica como mostrador), o
// relógio entrega todos os intervalos entre batimentos (RR); a app calcula
// o rMSSD em janelas de 3 min e guarda-as numa fila. O serviço em segundo
// plano só envia essa fila para o servidor, uma vez por dia.
//
// No Fenix 7S o RR só chega com uma app aberta a pedi-lo: em segundo plano,
// com o relógio no mostrador, vem a FC mas não os intervalos (testado).
import Toybox.Application;
import Toybox.Background;
import Toybox.Lang;
import Toybox.System;
import Toybox.Time;
import Toybox.WatchUi;

(:background)
class HrvBgApp extends Application.AppBase {

    function initialize() {
        AppBase.initialize();
    }

    // Abrir a app uma vez basta: o evento fica registado mesmo depois de a
    // fechares, e o Connect IQ acorda o serviço a cada 5 min (o mínimo).
    function onStart(state as Dictionary?) as Void {
    }

    function getServiceDelegate() as [System.ServiceDelegate] {
        return [new RrServiceDelegate()];
    }

    (:typecheck(disableBackgroundCheck))
    function getInitialView() as [WatchUi.Views] or [WatchUi.Views, WatchUi.InputDelegates] {
        if (Background.getTemporalEventRegisteredTime() == null) {
            Background.registerForTemporalEvent(new Time.Duration(5 * 60));
        }
        // Abrir a app = "manda já": a próxima medição envia a fila mesmo que
        // o envio do dia já tenha sido feito.
        Application.Storage.deleteValue("enviado_dia");
        var vista = new HrvBgView();
        return [vista, new HrvBgDelegate(vista)];
    }

    // O resultado de cada medição (só chega aqui com a app aberta).
    (:typecheck(disableBackgroundCheck))
    function onBackgroundData(data as Application.PersistableType) as Void {
        if (data != null) {
            Application.Storage.setValue("ultimo", data);
        }
        WatchUi.requestUpdate();
    }
}
