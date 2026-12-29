# Abre o pop-up (abrir.pyw), como o atalho. Sem -Real, apenas mostra o que faria.
param([switch]$Real, [switch]$Pausado)
Set-Location $PSScriptRoot
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONUTF8 = '1'
$opcoes = @()
if ($Real) { $opcoes += '--real' }
if ($Pausado) { $opcoes += '--pausado' }
& "$PSScriptRoot\.venv\Scripts\python.exe" "$PSScriptRoot\abrir.pyw" @opcoes
