param(
    [string]$Origem = (Join-Path $PSScriptRoot 'dados/operacional'),
    [string]$Banco = (Join-Path $PSScriptRoot 'casa.sqlite3'),
    [string]$Python = 'python',
    [string]$PastaLogs = (Join-Path $PSScriptRoot 'logs'),
    [string]$DestinoPowerBI = (Join-Path $PSScriptRoot 'dados/operacional/powerbi/base.json')
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$env:PYTHONUTF8 = '1'
New-Item -ItemType Directory -Path $PastaLogs -Force | Out-Null
$log = Join-Path $PastaLogs ((Get-Date -Format 'yyyy-MM-dd') + '.log')
$pipeline = Join-Path $PSScriptRoot 'pipeline.py'

Add-Content -LiteralPath $log -Value ("{0} Inicio da carga" -f (Get-Date -Format o))
& $Python $pipeline --banco $Banco carregar $Origem 2>&1 |
    ForEach-Object { Add-Content -LiteralPath $log -Value $_.ToString() }
$codigo = $LASTEXITCODE
if ($codigo -eq 0) {
    $exportador = Join-Path $PSScriptRoot 'exportar_powerbi.py'
    & $Python $exportador --banco $Banco --destino $DestinoPowerBI 2>&1 |
        ForEach-Object { Add-Content -LiteralPath $log -Value $_.ToString() }
    $codigo = $LASTEXITCODE
}
Add-Content -LiteralPath $log -Value ("{0} Fim da carga. Codigo {1}" -f (Get-Date -Format o), $codigo)
exit $codigo
