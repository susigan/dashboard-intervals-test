<#
  Copia os ficheiros mais recentes de algumas pastas do relogio (MTP) para
  Downloads\garmin_dump e manda cada um ao servidor, que diz que mensagens
  FIT tem (/api/debug/fit-inspecionar). Para descobrir onde o relogio guarda
  HRV/RR/stress ao longo do dia.

  Uso (relogio ligado por USB, Garmin Express fechado):
    powershell -ExecutionPolicy Bypass -File .\inspecionar_pastas_relogio.ps1
#>
param(
    [string[]]$Pastas  = @("HSA", "HRVStatus", "Monitor", "Metrics", "SkinTemp", "Sleep"),
    [int]$PorPasta     = 3,
    [string]$Servidor  = "https://dashboard-intervals-test-atheltica.up.railway.app",
    [string]$TokenFile = "$env:USERPROFILE\connectiq-keys\token.txt"
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
function Ok($t)   { Write-Host "  OK  $t" -ForegroundColor Green }
function Info($t) { Write-Host "      $t" }
function Aviso($t){ Write-Host "  !!  $t" -ForegroundColor Yellow }

if (-not (Test-Path $TokenFile)) { Aviso "nao encontrei $TokenFile"; exit 1 }
$Token = ([IO.File]::ReadAllText($TokenFile)).Trim()
$Dump = Join-Path $env:USERPROFILE "Downloads\garmin_dump"
New-Item -ItemType Directory -Force -Path $Dump | Out-Null

$shell = New-Object -ComObject Shell.Application
$rel = $shell.Namespace(17).Items() | Where-Object { $_.Name -match "f.nix|fenix|Garmin" } | Select-Object -First 1
if (-not $rel) { Aviso "relogio nao encontrado em 'Este PC' (USB ligado? Garmin Express fechado?)"; exit 1 }
$f = $rel.GetFolder
$f = ($f.Items() | Where-Object { $_.IsFolder } | Select-Object -First 1).GetFolder        # Internal Storage
$garmin = ($f.Items() | Where-Object { $_.Name -eq "GARMIN" } | Select-Object -First 1).GetFolder
if (-not $garmin) { Aviso "nao encontrei GARMIN"; exit 1 }
Ok "relogio: $($rel.Name)"

function Ficheiros($pasta) {
    # ficheiros da pasta e de uma subpasta abaixo
    $out = @()
    foreach ($i in $pasta.Items()) {
        if ($i.IsFolder) { foreach ($j in $i.GetFolder.Items()) { if (-not $j.IsFolder) { $out += $j } } }
        else { $out += $i }
    }
    return $out
}

$resultados = @()
foreach ($nome in $Pastas) {
    Write-Host ""
    Write-Host "[$nome]" -ForegroundColor Cyan
    $item = $garmin.Items() | Where-Object { $_.Name -eq $nome } | Select-Object -First 1
    if (-not $item) { Aviso "pasta nao existe"; continue }
    $todos = @(Ficheiros $item.GetFolder | Sort-Object ModifyDate -Descending)
    Info ("{0} ficheiros; mais recentes:" -f $todos.Count)
    $todos | Select-Object -First 6 | ForEach-Object { Info ("  {0}  {1:N0} KB  {2}" -f $_.Name, ($_.Size / 1KB), $_.ModifyDate) }
    $destDir = Join-Path $Dump $nome
    New-Item -ItemType Directory -Force -Path $destDir | Out-Null
    $dest = $shell.Namespace($destDir)
    foreach ($fi in ($todos | Select-Object -First $PorPasta)) {
        $dest.CopyHere($fi, 16 + 4)
        $local = $null
        for ($k = 0; $k -lt 60 -and -not $local; $k++) {
            Start-Sleep -Milliseconds 500
            $local = Get-ChildItem $destDir -File | Where-Object { $_.BaseName -eq [IO.Path]::GetFileNameWithoutExtension($fi.Name) -or $_.Name -eq $fi.Name } | Select-Object -First 1
        }
        if (-not $local) { Aviso "nao consegui copiar $($fi.Name)"; continue }
        Start-Sleep -Milliseconds 500
        try {
            $uri = "$Servidor/api/debug/fit-inspecionar?token=$Token&nome=" + [uri]::EscapeDataString("$nome/$($local.Name)")
            $r = Invoke-RestMethod -Method Post -Uri $uri -InFile $local.FullName -ContentType "application/octet-stream"
            $resultados += $r
            if ($r.fit) {
                $top = ($r.mensagens | Select-Object -First 8 | ForEach-Object { "$($_.nome)=$($_.n)" }) -join ", "
                Ok "$($local.Name): FIT -> $top"
            } else {
                Ok "$($local.Name): nao e FIT ($($r.bytes) bytes, inicio $($r.cabecalho_hex))"
            }
        } catch {
            Aviso "$($local.Name): o servidor respondeu erro: $($_.Exception.Message)"
        }
    }
}
$json = Join-Path $Dump "resultado.json"
$resultados | ConvertTo-Json -Depth 8 | Set-Content -Path $json -Encoding UTF8
Write-Host ""
Write-Host "Resultado completo: $json  (copia o conteudo e manda-o)" -ForegroundColor Cyan
