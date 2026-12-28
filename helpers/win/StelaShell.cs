// Native Windows 11 per-pixel transparent WebView2 overlay host for STELA.
// Uses WS_EX_NOREDIRECTIONBITMAP + DwmExtendFrameIntoClientArea(-1) + dynamic WS_EX_TRANSPARENT hit-testing.
// Compiled locally using .NET Framework 4.x csc.exe (C# 5 syntax).

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("STELA Desktop Shell")]
[assembly: AssemblyProduct("STELA")]
[assembly: AssemblyVersion("0.2.0.0")]

namespace Stela.Shell
{
    internal static class Native
    {
        public const int GWL_EXSTYLE = -20;
        public const int WS_EX_TOPMOST = 0x00000008;
        public const int WS_EX_TRANSPARENT = 0x00000020;
        public const int WS_EX_TOOLWINDOW = 0x00000080;
        public const int WS_EX_LAYERED = 0x00080000;
        public const int WS_EX_NOREDIRECTIONBITMAP = 0x00200000;
        public const int WS_EX_NOACTIVATE = 0x08000000;

        public const int WM_HOTKEY = 0x0312;
        public const uint MOD_ALT = 0x0001;
        public const uint MOD_CONTROL = 0x0002;
        public const uint VK_SPACE = 0x20;

        [StructLayout(LayoutKind.Sequential)]
        public struct MARGINS { public int Left, Right, Top, Bottom; }

        [StructLayout(LayoutKind.Sequential)]
        public struct POINT { public int X, Y; }

        [DllImport("dwmapi.dll")]
        public static extern int DwmExtendFrameIntoClientArea(IntPtr hWnd, ref MARGINS pMarInset);

        [DllImport("user32.dll")]
        public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpiContext);

        [DllImport("user32.dll", EntryPoint = "GetWindowLongPtrW")]
        public static extern IntPtr GetWindowLongPtr(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", EntryPoint = "SetWindowLongPtrW")]
        public static extern IntPtr SetWindowLongPtr(IntPtr hWnd, int nIndex, IntPtr dwNewLong);

        [DllImport("user32.dll")]
        public static extern bool GetCursorPos(out POINT lpPoint);

        [DllImport("user32.dll")]
        public static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);

        [DllImport("user32.dll")]
        public static extern bool UnregisterHotKey(IntPtr hWnd, int id);
    }

    internal sealed class ShellForm : Form
    {
        private readonly WebView2 _webView;
        private readonly NotifyIcon _tray;
        private readonly System.Windows.Forms.Timer _hitTimer;
        private readonly List<Rectangle> _hitRects = new List<Rectangle>();
        private readonly object _rectLock = new object();
        private readonly JavaScriptSerializer _json = new JavaScriptSerializer();
        private readonly string _token;
        private readonly int _port;
        private readonly string _snapshotPath;
        private Process _backendProc;
        private string _currentView = "hud";
        private bool _clickThroughActive;

        protected override CreateParams CreateParams
        {
            get
            {
                var cp = base.CreateParams;
                cp.ExStyle |= Native.WS_EX_NOREDIRECTIONBITMAP | Native.WS_EX_TOPMOST | Native.WS_EX_TOOLWINDOW;
                return cp;
            }
        }

        public ShellForm(int port, string token, string snapshotPath)
        {
            _port = port;
            _token = token;
            _snapshotPath = snapshotPath;

            Environment.SetEnvironmentVariable("WEBVIEW2_DEFAULT_BACKGROUND_COLOR", "0x00000000");

            Text = "STELA";
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            Rectangle area = Screen.PrimaryScreen.Bounds;
            Bounds = area;
            BackColor = Color.Black;
            TopMost = true;
            ShowInTaskbar = false;

            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            _webView = new WebView2
            {
                Dock = DockStyle.Fill,
                DefaultBackgroundColor = Color.Transparent
            };
            Controls.Add(_webView);

            var menu = new ContextMenuStrip();
            menu.Items.Add("Open STELA HUD (Ctrl+Alt+Space)", null, delegate { SwitchView("hud"); });
            menu.Items.Add("Rest (Ambient Eye)", null, delegate { SwitchView("ambient"); });
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Awaken Nova", null, delegate { SendCommand("stela, awaken nova"); });
            menu.Items.Add("Awaken Volt", null, delegate { SendCommand("stela, awaken volt"); });
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Exit STELA", null, delegate { Close(); });

            _tray = new NotifyIcon
            {
                Icon = Icon ?? SystemIcons.Application,
                Text = "STELA",
                ContextMenuStrip = menu,
                Visible = true
            };
            _tray.DoubleClick += delegate { ToggleView(); };

            _hitTimer = new System.Windows.Forms.Timer { Interval = 35 };
            _hitTimer.Tick += delegate { UpdateClickThrough(); };

            Load += OnFormLoad;
            FormClosed += OnFormClosed;
        }

        private async void OnFormLoad(object sender, EventArgs e)
        {
            var margins = new Native.MARGINS { Left = -1, Right = -1, Top = -1, Bottom = -1 };
            Native.DwmExtendFrameIntoClientArea(Handle, ref margins);
            Native.RegisterHotKey(Handle, 1, Native.MOD_CONTROL | Native.MOD_ALT, Native.VK_SPACE);

            try
            {
                await Task.Run(() => StartBackendAndWait());
                string udf = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "STELA",
                    "webview2"
                );
                Directory.CreateDirectory(udf);
                var env = await CoreWebView2Environment.CreateAsync(null, udf);
                await _webView.EnsureCoreWebView2Async(env);
                _webView.DefaultBackgroundColor = Color.Transparent;
                _webView.CoreWebView2.Settings.AreDefaultContextMenusEnabled = false;
                _webView.CoreWebView2.Settings.IsStatusBarEnabled = false;
                _webView.CoreWebView2.WebMessageReceived += OnWebMessage;

                string url = string.Format("http://127.0.0.1:{0}/?token={1}", _port, Uri.EscapeDataString(_token));
                _webView.Source = new Uri(url);
                _hitTimer.Start();

                if (!string.IsNullOrEmpty(_snapshotPath))
                {
                    var snapTimer = new System.Windows.Forms.Timer { Interval = 3800 };
                    snapTimer.Tick += delegate
                    {
                        snapTimer.Stop();
                        try
                        {
                            Rectangle b = Bounds;
                            using (var bmp = new Bitmap(b.Width, b.Height))
                            using (var g = Graphics.FromImage(bmp))
                            {
                                g.CopyFromScreen(b.Location, Point.Empty, b.Size);
                                bmp.Save(_snapshotPath);
                            }
                        }
                        finally { Close(); }
                    };
                    snapTimer.Start();
                }
            }
            catch (Exception ex)
            {
                MessageBox.Show("STELA failed to start: " + ex.Message, "STELA", MessageBoxButtons.OK, MessageBoxIcon.Error);
                Close();
            }
        }

        private void OnWebMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            try
            {
                string raw = e.TryGetWebMessageAsString();
                var data = _json.Deserialize<Dictionary<string, object>>(raw);
                if (data == null) return;
                object typeObj;
                if (!data.TryGetValue("type", out typeObj) || Convert.ToString(typeObj) != "hitRects") return;
                object viewObj;
                if (data.TryGetValue("view", out viewObj)) _currentView = Convert.ToString(viewObj) ?? "hud";

                var list = new List<Rectangle>();
                object rectsObj;
                if (data.TryGetValue("rects", out rectsObj) && rectsObj is Array)
                {
                    foreach (object item in (Array)rectsObj)
                    {
                        var d = item as Dictionary<string, object>;
                        if (d == null) continue;
                        int x = Convert.ToInt32(d["x"]);
                        int y = Convert.ToInt32(d["y"]);
                        int w = Convert.ToInt32(d["w"]);
                        int h = Convert.ToInt32(d["h"]);
                        list.Add(new Rectangle(x, y, w, h));
                    }
                }
                lock (_rectLock)
                {
                    _hitRects.Clear();
                    _hitRects.AddRange(list);
                }
            }
            catch { }
        }

        private void UpdateClickThrough()
        {
            Native.POINT pt;
            if (!Native.GetCursorPos(out pt)) return;
            Point clientPt = PointToClient(new Point(pt.X, pt.Y));
            bool inside = false;
            lock (_rectLock)
            {
                if (_hitRects.Count == 0 && _currentView == "hud")
                {
                    inside = true; // Keep responsive during initial page load
                }
                else
                {
                    for (int i = 0; i < _hitRects.Count; i++)
                    {
                        if (_hitRects[i].Contains(clientPt)) { inside = true; break; }
                    }
                }
            }

            bool wantThrough = !inside;
            if (wantThrough == _clickThroughActive) return;
            _clickThroughActive = wantThrough;

            long ex = Native.GetWindowLongPtr(Handle, Native.GWL_EXSTYLE).ToInt64();
            if (wantThrough)
                ex |= (Native.WS_EX_TRANSPARENT | Native.WS_EX_LAYERED | Native.WS_EX_NOACTIVATE);
            else
                ex &= ~(long)(Native.WS_EX_TRANSPARENT | Native.WS_EX_NOACTIVATE);
            Native.SetWindowLongPtr(Handle, Native.GWL_EXSTYLE, new IntPtr(ex));
        }

        private void SwitchView(string view)
        {
            if (_webView.CoreWebView2 == null) return;
            _currentView = view;
            _webView.CoreWebView2.PostWebMessageAsJson(_json.Serialize(new Dictionary<string, object> { { "type", "setView" }, { "view", view } }));
        }

        private void ToggleView()
        {
            SwitchView(_currentView == "hud" ? "ambient" : "hud");
        }

        private void SendCommand(string cmd)
        {
            if (_webView.CoreWebView2 == null) return;
            _webView.CoreWebView2.PostWebMessageAsJson(_json.Serialize(new Dictionary<string, object> { { "type", "runCommand" }, { "command", cmd } }));
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == Native.WM_HOTKEY && m.WParam.ToInt32() == 1)
            {
                ToggleView();
                return;
            }
            base.WndProc(ref m);
        }

        private void StartBackendAndWait()
        {
            string exeDir = Path.GetDirectoryName(Application.ExecutablePath);
            string bundledCli = Path.Combine(exeDir, "stela.exe");
            var psi = new ProcessStartInfo
            {
                UseShellExecute = false,
                CreateNoWindow = true,
                WorkingDirectory = exeDir
            };
            if (File.Exists(bundledCli))
            {
                psi.FileName = bundledCli;
                psi.Arguments = string.Format("serve --port {0}", _port);
            }
            else
            {
                // Source checkout fallback
                psi.FileName = "python";
                psi.Arguments = string.Format("-m stela.main serve --port {0}", _port);
                string rootCandidate = Path.GetFullPath(Path.Combine(exeDir, "..", ".."));
                if (Directory.Exists(Path.Combine(rootCandidate, "stela")))
                {
                    psi.WorkingDirectory = rootCandidate;
                }
            }
            psi.EnvironmentVariables["STELA_IPC_TOKEN"] = _token;
            _backendProc = Process.Start(psi);

            string healthUrl = string.Format("http://127.0.0.1:{0}/health", _port);
            var sw = Stopwatch.StartNew();
            while (sw.ElapsedMilliseconds < 15000)
            {
                try
                {
                    var req = (HttpWebRequest)WebRequest.Create(healthUrl);
                    req.Timeout = 800;
                    using (var resp = (HttpWebResponse)req.GetResponse())
                    {
                        if ((int)resp.StatusCode == 200) return;
                    }
                }
                catch { }
                Thread.Sleep(150);
            }
            throw new TimeoutException("Timed out waiting for STELA local backend on port " + _port);
        }

        private void OnFormClosed(object sender, FormClosedEventArgs e)
        {
            _hitTimer.Stop();
            try { Native.UnregisterHotKey(Handle, 1); } catch { }
            try { _tray.Visible = false; _tray.Dispose(); } catch { }
            if (_backendProc != null)
            {
                try
                {
                    if (!_backendProc.HasExited) _backendProc.Kill();
                }
                catch { }
                _backendProc.Dispose();
            }
        }
    }

    internal static class Program
    {
        private static int FindFreePort()
        {
            var l = new TcpListener(IPAddress.Loopback, 0);
            l.Start();
            int port = ((IPEndPoint)l.LocalEndpoint).Port;
            l.Stop();
            return port;
        }

        private static string NewToken()
        {
            var bytes = new byte[24];
            using (var rng = new RNGCryptoServiceProvider()) rng.GetBytes(bytes);
            return Convert.ToBase64String(bytes).Replace("+", "-").Replace("/", "_").TrimEnd('=');
        }

        [STAThread]
        private static int Main(string[] args)
        {
            Native.SetThreadDpiAwarenessContext(new IntPtr(-4));
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            string snap = null;
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == "--snapshot") snap = args[i + 1];
            }

            bool created;
            using (var mtx = new Mutex(true, "Local\\STELA_Shell_SingleInstance", out created))
            {
                if (!created && string.IsNullOrEmpty(snap))
                {
                    return 0;
                }
                Application.Run(new ShellForm(FindFreePort(), NewToken(), snap));
            }
            return 0;
        }
    }
}
