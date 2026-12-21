<#
  HRV 24h - prepara, compila e instala o prototipo Connect IQ no Windows.

  Uso (PowerShell, na pasta Downloads):
    powershell -ExecutionPolicy Bypass -File .\instalar.ps1

  O que faz, por ordem (pode correr outra vez: o que ja estiver feito e saltado):
    1. descompacta o SDK Manager (connectiq-sdk-manager-windows.zip)
    2. abre o SDK Manager para entrares com a conta Garmin e baixares
       o SDK mais recente e o dispositivo "fenix 7S"
    3. confirma o Java (o compilador precisa de Java 17+)
    4. cria a chave de programador (uma vez) em %USERPROFILE%\connectiq-keys
    5. baixa o codigo da app do GitHub
    6. gera o token e escreve-o so na copia local (nunca no GitHub)
    7. compila HrvBg.prg para o fenix7s
    8. tenta copiar para o relogio (GARMIN\APPS); se nao der, abre a pasta
#>
param(
    [string]$Zip     = "$env:USERPROFILE\Downloads\connectiq-sdk-manager-windows.zip",
    [string]$Branch  = "main",
    [string]$Device  = "fenix7s",
    [string]$Servidor = "https://dashboard-intervals-test-atheltica.up.railway.app"
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # a barra de progresso torna o download muito lento no PS 5.1
$Downloads = Split-Path $Zip -Parent
$Log = Join-Path $Downloads "instalar_hrv_log.txt"
try { Start-Transcript -Path $Log -Force | Out-Null } catch { }

# Qualquer erro que pare o script aparece aqui, com a linha, e fica no log.
trap {
    Write-Host ""
    Write-Host "    ERRO  $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "    linha $($_.InvocationInfo.ScriptLineNumber): $($_.InvocationInfo.Line.Trim())" -ForegroundColor Red
    Write-Host "    log completo: $Log" -ForegroundColor Yellow
    try { Stop-Transcript | Out-Null } catch { }
    exit 1
}
$Keys      = Join-Path $env:USERPROFILE "connectiq-keys"
$CiqHome   = Join-Path $env:APPDATA "Garmin\ConnectIQ"

function Passo($n, $t) { Write-Host ""; Write-Host "[$n] $t" -ForegroundColor Cyan }
function Ok($t)   { Write-Host "    OK  $t" -ForegroundColor Green }
function Aviso($t){ Write-Host "    !!  $t" -ForegroundColor Yellow }
function Parar($t){ Write-Host "    ERRO  $t" -ForegroundColor Red; try { Stop-Transcript | Out-Null } catch { }; exit 1 }

# 1. SDK Manager -------------------------------------------------------------
Passo 1 "SDK Manager"
$MgrDir = Join-Path $Downloads "connectiq-sdk-manager"
if (-not (Test-Path $MgrDir)) {
    if (-not (Test-Path $Zip)) { Parar "nao encontrei $Zip" }
    Expand-Archive -Path $Zip -DestinationPath $MgrDir -Force
    Ok "descompactado em $MgrDir"
} else { Ok "ja descompactado em $MgrDir" }
$Mgr = Get-ChildItem $MgrDir -Recurse -Filter "sdkmanager*.exe" | Select-Object -First 1
if (-not $Mgr) { Parar "nao encontrei sdkmanager.exe dentro de $MgrDir" }

# 2. SDK e dispositivo -------------------------------------------------------
Passo 2 "SDK e dispositivo $Device"
function Achar-Sdk {
    $cfg = Join-Path $CiqHome "current-sdk.cfg"
    if (Test-Path $cfg) {
        $p = (Get-Content $cfg -Raw).Trim()
        if ($p -and (Test-Path (Join-Path $p "bin\monkeyc.bat"))) { return $p }
    }
    $sdks = Join-Path $CiqHome "Sdks"
    if (Test-Path $sdks) {
        $d = Get-ChildItem $sdks -Directory | Sort-Object Name -Descending |
             Where-Object { Test-Path (Join-Path $_.FullName "bin\monkeyc.bat") } |
             Select-Object -First 1
        if ($d) { return $d.FullName }
    }
    return $null
}
$Sdk = Achar-Sdk
$DevDir = Join-Path $CiqHome "Devices\$Device"
if (-not $Sdk -or -not (Test-Path $DevDir)) {
    Write-Host "    Vou abrir o SDK Manager. Nele:"
    Write-Host "      - entra com a tua conta Garmin"
    Write-Host "      - separador SDK: baixa o mais recente e clica 'Use as Active SDK'"
    Write-Host "      - separador Devices: procura 'fenix 7S' e baixa"
    Start-Process $Mgr.FullName
    Read-Host "    Quando terminares, carrega Enter aqui"
    $Sdk = Achar-Sdk
}
if (-not $Sdk) { Parar "SDK nao encontrado em $CiqHome (activa um SDK no SDK Manager)" }
if (-not (Test-Path $DevDir)) { Parar "dispositivo $Device nao encontrado em $DevDir (baixa-o no separador Devices)" }
Ok "SDK: $Sdk"
Ok "dispositivo: $DevDir"

# 3. Java --------------------------------------------------------------------
Passo 3 "Java"
$java = Get-Command java -ErrorAction SilentlyContinue
if (-not $java) {
    Aviso "Java nao encontrado. Instala o JDK 17 (por exemplo:"
    Aviso "  winget install EclipseAdoptium.Temurin.17.JDK"
    Aviso ") fecha e abre o PowerShell, e corre este script outra vez."
    exit 1
}
$ErrorActionPreference = "Continue"
$jv = (& java -version 2>&1 | Select-Object -First 1)
$ErrorActionPreference = "Stop"
Ok "$jv"

# 4. Chave de programador ----------------------------------------------------
Passo 4 "Chave de programador"
New-Item -ItemType Directory -Force -Path $Keys | Out-Null
$Key = Join-Path $Keys "developer_key.der"
if (-not (Test-Path $Key)) {
    $openssl = Get-Command openssl -ErrorAction SilentlyContinue
    if (-not $openssl -and (Test-Path "C:\Program Files\Git\usr\bin\openssl.exe")) {
        $openssl = Get-Item "C:\Program Files\Git\usr\bin\openssl.exe"
    }
    if ($openssl) {
        $exe = if ($openssl.Source) { $openssl.Source } else { $openssl.FullName }
        $pem = Join-Path $Keys "developer_key.pem"
        & $exe genrsa -out $pem 4096 2>$null
        & $exe pkcs8 -topk8 -inform PEM -outform DER -in $pem -out $Key -nocrypt
    } elseif ($PSVersionTable.PSVersion.Major -ge 7) {
        $rsa = [System.Security.Cryptography.RSA]::Create(4096)
        [IO.File]::WriteAllBytes($Key, $rsa.ExportPkcs8PrivateKey())
    } else {
        Parar ("sem openssl nem PowerShell 7. Instala o Git for Windows (traz openssl) " +
               "ou o PowerShell 7 (winget install Microsoft.PowerShell) e corre outra vez.")
    }
    if (-not (Test-Path $Key)) { Parar "nao consegui criar $Key" }
    Ok "criada em $Key (guarda esta pasta: a mesma chave assina as proximas versoes)"
} else { Ok "ja existe: $Key" }

# 5. Codigo da app -----------------------------------------------------------
Passo 5 "Codigo da app (branch $Branch)"
$Src = Join-Path $Downloads "hrv_bg_src"
$ZipSrc = Join-Path $Downloads "hrv_bg_src.zip"
$url = "https://codeload.github.com/susigan/dashboard-intervals-test/zip/refs/heads/$Branch"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Write-Host "    a baixar $url"
Invoke-WebRequest -Uri $url -OutFile $ZipSrc -UseBasicParsing
Ok ("baixado: {0:N0} KB" -f ((Get-Item $ZipSrc).Length / 1KB))
if (Test-Path $Src) { Remove-Item $Src -Recurse -Force }
Expand-Archive -Path $ZipSrc -DestinationPath $Src -Force
Ok "descompactado em $Src"
$Proj = Get-ChildItem $Src -Recurse -Filter "monkey.jungle" |
        Where-Object { $_.FullName -like "*hrv_bg*" } | Select-Object -First 1
if (-not $Proj) { Parar "nao encontrei connectiq\hrv_bg no branch $Branch" }
$ProjDir = $Proj.DirectoryName
Ok "projecto em $ProjDir"

# 6. Token -------------------------------------------------------------------
Passo 6 "Token"
$TokFile = Join-Path $Keys "token.txt"
$Token = ""
if (Test-Path $TokFile) { $Token = ([IO.File]::ReadAllText($TokFile)).Trim() }
if ($Token.Length -lt 16) {
    # ficheiro em falta ou vazio: gera um novo (48 caracteres hex)
    $rng = New-Object System.Security.Cryptography.RNGCryptoServiceProvider
    $b = New-Object byte[] 24
    $rng.GetBytes($b)
    $Token = ($b | ForEach-Object { "{0:x2}" -f $_ }) -join ""
    [IO.File]::WriteAllText($TokFile, $Token)
    Ok "token novo gerado"
}
if ($Token.Length -lt 16) { Parar "nao consegui gerar o token" }
$Props = Join-Path $ProjDir "resources\settings\properties.xml"
$x = [xml](Get-Content $Props -Raw)
foreach ($p in $x.properties.property) {
    if ($p.id -eq "token")    { $p.InnerText = $Token }
    if ($p.id -eq "servidor") { $p.InnerText = $Servidor }
}
$x.Save($Props)
if (-not ((Get-Content $Props -Raw) -match [regex]::Escape($Token))) { Parar "o token nao ficou em $Props" }
Ok "token escrito so na copia local ($TokFile)"
Write-Host "    Poe no Railway a variavel:  GARMIN_CIQ_TOKEN = $Token" -ForegroundColor Magenta

# 7. Compilar ----------------------------------------------------------------
Passo 7 "Compilar para $Device"
$Prg = Join-Path $Downloads "HrvBg.prg"
$monkeyc = Join-Path $Sdk "bin\monkeyc.bat"
& $monkeyc -f $Proj.FullName -d $Device -y $Key -o $Prg -w
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $Prg)) {
    Parar "a compilacao falhou: copia as mensagens acima e manda-mas"
}
Ok "compilado: $Prg"

# 8. Copiar para o relogio ---------------------------------------------------
Passo 8 "Copiar para o relogio"
$copiado = $false
try {
    $shell = New-Object -ComObject Shell.Application
    $pc = $shell.Namespace(17)   # Este PC
    $rel = $pc.Items() | Where-Object { $_.Name -match "fenix|f.nix|Garmin" } | Select-Object -First 1
    if ($rel) {
        $f = $rel.GetFolder
        foreach ($nivel in @("Internal Storage|Armazenamento interno|Primary", "GARMIN", "APPS|Apps")) {
            $prox = $f.Items() | Where-Object { $_.Name -match "^($nivel)$" } | Select-Object -First 1
            if (-not $prox) { $f = $null; break }
            $f = $prox.GetFolder
        }
        if ($f) {
            $f.CopyHere($Prg)
            Start-Sleep -Seconds 5
            $copiado = $true
            Ok "copiado para $($rel.Name)\...\GARMIN\APPS"
        }
    }
} catch { }
if (-not $copiado) {
    Aviso "nao encontrei o relogio pelo USB. Liga-o e copia a mao:"
    Aviso "  $Prg  ->  fenix 7S\Internal Storage\GARMIN\APPS"
    Start-Process explorer.exe "/select,`"$Prg`""
}

Write-Host ""
Write-Host "Depois: desliga o cabo, abre a app 'HRV 24h' no relogio uma vez," -ForegroundColor Cyan
Write-Host "deixa o telemovel perto com o Garmin Connect, e ve os dados em:" -ForegroundColor Cyan
Write-Host "  $Servidor/api/debug/garmin-ciq?horas=24" -ForegroundColor Cyan
try { Stop-Transcript | Out-Null } catch { }
