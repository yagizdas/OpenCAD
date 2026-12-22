# Windows · Claude Desktop

1. **Open CADAIF-Windows.exe** and choose English. Click **Set up with Claude**. The app creates a new drawing folder and adds a sample villa. You need internet for the first setup and a Claude Desktop account.
2. **Choose Install in Claude Desktop** and approve CADAIF. Keep the setup window open. If nothing opens, click **Show install steps**. If the app is still waiting after installation, start a new chat in Claude.
3. **Wait for the green tick.** You can then close the app and ask Claude to work on your projects. To test it, ask for an Excel takeoff of sample_villa_plan.dxf. The four rooms should total **83.60 m²**.

Open the app again to choose a drawing or PDF. The app makes a working copy. You control what goes to Claude. Keep original drawings outside the project. You can skip the rest of the pack for this setup.

To update, download and open the new app, then click the update button. Your project folder stays the same.

**ChatGPT (beta)** · Install the ChatGPT desktop app. In CADAIF choose **Set up with ChatGPT (beta)** or **Connect ChatGPT too**, then **Download and connect**. Quit ChatGPT completely, reopen it and use Work or Codex.

## Windows · Türkçe

1. **CADAIF-Windows.exe dosyasını açın.** Türkçe’yi seçin ve **Claude ile kur** düğmesine basın. Uygulama yeni bir çizim klasörü oluşturup örnek villayı ekler. İlk kurulum için internet bağlantısı ve Claude Desktop hesabı gerekir.
2. **Claude Desktop’ta Yükle’yi seçin** ve CADAIF’a izin verin. Kurulum penceresini açık tutun. Pencere açılmazsa **Kurulum adımları** düğmesini kullanın. Kurulumdan sonra hâlâ bekliyorsanız Claude’da yeni bir sohbet açın.
3. **Yeşil onay işaretini bekleyin.** Ardından uygulamayı kapatıp Claude’dan projeleriniz üzerinde çalışmasını isteyebilirsiniz. Denemek için sample_villa_plan.dxf dosyasının Excel metrajını isteyin. Dört odanın toplam net alanı **83,60 m²** olmalı.

Kendi çiziminizi veya PDF’inizi seçmek için uygulamayı yeniden açın. Uygulama dosyanın kopyasını oluşturur. Claude’a ne göndereceğinize siz karar verirsiniz. Asıl dosyaları proje klasörünün dışında tutun. Bu kurulum için paketteki diğer dosyalara ihtiyacınız yok.

Güncellemek için yeni uygulamayı indirip açın ve güncelleme düğmesine basın. Proje klasörünüz aynı kalır.

**ChatGPT (beta)** · ChatGPT masaüstü uygulamasını kurun. CADAIF’ta **ChatGPT ile kur (beta)** veya **ChatGPT’yi de bağla** düğmesini, ardından **İndir ve bağla**’yı seçin. ChatGPT’yi tamamen kapatıp yeniden açın. Work veya Codex kullanın.

## Mac or Claude Code · Mac veya Claude Code

Extract the entire ZIP and open QuickStart-Dashboard.html. Choose one installation method.

- **Claude Desktop on Mac** · Open cadaif.mcpb inside 1-Click-Claude-Desktop-Extension. Select Sample-Workspace, keep auto and choose en or tr. For manual installation, follow [Claude’s instructions](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop).
- **Claude Code** · Run Setup-Windows.bat or Setup-Mac.command. Select a location for My-CAD-Workspace. Open that project in Claude Code and approve the connection. On Mac, install Python 3 if prompted.
- **Türkçe** · ZIP dosyasını tamamen açın. QuickStart-Dashboard.html içinde Türkçe’yi seçin. Mac’te Claude Desktop için cadaif.mcpb dosyasını kurup Sample-Workspace klasörünü, auto ve tr seçeneklerini seçin. Claude Code için sisteminize uygun Setup dosyasını çalıştırın. Oluşan My-CAD-Workspace klasörünü Claude Code’da açıp bağlantıyı onaylayın.

## New in 1.6 · 1.6 ile gelenler

- **Longer jobs** · Copy a ready-made prompt from PROMPTS.md. The AI plans first, works in small steps and checks each one.
- **Full AutoCAD, live** · Dimensions, blocks, hatches, layers, sheets and PDFs in the open drawing. Save the drawing in the project folder and keep it active. Each batch is one Undo, and only you save. This part is new, so use copies first.
- **PDFs to scale and project search** · Ask for an A3 sheet at 1:50, or ask which drawings contain a room, sheet or note.
- **Uzun işler** · PROMPTS.md dosyasından hazır bir metin kopyalayın. Yapay zekâ önce plan yapar, küçük adımlarla çalışır ve her adımı kontrol eder.
- **Tam AutoCAD'de canlı** · Açık çizimde ölçü, blok, tarama, katman, pafta ve PDF. Çizimi proje klasörüne kaydedin ve etkin tutun. Her işlem grubu tek Geri Al ile döner, kaydetme size aittir. Bu bölüm yeni olduğu için önce kopyalarla deneyin.
- **Ölçekli PDF ve proje araması** · 1:50 ölçekli A3 pafta isteyin veya bir odanın, paftanın ya da notun hangi çizimlerde olduğunu sorun.

## New in 1.5 · 1.5 ile gelenler

- **Drawings in chat** · Attach or name a DXF, DWG or PDF. CADAIF looks for that file name in Downloads, Desktop, Documents and ChatGPT attachments, then copies it into Drawings.
- **Clickable report** · Ask for an .html takeoff, or compare an old and a new drawing. Rooms marked for checking need a person to look at them.
- **Sohbetten çizim** · DXF, DWG veya PDF ekleyin ya da adını yazın. CADAIF dosyayı İndirilenler, Masaüstü, Belgeler ve ChatGPT eklerinde adıyla arar, Drawings klasörüne kopyalar.
- **Tıklanabilir rapor** · .html metraj isteyin veya eski ve yeni çizimi karşılaştırın. Kontrol işareti olan odalara bir kişi bakmalıdır.

## Office notes

The Windows app and extension are unsigned. Use a trusted copy. If your office blocks them, ask your administrator to review them. Local tools need no API key. Follow your team's policy for confidential files. Share the original Windows app with colleagues. The extension created by the app contains a private project path.

DXF works without AutoCAD. DWG file conversion needs ODA File Converter. Keep original DWGs, especially those with Civil 3D or custom objects. File edits save immediately. Earlier versions are in .cad_backups. Use a new name for each report. Review units, plans and quantities before using them.

For optional live lines and circles on AutoCAD LT 2024+, close AutoCAD first. In the Windows app choose **Setup help → AutoCAD LT → Add AutoCAD LT plug-in**. Restart LT, open a saved DWG copy in Model and type INSAAT. Press Esc to stop and check edits before saving. Use one worker at a time. If the command is missing, use the app’s **Show the file for APPLOAD** link to find mcp_dispatch.lsp. Keep CAD security enabled.

To disconnect, remove CADAIF from Claude Desktop’s Extensions settings. Keep the drawing folder and reports. To remove an LT plug-in installed by this app, close AutoCAD and remove InsaatCAD.bundle in %APPDATA%/Autodesk/ApplicationPlugins. Remove its Startup Suite entry if you added one manually.
