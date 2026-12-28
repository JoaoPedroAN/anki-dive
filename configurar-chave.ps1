# Pede a chave do Google Gemini, confere com o Google e guarda criptografada.
# So esta conta do Windows consegue abrir chave.dat (criptografia DPAPI).
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
Write-Host 'Cole a chave do Google AI Studio (botão direito cola) e aperte Enter.'
Write-Host 'Ela aparece como asteriscos. Não cole a chave no chat.'
$segura = Read-Host 'Chave' -AsSecureString
$chave = (New-Object Net.NetworkCredential('', $segura)).Password.Trim()
if (-not $chave) { Write-Host 'Nenhuma chave digitada.' -ForegroundColor Red; exit 1 }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
try {
    $r = Invoke-RestMethod 'https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000' -Headers @{ 'x-goog-api-key' = $chave }
} catch {
    Write-Host 'O Google não aceitou a chave, ou não há internet. Nada foi salvo.' -ForegroundColor Red
    exit 1
}
$nomes = $r.models | Where-Object { $_.supportedGenerationMethods -contains 'generateContent' } | ForEach-Object { $_.name -replace '^models/', '' }
$nomes | Set-Content modelos-disponiveis.txt -Encoding ascii
# Flash mais novo e estavel. Nunca o Lite: no teste do projeto ele apagou um item sem perguntar.
$melhor = $nomes | Where-Object { $_ -match '^gemini-\d+(\.\d+)?-flash$' } |
    Sort-Object { [double]::Parse(($_ -replace '^gemini-|-flash$', ''), [Globalization.CultureInfo]::InvariantCulture) } | Select-Object -Last 1
if (-not $melhor) { Write-Host 'Chave válida, mas sem modelo Flash adequado. Nada foi salvo; avise o Claude.' -ForegroundColor Red; exit 1 }
ConvertTo-SecureString $chave -AsPlainText -Force | ConvertFrom-SecureString | Set-Content chave.dat -Encoding ascii
if (-not (Test-Path modelo.txt)) { $melhor | Set-Content modelo.txt -Encoding ascii }
Write-Host "Pronto. Chave salva com criptografia." -ForegroundColor Green
