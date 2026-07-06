# One-time setup: registers a "ClaudeCode.Notify" Windows notification
# identity so notify.ps1 can send toast notifications that both display
# reliably AND persist in Notification Center. Unpackaged scripts sending
# toasts under a made-up identity get silently dropped by Windows; this
# registers a real Start Menu shortcut with an explicit AppUserModelID
# property (the same mechanism a real installed app would use), pointing
# at pythonw.exe (GUI subsystem - never shows a console window).
#
# Run this once after cloning the repo, before using notify.ps1.

$ErrorActionPreference = "Stop"

$Aumid = "ClaudeCode.Notify"
$PythonwPath = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $PythonwPath) {
    Write-Error "pythonw.exe not found on PATH. Install Python and make sure it's on PATH, then re-run this script."
    exit 1
}
$ShortcutPath = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Claude Code.lnk"

Add-Type @"
using System;
using System.Runtime.InteropServices;

namespace ClaudeCodeAumid {

    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    internal class CShellLink { }

    [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder pszFile, int cchMaxPath, IntPtr pfd, uint fFlags);
        void GetIDList(out IntPtr ppidl);
        void SetIDList(IntPtr pidl);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder pszName, int cchMaxName);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string pszName);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder pszDir, int cchMaxPath);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string pszDir);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder pszArgs, int cchMaxPath);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string pszArgs);
        void GetHotkey(out short pwHotkey);
        void SetHotkey(short wHotkey);
        void GetShowCmd(out int piShowCmd);
        void SetShowCmd(int iShowCmd);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder pszIconPath, int cchIconPath, out int piIcon);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string pszIconPath, int iIcon);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string pszPathRel, uint dwReserved);
        void Resolve(IntPtr hwnd, uint fFlags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string pszFile);
    }

    [ComImport, Guid("0000010b-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IPersistFile {
        void GetClassID(out Guid pClassID);
        [PreserveSig] int IsDirty();
        void Load([MarshalAs(UnmanagedType.LPWStr)] string pszFileName, int dwMode);
        void Save([MarshalAs(UnmanagedType.LPWStr)] string pszFileName, [MarshalAs(UnmanagedType.Bool)] bool fRemember);
        void SaveCompleted([MarshalAs(UnmanagedType.LPWStr)] string pszFileName);
        void GetCurFile([MarshalAs(UnmanagedType.LPWStr)] out string ppszFileName);
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct PropertyKey {
        public Guid fmtid;
        public int pid;
        public PropertyKey(Guid fmtid, int pid) { this.fmtid = fmtid; this.pid = pid; }
    }

    [StructLayout(LayoutKind.Explicit)]
    public struct PropVariant {
        [FieldOffset(0)] public ushort vt;
        [FieldOffset(8)] public IntPtr pointerValue;
    }

    [ComImport, Guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IPropertyStore {
        void GetCount(out uint cProps);
        void GetAt(uint iProp, out PropertyKey pkey);
        void GetValue(ref PropertyKey key, out PropVariant pv);
        void SetValue(ref PropertyKey key, ref PropVariant pv);
        void Commit();
    }

    public static class AumidShortcut {
        public static readonly PropertyKey PKEY_AppUserModel_ID =
            new PropertyKey(new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), 5);

        public static void Create(string shortcutPath, string targetPath, string arguments, string aumid) {
            var link = (IShellLinkW)new CShellLink();
            link.SetPath(targetPath);
            link.SetArguments(arguments);
            link.SetWorkingDirectory(System.IO.Path.GetDirectoryName(targetPath));

            var store = (IPropertyStore)link;
            var pv = new PropVariant();
            pv.vt = 31; // VT_LPWSTR
            pv.pointerValue = Marshal.StringToCoTaskMemUni(aumid);
            var key = PKEY_AppUserModel_ID;
            store.SetValue(ref key, ref pv);
            store.Commit();
            Marshal.FreeCoTaskMem(pv.pointerValue);

            var persist = (IPersistFile)link;
            persist.Save(shortcutPath, true);
        }
    }
}
"@

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$noopScript = Join-Path $scriptDir "noop.py"
if (-not (Test-Path $noopScript)) {
    "# Launch target for toast-click activation; intentionally does nothing." | Out-File $noopScript -Encoding utf8
}

[ClaudeCodeAumid.AumidShortcut]::Create($ShortcutPath, $PythonwPath, "`"$noopScript`"", $Aumid)
Write-Host "Shortcut created at: $ShortcutPath"
Write-Host "AUMID: $Aumid"

New-Item -Path "HKCU:\Software\Classes\AppUserModelId\$Aumid" -Force | Out-Null
Set-ItemProperty -Path "HKCU:\Software\Classes\AppUserModelId\$Aumid" -Name "DisplayName" -Value "Claude Code"
Write-Host "Registry DisplayName set. Setup complete - notify.ps1 is ready to use."
