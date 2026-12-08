using System.Runtime.InteropServices;

namespace WinApp;

public static class Program
{
    public static int Main(string[] args)
    {
        if (args.Contains("--version"))
        {
            Console.WriteLine("WinApp 1.0.0 (win-x64)");
            return 0;
        }
        var arch = RuntimeInformation.ProcessArchitecture;
        Console.WriteLine($"Hello Windows 11 x64 (arch={arch})");
        return 0;
    }
}
