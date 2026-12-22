// How everything looks: a studio model of the sample villa in daylight, with a quiet page beside it.
// One description is drawn by Windows and by the preview page.
using System;
using System.Globalization;
using System.Net;
using System.Text;

namespace Insaat {
    public abstract class Ink {
        public const int None=-1;
        public abstract void Box(float x, float y, float w, float h, float r, int fill, int line=None, float width=1);
        // One stroke through a list of x, y pairs.
        public abstract void Stroke(float[] points, int color, float width);
        // One of the pictures in the model folder.
        public abstract void Photo(string name, float x, float y, float w, float h, float alpha=1);
        // Align: 0 left, 1 center, 2 right. Text is centered vertically unless it starts at the top.
        public abstract void Text(string text, float x, float y, float w, float h, float size, bool strong,
            int color, int align=0, bool top=false, bool wrap=true, bool underline=false);
        public void Dot(float x, float y, float r, int fill) { Box(x-r,y-r,r*2,r*2,r,fill); }
    }

    // How far setup is. At counts the building pictures and Sun the daylight pictures.
    public struct Progress {
        public int Done;
        public float At, Sun;
        public string Folder, Connect, Ready, Version;
    }

    public static class Look {
        public const int Paper=0xE9EDEB, Card=0xFFFFFF, Dark=0x15211C, Soft=0x3C4A44, Quiet=0x56645E, Line=0xC6CFCA,
            Green=0x1F4D3D, Bright=0x2C6A54, Deep=0x143629, Tint=0xD6E3DC, Track=0xCBD5D0, Oak=0xC08F55;

        // The building pictures run from a flat plan to the finished villa. The sun moves over the half-built one.
        public const int Half=12, Last=38, Suns=13;
        const float PhotoTop=130, PhotoHeight=360;

        // Room around a boxed control for the outline that shows keyboard focus.
        public const int Over=4;
        static readonly string[] Boxed={"primary","secondary","choice","field","wait","notice","picked","plain"};
        static readonly string[] Bare={"title","body","label","small","tick","link","linkRight","linkCenter"};
        public static bool IsBoxed(string style) { return Array.IndexOf(Boxed,style)>=0; }
        public static bool Known(string style) { return IsBoxed(style) || Array.IndexOf(Bare,style)>=0; }

        // Draw one element with its corner at 0, 0.
        public static void Draw(Ink ink, string style, string text, float w, float h, bool hot=false, bool down=false, bool focus=false) {
            const float o=Over+.5f; // Outlines sit on whole pixels
            float iw=w-Over*2-1, ih=h-Over*2-1;
            switch (style) {
                case "title": ink.Text(text,0,0,w,h,32,true,Dark,0,false,false); break;
                case "body": ink.Text(text,0,0,w,h,16,false,Soft,0,true); break;
                case "label": ink.Text(text,0,0,w,h,15,true,Dark); break;
                case "small": ink.Text(text,0,0,w,h,14,false,Quiet,0,true); break;
                case "field":
                    ink.Box(o,o,iw,ih,8,Card,Line);
                    Folder(ink,Over+16,h/2-7);
                    ink.Text(text,Over+44,0,iw-56,h,15,false,Dark,0,false,false);
                    break;
                case "wait":
                    ink.Box(o,o,iw,ih,8,Card,Line);
                    ink.Dot(Over+21,h/2,5,Oak);
                    ink.Text(text,Over+40,0,iw-54,h,15,false,Dark);
                    break;
                case "notice":
                    if (String.IsNullOrEmpty(text)) break;
                    ink.Box(Over,Over,iw+1,ih+1,8,Tint);
                    ink.Text(text,Over+16,0,iw-32,h,14,false,Dark);
                    break;
                case "tick":
                    ink.Dot(w/2,h/2,w/2-1,Green);
                    ink.Stroke(new[] {w*.31f,h*.52f,w*.45f,h*.65f,w*.70f,h*.38f},Card,3.4f);
                    break;
                case "picked": case "plain":
                    bool on=style=="picked";
                    if (on||hot) ink.Box(o,o,iw,ih,8,on?Card:Tint,on?Line:Ink.None);
                    ink.Text(text,0,0,w,h,14,true,on?Dark:Quiet,1,false,false);
                    break;
                case "primary":
                    ink.Box(Over,Over,iw+1,ih+1,8,down?Deep:hot?Bright:Green);
                    ink.Text(text,Over+6,0,iw-12,h,16,true,Card,1);
                    break;
                case "secondary":
                    ink.Box(o,o,iw,ih,8,down?Tint:Card,hot||down?Green:Line);
                    ink.Text(text,Over+6,0,iw-12,h,16,true,Dark,1);
                    break;
                case "choice": // An app's name, then what connecting it involves. Both apps look the same.
                    string[] lines=text.Split('\n');
                    ink.Box(o,o,iw,ih,12,down?Tint:Card,hot||down?Green:Line,hot?1.6f:1);
                    ink.Text(lines[0],Over+20,h/2-28,w-70,30,21,true,Dark,0,false,false);
                    ink.Text(lines[1],Over+20,h/2+4,w-66,22,14,false,Quiet,0,true);
                    float x=w-Over-(hot?22:25), y=h/2;
                    ink.Stroke(new[] {x-5,y-7,x+2,y,x-5,y+7},Green,2.2f);
                    break;
                case "link": case "linkRight": case "linkCenter":
                    ink.Text(text,0,0,w,h,15,true,down?Deep:hot?Bright:Green,style=="link"?0:style=="linkRight"?2:1,false,false,hot);
                    break;
            }
            if (focus) ink.Box(1.5f,1.5f,w-3,h-3,style=="choice"?14:10,Ink.None,Bright,2);
        }

        static void Folder(Ink ink, float x, float y) {
            ink.Stroke(new[] {x,y+13,x,y+1,x+6,y+1,x+8,y+4,x+17,y+4,x+17,y+13,x,y+13},Green,1.6f);
        }

        // The left side: the model and how far setup is.
        public static void Scene(Ink ink, float w, float h, Progress p) {
            string from="b", to="b";
            float at=p.At;
            if (p.Sun>0) { from=p.Sun<1?"b":"s"; to="s"; at=p.Sun; }
            int low=(int)at;
            float part=at-low;
            ink.Photo(from+(from=="b"&&p.Sun>0?Half:low).ToString("00"),0,PhotoTop,w,PhotoHeight);
            if (part>.01f) ink.Photo(to+(low+1).ToString("00"),0,PhotoTop,w,PhotoHeight,part);

            ink.Text("CADAIF",28,26,200,36,22,true,Dark,0,false,false);
            string[] names={p.Folder,p.Connect,p.Ready};
            const float left=28, gap=8;
            float each=(w-left*2-gap*2)/3;
            for (int i=0;i<3;i++) {
                float x=left+i*(each+gap);
                bool ready=p.Done>i, now=p.Done==i;
                ink.Box(x,512,each,4,2,ready?Green:Track);
                if (now) ink.Box(x,512,each/2,4,2,Oak);
                ink.Text(names[i],x,523,each,22,14,ready||now,ready||now?Dark:Quiet,0,false,false);
            }
            ink.Text(p.Version,left,556,200,20,13,false,Quiet,0,false,false);
        }
    }

    // The same drawing calls as a web image, so that a build can be reviewed without Windows.
    public sealed class SvgInk : Ink {
        readonly StringBuilder code=new StringBuilder();
        static string N(float v) { return v.ToString("0.##",CultureInfo.InvariantCulture); }
        static string C(int color) { return color==None?"none":"#"+color.ToString("x6"); }

        public void Begin(float x, float y) { code.Append("<g transform=\"translate("+N(x)+" "+N(y)+")\">"); }
        public void End() { code.Append("</g>"); }
        public override string ToString() { return code.ToString(); }

        public override void Box(float x, float y, float w, float h, float r, int fill, int line=None, float width=1) {
            code.Append("<rect x=\""+N(x)+"\" y=\""+N(y)+"\" width=\""+N(w)+"\" height=\""+N(h)+"\" rx=\""+N(r)+
                "\" fill=\""+C(fill)+"\" stroke=\""+C(line)+"\" stroke-width=\""+N(width)+"\"/>");
        }
        public override void Stroke(float[] points, int color, float width) {
            code.Append("<polyline fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke=\""+C(color)+"\" stroke-width=\""+N(width)+"\" points=\"");
            for (int i=0;i<points.Length;i++) code.Append(N(points[i])).Append(i%2==0?',':' ');
            code.Append("\"/>");
        }
        // The page around it holds each picture once, under its name.
        public override void Photo(string name, float x, float y, float w, float h, float alpha=1) {
            code.Append("<use href=\"#"+name+"\" x=\""+N(x)+"\" y=\""+N(y)+"\" opacity=\""+N(alpha)+"\"/>");
        }
        public override void Text(string text, float x, float y, float w, float h, float size, bool strong,
            int color, int align=0, bool top=false, bool wrap=true, bool underline=false) {
            code.Append("<foreignObject x=\""+N(x)+"\" y=\""+N(y)+"\" width=\""+N(w)+"\" height=\""+N(h)+
                "\"><div xmlns=\"http://www.w3.org/1999/xhtml\" class=\"t"+(strong?" s":"")+(top?" top":"")+(wrap?"":" one")+"\" style=\"font-size:"+N(size)+
                "px;color:"+C(color)+";text-align:"+(align==0?"left":align==1?"center":"right")+
                "\"><span>"+WebUtility.HtmlEncode(text??"")+"</span></div></foreignObject>");
        }
    }
}
