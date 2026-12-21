<#
  Copia HrvBg.prg para o relogio (GARMIN\Apps), por MTP ou por letra de disco.

  Uso:
    powershell -ExecutionPolicy Bypass -File .\copiar_para_relogio.ps1
    powershell -ExecutionPolicy Bypass -File .\copiar_para_relogio.ps1 -Prg "C:\caminho\HrvBg.prg"

  Antes: liga o relogio por USB, desbloqueia-o, e FECHA o Garmin Express
  (se estiver aberto, ele prende o relogio e o Windows nao deixa copiar).
#>
param([string]$Prg = "$env:USERPROFILE\Downloads\HrvBg.prg")

function Ok($t)   { Write-Host "  OK  $t" -ForegroundColor Green }
function Info($t) { Write-Host "      $t" }
function Aviso($t){ Write-Host "  !!  $t" -ForegroundColor Yellow }

if (-not (Test-Path $Prg)) {
    $achado = Get-ChildItem "$env:USERPROFILE\Downloads" -Recurse -Filter "HrvBg.prg" -ErrorAction SilentlyContinue |
              Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($achado) { $Prg = $achado.FullName } else { Aviso "nao encontrei HrvBg.prg"; exit 1 }
}
$Prg = (Resolve-Path $Prg).Path
Ok ("ficheiro: {0} ({1:N0} KB)" -f $Prg, ((Get-Item $Prg).Length / 1KB))

$ge = Get-Process -Name "GarminExpress*", "express*" -ErrorAction SilentlyContinue
if ($ge) { Aviso "o Garmin Express esta aberto: fecha-o (tambem no icone ao lado do relogio do Windows) e corre outra vez" }

# 1) Modo disco: o relogio aparece com uma letra (ex.: E:\GARMIN\Apps) -------
foreach ($d in Get-PSDrive -PSProvider FileSystem) {
    foreach ($sub in "GARMIN\Apps", "GARMIN\APPS") {
        $alvo = Join-Path $d.Root $sub
        if (Test-Path $alvo) {
            Copy-Item $Prg -Destination $alvo -Force
            if (Test-Path (Join-Path $alvo (Split-Path $Prg -Leaf))) {
                Ok "copiado para $alvo (modo disco)"
                Write-Host "  Agora: ejecta o relogio no Windows, desliga o cabo e abre a app 'HRV 24h'." -ForegroundColor Cyan
                exit 0
            }
        }
    }
}
Info "nenhuma unidade com GARMIN\Apps; a tentar MTP..."

# 2) Modo MTP: o relogio aparece em 'Este PC' como dispositivo ----------------
$shell = New-Object -ComObject Shell.Application
$pc = $shell.Namespace(17)
Info "dispositivos em 'Este PC':"
$pc.Items() | ForEach-Object { Info "  - $($_.Name)" }
$rel = $pc.Items() | Where-Object { $_.Name -match "f.nix|fenix|Garmin|7S" } | Select-Object -First 1
if (-not $rel) {
    Aviso "o relogio nao aparece em 'Este PC'."
    Aviso "Confere: cabo de dados (nao so de carga), relogio desbloqueado, e no relogio"
    Aviso "Definicoes > Sistema > Modo USB = MTP (ou Garmin/Disco). Depois corre outra vez."
    exit 1
}
Ok "relogio: $($rel.Name)"

function Entrar($pasta, $padrao) {
    $itens = @($pasta.Items())
    Info ("  em '{0}': {1}" -f $pasta.Title, (($itens | ForEach-Object { $_.Name }) -join ", "))
    $i = $itens | Where-Object { $_.IsFolder -and $_.Name -match $padrao } | Select-Object -First 1
    if ($i) { return $i.GetFolder }
    return $null
}

$f = $rel.GetFolder
$f = Entrar $f "^(Internal Storage|Armazenamento interno|Armazenamento Interno|Primary|Interno)"
if (-not $f) { Aviso "nao encontrei o armazenamento interno (nomes acima)"; exit 1 }
$f = Entrar $f "^GARMIN$"
if (-not $f) { Aviso "nao encontrei a pasta GARMIN (nomes acima)"; exit 1 }
$f = Entrar $f "^Apps$"
if (-not $f) { Aviso "nao encontrei a pasta Apps dentro de GARMIN (nomes acima)"; exit 1 }

$nome = Split-Path $Prg -Leaf
$base = [IO.Path]::GetFileNameWithoutExtension($nome)
$tamanho = (Get-Item $Prg).Length
function Achar($pasta) {
    $pasta.Items() | Where-Object { $_.Name -eq $nome -or $_.Name -eq $base } | Select-Object -First 1
}

# Por MTP o Windows ignora o 'Sim a todos' e abre a janela "Copiar / Nao copiar",
# que fecha sozinha quando o script acaba. Por isso a versao antiga sai antes:
# move-a para uma pasta no PC (mover nao pergunta nada) e so depois copia a nova.
$antiga = Achar $f
if ($antiga) {
    $bak = Join-Path $env:TEMP ("hrvbg_antigo_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
    New-Item -ItemType Directory -Path $bak -Force | Out-Null
    $shell.Namespace($bak).MoveHere($antiga, 4 + 16 + 1024)
    for ($i = 0; $i -lt 30 -and (Achar $f); $i++) { Start-Sleep -Seconds 1 }
    if (Achar $f) {
        Aviso "nao consegui tirar a versao antiga de GARMIN\Apps. Apaga-a a mao e corre outra vez."
        exit 1
    }
    Info "versao antiga tirada do relogio (copia em $bak)"
}

$f.CopyHere($Prg, 4 + 16 + 1024)
# Por MTP o Windows mostra 0 KB para os ficheiros do relogio, por isso nao da
# para comparar tamanhos: espera o ficheiro aparecer e mais uns segundos para
# a copia (que corre em segundo plano) acabar antes de o script sair.
Info "a copiar (ate 60 s)..."
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    if (Achar $f) {
        Start-Sleep -Seconds 5
        Ok ("copiado para {0}\...\GARMIN\Apps\{1} ({2:N0} KB, MTP)" -f $rel.Name, $nome, ($tamanho / 1KB))
        Write-Host "  Agora: desliga o cabo e abre a app 'HRV 24h' no relogio." -ForegroundColor Cyan
        exit 0
    }
}
Aviso "o ficheiro nao apareceu em GARMIN\Apps depois de 60 s."
Aviso "Arrasta a mao $Prg para fenix 7S\Internal Storage\GARMIN\Apps (a versao antiga ja saiu, nao vai perguntar nada)."
exit 1
