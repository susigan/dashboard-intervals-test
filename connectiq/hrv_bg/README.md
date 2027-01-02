# HRV 24h — protótipo Connect IQ

App para o Fenix 7S que fica **aberta no ecrã, como mostrador** (bateria,
hora grande e data) e grava **todos** os intervalos entre batimentos (RR)
do sensor do pulso. A cada 3 min do relógio (00:00, 00:03, ... — a grade do
Beta Model, 480 janelas/dia) fecha uma janela e guarda só o resumo numa fila:
batimentos recebidos e limpos, diferenças válidas, soma dos quadrados, soma
dos RR, stress e bateria. O serviço em segundo plano só envia essa fila para
`POST /api/garmin-ciq/rr` (`{"v":3,"janelas":[...]}`); o servidor calcula o
rMSSD (`garmin_ciq.py`, mínimo 30 diferenças por janela).

**Porquê aberta:** testado no Fenix 7S, o relógio só entrega os RR com uma
app aberta a pedi-los. Com o relógio no mostrador normal, o segundo plano
recebe a FC mas nenhum intervalo. Mostradores não podem ler o sensor.

Para gastar pouco: não guarda os RR (só as somas), recebe os batimentos de
4 em 4 s e redesenha o ecrã só quando muda o minuto. Depois de uma atividade
o relógio volta ao mostrador normal: abre a app outra vez.

## Atalho no Windows

`instalar.ps1` faz tudo abaixo por ordem (descompacta o SDK Manager, abre-o
para baixares o SDK e o fēnix 7S, cria a chave, baixa este código, gera o
token só na cópia local, compila e tenta copiar para o relógio):

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1
```

## O que precisas no computador

- **Connect IQ SDK** (SDK Manager): https://developer.garmin.com/connect-iq/sdk/
  No SDK Manager, entra com a conta Garmin e descarrega o SDK mais recente e o
  dispositivo **fēnix 7S** (separador Devices). Sem o dispositivo, o
  compilador diz `Invalid device id specified: 'fenix7s'`.
- **Java 17+** e, se quiseres, o VS Code com a extensão *Monkey C*.
- **Chave de programador** (só uma vez):

```bash
openssl genrsa -out developer_key.pem 4096
```

```bash
openssl pkcs8 -topk8 -inform PEM -outform DER -in developer_key.pem -out developer_key.der -nocrypt
```

## Antes de compilar: o token

App instalada por cabo não tem definições no Garmin Connect, por isso o
servidor e o token vão no ficheiro. Em `resources/settings/properties.xml`
põe no `token` o mesmo valor que puseres em `GARMIN_CIQ_TOKEN` no Railway.
**Não faças commit do token.**

## Compilar e instalar

```bash
monkeyc -f monkey.jungle -d fenix7s -y developer_key.der -o HrvBg.prg
```

Liga o relógio por USB e copia `HrvBg.prg` para `GARMIN/APPS/`. Desliga o
cabo, abre a app **HRV 24h** uma vez (regista o evento de 5 min) e podes
voltar ao mostrador: as medições continuam sozinhas.

**Envio uma vez por dia.** As medições ficam numa fila no relógio. A partir
da hora `hora_envio` (6 h por defeito, muda-se nas definições da app no
Garmin Connect) o relógio manda a fila toda, em lotes de 12 encadeados
(~2–3 lotes por execução, ~1 h para um dia inteiro), e não volta a usar o
Bluetooth até ao dia seguinte. Se o telemóvel não estiver perto, tenta a cada
5 min até conseguir. Abrir a app força um envio na medição seguinte
(para ver os dados sem esperar pelo dia seguinte). Fora de hora só envia se a fila passar de 300 medições
(~25 h), para aliviar a memória; o máximo guardado é 400 (~33 h).

O ecrã da app mostra se está registada, a última medição (hora, n.º de RR,
HTTP ou "guardada"), o tamanho da fila e se já enviou hoje.

## 24 h sem a app aberta (stress, FC, Body Battery, respiração)

O rMSSD só sai com a app aberta, mas o resto o relógio guarda sozinho. A cada
5 min o serviço em segundo plano lê o histórico do relógio desde a última
leitura e junta-o em caixas de 3 min, na mesma grade das janelas:

- stress da Garmin (o relógio não o calcula em actividade ou com movimento);
- FC média;
- Body Battery;
- respiração do momento (uma por leitura);
- passos desde a leitura anterior (na última caixa da leitura).

Com a app aberta, cada janela de 3 min leva também os passos dados nela
(`ps`), para separar andar de estar parado nas curvas pós-treino.

Guarda blocos de 1 h na mesma fila e envia-os com as janelas. Com a app
aberta, o bloco espera até a app fechar (até 12 h). No servidor ficam em
`garmin_ciq_fundo`: `/api/debug/garmin-ciq-fundo?horas=24`.

## Modo teste (RR crus)

Para comparar o pulso com uma cinta e testar filtros, carrega em **START**
com a app aberta: aparece "TESTE RR cru até HH:MM" e, durante 1 h, cada
janela leva também todos os batimentos crus (sem filtro). Desliga-se sozinho
ou com outro START. Os RR ficam em `/api/debug/garmin-ciq-janelas?horas=2&rr=1`.

Antes de cada leitura do sensor (~4 s) a app grava uma marca negativa,
`-(1 + ms desde o início da janela)`. Assim o servidor vê onde o relógio
perdeu batimentos. Cada janela de teste traz `filtros`, com o rMSSD por
vários filtros de artefacto (`bruto`, `salto20` = o da app, `salto10`,
`mediana`, `contiguo`) e a `cobertura_pct`.

No ecrã, a linha laranja mostra a cobertura da última janela. "pulso 55%" é
o esperado; "CINTA? 100%" quer dizer que o relógio está a receber uma cinta
(desliga-a em Sensores e acessórios para testar o pulso).

## Ver o que chegou

`/api/debug/garmin-ciq-janelas?horas=24` — janelas de 3 min, quantas com
rMSSD, cobertura (% das janelas possíveis), % de batimentos limpos e os
pontos (UTC). `/api/debug/garmin-ciq` tem os pacotes da versão anterior.

| O que vês | O que quer dizer |
|---|---|
| janelas com `n_rr` ~150–250 e `rmssd` preenchido | a app aberta está a gravar bem |
| `n_rr` alto mas `rmssd` vazio | muito movimento: poucas diferenças válidas |
| janelas só em parte do dia | a app esteve fechada (atividade, ou saíste dela) |
| nada chega | ver no ecrã a linha "fila" e o "http" (telemóvel longe, token) |

## Limitações conhecidas

- O Connect IQ só acorda o serviço **a cada 5 min no mínimo** e dá-lhe **30 s**:
  serve para enviar, não para medir.
- RR do pulso com movimento tem muito artefacto; o servidor filtra (300–2000 ms
  e saltos > 20%) mas guarda o cru para refazer o filtro depois.
- Não foi compilado neste repositório (o dispositivo exige login no SDK Manager).
