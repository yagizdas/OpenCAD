// How everything looks: a building site on a small planet, in charcoal on paper.
// Colour arrives only when setup is finished. One description is drawn by Windows and by the preview page.
using System;
using System.Globalization;
using System.Net;
using System.Text;

namespace Insaat {
    public abstract class Ink {
        public const int None=-1;
        public abstract void Paper(float w, float h, int top, int bottom);
        public abstract void Box(float x, float y, float w, float h, float r, int fill, int line=None, float width=1, float alpha=1);
        // One stroke through a list of x, y pairs.
        public abstract void Stroke(float[] points, int color, float width, float alpha=1);
        // Align: 0 left, 1 center, 2 right. Text is centered vertically unless it starts at the top.
        public abstract void Text(string text, float x, float y, float w, float h, float size, bool strong,
            int color, int align=0, bool top=false, bool wrap=true, bool underline=false, bool serif=false);

        public void Dot(float x, float y, float r, int fill, float alpha=1) { Box(x-r,y-r,r*2,r*2,r,fill,None,1,alpha); }

        // The same hand every time: a number from 0 to 1 that depends only on n.
        static float Hand(int n) {
            unchecked {
                uint k=(uint)n*2654435761u;
                k^=k>>15; k*=2246822519u; k^=k>>13;
                return (k&0xFFFF)/65535f;
            }
        }

        // A charcoal line is never quite straight, and goes over itself.
        public void Line(float x, float y, float x2, float y2, int color, float width, int seed=0, float alpha=.92f) {
            float dx=x2-x, dy=y2-y, length=(float)Math.Sqrt(dx*dx+dy*dy);
            if (length<.1f) return;
            int steps=Math.Max(2,(int)(length/11)+1);
            float loose=Math.Min(1.1f,.25f+length/90);
            seed=seed*7919+(int)(x*3+y*5+x2*7+y2*11);
            for (int pass=0;pass<2;pass++) {
                var points=new float[(steps+1)*2];
                float bow=(Hand(seed+pass*31)-.5f)*loose*1.6f, slip=pass==0?0:(Hand(seed+77)-.5f)*width*.9f;
                for (int i=0;i<=steps;i++) {
                    float t=i/(float)steps, off=(Hand(seed+pass*97+i*13)-.5f)*loose+bow*4*t*(1-t)+slip;
                    points[i*2]=x+dx*t-dy/length*off;
                    points[i*2+1]=y+dy*t+dx/length*off;
                }
                Stroke(points,color,pass==0?width:width*.7f,pass==0?alpha:alpha*.45f);
            }
        }

        public void Ring(float x, float y, float r, int color, float width, int seed=0, float alpha=.92f) {
            int steps=Math.Max(16,Math.Min(110,(int)(r*.9f)));
            for (int pass=0;pass<2;pass++) {
                int count=steps+steps/12;
                var points=new float[(count+1)*2];
                float start=Hand(seed+pass*5)*6.28f;
                for (int i=0;i<=count;i++) {
                    double a=start+i*Math.PI*2/steps;
                    float wobble=r+(Hand(seed*31+pass*211+i*17)-.5f)*Math.Min(1.7f,.5f+r*.02f)+pass*.5f;
                    points[i*2]=x+wobble*(float)Math.Cos(a);
                    points[i*2+1]=y+wobble*(float)Math.Sin(a);
                }
                Stroke(points,color,pass==0?width:width*.7f,pass==0?alpha:alpha*.45f);
            }
        }

        // Fill a disc by rubbing back and forth, so the paper shows through.
        public void Scribble(float x, float y, float r, int color, float width, float gap, float tilt, int seed=0, float alpha=.9f) {
            int rows=(int)(r*2/gap);
            var points=new float[(rows+1)*4];
            float c=(float)Math.Cos(tilt), s=(float)Math.Sin(tilt);
            for (int i=0;i<=rows;i++) {
                float v=-r+i*gap, reach=(float)Math.Sqrt(Math.Max(0,r*r-v*v));
                for (int side=0;side<2;side++) {
                    float u=((i+side)%2==0?-1:1)*(reach-Hand(seed+i*7+side*3)*Math.Min(5,r*.12f));
                    float up=v+(Hand(seed+i*11+side)-.5f)*gap;
                    points[i*4+side*2]=x+u*c-up*s;
                    points[i*4+side*2+1]=y+u*s+up*c;
                }
            }
            Stroke(points,color,width,alpha);
        }
    }

    // How far setup is. Lift runs from 0, the moon on the ground, to 1, the moon in the sky.
    public struct Progress {
        public int Done, Hand;
        public float Lift, Swing;
        public string Folder, Connect, Ready, Version;
    }

    public static class Look {
        public const int PaperTop=0xECE7DA, PaperLow=0xDFD8C5, Light=0xF7F3E9, Coal=0x22211E, Soft=0x35332E, Quiet=0x565247,
            Blue=0x1D588F, Sky=0x86B4DB, Haze=0xC5D9E8;

        // Room around a boxed control for the lines that run past its corners.
        public const int Over=4;
        static readonly string[] Boxed={"primary","secondary","choice","field","wait","notice"};
        static readonly string[] Bare={"title","body","label","small","tick","picked","plain","link","linkRight","linkCenter"};
        public static bool IsBoxed(string style) { return Array.IndexOf(Boxed,style)>=0; }
        public static bool Known(string style) { return IsBoxed(style) || Array.IndexOf(Bare,style)>=0; }

        // Draw one element with its corner at 0, 0.
        public static void Draw(Ink ink, string style, string text, float w, float h, bool hot=false, bool down=false, bool focus=false) {
            float iw=w-Over*2, ih=h-Over*2;
            switch (style) {
                case "title": ink.Text(text,0,0,w,h,35,false,Coal,0,false,false,false,true); break;
                case "body": ink.Text(text,0,0,w,h,16,false,Soft,0,true); break;
                case "label": ink.Text(text,0,0,w,h,15,true,Coal); break;
                case "small": ink.Text(text,0,0,w,h,14,false,Quiet,0,true); break;
                case "field":
                    ink.Box(Over,Over,iw,ih,0,Light,Ink.None,1,.75f);
                    Frame(ink,w,h,1,.6f);
                    Folder(ink,Over+15,h/2-7);
                    ink.Text(text,Over+44,0,iw-56,h,15,false,Coal,0,false,false);
                    break;
                case "wait":
                    ink.Box(Over,Over,iw,ih,0,Light,Ink.None,1,.7f);
                    ink.Text(text,Over+16,0,iw-32,h,15,false,Coal);
                    break;
                case "notice":
                    if (String.IsNullOrEmpty(text)) break;
                    ink.Box(Over,Over,iw,ih,0,Haze);
                    ink.Text(text,Over+14,0,iw-28,h,14,false,Coal);
                    break;
                case "tick":
                    ink.Dot(w/2,h/2,w/2-2,Sky);
                    ink.Ring(w/2,h/2,w/2-2,Coal,1.6f,3);
                    ink.Line(w*.28f,h*.53f,w*.44f,h*.68f,Coal,3.4f,1);
                    ink.Line(w*.44f,h*.68f,w*.74f,h*.33f,Coal,3.4f,2);
                    break;
                case "picked": case "plain":
                    bool on=style=="picked";
                    ink.Text(text,0,0,w,h-4,15,true,on||hot?Coal:Quiet,1,false,false);
                    if (on) ink.Line(w/2-25,h-5,w/2+25,h-6,Blue,2.6f,4);
                    break;
                case "primary":
                    ink.Box(Over,Over,iw,ih,0,down?Coal:hot?Blue:Coal,Ink.None,1,.96f);
                    Frame(ink,w,h,2,1,hot&&!down?Blue:Coal);
                    ink.Text(text,Over+6,0,iw-12,h,16,true,Light,1);
                    break;
                case "secondary":
                    if (hot||down) ink.Box(Over,Over,iw,ih,0,down?Sky:Haze);
                    Frame(ink,w,h,1.3f,.9f);
                    ink.Text(text,Over+6,0,iw-12,h,16,true,Coal,1);
                    break;
                case "choice": // An app's name, then what connecting it involves. Both apps look the same.
                    string[] lines=text.Split('\n');
                    ink.Box(Over,Over,iw,ih,0,down?Sky:hot?Haze:Light,Ink.None,1,hot||down?1:.75f);
                    Frame(ink,w,h,1.7f,.95f);
                    ink.Text(lines[0],12,h/2-30,w-24,34,25,false,Coal,1,false,false,false,true);
                    ink.Text(lines[1],12,h/2+7,w-24,22,14,false,Soft,1,true);
                    break;
                case "link": case "linkRight": case "linkCenter":
                    ink.Text(text,0,0,w,h,15,true,down?Coal:Blue,style=="link"?0:style=="linkRight"?2:1,false,false,hot);
                    break;
            }
            if (focus) ink.Box(1.5f,1.5f,w-3,h-3,2,Ink.None,Blue,2.5f);
        }

        // Lines run a little past the corner, as on a drawing board.
        static void Frame(Ink ink, float w, float h, float width, float alpha, int color=Coal) {
            float a=Over+.5f, r=w-Over-.5f, b=h-Over-.5f;
            ink.Line(.5f,a,w-.5f,a,color,width,1,alpha);
            ink.Line(.5f,b,w-.5f,b,color,width,2,alpha);
            ink.Line(a,.5f,a,h-.5f,color,width,3,alpha);
            ink.Line(r,.5f,r,h-.5f,color,width,4,alpha);
        }

        static void Folder(Ink ink, float x, float y) {
            float[] at={0,13,0,1,6,1,8,4,17,4,17,13,0,13};
            for (int i=0;i+3<at.Length;i+=2) ink.Line(x+at[i],y+at[i+1],x+at[i+2],y+at[i+3],Blue,1.5f,i);
        }

        // The planet, the crane and where its hook runs. Everything else is measured from these.
        const float PlanetX=165, PlanetY=705, PlanetR=240, Mast=170, Jib=150, Hook=262, MoonR=36;
        static float Surface(float x) { return PlanetY-(float)Math.Sqrt(PlanetR*PlanetR-(x-PlanetX)*(x-PlanetX)); }

        // Stars stay in the margins, where they can't be mistaken for punctuation.
        static readonly float[] Stars={34,96,2.4f, 78,214,1.6f, 26,268,2, 212,62,2, 318,52,1.7f, 338,206,2.2f, 30,392,1.6f, 324,366,1.8f,
            208,250,1.5f, 140,78,1.5f, 404,14,1.7f, 548,12,2.1f, 690,16,1.5f, 902,96,2, 908,248,1.6f, 899,402,2.2f, 906,520,1.7f,
            846,582,2, 706,588,1.6f, 520,586,1.8f, 342,462,1.7f, 16,164,1.5f};

        // Everything that never moves. It fills the whole window behind the text.
        public static void Backdrop(Ink ink, float w, float h) {
            ink.Paper(w,h,PaperTop,PaperLow);
            // An old star chart: orbits, with degree marks along one of them.
            for (int i=0;i<9;i++) ink.Ring(PlanetX,PlanetY,PlanetR+80+i*88,Coal,1,i,i%4==1?.17f:.09f);
            float orbit=PlanetR+80+88;
            for (int i=0;i<=72;i++) {
                double a=-Math.PI+i*Math.PI/72;
                float reach=orbit+(i%6==0?11:5), c=(float)Math.Cos(a), s=(float)Math.Sin(a);
                ink.Line(PlanetX+orbit*c,PlanetY+orbit*s,PlanetX+reach*c,PlanetY+reach*s,Coal,1,i,.28f);
            }
            for (int i=0;i<Stars.Length;i+=3) {
                ink.Dot(Stars[i],Stars[i+1],Stars[i+2]*.8f,Coal,.75f);
                ink.Scribble(Stars[i],Stars[i+1],Stars[i+2],Coal,.9f,1.1f,-.2f,i,.8f);
            }
            ink.Dot(PlanetX,PlanetY,PlanetR-1,Coal,.86f);
            ink.Scribble(PlanetX,PlanetY,PlanetR,Coal,3,4.4f,-.16f,5,.85f);
            ink.Scribble(PlanetX,PlanetY,PlanetR-7,PaperLow,.8f,13,-.13f,9,.13f);
            ink.Ring(PlanetX,PlanetY,PlanetR,Coal,2.6f,2);
            Crane(ink);
            ink.Text("CADAIF",28,24,240,36,27,false,Coal,0,false,false,false,true);
        }

        static void Crane(Ink ink) {
            float l=Mast-7, r=Mast+7, foot=Surface(Mast)+2, end=326, back=96;
            for (float y=Jib+4;y<foot-6;y+=20) {
                float next=Math.Min(y+20,foot);
                ink.Line(l,y,r,next,Coal,1.1f,1);
                ink.Line(r,y,l,next,Coal,1.1f,2);
            }
            ink.Line(l,Jib,l,foot,Coal,2.3f,1);
            ink.Line(r,Jib,r,foot,Coal,2.3f,2);
            // Tower head, tie bars and the counterweight
            ink.Line(l,Jib,Mast,Jib-42,Coal,2.2f);
            ink.Line(r,Jib,Mast,Jib-42,Coal,2.2f);
            ink.Line(Mast,Jib-42,Mast+104,Jib-11,Coal,1.2f);
            ink.Line(Mast,Jib-42,back+6,Jib,Coal,1.2f);
            for (float x=r;x<end-1;x+=14) {
                ink.Line(x,Jib,Math.Min(x+7,end),Jib-11,Coal,1.1f);
                ink.Line(Math.Min(x+7,end),Jib-11,Math.Min(x+14,end),Jib,Coal,1.1f);
            }
            ink.Line(r,Jib-11,end-6,Jib-11,Coal,1.5f);
            ink.Line(back,Jib,end,Jib,Coal,2.7f);
            Rub(ink,back,Jib+1,20,22,2,1);
            Rub(ink,r+1,Jib+2,15,17,2,2);
        }

        // A small block, rubbed in.
        static void Rub(Ink ink, float x, float y, float w, float h, float gap, int seed) {
            ink.Box(x,y,w,h,0,Coal,Ink.None,1,.72f);
            for (float d=1;d<h;d+=gap+1) ink.Line(x-1,y+d,x+w+1,y+d-1,Coal,gap,seed+(int)d,.7f);
        }

        // The part that changes: the tower, the moon on its cable and the three steps.
        public static void Scene(Ink ink, float w, float h, Progress p) {
            Tower(ink,p);
            int hand=p.Hand;
            float rest=Surface(Hook)-MoonR-1, drop=rest+(238-rest)*p.Lift-Jib;
            float mx=Hook+drop*(float)Math.Sin(p.Swing), my=Jib+drop*(float)Math.Cos(p.Swing);
            float open=p.Done>2?Math.Max(0,(p.Lift-.45f)/.55f):0;
            if (open>0) { // The sky opens behind the moon
                float r=78*open;
                ink.Dot(Hook,238,r,Sky);
                ink.Scribble(Hook,238,r+2,Sky,4,6,-.5f,hand,.8f);
                ink.Scribble(Hook+r*.2f,238+r*.45f,r*.4f,Light,2.4f,4.4f,-.05f,4,.55f*open);
                ink.Scribble(Hook-r*.5f,238-r*.4f,r*.24f,Light,2.2f,4.2f,-.05f,8,.5f*open);
            }
            Rub(ink,Hook-8,Jib+1,16,5,2,3);
            if (p.Done>0) {
                float ux=(mx-Hook)/drop, uy=(my-Jib)/drop, hx=mx-ux*(MoonR+22), hy=my-uy*(MoonR+22);
                ink.Line(Hook,Jib+6,hx,hy,Coal,1.4f,hand);
                ink.Line(hx,hy,mx-MoonR*.72f,my-MoonR*.69f,Coal,1.2f,hand);
                ink.Line(hx,hy,mx+MoonR*.72f,my-MoonR*.69f,Coal,1.2f,hand);
                ink.Dot(hx,hy,3.2f,Coal);
            } else {
                ink.Line(Hook,Jib+6,Hook,Jib+58,Coal,1.4f,hand);
                ink.Dot(Hook,Jib+60,3.4f,Coal);
            }
            ink.Dot(mx,my,MoonR,Light);
            ink.Scribble(mx-12,my-9,8,Coal,1,2.6f,-.6f,hand,.55f);
            ink.Scribble(mx+13,my+3,5.5f,Coal,1,2.4f,-.6f,hand+1,.5f);
            ink.Scribble(mx-5,my+17,6.5f,Coal,1,2.6f,-.6f,hand+2,.5f);
            ink.Scribble(mx+9,my-20,3.5f,Coal,1,2,-.6f,hand+3,.5f);
            ink.Ring(mx,my,MoonR,Coal,2,hand);

            string[] names={p.Folder,p.Connect,p.Ready};
            for (int i=0;i<3;i++) {
                float x=68+i*97, y=533;
                bool ready=p.Done>i, now=p.Done==i;
                if (i<2) ink.Line(x+13,y,x+84,y,Light,1.1f,i,p.Done>i?.9f:.45f);
                if (ready) {
                    ink.Dot(x,y,9,Light);
                    ink.Line(x-4,y,x-1,y+3.6f,Coal,2,1);
                    ink.Line(x-1,y+3.6f,x+4.8f,y-3.8f,Coal,2,2);
                } else {
                    ink.Ring(x,y,8.5f,Light,now?2:1.1f,i,now?1:.6f);
                    if (now) ink.Dot(x,y,3,Light);
                }
                ink.Text(names[i],x-48,547,96,20,14,ready||now,ready||now?Light:PaperLow,1,false,false);
            }
            ink.Text(p.Version,0,574,330,18,12.5f,false,PaperLow,1,false,false);
        }

        static void Tower(Ink ink, Progress p) {
            const float x=52, w=66, floor=21;
            const int floors=6;
            float ground=Surface(x+w)+2;
            int built=p.Done==0?0:3+(int)(3*(p.Done>2?p.Lift:0)+.02f);
            // Piles reach down into the planet.
            for (int i=0;i<4;i++) ink.Line(x+6+i*18,ground+4,x+6+i*18,ground+36,PaperLow,1.6f,i,.6f);
            Rub(ink,x-6,ground-4,w+12,8,2,1);
            ground-=4;
            for (int i=0;i<floors;i++) {
                float y=ground-(i+1)*floor;
                if (i>=built) { // Still only a plan
                    for (float d=0;d<w;d+=9) ink.Line(x+d,y,x+Math.Min(d+5,w),y,Coal,1,i,.55f);
                    for (float d=0;d<floor;d+=7) {
                        ink.Line(x,y+d,x,y+d+4,Coal,1,i,.55f);
                        ink.Line(x+w,y+d,x+w,y+d+4,Coal,1,i,.55f);
                    }
                    continue;
                }
                ink.Box(x,y,w,floor,0,Light);
                for (int k=0;k<3;k++) {
                    float at=x+8+k*18;
                    if (p.Done>2 && p.Lift*floors>i+.3f*k) {
                        ink.Box(at,y+5,14,11,0,Sky);
                        ink.Line(at,y+16,at+14,y+16,Coal,1,k);
                        ink.Line(at,y+5,at+14,y+5,Coal,1,k);
                        ink.Line(at,y+5,at,y+16,Coal,1,k);
                        ink.Line(at+14,y+5,at+14,y+16,Coal,1,k);
                    } else Rub(ink,at,y+5,14,11,2,k+i*3);
                }
                ink.Line(x,y,x,y+floor,Coal,1.6f,p.Hand+i);
                ink.Line(x+w,y,x+w,y+floor,Coal,1.6f,p.Hand+i);
                ink.Line(x-4,y,x+w+4,y,Coal,2,p.Hand+i);
            }
            if (p.Done>2 && p.Lift>.97f) { // Topped out
                float roof=ground-floors*floor, pole=x+w/2;
                ink.Line(pole,roof,pole,roof-28,Coal,1.6f);
                for (float d=0;d<13;d+=1.5f) ink.Line(pole+1,roof-27+d,pole+1+19*(1-Math.Abs(d-6)/7),roof-27+d,Blue,1.5f,(int)d);
            }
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

        static string A(float alpha) { return alpha<1?" opacity=\""+N(alpha)+"\"":""; }
        public override void Paper(float w, float h, int top, int bottom) {
            string size="\" width=\""+N(w)+"\" height=\""+N(h)+"\"";
            code.Append("<defs><linearGradient id=\"paper\" x2=\"0\" y2=\"1\"><stop stop-color=\""+C(top)+
                "\"/><stop offset=\"1\" stop-color=\""+C(bottom)+"\"/></linearGradient><filter id=\"grain\"><feTurbulence type=\"fractalNoise\" "+
                "baseFrequency=\".85\" numOctaves=\"2\"/><feColorMatrix values=\"0 0 0 0 .13 0 0 0 0 .13 0 0 0 0 .11 0 0 0 .5 -.19\"/></filter></defs>"+
                "<rect fill=\"url(#paper)"+size+"/><rect filter=\"url(#grain)"+size+"/>");
        }
        public override void Box(float x, float y, float w, float h, float r, int fill, int line=None, float width=1, float alpha=1) {
            code.Append("<rect x=\""+N(x)+"\" y=\""+N(y)+"\" width=\""+N(w)+"\" height=\""+N(h)+"\" rx=\""+N(r)+
                "\" fill=\""+C(fill)+"\" stroke=\""+C(line)+"\" stroke-width=\""+N(width)+"\""+A(alpha)+"/>");
        }
        public override void Stroke(float[] points, int color, float width, float alpha=1) {
            code.Append("<polyline fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke=\""+C(color)+"\" stroke-width=\""+N(width)+"\""+A(alpha)+" points=\"");
            for (int i=0;i<points.Length;i++) code.Append(points[i].ToString("0.#",CultureInfo.InvariantCulture)).Append(i%2==0?',':' ');
            code.Append("\"/>");
        }
        public override void Text(string text, float x, float y, float w, float h, float size, bool strong,
            int color, int align=0, bool top=false, bool wrap=true, bool underline=false, bool serif=false) {
            code.Append("<foreignObject x=\""+N(x)+"\" y=\""+N(y)+"\" width=\""+N(w)+"\" height=\""+N(h)+
                "\"><div xmlns=\"http://www.w3.org/1999/xhtml\" class=\"t"+(serif?" serif":strong?" s":"")+(top?" top":"")+(wrap?"":" one")+"\" style=\"font-size:"+N(size)+
                "px;color:"+C(color)+";text-align:"+(align==0?"left":align==1?"center":"right")+
                "\"><span>"+WebUtility.HtmlEncode(text??"")+"</span></div></foreignObject>");
        }
    }
}
