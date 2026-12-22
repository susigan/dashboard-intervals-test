import Toybox.Application;
import Toybox.Lang;
import Toybox.Time;
import Toybox.Time.Gregorian;

// Fila de janelas de 3 min no Storage ("j" + índice), partilhada pela app
// aberta (que grava) e pelo serviço em segundo plano (que envia).
(:background)
module Fila {
    const MAX = 960;        // 2 dias de janelas; passando disso cai a mais antiga

    function idx(chave as String) as Number {
        var v = Application.Storage.getValue(chave);
        return (v instanceof Number) ? v : 0;
    }

    function tamanho() as Number {
        return idx("j_fim") - idx("j_ini");
    }

    function hoje() as Number {
        var g = Gregorian.info(Time.now(), Time.FORMAT_SHORT);
        return (g.year as Number) * 10000 + (g.month as Number) * 100 + (g.day as Number);
    }

    function enfileirar(j as Dictionary) as Void {
        var ini = idx("j_ini");
        var fim = idx("j_fim");
        try {
            Application.Storage.setValue("j" + fim, j);
        } catch (e) {
            // memória da app cheia: larga as 40 mais antigas e tenta outra vez
            for (var k = ini; k < ini + 40 && k < fim; k++) {
                Application.Storage.deleteValue("j" + k);
            }
            ini = (ini + 40 < fim) ? ini + 40 : fim;
            Application.Storage.setValue("j_ini", ini);
            Application.Storage.setValue("j" + fim, j);
        }
        fim += 1;
        while (fim - ini > MAX) {
            Application.Storage.deleteValue("j" + ini);
            ini += 1;
        }
        Application.Storage.setValue("j_ini", ini);
        Application.Storage.setValue("j_fim", fim);
    }
}
