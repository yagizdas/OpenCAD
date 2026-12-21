// Find Claude Desktop, which may be installed without registering the .mcpb file type.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using Microsoft.Win32;

namespace Insaat {
    public static class ClaudeDesktop {
        const string Packages = @"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages";
        const string Publisher = "__pzs8sxrjxfjjc";

        // Claude Code's command line program is also named claude.exe and can't install extensions.
        public static bool IsDesktop(string path) {
            if (String.IsNullOrEmpty(path) || !path.EndsWith(@"\claude.exe",StringComparison.OrdinalIgnoreCase)) return false;
            int package=path.IndexOf(@"\WindowsApps\Claude_",StringComparison.OrdinalIgnoreCase);
            return package>=0 && path.IndexOf(Publisher+@"\",package,StringComparison.OrdinalIgnoreCase)>=0
                || path.IndexOf(@"\AnthropicClaude\",StringComparison.OrdinalIgnoreCase)>=0;
        }

        public static string Find() {
            foreach (string path in Candidates())
                if (IsDesktop(path) && File.Exists(path)) return path;
            return null;
        }

        static IEnumerable<string> Candidates() {
            foreach (var process in Process.GetProcessesByName("claude")) {
                string path=null;
                using (process) {
                    try { path=process.MainModule.FileName; }
                    catch (Exception) {} // Processes can exit or deny access while being listed.
                }
                yield return path;
            }
            foreach (string root in PackageFolders()) {
                yield return Path.Combine(root,"app","claude.exe");
                yield return Path.Combine(root,"claude.exe");
            }
            yield return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "AnthropicClaude","claude.exe");
        }

        static List<string> PackageFolders() {
            var folders=new List<string>();
            try {
                using (var packages=Registry.CurrentUser.OpenSubKey(Packages)) {
                    if (packages==null) return folders;
                    foreach (string name in packages.GetSubKeyNames()) {
                        if (!name.StartsWith("Claude_",StringComparison.OrdinalIgnoreCase) ||
                            !name.EndsWith(Publisher,StringComparison.OrdinalIgnoreCase)) continue;
                        using (var package=packages.OpenSubKey(name)) {
                            var root=package==null?null:package.GetValue("PackageRootFolder") as string;
                            if (!String.IsNullOrEmpty(root)) folders.Add(root);
                        }
                    }
                }
            } catch (Exception) {} // Manual steps remain available if the registry can't be read.
            return folders;
        }

        public static void Install(string claude, string extension) {
            using (Process.Start(new ProcessStartInfo(claude,"\""+extension+"\"") { UseShellExecute=false })) {}
        }
    }
}
