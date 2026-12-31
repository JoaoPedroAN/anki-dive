# Monta Instalar-Ankidive.exe e Ankidive.exe em instalador\saida, com o compilador que já vem no Windows.
# Rodar de novo a cada mudança no programa: o instalador leva uma cópia dele dentro.
$ErrorActionPreference = 'Stop'
$projeto = Split-Path $PSScriptRoot
$saida = Join-Path $PSScriptRoot 'saida'
$net = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
New-Item -ItemType Directory -Force $saida | Out-Null

function Invoke-Compilador([string[]]$opcoes) {
    & "$net\csc.exe" /nologo /codepage:65001 /optimize+ /target:winexe /platform:anycpu "/win32icon:$saida\ankidive.ico" @opcoes
    if ($LASTEXITCODE) { throw 'A compilação falhou.' }
}

& "$projeto\.venv\Scripts\python.exe" "$PSScriptRoot\icone.py" $saida
if ($LASTEXITCODE) { throw 'O ícone não foi desenhado.' }
Invoke-Compilador "/out:$saida\Ankidive.exe", '/r:System.Windows.Forms.dll', "$PSScriptRoot\Abridor.cs"

# Só o que está no Git entra: chave, ajustes e registros nunca. Testes, medidas e guias das IAs ficam de fora.
$arquivos = git -C $projeto -c core.quotepath=off ls-files |
    Where-Object { $_ -notmatch '^(teste_|benchmarks/|instalador/|tarefas/|imagens/|README\.md|pranchas\.py|AGENTS\.md|CLAUDE\.md|CONTEXTO-DO-PROJETO\.md|\.git)' }
if (-not ($arquivos -contains 'abrir.pyw')) { throw 'O Git não listou o programa.' }
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$zip = Join-Path $saida 'programa.zip'
if (Test-Path $zip) { Remove-Item $zip }
$z = [IO.Compression.ZipFile]::Open($zip, 'Create')
try {
    foreach ($a in $arquivos) { [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($z, (Join-Path $projeto $a), $a) }
    [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($z, "$saida\Ankidive.exe", 'Ankidive.exe')
} finally { $z.Dispose() }

$referencias = 'System.IO.Compression.dll', 'System.IO.Compression.FileSystem.dll', 'System.Windows.Forms.dll', 'System.Xaml.dll', 'Microsoft.CSharp.dll', 'System.Core.dll',
    "$net\WPF\WindowsBase.dll", "$net\WPF\PresentationCore.dll", "$net\WPF\PresentationFramework.dll" | ForEach-Object { "/r:$_" }
$dentro = "/res:$zip,programa.zip", "/res:$PSScriptRoot\janela.xaml,janela.xaml", "/res:$saida\ankidive.png,ankidive.png"
Invoke-Compilador (@("/out:$saida\Instalar-Ankidive.exe") + $referencias + $dentro + "$PSScriptRoot\Instalador.cs")
Remove-Item $zip
Get-Item "$saida\*.exe" | ForEach-Object { '{0}  {1:n0} KB' -f $_.Name, ($_.Length / 1KB) }
