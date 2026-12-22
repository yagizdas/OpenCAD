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

        static Color Color(int rgb, float alpha) { return System.Drawing.Color.FromArgb((int)Math.Round(alpha*255),Color(rgb)); }

        public override void Paper(float w, float h, int top, int bottom) {
            using (var brush=new LinearGradientBrush(new RectangleF(0,-1,w,h+2),Color(top),Color(bottom),90f)) g.FillRectangle(brush,0,0,w,h);
            const int tile=192;
            var chance=new Random(7);
            using (var grain=new Bitmap(tile,tile)) {
                for (int y=0;y<tile;y++) for (int x=0;x<tile;x++) {
                    int dark=chance.Next(100);
                    grain.SetPixel(x,y,dark<4?Color(Look.Coal,.13f):dark<62?Color(Look.Coal,chance.Next(1,8)/200f):Color(Look.Light,chance.Next(2,14)/100f));
                }
                var state=g.Save();
                g.ResetTransform();
                using (var brush=new TextureBrush(grain)) g.FillRectangle(brush,g.VisibleClipBounds);
                g.Restore(state);
            }
        }
        public override void Box(float x, float y, float w, float h, float r, int fill, int line=None, float width=1, float alpha=1) {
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
                if (fill!=None) using (var brush=new SolidBrush(Color(fill,alpha))) g.FillPath(brush,path);
                if (line!=None) using (var pen=new Pen(Color(line,alpha),width)) g.DrawPath(pen,path);
            }
        }
        public override void Stroke(float[] points, int color, float width, float alpha=1) {
            var path=new PointF[points.Length/2];
            for (int i=0;i<path.Length;i++) path[i]=new PointF(points[i*2],points[i*2+1]);
            using (var pen=new Pen(Color(color,alpha),width) { StartCap=LineCap.Round, EndCap=LineCap.Round, LineJoin=LineJoin.Round })
                g.DrawLines(pen,path);
        }
        public override void Text(string text, float x, float y, float w, float h, float size, bool strong,
            int color, int align=0, bool top=false, bool wrap=true, bool underline=false, bool serif=false) {
            if (String.IsNullOrEmpty(text)) return;
            using (var font=new Font(serif?"Georgia":strong?"Segoe UI Semibold":"Segoe UI",size,underline?FontStyle.Underline:FontStyle.Regular,GraphicsUnit.Pixel))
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

    // The still part of the scene. Each control repaints its own piece, so it seems transparent.
    static class Sheet {
        static Bitmap image;
        public static void Prepare(Size size, float scale) {
            image=new Bitmap(size.Width,size.Height,System.Drawing.Imaging.PixelFormat.Format32bppPArgb);
            using (var g=Graphics.FromImage(image)) {
                var ink=new GdiInk(g,scale);
                g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
                Look.Backdrop(ink,size.Width/scale,size.Height/scale);
            }
        }
        public static void Paint(Graphics g, Point at, Size size) {
            var state=g.Save();
            g.InterpolationMode=InterpolationMode.NearestNeighbor;
            g.PixelOffsetMode=PixelOffsetMode.Half;
            g.DrawImage(image,new Rectangle(Point.Empty,size),new Rectangle(at,size),GraphicsUnit.Pixel);
            g.Restore(state);
        }
        public static void Paint(Graphics g, Control control) { Paint(g,control.Location,control.Size); }
    }

    sealed class TextTile : Label {
        readonly string style;
        readonly float scale;
        public TextTile(string style, float scale) {
            this.style=style; this.scale=scale;
            AutoSize=false; UseMnemonic=false;
            BackColor=GdiInk.Color(Look.PaperTop);
            SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);
        }
        protected override void OnPaint(PaintEventArgs e) {
            Sheet.Paint(e.Graphics,this);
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
            BackColor=GdiInk.Color(Look.PaperTop);
            SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);
        }
        protected override void OnMouseEnter(EventArgs e) { hot=true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hot=down=false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { down=e.Button==MouseButtons.Left; Invalidate(); base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { down=false; Invalidate(); base.OnMouseUp(e); }
        protected override void OnPaint(PaintEventArgs e) {
            Sheet.Paint(e.Graphics,this);
            Look.Draw(new GdiInk(e.Graphics,scale),style,Text,Width/scale,Height/scale,hot,down,Focused && ShowFocusCues);
        }
    }

    // The crane moves only while the app is waiting, and once more to hang the moon at the end.
    sealed class SceneView : Control {
        readonly Timer clock=new Timer { Interval=30 };
        readonly float scale;
        Progress progress;
        bool waiting;
        int ticks;
        public SceneView(float scale) {
            this.scale=scale;
            TabStop=false;
            AccessibleRole=AccessibleRole.Graphic;
            BackColor=GdiInk.Color(Look.PaperTop);
            SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);
            SetStyle(ControlStyles.Selectable,false);
            clock.Tick+=(s,e)=>Step();
        }
        public void Show(Progress next, bool wait) {
            float lift=progress.Lift, swing=progress.Swing;
            bool still=!SystemInformation.IsMenuAnimationEnabled || SystemInformation.TerminalServerSession;
            progress=next;
            waiting=wait && !still;
            progress.Lift=still?next.Lift:lift;
            progress.Swing=still?0:swing;
            AccessibleName=next.Done>2?next.Ready:next.Done>0?next.Connect:next.Folder;
            clock.Enabled=!still;
            Invalidate();
        }
        void Step() {
            float target=progress.Done>2?1:0;
            if (waiting && target==0) {
                ticks++;
                if (ticks%9==0) progress.Hand=(progress.Hand+1)%4; // Redrawn by hand, a few times a second
                Ease(.07f*(1-(float)Math.Cos(ticks*.035)),.06f*(float)Math.Sin(ticks*.052),.12f);
            } else {
                ticks=0;
                Ease(target,0,.055f);
                if (Math.Abs(target-progress.Lift)<.002f && Math.Abs(progress.Swing)<.002f) {
                    progress.Lift=target; progress.Swing=0;
                    clock.Stop();
                }
            }
            Invalidate();
        }
        void Ease(float lift, float swing, float pace) {
            progress.Lift+=(lift-progress.Lift)*pace;
            progress.Swing+=(swing-progress.Swing)*pace;
        }
        protected override void OnPaint(PaintEventArgs e) {
            Sheet.Paint(e.Graphics,this);
            Look.Scene(new GdiInk(e.Graphics,scale),Width/scale,Height/scale,progress);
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

        // Match the title bar to the paper. Only Windows 11 can, and earlier versions ignore the request.
        public static void TitleBar(IntPtr window) {
            int paper=Bgr(Look.PaperTop), text=Bgr(Look.Coal);
            try {
                DwmSetWindowAttribute(window,35,ref paper,4);
                DwmSetWindowAttribute(window,36,ref text,4);
            } catch (DllNotFoundException) {}
        }
        static int Bgr(int rgb) { return (rgb&255)<<16|rgb&0xFF00|rgb>>16; }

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
