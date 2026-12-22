// Folder and extension preparation. No PowerShell, registry writes or changes to Claude settings.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Web.Script.Serialization;

namespace Insaat {
    public sealed class Project {
        public const string Sample = "sample_villa_plan.dxf";
        public const string Book = "sample_takeoff.xlsx";
        public const string Preview = "sample_villa_plan.png";
        static readonly UTF8Encoding Utf8 = new UTF8Encoding(false);
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer();

        public string Folder { get; set; }
        public string Language { get; set; }
        public string Id { get; set; }
        // An offered update. The current Id stays in use until Claude loads the new extension.
        public string PendingId { get; set; }
        public string Client { get; set; }

        // Each AI app has its own connection. Both can use the same folder.
        static string StateFile(string client) {
            return client == "chatgpt" ? "chatgpt-project.json" : "active-project.json";
        }

        public static Stream Asset(string name) {
            var stream = typeof(Project).Assembly.GetManifestResourceStream(name);
            if (stream == null) throw new InvalidDataException("Missing package resource " + name);
            return stream;
        }

        // When this AI app was last set up or updated.
        public static DateTime Changed(string storage, string client) {
            return File.GetLastWriteTimeUtc(Path.Combine(storage, StateFile(client)));
        }

        // Drafting rules and a read-only reviewer, for ChatGPT chats opened in the project folder.
        // Optional, and never replaces a file someone may have edited.
        static readonly Dictionary<string, string> Guides = new Dictionary<string, string> {
            {"AGENTS.md", "AGENTS.md"},
            {"SKILL.md", ".agents/skills/aec-autocad-copilot/SKILL.md"},
            {"drawing-reviewer.toml", ".codex/agents/drawing-reviewer.toml"}};

        void AddGuides() {
            if (Client != "chatgpt") return;
            foreach (var guide in Guides) {
                string path = Path.Combine(Folder, guide.Value.Replace('/', Path.DirectorySeparatorChar));
                try {
                    if (File.Exists(path)) continue;
                    Directory.CreateDirectory(Path.GetDirectoryName(path));
                    using (var src = Asset(guide.Key))
                    using (var dst = new FileStream(path, FileMode.CreateNew)) src.CopyTo(dst);
                }
                catch (IOException) {}
                catch (UnauthorizedAccessException) {}
            }
        }

        public static string FreeFolder(string parent) {
            for (int n = 1; n <= 999; n++) {
                string name = n == 1 ? "CADAIF" : "CADAIF " + n;
                string path = Path.Combine(parent, name);
                if (!Directory.Exists(path) && !File.Exists(path)) return path;
            }
            throw new IOException("Please choose another folder.");
        }

        static bool RegularDirectory(string path) {
            return Directory.Exists(path) && (File.GetAttributes(path) & FileAttributes.ReparsePoint) == 0;
        }

        static bool Local(string path) {
            return !String.IsNullOrWhiteSpace(path) && Path.IsPathRooted(path)
                && !path.StartsWith(@"\\") && !path.StartsWith("//") && !path.Contains("$" + "{")
                && !path.Contains(";") && Path.GetFullPath(path) == path;
        }

        public static Project Load(string storage, string client = "claude") {
            string file = Path.Combine(storage, StateFile(client));
            if (!File.Exists(file)) return null;
            var project = Json.Deserialize<Project>(File.ReadAllText(file));
            Guid id;
            if (project == null || !Guid.TryParseExact(project.Id, "N", out id) ||
                !(project.Language == "tr" || project.Language == "en") ||
                !Local(project.Folder) || !RegularDirectory(project.Folder) ||
                !File.Exists(Path.Combine(project.Folder, Sample))) return null;
            if (!Guid.TryParseExact(project.PendingId, "N", out id)) project.PendingId = null;
            project.Client = client;
            return project;
        }

        static string Extension(string storage, string id) {
            return Path.Combine(storage, id, "Insaat-CAD.mcpb");
        }

        public string Extension(string storage) {
            return Extension(storage, PendingId ?? Id);
        }

        static Version ReadVersion(Stream extension) {
            using (var bundle = new ZipArchive(extension, ZipArchiveMode.Read))
            using (var reader = new StreamReader(bundle.GetEntry("manifest.json").Open())) {
                var manifest = Json.Deserialize<Dictionary<string, object>>(reader.ReadToEnd());
                return new Version((string)manifest["version"]);
            }
        }

        public static Version Latest() { return ReadVersion(Asset("portable.mcpb")); }

        // Null when the private copy is missing or damaged, which also calls for an update.
        static Version VersionOf(string storage, string id) {
            try { return ReadVersion(File.OpenRead(Extension(storage, id))); }
            catch (Exception) { return null; }
        }

        public Version Installed(string storage) { return VersionOf(storage, Id); }

        public bool Outdated(string storage) {
            var installed = Installed(storage);
            return installed == null || installed < Latest();
        }

        // Connect a second AI app to the same folder.
        public Project Attach(string client, string storage) {
            var project = new Project { Folder = Folder, Language = Language, Client = client, Id = Guid.NewGuid().ToString("N") };
            project.MakeExtension(storage);
            project.Save(storage);
            project.AddGuides();
            return project;
        }

        public void PrepareUpdate(string storage, bool force = false) {
            if (!force && PendingId != null && Latest().Equals(VersionOf(storage, PendingId))) return;
            string previous = PendingId;
            PendingId = Guid.NewGuid().ToString("N");
            try { MakeExtension(storage); Save(storage); }
            catch { PendingId = previous; throw; }
        }

        // Unconfirmed setups can switch at once. Working ones wait for the new extension's receipt.
        public bool FinishUpdate(string storage, bool confirmed) {
            if (PendingId == null || (confirmed && !Verified(PendingId))) return false;
            string oldTools = Path.Combine(storage, Id, "tools");
            Id = PendingId;
            PendingId = null;
            Save(storage);
            AddGuides();
            // ChatGPT connections unpack several hundred megabytes. The replaced copy is no longer listed.
            try { if (RegularDirectory(oldTools)) Directory.Delete(oldTools, true); }
            catch (IOException) {}
            catch (UnauthorizedAccessException) {}
            return true;
        }

        void Save(string storage) {
            string state = Path.Combine(storage, StateFile(Client));
            string tmp = Path.Combine(storage, Guid.NewGuid().ToString("N") + ".tmp");
            File.WriteAllText(tmp, Json.Serialize(this), Utf8);
            if (File.Exists(state)) File.Replace(tmp, state, null);
            else File.Move(tmp, state);
        }

        public static string WorkerFolder(string roaming) {
            return Path.Combine(roaming,"Autodesk","ApplicationPlugins","InsaatCAD.bundle");
        }

        public static bool RegisterWorker(string roaming) {
            string dest=WorkerFolder(roaming);
            if (Directory.Exists(dest) || File.Exists(dest)) return false;
            string staging=Path.Combine(Path.GetDirectoryName(dest),"InsaatCAD-"+Guid.NewGuid().ToString("N"));
            string contents=Path.Combine(staging,"Contents");
            Directory.CreateDirectory(contents);
            using (var src=Asset("PackageContents.xml"))
            using (var dst=new FileStream(Path.Combine(staging,"PackageContents.xml"),FileMode.CreateNew))
                src.CopyTo(dst);
            using (var bundle=new ZipArchive(Asset("portable.mcpb"),ZipArchiveMode.Read))
            using (var lisp=bundle.GetEntry("src/insaat_autocad_mcp/lisp/mcp_dispatch.lsp").Open())
            using (var dst=new FileStream(Path.Combine(contents,"mcp_dispatch.lsp"),FileMode.CreateNew))
                lisp.CopyTo(dst);
            Directory.Move(staging,dest);
            return true;
        }

        public bool Verified() { return Verified(Id); }

        bool Verified(string id) {
            string file = Path.Combine(Folder, ".insaat-" + id + ".ready");
            try {
                var info = new FileInfo(file);
                return info.Exists && info.Length <= 8 && (info.Attributes & FileAttributes.ReparsePoint) == 0
                    && File.ReadAllText(file).Trim() == "12";
            } catch (IOException) { return false; }
              catch (UnauthorizedAccessException) { return false; }
        }

        public static Project Prepare(string folder, string language, string storage, string client = "claude") {
            if (!Local(folder) || (language != "tr" && language != "en"))
                throw new ArgumentException("Choose a local folder.");
            var project = new Project { Folder = folder, Language = language, Client = client, Id = Guid.NewGuid().ToString("N") };
            string staging = Path.Combine(Path.GetDirectoryName(folder), ".insaat-" + project.Id);
            // Stage and move, never populate an existing project or replace any of its files.
            Directory.CreateDirectory(staging);
            try {
                foreach (string name in new[] {Sample, Preview, Book}) {
                    using (var src = Asset(language + "." + name))
                    using (var dst = new FileStream(Path.Combine(staging, name), FileMode.CreateNew))
                        src.CopyTo(dst);
                }
                Directory.CreateDirectory(Path.Combine(staging, "Takeoffs"));
                Directory.CreateDirectory(Path.Combine(staging, "Drawings"));
                project.MakeExtension(storage);
                Directory.Move(staging, folder);
            } catch {
                // Only remove files we staged, never a project folder.
                if (RegularDirectory(staging)) {
                    foreach (string name in new[] { Sample, Preview, Book })
                        File.Delete(Path.Combine(staging, name));
                    foreach (string sub in new[] { "Takeoffs", "Drawings" }) {
                        var dir = Path.Combine(staging, sub);
                        if (RegularDirectory(dir)) Directory.Delete(dir);
                    }
                    Directory.Delete(staging);
                }
                throw;
            }
            project.Save(storage);
            project.AddGuides();
            return project;
        }

        public void MakeExtension(string storage) {
            // Only a private copy has a fixed folder. The distributable stays generic.
            string path = Extension(storage);
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            using (var source = new ZipArchive(Asset("portable.mcpb"), ZipArchiveMode.Read))
            using (var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write))
            using (var target = new ZipArchive(file, ZipArchiveMode.Create)) {
                foreach (var member in source.Entries) {
                    using (var input = member.Open())
                    using (var output = target.CreateEntry(member.FullName).Open()) {
                        if (member.FullName != "manifest.json") {
                            input.CopyTo(output);
                            continue;
                        }
                        var manifest = Json.Deserialize<Dictionary<string, object>>(new StreamReader(input).ReadToEnd());
                        var server = (Dictionary<string, object>)manifest["server"];
                        var config = (Dictionary<string, object>)server["mcp_config"];
                        var env = (Dictionary<string, object>)config["env"];
                        env["INSAAT_WORKSPACE"] = Folder;
                        env["ALLOWED_PATHS"] = Folder;
                        env["INSAAT_LANG"] = Language;
                        env["INSAAT_BACKEND"] = "auto";
                        env["INSAAT_SETUP_ID"] = PendingId ?? Id;
                        manifest.Remove("user_config");
                        manifest["description"] = (Language == "tr"
                            ? "Çizim inceleme ve Excel metrajı. Çalışma klasörü • "
                            : "Drawing review and Excel takeoffs. Project folder • ") + Folder;
                        byte[] bytes = Utf8.GetBytes(Json.Serialize(manifest));
                        output.Write(bytes, 0, bytes.Length);
                    }
                }
            }
        }

        // Opaque copy names keep untrusted filenames out of instructions sent to the AI app.
        public string Import(string source) {
            string ext = Path.GetExtension(source).ToLowerInvariant();
            if (ext != ".pdf" && ext != ".dxf" && ext != ".dwg") throw new ArgumentException("DXF, DWG, PDF");
            string dir = Path.Combine(Folder, "Drawings");
            if (!RegularDirectory(Folder) || !RegularDirectory(dir) ||
                (File.GetAttributes(source) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("Choose a regular file and folder.");
            string name = "Plan-" + DateTime.Now.ToString("yyyyMMdd-HHmmss", CultureInfo.InvariantCulture)
                + "-" + Guid.NewGuid().ToString("N").Substring(0, 5) + ext;
            File.Copy(source, Path.Combine(dir, name), false);
            return "Drawings/" + name;
        }

        public string Request(string path, string task) {
            bool tr = Language == "tr";
            string intro = tr ? "CADAIF ile " + path + " dosyasını incele. " :
                "Use CADAIF to inspect " + path + ". ";
            if (path.EndsWith(".dwg")) intro += tr ?
                "Yalnızca CADAIF araçlarını kullan. DWG açılamazsa başka yol deneme, benden DXF iste. " :
                "Use only CADAIF tools. If the DWG can't be opened, don't try another way. Ask me for a DXF. ";
            if (task == "pdf") return intro + (tr ?
                "İlk sayfayı göster. Revizyonları ve işaretli notları listele. Dosyayı değiştirme." :
                "Show page 1 and list revision notes and markups. Leave the file unchanged.");
            if (task == "review") return intro + (tr ?
                "Planı göster. Birimleri, açık mahal sınırlarını, çift çizgileri ve ölçüleri kontrol et. Dosyayı değiştirme." :
                "Show the plan. Check units, open room boundaries, duplicate lines and dimensions. Leave the file unchanged.");
            return intro + (tr ?
                "Çizim birimlerini kontrol et. Kapalı mahal sayısını ve toplam net alanı m² olarak ver. Planı göster ve metrajı Takeoffs klasöründe yeni bir Excel dosyasına ve tıklanabilir .html raporuna aktar. Tarama alanlarını ayrı tut. Çizimi değiştirme." :
                "Check units. Count the closed room boundaries and report total net area in m². Show the plan and export quantities to a new Excel file and a clickable .html report under Takeoffs. Keep hatch areas separate. Leave the drawing unchanged.");
        }
    }
}
