using System;
using System.IO;
using System.Net.NetworkInformation;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Security.Principal;
using System.Windows.Forms;
using Microsoft.Win32;

#if FIXTURE_V2
[assembly: AssemblyVersion("2.0.0.0")]
#else
[assembly: AssemblyVersion("1.0.0.0")]
#endif

// Fixed synthetic visual fixture; no writes, no credentials, no external commands.
internal static class LifecycleFixture
{
#if FIXTURE_V2
    private const string Version = "2.0.0";
#else
    private const string Version = "1.0.0";
#endif
    private const string FixtureId = "qualification-lifecycle-native-msi";
    private const string RootName = "QualificationLifecycleNativeMsi";
    private const string Document = "Lifecycle qualification synthetic document.";
    private const string Setting = "fixture-theme=indigo";

    private static bool Same(string a, string b)
    {
        return String.Equals(Path.GetFullPath(a).TrimEnd(Path.DirectorySeparatorChar),
                             Path.GetFullPath(b).TrimEnd(Path.DirectorySeparatorChar),
                             StringComparison.OrdinalIgnoreCase);
    }

    private static void Require(bool condition, string reason)
    {
        if (!condition) throw new InvalidOperationException(reason);
    }

    private static void OrdinaryAncestors(string location)
    {
        DirectoryInfo current = new DirectoryInfo(location);
        while (current != null)
        {
            Require(current.Exists && (current.Attributes & FileAttributes.ReparsePoint) == 0,
                    "Missing or reparse-point fixture directory.");
            current = current.Parent;
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct SidAndAttributes
    {
        public IntPtr Sid;
        public UInt32 Attributes;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct TokenGroupsFirst
    {
        public UInt32 Count;
        public SidAndAttributes FirstGroup;
    }

    [DllImport("advapi32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetTokenInformation(IntPtr token, int informationClass,
        IntPtr buffer, int size, out int returnedSize);

    // TOKEN_INFORMATION_CLASS: TokenGroups=2, TokenElevationType=18,
    // TokenElevation=20. Inspect every group, including deny-only admin SID.
    private static Int32 TokenInteger(IntPtr token, int informationClass)
    {
        IntPtr memory = Marshal.AllocHGlobal(sizeof(Int32));
        try
        {
            int actual;
            Require(GetTokenInformation(token, informationClass, memory, sizeof(Int32), out actual)
                    && actual == sizeof(Int32), "Cannot verify exact token state.");
            return Marshal.ReadInt32(memory);
        }
        finally { Marshal.FreeHGlobal(memory); }
    }

    private static bool HasAdministratorGroup(IntPtr token)
    {
        int size;
        bool sized = GetTokenInformation(token, 2, IntPtr.Zero, 0, out size);
        int sizeError = Marshal.GetLastWin32Error();
        Require(!sized && sizeError == 122 && size >= sizeof(UInt32) && size <= 65536,
                "Cannot size token groups (expected ERROR_INSUFFICIENT_BUFFER).");
        IntPtr memory = Marshal.AllocHGlobal(size);
        try
        {
            int actual;
            Require(GetTokenInformation(token, 2, memory, size, out actual)
                    && actual >= sizeof(UInt32) && actual <= size, "Cannot read token groups.");
            int count = Marshal.ReadInt32(memory);
            int offset = Marshal.OffsetOf(typeof(TokenGroupsFirst), "FirstGroup").ToInt32();
            int stride = Marshal.SizeOf(typeof(SidAndAttributes));
            Require(count >= 0 && count <= 4096 && (long)offset + (long)count * stride <= actual,
                    "Invalid token group bounds.");
            for (int i = 0; i < count; i++)
            {
                var group = (SidAndAttributes)Marshal.PtrToStructure(IntPtr.Add(memory, offset + i * stride),
                                                                    typeof(SidAndAttributes));
                // TokenGroups pointers must address a complete SID inside the
                // returned buffer. Never dereference an unbounded SID pointer.
                long bufferStart = memory.ToInt64();
                long bufferEnd = checked(bufferStart + actual);
                long sidAddress = group.Sid.ToInt64();
                Require(group.Sid != IntPtr.Zero && sidAddress >= bufferStart
                        && sidAddress <= bufferEnd - 8 && (sidAddress & 3) == 0,
                        "Token SID header outside returned buffer.");
                byte revision = Marshal.ReadByte(group.Sid, 0);
                int authorities = Marshal.ReadByte(group.Sid, 1);
                int sidBytes = checked(8 + authorities * 4);
                Require(revision == 1 && authorities <= 15 && sidAddress <= bufferEnd - sidBytes,
                        "Token SID has an invalid bounded length.");
                byte[] rawSid = new byte[sidBytes];
                Marshal.Copy(group.Sid, rawSid, 0, sidBytes);
                // Do not discard SE_GROUP_USE_FOR_DENY_ONLY or disabled groups.
                SecurityIdentifier sid = new SecurityIdentifier(rawSid, 0);
                Require(sid.BinaryLength == sidBytes, "Token SID binary length mismatch.");
                if (sid.IsWellKnown(WellKnownSidType.BuiltinAdministratorsSid))
                    return true;
            }
            return false;
        }
        finally { Marshal.FreeHGlobal(memory); }
    }

    private static string Guard()
    {
        Require(Environment.UserInteractive && Environment.Is64BitProcess, "Interactive x64 required.");
        string userSid;
        using (WindowsIdentity identity = WindowsIdentity.GetCurrent())
        {
            Require(identity.User != null && !identity.IsSystem && !identity.IsAnonymous &&
                    !new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator) &&
                    TokenInteger(identity.Token, 18) == 1 && TokenInteger(identity.Token, 20) == 0 &&
                    !HasAdministratorGroup(identity.Token), "Exact standard user token required; filtered administrators refused.");
            userSid = identity.User.Value;
        }
        using (RegistryKey os = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\Windows NT\CurrentVersion", false))
        using (RegistryKey bios = Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Control\SystemInformation", false))
        {
            int build;
            Require(os != null && Int32.TryParse(Convert.ToString(os.GetValue("CurrentBuildNumber")), out build)
                    && build >= 22000, "Windows 11 required.");
            Require(bios != null && String.Equals(Convert.ToString(bios.GetValue("SystemProductName")),
                    "VirtualBox", StringComparison.Ordinal), "Reviewed VirtualBox guest required.");
        }
        foreach (NetworkInterface nic in NetworkInterface.GetAllNetworkInterfaces())
            Require(nic.OperationalStatus != OperationalStatus.Up ||
                    nic.NetworkInterfaceType == NetworkInterfaceType.Loopback, "Offline guest required.");
        return userSid;
    }

    private static string ProfileDigest(string profile)
    {
        string canonical = Path.GetFullPath(profile).TrimEnd(Path.DirectorySeparatorChar).ToLowerInvariant();
        using (SHA256 sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(new UTF8Encoding(false, true).GetBytes(canonical)))
                .Replace("-", "").ToLowerInvariant();
    }

    private static void VerifySentinel(string path, string expected, int maximum = 256)
    {
        FileInfo f = new FileInfo(path);
        Require(f.Exists && (f.Attributes & FileAttributes.ReparsePoint) == 0 && f.Length <= maximum,
                "Missing or unsafe synthetic sentinel.");
        byte[] actual = File.ReadAllBytes(path);
        byte[] wanted = new UTF8Encoding(false, true).GetBytes(expected);
        Require(actual.Length == wanted.Length, "Synthetic sentinel length changed.");
        for (int i = 0; i < wanted.Length; i++)
            Require(actual[i] == wanted[i], "Synthetic sentinel raw bytes changed.");
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    private static extern int RegisterApplicationRestart(string commandLine, int flags);

    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            Require(args.Length == 0, "No arguments permitted.");
            string sid = Guard();
            string profile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            Require(Same(local, Path.Combine(profile, "AppData", "Local")), "Unexpected profile LocalAppData scope.");
            string app = Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory);
            string lab = Path.Combine(local, RootName);
            OrdinaryAncestors(profile);
            OrdinaryAncestors(local);
            OrdinaryAncestors(lab);
            // The independently reviewed guest recorder seeds this fixed marker
            // for the approved ordinary user/profile. It is not a credential
            // or an authorization mechanism; the outer guest guard is essential.
            VerifySentinel(Path.Combine(lab, "Owner.txt"),
                "QualificationLifecycleOwner-v1\nSID=" + sid + "\nPROFILE-SHA256=" + ProfileDigest(profile), 512);
            string oldRoot = Path.Combine(lab, "PortableOld");
            string newRoot = Path.Combine(lab, "PortableNew");
            string installed = Path.Combine(local, "Programs", FixtureId);
            string data, mode;
            if (Same(app, installed))
            {
                data = Path.Combine(lab, "MsiUserState");
                mode = "installed";
            }
            else if (Same(app, Path.Combine(oldRoot, "App")) || Same(app, Path.Combine(newRoot, "App")))
            {
                string portable = Same(app, Path.Combine(oldRoot, "App")) ? oldRoot : newRoot;
                OrdinaryAncestors(portable);
                VerifySentinel(Path.Combine(portable, "PortableMarker.txt"), "qualification-lifecycle-portable");
                data = Path.Combine(portable, "Data");
                mode = Same(portable, oldRoot) ? "portable-old" : "portable-new";
            }
            else
            {
                throw new InvalidOperationException("Unknown dedicated fixture location.");
            }
            OrdinaryAncestors(app);
            OrdinaryAncestors(data);
            VerifySentinel(Path.Combine(data, "document.txt"), Document);
            VerifySentinel(Path.Combine(data, "settings.txt"), Setting);
            // Only installed MSI fixture registers Restart Manager support.
            // No recovery after crash/hang/reboot; install-update restart only.
            // The reviewed native test must keep this instance alive >=65 s.
            if (mode == "installed")
                Require(RegisterApplicationRestart("", 1 | 2 | 8) == 0,
                        "Cannot register supported installer-update restart.");
            Application.EnableVisualStyles();
            using (Form window = new Form())
            {
                window.Text = "Qualification Lifecycle " + Version + " " + mode + " | state verified";
                window.Width = 520;
                window.Height = 180;
                Label label = new Label { Dock = DockStyle.Fill, TextAlign = System.Drawing.ContentAlignment.MiddleCenter,
                    Text = "SYNTHETIC FIXTURE\r\n" + Version + " / " + mode + "\r\nBoth invented state sentinels match." };
                Button close = new Button { Dock = DockStyle.Bottom, Text = "Close fixture" };
                close.Click += delegate { window.Close(); };
                window.Controls.Add(label);
                window.Controls.Add(close);
                Application.Run(window);
            }
            return 0;
        }
        catch (Exception)
        {
            // Fail closed without revealing an unintended path or creating data.
            return 2;
        }
    }
}
