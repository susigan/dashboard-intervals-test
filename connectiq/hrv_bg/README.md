# HRV 24h — protótipo Connect IQ

App para o Fenix 7S que, **a cada 5 min e em segundo plano**, liga o leitor de
batimentos ~20 s, junta os intervalos entre batimentos (RR/BBI) e manda-os,
com a FC e o stress do histórico do relógio, para `POST /api/garmin-ciq/rr`.
O servidor guarda o pacote cru e calcula o rMSSD (`garmin_ciq.py`).

Serve para responder, no teu relógio:
1. o Fenix 7S entrega ao Connect IQ os intervalos do **sensor do pulso** (sem cinta)?
2. o leitor de batimentos funciona **dentro do serviço em segundo plano**?
3. quantos RR limpos saem por medição, de dia e de noite, e quanto gasta de bateria?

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
sair: as medições continuam sozinhas. O telemóvel tem de estar perto com o
Garmin Connect aberto em segundo plano (é por ele que o pedido sai).

O ecrã da app mostra se está registada e o resultado da última medição
(hora, n.º de RR, código HTTP) — só se actualiza com a app aberta.

## Ver o que chegou

`/api/debug/garmin-ciq?horas=24` — pacotes, quantos com RR, rMSSD, passo
entre medições, erros e os pontos (UTC).

| O que vês | O que quer dizer |
|---|---|
| `n_rr` 15–30 por pacote e `rmssd` preenchido | resposta **sim** às perguntas 1 e 2 |
| pacotes chegam mas `n_rr` = 0 | o segundo plano corre, mas o relógio não dá RR do pulso ali |
| `erro` começa por `listener:` | o leitor de batimentos não é permitido em segundo plano |
| nada chega | ver o ecrã da app (HTTP ≠ 200, token, telemóvel longe) |

## Limitações conhecidas

- O Connect IQ só acorda o serviço **a cada 5 min no mínimo** e dá-lhe **30 s**.
- RR do pulso com movimento tem muito artefacto; o servidor filtra (300–2000 ms
  e saltos > 20%) mas guarda o cru para refazer o filtro depois.
- Não foi compilado neste repositório (o dispositivo exige login no SDK Manager).
