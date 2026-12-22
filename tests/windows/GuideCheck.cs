// Exercise the compiled Windows assembly without a Windows desktop or personal settings.
using System;
using System.IO;
using System.IO.Compression;
using Insaat;

class GuideCheck {
    static void Check(bool value,string message) {
        if (!value) throw new InvalidDataException(message);
    }

    static void SetVersion(string extension,string version) {
        using (var zip=new ZipArchive(File.Open(extension,FileMode.Open,FileAccess.ReadWrite),ZipArchiveMode.Update)) {
            var entry=zip.GetEntry("manifest.json");
            string text;
            using (var reader=new StreamReader(entry.Open())) text=reader.ReadToEnd();
            entry.Delete();
            text=text.Replace("\"version\":\""+Project.Latest()+"\"","\"version\":\""+version+"\"");
            using (var writer=new StreamWriter(zip.CreateEntry("manifest.json").Open())) writer.Write(text);
        }
    }

    static void Receipt(Project p,string id) { File.WriteAllText(Path.Combine(p.Folder,".insaat-"+id+".ready"),"12"); }

    static void CheckUpdate(string root) {
        string storage=Path.Combine(root,"update-preferences"), parent=Path.Combine(root,"update test");
        Directory.CreateDirectory(parent);
        var p=Project.Prepare(Path.Combine(parent,"CADAIF"),"en",storage);
        string first=p.Id, drawing=Path.Combine(p.Folder,"Drawings","mine.dxf");
        File.WriteAllText(drawing,"Keep");
        Receipt(p,first);
        Check(!p.Outdated(storage),"Current version reported as outdated");
        SetVersion(p.Extension(storage),"99.0.0");
        Check(!p.Outdated(storage),"Offered a downgrade");
        File.Delete(p.Extension(storage)); p.MakeExtension(storage);
        SetVersion(p.Extension(storage),"1.1.1");
        Check(p.Outdated(storage) && p.Installed(storage).ToString()=="1.1.1","Old version not detected");
        p.PrepareUpdate(storage);
        string pending=p.PendingId;
        p.PrepareUpdate(storage);
        Check(pending==p.PendingId,"Repeated update made another extension");
        p=Project.Load(storage);
        Check(p.PendingId==pending && p.Id==first && p.Verified() && !p.FinishUpdate(storage,true),
            "Unapproved update replaced the working setup");
        string unpacked=Path.Combine(storage,first,"tools");
        Directory.CreateDirectory(unpacked);
        Receipt(p,pending);
        Check(p.FinishUpdate(storage,true),"Approved update not recognized");
        Check(!Directory.Exists(unpacked),"Old tools were left behind");
        p=Project.Load(storage);
        Check(p.Id==pending && p.PendingId==null && p.Verified() && !p.Outdated(storage) &&
            File.ReadAllText(drawing)=="Keep" && Directory.GetDirectories(parent).Length==1,"Update did not keep the project");
    }

    static void CheckChatGpt(string root) {
        string storage=Path.Combine(root,"gpt-preferences"), parent=Path.Combine(root,"gpt Örnek");
        Directory.CreateDirectory(parent);
        var claude=Project.Prepare(Path.Combine(parent,"CADAIF"),"tr",storage);
        Receipt(claude,claude.Id);
        var gpt=claude.Attach("chatgpt",storage);
        Check(gpt.Id!=claude.Id && gpt.Folder==claude.Folder && !gpt.Verified(),"Second connection is not separate");
        Check(Project.Load(storage).Id==claude.Id && Project.Load(storage,"chatgpt").Id==gpt.Id,"Connections share state");
        string rules=Path.Combine(gpt.Folder,"AGENTS.md"), reviewer=Path.Combine(gpt.Folder,".codex","agents","drawing-reviewer.toml");
        Check(File.Exists(rules) && File.ReadAllText(reviewer).Contains("You cannot edit"),"ChatGPT project files are missing");
        File.WriteAllText(rules,"Our own rules");
        claude.Attach("chatgpt",storage);
        Check(File.ReadAllText(rules)=="Our own rules","Replaced someone's project rules");
        gpt=Project.Load(storage,"chatgpt");
        string tools=Path.Combine(root,"gpt-tools");
        ChatGpt.Extract(gpt.Extension(storage),tools);
        Check(File.Exists(Path.Combine(tools,"src","insaat_autocad_mcp","server.py")),"Tools were not extracted");
        var env=ChatGpt.Settings(gpt.Extension(storage));
        Check((string)env["INSAAT_SETUP_ID"]==gpt.Id && (string)env["INSAAT_WORKSPACE"]==gpt.Folder,"Wrong ChatGPT settings");
        string section=ChatGpt.Section(@"C:\Users\Ayşe\python.exe",tools,env);
        const string before="model = \"x\"\r\n# note\r\n[mcp_servers.other]\r\ncommand = \"a\"\r\n";
        const string after="[mcp_servers.cadaif-two]\r\ncommand = \"b\"\r\nargs = [\r\n  \"z\",\r\n]\r\n";
        string old="[mcp_servers.cadaif]\r\ncommand = \"old\"\r\n[mcp_servers.cadaif.env]\r\nA = \"old\"\r\n";
        string file=Path.Combine(root,"codex","config.toml");
        ChatGpt.WriteConfig(file,section);
        Check(File.ReadAllText(file)==section,"New settings file is wrong");
        File.WriteAllText(file,before+old+after);
        ChatGpt.WriteConfig(file,section);
        string merged=File.ReadAllText(file);
        Check(merged.StartsWith(before+after) && !merged.Contains("old") && merged.EndsWith(section.Replace("\n","\r\n")),
            "Other ChatGPT settings were changed");
        Check(File.ReadAllText(file+".cadaif-backup")==before+old+after,"No settings backup");
        Check(ChatGpt.Merge(merged,section)==merged,"Reconnecting is not stable");
        foreach (string odd in new[] {"mcp_servers = {}\n","mcp_servers.a.command = \"x\"\n"})
            try { ChatGpt.Merge(odd,section); throw new Exception("Unsupported settings accepted"); }
            catch (InvalidDataException) {}
    }

    // The same drawing code as the app, written as an image for review.
    static string Drawing(Guide guide,string page,System.Collections.Generic.List<Item> items) {
        var ink=new SvgInk();
        var progress=guide.Steps(page);
        if (guide.Waiting(page)) { progress.Lift=.13f; progress.Swing=.05f; }
        Look.Scene(ink,Guide.PanelWidth,Guide.Height,progress);
        foreach (var item in items) {
            Check(Look.Known(item.Style),"Unknown style "+item.Style);
            ink.Begin(item.X,item.Y);
            Look.Draw(ink,item.Style,item.Text,item.W,item.H);
            ink.End();
        }
        return ink.ToString();
    }

    static void Main(string[] args) {
        string storage=Path.Combine(args[0],"preferences");
        if (args[1]=="verify") {
            Check(Project.Load(storage).Verified(),"No client discovery receipt");
            return;
        }
        Check(ClaudeDesktop.IsDesktop(@"C:\Program Files\WindowsApps\Claude_2.3.0.0_x64__pzs8sxrjxfjjc\app\Claude.exe") &&
            ClaudeDesktop.IsDesktop(@"C:\Users\A B\AppData\Local\AnthropicClaude\claude.exe"),"Claude Desktop not recognized");
        foreach (string other in new[] {null, @"C:\Users\A\.local\bin\claude.exe",
            @"C:\Users\A\.vscode\extensions\anthropic.claude-code\claude.exe",
            @"C:\Program Files\WindowsApps\Claude_1.0_x64__other\app\claude.exe"})
            Check(!ClaudeDesktop.IsDesktop(other),"Wrong program treated as Claude Desktop");
        string roaming=Path.Combine(args[0],"test-roaming");
        Check(Project.RegisterWorker(roaming),"Worker registration failed");
        Check(!Project.RegisterWorker(roaming),"Existing worker replaced");
        string worker=Project.WorkerFolder(roaming);
        Check(File.Exists(Path.Combine(worker,"PackageContents.xml")) &&
            File.ReadAllText(Path.Combine(worker,"Contents","mcp_dispatch.lsp")).Contains("c:INSAAT"),"Worker incomplete");
        var backdrop=new SvgInk();
        Look.Backdrop(backdrop,Guide.Width,Guide.Height);
        File.WriteAllText(Path.Combine(args[0],"backdrop.svg"),backdrop.ToString());
        CheckUpdate(args[0]);
        CheckChatGpt(args[0]);
        foreach(string lang in new[] {"en","tr"}) {
            string parent=Path.Combine(args[0],lang+" Örnek Proje");
            string taken=Project.FreeFolder(parent);
            Directory.CreateDirectory(taken);
            string original=Path.Combine(taken,"original.dxf");
            File.WriteAllText(original,"Keep this drawing");
            string next=Project.FreeFolder(parent);
            Check(next!=taken,"Reusing old project");
            var p=Project.Prepare(next,lang,storage);
            Check(File.Exists(p.Extension(storage)) && !p.Verified(),"Premature connection status");
            Check(Project.Load(storage).Folder==p.Folder,"Workspace was not remembered");
            foreach(string name in new[] {Project.Sample, Project.Preview, Project.Book})
                Check(new FileInfo(Path.Combine(p.Folder,name)).Length>1000,"Invalid project sample");
            Check(Directory.Exists(Path.Combine(p.Folder,"Takeoffs")),"Missing reports folder");
            string imported=p.Import(original);
            Check(imported!=p.Import(original) && File.ReadAllText(Path.Combine(p.Folder,imported))=="Keep this drawing",
                "Did not make separate working copies");
            Check(File.ReadAllText(original)=="Keep this drawing","Original was changed");
            try { p.Import(p.Extension(storage)); throw new Exception("Invalid import accepted"); }
            catch (ArgumentException) {}
            Check(p.Request(imported,"excel").Contains(imported),"Prompt doesn't name the copy");
            Check(p.Request(Project.Sample,"excel").Contains("Takeoffs"),"Missing Excel destination");
            Check(p.Request("a.pdf","pdf").Contains("a.pdf"),"Missing PDF filename");
            var guide=new Guide { Lang=lang, PathText=@"C:\Users\Demo\Documents\CADAIF", Original=Project.Sample, Selection=Project.Sample };
            foreach (string page in new[]{"start","install","help","lt","done","doneboth","update","updateboth","updating","gpt","gptwork","gptwait","gpthelp","work","pdf"}) {
                if (page=="pdf") guide.Original=guide.Selection="A-104.pdf";
                guide.Latest=Project.Latest().ToString(); guide.Version=page.StartsWith("updat")?"1.6.0":guide.Latest;
                guide.Verified=page.StartsWith("done")||page.StartsWith("updat")||page=="work"||page=="pdf";
                guide.Gpt=page.StartsWith("gpt");
                guide.Other=page=="updateboth"?"old":page=="doneboth"?"ready":"";
                string view=page.Replace("both","");
                guide.Outdated=page.StartsWith("updat");
                guide.Notice=page=="gptwork"?guide.T("2 of 3: Installing Python tools…","2/3: Python araçları kuruluyor…"):
                    page=="help"||page=="gpthelp"||page=="lt"||page=="work"||page=="gpt"?guide.T(
                        "Copied. Open a chat in Claude Desktop, press Ctrl+V and send when ready.",
                        "Kopyalandı. Claude Desktop’ta sohbet açın, Ctrl+V ile yapıştırıp hazır olduğunuzda gönderin."):null;
                var items=guide.Page(view);
                foreach(var element in items) {
                    Check(element.X>=0 && element.X+element.W<=Guide.Width &&
                        element.Y>=0 && element.Y+element.H<=Guide.Height,"Guide item outside the window");
                    foreach (var other in items)
                        if (element!=other && element.Action!="" && other.Action!="")
                            Check(element.X+element.W<=other.X || element.X>=other.X+other.W ||
                                  element.Y+element.H<=other.Y || element.Y>=other.Y+other.H,
                                "Two actions overlap");
                }
                File.WriteAllText(Path.Combine(args[0],lang+"-"+page+".svg"),Drawing(guide,view,items));
            }
        }
        Console.WriteLine("Windows assembly verified for English and Turkish setup, resume, import and request creation.");
    }
}
