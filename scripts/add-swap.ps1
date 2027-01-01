# Adds a 16 GB page file on C: without a reboot. Linking Chromium needs more than the runner's 19 GB commit limit.
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
public static class Swap {
  [StructLayout(LayoutKind.Sequential)] struct UStr { public ushort Length, MaximumLength; public IntPtr Buffer; }
  [StructLayout(LayoutKind.Sequential, Pack = 1)] struct TokPriv { public int Count; public long Luid; public int Attr; }
  [DllImport("ntdll.dll")] static extern int NtCreatePagingFile(ref UStr name, ref long min, ref long max, int priority);
  [DllImport("ntdll.dll")] static extern int RtlNtStatusToDosError(int status);
  [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
  [DllImport("advapi32.dll", SetLastError = true)] static extern bool OpenProcessToken(IntPtr p, int access, out IntPtr token);
  [DllImport("advapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern bool LookupPrivilegeValue(string s, string n, out long luid);
  [DllImport("advapi32.dll", SetLastError = true)] static extern bool AdjustTokenPrivileges(IntPtr t, bool off, ref TokPriv p, int len, IntPtr prev, IntPtr ret);
  public static void Add(string ntPath, long bytes) {
    IntPtr token; long luid;
    if (!OpenProcessToken(GetCurrentProcess(), 0x28, out token)) throw new Win32Exception();
    if (!LookupPrivilegeValue(null, "SeCreatePagefilePrivilege", out luid)) throw new Win32Exception();
    var tp = new TokPriv { Count = 1, Luid = luid, Attr = 2 };
    if (!AdjustTokenPrivileges(token, false, ref tp, 0, IntPtr.Zero, IntPtr.Zero)) throw new Win32Exception();
    if (Marshal.GetLastWin32Error() != 0) throw new Win32Exception();
    var n = new UStr { Length = (ushort)(ntPath.Length * 2), MaximumLength = (ushort)(ntPath.Length * 2 + 2), Buffer = Marshal.StringToHGlobalUni(ntPath) };
    long min = bytes, max = bytes;
    int st = NtCreatePagingFile(ref n, ref min, ref max, 0);
    if (st != 0) throw new Win32Exception(RtlNtStatusToDosError(st));
  }
}
'@
[Swap]::Add('\??\C:\mori-swap.sys', 16GB)
$gb = (Get-CimInstance Win32_OperatingSystem).TotalVirtualMemorySize / 1MB
'commit limit is now {0:n1} GB' -f $gb
if ($gb -lt 30) { throw 'swap file was not added' }
