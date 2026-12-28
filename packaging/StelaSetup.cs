// Self-contained dark Windows 11 Installer & Uninstaller for STELA.
// Compiled via built-in .NET Framework 4.x csc.exe (C# 5 syntax); requires no admin rights.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("STELA Setup")]
[assembly: AssemblyProduct("STELA")]
[assembly: AssemblyVersion("0.2.0.0")]
[assembly: AssemblyFileVersion("0.2.0.0")]

namespace Stela.Setup
{
    internal static class Installer
    {
        private const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\STELA";
        private const string ManifestName = "installed.txt";

        public static string Version
        {
            get { return Assembly.GetExecutingAssembly().GetName().Version.ToString(3); }
        }

        public static string DataHome
        {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "STELA"); }
        }

        private static string StartMenuShortcut
        {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "STELA.lnk"); }
        }

        private static string DesktopShortcut
        {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "STELA.lnk"); }
        }

        private static string StartupShortcut
        {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup), "STELA.lnk"); }
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct OSVERSIONINFOEX
        {
            public int Size, Major, Minor, Build, Platform;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
            public string Pack;
        }

        [DllImport("ntdll.dll")]
        private static extern int RtlGetVersion(ref OSVERSIONINFOEX v);

        private static int WindowsBuild()
        {
            var v = new OSVERSIONINFOEX();
            v.Size = Marshal.SizeOf(v);
            return RtlGetVersion(ref v) == 0 ? v.Build : 0;
        }

        private static Stream PayloadStream()
        {
            return Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip");
        }

        [STAThread]
        private static int Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool silent = args.Contains("/S");
            bool noShortcuts = args.Contains("/N");
            string customDir = args.Where(x => x.StartsWith("/D=")).Select(x => x.Substring(3)).FirstOrDefault();

            bool isUninstall;
            using (var s = PayloadStream()) isUninstall = (s == null);

            try
            {
                if (isUninstall)
                {
                    string targetDir = args.Where(x => x.StartsWith("/FROM=")).Select(x => x.Substring(6)).FirstOrDefault();
                    if (targetDir == null)
                    {
                        targetDir = Path.GetDirectoryName(Application.ExecutablePath);
                        if (!File.Exists(Path.Combine(targetDir, ManifestName)))
                            throw new InvalidOperationException("This is not an installed STELA directory.");

                        string tempCopy = Path.Combine(Path.GetTempPath(), "STELA-Uninstall-" + Guid.NewGuid().ToString("n").Substring(0, 8) + ".exe");
                        File.Copy(Application.ExecutablePath, tempCopy, true);
                        Process.Start(new ProcessStartInfo(tempCopy, "\"/FROM=" + targetDir + "\" " + string.Join(" ", args))
                        {
                            UseShellExecute = false,
                            WorkingDirectory = Path.GetTempPath()
                        });
                        return 0;
                    }
                    if (silent)
                    {
                        Remove(targetDir, args.Contains("/ALL"), noShortcuts);
                        return 0;
                    }
                    Application.Run(new SetupWindow(true, targetDir));
                    return 0;
                }

                if (!Environment.Is64BitOperatingSystem || WindowsBuild() < 19041)
                    throw new InvalidOperationException("STELA requires 64-bit Windows 10 (2004+) or Windows 11.");

                string installDir = customDir ?? DefaultDir();
                if (silent)
                {
                    Install(installDir, !noShortcuts, !noShortcuts, false, delegate { });
                    return 0;
                }
                Application.Run(new SetupWindow(false, installDir));
                return 0;
            }
            catch (Exception ex)
            {
                if (silent)
                {
                    Console.Error.WriteLine(ex.Message);
                    File.WriteAllText(Path.Combine(Path.GetTempPath(), "STELA-setup-error.txt"), ex.ToString());
                }
                else
                {
                    MessageBox.Show(ex.Message, "STELA Setup", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                }
                return 1;
            }
        }

        public static string DefaultDir()
        {
            using (var k = Registry.CurrentUser.OpenSubKey(UninstallKey))
            {
                string prev = k == null ? null : k.GetValue("InstallLocation") as string;
                if (!string.IsNullOrEmpty(prev) && File.Exists(Path.Combine(prev, ManifestName)))
                    return prev;
            }
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "STELA");
        }

        public static string SafeDir(string dir)
        {
            dir = Path.GetFullPath(dir.Trim());
            if (File.Exists(Path.Combine(dir, ManifestName)) || !Directory.Exists(dir) || !Directory.EnumerateFileSystemEntries(dir).Any())
                return dir;
            string nested = Path.Combine(dir, "STELA");
            if (File.Exists(Path.Combine(nested, ManifestName)) || !Directory.Exists(nested) || !Directory.EnumerateFileSystemEntries(nested).Any())
                return nested;
            throw new InvalidOperationException("Selected folder already contains unrelated files. Choose an empty folder.");
        }

        private static void StopOwnedProcesses(string dir)
        {
            string prefix = dir.TrimEnd('\\') + "\\";
            int selfPid = Process.GetCurrentProcess().Id;
            foreach (var p in Process.GetProcesses())
            {
                try
                {
                    if (p.Id == selfPid) continue;
                    string path = p.MainModule != null ? p.MainModule.FileName : "";
                    if (path.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                    {
                        p.Kill();
                        p.WaitForExit(3000);
                    }
                }
                catch { }
            }
        }

        public static void Install(string dir, bool createMenu, bool createDesktop, bool createStartup, Action<int> progress)
        {
            dir = SafeDir(dir);
            long totalBytes = 0;
            using (var s = PayloadStream())
            using (var z = new ZipArchive(s))
                totalBytes = z.Entries.Sum(e => e.Length);

            var drive = new DriveInfo(Path.GetPathRoot(dir));
            if (drive.AvailableFreeSpace < totalBytes + 100000000)
                throw new InvalidOperationException("Not enough free disk space on " + drive.Name);

            string manifestPath = Path.Combine(dir, ManifestName);
            string[] previousFiles = File.Exists(manifestPath) ? File.ReadAllLines(manifestPath) : new string[0];
            if (previousFiles.Length > 0) StopOwnedProcesses(dir);

            Directory.CreateDirectory(dir);
            string root = dir.TrimEnd('\\') + "\\";
            var writtenFiles = new List<string>();
            long doneBytes = 0;

            using (var s = PayloadStream())
            using (var z = new ZipArchive(s))
            {
                foreach (var entry in z.Entries)
                    if (entry.Name.Length > 0) writtenFiles.Add(entry.FullName.Replace('/', '\\'));

                File.WriteAllLines(manifestPath, previousFiles.Union(writtenFiles).ToArray());

                foreach (var entry in z.Entries)
                {
                    if (entry.Name.Length == 0) continue;
                    string dest = Path.GetFullPath(Path.Combine(dir, entry.FullName.Replace('/', '\\')));
                    if (!dest.StartsWith(root, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("Invalid entry inside installer archive.");
                    Directory.CreateDirectory(Path.GetDirectoryName(dest));
                    entry.ExtractToFile(dest, true);
                    doneBytes += entry.Length;
                    if (totalBytes > 0) progress((int)(doneBytes * 100 / totalBytes));
                }
            }

            foreach (var stale in previousFiles.Except(writtenFiles, StringComparer.OrdinalIgnoreCase))
                DeleteManagedFile(root, stale);

            File.WriteAllLines(manifestPath, writtenFiles.ToArray());
            string shellExe = Path.Combine(dir, "StelaShell.exe");

            if (!createMenu) return;
            CreateShortcut(StartMenuShortcut, shellExe, "");
            if (createDesktop) CreateShortcut(DesktopShortcut, shellExe, "");
            if (createStartup) CreateShortcut(StartupShortcut, shellExe, "");

            using (var k = Registry.CurrentUser.CreateSubKey(UninstallKey))
            {
                string uninst = Path.Combine(dir, "Uninstall.exe");
                k.SetValue("DisplayName", "STELA");
                k.SetValue("DisplayVersion", Version);
                k.SetValue("Publisher", "STELA Contributors");
                k.SetValue("DisplayIcon", shellExe);
                k.SetValue("InstallLocation", dir);
                k.SetValue("UninstallString", "\"" + uninst + "\"");
                k.SetValue("QuietUninstallString", "\"" + uninst + "\" /S");
                k.SetValue("EstimatedSize", (int)(totalBytes / 1024), RegistryValueKind.DWord);
                k.SetValue("NoModify", 1, RegistryValueKind.DWord);
                k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            }
        }

        public static void Remove(string dir, bool removeUserData, bool skipShortcuts)
        {
            string manifestPath = Path.Combine(dir, ManifestName);
            if (!File.Exists(manifestPath))
                throw new InvalidOperationException("This directory does not contain an installed STELA manifest.");

            string root = Path.GetFullPath(dir).TrimEnd('\\') + "\\";
            StopOwnedProcesses(dir);

            foreach (var rel in File.ReadAllLines(manifestPath).Where(x => x.Length > 0))
                DeleteManagedFile(root, rel);
            DeleteManagedFile(root, ManifestName);

            if (Directory.Exists(dir) && !Directory.EnumerateFileSystemEntries(dir).Any())
                Directory.Delete(dir);

            if (!skipShortcuts)
            {
                DeleteShortcutIfOwned(StartMenuShortcut, dir);
                DeleteShortcutIfOwned(DesktopShortcut, dir);
                DeleteShortcutIfOwned(StartupShortcut, dir);
                Registry.CurrentUser.DeleteSubKeyTree(UninstallKey, false);
            }

            if (removeUserData && !skipShortcuts && Directory.Exists(DataHome))
            {
                Directory.Delete(DataHome, true);
            }
        }

        private static void CreateShortcut(string shortcutPath, string targetExe, string args)
        {
            Type t = Type.GetTypeFromProgID("WScript.Shell");
            object shell = Activator.CreateInstance(t);
            object link = t.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { shortcutPath });
            Action<string, string> setProp = (n, v) => link.GetType().InvokeMember(n, BindingFlags.SetProperty, null, link, new object[] { v });
            setProp("TargetPath", targetExe);
            setProp("Arguments", args);
            setProp("WorkingDirectory", Path.GetDirectoryName(targetExe));
            setProp("Description", "STELA Autonomous Personal Intelligence");
            link.GetType().InvokeMember("Save", BindingFlags.InvokeMethod, null, link, null);
        }

        private static void DeleteShortcutIfOwned(string shortcutPath, string installDir)
        {
            if (!File.Exists(shortcutPath)) return;
            Type t = Type.GetTypeFromProgID("WScript.Shell");
            object shell = Activator.CreateInstance(t);
            object link = t.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { shortcutPath });
            string target = link.GetType().InvokeMember("TargetPath", BindingFlags.GetProperty, null, link, null) as string ?? "";
            if (target.StartsWith(installDir.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase))
                File.Delete(shortcutPath);
        }

        private static void DeleteManagedFile(string root, string rel)
        {
            string full = Path.GetFullPath(Path.Combine(root, rel));
            if (!full.StartsWith(root, StringComparison.OrdinalIgnoreCase)) return;
            for (int i = 0; File.Exists(full); i++)
            {
                try
                {
                    File.SetAttributes(full, FileAttributes.Normal);
                    File.Delete(full);
                }
                catch (Exception e)
                {
                    if (i > 15 || !(e is IOException || e is UnauthorizedAccessException)) throw;
                    Thread.Sleep(150);
                }
            }
            for (string d = Path.GetDirectoryName(full); d != null && d.Length >= root.Length && Directory.Exists(d) && !Directory.EnumerateFileSystemEntries(d).Any(); d = Path.GetDirectoryName(d))
                Directory.Delete(d);
        }
    }

    internal sealed class SetupWindow : Form
    {
        private static readonly Color Ground = Color.FromArgb(10, 13, 18);
        private static readonly Color Ice = Color.FromArgb(241, 246, 249);
        private static readonly Color Mist = Color.FromArgb(169, 176, 181);
        private static readonly Color CyanAccent = Color.FromArgb(90, 190, 255);

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int val, int size);

        private readonly Label _statusLabel;
        private readonly Button _actionBtn;
        private readonly TextBox _dirBox;
        private readonly CheckBox _chkDesk;
        private readonly CheckBox _chkBoot;
        private readonly CheckBox _chkRun;
        private readonly Panel _bar;
        private readonly Panel _fill;
        private readonly bool _uninstall;
        private bool _busy;
        private bool _done;
        private string _targetDir;

        public SetupWindow(bool uninstall, string dir)
        {
            _uninstall = uninstall;
            _targetDir = dir;

            Text = uninstall ? "Remove STELA" : "STELA Setup";
            AutoScaleDimensions = new SizeF(96, 96);
            AutoScaleMode = AutoScaleMode.Dpi;
            ClientSize = new Size(600, uninstall ? 300 : 430);
            BackColor = Ground;
            ForeColor = Ice;
            Font = new Font("Segoe UI", 10.5f);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            AddLabel("STELA", 40, 26, 24, Ice);
            AddLabel(uninstall ? "Remove STELA from this PC?" : "Version " + Installer.Version + " · Autonomous Personal Intelligence HUD for Windows 11.", 42, 78, 10.5f, Mist);

            if (!uninstall)
            {
                AddLabel("Install in", 42, 124, 10.5f, Mist);
                _dirBox = new TextBox
                {
                    Text = dir,
                    Left = 44,
                    Top = 152,
                    Width = 410,
                    BackColor = Color.FromArgb(22, 28, 36),
                    ForeColor = Ice,
                    BorderStyle = BorderStyle.FixedSingle
                };
                Controls.Add(_dirBox);

                var changeBtn = AddButton("Change", 466, 148, 92, false);
                changeBtn.Click += delegate
                {
                    using (var dlg = new FolderBrowserDialog { Description = "Choose STELA install folder" })
                    {
                        if (dlg.ShowDialog(this) == DialogResult.OK)
                        {
                            try { _dirBox.Text = Installer.SafeDir(dlg.SelectedPath); }
                            catch (Exception ex) { _statusLabel.Text = ex.Message; }
                        }
                    }
                };
                _chkDesk = AddCheck("Shortcut on the desktop", 198, true);
                _chkBoot = AddCheck("Start with Windows", 230, false);
                _chkRun = AddCheck("Launch STELA when finished", 262, true);
            }
            else
            {
                _chkDesk = AddCheck("Also delete local memory, encrypted vault, and WebView2 cache", 124, false);
            }

            _bar = new Panel { Left = 44, Top = ClientSize.Height - 122, Width = 512, Height = 4, BackColor = Color.FromArgb(30, 38, 48), Visible = false };
            _fill = new Panel { Left = 0, Top = 0, Width = 0, Height = 4, BackColor = CyanAccent };
            _bar.Controls.Add(_fill);
            Controls.Add(_bar);

            _statusLabel = AddLabel(uninstall ? "Your personal workspace files are never touched." : "No administrator rights needed. Runs locally on your PC.", 42, ClientSize.Height - 104, 10, Mist);
            _statusLabel.AutoSize = false;
            _statusLabel.Size = new Size(516, 44);

            _actionBtn = AddButton(uninstall ? "Remove" : "Install", 418, ClientSize.Height - 54, 140, true);
            _actionBtn.Click += async delegate { await ExecuteAsync(); };
            AcceptButton = _actionBtn;

            HandleCreated += delegate
            {
                int dark = 1;
                int captionColor = 0x120D0A;
                DwmSetWindowAttribute(Handle, 20, ref dark, 4);
                DwmSetWindowAttribute(Handle, 35, ref captionColor, 4);
            };
            FormClosing += delegate(object s, FormClosingEventArgs ev) { if (_busy) ev.Cancel = true; };
        }

        private Label AddLabel(string text, int x, int y, float size, Color color)
        {
            var l = new Label { Text = text, Left = x, Top = y, AutoSize = true, ForeColor = color, Font = new Font("Segoe UI", size) };
            Controls.Add(l);
            return l;
        }

        private CheckBox AddCheck(string text, int y, bool checkedByDefault)
        {
            var c = new CheckBox { Text = text, Left = 44, Top = y, AutoSize = true, Checked = checkedByDefault, ForeColor = Ice };
            Controls.Add(c);
            return c;
        }

        private Button AddButton(string text, int x, int y, int width, bool primary)
        {
            var b = new Button
            {
                Text = text,
                Left = x,
                Top = y,
                Width = width,
                Height = 34,
                FlatStyle = FlatStyle.Flat,
                ForeColor = primary ? Ground : Ice,
                BackColor = primary ? CyanAccent : Ground
            };
            b.FlatAppearance.BorderColor = primary ? CyanAccent : Color.FromArgb(60, 72, 86);
            Controls.Add(b);
            return b;
        }

        private async Task ExecuteAsync()
        {
            if (_done) { Close(); return; }
            _busy = true;
            foreach (Control c in Controls)
                if (c is Button || c is CheckBox || c is TextBox) c.Enabled = false;

            _bar.Visible = !_uninstall;
            _statusLabel.ForeColor = Mist;
            _statusLabel.Text = _uninstall ? "Removing STELA..." : "Installing STELA...";

            Exception failure = null;
            try
            {
                if (_uninstall)
                {
                    bool purgeData = _chkDesk.Checked;
                    await Task.Run(() => Installer.Remove(_targetDir, purgeData, false));
                    _statusLabel.Text = purgeData
                        ? "STELA and its local data were removed."
                        : "STELA was removed. Your local data remains in " + Installer.DataHome;
                }
                else
                {
                    _targetDir = Installer.SafeDir(_dirBox.Text);
                    _dirBox.Text = _targetDir;
                    bool desk = _chkDesk.Checked;
                    bool boot = _chkBoot.Checked;
                    bool launch = _chkRun.Checked;
                    int lastPct = -1;
                    Action<int> onPct = pct =>
                    {
                        if (pct == lastPct) return;
                        lastPct = pct;
                        BeginInvoke((Action)(() => _fill.Width = _bar.Width * pct / 100));
                    };
                    await Task.Run(() => Installer.Install(_targetDir, true, desk, boot, onPct));
                    _statusLabel.Text = "STELA is installed. Find it in the Start menu.";
                    if (launch)
                    {
                        Process.Start(new ProcessStartInfo(Path.Combine(_targetDir, "StelaShell.exe"))
                        {
                            UseShellExecute = false,
                            WorkingDirectory = _targetDir
                        });
                    }
                }
                _done = true;
                _actionBtn.Text = "Close";
            }
            catch (Exception ex)
            {
                failure = ex;
            }

            if (failure != null)
            {
                _statusLabel.ForeColor = Color.FromArgb(245, 184, 92);
                _statusLabel.Text = failure.Message;
                foreach (Control c in Controls) c.Enabled = true;
            }
            _busy = false;
            _actionBtn.Enabled = true;
        }
    }
}
