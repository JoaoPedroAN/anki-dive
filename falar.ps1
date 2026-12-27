# Abre o pop-up (rapido.py). Sem -Real, apenas mostra o que faria.
param([switch]$Real, [switch]$Pausado)
Set-Location $PSScriptRoot
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONUTF8 = '1'
# As assinaturas usam o login de cada programa. A chave do Gemini só é lida se
# motor.txt tiver uma linha "gemini:nome-do-modelo".
if ((Test-Path chave.dat) -and (Test-Path motor.txt) -and (Select-String -Path motor.txt -Pattern '^\s*gemini:' -Quiet)) {
    $segura = Get-Content chave.dat | ConvertTo-SecureString
    $env:GEMINI_API_KEY = (New-Object Net.NetworkCredential('', $segura)).Password
}
$opcoes = @()
if ($Real) { $opcoes += '--real' }
if ($Pausado) { $opcoes += '--pausado' }
& "$PSScriptRoot\.venv\Scripts\python.exe" "$PSScriptRoot\rapido.py" @opcoes
