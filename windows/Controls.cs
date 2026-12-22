// Windows controls that draw themselves with Look. They stay real labels and buttons for keyboards and screen readers.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace Insaat {
    sealed class GdiInk : Ink {
        readonly Graphics g;
        public GdiInk(Graphics graphics, float scale) {
            g=graphics;
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.PixelOffsetMode=PixelOffsetMode.HighQuality;
            g.TextRenderingHint=TextRenderingHint.ClearTypeGridFit;
            g.ScaleTransform(scale,scale);
        }
        public static Color Color(int rgb) { return System.Drawing.Color.FromArgb(rgb>>16&255,rgb>>8&255,rgb&255); }

        public override void Box(float x, float y, float w, float h, float r, int fill, int line=None, float width=1) {
            r=Math.Min(r,Math.Min(w,h)/2);
            using (var path=new GraphicsPath()) {
                if (r<=0) path.AddRectangle(new RectangleF(x,y,w,h));
                else {
                    float d=r*2;
                    path.AddArc(x,y,d,d,180,90);
                    path.AddArc(x+w-d,y,d,d,270,90);
                    path.AddArc(x+w-d,y+h-d,d,d,0,90);
                    path.AddArc(x,y+h-d,d,d,90,90);
                    path.CloseFigure();
                }
                if (fill!=None) using (var brush=new SolidBrush(Color(fill))) g.FillPath(brush,path);
                if (line!=None) using (var pen=new Pen(Color(line),width)) g.DrawPath(pen,path);
            }
        }
        public override void Line(float x, float y, float x2, float y2, int color, float width, bool round=false) {
            using (var pen=new Pen(Color(color),width)) {
                if (round) pen.StartCap=pen.EndCap=LineCap.Round;
                g.DrawLine(pen,x,y,x2,y2);
            }
        }
        public override void Arc(float cx, float cy, float r, float start, float sweep, int color, float width) {
            using (var pen=new Pen(Color(color),width)) g.DrawArc(pen,cx-r,cy-r,r*2,r*2,start,sweep);
        }
        public override void Text(string text, float x, float y, float w, float h, float size, bool strong,
            int color, int align=0, bool top=false, bool wrap=true, bool underline=false) {
            if (String.IsNullOrEmpty(text)) return;
            using (var font=new Font(strong?"Segoe UI Semibold":"Segoe UI",size,underline?FontStyle.Underline:FontStyle.Regular,GraphicsUnit.Pixel))
            using (var brush=new SolidBrush(Color(color)))
            using (var format=new StringFormat(StringFormat.GenericTypographic)) {
                format.Alignment=align==0?StringAlignment.Near:align==1?StringAlignment.Center:StringAlignment.Far;
                format.LineAlignment=top?StringAlignment.Near:StringAlignment.Center;
                format.Trimming=wrap?StringTrimming.EllipsisWord:StringTrimming.EllipsisPath;
                format.FormatFlags=wrap?0:StringFormatFlags.NoWrap;
                g.DrawString(text,font,brush,new RectangleF(x,y,w,h),format);
            }
        }
    }

    sealed class TextTile : Label {
        readonly string style;
        readonly float scale;
        public TextTile(string style, float scale) {
            this.style=style; this.scale=scale;
            AutoSize=false; UseMnemonic=false;
            BackColor=GdiInk.Color(Look.Paper);
            SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);
        }
        protected override void OnPaint(PaintEventArgs e) {
            Look.Draw(new GdiInk(e.Graphics,scale),style,Text,Width/scale,Height/scale);
        }
    }

    sealed class ActionButton : Button {
        readonly string style;
        readonly float scale;
        bool hot, down;
        public ActionButton(string style, float scale) {
            this.style=style; this.scale=scale;
            Cursor=Cursors.Hand; UseMnemonic=false;
            BackColor=GdiInk.Color(style=="plain"||style=="picked"?Look.Mist:Look.Paper);
            SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);
        }
        protected override void OnMouseEnter(EventArgs e) { hot=true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hot=down=false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { down=e.Button==MouseButtons.Left; Invalidate(); base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { down=false; Invalidate(); base.OnMouseUp(e); }
        protected override void OnPaint(PaintEventArgs e) {
            e.Graphics.Clear(BackColor);
            Look.Draw(new GdiInk(e.Graphics,scale),style,Text,Width/scale,Height/scale,hot,down,Focused && ShowFocusCues);
        }
    }

    // The plan moves only to show a finished step, or that the app is waiting for something.
    sealed class PlanView : Control {
        readonly Timer clock=new Timer { Interval=30 };
        readonly float scale;
        Progress progress;
        bool waiting;
        int ticks;
        public PlanView(float scale) {
            this.scale=scale;
            TabStop=false;
            AccessibleRole=AccessibleRole.Graphic;
            BackColor=GdiInk.Color(Look.Paper);
            SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);
            SetStyle(ControlStyles.Selectable,false);
            clock.Tick+=(s,e)=>Step();
        }
        public void Show(Progress next, bool wait) {
            float door=progress.Door;
            bool still=!SystemInformation.IsMenuAnimationEnabled || SystemInformation.TerminalServerSession;
            progress=next;
            waiting=wait && !still;
            progress.Door=still?next.Done>2?1:0:door;
            AccessibleName=next.Done>2?next.Ready:next.Done>0?next.Connect:next.Folder;
            clock.Enabled=!still;
            Invalidate();
        }
        void Step() {
            float target=progress.Done>2?1:0;
            if (waiting && target==0) {
                ticks++;
                progress.Door=.17f*(1-(float)Math.Cos(ticks*.07));
            } else {
                ticks=0;
                progress.Door+=(target-progress.Door)*.16f;
                if (Math.Abs(target-progress.Door)<.005f) { progress.Door=target; clock.Stop(); }
            }
            Invalidate();
        }
        protected override void OnPaint(PaintEventArgs e) {
            Look.Plan(new GdiInk(e.Graphics,scale),Width/scale,Height/scale,progress);
        }
        protected override void Dispose(bool disposing) {
            if (disposing) clock.Dispose();
            base.Dispose(disposing);
        }
    }

    static class Native {
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
        [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);
        [DllImport("shell32.dll",CharSet=CharSet.Unicode,PreserveSig=false)]
        static extern void SHCreateItemFromParsingName(string path, IntPtr context, ref Guid id, out IShellItem item);

        // Without this, Windows stretches the window like a photo on high-resolution screens.
        public static void SharpText() { SetProcessDPIAware(); }

        // Windows 11 can match the title bar to the page. Earlier versions ignore the request.
        public static void TitleBar(IntPtr window) {
            int color=0xFFFFFF;
            try { DwmSetWindowAttribute(window,35,ref color,4); }
            catch (DllNotFoundException) {}
        }

        // The current Windows folder window. Null when the person cancels.
        public static string PickFolder(IWin32Window owner, string title, string start) {
            var dialog=(IFileOpenDialog)new FileOpenDialog();
            try {
                uint options;
                dialog.GetOptions(out options);
                dialog.SetOptions(options|0x20|0x40); // Folders only, and only real ones.
                dialog.SetTitle(title);
                try {
                    var id=typeof(IShellItem).GUID;
                    IShellItem folder;
                    SHCreateItemFromParsingName(start,IntPtr.Zero,ref id,out folder);
                    dialog.SetFolder(folder);
                } catch (Exception) {} // Start wherever Windows likes when the folder is gone.
                int result=dialog.Show(owner.Handle);
                if (result==unchecked((int)0x800704C7)) return null;
                Marshal.ThrowExceptionForHR(result);
                IShellItem chosen;
                string path;
                dialog.GetResult(out chosen);
                chosen.GetDisplayName(0x80058000,out path);
                return path;
            } finally { Marshal.ReleaseComObject(dialog); }
        }

        [ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")]
        class FileOpenDialog {}

        // Order matters here: it is the order of the functions in Windows.
        [ComImport, Guid("d57c7288-d4ad-4768-be02-9d969532d960"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IFileOpenDialog {
            [PreserveSig] int Show(IntPtr owner);
            void SetFileTypes(uint count, IntPtr types);
            void SetFileTypeIndex(uint index);
            void GetFileTypeIndex(out uint index);
            void Advise(IntPtr events, out uint cookie);
            void Unadvise(uint cookie);
            void SetOptions(uint options);
            void GetOptions(out uint options);
            void SetDefaultFolder(IShellItem folder);
            void SetFolder(IShellItem folder);
            void GetFolder(out IShellItem folder);
            void GetCurrentSelection(out IShellItem item);
            void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string name);
            void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string name);
            void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string title);
            void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string text);
            void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string text);
            void GetResult(out IShellItem item);
        }

        [ComImport, Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IShellItem {
            void BindToHandler(IntPtr context, ref Guid handler, ref Guid id, out IntPtr result);
            void GetParent(out IShellItem parent);
            void GetDisplayName(uint kind, [MarshalAs(UnmanagedType.LPWStr)] out string name);
        }
    }
}
