# Backup local do dashboard (Windows).
# Confere se a pasta local esta igual a branch main do GitHub.
#   - Se estiver atrasada: pergunta se quer atualizar.
#   - Se a resposta for "Nao": na proxima verificacao (3 semanas depois)
#     atualiza sozinho, sem perguntar.
#
# Instalar o agendamento (uma vez, a cada 3 semanas):
#   powershell -ExecutionPolicy Bypass -File scripts\atualizar_backup.ps1 -Instalar
# Rodar a verificacao agora:
#   powershell -ExecutionPolicy Bypass -File scripts\atualizar_backup.ps1

param([switch]$Instalar)

$Pasta  = Split-Path $PSScriptRoot -Parent
$Estado = Join-Path $Pasta '.git\backup_recusado.txt'   # data do ultimo "Nao" (fora do git)
$Titulo = 'Backup Dashboard Intervals'

if ($Instalar) {
    $acao = New-ScheduledTaskAction -Execute 'powershell.exe' `
        -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSCommandPath`""
    $gatilho = New-ScheduledTaskTrigger -Weekly -WeeksInterval 3 -DaysOfWeek (Get-Date).DayOfWeek -At '10:00'
    $config  = New-ScheduledTaskSettingsSet -StartWhenAvailable
    Register-ScheduledTask -TaskName $Titulo -Action $acao -Trigger $gatilho -Settings $config -Force | Out-Null
    Write-Host "Agendado: '$Titulo' a cada 3 semanas, as 10:00, para a pasta $Pasta"
    exit 0
}

Add-Type -AssemblyName System.Windows.Forms
function Aviso($texto, $botoes = 'OK', $icone = 'Information') {
    [System.Windows.Forms.MessageBox]::Show($texto, $Titulo, $botoes, $icone,
        'Button1', 'ServiceNotification')
}

Set-Location $Pasta

if ((git rev-parse --abbrev-ref HEAD) -ne 'main') {
    Aviso "A pasta $Pasta nao esta na branch main. Nada foi feito." 'OK' 'Warning' | Out-Null
    exit 1
}

git fetch origin main --quiet
if ($LASTEXITCODE -ne 0) {
    Aviso 'Nao consegui falar com o GitHub (sem internet?). Tento de novo na proxima vez.' 'OK' 'Warning' | Out-Null
    exit 1
}

$atras = [int](git rev-list --count HEAD..origin/main)
if ($atras -eq 0) {
    Remove-Item $Estado -ErrorAction SilentlyContinue
    exit 0
}

# Ja recusou ha 3 semanas ou mais (1 dia de folga)? Entao atualiza sozinho.
$automatico = $false
if (Test-Path $Estado) {
    $recusa = [datetime]::ParseExact((Get-Content $Estado -Raw).Trim(), 'yyyy-MM-dd', $null)
    $automatico = ((Get-Date) - $recusa).TotalDays -ge 20
}

if (-not $automatico) {
    $resposta = Aviso ("O backup em $Pasta esta $atras commit(s) atras do GitHub.`n`n" +
        "Atualizar agora?`n`nSe responder Nao, ele sera atualizado sozinho daqui a 3 semanas.") `
        'YesNo' 'Question'
    if ($resposta -ne 'Yes') {
        if (-not (Test-Path $Estado)) { Get-Date -Format 'yyyy-MM-dd' | Set-Content $Estado }
        exit 0
    }
}

git pull --ff-only origin main
if ($LASTEXITCODE -ne 0) {
    Aviso ("Nao consegui atualizar $Pasta.`n`nProvavelmente ha arquivos editados so nessa pasta. " +
        "Faca commit/push deles ou descarte-os e rode o script de novo.") 'OK' 'Error' | Out-Null
    exit 1
}

Remove-Item $Estado -ErrorAction SilentlyContinue
if ($automatico) {
    Aviso "Backup atualizado automaticamente ($atras commit(s) novos do GitHub)." | Out-Null
}
