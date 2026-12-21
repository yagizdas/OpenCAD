// Exercise the compiled Windows assembly without a Windows desktop or personal settings.
using System;
using System.IO;
using System.Web.Script.Serialization;
using Insaat;

class GuideCheck {
    static void Check(bool value,string message) {
        if (!value) throw new InvalidDataException(message);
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
            var guide=new Guide { Lang=lang, PathText=next, Original=Project.Sample, Selection=Project.Sample };
            var serializer=new JavaScriptSerializer();
            foreach (string page in new[]{"start","install","help","lt","done","work","pdf"}) {
                if (page=="pdf") guide.Original=guide.Selection="A-104.pdf";
                guide.Verified=page=="done"||page=="work"||page=="pdf";
                var items=guide.Page(page);
                foreach(var element in items) {
                    Check(element.X>=0 && element.X+element.W<=Guide.Width &&
                        element.Y>=0 && element.Y+element.H<=Guide.Height,"Guide item outside the window");
                    foreach (var other in items)
                        if (element!=other && element.Action!="" && other.Action!="")
                            Check(element.X+element.W<=other.X || element.X>=other.X+other.W ||
                                  element.Y+element.H<=other.Y || element.Y>=other.Y+other.H,
                                "Two actions overlap");
                }
                File.WriteAllText(Path.Combine(args[0],lang+"-"+page+".json"),serializer.Serialize(items));
            }
        }
        Console.WriteLine("Windows assembly verified for English and Turkish setup, resume, import and request creation.");
    }
}
