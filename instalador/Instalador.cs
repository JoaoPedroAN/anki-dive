// Instalar-Ankidive.exe: a janela (janela.xaml) e o trabalho. Um arquivo só, compilado por montar.ps1 com o csc do Windows.
//
// Em pasta nova, instala tudo. Na pasta do projeto (com .git), só põe o Ankidive.exe e cria os atalhos: o resto já está lá.
// A cópia instalada leva uma marca (MARCA), e só pasta com ela pode ser apagada pelo desinstalador.
//
// Opções, usadas nos testes: /silencioso, /pasta X, /teste X (atalhos em X e registro à parte), /foto X (grava as telas em PNG).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using Microsoft.Win32;

[assembly: AssemblyTitle("Instalador do Ankidive")]
[assembly: AssemblyProduct("Ankidive")]
[assembly: AssemblyVersion("1.1.0.0")]

class Falha : Exception { public Falha(string texto) : base(texto) { } }

/// <summary>O trabalho, sem janela nenhuma.</summary>
class Obra
{
    public const string MARCA = "instalado-pelo-ankidive.txt", DESINSTALADOR = "Desinstalar.exe";
    const string INCOMPLETA = @".venv\instalacao-incompleta.txt";  // existe enquanto as peças não estão todas lá
    const string UV = "https://github.com/astral-sh/uv/releases/download/0.13.15/uv-x86_64-pc-windows-msvc.zip";
    const string UV_CERTO = "acd56d3aa1f34368c52f7f5d3230abdf3e17f43247c396c0096821f5219b5c6c";
    const string REGISTRO = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\";

    public string Pasta;
    public bool NaArea = true, NoMenu = true;
    public string Area = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
    public string Menu = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
    public string Chave = "Ankidive";
    public Action<int> AoComecar = i => { };
    public Action<string> AoDizer = s => { };
    volatile bool parada;
    Process filho;
    readonly object vez = new object();

    static string Var(string nome) { return Environment.GetEnvironmentVariable(nome) ?? ""; }
    static bool Existe(params string[] partes) { return File.Exists(Path.Combine(partes)); }

    public static string PastaPadrao()
    {
        string aqui = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        for (string p = aqui; p != null; p = Path.GetDirectoryName(p))  // aberto de dentro do projeto: vale o projeto
            if (EhProjeto(p)) return p;
        using (var k = Registry.CurrentUser.OpenSubKey(REGISTRO + "Ankidive"))  // já instalado em outro lugar: atualiza lá
        {
            string la = k == null ? null : k.GetValue("InstallLocation") as string;
            if (la != null && EhPrograma(la)) return la;
        }
        return Path.Combine(Var("LOCALAPPDATA"), @"Programs\Ankidive");
    }

    public static bool EhPrograma(string p) { return Existe(p, "abrir.pyw") && Existe(p, "porta.py"); }
    public static bool EhProjeto(string p) { return EhPrograma(p) && (Directory.Exists(Path.Combine(p, ".git")) || Existe(p, ".git")); }
    static bool Livre(string p) { return !Directory.Exists(p) || !Directory.EnumerateFileSystemEntries(p).Any() || EhPrograma(p) || Existe(p, MARCA); }

    /// <summary>Pasta com outras coisas dentro nunca recebe os arquivos soltos: eles vão para uma subpasta.</summary>
    public static string Ajeita(string p)
    {
        p = Path.GetFullPath(p);
        if (p.Length > 3) p = p.TrimEnd('\\');
        if (File.Exists(p)) throw new Falha("Isto é um arquivo, e não uma pasta: " + p);
        if (p.Length > 110) throw new Falha("O caminho dessa pasta é longo demais para o Windows. Escolha uma mais perto da raiz do disco.");
        if (Encoding.Default.GetString(Encoding.Default.GetBytes(p)) != p) throw new Falha("O atalho do Windows não aceita letras desse caminho. Escolha outra pasta.\n\n" + p);
        if (p.Length > 3 && Livre(p)) return p;
        p = Path.Combine(p, "Ankidive");
        if (!Livre(p)) throw new Falha("A pasta " + p + " já existe e tem outras coisas. Escolha outra.");
        return p;
    }

    public bool SoAtalhos { get { return EhProjeto(Pasta) && Existe(Pasta, @".venv\Scripts\python.exe") && !Existe(Pasta, INCOMPLETA); } }

    public string[] Etapas
    {
        get
        {
            return SoAtalhos ? new[] { "Colocar o Ankidive.exe", "Criar os atalhos" }
                : new[] { "Copiar o programa", "Preparar o Python", "Instalar as peças", "Preparar o reconhecimento de voz", "Criar os atalhos" };
        }
    }

    public static string Trava = "FreefallVozPopup";  // a de abrir.pyw. Nos testes é outra: o pop-up de verdade pode estar aberto

    public static bool Aberto()
    {
        Mutex m;
        if (!Mutex.TryOpenExisting(Trava, out m)) return false;
        m.Dispose();
        return true;
    }

    public void Instala()
    {
        parada = false;
        Pasta = Ajeita(Pasta);
        bool projeto = EhProjeto(Pasta), so = SoAtalhos, minha = !EhPrograma(Pasta) || Existe(Pasta, MARCA);
        if (!so && Aberto()) throw new Falha("O Ankidive está aberto. Feche o pop-up (✕) e tente de novo.");
        int n = 0;
        AoComecar(n++);
        Directory.CreateDirectory(Pasta);
        // A marca vai antes de tudo: uma instalação interrompida também pode ser retomada ou removida.
        if (minha && !projeto) File.WriteAllLines(Path.Combine(Pasta, MARCA), new[] { "O desinstalador só apaga pasta que tem este arquivo, e só o que está nesta lista.", Area, Menu, Chave }.Concat(DoPacote()), Encoding.UTF8);
        Extrai(projeto);
        string exe = Path.Combine(Pasta, "Ankidive.exe");
        if (Existe(Pasta, MARCA)) Registra(exe);  // já aqui: mesmo interrompida, a instalação pode ser removida pelo Windows
        if (!so)
        {
            AoComecar(n++);
            string uv = AchaUv();
            string python = Path.Combine(Pasta, @".venv\Scripts\python.exe");
            bool refaz = !File.Exists(python) || Existe(Pasta, INCOMPLETA);
            Directory.CreateDirectory(Path.Combine(Pasta, ".venv"));
            File.WriteAllText(Path.Combine(Pasta, INCOMPLETA), "");
            if (refaz) Roda(uv, "venv --python 3.13 --allow-existing .venv", "O Python não foi preparado");
            AoComecar(n++);
            string lista = Path.Combine(Path.GetTempPath(), "ankidive-" + Guid.NewGuid().ToString("N") + ".txt");
            try
            {
                // O mesmo código do Freefall, em zip: assim o computador não precisa ter o Git.
                File.WriteAllText(lista, File.ReadAllText(Path.Combine(Pasta, "dependencias.txt")).Replace(
                    "git+https://github.com/walidboulanouar/freefall@v0.3.2", "https://github.com/walidboulanouar/freefall/archive/refs/tags/v0.3.2.zip"));
                Roda(uv, "pip install --python \"" + python + "\" -r \"" + lista + "\"", "As peças não foram instaladas");
            }
            finally { File.Delete(lista); }
            Roda(python, "-c \"import freefall, onnxruntime, numpy, PIL, sounddevice, win32gui, mcp\"", "Uma peça foi instalada, mas não abre");
            AoComecar(n++);
            if (!TemVoz()) Roda(python, "-m freefall speech-model install parakeet:v3", "O reconhecimento de voz não foi baixado");
            File.Delete(Path.Combine(Pasta, INCOMPLETA));
        }
        AoComecar(n++);
        if (NaArea) Atalho(Area, "Ankidive", exe, "", "Abre o Ankidive");
        if (NoMenu)
        {
            Atalho(Menu, "Ankidive", exe, "", "Abre o Ankidive");
            Atalho(Menu, "Ankidive (simulado)", exe, "--simulado", "Só mostra o que faria");
        }
        AoComecar(n);
    }

    void Extrai(bool projeto)
    {
        using (var z = new ZipArchive(Recurso("programa.zip"), ZipArchiveMode.Read))
            foreach (var e in z.Entries)
            {
                if (projeto && e.FullName != "Ankidive.exe") continue;
                Olha();
                string destino = Path.Combine(Pasta, e.FullName.Replace('/', '\\'));
                Directory.CreateDirectory(Path.GetDirectoryName(destino));
                string minhas = e.FullName == "termos.txt" && File.Exists(destino) ? Le(destino) : null;
                if (File.Exists(destino)) File.SetAttributes(destino, FileAttributes.Normal);
                e.ExtractToFile(destino, true);
                if (minhas != null) Junta(destino, minhas);
            }
    }

    /// <summary>Em UTF-8 ou, se foi salvo por um editor antigo, na codificação do Windows.</summary>
    static string Le(string arquivo)
    {
        try { return File.ReadAllText(arquivo, new UTF8Encoding(false, true)); }
        catch (DecoderFallbackException) { return File.ReadAllText(arquivo, Encoding.Default); }
    }

    static IEnumerable<string> Palavras(string texto)
    {
        return texto.Split('\n').Where(l => !l.StartsWith("#")).SelectMany(l => l.Split((char[])null, StringSplitOptions.RemoveEmptyEntries));
    }

    /// <summary>As palavras que a pessoa ensinou ao corretor passam para a lista nova.</summary>
    static void Junta(string lista, string antiga)
    {
        string nova = File.ReadAllText(lista);
        var so = Palavras(antiga).Distinct().Except(Palavras(nova)).ToArray();
        if (so.Length > 0) File.WriteAllText(lista, nova.TrimEnd() + "\n\n# Suas palavras\n" + string.Join(" ", so) + "\n", new UTF8Encoding(false));
    }

    static string[] DoPacote()
    {
        using (var z = new ZipArchive(Recurso("programa.zip"), ZipArchiveMode.Read))
            return z.Entries.Select(e => e.FullName.Replace('/', '\\')).ToArray();
    }

    string AchaUv()
    {
        foreach (string p in Var("PATH").Split(';'))
            try { if (p != "" && Existe(p.Trim('"'), "uv.exe")) return Path.Combine(p.Trim('"'), "uv.exe"); }
            catch (ArgumentException) { }
        string casa = Path.Combine(Pasta, ".uv"), exe = Path.Combine(casa, "uv.exe");
        if (File.Exists(exe)) return exe;
        AoDizer("Baixando o instalador do Python (16 MB)");
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
        byte[] dados;
        try { using (var w = new WebClient()) dados = w.DownloadData(UV); }
        catch (WebException e) { throw new Falha("Não consegui baixar o instalador do Python. Confira a internet.\n\n" + e.Message); }
        using (var s = SHA256.Create())
            if (BitConverter.ToString(s.ComputeHash(dados)).Replace("-", "").ToLowerInvariant() != UV_CERTO)
                throw new Falha("O instalador do Python veio diferente do esperado. Nada foi executado.");
        Olha();
        Directory.CreateDirectory(casa);
        using (var z = new ZipArchive(new MemoryStream(dados)))
            z.Entries.First(e => e.Name == "uv.exe").ExtractToFile(exe + ".novo", true);
        File.Move(exe + ".novo", exe);
        return exe;
    }

    static bool TemVoz()
    {
        string modelos = Path.Combine(Var("USERPROFILE"), @".freefall\models"), cohere = "cohere-transcribe-2.0-nano-Q4_K_M.gguf";
        return Existe(Var("LOCALAPPDATA"), @"BUADive-Computer\voice-0.6", cohere) || Existe(modelos, "cohere-transcribe-2-nano", cohere)
            || Existe(modelos, @"parakeet-tdt-0.6b-v3-int8\encoder-model.int8.onnx");
    }

    void Roda(string programa, string opcoes, string seFalhar)
    {
        var i = new ProcessStartInfo(programa, opcoes);
        i.WorkingDirectory = Pasta;
        i.UseShellExecute = false;
        i.CreateNoWindow = i.RedirectStandardError = i.RedirectStandardOutput = true;
        i.StandardErrorEncoding = i.StandardOutputEncoding = Encoding.UTF8;
        i.EnvironmentVariables["PYTHONUTF8"] = "1";
        i.EnvironmentVariables["NO_COLOR"] = "1";
        i.EnvironmentVariables.Remove("VIRTUAL_ENV");
        var ultimas = new Queue<string>();
        DataReceivedEventHandler le = (o, e) =>
        {
            if (string.IsNullOrWhiteSpace(e.Data)) return;
            lock (ultimas) { ultimas.Enqueue(e.Data.Trim()); if (ultimas.Count > 8) ultimas.Dequeue(); }
            AoDizer(e.Data.Trim());
        };
        using (var p = new Process())
        {
            p.StartInfo = i;
            p.OutputDataReceived += le;
            p.ErrorDataReceived += le;
            lock (vez)
            {
                Olha();
                try { p.Start(); }
                catch (System.ComponentModel.Win32Exception e) { throw new Falha(seFalhar + ".\n\n" + e.Message); }
                filho = p;
            }
            p.BeginOutputReadLine();
            p.BeginErrorReadLine();
            p.WaitForExit();
            lock (vez) filho = null;
            Olha();
            if (p.ExitCode != 0) throw new Falha(seFalhar + ".\n\n" + string.Join("\n", ultimas));
        }
    }

    void Olha() { if (parada) throw new Falha("Instalação interrompida."); }

    public void Para()
    {
        lock (vez)
        {
            parada = true;
            if (filho == null || filho.HasExited) return;
            var i = new ProcessStartInfo("taskkill.exe", "/T /F /PID " + filho.Id);  // com os filhos dele
            i.UseShellExecute = false;
            i.CreateNoWindow = true;
            Process.Start(i).WaitForExit();
        }
    }

    static dynamic Shell() { return Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell")); }

    static string Destino(string atalho) { return (string)Shell().CreateShortcut(atalho).TargetPath; }

    static void Atalho(string lugar, string nome, string exe, string opcoes, string dica)
    {
        Directory.CreateDirectory(lugar);
        string onde = Path.Combine(lugar, nome + ".lnk");
        // Um atalho com este nome que abre outra coisa é da pessoa: fica, e o nosso ganha outro nome.
        for (int i = 2; File.Exists(onde) && !Path.GetFileName(Destino(onde)).Equals("Ankidive.exe", StringComparison.OrdinalIgnoreCase); i++)
            onde = Path.Combine(lugar, nome + " " + i + ".lnk");
        dynamic a = Shell().CreateShortcut(onde);
        a.TargetPath = exe;
        a.Arguments = opcoes;
        a.WorkingDirectory = Path.GetDirectoryName(exe);
        a.Description = dica;
        a.IconLocation = exe + ",0";
        a.Save();
    }

    void Registra(string exe)
    {
        string remove = Path.Combine(Pasta, DESINSTALADOR);
        string eu = Assembly.GetExecutingAssembly().Location;
        if (!string.Equals(eu, remove, StringComparison.OrdinalIgnoreCase)) 
        {
            if (File.Exists(remove)) File.SetAttributes(remove, FileAttributes.Normal);
            File.Copy(eu, remove, true);
            File.SetAttributes(remove, FileAttributes.Normal);
        }
        using (var k = Registry.CurrentUser.CreateSubKey(REGISTRO + Chave))
        {
            k.SetValue("DisplayName", "Ankidive");
            k.SetValue("DisplayIcon", exe);
            k.SetValue("DisplayVersion", "1.1");
            k.SetValue("InstallLocation", Pasta);
            k.SetValue("UninstallString", "\"" + remove + "\"");
            k.SetValue("NoModify", 1);
            k.SetValue("NoRepair", 1);
        }
    }

    public static bool PodeRemover(string p) { 
        // Sem abrir.pyw também vale, se a marca diz que era daqui: é o resto de uma remoção que parou no fim.
        return Existe(p, MARCA) && !EhProjeto(p) && (EhPrograma(p) || File.ReadAllLines(Path.Combine(p, MARCA)).Skip(4).Contains("abrir.pyw")); }

    public static void Remove(string pasta)
    {
        if (!PodeRemover(pasta)) throw new Falha("Esta pasta não foi criada pelo instalador. Nada foi apagado.\n\n" + pasta);
        if (Aberto()) throw new Falha("O Ankidive está aberto. Feche o pop-up (✕) e tente de novo.");
        string[] marca = File.ReadAllLines(Path.Combine(pasta, MARCA));
        string exe = Path.Combine(pasta, "Ankidive.exe");
        if (marca.Length < 4) throw new Falha("A lista do que foi instalado está incompleta. Nada foi apagado.\n\n" + pasta);
        // Primeiro o que pode estar em uso. Se falhar, o desinstalador, o registro e a marca ainda estão lá para tentar de novo.
        // Só sai o que o instalador pôs e o que o programa cria: um arquivo da pessoa fica, e a pasta também.
        foreach (string d in new[] { ".venv", ".uv", "__pycache__", "runs", "registros" })
            if (Directory.Exists(Path.Combine(pasta, d))) Apaga(() => ApagaPasta(Path.Combine(pasta, d)));
        var ultimos = new[] { "abrir.pyw", "porta.py", DESINSTALADOR, MARCA };
        foreach (string f in marca.Skip(4).Concat(DO_PROGRAMA).Except(ultimos)) Apaga(() => ApagaArquivo(pasta, f));
        foreach (string lugar in new[] { marca[1], marca[2] })
            if (Directory.Exists(lugar))
                foreach (string l in Directory.GetFiles(lugar, "Ankidive*.lnk"))
                    if (string.Equals(Destino(l), exe, StringComparison.OrdinalIgnoreCase)) File.Delete(l);
        foreach (string f in ultimos) if (f != MARCA) Apaga(() => ApagaArquivo(pasta, f));
        bool registrada;
        using (var k = Registry.CurrentUser.OpenSubKey(REGISTRO + marca[3]))
            registrada = marca[3] != "" && k != null && string.Equals(k.GetValue("InstallLocation") as string, pasta, StringComparison.OrdinalIgnoreCase);
        if (registrada) Registry.CurrentUser.DeleteSubKeyTree(REGISTRO + marca[3], false);
        Apaga(() => ApagaArquivo(pasta, MARCA));
        if (!Directory.EnumerateFileSystemEntries(pasta).Any()) Apaga(() => Directory.Delete(pasta));
    }

    static readonly string[] DO_PROGRAMA = { "ajustes.json", "motor.txt", "tecla.txt", "chave.dat", "ultimo.log", "tempos.csv", "medir.txt", "modelos.json", "modelo.txt", "modelos-disponiveis.txt" };

    static void ApagaArquivo(string pasta, string nome)
    {
        string f = Path.GetFullPath(Path.Combine(pasta, nome));
        if (!f.StartsWith(pasta.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase) || !File.Exists(f)) return;
        File.SetAttributes(f, FileAttributes.Normal);
        File.Delete(f);
    }

    static void ApagaPasta(string p)
    {
        var d = new DirectoryInfo(p);
        if ((d.Attributes & FileAttributes.ReparsePoint) != 0) { d.Delete(); return; }  // um elo para outra pasta: sai só o elo
        foreach (var f in d.GetFiles()) { f.Attributes = FileAttributes.Normal; f.Delete(); }
        foreach (var s in d.GetDirectories()) ApagaPasta(s.FullName);
        d.Delete();
    }

    static void Apaga(Action faz)
    {
        for (int i = 0; ; i++)
            try { faz(); return; }
            catch (Exception e)
            {
                if (!(e is IOException || e is UnauthorizedAccessException)) throw;
                if (i == 9) throw new Falha("Não consegui apagar tudo. Feche o que estiver usando a pasta e tente de novo.\n\n" + e.Message);
                Thread.Sleep(300);
            }
    }

    public static Stream Recurso(string nome) { return Assembly.GetExecutingAssembly().GetManifestResourceStream(nome); }
}

class Janela
{
    readonly Window w;
    readonly Obra obra;
    readonly string remover;
    readonly List<TextBlock> sinais = new List<TextBlock>();
    bool trabalhando;
    Action primeiro, segundo;

    T Acha<T>(string nome) where T : class { return (T)w.FindName(nome); }
    static Brush Cor(string c) { return (Brush)new BrushConverter().ConvertFromString(c); }

    public Janela(Obra o, string aRemover)
    {
        obra = o;
        remover = aRemover;
        w = (Window)XamlReader.Load(Obra.Recurso("janela.xaml"));
        var logo = new BitmapImage();
        logo.BeginInit();
        logo.StreamSource = Obra.Recurso("ankidive.png");
        logo.CacheOption = BitmapCacheOption.OnLoad;
        logo.EndInit();
        Acha<Image>("Logo").Source = w.Icon = logo;
        w.MouseLeftButtonDown += (s, e) => { if (e.ButtonState == System.Windows.Input.MouseButtonState.Pressed) w.DragMove(); };
        Acha<Button>("Fechar").Click += (s, e) => w.Close();
        Acha<Button>("Minimizar").Click += (s, e) => w.WindowState = WindowState.Minimized;
        Acha<Button>("Mudar").Click += (s, e) => Muda();
        Acha<Button>("Primeiro").Click += (s, e) => primeiro();
        Acha<Button>("Segundo").Click += (s, e) => segundo();
        w.Closing += (s, e) =>
        {
            if (!trabalhando) return;
            e.Cancel = true;
            if (remover != null) return;  // apagar leva segundos: melhor terminar
            if (MessageBox.Show(w, "Parar a instalação? Dá para continuar depois, abrindo o instalador de novo.", "Ankidive", MessageBoxButton.YesNo, MessageBoxImage.Question) == MessageBoxResult.Yes && trabalhando)
                Task.Run(() => obra.Para());
        };
        if (remover == null) TelaInicio(); else TelaRemover();
    }

    void Botoes(string um, Action faz, string dois = null, Action outro = null)
    {
        var a = Acha<Button>("Primeiro");
        var b = Acha<Button>("Segundo");
        a.Content = um;
        primeiro = faz;
        segundo = outro;
        b.Content = dois;
        a.Visibility = um == null ? Visibility.Collapsed : Visibility.Visible;
        b.Visibility = dois == null ? Visibility.Collapsed : Visibility.Visible;
    }

    void Mostra(string qual, string titulo, string texto)
    {
        foreach (string n in new[] { "Inicio", "Andamento", "Aviso" })
            Acha<FrameworkElement>(n).Visibility = n == qual ? Visibility.Visible : Visibility.Collapsed;
        Acha<TextBlock>("Titulo").Text = titulo;
        Acha<TextBlock>("Texto").Text = texto;
    }

    void TelaInicio()
    {
        bool so = obra.SoAtalhos, atualiza = !so && File.Exists(Path.Combine(obra.Pasta, Obra.MARCA));
        Mostra("Inicio", so ? "O Ankidive já está aqui" : atualiza ? "Atualizar o Ankidive" : "Instalar o Ankidive",
            so ? "Falta só o ícone para abrir. O programa e as suas configurações ficam como estão."
            : atualiza ? "As suas configurações continuam as mesmas."
            : "Baixa o Python e, se faltar, o reconhecimento de voz: até 1 GB. Não precisa ser administrador.");
        Acha<TextBlock>("Pasta").Text = obra.Pasta;
        Acha<TextBlock>("Pasta").ToolTip = obra.Pasta;
        Botoes(so ? "Criar atalhos" : atualiza ? "Atualizar" : "Instalar", Comeca);
    }

    void Muda()
    {
        using (var d = new System.Windows.Forms.FolderBrowserDialog())
        {
            d.Description = "Onde instalar o Ankidive?";
            if (d.ShowDialog() != System.Windows.Forms.DialogResult.OK) return;
            try { obra.Pasta = Obra.Ajeita(d.SelectedPath); TelaInicio(); }
            catch (Exception e) { MessageBox.Show(w, e.Message, "Ankidive", MessageBoxButton.OK, MessageBoxImage.Information); }
        }
    }

    void MontaEtapas(string[] nomes)
    {
        var lista = Acha<StackPanel>("Etapas");
        lista.Children.Clear();
        sinais.Clear();
        foreach (string nome in nomes)
        {
            var linha = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 13) };
            var sinal = new TextBlock { FontFamily = new FontFamily("Segoe Fluent Icons, Segoe MDL2 Assets"), FontSize = 17, Width = 30, VerticalAlignment = VerticalAlignment.Center };
            sinais.Add(sinal);
            linha.Children.Add(sinal);
            linha.Children.Add(new TextBlock { Text = nome, FontSize = 15, VerticalAlignment = VerticalAlignment.Center });
            lista.Children.Add(linha);
        }
    }

    void Etapa(int i)
    {
        for (int n = 0; n < sinais.Count; n++)
        {
            sinais[n].Text = n < i ? "\uE73E" : n == i ? "\uE768" : "\uEA3A";
            sinais[n].Foreground = Cor(n < i ? "#53DEA6" : n == i ? "#6EA8FF" : "#5B6576");
            ((TextBlock)((StackPanel)sinais[n].Parent).Children[1]).Foreground = Cor(n > i ? "#A9B2C2" : "#F0F4FA");
        }
        Acha<TextBlock>("Detalhe").Text = "";
        var barra = Acha<Border>("Barra");
        double largura = ((FrameworkElement)barra.Parent).ActualWidth * Math.Min(1, (i + 0.35) / sinais.Count);
        barra.BeginAnimation(FrameworkElement.WidthProperty, new DoubleAnimation(largura, TimeSpan.FromMilliseconds(400)));
    }

    void TelaAndamento()
    {
        MontaEtapas(obra.Etapas);
        Mostra("Andamento", obra.SoAtalhos ? "Quase lá" : "Instalando", obra.SoAtalhos ? "" : "Pode usar o computador enquanto isso.");
        Botoes(null, null);
        w.UpdateLayout();
        Etapa(0);
    }

    async void Comeca()
    {
        obra.NaArea = Acha<CheckBox>("NaArea").IsChecked == true;
        obra.NoMenu = Acha<CheckBox>("NoMenu").IsChecked == true;
        TelaAndamento();
        obra.AoComecar = i => w.Dispatcher.Invoke(() => Etapa(i));
        obra.AoDizer = s => w.Dispatcher.BeginInvoke(new Action(() => Acha<TextBlock>("Detalhe").Text = s));
        string erro = await Faz(() => obra.Instala());
        if (erro == "Instalação interrompida.") w.Close();
        else if (erro != null) TelaErro("Não deu para terminar", erro, () => TelaInicio());
        else TelaPronto();
    }

    async Task<string> Faz(Action trabalho)
    {
        trabalhando = true;
        try { await Task.Run(trabalho); return null; }
        catch (Exception e) { return e is Falha ? e.Message : "Erro inesperado: " + e.Message; }
        finally { trabalhando = false; }
    }

    void TelaErro(string titulo, string erro, Action deNovo)
    {
        Mostra("Aviso", titulo, "O motivo está abaixo. Dá para copiar.");
        Acha<TextBox>("Erro").Text = erro;
        Botoes("Tentar de novo", deNovo, "Fechar", () => w.Close());
    }

    void TelaPronto()
    {
        Mostra("", "Pronto!", (obra.NaArea ? "O ícone do Ankidive está na Área de Trabalho." : obra.NoMenu ? "O Ankidive está no Menu Iniciar." : "Para abrir, use o Ankidive.exe em " + obra.Pasta)
            + "\n\nPedidos simples funcionam sem IA. Para os outros, é preciso ter o Codex, o Claude Code ou o Antigravity instalado e com o login feito.");
        Botoes("Abrir o Ankidive", () =>
        {
            try { Process.Start(Path.Combine(obra.Pasta, "Ankidive.exe")); w.Close(); }
            catch (Exception e) { TelaErro("O Ankidive não abriu", e.Message, TelaPronto); }
        }, "Fechar", () => w.Close());
    }

    void TelaRemover()
    {
        Mostra("", "Remover o Ankidive?", "Apaga o programa, as configurações, a chave salva e os registros que estão em:\n" + remover + "\nOutros arquivos que você tenha posto nessa pasta ficam."
            + "\n\nO modelo de voz fica em " + Path.Combine(Environment.GetEnvironmentVariable("USERPROFILE") ?? "", ".freefall") + ".");
        Botoes("Remover", async () =>
        {
            Mostra("", "Removendo", "Leva alguns segundos.");
            Botoes(null, null);
            string erro = await Faz(() => Obra.Remove(remover));
            if (erro != null) { TelaErro("Não deu para remover", erro, TelaRemover); return; }
            Mostra("", "Removido", "O Ankidive saiu deste computador.");
            Botoes("Fechar", () => w.Close());
        }, "Cancelar", () => w.Close());
        w.Title = "Remover o Ankidive";
    }

    public void Abre() { new Application().Run(w); }

    /// <summary>Grava cada tela em PNG, sem mostrar nada.</summary>
    public void Fotografa(string pasta)
    {
        var tela = (FrameworkElement)w.Content;
        Action<string> foto = nome =>
        {
            tela.Measure(new Size(w.Width, w.Height));
            tela.Arrange(new Rect(0, 0, w.Width, w.Height));
            tela.UpdateLayout();
            w.Dispatcher.Invoke(() => { }, System.Windows.Threading.DispatcherPriority.ApplicationIdle);
            var r = new RenderTargetBitmap((int)w.Width * 2, (int)w.Height * 2, 192, 192, PixelFormats.Pbgra32);
            r.Render(tela);
            var png = new PngBitmapEncoder();
            png.Frames.Add(BitmapFrame.Create(r));
            using (var f = File.Create(Path.Combine(pasta, nome + ".png"))) png.Save(f);
        };
        foto("1-inicio");
        MontaEtapas(new[] { "Copiar o programa", "Preparar o Python", "Instalar as peças", "Preparar o reconhecimento de voz", "Criar os atalhos" });
        Mostra("Andamento", "Instalando", "Pode usar o computador enquanto isso.");
        Botoes(null, null);
        foto("2-andamento");
        Etapa(2);
        Acha<Border>("Barra").BeginAnimation(FrameworkElement.WidthProperty, null);
        Acha<Border>("Barra").Width = 200;
        Acha<TextBlock>("Detalhe").Text = "Downloading onnxruntime (11.8MiB)";
        foto("2-andamento");
        TelaPronto();
        foto("3-pronto");
        TelaErro("Não deu para terminar", "As peças não foram instaladas.\n\nerror: Failed to fetch https://pypi.org/simple/numpy/\nCaused by: dns error", null);
        foto("4-erro");
        obra.Pasta = @"C:\Users\Maria\AppData\Local\Programs\Ankidive";
        TelaInicio();
        foto("0-computador-novo");
    }
}

static class Entrada
{
    [STAThread]
    static int Main(string[] args)
    {
        Func<string, string> valor = nome => { int i = Array.IndexOf(args, nome); return i >= 0 && i + 1 < args.Length ? args[i + 1] : null; };
        bool silencioso = args.Contains("/silencioso");
        string eu = Assembly.GetExecutingAssembly().Location, remover = valor("/remover");
        try
        {
            if (remover == null)
                foreach (string velho in Directory.GetFiles(Path.GetTempPath(), "Ankidive-remover-*.exe"))
                    try { File.Delete(velho); } catch (Exception) { }  // ainda em uso: fica para a próxima
            if (remover == null && Path.GetFileName(eu).Equals(Obra.DESINSTALADOR, StringComparison.OrdinalIgnoreCase))
            {
                // Um programa não apaga a si mesmo: quem remove é uma cópia, na pasta temporária.
                string copia = Path.Combine(Path.GetTempPath(), "Ankidive-remover-" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".exe");
                File.Copy(eu, copia, true);
                var i = new ProcessStartInfo(copia, "/remover \"" + Path.GetDirectoryName(eu) + "\"" + (silencioso ? " /silencioso" : "") + (valor("/teste") != null ? " /teste \"" + valor("/teste") + "\"" : ""));
                i.UseShellExecute = false;
                i.WorkingDirectory = Path.GetTempPath();
                Process.Start(i);
                return 0;
            }
            var obra = new Obra();
            obra.Pasta = valor("/pasta") ?? Obra.PastaPadrao();
            string teste = valor("/teste");
            if (teste != null)
            {
                obra.Area = Path.Combine(Path.GetFullPath(teste), "area");
                obra.Menu = Path.Combine(Path.GetFullPath(teste), "menu");
                obra.Chave = "AnkidiveTeste-" + Path.GetFileName(Path.GetDirectoryName(Path.GetFullPath(teste)));
                Obra.Trava += Path.GetFileName(Path.GetDirectoryName(Path.GetFullPath(teste)));  // uma por teste: podem rodar juntos
            }
            if (silencioso)
            {
                if (remover != null) Obra.Remove(remover); else obra.Instala();
                return 0;
            }
            var janela = new Janela(obra, remover);
            if (valor("/foto") != null) janela.Fotografa(valor("/foto")); else janela.Abre();
            return 0;
        }
        catch (Exception e)
        {
            if (silencioso || args.Contains("/foto"))
            {
                byte[] motivo = Encoding.UTF8.GetBytes((e is Falha ? e.Message : e.ToString()) + "\n");
                using (var saida = Console.OpenStandardError()) saida.Write(motivo, 0, motivo.Length);
            }
            else MessageBox.Show(e.Message, "Ankidive", MessageBoxButton.OK, MessageBoxImage.Error);
            return 1;
        }
    }
}
