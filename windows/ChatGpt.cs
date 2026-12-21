// Connect the ChatGPT desktop app. It runs local tools listed in Codex's config.toml.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace Insaat {
    public static class ChatGpt {
        const string UvVersion = "0.14.0";
        const string UvHash = "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f";
        const string UvUrl = "https://github.com/astral-sh/uv/releases/download/" + UvVersion + "/uv-x86_64-pc-windows-msvc.zip";
        static readonly UTF8Encoding Utf8 = new UTF8Encoding(false,true);
        static readonly object Gate = new object();
        static Process running;
        static bool stopped;

        public enum Step { Download, Install, Configure }

        public static string ConfigFile() {
            string home=Environment.GetEnvironmentVariable("CODEX_HOME");
            if (String.IsNullOrWhiteSpace(home))
                home=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),".codex");
            return Path.Combine(home,"config.toml");
        }

        // Slow. Run away from the window's thread.
        public static void Connect(string storage, string extension, Action<Step> report) {
            report(Step.Download);
            string uv=GetUv(storage);
            report(Step.Install);
            string tools=Path.Combine(Path.GetDirectoryName(extension),"tools");
            Extract(extension,tools);
            Run(uv,"sync --no-install-project --no-dev --python 3.13 --project "+Quote(tools),storage);
            string python=Path.Combine(tools,".venv","Scripts","python.exe");
            if (!File.Exists(python)) throw new IOException("Python was not installed.");
            report(Step.Configure);
            WriteConfig(ConfigFile(),Section(python,tools,Settings(extension)));
        }

        public static void Stop() {
            lock (Gate) {
                stopped=true;
                if (running==null) return;
                try { running.Kill(); }
                catch (InvalidOperationException) {}
                catch (System.ComponentModel.Win32Exception) {}
            }
        }

        static string GetUv(string storage) {
            string folder=Path.Combine(storage,"uv-"+UvVersion), exe=Path.Combine(folder,"uv.exe");
            if (File.Exists(exe)) return exe;
            Directory.CreateDirectory(folder);
            ServicePointManager.SecurityProtocol|=SecurityProtocolType.Tls12;
            byte[] zip;
            using (var web=new WebClient()) {
                if (web.Proxy!=null) web.Proxy.Credentials=CredentialCache.DefaultCredentials;
                zip=web.DownloadData(UvUrl);
            }
            using (var sha=SHA256.Create())
                if (BitConverter.ToString(sha.ComputeHash(zip)).Replace("-","").ToLowerInvariant()!=UvHash)
                    throw new InvalidDataException("The uv download did not match its expected checksum.");
            string part=exe+"."+Guid.NewGuid().ToString("N");
            using (var archive=new ZipArchive(new MemoryStream(zip),ZipArchiveMode.Read)) {
                var entry=archive.GetEntry("uv.exe");
                if (entry==null) throw new InvalidDataException("uv.exe is missing from the download.");
                using (var input=entry.Open())
                using (var output=new FileStream(part,FileMode.CreateNew)) input.CopyTo(output);
            }
            File.Move(part,exe);
            return exe;
        }

        public static void Extract(string extension, string folder) {
            string root=Path.GetFullPath(folder)+Path.DirectorySeparatorChar;
            using (var bundle=new ZipArchive(File.OpenRead(extension),ZipArchiveMode.Read))
                foreach (var entry in bundle.Entries) {
                    string path=Path.GetFullPath(Path.Combine(root,entry.FullName));
                    if (!path.StartsWith(root,StringComparison.Ordinal)) throw new InvalidDataException(entry.FullName);
                    if (entry.Name.Length==0) continue;
                    Directory.CreateDirectory(Path.GetDirectoryName(path));
                    using (var input=entry.Open())
                    using (var output=new FileStream(path,FileMode.Create)) input.CopyTo(output);
                }
        }

        static void Run(string program, string arguments, string storage) {
            var start=new ProcessStartInfo(program,arguments) {
                UseShellExecute=false, CreateNoWindow=true, RedirectStandardError=true, RedirectStandardOutput=true };
            start.EnvironmentVariables["UV_PYTHON_INSTALL_DIR"]=Path.Combine(storage,"python");
            start.EnvironmentVariables["UV_PYTHON_PREFERENCE"]="only-managed";
            start.EnvironmentVariables["UV_NO_CONFIG"]="1";
            start.EnvironmentVariables.Remove("VIRTUAL_ENV");
            start.EnvironmentVariables.Remove("UV_PROJECT_ENVIRONMENT");
            var log=new StringBuilder();
            using (var process=new Process { StartInfo=start }) {
                DataReceivedEventHandler keep=(s,e)=> { if (e.Data!=null) lock (log) log.AppendLine(e.Data); };
                process.ErrorDataReceived+=keep;
                process.OutputDataReceived+=keep;
                lock (Gate) {
                    if (stopped) throw new OperationCanceledException();
                    process.Start();
                    running=process;
                }
                try {
                    process.BeginErrorReadLine();
                    process.BeginOutputReadLine();
                    process.WaitForExit();
                } finally { lock (Gate) running=null; }
                if (process.ExitCode!=0) {
                    string text=log.ToString().Trim();
                    throw new IOException(text.Length>600?text.Substring(text.Length-600):text);
                }
            }
        }

        static string Quote(string path) { return "\""+path+"\""; }

        public static Dictionary<string,object> Settings(string extension) {
            using (var bundle=new ZipArchive(File.OpenRead(extension),ZipArchiveMode.Read))
            using (var reader=new StreamReader(bundle.GetEntry("manifest.json").Open())) {
                var manifest=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(reader.ReadToEnd());
                var server=(Dictionary<string,object>)manifest["server"];
                return (Dictionary<string,object>)((Dictionary<string,object>)server["mcp_config"])["env"];
            }
        }

        static string Toml(string value) {
            var text=new StringBuilder("\"");
            foreach (char c in value) {
                if (c=='\\' || c=='"') text.Append('\\').Append(c);
                else if (c<32 || c==127) text.Append("\\u").Append(((int)c).ToString("X4"));
                else text.Append(c);
            }
            return text.Append('"').ToString();
        }

        public static string Section(string python, string tools, Dictionary<string,object> env) {
            var text=new StringBuilder("[mcp_servers.cadaif]\n");
            text.Append("command = ").Append(Toml(python)).Append('\n');
            text.Append("args = [\"-I\", \"-B\", \"-X\", \"utf8\", ").Append(Toml(Path.Combine(tools,"launch.py"))).Append("]\n");
            text.Append("startup_timeout_sec = 90\ntool_timeout_sec = 300\n\n[mcp_servers.cadaif.env]\n");
            foreach (var pair in env) text.Append(pair.Key).Append(" = ").Append(Toml((string)pair.Value)).Append('\n');
            return text.ToString();
        }

        // Replace only CADAIF's tables. Everything else in the file stays byte for byte.
        public static string Merge(string config, string section) {
            if (Regex.IsMatch(config,@"^[ \t]*[""']?mcp_servers[""']?[ \t]*[=.]",RegexOptions.Multiline))
                throw new InvalidDataException("ChatGPT's settings file uses an unusual layout. Add CADAIF under Settings > MCP servers.");
            var kept=new StringBuilder();
            bool ours=false;
            foreach (Match line in Regex.Matches(config,@"[^\n]*\n|[^\n]+$")) {
                if (Regex.IsMatch(line.Value,@"^[ \t]*\[\[?[ \t]*[A-Za-z0-9_""'-]"))
                    ours=Regex.IsMatch(line.Value,@"^[ \t]*\[[ \t]*mcp_servers[ \t]*\.[ \t]*[""']?cadaif[""']?[ \t]*[\].]");
                if (!ours) kept.Append(line.Value);
            }
            string newline=config.Contains("\r\n")?"\r\n":"\n";
            string rest=kept.ToString().TrimEnd('\r','\n',' ','\t');
            return (rest.Length==0?"":rest+newline+newline)+section.Replace("\n",newline);
        }

        public static void WriteConfig(string file, string section) {
            string folder=Path.GetDirectoryName(file);
            Directory.CreateDirectory(folder);
            bool exists=File.Exists(file);
            if (exists && (File.GetAttributes(file) & FileAttributes.ReparsePoint)!=0)
                throw new IOException("ChatGPT's settings file is a link. Add CADAIF under Settings > MCP servers.");
            string merged=Merge(exists?File.ReadAllText(file,Utf8):"",section);
            string tmp=Path.Combine(folder,"config-"+Guid.NewGuid().ToString("N")+".tmp");
            File.WriteAllText(tmp,merged,new UTF8Encoding(false));
            try {
                if (exists) File.Replace(tmp,file,file+".cadaif-backup");
                else File.Move(tmp,file);
            } finally { if (File.Exists(tmp)) File.Delete(tmp); }
        }
    }
}
