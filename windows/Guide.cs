using System.Collections.Generic;

namespace Insaat {
    // All coordinates are logical pixels. This layout also drives the off-device review fixture.
    public sealed class Item {
        public string Style, Text, Action;
        public int X, Y, W, H;
        public Item(string style, string text, int x, int y, int w, int h, string action) {
            Style=style; Text=text; X=x; Y=y; W=w; H=h; Action=action;
        }
    }

    public sealed class Guide {
        public const int Width=904, Height=578, Split=354;
        public string Lang, PathText, Selection, Original, Notice, Version="", Latest="";
        public bool Verified, Outdated, Gpt;
        readonly List<Item> items = new List<Item>();
        public string T(string en, string tr) { return Lang=="tr" ? tr : en; }

        string Ai { get { return Gpt?"ChatGPT":"Claude"; } }
        string To { get { return Gpt?"ChatGPT’ye":"Claude’a"; } }

        void Add(string style, string text, int x, int y, int w, int h, string action="") {
            items.Add(new Item(style,text,x,y,w,h,action));
        }
        void Right(string type, string text, int y, int h, string action="") {
            Add(type,text,394,y,470,h,action);
        }

        public List<Item> Page(string view) {
            items.Clear();
            Add("logo","",25,28,44,44);
            Add("brand","CADAIF",78,25,244,48);
            Add("plan",Lang,7,112,340,255);
            Add("caption",T("Garden Villa  /  A-101","Bahçe Evi  /  A-101"),29,388,303,30);
            Add("measure",T("4 rooms    ·    83.60 m²","4 oda    ·    83,60 m²"),29,420,310,36);
            Add("muted",T("Sample floor plan and Excel takeoff included.",
                "Örnek kat planı ve Excel metrajı hazır."),29,461,296,62);

            if (view == "start") {
                Add("tag",T("Setup","Kurulum"),394,29,270,36);
                Add(Lang=="en"?"picked":"light","English",680,30,88,35,"en");
                Add(Lang=="tr"?"picked":"light","Türkçe",770,30,94,35,"tr");
                Right("title",T("Your first takeoff","İlk metrajınız"),94,60);
                Right("body",T("Start with a sample villa. We’ll prepare the drawing, its Excel quantities and the connection to your AI app.",
                    "Örnek bir villayla başlayın. Çizimi, Excel metrajını ve yapay zekâ bağlantısını sizin için hazırlayalım."),157,76);
                Add("bold",T("New drawing folder","Yeni çizim klasörü"),394,258,290,29);
                Add("link",T("Change folder","Klasörü değiştir"),691,250,173,42,"pick");
                Right("path",PathText,297,44);
                Right("small",T("Your AI app can edit files here, and copy drawings you name from Downloads, Desktop or Documents. Setup needs internet.",
                    "Yapay zekâ buradaki dosyaları düzenler, adını verdiğiniz çizimleri İndirilenler, Masaüstü ve Belgeler’den kopyalar. Kurulumda internet gerekir."),352,64);
                Add("primary",T("Set up with Claude","Claude ile kur"),394,438,229,52,"prepare");
                Add("secondary",T("ChatGPT (beta)","ChatGPT (beta)"),635,438,229,52,"prepareGpt");
                Add("link",T("Get Claude Desktop","Claude Desktop’ı indir"),394,499,229,44,"download");
                Add("link",T("Get ChatGPT","ChatGPT’yi indir"),635,499,229,44,"downloadGpt");
            } else if (view == "gpt") {
                Add("tag",T("ChatGPT desktop app  •  Beta","ChatGPT masaüstü uygulaması  •  Beta"),394,29,290,36);
                Add("link",T("Use Claude","Claude’u kullan"),700,27,164,42,"other");
                Right("title",T("Connect ChatGPT","ChatGPT’yi bağlayın"),86,58);
                Right("body",T("CADAIF will download its Python tools and add itself to the MCP servers in ChatGPT’s settings.",
                    "CADAIF, Python araçlarını indirip ChatGPT ayarlarındaki MCP sunucularına kendini ekler."),154,70);
                Right("body",T("Your other ChatGPT settings stay the same. A backup is saved next to the settings file.",
                    "Diğer ChatGPT ayarlarınız değişmez. Ayar dosyasının yanına bir yedek kaydedilir."),230,70);
                Right("primary",T("Download and connect","İndir ve bağla"),326,52,"connect");
                Right("status",Notice??"",386,60);
                Right("small",T("Downloads uv from GitHub, then Python and its packages. This needs internet and can take a few minutes. ChatGPT in the browser can’t use local tools.",
                    "GitHub’dan uv, ardından Python ve paketleri indirilir. İnternet gerekir ve birkaç dakika sürebilir. Tarayıcıdaki ChatGPT yerel araçları kullanamaz."),462,84);
            } else if (view == "gptwork") {
                Right("tag","ChatGPT  •  Beta",29,36);
                Right("title",T("Getting things ready","Hazırlanıyor"),86,58);
                Right("body",T("This can take a few minutes the first time. Keep this window open.",
                    "İlk seferde birkaç dakika sürebilir. Bu pencereyi açık bırakın."),154,70);
                Right("path",Notice??"",256,47);
            } else if (view == "gptwait") {
                Right("tag",T("Added to ChatGPT’s settings","ChatGPT ayarlarına eklendi"),29,36);
                Right("title",T("Restart ChatGPT","ChatGPT’yi yeniden açın"),86,58);
                Right("body",T("Quit ChatGPT completely and open it again. Then start a new chat in Work or Codex. Keep this window open.",
                    "ChatGPT’yi tamamen kapatıp yeniden açın. Work veya Codex’te yeni bir sohbet başlatın. Bu pencere açık kalsın."),154,88);
                Right("path",T("Waiting for ChatGPT to find the drawing tools…","ChatGPT’nin çizim araçlarını bulması bekleniyor…"),256,47);
                Right("secondary",T("Still waiting? Show help","Hâlâ bekliyor mu? Yardımı aç"),334,49,"help");
                if (Verified) Right("link",T("Later","Daha sonra"),396,44,"later");
                Right("small",T("Closing the window may leave ChatGPT running. Check for its icon near the clock and quit it there.",
                    "Pencereyi kapatmak ChatGPT’yi durdurmayabilir. Saatin yanındaki simgesinden çıkış yapın."),462,60);
            } else if (view == "gpthelp") {
                Add("link",T("Back","Geri"),394,23,100,42,"back");
                Add("link",T("Change setup","Kurulumu değiştir"),510,23,180,42,"change");
                Add("link","AutoCAD LT",700,23,164,42,"lt");
                Right("title",T("ChatGPT help","ChatGPT yardımı"),74,56);
                Right("body",T("1. In the ChatGPT desktop app, open Settings → MCP servers. Check that cadaif is listed and turned on.",
                    "1. ChatGPT masaüstü uygulamasında Settings → MCP servers bölümünü açın. cadaif listede ve açık olmalı."),135,76);
                Right("body",T("2. If it’s missing, connect again and restart ChatGPT. Local tools may not work in normal Chat, so use Work or Codex.",
                    "2. Listede yoksa yeniden bağlayıp ChatGPT’yi yeniden açın. Normal sohbette çalışmayabilir. Work veya Codex kullanın."),213,89);
                Right("primary",T("Connect again","Yeniden bağla"),312,47,"connect");
                Right("status",Notice??"",364,40);
                Add("light",T("Show settings file","Ayar dosyasını göster"),394,411,225,43,"showConfig");
                Add("light",T("Get ChatGPT","ChatGPT’yi indir"),633,411,231,43,"downloadGpt");
                Right("small",T("If your company manages ChatGPT, ask your administrator whether local MCP servers are allowed.",
                    "ChatGPT’yi şirketiniz yönetiyorsa yerel MCP sunucularına izin verilip verilmediğini yöneticinize sorun."),474,77);
            } else if (view == "install") {
                Add("tag",T("Drawing folder prepared","Çizim klasörü hazır"),394,29,290,36);
                Add("link",T("Use ChatGPT","ChatGPT’yi kullan"),700,27,164,42,"other");
                Right("title",T("Finish in Claude","Claude’da tamamlayın"),86,58);
                Right("body",T("Choose Install in Claude Desktop and approve CADAIF. Keep this window open while Claude prepares the tools.",
                    "Claude Desktop’ta Yükle’yi seçip CADAIF’a izin verin. Claude araçları hazırlarken bu pencereyi açık bırakın."),154,88);
                Right("path",T("Waiting for Claude to find the drawing tools…",
                    "Claude’un çizim araçlarını bulması bekleniyor…"),256,47);
                Right("primary",T("Open the extension again","Uzantıyı tekrar aç"),334,49,"extension");
                Right("secondary",T("Nothing opened? Show install steps","Pencere açılmadı mı? Kurulum adımları"),396,46,"help");
                Right("link",T("Already installed? Try the sample","Zaten kurulu mu? Örneği deneyin"),452,40,"work");
                Right("small",T("If this takes a while, start a new chat in Claude. Reopen this app any time to work with your own drawings.",
                    "Uzun sürerse Claude’da yeni bir sohbet açın. Kendi çizimlerinizle çalışmak için bu uygulamayı tekrar açın."),493,71);
            } else if (view == "update") {
                Add("link",T("Setup help","Kurulum yardımı"),689,27,175,42,"help");
                Right("title",T("Update available","Güncelleme var"),94,58);
                Right("body",T("New CAD tools are ready for "+Ai+". Your project folder and drawings stay as they are.",
                    Ai+" için yeni çizim araçları hazır. Proje klasörünüz ve çizimleriniz olduğu gibi kalır."),160,80);
                Right("path",T("Version ","Sürüm ")+Version+"  →  "+Latest,256,47);
                Right("primary",T("Update in "+Ai,Gpt?"ChatGPT’de güncelle":"Claude’da güncelle"),334,52,"update");
                Right("link",T("Later","Daha sonra"),396,44,"later");
            } else if (view == "updating") {
                Right("tag",T("Update ready","Güncelleme hazır"),29,36);
                Right("title",T("Approve the update","Güncellemeyi onaylayın"),86,58);
                Right("body",T("Approve CADAIF in Claude Desktop, then start a new chat. This page changes when Claude loads the new version.",
                    "Claude Desktop’ta CADAIF’a izin verin, sonra yeni bir sohbet açın. Claude yeni sürümü yükleyince bu sayfa değişir."),154,88);
                Right("path",T("Waiting for version ","Beklenen sürüm: ")+Latest+"…",256,47);
                Right("primary",T("Open the update again","Güncellemeyi tekrar aç"),334,49,"update");
                Right("secondary",T("Nothing opened? Show install steps","Pencere açılmadı mı? Kurulum adımları"),396,46,"help");
                Right("link",T("Later","Daha sonra"),452,40,"later");
                Right("small",T("Still waiting? Restart Claude Desktop. If Claude kept the old version, remove it under Extensions and try again.",
                    "Hâlâ bekliyor mu? Claude Desktop’ı yeniden başlatın. Eski sürüm kaldıysa Uzantılar’dan kaldırıp tekrar deneyin."),500,66);
            } else if (view == "done") {
                if (Outdated) Add("link",T("Update available","Güncelleme var"),394,27,180,42,"update");
                else Add("small",T("Version ","Sürüm ")+Version,394,27,180,42);
                Add("link",T("Setup help","Kurulum yardımı"),689,27,175,42,"help");
                Add("tick","",569,84,120,120);
                Right("title",T("You’re all set","Her şey hazır"),222,50);
                Right("body",T(Ai+" is connected. You can now ask it to work on your projects.",
                    Ai+" bağlandı. Artık projeleriniz üzerinde çalışmasını isteyebilirsiniz."),276,60);
                Right("small",T("Attach a drawing in chat, or keep it in this folder","Çizimi sohbete ekleyin veya bu klasöre koyun"),350,28);
                Right("path",PathText,382,44);
                Add("primary",T("Open project folder","Proje klasörünü aç"),394,446,229,49,"folder");
                Add("secondary",T("Add a drawing or PDF","Çizim veya PDF ekle"),635,446,229,49,"import");
                Right("small",T("You can close this app. You only need "+(Gpt?"ChatGPT":"Claude Desktop")+" from now on.",
                    "Bu uygulamayı kapatabilirsiniz. Artık yalnızca "+(Gpt?"ChatGPT":"Claude Desktop")+" yeterli."),498,32);
                Right("link",Gpt?T("Connect Claude too","Claude’u da bağla"):T("Connect ChatGPT too (beta)","ChatGPT’yi de bağla (beta)"),532,38,"other");
            } else if (view == "lt") {
                Right("link",T("Back to help","Yardıma dön"),23,42,"help");
                Right("title",T("AutoCAD LT 2024+","AutoCAD LT 2024+"),74,56);
                Right("body",T("Optional for live line and circle edits on Windows. Skip this for Excel, PDF and saved DXF work.",
                    "Windows’ta açık çizime çizgi ve daire eklemek için isteğe bağlıdır. Excel, PDF ve DXF dosyaları için gerekmez."),134,77);
                Right("body",T("Close AutoCAD first. This adds a startup plug-in for your Windows account. CAD security settings stay unchanged.",
                    "Önce AutoCAD’i kapatın. Windows hesabınıza başlangıç eklentisi eklenir. CAD güvenlik ayarları korunur."),208,85);
                Right("primary",T("Add AutoCAD LT plug-in","AutoCAD LT eklentisini kur"),307,47,"register");
                Right("status",Notice??"",357,52);
                Right("body",T("Restart LT. Open a saved DWG copy in Model, type INSAAT and press Enter. Press Esc to stop and check the changes before saving.",
                    "LT’yi yeniden açın. Kaydedilmiş DWG kopyasını Model’de açın. INSAAT yazıp Enter’a basın. Esc ile durdurup kaydetmeden önce kontrol edin."),411,95);
                Right("link",T("Command missing? Show the file for APPLOAD","Komut yok mu? APPLOAD dosyasını göster"),516,42,"worker");
            } else if (view == "help") {
                Add("link",T("Back","Geri"),394,23,100,42,"back");
                Add("link",T("Change setup","Kurulumu değiştir"),510,23,180,42,"change");
                Add("link","AutoCAD LT",700,23,164,42,"lt");
                Right("title",T("Install from settings","Ayarlardan yükleyin"),74,56);
                Right("body",T("1. In Claude Desktop, open Settings → Desktop app. Next to Extensions, select Manage.",
                    "1. Claude Desktop’ta Ayarlar → Masaüstü uygulaması bölümünü açın. Uzantılar yanında Yönet’i seçin."),135,76);
                Right("body",T("2. Open Advanced settings → Install Extension. Copy the file path below and paste it into the file picker.",
                    "2. Gelişmiş ayarlar → Uzantı yükle’yi açın. Aşağıdaki düğmeyle dosya yolunu kopyalayıp dosya seçiciye yapıştırın."),213,89);
                Right("primary",T("Copy extension file path","Uzantı yolunu kopyala"),312,47,"copyInstaller");
                Right("status",Notice??"",364,40);
                Add("light",T("Show installer","Dosyayı göster"),394,411,225,43,"showInstaller");
                Add("light",T("Get Claude Desktop","Claude Desktop’ı indir"),633,411,231,43,"download");
                Right("small",T("If your company blocks extensions, ask your Claude administrator. Keep Windows security settings enabled.",
                    "Şirketiniz uzantılara izin vermiyorsa Claude yöneticinize danışın. Windows güvenlik ayarlarını değiştirmeyin."),474,77);
            } else {
                Add("tag",Verified ? T("12 tools detected during setup","Kurulumda 12 araç bulundu") : T("Connection unconfirmed","Bağlantı doğrulanmadı"),394,30,300,38);
                Add("link",T("Setup help","Kurulum yardımı"),689,27,175,42,"help");
                bool sample = Selection==Project.Sample;
                bool pdf = Selection.EndsWith(".pdf");
                Right("title",sample ? T("Try the sample villa","Örnek villayı deneyin") :
                    T("Review a copy","Kopyayı inceleyin"),80,56);
                Right("body",sample ?
                    T("Copy a request below and paste it into "+Ai+". Check the result against the four rooms on the plan.",
                      "Aşağıdan bir istek kopyalayıp "+To+" yapıştırın. Sonucu plandaki dört odayla karşılaştırın.") :
                    T("Your original stays in place. Copy a request below and paste it into "+Ai+" to review the project copy.",
                      "Asıl dosyanız yerinde kalır. Aşağıdan bir istek kopyalayıp "+To+" yapıştırarak kopyayı inceleyin."),142,73);
                Right("path",Original,228,42);
                if (pdf) {
                    Right("primary",T("Copy PDF review request","PDF inceleme isteğini kopyala"),286,48,"pdf");
                } else {
                    Add("primary",T("Copy Excel request","Excel isteğini kopyala"),394,286,237,48,"excel");
                    Add("secondary",T("Copy plan check","Kontrol isteğini kopyala"),644,286,220,48,"review");
                }
                Right("status",Notice??"",340,58);
                Right("secondary",T("Choose my own drawing or PDF","Kendi çizimimi veya PDF’imi seç"),408,46,"import");
                Add("link",T("Project folder","Proje klasörü"),394,461,146,42,"folder");
                Add("link",T("Excel results","Metrajlar"),545,461,140,42,"results");
                if (Verified) Add("link",T("Back","Geri"),690,461,174,42,"back");
                else Add("link",sample?T("Sample Excel","Örnek Excel"):T("Back to sample","Örneğe dön"),
                    690,461,174,42,sample?"book":"sample");
                Right("small",T("Confirm drawing units before ordering materials. DWG files need ODA File Converter or AutoCAD. DXF is safest.",
                    "Sipariş vermeden önce çizim birimlerini doğrulayın. DWG için ODA File Converter veya AutoCAD gerekir. En güvenlisi DXF."),508,58);
            }
            return items;
        }
    }
}
