// HRV 24h: protótipo. A cada 5 min o serviço em segundo plano liga o
// leitor de batimentos ~20 s, junta os intervalos (RR/BBI) e manda-os,
// com a FC e o stress do histórico do relógio, para o nosso servidor.
//
// Perguntas que este protótipo responde no Fenix 7S:
//  1. o relógio entrega os intervalos do sensor do pulso (sem cinta)?
//  2. o leitor de batimentos funciona dentro do serviço em segundo plano?
//  3. quantos RR limpos saem por medição, de dia e de noite?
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
        return [new HrvBgView()];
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
