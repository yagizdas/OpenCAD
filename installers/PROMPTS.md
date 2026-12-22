# Prompts · Hazır istekler

Replace the text in [brackets]. Köşeli parantez içindeki yerleri doldurun.

Short questions need no special wording. For a job with several steps, use the job prompt below. For live edits, the drawing must be saved inside the CADAIF project folder and be the active drawing in AutoCAD.

Kısa sorular için özel bir metin gerekmez. Birkaç adımlı işlerde aşağıdaki iş metnini kullanın. AutoCAD'de canlı düzenleme için çizim CADAIF proje klasöründe kayıtlı ve AutoCAD'de etkin çizim olmalıdır.

## Job prompt (English)

```text
Use CADAIF for this job.

File: [plan.dwg]
Task: [what you want, with sizes]
Do not change: [layers, rooms or sheets to leave alone]
Work in: [a copy / the drawing open in AutoCAD, live]

1. Look first. Tell me the units, sheets and rooms you found. Then write a numbered plan and ask me everything that is missing in one message. Wait for my OK.
2. Work in small steps. After each step, look at the changed area and run the drawing check before you continue.
3. At the end, compare the result with my task line by line. List what is done, what is not done and what you are unsure about. Give me the file paths.
Never guess a dimension. If a tool refuses something, tell me what it said.
```

## İş metni (Türkçe)

```text
Bu iş için CADAIF kullan.

Dosya: [plan.dwg]
İş: [ne istediğiniz, ölçülerle]
Değiştirme: [dokunulmayacak katman, oda veya paftalar]
Çalışma şekli: [kopya üzerinde / AutoCAD'de açık çizimde, canlı]

1. Önce incele. Bulduğun birimleri, paftaları ve odaları söyle. Sonra numaralı bir plan yaz ve eksik olan her şeyi tek mesajda sor. Onayımı bekle.
2. Küçük adımlarla çalış. Her adımdan sonra değişen bölgeye bak ve çizim kontrolünü çalıştır, sonra devam et.
3. Sonunda sonucu işimle satır satır karşılaştır. Yapılanları, yapılmayanları ve emin olmadıklarını listele. Dosya yollarını ver.
Hiçbir ölçüyü tahmin etme. Bir araç bir şeyi reddederse ne dediğini bana söyle.
```

## Follow-ups · Devam mesajları

| When · Ne zaman | English | Türkçe |
| --- | --- | --- |
| Plan looks right · Plan doğru | Approved. Do steps 1 to [3], then stop and show me. | Onaylıyorum. 1–[3]. adımları yap, sonra dur ve göster. |
| Something is wrong · Yanlış bir şey var | [The kitchen door] is wrong: [it should open inwards]. Fix only that and check the area again. | [Mutfak kapısı] yanlış: [içeri açılmalı]. Yalnızca bunu düzelt ve bölgeyi yeniden kontrol et. |
| Chat is getting long · Sohbet uzadı | Write a handover for a new chat: file paths, what is done, what remains, decisions and open questions. | Yeni sohbet için devir notu yaz: dosya yolları, yapılanlar, kalanlar, kararlar ve açık sorular. |
| New chat · Yeni sohbet | Use CADAIF. Here is the handover: [paste]. Check the file matches it before you continue. | CADAIF kullan. Devir notu: [yapıştırın]. Devam etmeden önce dosyanın nota uyduğunu kontrol et. |
| Second opinion, in a new chat · İkinci kontrol, yeni sohbette | Use CADAIF. Do not edit. Check [file] against this request and list every difference with measured values: [paste the request]. | CADAIF kullan. Düzenleme yapma. [dosya] çizimini şu istekle karşılaştır, her farkı ölçülen değerle listele: [isteği yapıştırın]. |

## Example tasks · Örnek işler

**Measure · Metraj**
- Make an Excel takeoff and a clickable report of [plan.dwg]. List every room you are unsure about.
- [plan.dwg] için Excel metrajı ve tıklanabilir rapor hazırla. Emin olmadığın her odayı yaz.

**Compare · Karşılaştırma**
- Compare [plan-R1.dwg] with [plan-R2.dwg] room by room and make a revision report.
- [plan-R1.dwg] ile [plan-R2.dwg] çizimlerini oda oda karşılaştır ve revizyon raporu hazırla.

**Search a project · Projede arama**
- Map the whole project folder. Which sheets exist in more than one file, and which xrefs are missing?
- Tüm proje klasörünün haritasını çıkar. Hangi paftalar birden fazla dosyada var, hangi xref'ler eksik?

**Draw · Çizim**
- Draw a flat of [100 m²] with [2 bedrooms, a living room, a kitchen and a bathroom]. Clear sizes: [list]. Every room needs a door. Add overall dimensions.
- [100 m²] bir daire çiz: [2 yatak odası, salon, mutfak, banyo]. Net ölçüler: [liste]. Her odanın kapısı olsun. Genel ölçüleri ekle.

**Live in AutoCAD · AutoCAD'de canlı**
- In the drawing open in AutoCAD, [Drawings/plan.dwg], add dimensions to the outer walls on layer [A-DIMS]. Do not save it.
- AutoCAD'de açık olan [Drawings/plan.dwg] çiziminde dış duvarlara [A-OLCU] katmanında ölçü ekle. Kaydetme.

**Sheet and PDF · Pafta ve PDF**
- Make an [A3] sheet at 1:[50] from [plan.dxf] and export it as a PDF.
- [plan.dxf] için 1:[50] ölçekli [A3] pafta oluştur ve PDF olarak dışa aktar.

**Check · Kontrol**
- Check [plan.dxf] for problems and show me where they are. Do not change anything.
- [plan.dxf] çizimindeki sorunları kontrol et ve yerlerini göster. Hiçbir şeyi değiştirme.
