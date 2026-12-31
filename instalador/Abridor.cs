// Ankidive.exe: abre o pop-up (abrir.pyw) sem janela preta. Fica na pasta do programa.
// Sem opção, age de verdade; com --simulado, só mostra o que faria. As outras opções seguem para o programa.
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Ankidive")]
[assembly: AssemblyProduct("Ankidive")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Abridor
{
    [STAThread]
    static int Main(string[] args)
    {
        string aqui = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(aqui, @".venv\Scripts\python.exe"), entrada = Path.Combine(aqui, "abrir.pyw");
        if (!File.Exists(python) || !File.Exists(entrada))
        {
            MessageBox.Show("Falta uma parte do Ankidive nesta pasta:\n" + aqui + "\n\nRode o Instalar-Ankidive.exe de novo.",
                "Ankidive", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
        bool simulado = args.Contains("--simulado");
        var opcoes = args.Where(a => a == "--pausado").ToList();
        if (!simulado) opcoes.Insert(0, "--real");
        // CreateNoWindow dá ao Python um console escondido, que os programas das assinaturas herdam: nenhum pisca na tela.
        var p = new ProcessStartInfo(python, "-X utf8 \"" + entrada + "\" " + string.Join(" ", opcoes));
        p.WorkingDirectory = aqui;
        p.UseShellExecute = false;
        p.CreateNoWindow = true;
        try { Process.Start(p); }
        catch (Exception e)
        {
            MessageBox.Show("O Ankidive não abriu: " + e.Message, "Ankidive", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        return 0;
    }
}
