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
        public const int Width=1000, Height=600;
        // The model, then one column of content beside it.
        public const int PanelWidth=440, Left=464, Column=508, Half=248, Second=724, End=972;
        public string Lang, PathText, Selection, Original, Notice, Version="", Latest="";
        public bool Verified, Outdated, Gpt;
        // The AI app that is not on screen: "" when not connected, "old" when it needs an update, or "ready".
        public string Other="";
        readonly List<Item> items = new List<Item>();
        public string T(string en, string tr) { return Lang=="tr" ? tr : en; }

        string Ai { get { return Gpt?"ChatGPT":"Claude"; } }
        string To { get { return Gpt?"ChatGPT’ye":"Claude’a"; } }
        string OtherAi { get { return Gpt?"Claude":"ChatGPT"; } }
        string UpdateGpt { get { return T("Update ChatGPT","ChatGPT’yi güncelle"); } }
        string UpdateClaude { get { return T("Update Claude","Claude’u güncelle"); } }

        void Add(string style, string text, int x, int y, int w, int h, string action="") {
            int over=Look.IsBoxed(style)?Look.Over:0;
            items.Add(new Item(style,text,x-over,y-over,w+over*2,h+over*2,action));
        }
        void Right(string type, string text, int y, int h, string action="") {
            Add(type,text,Left,y,Column,h,action);
        }
        void Pair(string type, string text, string action, string type2, string text2, string action2, int y, int h) {
            Add(type,text,Left,y,Half,h,action);
            Add(type2,text2,Second,y,Half,h,action2);
        }
        void Top(string left, string leftAction, string right="", string rightAction="") {
            if (left.Length>0) Add("link",left,Left,26,Half,36,leftAction);
            if (right.Length>0) Add("linkRight",right,Second,26,Half,36,rightAction);
        }

        // Which steps are finished.
        public Progress Steps(string view) {
            int done=Verified?3:view=="start"?0:1;
            return new Progress { Done=done, At=done==1?Look.Half:Look.Last, // The first page shows the sample that comes with it
                Folder=T("Folder","Klasör"), Connect=T("Connect","Bağlantı"), Ready=T("Ready","Hazır"),
                Version=T("Version ","Sürüm ")+(Version==""?Latest:Version) };
        }
        public bool Waiting(string view) { return !Verified && (view=="install"||view=="gptwork"||view=="gptwait"); }

        public List<Item> Page(string view) {
            items.Clear();
            if (view == "start") {
                Add(Lang=="en"?"picked":"plain","English",End-172,26,80,34,"en");
                Add(Lang=="tr"?"picked":"plain","Türkçe",End-80,26,80,34,"tr");
                Right("title",T("Set up CADAIF","CADAIF’ı kurun"),92,44);
                Right("body",T("Connect your AI app to your drawings. A sample villa is included, so you can try it straight away.",
                    "Yapay zekâ uygulamanızı çizimlerinize bağlayın. Hemen deneyebilmeniz için örnek bir villa da hazır."),142,52);
                Right("label",T("Project folder","Proje klasörü"),206,24);
                Add("field",PathText,Left,234,392,46);
                Add("secondary",T("Change","Değiştir"),Left+404,234,104,46,"pick");
                Right("small",T("Your AI app can edit files here, and copy drawings you name from Downloads, Desktop or Documents. Setup needs internet.",
                    "Yapay zekâ buradaki dosyaları düzenler, adını verdiğiniz çizimleri İndirilenler, Masaüstü ve Belgeler’den kopyalar. Kurulumda internet gerekir."),290,44);
                Right("label",T("Which AI app do you use?","Hangi yapay zekâ uygulamasını kullanıyorsunuz?"),354,24);
                Pair("choice",T("ChatGPT\nOne download and a restart","ChatGPT\nBir indirme, bir yeniden açma"),"prepareGpt",
                    "choice",T("Claude\nOne approval in the app","Claude\nUygulamada tek onay"),"prepare",386,78);
                Add("link",T("Get ChatGPT","ChatGPT’yi indir"),Left+20,468,Half-40,34,"downloadGpt");
                Add("link",T("Get Claude Desktop","Claude Desktop’ı indir"),Second+20,468,Half-40,34,"download");
                Right("small",T("Use both? Connect one now and add the other at the end.",
                    "İkisini de mi kullanıyorsunuz? Birini şimdi bağlayın, diğerini en sonda ekleyin."),526,40);
            } else if (view == "gpt") {
                Top("","",T("Use Claude instead","Claude’u kullan"),"other");
                Right("title",T("Connect ChatGPT","ChatGPT’yi bağlayın"),92,44);
                Right("body",T("CADAIF will download its Python tools and add itself to the MCP servers in the ChatGPT desktop app’s settings.",
                    "CADAIF, Python araçlarını indirip ChatGPT masaüstü uygulamasının MCP sunucularına kendini ekler."),146,52);
                Right("body",T("Your other ChatGPT settings stay the same. A backup is saved next to the settings file.",
                    "Diğer ChatGPT ayarlarınız değişmez. Ayar dosyasının yanına bir yedek kaydedilir."),212,52);
                Right("primary",T("Download and connect","İndir ve bağla"),292,50,"connect");
                Right("linkCenter",T("Don’t have the desktop app? Get ChatGPT","Masaüstü uygulaması yok mu? ChatGPT’yi indir"),350,36,"downloadGpt");
                Right("notice",Notice??"",398,56);
                Right("small",T("Downloads uv from GitHub, then Python and its packages. This needs internet and can take a few minutes. ChatGPT in the browser can’t use local tools.",
                    "GitHub’dan uv, ardından Python ve paketleri indirilir. İnternet gerekir ve birkaç dakika sürebilir. Tarayıcıdaki ChatGPT yerel araçları kullanamaz."),480,64);
            } else if (view == "gptwork") {
                Right("title",T("Getting things ready","Hazırlanıyor"),92,44);
                Right("body",T("This can take a few minutes the first time. Keep this window open.",
                    "İlk seferde birkaç dakika sürebilir. Bu pencereyi açık bırakın."),146,52);
                Right("wait",Notice??"",222,52);
            } else if (view == "gptwait") {
                Right("title",T("Restart ChatGPT","ChatGPT’yi yeniden açın"),92,44);
                Right("body",T("Quit ChatGPT completely and open it again. Start a new chat in Work or Codex and send the test message. Keep this window open.",
                    "ChatGPT’yi tamamen kapatıp yeniden açın. Work veya Codex’te yeni bir sohbet başlatıp deneme mesajını gönderin. Bu pencere açık kalsın."),146,74);
                Right("wait",Notice??T("Waiting for ChatGPT to find the drawing tools…","ChatGPT’nin çizim araçlarını bulması bekleniyor…"),238,52);
                Right("primary",T("Copy test message","Deneme mesajını kopyala"),314,50,"test");
                Right("secondary",T("Still waiting? Show help","Hâlâ bekliyor mu? Yardımı aç"),376,48,"help");
                if (Verified) Right("linkCenter",T("Later","Daha sonra"),434,36,"later");
                Right("small",T("Closing the window may leave ChatGPT running. Check for its icon near the clock and quit it there.",
                    "Pencereyi kapatmak ChatGPT’yi durdurmayabilir. Saatin yanındaki simgesinden çıkış yapın."),500,44);
            } else if (view == "gpthelp") {
                Top(T("Back","Geri"),"back","AutoCAD LT","lt");
                Right("title",T("ChatGPT help","ChatGPT yardımı"),80,44);
                Right("body",T("1. In the ChatGPT desktop app, open Settings → MCP servers. Check that cadaif is listed and turned on.",
                    "1. ChatGPT masaüstü uygulamasında Settings → MCP servers bölümünü açın. cadaif listede ve açık olmalı."),134,52);
                Right("body",T("2. If it’s missing, connect again and restart ChatGPT. Local tools may not work in normal Chat, so use Work or Codex.",
                    "2. Listede yoksa yeniden bağlayıp ChatGPT’yi yeniden açın. Normal sohbette çalışmayabilir. Work veya Codex kullanın."),198,74);
                Right("primary",T("Connect again","Yeniden bağla"),288,48,"connect");
                Pair("secondary",T("Show settings file","Ayar dosyasını göster"),"showConfig",
                    "secondary",T("Get ChatGPT","ChatGPT’yi indir"),"downloadGpt",348,46);
                Right("notice",Notice??"",406,56);
                Right("small",T("If your company manages ChatGPT, ask your administrator whether local MCP servers are allowed.",
                    "ChatGPT’yi şirketiniz yönetiyorsa yerel MCP sunucularına izin verilip verilmediğini yöneticinize sorun."),474,44);
                Right("link",T("Change setup","Kurulumu değiştir"),532,36,"change");
            } else if (view == "install") {
                Top("","",T("Use ChatGPT instead","ChatGPT’yi kullan"),"other");
                Right("title",T("Finish in Claude","Claude’da tamamlayın"),92,44);
                Right("body",T("Choose Install in Claude Desktop and approve CADAIF. Keep this window open while Claude prepares the tools.",
                    "Claude Desktop’ta Yükle’yi seçip CADAIF’a izin verin. Claude araçları hazırlarken bu pencereyi açık bırakın."),146,74);
                Right("wait",T("Waiting for Claude to find the drawing tools…",
                    "Claude’un çizim araçlarını bulması bekleniyor…"),238,52);
                Right("primary",T("Open the extension again","Uzantıyı tekrar aç"),314,50,"extension");
                Right("secondary",T("Nothing opened? Show install steps","Pencere açılmadı mı? Kurulum adımları"),376,48,"help");
                Right("linkCenter",T("Already installed? Try the sample","Zaten kurulu mu? Örneği deneyin"),434,36,"work");
                Right("small",T("If this takes a while, start a new chat in Claude. Reopen this app any time to work with your own drawings.",
                    "Uzun sürerse Claude’da yeni bir sohbet açın. Kendi çizimlerinizle çalışmak için bu uygulamayı tekrar açın."),500,44);
            } else if (view == "update") {
                Top("","",T("Setup help","Kurulum yardımı"),"help");
                Right("title",T("Update available","Güncelleme var"),92,44);
                bool both=Other=="old";
                Right("body",both?
                    T("New CAD tools are ready for ChatGPT and Claude. Update one, then the other. Your project folder and drawings stay as they are.",
                      "ChatGPT ve Claude için yeni çizim araçları hazır. Birini, sonra diğerini güncelleyin. Proje klasörünüz ve çizimleriniz olduğu gibi kalır."):
                    T("New CAD tools are ready for "+Ai+(Other=="ready"?". "+OtherAi+" is already up to date.":".")+" Your project folder and drawings stay as they are.",
                      Ai+" için yeni çizim araçları hazır."+(Other=="ready"?" "+OtherAi+" zaten güncel.":"")+" Proje klasörünüz ve çizimleriniz olduğu gibi kalır."),146,74);
                Right("wait",T("Version "+Version+" will become "+Latest,"Sürüm "+Version+" yerine "+Latest+" kurulacak"),238,52);
                if (both) Pair("primary",UpdateGpt,"updateGpt","primary",UpdateClaude,"updateClaude",314,50);
                else Right("primary",Gpt?UpdateGpt:UpdateClaude,314,50,"update");
                Right("linkCenter",T("Later","Daha sonra"),376,36,"later");
            } else if (view == "updating") {
                Right("title",T("Approve the update","Güncellemeyi onaylayın"),92,44);
                Right("body",T("Approve CADAIF in Claude Desktop, then start a new chat. This page changes when Claude loads the new version.",
                    "Claude Desktop’ta CADAIF’a izin verin, sonra yeni bir sohbet açın. Claude yeni sürümü yükleyince bu sayfa değişir."),146,74);
                Right("wait",T("Waiting for version ","Beklenen sürüm: ")+Latest+"…",238,52);
                Right("primary",T("Open the update again","Güncellemeyi tekrar aç"),314,50,"update");
                Right("secondary",T("Nothing opened? Show install steps","Pencere açılmadı mı? Kurulum adımları"),376,48,"help");
                Right("linkCenter",T("Later","Daha sonra"),434,36,"later");
                Right("small",T("Still waiting? Restart Claude Desktop. If Claude kept the old version, remove it under Extensions and try again.",
                    "Hâlâ bekliyor mu? Claude Desktop’ı yeniden başlatın. Eski sürüm kaldıysa Uzantılar’dan kaldırıp tekrar deneyin."),500,44);
            } else if (view == "done") {
                Top(Outdated?T("Update available","Güncelleme var"):"","update",T("Setup help","Kurulum yardımı"),"help");
                Add("tick","",Left,84,56,56);
                Right("title",T("You’re all set","Her şey hazır"),156,44);
                bool pair=Other=="ready";
                Right("body",pair?
                    T("ChatGPT and Claude are connected. You can now ask either one to work on your projects.",
                      "ChatGPT ve Claude bağlandı. Artık ikisinden de projeleriniz üzerinde çalışmasını isteyebilirsiniz."):
                    T(Ai+" is connected. You can now ask it to work on your projects.",
                      Ai+" bağlandı. Artık projeleriniz üzerinde çalışmasını isteyebilirsiniz."),208,52);
                Right("label",T("Attach a drawing in chat, or keep it in this folder","Çizimi sohbete ekleyin veya bu klasöre koyun"),282,24);
                Right("field",PathText,312,46);
                Pair("primary",T("Open project folder","Proje klasörünü aç"),"folder",
                    "secondary",T("Add a drawing or PDF","Çizim veya PDF ekle"),"import",382,50);
                string app=Gpt?"ChatGPT":"Claude Desktop";
                Right("small",T("You can close this app. You only need "+(pair?"your AI app":app)+" from now on.",
                    "Bu uygulamayı kapatabilirsiniz. Artık yalnızca "+(pair?"yapay zekâ uygulamanız":app)+" yeterli."),456,44);
                if (Other=="old") Right("link",Gpt?T("Update Claude too","Claude’u da güncelle"):T("Update ChatGPT too","ChatGPT’yi de güncelle"),
                    524,36,Gpt?"updateClaude":"updateGpt");
                else Right("link",pair?T("Show "+OtherAi+" setup",OtherAi+" kurulumunu göster"):
                    Gpt?T("Connect Claude too","Claude’u da bağla"):T("Connect ChatGPT too","ChatGPT’yi de bağla"),524,36,"other");
            } else if (view == "lt") {
                Top(T("Back to help","Yardıma dön"),"help");
                Right("title","AutoCAD LT 2024+",80,44);
                Right("body",T("Optional for live line and circle edits on Windows. Skip this for Excel, PDF and saved DXF work.",
                    "Windows’ta açık çizime çizgi ve daire eklemek için isteğe bağlıdır. Excel, PDF ve DXF dosyaları için gerekmez."),134,52);
                Right("body",T("Close AutoCAD first. This adds a startup plug-in for your Windows account. CAD security settings stay unchanged.",
                    "Önce AutoCAD’i kapatın. Windows hesabınıza başlangıç eklentisi eklenir. CAD güvenlik ayarları korunur."),198,52);
                Right("primary",T("Add AutoCAD LT plug-in","AutoCAD LT eklentisini kur"),270,48,"register");
                Right("notice",Notice??"",330,56);
                Right("body",T("Restart LT. Open a saved DWG copy in Model, type INSAAT and press Enter. Press Esc to stop and check the changes before saving.",
                    "LT’yi yeniden açın. Kaydedilmiş DWG kopyasını Model’de açın. INSAAT yazıp Enter’a basın. Esc ile durdurup kaydetmeden önce kontrol edin."),410,74);
                Right("link",T("Command missing? Show the file for APPLOAD","Komut yok mu? APPLOAD dosyasını göster"),502,36,"worker");
            } else if (view == "help") {
                Top(T("Back","Geri"),"back","AutoCAD LT","lt");
                Right("title",T("Install from settings","Ayarlardan yükleyin"),80,44);
                Right("body",T("1. In Claude Desktop, open Settings → Desktop app. Next to Extensions, select Manage.",
                    "1. Claude Desktop’ta Ayarlar → Masaüstü uygulaması bölümünü açın. Uzantılar yanında Yönet’i seçin."),134,52);
                Right("body",T("2. Open Advanced settings → Install Extension. Copy the file path below and paste it into the file picker.",
                    "2. Gelişmiş ayarlar → Uzantı yükle’yi açın. Aşağıdaki düğmeyle dosya yolunu kopyalayıp dosya seçiciye yapıştırın."),198,74);
                Right("primary",T("Copy extension file path","Uzantı yolunu kopyala"),288,48,"copyInstaller");
                Pair("secondary",T("Show installer","Dosyayı göster"),"showInstaller",
                    "secondary",T("Get Claude Desktop","Claude Desktop’ı indir"),"download",348,46);
                Right("notice",Notice??"",406,56);
                Right("small",T("If your company blocks extensions, ask your Claude administrator. Keep Windows security settings enabled.",
                    "Şirketiniz uzantılara izin vermiyorsa Claude yöneticinize danışın. Windows güvenlik ayarlarını değiştirmeyin."),474,44);
                Right("link",T("Change setup","Kurulumu değiştir"),532,36,"change");
            } else {
                bool sample = Selection==Project.Sample;
                bool pdf = Selection.EndsWith(".pdf");
                Top(Verified?T("Back","Geri"):"","back",T("Setup help","Kurulum yardımı"),"help");
                Right("title",sample ? T("Try the sample villa","Örnek villayı deneyin") :
                    T("Review a copy","Kopyayı inceleyin"),80,44);
                Right("body",sample ?
                    T("Copy a request below and paste it into "+Ai+". The sample has four rooms and 83.60 m² in total.",
                      "Aşağıdan bir istek kopyalayıp "+To+" yapıştırın. Örnekte dört oda ve toplam 83,60 m² var.") :
                    T("Your original stays in place. Copy a request below and paste it into "+Ai+" to review the project copy.",
                      "Asıl dosyanız yerinde kalır. Aşağıdan bir istek kopyalayıp "+To+" yapıştırarak kopyayı inceleyin."),134,52);
                Right("field",Original,206,46);
                if (pdf) Right("primary",T("Copy PDF review request","PDF inceleme isteğini kopyala"),268,50,"pdf");
                else Pair("primary",T("Copy Excel request","Excel isteğini kopyala"),"excel",
                    "secondary",T("Copy plan check","Kontrol isteğini kopyala"),"review",268,50);
                Right("notice",Notice??"",332,56);
                Right("secondary",T("Choose my own drawing or PDF","Kendi çizimimi veya PDF’imi seç"),404,48,"import");
                Add("link",T("Project folder","Proje klasörü"),Left,462,150,36,"folder");
                Add("link",T("Excel results","Metrajlar"),Left+160,462,150,36,"results");
                if (!Verified) Add("linkRight",sample?T("Sample Excel","Örnek Excel"):T("Back to sample","Örneğe dön"),
                    Left+358,462,150,36,sample?"book":"sample");
                Right("small",T("Confirm drawing units before ordering materials. DWG files need ODA File Converter or AutoCAD. DXF is safest.",
                    "Sipariş vermeden önce çizim birimlerini doğrulayın. DWG için ODA File Converter veya AutoCAD gerekir. En güvenlisi DXF."),510,44);
            }
            return items;
        }
    }
}
