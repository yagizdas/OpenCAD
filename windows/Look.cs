// How every element looks. One description is drawn by Windows and by the preview page.
using System;
using System.Globalization;
using System.Net;
using System.Text;

namespace Insaat {
    public abstract class Ink {
        public const int None=-1;
        public abstract void Box(float x, float y, float w, float h, float r, int fill, int line=None, float width=1);
        public abstract void Line(float x, float y, float x2, float y2, int color, float width, bool round=false);
        public abstract void Arc(float cx, float cy, float r, float start, float sweep, int color, float width);
        // Align: 0 left, 1 center, 2 right. Text is centered vertically unless it starts at the top.
        public abstract void Text(string text, float x, float y, float w, float h, float size, bool strong,
            int color, int align=0, bool top=false, bool wrap=true, bool underline=false);
    }

    // What the setup plan on the left shows. Door runs from 0, closed, to 1, open.
    public struct Progress {
        public int Done;
        public float Door;
        public string Folder, Connect, Ready, Version;
    }

    public static class Look {
        public const int Navy=0x0F2A45, Paper=0xFFFFFF, Mint=0x64E3C3, Teal=0x0B6E60, Mist=0xF1F5F8, Edge=0xC3D0DA,
            Quiet=0x4C6275, White=0xEAF7FE, Grid=0x1A3B5A, Room=0x1C4163, Faint=0x4F6E88, Dim=0x9DB6C8,
            Hover=0x1D4468, Press=0x0A1D31, MintPaper=0xE6F8F3;

        static readonly string[] Styles={"title","body","label","small","field","wait","notice","tick","switch","picked","plain",
            "primary","secondary","choice","link","linkRight","linkCenter"};
        public static bool Known(string style) { return Array.IndexOf(Styles,style)>=0; }

        // Draw one element with its corner at 0, 0.
        public static void Draw(Ink ink, string style, string text, float w, float h, bool hot=false, bool down=false, bool focus=false) {
            switch (style) {
                case "title": ink.Text(text,0,0,w,h,30,true,Navy); break;
                case "body": ink.Text(text,0,0,w,h,16,false,Navy,0,true); break;
                case "label": ink.Text(text,0,0,w,h,15,true,Navy); break;
                case "small": ink.Text(text,0,0,w,h,14,false,Quiet,0,true); break;
                case "field":
                    ink.Box(.5f,.5f,w-1,h-1,8,Paper,Edge);
                    Folder(ink,15,h/2-7);
                    ink.Text(text,44,0,w-56,h,15,false,Navy,0,false,false);
                    break;
                case "wait":
                    ink.Box(0,0,w,h,8,Mist);
                    ink.Text(text,16,0,w-32,h,15,false,Navy);
                    break;
                case "notice":
                    if (String.IsNullOrEmpty(text)) break;
                    ink.Box(0,0,w,h,8,MintPaper);
                    ink.Text(text,14,0,w-28,h,14,false,Teal);
                    break;
                case "tick":
                    ink.Box(0,0,w,h,w/2,Mint);
                    ink.Line(w*.29f,h*.52f,w*.44f,h*.66f,Navy,w*.085f,true);
                    ink.Line(w*.44f,h*.66f,w*.72f,h*.36f,Navy,w*.085f,true);
                    break;
                case "switch": ink.Box(0,0,w,h,9,Mist); break;
                case "picked": case "plain":
                    bool on=style=="picked";
                    if (on) ink.Box(.5f,.5f,w-1,h-1,7,Paper,Edge);
                    ink.Text(text,0,0,w,h,14,on,on||hot?Navy:Quiet,1,false,false);
                    break;
                case "primary":
                    ink.Box(0,0,w,h,9,down?Press:hot?Hover:Navy);
                    ink.Text(text,6,0,w-12,h,15,true,Paper,1);
                    break;
                case "secondary":
                    ink.Box(.5f,.5f,w-1,h-1,9,down?Edge:hot?Mist:Paper,Edge);
                    ink.Text(text,6,0,w-12,h,15,true,Navy,1);
                    break;
                case "choice": // An app's name, then what connecting it involves. Both apps look the same.
                    string[] lines=text.Split('\n');
                    ink.Box(.75f,.75f,w-1.5f,h-1.5f,10,down?Edge:hot?Mist:Paper,hot?Teal:Quiet,1.5f);
                    ink.Text(lines[0],8,11,w-16,30,19,true,Navy,1,false,false);
                    ink.Text(lines[1],12,42,w-24,22,13,false,Quiet,1,true);
                    break;
                case "link": case "linkRight": case "linkCenter":
                    ink.Text(text,0,0,w,h,14,true,down?Navy:Teal,style=="link"?0:style=="linkRight"?2:1,false,false,hot);
                    break;
            }
            if (focus) ink.Box(2.5f,2.5f,w-5,h-5,7,Ink.None,style=="primary"?Mint:Teal,2);
        }

        static void Folder(Ink ink, float x, float y) {
            ink.Line(x,y+13,x,y+1,Teal,1.6f,true);
            ink.Line(x,y+1,x+6,y+1,Teal,1.6f,true);
            ink.Line(x+6,y+1,x+8,y+4,Teal,1.6f,true);
            ink.Line(x+8,y+4,x+17,y+4,Teal,1.6f,true);
            ink.Line(x+17,y+4,x+17,y+13,Teal,1.6f,true);
            ink.Line(x+17,y+13,x,y+13,Teal,1.6f,true);
        }

        // The app icon as a setup plan. Rooms fill in as steps finish and the door opens at the end.
        public static void Plan(Ink ink, float w, float h, Progress p) {
            ink.Box(0,0,w,h,16,Navy);
            ink.Text("CADAIF",28,24,w-56,34,21,true,White);
            float size=w-72, x=36, y=(h-size)/2-4, wall=size*.066f, u=size/100;
            for (int i=0;i<=8;i++) {
                float at=size*(.04f+.115f*i);
                ink.Line(x+at,y-22,x+at,y+size+22,Grid,1);
                ink.Line(x-22,y+at,x+size+22,y+at,Grid,1);
            }
            float mid=48.3f*u, cross=49*u, gap=67*u, half=wall/2;
            if (p.Done>0) ink.Box(x,y,mid,cross,0,Room);
            if (p.Done>1) ink.Box(x,y+cross,mid,size-cross,0,Room);
            if (p.Done>2) ink.Box(x+mid,y,size-mid,size,0,Room);
            int later=p.Done>1?White:Faint;
            ink.Line(x+half,y+cross,x+mid,y+cross,p.Done>0?White:Faint,wall);
            ink.Line(x+mid,y+half,x+mid,y+gap,later,wall);
            ink.Line(x+73.4f*u,y+cross,x+size-half,y+cross,later,wall);
            ink.Line(x,y+half,x+size,y+half,White,wall);
            ink.Line(x,y+size-half,x+size,y+size-half,White,wall);
            ink.Line(x+half,y,x+half,y+size,White,wall);
            ink.Line(x+size-half,y,x+size-half,y+size,White,wall);
            float hinge=y+size-wall, reach=hinge-(y+gap);
            double angle=(-90+90*p.Door)*Math.PI/180;
            if (p.Door>.01f) ink.Arc(x+mid,hinge,reach,-90,90*p.Door,Mint,2.5f);
            ink.Line(x+mid,hinge,x+mid+reach*(float)Math.Cos(angle),hinge+reach*(float)Math.Sin(angle),Mint,5);
            float inset=wall+2;
            Name(ink,p.Folder,x+inset,y+wall,mid-inset-half,cross-wall-half,p.Done,0);
            Name(ink,p.Connect,x+inset,y+cross+half,mid-inset-half-2,size-cross-wall-half,p.Done,1);
            Name(ink,p.Ready,x+mid+half,y+wall,size-mid-wall-half,cross-wall-half,p.Done,2);
            ink.Text(p.Version,28,h-50,w-56,26,13,false,Dim);
        }

        static void Name(Ink ink, string text, float x, float y, float w, float h, int done, int step) {
            bool ready=done>step;
            ink.Text(text,x,y+(ready?h/2-2:0),w,ready?24:h,14,done>=step,done>=step?White:Dim,1,false,false);
            if (!ready) return;
            float cx=x+w/2, cy=y+h/2-13;
            ink.Line(cx-7,cy,cx-2,cy+5,Mint,2.6f,true);
            ink.Line(cx-2,cy+5,cx+8,cy-6,Mint,2.6f,true);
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
        public override void Line(float x, float y, float x2, float y2, int color, float width, bool round=false) {
            code.Append("<line x1=\""+N(x)+"\" y1=\""+N(y)+"\" x2=\""+N(x2)+"\" y2=\""+N(y2)+"\" stroke=\""+C(color)+
                "\" stroke-width=\""+N(width)+"\""+(round?" stroke-linecap=\"round\"":"")+"/>");
        }
        public override void Arc(float cx, float cy, float r, float start, float sweep, int color, float width) {
            double a=start*Math.PI/180, b=(start+sweep)*Math.PI/180;
            code.Append("<path fill=\"none\" stroke=\""+C(color)+"\" stroke-width=\""+N(width)+"\" d=\"M"+
                N(cx+r*(float)Math.Cos(a))+" "+N(cy+r*(float)Math.Sin(a))+"A"+N(r)+" "+N(r)+" 0 0 1 "+
                N(cx+r*(float)Math.Cos(b))+" "+N(cy+r*(float)Math.Sin(b))+"\"/>");
        }
        public override void Text(string text, float x, float y, float w, float h, float size, bool strong,
            int color, int align=0, bool top=false, bool wrap=true, bool underline=false) {
            code.Append("<foreignObject x=\""+N(x)+"\" y=\""+N(y)+"\" width=\""+N(w)+"\" height=\""+N(h)+
                "\"><div xmlns=\"http://www.w3.org/1999/xhtml\" class=\"t"+(top?" top":"")+(wrap?"":" one")+"\" style=\"font-size:"+N(size)+
                "px;color:"+C(color)+";font-weight:"+(strong?600:400)+";text-align:"+(align==0?"left":align==1?"center":"right")+
                "\"><span>"+WebUtility.HtmlEncode(text??"")+"</span></div></foreignObject>");
        }
    }
}
