param(
    [string]$Python = (Get-Command python -CommandType Application | Select-Object -First 1).Source,
    [switch]$SomenteConferir,
    [switch]$AtualizarCadastro
)

$ErrorActionPreference = 'Stop'
$nome = 'Casa das Massas - Atualizacao diaria 10h'
$script = Join-Path $PSScriptRoot 'atualizar.ps1'
$pasta = Join-Path $PSScriptRoot 'dados/operacional'
$origem = Join-Path $pasta 'entrada'
$banco = Join-Path $pasta 'casa.sqlite3'
$saida = Join-Path $pasta 'powerbi/base.json'
$pwsh = (Get-Command pwsh -CommandType Application | Select-Object -First 1).Source
$brasilia = 'E. South America Standard Time'
if ((Get-TimeZone).Id -ne $brasilia) {
    throw "Configure esta tarefa em uma máquina com fuso de Brasília ($brasilia)."
}

$argumentos = '-NoProfile -NonInteractive -File "{0}" -Python "{1}" -Origem "{2}" -Banco "{3}" -DestinoPowerBI "{4}"' -f $script, $Python, $origem, $banco, $saida
$hora = [datetime]::Today.AddHours(10)
if ($hora -le (Get-Date)) {
    $hora = $hora.AddDays(1)
}

if ($SomenteConferir) {
    [pscustomobject]@{
        Tarefa = $nome
        PrimeiroGatilho = $hora
        Fuso = $brasilia
        Origem = $origem
        Banco = $banco
        Exportacao = $saida
    }
    return
}

New-Item -ItemType Directory -Path $origem -Force | Out-Null
$usuario = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$opcoesTarefa = @{
    TaskName = $nome
    Action = New-ScheduledTaskAction -Execute $pwsh -Argument $argumentos -WorkingDirectory $PSScriptRoot
    Trigger = New-ScheduledTaskTrigger -Daily -DaysInterval 1 -At $hora
    Principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited
    Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
    Description = 'Importa pedidos e estornos e exporta a fonte do relatório.'
}
if ((Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue) -and -not $AtualizarCadastro) {
    throw "A tarefa '$nome' já existe. Confira sua configuração no Agendador de Tarefas."
}
Register-ScheduledTask @opcoesTarefa -Force:$AtualizarCadastro | Out-Null
Get-ScheduledTaskInfo -TaskName $nome | Select-Object TaskName, NextRunTime
