using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Principal;

// Read-only guard and ordinary-file observations; not a process launcher.
public static class FixtureRecorderNative
{
    [StructLayout(LayoutKind.Sequential)]
    private struct SidAndAttributes { public IntPtr Sid; public UInt32 Attributes; }
    [StructLayout(LayoutKind.Sequential)]
    private struct TokenGroupsFirst { public UInt32 Count; public SidAndAttributes FirstGroup; }
    [DllImport("advapi32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetTokenInformation(IntPtr token, int cls, IntPtr buffer, int size, out int returnedSize);

    private static void Need(bool ok)
    {
        if (!ok) throw new InvalidOperationException("Fixed fixture identity or ordinary file guard failed.");
    }

    private static int TokenInt(IntPtr token, int cls)
    {
        IntPtr p = Marshal.AllocHGlobal(4);
        try
        {
            int got;
            Need(GetTokenInformation(token, cls, p, 4, out got) && got == 4);
            return Marshal.ReadInt32(p);
        }
        finally { Marshal.FreeHGlobal(p); }
    }

    private static bool AnyAdministratorSid(IntPtr token)
    {
        int size;
        bool sized = GetTokenInformation(token, 2, IntPtr.Zero, 0, out size);
        int error = Marshal.GetLastWin32Error();
        Need(!sized && error == 122 && size >= 4 && size <= 65536);
        IntPtr p = Marshal.AllocHGlobal(size);
        try
        {
            int actual;
            Need(GetTokenInformation(token, 2, p, size, out actual) && actual >= 4 && actual <= size);
            int count = Marshal.ReadInt32(p);
            int offset = Marshal.OffsetOf(typeof(TokenGroupsFirst), "FirstGroup").ToInt32();
            int stride = Marshal.SizeOf(typeof(SidAndAttributes));
            Need(count >= 0 && count <= 4096 && (long)offset + (long)count * stride <= actual);
            for (int i = 0; i < count; ++i)
            {
                var group = (SidAndAttributes)Marshal.PtrToStructure(IntPtr.Add(p, offset + i * stride),
                                                                    typeof(SidAndAttributes));
                long begin = p.ToInt64(), end = checked(begin + actual), address = group.Sid.ToInt64();
                Need(group.Sid != IntPtr.Zero && address >= begin && address <= end - 8 && (address & 3) == 0);
                int revision = Marshal.ReadByte(group.Sid, 0), authorities = Marshal.ReadByte(group.Sid, 1);
                int bytes = checked(8 + authorities * 4);
                Need(revision == 1 && authorities <= 15 && address <= end - bytes);
                byte[] raw = new byte[bytes];
                Marshal.Copy(group.Sid, raw, 0, bytes);
                SecurityIdentifier sid = new SecurityIdentifier(raw, 0);
                Need(sid.BinaryLength == bytes);
                // Do not exclude deny-only or disabled group SIDs.
                if (sid.IsWellKnown(WellKnownSidType.BuiltinAdministratorsSid)) return true;
            }
            return false;
        }
        finally { Marshal.FreeHGlobal(p); }
    }

    public static string RequireStandardSid()
    {
        using (WindowsIdentity id = WindowsIdentity.GetCurrent())
        {
            Need(id.User != null && !id.IsSystem && !id.IsAnonymous &&
                 !new WindowsPrincipal(id).IsInRole(WindowsBuiltInRole.Administrator) &&
                 TokenInt(id.Token, 18) == 1 && TokenInt(id.Token, 20) == 0 &&
                 !AnyAdministratorSid(id.Token));
            return id.User.Value;
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct HandleInfo
    {
        public uint Attributes;
        public System.Runtime.InteropServices.ComTypes.FILETIME Creation, Access, Write;
        public uint Volume, SizeHi, SizeLo, Links, IndexHi, IndexLo;
    }
    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetFileInformationByHandle(Microsoft.Win32.SafeHandles.SafeFileHandle handle, out HandleInfo information);

    public sealed class Observation
    {
        public long Size { get; private set; }
        public string Sha256 { get; private set; }
        internal Observation(long size, string hash) { Size = size; Sha256 = hash; }
    }
    private static bool Same(HandleInfo a, HandleInfo b)
    {
        return a.Volume == b.Volume && a.IndexHi == b.IndexHi && a.IndexLo == b.IndexLo &&
            a.SizeHi == b.SizeHi && a.SizeLo == b.SizeLo && a.Links == b.Links &&
            a.Write.dwHighDateTime == b.Write.dwHighDateTime && a.Write.dwLowDateTime == b.Write.dwLowDateTime;
    }
    private static long Size(HandleInfo a) { return checked(((long)a.SizeHi << 32) | a.SizeLo); }

    public static Observation Inspect(string path, long max)
    {
        Need(Path.IsPathRooted(path) && max >= 0 && max <= 64L * 1024 * 1024);
        FileInfo file = new FileInfo(path);
        Need(file.Exists && (file.Attributes & (FileAttributes.ReparsePoint | FileAttributes.Device)) == 0);
        for (DirectoryInfo parent = file.Directory; parent != null; parent = parent.Parent)
            Need(parent.Exists && (parent.Attributes & FileAttributes.ReparsePoint) == 0);
        using (var stream = new FileStream(file.FullName, FileMode.Open, FileAccess.Read, FileShare.Read))
        {
            HandleInfo before, after;
            Need(GetFileInformationByHandle(stream.SafeFileHandle, out before) && before.Links == 1 &&
                 (before.Attributes & ((uint)FileAttributes.ReparsePoint | (uint)FileAttributes.Device |
                                       (uint)FileAttributes.Directory)) == 0 && Size(before) >= 0 && Size(before) <= max);
            using (var hash = SHA256.Create())
            {
                string digest = BitConverter.ToString(hash.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
                Need(stream.Position == Size(before) && GetFileInformationByHandle(stream.SafeFileHandle, out after) &&
                     Same(before, after));
                return new Observation(Size(before), digest);
            }
        }
    }
}
