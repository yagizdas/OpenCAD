using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("CADAIF")]
[assembly: System.Reflection.AssemblyDescription("Drawing review and quantity takeoffs for ChatGPT and Claude")]
[assembly: System.Reflection.AssemblyVersion("1.7.0.0")]

namespace Insaat {
    sealed class App : Form {
        readonly Guide guide = new Guide();
        readonly string storage = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"InsaatCAD","Guide");
        readonly string roaming = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
        readonly Timer poll = new Timer { Interval=1250 };
        readonly ToolTip tip = new ToolTip();
        readonly float scale;
        readonly PlanView plan;
        Project current;
        string view;

        [STAThread]
        static void Main() {
            Native.SharpText();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try { Application.Run(new App()); }
            catch (Exception ex) {
                MessageBox.Show("Could not start. Check your Documents folder.\nBelgeler klasörünü kontrol edin.\n\n" + ex.Message,
                    "CADAIF",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            }
        }

        App() {
            Text="CADAIF";
            Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            AutoScaleMode=AutoScaleMode.None;
            FormBorderStyle=FormBorderStyle.FixedSingle;
            MaximizeBox=false;
            StartPosition=FormStartPosition.CenterScreen;
            // Follow the display scaling, but always fit on the screen.
            var room=Screen.PrimaryScreen.WorkingArea;
            using (var g=Graphics.FromHwnd(IntPtr.Zero))
                scale=Math.Min(g.DpiX/96f,Math.Min((room.Width-20f)/Guide.Width,(room.Height-60f)/Guide.Height));
            ClientSize=new Size(Px(Guide.Width),Px(Guide.Height));
            BackColor=GdiInk.Color(Look.Paper);
            DoubleBuffered=true;
            plan=new PlanView(scale);
            plan.SetBounds(Px(Guide.PanelEdge),Px(Guide.PanelEdge),Px(Guide.PanelWidth),Px(Guide.Height-2*Guide.PanelEdge));
            Controls.Add(plan);
            guide.Latest=Project.Latest().ToString();
            guide.Lang=CultureInfo.CurrentUICulture.TwoLetterISOLanguageName=="tr"?"tr":"en";
            try { current=FirstConnection(); }
            catch (Exception ex) { MessageBox.Show("Please choose a new project folder.\nLütfen yeni bir proje klasörü seçin.\n"+ex.Message,Text); }
            if (current!=null) {
                guide.Lang=current.Language;
                Use(current);
            } else {
                guide.PathText=Project.FreeFolder(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments));
            }
            UseSample();
            poll.Tick+=(s,e)=> {
                if (current!=null && !guide.Verified && current.Verified()) {
                    guide.Verified=true;
                    poll.Stop();
                    Finished();
                } else if (current!=null && guide.Verified && current.FinishUpdate(storage,true)) {
                    poll.Stop();
                    if (view=="work") CheckVersion();
                    else Finished();
                }
            };
            ShowPage(current==null?"start":guide.Verified && guide.Outdated?"update":Home());
        }

        int Px(float value) { return (int)Math.Round(value*scale); }

        protected override void OnHandleCreated(EventArgs e) {
            base.OnHandleCreated(e);
            Native.TitleBar(Handle);
        }

        // One app is done. Go on to the other when it is connected too and still has old tools.
        void Finished() {
            CheckVersion();
            if (guide.Other=="old") Use(Project.Load(storage,Other()));
            ShowPage(guide.Outdated?"update":"done");
        }

        string Other() { return guide.Gpt?"claude":"chatgpt"; }

        // Show an outdated connection first, then a working one. Between equals, the latest one set up.
        Project FirstConnection() {
            Project best=null;
            int rank=0;
            string[] clients={"chatgpt","claude"};
            Array.Sort(clients,(a,b)=>Project.Changed(storage,b).CompareTo(Project.Changed(storage,a)));
            foreach (string client in clients) {
                var project=Project.Load(storage,client);
                if (project==null) continue;
                project.FinishUpdate(storage,true);
                int score=!project.Verified()?1:project.Outdated(storage)?3:2;
                if (score>rank) { best=project; rank=score; }
            }
            return best;
        }

        void Use(Project project) {
            current=project;
            project.FinishUpdate(storage,true);
            guide.Gpt=project.Client=="chatgpt";
            guide.PathText=project.Folder;
            guide.Verified=project.Verified();
            CheckVersion();
        }

        string Home() {
            if (guide.Verified) return current.PendingId==null?"done":guide.Gpt?"gptwait":"updating";
            return guide.Gpt?"gpt":"install";
        }

        void Connect() {
            if (guide.Verified) current.PrepareUpdate(storage,true);
            else if (current.Outdated(storage)) {
                current.PrepareUpdate(storage);
                current.FinishUpdate(storage,false);
            }
            CheckVersion();
            string extension=current.Extension(storage);
            var worker=new BackgroundWorker { WorkerReportsProgress=true };
            worker.DoWork+=(s,e)=>ChatGpt.Connect(storage,extension,step=>worker.ReportProgress((int)step));
            worker.ProgressChanged+=(s,e)=> {
                if (IsDisposed) return;
                var step=(ChatGpt.Step)e.ProgressPercentage;
                guide.Notice=step==ChatGpt.Step.Download?guide.T("1 of 3: Downloading uv…","1/3: uv indiriliyor…"):
                    step==ChatGpt.Step.Install?guide.T("2 of 3: Installing Python tools…","2/3: Python araçları kuruluyor…"):
                    guide.T("3 of 3: Adding CADAIF to ChatGPT…","3/3: CADAIF, ChatGPT’ye ekleniyor…");
                ShowPage("gptwork");
            };
            worker.RunWorkerCompleted+=(s,e)=> {
                worker.Dispose();
                if (IsDisposed) return;
                guide.Notice=null;
                if (e.Error==null) {
                    Use(current);
                    if (guide.Verified && current.PendingId==null) Finished();
                    else ShowPage("gptwait");
                    return;
                }
                guide.Notice=guide.T("Could not connect. Check your internet connection and try again.",
                    "Bağlanamadı. İnternet bağlantınızı kontrol edip yeniden deneyin.");
                ShowPage(guide.Verified?"gpthelp":"gpt");
                MessageBox.Show(this,guide.Notice+"\n\n"+e.Error.Message,Text,MessageBoxButtons.OK,MessageBoxIcon.Warning);
            };
            ShowPage("gptwork");
            worker.RunWorkerAsync();
        }

        void CheckVersion() {
            var installed=current.Installed(storage);
            guide.Version=installed==null?"?":installed.ToString();
            guide.Latest=Project.Latest().ToString();
            guide.Outdated=current.Outdated(storage);
            var other=Project.Load(storage,Other());
            guide.Other=other==null || !other.Verified()?"":other.Outdated(storage)?"old":"ready";
        }

        void UseSample() {
            guide.Selection=guide.Original=Project.Sample;
            guide.Notice=null;
        }

        void ShowPage(string next) {
            SuspendLayout();
            poll.Stop();
            if (next=="help" && guide.Gpt) next="gpthelp";
            view=next;
            tip.RemoveAll();
            for (int i=Controls.Count-1;i>=0;i--)
                if (Controls[i]!=plan) Controls[i].Dispose();
            plan.Show(guide.Steps(view),guide.Waiting(view));
            Control backdrop=null, main=null;
            int order=0;
            foreach (var item in guide.Page(view)) {
                Control control;
                if (item.Action.Length>0) {
                    control=new ActionButton(item.Style,scale);
                    control.Click+=(s,e)=>Perform(item.Action);
                    if (item.Style=="primary" && main==null) main=control;
                } else control=new TextTile(item.Style,scale);
                control.Text=item.Text;
                if (item.Style=="choice") control.AccessibleName=item.Text.Replace("\n",". ");
                control.TabIndex=order++;
                if (item.Style=="field") tip.SetToolTip(control,item.Text);
                if (item.Style=="switch") backdrop=control;
                control.SetBounds(Px(item.X),Px(item.Y),Px(item.X+item.W)-Px(item.X),Px(item.Y+item.H)-Px(item.Y));
                Controls.Add(control);
            }
            if (backdrop!=null) backdrop.SendToBack();
            ActiveControl=main;
            if (current!=null && (!guide.Verified || current.PendingId!=null) && next!="lt" && next!="start" && next!="gptwork") poll.Start();
            ResumeLayout();
        }

        string PickFolder(string title, string start) {
            try { return Native.PickFolder(this,title,start); }
            catch (Exception) { // An unusual Windows setup. The older window always works.
                using (var picker=new FolderBrowserDialog { Description=title, SelectedPath=start })
                    return picker.ShowDialog(this)==DialogResult.OK?picker.SelectedPath:null;
            }
        }

        static void Open(string path) {
            Process.Start(new ProcessStartInfo(path) { UseShellExecute=true });
        }

        void HandOff() {
            if (guide.Verified) current.PrepareUpdate(storage);
            else if (current.Outdated(storage)) {
                current.PrepareUpdate(storage);
                current.FinishUpdate(storage,false);
            }
            string path=current.Extension(storage);
            CheckVersion();
            string claude=ClaudeDesktop.Find();
            if (claude==null) {
                guide.Notice=guide.T("Claude Desktop wasn’t found. Install and open it, then choose Back and try again.",
                    "Claude Desktop bulunamadı. Kurup açın, sonra Geri’ye basıp yeniden deneyin.");
                ShowPage("help");
                return;
            }
            ShowPage(guide.Verified?"updating":"install");
            try { ClaudeDesktop.Install(claude,path); }
            catch (Win32Exception) {
                guide.Notice=guide.T("Claude didn’t open. Follow the steps above.","Claude açılmadı. Yukarıdaki adımları izleyin.");
                ShowPage("help");
            }
        }

        void Perform(string action) {
            try {
                guide.Notice=null;
                switch (action) {
                    case "en": case "tr": guide.Lang=action; ShowPage("start"); break;
                    case "pick":
                        string parent=PickFolder(guide.T("Choose where to create your project folder","Proje klasörünün yerini seçin"),
                            Path.GetDirectoryName(guide.PathText));
                        if (parent==null) return;
                        guide.PathText=Project.FreeFolder(parent);
                        ShowPage("start"); break;
                    case "prepare":
                        Use(Project.Prepare(guide.PathText,guide.Lang,storage));
                        HandOff(); break;
                    case "prepareGpt":
                        Use(Project.Prepare(guide.PathText,guide.Lang,storage,"chatgpt"));
                        ShowPage("gpt"); break;
                    case "connect": Connect(); break;
                    case "other":
                        string client=Other();
                        Use(Project.Load(storage,client) ?? current.Attach(client,storage));
                        ShowPage(Home()); break;
                    case "showConfig":
                        string settings=Path.GetDirectoryName(ChatGpt.ConfigFile());
                        if (Directory.Exists(settings)) Open(settings);
                        else {
                            guide.Notice=guide.T("No settings file yet. Connect first.","Ayar dosyası henüz yok. Önce bağlayın.");
                            ShowPage("help");
                        }
                        break;
                    case "test":
                        Clipboard.SetText(guide.T("Use CADAIF to run cad_status and tell me whether it is ready.",
                            "CADAIF ile cad_status çalıştır ve hazır olup olmadığını söyle."));
                        guide.Notice=guide.T("Copied. Paste it into a new chat in Work or Codex and send it.",
                            "Kopyalandı. Work veya Codex’te yeni bir sohbete yapıştırıp gönderin.");
                        ShowPage("gptwait"); break;
                    case "updateGpt": case "updateClaude":
                        Use(Project.Load(storage,action=="updateGpt"?"chatgpt":"claude") ?? current);
                        if (guide.Gpt) Connect(); else HandOff();
                        break;
                    case "extension": case "update":
                        if (guide.Gpt) Connect(); else HandOff();
                        break;
                    case "later": ShowPage("done"); break;
                    case "change":
                        if (MessageBox.Show(this,guide.T(
                            "Create a new project and reconnect your AI app? Existing folders and drawings will be kept.",
                            "Yeni bir proje açıp yapay zekâ bağlantısını yeniden kurmak ister misiniz? Mevcut çizimler ve klasörler korunur."),
                            Text,MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes) return;
                        guide.PathText=Project.FreeFolder(Path.GetDirectoryName(current.Folder));
                        guide.Verified=false;
                        current=null;
                        guide.Version="";
                        guide.Outdated=false;
                        guide.Other="";
                        UseSample(); ShowPage("start"); break;
                    case "lt": ShowPage("lt"); break;
                    case "register":
                        guide.Notice=Project.RegisterWorker(roaming)?
                            guide.T("Plug-in files added. Restart AutoCAD LT to test.","Dosyalar eklendi. Denemek için AutoCAD LT’yi yeniden açın."):
                            guide.T("An existing plug-in was left unchanged.","Mevcut eklenti değiştirilmedi.");
                        ShowPage("lt"); break;
                    case "worker":
                        var dir=Path.Combine(Project.WorkerFolder(roaming),"Contents");
                        if (!Directory.Exists(dir)) {
                            guide.Notice=guide.T("Add the plug-in first.","Önce eklentiyi kurun.");
                            ShowPage("lt"); break;
                        }
                        Open(dir);
                        guide.Notice=guide.T("In LT, use APPLOAD and select mcp_dispatch.lsp.",
                            "LT’de APPLOAD ile mcp_dispatch.lsp dosyasını seçin.");
                        ShowPage("lt"); break;
                    case "work": ShowPage("work"); break;
                    case "copyInstaller":
                        if (!File.Exists(current.Extension(storage))) current.MakeExtension(storage);
                        Clipboard.SetText(current.Extension(storage));
                        guide.Notice=guide.T("Copied. Paste into the File name field with Ctrl+V.","Kopyalandı. Dosya adı alanına Ctrl+V ile yapıştırın.");
                        ShowPage("help"); break;
                    case "showInstaller": Open(Path.GetDirectoryName(current.Extension(storage))); break;
                    case "help": ShowPage("help"); break;
                    case "back": ShowPage(Home()); break;
                    case "download": Open("https://claude.com/download"); break;
                    case "downloadGpt": Open("https://chatgpt.com/download"); break;
                    case "folder": Open(current.Folder); break;
                    case "results": Open(Path.Combine(current.Folder,"Takeoffs")); break;
                    case "book": Open(Path.Combine(current.Folder,Project.Book)); break;
                    case "sample": UseSample(); ShowPage("work"); break;
                    case "import":
                        using (var picker=new OpenFileDialog()) {
                            picker.Title=guide.T("Choose a drawing to copy","Kopyalanacak çizimi seçin");
                            picker.Filter="DXF, DWG, PDF|*.dxf;*.dwg;*.pdf";
                            picker.RestoreDirectory=true;
                            if (picker.ShowDialog(this)!=DialogResult.OK) return;
                            guide.Selection=current.Import(picker.FileName);
                            guide.Original=Path.GetFileName(picker.FileName);
                        }
                        guide.Notice=guide.T("Working copy: ","Çalışma kopyası: ")+guide.Selection;
                        ShowPage("work"); break;
                    case "review": case "pdf": case "excel":
                        Clipboard.SetText(current.Request(guide.Selection,action));
                        guide.Notice=guide.T("Copied. Open a chat in "+(guide.Gpt?"ChatGPT":"Claude Desktop")+", press Ctrl+V and send when ready.",
                            "Kopyalandı. "+(guide.Gpt?"ChatGPT’de":"Claude Desktop’ta")+" sohbet açın, Ctrl+V ile yapıştırıp hazır olduğunuzda gönderin.");
                        ShowPage("work"); break;
                }
            } catch (Exception ex) {
                var message=action.StartsWith("prepare")?
                    guide.T("Couldn't prepare this folder. Choose a different local folder.",
                        "Bu klasör hazırlanamadı. Başka bir yerel klasör seçin."):
                    guide.T("Could not finish. Check file access and try again.",
                        "İşlem tamamlanamadı. Dosya erişimini kontrol edip yeniden deneyin.");
                MessageBox.Show(this,message+"\n\n"+ex.Message,Text,MessageBoxButtons.OK,MessageBoxIcon.Warning);
            }
        }

        protected override void Dispose(bool disposing) {
            if (disposing) { ChatGpt.Stop(); poll.Dispose(); tip.Dispose(); }
            base.Dispose(disposing);
        }
    }
}
