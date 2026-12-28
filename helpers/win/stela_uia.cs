// Isolated Windows UI Automation, DWM frame, DPI, and capture-consent helper for STELA.
// Runs in a short-lived child process so an unresponsive desktop app cannot block STELA.
// Compiled locally using Windows' built-in .NET Framework 4.x C# 5 compiler (csc.exe).

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using Microsoft.Win32;

[assembly: AssemblyTitle("STELA Windows UIA Helper")]
[assembly: AssemblyProduct("STELA")]
[assembly: AssemblyVersion("0.1.0.0")]

namespace Stela.WinHelper
{
    public sealed class RectDto
    {
        public double x;
        public double y;
        public double width;
        public double height;
    }

    public sealed class ControlDto
    {
        public string name;
        public string role;
        public bool enabled;
        public RectDto bounds;
    }

    public sealed class MonitorDto
    {
        public string device;
        public bool primary;
        public double scale;
        public RectDto bounds;
        public RectDto work_area;
    }

    public sealed class ForegroundDto
    {
        public bool ok;
        public long hwnd;
        public int pid;
        public string process_name;
        public string title;
        public bool is_cloaked;
        public bool focused_is_password;
        public RectDto outer;
        public RectDto visible;
        public RectDto focused_bounds;
        public string error;
    }

    internal static class NativeMethods
    {
        [StructLayout(LayoutKind.Sequential)]
        public struct RECT
        {
            public int left;
            public int top;
            public int right;
            public int bottom;
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        public struct MONITORINFOEX
        {
            public int cbSize;
            public RECT rcMonitor;
            public RECT rcWork;
            public uint dwFlags;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
            public string szDevice;
        }

        public delegate bool MonitorEnumProc(IntPtr hMonitor, IntPtr hdcMonitor, ref RECT lprcMonitor, IntPtr dwData);

        [DllImport("user32.dll")]
        public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpiContext);

        [DllImport("user32.dll")]
        public static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll")]
        public static extern int GetWindowThreadProcessId(IntPtr hWnd, out int lpdwProcessId);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern int GetWindowTextW(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

        [DllImport("user32.dll")]
        public static extern bool IsWindowVisible(IntPtr hWnd);

        [DllImport("user32.dll")]
        public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);

        [DllImport("user32.dll")]
        public static extern bool EnumDisplayMonitors(IntPtr hdc, IntPtr lprcClip, MonitorEnumProc lpfnEnum, IntPtr dwData);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern bool GetMonitorInfoW(IntPtr hMonitor, ref MONITORINFOEX lpmi);

        [DllImport("dwmapi.dll")]
        public static extern int DwmGetWindowAttribute(IntPtr hwnd, int dwAttribute, out RECT pvAttribute, int cbAttribute);

        [DllImport("dwmapi.dll")]
        public static extern int DwmGetWindowAttribute(IntPtr hwnd, int dwAttribute, out int pvAttribute, int cbAttribute);

        [DllImport("shcore.dll")]
        public static extern int GetDpiForMonitor(IntPtr hmonitor, int dpiType, out uint dpiX, out uint dpiY);
    }

    internal static class Program
    {
        private static readonly IntPtr DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = new IntPtr(-4);
        private const int DWMWA_EXTENDED_FRAME_BOUNDS = 9;
        private const int DWMWA_CLOAKED = 14;
        private const int MDT_EFFECTIVE_DPI = 0;

        private static RectDto ToDto(NativeMethods.RECT r)
        {
            return new RectDto
            {
                x = r.left,
                y = r.top,
                width = r.right - r.left,
                height = r.bottom - r.top
            };
        }

        private static RectDto ToDto(Rect r)
        {
            if (double.IsNaN(r.X) || double.IsNaN(r.Y) || double.IsInfinity(r.Width) || double.IsInfinity(r.Height))
            {
                return null;
            }
            if (r.Width < 1 || r.Height < 1 || Math.Abs(r.X) > 1000000 || Math.Abs(r.Y) > 1000000)
            {
                return null;
            }
            return new RectDto { x = r.X, y = r.Y, width = r.Width, height = r.Height };
        }

        private static string RoleName(ControlType ct)
        {
            if (ct == ControlType.Button) return "button";
            if (ct == ControlType.Edit) return "edit";
            if (ct == ControlType.Document) return "document";
            if (ct == ControlType.TabItem) return "tab";
            if (ct == ControlType.MenuItem) return "menuitem";
            if (ct == ControlType.CheckBox) return "checkbox";
            if (ct == ControlType.RadioButton) return "radio";
            if (ct == ControlType.Hyperlink) return "link";
            if (ct == ControlType.ListItem) return "listitem";
            return null;
        }

        private static ForegroundDto InspectForeground(int selfPid)
        {
            var result = new ForegroundDto();
            IntPtr hwnd = NativeMethods.GetForegroundWindow();
            if (hwnd == IntPtr.Zero)
            {
                result.ok = false;
                result.error = "no_foreground_window";
                return result;
            }
            int pid;
            NativeMethods.GetWindowThreadProcessId(hwnd, out pid);
            result.hwnd = hwnd.ToInt64();
            result.pid = pid;
            if (pid <= 0 || (selfPid > 0 && pid == selfPid))
            {
                result.ok = false;
                result.error = (selfPid > 0 && pid == selfPid) ? "self_window" : "invalid_pid";
                return result;
            }

            try
            {
                using (var proc = Process.GetProcessById(pid))
                {
                    result.process_name = proc.ProcessName;
                }
            }
            catch
            {
                result.process_name = "";
            }

            var sb = new StringBuilder(512);
            NativeMethods.GetWindowTextW(hwnd, sb, sb.Capacity);
            result.title = sb.ToString();

            int cloaked;
            if (NativeMethods.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, out cloaked, Marshal.SizeOf(typeof(int))) == 0)
            {
                result.is_cloaked = cloaked != 0;
            }

            NativeMethods.RECT outer;
            if (NativeMethods.GetWindowRect(hwnd, out outer))
            {
                result.outer = ToDto(outer);
            }
            NativeMethods.RECT visible;
            if (NativeMethods.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, out visible, Marshal.SizeOf(typeof(NativeMethods.RECT))) == 0)
            {
                result.visible = ToDto(visible);
            }

            try
            {
                var focused = AutomationElement.FocusedElement;
                if (focused != null && focused.Current.ProcessId == pid)
                {
                    result.focused_is_password = focused.Current.IsPassword;
                    result.focused_bounds = ToDto(focused.Current.BoundingRectangle);
                }
            }
            catch
            {
                // Ignore transient UIA focus failures.
            }

            result.ok = true;
            return result;
        }

        private static Dictionary<string, object> InspectControls(int selfPid, int limit)
        {
            var payload = new Dictionary<string, object>();
            var fg = InspectForeground(selfPid);
            payload["foreground"] = fg;
            var controls = new List<ControlDto>();
            if (!fg.ok)
            {
                payload["controls"] = controls;
                return payload;
            }

            try
            {
                var root = AutomationElement.FromHandle(new IntPtr(fg.hwnd));
                if (root == null || root.Current.IsPassword)
                {
                    payload["controls"] = controls;
                    return payload;
                }
                var walker = TreeWalker.ControlViewWalker;
                var stack = new Stack<AutomationElement>();
                stack.Push(root);
                var sw = Stopwatch.StartNew();
                while (stack.Count > 0 && controls.Count < limit && sw.ElapsedMilliseconds < 1200)
                {
                    var node = stack.Pop();
                    try
                    {
                        var current = node.Current;
                        if (current.IsOffscreen || current.IsPassword) continue;
                        string role = RoleName(current.ControlType);
                        if (role != null)
                        {
                            var bounds = ToDto(current.BoundingRectangle);
                            string name = (current.Name ?? "").Trim();
                            if (bounds != null && name.Length > 0)
                            {
                                if (name.Length > 120) name = name.Substring(0, 120);
                                controls.Add(new ControlDto
                                {
                                    name = name,
                                    role = role,
                                    enabled = current.IsEnabled,
                                    bounds = bounds
                                });
                            }
                        }
                        var child = walker.GetFirstChild(node);
                        int depthGuard = 0;
                        while (child != null && depthGuard < 128)
                        {
                            stack.Push(child);
                            child = walker.GetNextSibling(child);
                            depthGuard++;
                        }
                    }
                    catch
                    {
                        // Skip volatile UIA elements.
                    }
                }
            }
            catch (Exception ex)
            {
                payload["error"] = ex.Message;
            }
            payload["controls"] = controls;
            return payload;
        }

        private static List<MonitorDto> InspectMonitors()
        {
            var list = new List<MonitorDto>();
            NativeMethods.EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, delegate(IntPtr hMon, IntPtr hdc, ref NativeMethods.RECT rect, IntPtr data)
            {
                var mi = new NativeMethods.MONITORINFOEX();
                mi.cbSize = Marshal.SizeOf(typeof(NativeMethods.MONITORINFOEX));
                if (NativeMethods.GetMonitorInfoW(hMon, ref mi))
                {
                    uint dx = 96, dy = 96;
                    try
                    {
                        NativeMethods.GetDpiForMonitor(hMon, MDT_EFFECTIVE_DPI, out dx, out dy);
                    }
                    catch
                    {
                        dx = 96;
                    }
                    list.Add(new MonitorDto
                    {
                        device = mi.szDevice,
                        primary = (mi.dwFlags & 1) != 0,
                        scale = Math.Round(Math.Max(48u, dx) / 96.0, 3),
                        bounds = ToDto(mi.rcMonitor),
                        work_area = ToDto(mi.rcWork)
                    });
                }
                return true;
            }, IntPtr.Zero);
            return list;
        }

        private static string ReadConsentValue(RegistryHive hive, string subKey, string valueName)
        {
            try
            {
                using (var baseKey = RegistryKey.OpenBaseKey(hive, RegistryView.Default))
                using (var key = baseKey.OpenSubKey(subKey))
                {
                    if (key == null) return null;
                    object val = key.GetValue(valueName);
                    return val != null ? val.ToString() : null;
                }
            }
            catch
            {
                return null;
            }
        }

        private static Dictionary<string, object> InspectCapturePolicy()
        {
            const string consent = @"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\graphicsCaptureProgrammatic";
            const string policies = @"Software\Policies\Microsoft\Windows\AppPrivacy";
            string policyVal = ReadConsentValue(RegistryHive.LocalMachine, policies, "LetAppsAccessGraphicsCaptureProgrammatic");
            string cuVal = ReadConsentValue(RegistryHive.CurrentUser, consent, "Value");
            string cuNonPkg = ReadConsentValue(RegistryHive.CurrentUser, consent + @"\NonPackaged", "Value");
            string lmVal = ReadConsentValue(RegistryHive.LocalMachine, consent, "Value");
            bool blocked = policyVal == "2" ||
                           string.Equals(cuVal, "Deny", StringComparison.OrdinalIgnoreCase) ||
                           string.Equals(cuNonPkg, "Deny", StringComparison.OrdinalIgnoreCase) ||
                           string.Equals(lmVal, "Deny", StringComparison.OrdinalIgnoreCase);

            var result = new Dictionary<string, object>();
            result["blocked"] = blocked;
            result["policy_value"] = policyVal;
            result["hkcu_value"] = cuVal;
            result["hkcu_nonpackaged_value"] = cuNonPkg;
            result["hklm_value"] = lmVal;
            return result;
        }

        public static int Main(string[] args)
        {
            NativeMethods.SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
            Console.OutputEncoding = Encoding.UTF8;
            var serializer = new JavaScriptSerializer { MaxJsonLength = 4 * 1024 * 1024 };

            string cmd = args.Length > 0 ? args[0].ToLowerInvariant() : "foreground";
            int selfPid = 0;
            if (args.Length > 1)
            {
                int.TryParse(args[1], out selfPid);
            }

            object output;
            if (cmd == "ping")
            {
                var root = AutomationElement.RootElement;
                output = new Dictionary<string, object>
                {
                    { "ok", root != null },
                    { "helper", "stela-uia" }
                };
            }
            else if (cmd == "monitors")
            {
                output = new Dictionary<string, object>
                {
                    { "ok", true },
                    { "monitors", InspectMonitors() }
                };
            }
            else if (cmd == "capture-policy")
            {
                output = InspectCapturePolicy();
            }
            else if (cmd == "controls")
            {
                output = InspectControls(selfPid, 64);
            }
            else
            {
                output = InspectForeground(selfPid);
            }

            Console.WriteLine(serializer.Serialize(output));
            return 0;
        }
    }
}
