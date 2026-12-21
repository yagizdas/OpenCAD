using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("CADAIF")]
[assembly: System.Reflection.AssemblyDescription("Drawing review and quantity takeoffs for Claude and ChatGPT")]
[assembly: System.Reflection.AssemblyVersion("1.4.0.0")]

namespace Insaat {
    sealed class App : Form {
        readonly Guide guide = new Guide();
        readonly string storage = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"InsaatCAD","Guide");
        readonly string roaming = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
        readonly Timer poll = new Timer { Interval=1250 };
        readonly ToolTip tip = new ToolTip();
        readonly Color ink=Color.FromArgb(16,38,59), blue=Color.FromArgb(20,77,114),
            green=Color.FromArgb(8,104,89), sky=Color.FromArgb(235,243,248);
        readonly Panel sidebar = new Panel();
        Project current;
        string view;

        [STAThread]
        static void Main() {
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
            ClientSize=new Size(Guide.Width,Guide.Height);
            BackColor=Color.White;
            sidebar.SetBounds(0,0,Guide.Split,Guide.Height);
            sidebar.BackColor=ink;
            Controls.Add(sidebar);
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
                    CheckVersion();
                    ShowPage("done");
                } else if (current!=null && guide.Verified && current.FinishUpdate(storage,true)) {
                    poll.Stop();
                    CheckVersion();
                    if (view!="work") ShowPage("done");
                }
            };
            ShowPage(current==null?"start":guide.Verified && guide.Outdated?"update":Home());
        }

        // Show an outdated connection first, then a working one.
        Project FirstConnection() {
            Project best=null;
            int rank=0;
            foreach (string client in new[] {"claude","chatgpt"}) {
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
                guide.Notice=step==ChatGpt.Step.Download?guide.T("1 of 3  •  Downloading uv…","1/3  •  uv indiriliyor…"):
                    step==ChatGpt.Step.Install?guide.T("2 of 3  •  Installing Python tools…","2/3  •  Python araçları kuruluyor…"):
                    guide.T("3 of 3  •  Adding CADAIF to ChatGPT…","3/3  •  CADAIF, ChatGPT’ye ekleniyor…");
                ShowPage("gptwork");
            };
            worker.RunWorkerCompleted+=(s,e)=> {
                worker.Dispose();
                if (IsDisposed) return;
                guide.Notice=null;
                if (e.Error==null) {
                    Use(current);
                    ShowPage(guide.Verified && current.PendingId==null?"done":"gptwait");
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
            // The dark side of the window remains a true rendering of the supplied sample.
            foreach (Control parent in new Control[] {this,sidebar})
                for (int i=parent.Controls.Count-1;i>=0;i--)
                    if (parent.Controls[i]!=sidebar) parent.Controls[i].Dispose();
            foreach (var item in guide.Page(view)) {
                bool left=item.X<Guide.Split;
                Control control;
                string style=item.Style;
                if (style=="logo" || style=="plan") {
                    var picture=new PictureBox { SizeMode=PictureBoxSizeMode.Zoom, BackColor=ink };
                    using (var stream=Project.Asset(style=="logo"?"brand.png":guide.Lang+"."+Project.Preview))
                    using (var source=Image.FromStream(stream)) picture.Image=new Bitmap(source);
                    var image=picture.Image;
                    picture.Disposed+=(s,e)=>image.Dispose();
                    control=picture;
                } else if (style=="tick") {
                    var picture=new PictureBox { BackColor=Color.White, Image=Tick(item.W) };
                    var image=picture.Image;
                    picture.Disposed+=(s,e)=>image.Dispose();
                    control=picture;
                } else {
                    float size=style=="title"?29:style=="measure"?23:style=="brand"?22:style=="body"?17:
                        style=="small"||style=="tag"||style=="status"||style=="path"?14:15;
                    var bold=style=="title"||style=="measure"||style=="brand"||style=="tag"||style=="bold"||
                        style=="primary"||style=="picked"||style=="secondary";
                    var font=new Font("Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);
                    if (item.Action.Length>0) {
                        var button=new Button { FlatStyle=FlatStyle.Flat, Cursor=Cursors.Hand,
                            ForeColor=blue, BackColor=Color.White, UseVisualStyleBackColor=false, UseMnemonic=false };
                        button.FlatAppearance.BorderSize=style=="secondary"?1:0;
                        button.FlatAppearance.BorderColor=Color.FromArgb(163,189,207);
                        if (style=="primary"||style=="picked") {
                            button.BackColor=style=="picked"?blue:green;
                            button.ForeColor=Color.White;
                        } else if (style=="light") button.BackColor=sky;
                        button.Click+=(s,e)=>Perform(item.Action);
                        control=button;
                    } else {
                        var label=new Label {TextAlign=ContentAlignment.MiddleLeft, UseMnemonic=false, AutoEllipsis=true,
                            BackColor=left?ink:Color.White,ForeColor=left?Color.White:ink};
                        if (view=="done" && !left) label.TextAlign=ContentAlignment.MiddleCenter;
                        if (style=="tag"||style=="status") label.ForeColor=green;
                        if (style=="small") label.ForeColor=Color.FromArgb(67,94,112);
                        if (style=="muted"||style=="caption") label.ForeColor=Color.FromArgb(171,227,223);
                        if (style=="path") {
                            label.BackColor=sky;
                            label.Padding=new Padding(12,0,12,0);
                            tip.SetToolTip(label,item.Text);
                        }
                        control=label;
                    }
                    control.Font=font;
                    control.Disposed+=(s,e)=>font.Dispose();
                    control.Text=item.Text;
                }
                control.SetBounds(item.X,item.Y,item.W,item.H);
                (left?(Control)sidebar:this).Controls.Add(control);
            }
            if (current!=null && (!guide.Verified || current.PendingId!=null) && next!="lt" && next!="start" && next!="gptwork") poll.Start();
            ResumeLayout();
        }

        Bitmap Tick(int size) {
            var image=new Bitmap(size,size);
            using (var g=Graphics.FromImage(image))
            using (var fill=new SolidBrush(green))
            using (var pen=new Pen(Color.White,size*.09f)) {
                g.SmoothingMode=SmoothingMode.AntiAlias;
                pen.StartCap=pen.EndCap=LineCap.Round;
                pen.LineJoin=LineJoin.Round;
                g.FillEllipse(fill,1,1,size-3,size-3);
                g.DrawLines(pen,new[] {new PointF(size*.28f,size*.52f),new PointF(size*.44f,size*.67f),new PointF(size*.73f,size*.35f)});
            }
            return image;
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
                        using (var picker=new FolderBrowserDialog()) {
                            picker.Description=guide.T("Choose where to create your new drawing folder","Yeni çizim klasörünün yerini seçin");
                            picker.SelectedPath=Path.GetDirectoryName(guide.PathText);
                            if (picker.ShowDialog(this)!=DialogResult.OK) return;
                            guide.PathText=Project.FreeFolder(picker.SelectedPath);
                        }
                        ShowPage("start"); break;
                    case "prepare":
                        Use(Project.Prepare(guide.PathText,guide.Lang,storage));
                        HandOff(); break;
                    case "prepareGpt":
                        Use(Project.Prepare(guide.PathText,guide.Lang,storage,"chatgpt"));
                        ShowPage("gpt"); break;
                    case "connect": Connect(); break;
                    case "other":
                        string client=guide.Gpt?"claude":"chatgpt";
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
                        guide.Outdated=false;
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
                        guide.Notice=guide.T("Working copy • ","Çalışma kopyası • ")+guide.Selection;
                        ShowPage("work"); break;
                    case "review": case "pdf": case "excel":
                        Clipboard.SetText(current.Request(guide.Selection,action));
                        guide.Notice=guide.T("Copied. Open a chat in "+(guide.Gpt?"ChatGPT":"Claude Desktop")+", press Ctrl+V and send when ready.",
                            "Kopyalandı. "+(guide.Gpt?"ChatGPT’de":"Claude Desktop’ta")+" sohbet açın, Ctrl+V ile yapıştırıp hazır olduğunuzda gönderin.");
                        ShowPage("work"); break;
                }
            } catch (Exception ex) {
                var message=action=="prepare"?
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
