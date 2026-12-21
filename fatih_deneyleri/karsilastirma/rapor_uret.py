"""Tamamlanmış deneylerin CSV ölçümlerinden Türkçe Word raporunu üretir.

Kullanım: final klasöründe python -m karsilastirma.rapor_uret (bağımlılık: python-docx)
Tüm yollar betiğe göredir. Bileşik tablolar önce her veri kümesinde çiftlere,
ardından mevcut veri kümelerine eşit ağırlık verir. Hücreler yüzde puandır.
"""

from collections import defaultdict
import csv
import json
from os.path import relpath
from pathlib import Path
import re
from statistics import mean
from tempfile import NamedTemporaryFile

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
COMMON_RESULTS = RESULTS / "ortak_test"
PERSONAL = ROOT.parent / "fatih_deneyleri"
PERSONAL_RESULTS = PERSONAL / "results"
REPORTS = ROOT / "raporlar"
DATASETS = {"middlebury2014": "Middlebury 2014 H", "middlebury2021": "Middlebury 2021",
            "eth3d": "ETH3D", "kitti2012": "KITTI 2012", "kitti2015": "KITTI 2015"}
CONDITIONS = {"clean": "Temiz", "blur": "Bulanıklık", "contrast": "Düşük kontrast",
              "noise": "Gürültü", "mixed": "Karma bozulma", "exposure": "Genel pozlama"}
METHODS = {"raw": "Ham SGBM", "clahe": "CLAHE", "normalize": "Yerel normalizasyon",
           "bilateral": "Bilateral", "unsharp": "Keskinleştirme", "own_detail": "Kendi ayrıntısı",
           "donor_detail": "Karşı kamera", "donor_opening": "Karşı kamera + açma",
           "blur_transfer": "Bulanıklık temelli aktarım", "exposure": "Pozlama düzeltmesi",
           "exposure_blur": "Pozlama + bulanıklık", "edge_median": "Ağırlıklı medyan",
           "edge_weighted_median": "Ağırlıklı medyan"}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def number(value, signed=False):
    return format(float(value), "+.2f" if signed else ".2f").replace(".", ",")


def display_method(name):
    if name.startswith("transfer_"):
        return f"{name.split('_')[-1]}. tur aktarım"
    return METHODS.get(name, name)


def hyperlink(paragraph, label, url):
    """Word ilişki tablosuna dış bağlantı ekle."""
    rel = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), rel)
    run = OxmlElement("w:r")
    props = OxmlElement("w:rPr")
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    props.append(underline)
    run.append(props)
    node = OxmlElement("w:t")
    node.text = label
    run.append(node)
    link.append(run)
    paragraph._p.append(link)


def make_document():
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = section.bottom_margin = Inches(1)
    section.left_margin = section.right_margin = Inches(1)
    for name, size in {"Normal": 12, "Title": 18, "Heading 1": 15, "Heading 2": 13,
                       "Caption": 10}.items():
        style = doc.styles[name]
        style.font.name, style.font.size = "Times New Roman", Pt(size)
        style.font.color.rgb = RGBColor.from_string("000000")
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.line_spacing = 1.1
        for font in style.element.xpath(".//w:rFonts"):
            for key in list(font.attrib):
                if "theme" in key.lower():
                    del font.attrib[key]
        for border in style.element.xpath(".//w:pBdr"):
            border.getparent().remove(border)
    foot = section.footer.paragraphs[0]
    foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    foot._p.append(field)
    doc.core_properties.title = "Stereo görüntülerde bozulma ve disparite hatası"
    return doc


def table(doc, headers, rows, widths):
    """Sayıları sağa hizala ve her satırı tek sayfada tut."""
    grid = doc.add_table(rows=0, cols=len(headers))
    grid.alignment = WD_TABLE_ALIGNMENT.CENTER
    grid.autofit = False
    for col, width in zip(grid.columns, widths):
        col.width = Inches(width)
    borders = OxmlElement("w:tblBorders")
    for edge in ["top", "left", "bottom", "right", "insideH", "insideV"]:
        line = OxmlElement(f"w:{edge}")
        line.set(qn("w:val"), "single")
        line.set(qn("w:sz"), "4")
        line.set(qn("w:color"), "D9D9D9")
        borders.append(line)
    grid._tbl.tblPr.append(borders)
    for index, values in enumerate([headers, *rows]):
        row = grid.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        if index == 0:
            row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for cell, val, width in zip(row.cells, values, widths, strict=True):
            cell.width = Inches(width)
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.line_spacing = 1.04
            paragraph.paragraph_format.space_before = Pt(3)
            paragraph.paragraph_format.space_after = Pt(3)
            val = str(val)
            if index and val[:1] in "+-−%0123456789":
                paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            run = paragraph.add_run(val)
            run.font.size, run.bold = Pt(10.5), index == 0
            if index == 0:
                shading = OxmlElement("w:shd")
                shading.set(qn("w:fill"), "E7ECF0")
                cell._tc.get_or_add_tcPr().append(shading)


def section(doc, title):
    doc.add_page_break()
    doc.add_heading(title, 1)


def source(doc, text, directory=None):
    """Ters tırnaktaki yerel kaynakları raporun konumuna göre ilişkilendir."""
    paragraph = doc.add_paragraph(style="Caption")
    for index, part in enumerate(re.split(r"`([^`]+)`", text)):
        if index % 2:
            path = directory / part
            if not path.exists():
                raise FileNotFoundError(f"Raporda başvurulan kaynak bulunamadı: {path}")
            hyperlink(paragraph, part, Path(relpath(path, REPORTS)).as_posix())
        else:
            paragraph.add_run(part)


class Measurements:
    """Koşu klasöründeki ölçümleri gözlenen durum ve kaynaklarıyla saklar."""

    def __init__(self, directory):
        self.directory = directory
        self.rows = read_csv(directory / "summary.csv")
        self.meta = json.loads((directory / "run.json").read_text(encoding="utf-8-sig"))
        self.lookup = {(r["dataset"], r["condition"], r["region"], r["method"]): r
                       for r in self.rows if int(r["measured_pairs"]) > 0}
        self.datasets = [d for d in DATASETS if d in {r["dataset"] for r in self.rows}]
        self.methods = list(dict.fromkeys(r["method"] for r in self.rows))
        self.regions = {r["region"] for r in self.rows}

    def region(self, condition):
        if condition in ("clean", "exposure"):
            return "all"
        return next(region for region in ("roi", "left_roi", "inside") if region in self.regions)

    def values(self, condition, method, field="delta_raw_pp", region=None):
        region = region or self.region(condition)
        cells = [self.lookup.get((d, condition, region, method)) for d in self.datasets]
        return [float(cell[field]) for cell in cells if cell and cell[field] != ""]

    def macro(self, condition, method, field="delta_raw_pp", region=None):
        values = self.values(condition, method, field, region)
        if not values:
            raise ValueError(f"Ölçülmemiş birleşim: {condition}, {method}, {field}, {region}")
        return mean(values)

    def conditions(self):
        return [c for c in CONDITIONS if c in {r["condition"] for r in self.rows}]


def selected_methods(doc):
    """Dondurulmuş sıra dosyasındaki seçim ve üç bileşeni aynı tabloda göster."""
    ranked = read_csv(PERSONAL_RESULTS / "yontem_siralamasi.csv")
    rows = sorted((r for r in ranked if int(r["selected"])), key=lambda r: int(r["rank"]))
    if len(ranked) != 15 or [int(r["rank"]) for r in rows] != list(range(1, 6)):
        raise ValueError("On beş adayın sıralamasında ilk beş tekil olarak bulunamadı.")
    doc.add_paragraph("Stereo görüntülerde bozulma ve disparite hatası", "Title")
    doc.add_heading("On beş adaydan seçilen beş yöntem", 1)
    if [r["method"] for r in rows] == ["exposure_blur", "exposure", "transfer_1", "transfer_2", "transfer_3"]:
        doc.add_paragraph("Beş veri kümesindeki seçim deneyinde ilk iki sırayı kameralar arası "
                          "pozlama farkını düzelten yöntemler aldı. Sonraki üç sıra, karşı "
                          "kameradan ayrıntı aktarımının bir, iki ve üç tur çalıştırılan "
                          "sürümlerine ait. Bu üç sürüm aynı yöntemin tur sayısını sınar.")
    table(doc, ["Sıra", "Yöntem", "Bad-k sırası", "Kapsama sırası", "MAE sırası", "Ortalama sıra"], [
        (r["rank"], display_method(r["method"]), number(r["bad_rank"]), number(r["coverage_rank"]),
         number(r["mae_rank"]), number(r["mean_rank"])) for r in rows],
        [.5, 1.78, 1.02, 1.05, 1.02, 1.13])
    doc.add_paragraph("Tablodaki sayılar sıra ortalamasıdır. Küçük değer daha iyi sırayı gösterir. "
                      "Hata yüzdesi (Bad-k), referans disparitesi bilinen pikseller içinde eşik "
                      "üstünde hata veren veya boş kalanların payıdır. Kapsama, aynı piksellerin "
                      "ne kadarına geçerli tahmin üretildiğini gösterir. MAE ise geçerli "
                      "tahminlerin referanstan ortalama mutlak uzaklığıdır.")
    doc.add_heading("Seçim nasıl yapıldı?", 2)
    doc.add_paragraph("460 çiftin her biri altı koşulda işlendi. Ham SGBM dâhil 15 aday "
                      "ile toplam 41.400 çift/koşul/yöntem ölçümü elde edildi. Temiz ve genel "
                      "pozlama koşullarında tüm kare, bulanıklık, kontrast, gürültü ve karma "
                      "bozulmada yalnızca bozuk dikdörtgen puanlandı.")
    doc.add_paragraph("Önce her veri kümesi ve koşulda sahnelere eşit ağırlık verildi. "
                      "15 yöntem, düşük Bad-k, yüksek kapsama ve düşük geçerli MAE için ayrı "
                      "ayrı sıralandı. Eşitliklerde paylaşılan sıraların ortalaması kullanıldı. "
                      "Beş küme × altı koşul × üç ölçütün 90 sırası eşit ağırlıkla birleştirildi. "
                      "İlk beş bu seçim deneyine özgüdür. Aynı sahnelerden türetilen "
                      "bozulmalar bağımsız sahne sayısını artırmaz.")
    source(doc, "15 adayın tam sırası ve üç ölçütün ayrıntıları "
                "`yontem_siralamasi.csv` dosyasındadır.", PERSONAL_RESULTS)
    return [r["method"] for r in rows]


RECEP_DATA = {
    "eth3d_original": "ETH3D",
    "mb21_default": "Middlebury 2021",
    "mb14_perfect_default": "Middlebury 2014 Perfect",
    "mb14_trainingH_EL": "Middlebury 2014 H",
    "mb21_controlled": "Middlebury 2021",
}


def recep_selected_tables(doc, methods):
    """Aynı kapsam ve gruptaki beş hata yüzdesini iki eşleyiciye göre sun."""
    directory = RESULTS / "ortak_test"
    records = read_csv(directory / "recep_ilk5_hata.csv")
    groups = {(r["scope"], r["dataset"], r["condition"]): r for r in records if r["region"] == "all"}
    if len(groups) != sum(r["region"] == "all" for r in records):
        raise ValueError("Birden fazla değer taşıyan Recep sonuç satırı var.")

    def results_table(keys, group_labels, with_mgsr=False):
        values = []
        for key, label in zip(keys, group_labels, strict=True):
            group = groups[key]
            values_for_group = [label, group["pairs"], *(number(group[m]) for m in methods)]
            if with_mgsr:
                for col in ("mgsr_shared_gray", "mgsr_original_color"):
                    values_for_group.append(number(group[col]) if group[col] else "—")
            values.append(values_for_group)
        compact = {"exposure_blur": "Poz. + bul.", "exposure": "Poz.",
                   "transfer_1": "1 tur", "transfer_2": "2 tur", "transfer_3": "3 tur"}
        headers = ["Veri / grup", "Çift", *(compact.get(m, display_method(m)) for m in methods)]
        widths = [1.88, .55, .92, .78, .79, .79, .79]
        if with_mgsr:
            headers.extend(["MGSR gri", "MGSR renkli"])
            widths = [1.32, .47, .74, .63, .61, .61, .61, .75, .76]
        table(doc, headers, values, widths)

    matched = [k for k in groups if k[0] == "recep_archived_match"]
    aggregates = [k for k in matched if k[2] == "all"]
    if not aggregates:
        raise ValueError("Özgün veri grupları için toplu sonuç eksik.")
    section(doc, "Beş yöntem Recep’in özgün deneylerinde ne kadar hata yaptı?")
    matched_count = sum(int(groups[k]["pairs"]) for k in aggregates)
    doc.add_paragraph(f"Beş yöntem, arşivdeki ölçümlerle eşleşen {matched_count} çift/koşulda "
                      "çalıştırıldı. Aşağıdaki yüzdeler tüm görüntüde Bad-2 hatasıdır. Geçerli referans "
                      "disparitesi olan bir pikselde mutlak hata iki pikseli aşarsa veya tahmin "
                      "eksikse piksel hatalı sayılır. Önce her çiftin hata yüzdesi hesaplandı, "
                      "ardından çiftler eşit ağırlıkla ortalandı. Küçük değer daha iyidir.")
    results_table(aggregates, [RECEP_DATA[k[1]] for k in aggregates])
    source(doc, "Poz. + bul. pozlama düzeltmesi ile bulanıklık kestirimine dayalı aktarımı, "
                "Poz. yalnızca pozlama düzeltmesini gösterir. Son üç sütun karşı kameradan "
                "ayrıntı aktarımının bir, iki ve üç turunu gösterir. Sayılar yüzde hatadır.")
    doc.add_heading("Aynı girdilerde Recep’in MGSR sonucu", 2)
    references = []
    for key in aggregates:
        group = groups[key]
        def cell(column):
            return f"{number(group[column])} ({group['pairs']})" if group[column] else "—"
        best_id = min(methods, key=lambda name: float(group[name]))
        references.append((RECEP_DATA[key[1]], display_method(best_id),
                           number(group[best_id]), cell("mgsr_shared_gray"), cell("mgsr_original_color")))
    table(doc, ["Veri", "Beşli içinde en düşük", "Fatih %", "MGSR gri % (çift)", "MGSR renkli % (çift)"],
          references, [1.5, 1.5, .8, 1.35, 1.35])
    eth = groups.get(("recep_archived_match", "eth3d_original", "all"), {})
    if eth.get("mgsr_shared_gray"):
        choice = min(methods, key=lambda m: float(eth[m]))
        gap = float(eth[choice]) - float(eth["mgsr_shared_gray"])
        change = "daha yüksek" if gap > 0 else "daha düşük" if gap < 0 else "farklı"
        if gap:
            doc.add_paragraph(f"ETH3D’nin {eth['pairs']} çift/koşulunda beş adayın en düşük "
                              f"hatasını {display_method(choice).lower()} verdi. Aynı gri eşleyicide "
                              f"bu kolun hatası MGSR’den {number(abs(gap))} yüzde puan {change}. "
                              "Bu karşılaştırmada son eşleyici, girdi, maske ve hata tanımı sabittir.")
    doc.add_paragraph("Beş yöntemin son eşleyicisi gri SGBM’dir. MGSR’nin gri sütunu aynı "
                      "son eşleyiciyi kullanır. Renkli sütun Recep’in özgün SGBM ayarlarını "
                      "korur. Bu sütunla aradaki fark hem onarım hem de eşleyici değişimini "
                      "içerir. Parantez MGSR için ölçülen çift sayısını gösterir. Çizgi, "
                      "o grubun tamamını kapsayan bir eşli MGSR sonucu olmadığını gösterir. "
                      "Aynı kaynak sahneler seçim verilerinde de yer alabildiğinden bu tablolar "
                      "bağımsız bir genelleme testi sayılmaz.")
    doc.add_paragraph("ETH3D’de özgün kod, tohum ve koşul kullanıldı. Renkli ham SGBM için "
                      "Bad-1, Bad-2, kapsama, geçerli MAE ve referans piksel sayısı arşivle "
                      "karşılaştırıldı. Her ölçüde mutlak fark 0,00001’in altındaydı. Middlebury’de bu "
                      "ölçüler varsayılan çekime ait arşiv satırını belirledi. ETH3D kaynak "
                      "çözünürlüğünde, iki standart Middlebury serisi çeyrek ölçekte işlendi. "
                      "Bad-2 eşiği kaynak görüntünün piksel biriminde uygulandı. Bu, sayısal "
                      "bir yeniden üretim denetimidir. Yerel kollar arasında girdi ve maske "
                      "eşitliği ayrıca SHA-256 kimlikleriyle doğrulandı.")
    source(doc, "Çift, maske ve protokol denetimleri ile tüm yöntemlerin hata yüzdeleri, "
                "kapsaması ve MAE ölçüleri `recep_final_pairs.csv` ve "
                "`recep_final_methods.csv` dosyalarındadır.", COMMON_RESULTS)

    subgroups = [k for k in matched if k[1] == "eth3d_original" and k[2] != "all"]
    if subgroups:
        section(doc, "ETH3D çekim ve bozulma gruplarında Bad-2 yüzdeleri")
        doc.add_paragraph("Satır adları Recep’in deney kodundaki bozulma kimlikleridir. "
                          "Örneğin clean bozulma eklenmemiş çekimi, defocus odak kaybını, "
                          "gaussian ve impulse iki ayrı gürültü türünü gösterir. Artı işareti "
                          "iki bozulmanın birlikte uygulandığını belirtir. Aynı sahneyle "
                          "üretilen farklı koşullar ayrı çift/koşul olarak sayılır.")
        results_table(subgroups, [k[2] for k in subgroups], with_mgsr=True)
        doc.add_paragraph("Damlacık içeren dört koşul/sahne, arşivdeki yazılım ortamına "
                          "dönülerek NumPy 2.2.6 ve OpenCV 4.13.0.92 ile yeniden üretildi. "
                          "İki damlacık şiddeti ve iki karma koşulda 27 × 4 = 108 denemenin "
                          "tamamı arşivdeki beş ölçüyle eşleşti. "
                          "Kalan koşullarda NumPy 2.5.1 ve OpenCV 5.0.0.93 kullanıldı. "
                          "Aynı çiftte kıyaslanan yerel yöntemler aynı sürüm ve piksel "
                          "dizileriyle puanlandı. İki kütüphanenin ayrı ayrı etkisi ölçülmedi.")
        clean = groups.get(("recep_archived_match", "eth3d_original", "clean"), {})
        if clean.get("mgsr_shared_gray"):
            best_clean = min(methods, key=lambda name: float(clean[name]))
            doc.add_paragraph(f"Temiz ETH3D grubundaki {clean['pairs']} çiftte "
                              f"{display_method(best_clean).lower()} %{number(clean[best_clean])}, "
                              f"MGSR aynı gri eşleyiciyle %{number(clean['mgsr_shared_gray'])} "
                              "hata verdi. Bu satırda iki kameraya da sayısal bozulma eklenmedi.")
        baseline = next(r for r in read_csv(directory / "recep_final_methods.csv")
                        if (r["scope"], r["dataset"], r["group"], r["region"], r["matcher"],
                            r["method"]) == ("recep_archived_match", "eth3d_original", "all",
                                             "all", "final_gray", "raw"))
        transfer_bad = float(eth["transfer_3"])
        raw_bad = float(baseline["bad2_macro_pct"])
        doc.add_paragraph(f"Ön işlem uygulanmayan gri SGBM, 594 ETH3D çift/koşulunda "
                          f"%{number(raw_bad)} hata verdi. Üç tur aktarımın hatası "
                          f"%{number(transfer_bad)} oldu. Ham SGBM’ye göre fark "
                          f"{number(transfer_bad - raw_bad, True)} yüzde puandır.")
        source(doc, "Beş Fatih sütunu ile MGSR gri sütunu aynı SGBM eşleyicisini kullanır. "
                    "MGSR renkli sütunu Recep’in özgün SGBM protokolüdür. Ortalama hata "
                    "tüm geçerli referans bölgesi içindir.")
        replays = [r for name in ("recep_final_gray_main.csv", "recep_final_gray_droplets.csv")
                   for r in read_csv(directory / name)]
        checked = [r for r in replays if r.get("color_bad2_local")]
        if len(checked) == int(eth["pairs"]):
            matched_color = sum(r["color_five_metrics_match"].lower() in {"true", "1"} for r in checked)
            actual_color = mean(float(r["color_bad2_local"]) for r in checked)
            observed = format(actual_color, ".4f").replace(".", ",")
            archived = format(float(eth["mgsr_original_color"]), ".4f").replace(".", ",")
            doc.add_paragraph(f"Renkli MGSR’nin yerel tekrarı %{observed}, arşiv sonucu "
                              f"%{archived} Bad-2 verdi. Beş onarım sonrası ölçümün "
                              f"tamamı {matched_color}/{len(checked)} "
                              "denemede tolerans içindeydi. Ham eşleyicinin 594/594 arşiv "
                              "eşleşmesi onarım sonrası ölçümlerden ayrı kontrol edildi.")

    controls = [k for k in groups if k[0] != "recep_archived_match" and k[2] == "all"]
    if controls:
        section(doc, "Ek kontroller ve özgün çekimlerin kapsamı")
        doc.add_paragraph("Bu tabloda yerel kurulumda puanlanan ek kontroller özetlenir. "
                          "E/L, iki kamera arasında farklı pozlama veya aydınlatmayla çekilmiş "
                          "gerçek örnekleri içerir. Middlebury 2021’in yerel koşul deneyinde "
                          "ise bozulma yazılımla eklenir.")
        control_labels = {"mb14_trainingH_EL": "MB14 H, E/L ve kontrol",
                          "mb21_controlled": "MB21, yerel bozulma",
                          "eth3d_original": "ETH3D, imzası eşleşmeyen"}
        results_table(controls, [control_labels.get(k[1], k[1]) for k in controls])
    control_rows = [k for k in groups if k[0] == "local_control" and k[2] != "all"]
    if control_rows:
        doc.add_heading("Yerel kontrollerde koşul başına hata yüzdesi", 2)
        labels = {"control": "Standart", "lighting": "Aydınlatma", "exposure": "Pozlama",
                  "blur": "Bulanıklık", "contrast": "Kontrast"}
        names = [f"{'MB14 H' if k[1] == 'mb14_trainingH_EL' else 'MB21'} / "
                 f"{labels.get(k[2], k[2])}" for k in control_rows]
        results_table(control_rows, names)
        source(doc, "Yukarıdaki hücreler tüm karede Bad-2 yüzdesidir. MB14 H için eşik "
                    "dağıtılan H görüntüsünün pikseliyle, MB21 için kaynak pikseliyle "
                    "uygulandı. Bozuk bölge içi sonuçlar `recep_ilk5_hata.csv`, bölge "
                    "dışı sonuçlar `recep_final_methods.csv` dosyasındadır.", COMMON_RESULTS)
        localized = [r for r in records if r["scope"] == "local_control" and r["region"] == "roi"
                     and r["condition"] != "all"]
        if localized:
            doc.add_heading("Aynı çiftlerde yalnızca bozuk dikdörtgen", 2)
            table(doc, ["Koşul", "Çift", "Poz. + bul.", "Poz.", "1 tur", "2 tur", "3 tur"],
                  [(labels.get(r["condition"], r["condition"]), r["pairs"],
                    *(number(r[m]) for m in methods)) for r in localized],
                  [1.88, .55, .92, .78, .79, .79, .79])
    support = read_csv(directory / "recep_final_support.csv")
    section(doc, "Recep’in hangi arşiv satırlarına ulaşılabildi?")
    doc.add_paragraph("Arşiv satırı çekim ve koşul birleşimini sayar. Bir fiziksel "
                      "sahnenin birden çok satırı olabilir. Son sütun, özgün ham "
                      "eşleyicinin beş ölçüsüyle eşleşen yerel satır sayısıdır.")
    table(doc, ["Arşiv serisi", "Arşivde", "Yeniden işlenen", "İmzası eşleşen"],
          [(r["dataset"], r["archived_trials"], r["local_trials"], r["raw_signature_matches"])
           for r in support], [2.8, 1.0, 1.35, 1.35])
    doc.add_paragraph("Middlebury 2021’in çoklu pozlama çekimleri ile Princeton’ın ham hava "
                      "durumu çiftleri ve derinlik etiketleri yerel verilerde bulunamadı. "
                      "Spring ve DrivingStereo için arşivdeki kareleri puanlamak gereken "
                      "stereo görüntüler ve referanslar da eksik. RobustSpring ve "
                      "StereoWaterdrop arşivlerinde R1 vekil ölçüsü, etiketsiz ETH3D’de "
                      "ise referanssız kontrol bulunur.")
    doc.add_paragraph("Middlebury 2014 Perfect’te Adirondack, Playtable ve Recycle’ın "
                      "standart çekimlerinde arşivdeki beş ham ölçü ile renkli MGSR Bad-2 "
                      "değeri tekrar elde edildi. Arşivde 23 sahnenin her birinde standart, "
                      "farklı pozlamalı ve farklı aydınlatmalı sağ çekimler bulunuyor. "
                      "Bu üç sahnenin altı özel sağ çekimi ile diğer 20 sahnenin yerel "
                      "girdileri eksik. Üç standart çift önceki 41 çift/koşulun da içindedir.")
    source(doc, "`recep_final_support.csv` arşiv kapsamını, `recep_ilk5_hata.csv` "
                "tüm kare ve varsa bozuk bölge için beş hata yüzdesini, `recep_final_methods.csv` tüm "
                "adayların Bad-2, kapsama ve MAE sonuçlarını verir.", COMMON_RESULTS)


def study_design(doc, clean, controlled):
    section(doc, "Önceki 15 adayın deney tasarımı ve sonuçları")
    doc.add_heading("Araştırma sorusu", 2)
    doc.add_paragraph("Bir kamerada silikleşen doku, diğer kamerada yerini koruyorsa eşleştirmeyi "
                      "hangi müdahale düzeltiyor? Sabit filtreler, birkaç tur ayrıntı aktarımı, "
                      "eşleşen yamalardan bulanıklık tahmini ve iki kameranın pozlamasını uyumlama "
                      "aynı SGBM ile ölçüldü. Her karşılaştırmada görüntü çifti, referans haritası "
                      "ve değerlendirme maskesi sabit tutuldu.")
    transfer = f"transfer_{controlled.meta['rounds']}"
    doc.add_paragraph(f"Bulanık bölgede {controlled.meta['rounds']}. tur aktarımın ham SGBM’ye "
                      f"göre hata farkı {number(controlled.macro('blur', transfer), True)} puan. "
                      f"Düşük kontrastta aynı aktarımın farkı {number(controlled.macro('contrast', transfer), True)}, "
                      f"yerel normalizasyonunki {number(controlled.macro('contrast','normalize'), True)} "
                      "puan. Negatif değer hatanın azaldığını gösterir. Aynı müdahaleyi tüm bozulmalara "
                      "uygulamak bu örneklerde kayba yol açabiliyor.")
    doc.add_paragraph("İlk beş seçilmeden önce Recep’in MGSR kodu ile 15 aday kol aynı 460 "
                      "standart çiftte ve beş kümeden seçilen 25 çiftin 125 bozulma koşulunda "
                      "yeniden çalıştırıldı. RAFT-Stereo’nun hazır ağırlıklarıyla aynı girdilerde "
                      "ölçülen sonuçlar, yayınlardan aktarılan model sonuçlarından ayrı tablolardadır.")
    doc.add_heading("Ölçüm ve örneklem", 2)
    clean_counts = [int(clean.lookup[d, "clean", "all", "raw"]["measured_pairs"]) for d in clean.datasets]
    c = next(c for c in controlled.conditions() if c != "clean")
    trial_counts = [int(controlled.lookup[d, c, "all", "raw"]["measured_pairs"]) for d in controlled.datasets]
    doc.add_paragraph(f"Standart çiftlerde {sum(clean_counts)} sahne/görüntü çifti, koşul deneyinde "
                      f"{sum(trial_counts)} kaynak çift kullanıldı. Koşul grupları aynı kaynak "
                      "çiftlerden üretildi. Türetilmiş denemeler bağımsız sahne sayısını artırmaz.")
    table(doc, ["Veri kümesi", "Standart çift", "Koşul başına çift", "Hata eşiği"], [
        (DATASETS[d], n, k, "1 px" if d == "eth3d" else "3 px" if d.startswith("kitti") else "2 px")
        for d, n, k in zip(clean.datasets, clean_counts, trial_counts, strict=True)],
        [2.3, 1.25, 1.75, 1.2])
    doc.add_paragraph("Disparite, bir yüzey noktasının iki kameradaki yatay konum farkıdır. "
                      "Bad-x, referansı bilinen pikseller içinde mutlak hatası x özgün pikseli "
                      "aşan veya geçerli tahmini bulunmayanların yüzdesidir. Kapsama ise aynı "
                      "piksellerden kaçına sonlu bir tahmin verildiğini gösterir.")
    width = controlled.meta["working_max_width"]
    doc.add_paragraph(f"Çalışma genişliği en çok {width} px. Görüntüler alan ortalamasıyla ve etiketler "
                      "en yakın komşuyla küçültüldü. Tahmin tekrar kaynak görüntü pikseline "
                      "çevrilerek puanlandı. Gri 5×5 bloklu üç yönlü SGBM bütün kollarda sabit.")
    source(doc, "`pairs.csv` çift düzeyindeki ölçümleri, `summary.csv` veri kümesi özetini, "
                "`diagnostics.csv` algılama ölçülerini ve `run.json` çalışma ayarlarını içerir.",
           controlled.directory)


def fixed_results(doc, run):
    section(doc, "1. Sabit ön işlemler hangi koşulda işe yarıyor?")
    doc.add_paragraph("Bulanıklık, kontrast, gürültü ve karma koşulda yalnız sol görüntüdeki "
                      "sabit dikdörtgen bozuldu. Aşağıdaki yerel skor bu dikdörtgeni ölçer. "
                      "Genel pozlama koşulunda tüm sol görüntüye gamma ve ofset uygulandı. "
                      "Temiz ve genel pozlama tüm görüntüde ölçüldü.")
    methods = ("clahe", "normalize", "bilateral", "unsharp")
    table(doc, ["Koşul", "CLAHE", "Yerel norm.", "Bilateral", "Keskinl."], [
        [CONDITIONS[c], *(number(run.macro(c, m), True) for m in methods)] for c in run.conditions()],
        [1.7, 1.15, 1.35, 1.2, 1.1])
    source(doc, "Yöntem sütunlarında Δ = yöntem hatası − ham SGBM hatası (yüzde puan). Negatif "
                "değer iyileşmeyi gösterir. Önce her veri kümesinde çiftler, sonra beş küme eşit "
                "ağırlık aldı. Eşikler farklı olduğundan bu ortalama projeye özgü bir koşul özetidir.")
    doc.add_heading("En düşük hatayı veren sabit işlem", 2)
    for c in run.conditions():
        if c == "clean":
            continue
        best = min(methods, key=lambda m: run.macro(c, m))
        gain = run.macro(c, best)
        direction = "azaldı" if gain < 0 else "arttı" if gain > 0 else "değişmedi"
        cov = run.macro(c, best, "coverage_macro_pct") - run.macro(c, "raw", "coverage_macro_pct")
        doc.add_paragraph(f"{CONDITIONS[c]}: {display_method(best)} ile hata {number(abs(gain))} "
                          f"puan {direction}. Kapsama değişimi {number(cov, True)} puan.")
    source(doc, "Sabit yöntemler iki kameraya ayrı ayrı uygulandı. CLAHE 8×8 karo ile yerel "
                "histogramı düzenler. Normalizasyon 9×9 komşuluğu kullanır. Bilateral filtre "
                "kenarı koruyarak gürültüyü, keskinleştirme bulanık bileşeni hedefler.")


def transfer_results(doc, run):
    section(doc, "2. Aynı bölgedeki ayrıntı ve tekrarlı aktarım")
    doc.add_paragraph("Aynı piksellerde hedef kameranın kendi yüksek frekans bileşenini eklemek "
                      "ile hizalanmış donör ayrıntısını eklemek karşılaştırıldı. Üçüncü kolda "
                      "morfolojik açma maskenin küçük parçalarını eler. Bu tasarım keskinleştirmenin "
                      "etkisini karşı kameranın verdiği ek bilgiden ayırır.")
    candidates = ["own_detail", "donor_detail", "donor_opening"]
    table(doc, ["Koşul", "Kendi ayrıntısı", "Karşı ayrıntı", "Karşı + açma"], [
        [CONDITIONS[c], *(number(run.macro(c, m), True) for m in candidates)]
        for c in run.conditions()], [1.8, 1.55, 1.55, 1.6])
    rounds = sorted((m for m in run.methods if m.startswith("transfer_")),
                    key=lambda m: int(m.split("_")[-1]))
    doc.add_heading("Geometriyi güncellemenin etkisi", 2)
    doc.add_paragraph("İlk tur düşük yerel varyanslı bölgeleri tutarlı eşleşmelerden onarır. "
                      "Sonraki turlarda yeni görüntülerden disparite yeniden hesaplanır. "
                      "Karşıdan taşınan ayrıntının kaynağı özgün gözlemdir.")
    # Çok sayıda tur yeniden çalıştırılırsa ilk, orta ve son turu rapora al.
    if len(rounds) > 5:
        rounds = [rounds[0], rounds[len(rounds)//2], rounds[-1]]
    table(doc, ["Koşul", *(display_method(m) for m in rounds)], [
        [CONDITIONS[c], *(number(run.macro(c, m), True) for m in rounds)] for c in run.conditions()],
        [1.8] + [4.7/len(rounds)] * len(rounds))
    gap = run.macro("blur", "donor_detail") - run.macro("blur", "own_detail")
    change = run.macro("blur", rounds[-1]) - run.macro("blur", rounds[0])
    source(doc, f"Δ yüzde puan. Bulanık bölgede donörün kendi ayrıntısına göre farkı "
                f"{number(gap, True)} puan. Aynı bölgede son turun ilk tura göre farkı "
                f"{number(change, True)} puan.")


def repair_results(doc, run):
    section(doc, "3. Bulanıklığı bulma ve pozlamayı düzeltme")
    doc.add_paragraph("Hizalanmış 11×11 yamada donör görüntüye 0,8, 1,5 ve 2,5 çalışma pikseli "
                      "Gaussian bulanıklık uygulanır. Normalleştirilmiş korelasyonu yeterince "
                      "artıran ölçek, hedefte kaybolmuş olabilecek frekans bandını seçer. "
                      "Destek yetersizse aktarım yapılmaz. Tahmin, iki görünüm arasındaki bağıl "
                      "bulanıklığı anlatır. Doğal sahnenin mutlak lens bulanıklığını ölçmez.")
    doc.add_paragraph("Pozlama kolunda doygun olmayan güvenilir eşleşmelerden sağ gri düzeyi sola "
                      "taşıyan kazanç ve ofset kestirilir. Ağır artıklar düşük ağırlık alır. "
                      "Farklı uzamsal bloklarda medyan mutlak parlaklık farkı yeterince azalırsa "
                      "düzeltme kabul edilir. Birleşik kolda düzeltilmiş çift üzerinden bulanıklık aranır.")
    repairs = ("blur_transfer", "exposure", "exposure_blur")
    table(doc, ["Koşul", "Bulanıklık aktarımı", "Pozlama", "Birlikte"], [
        [CONDITIONS[c], *(number(run.macro(c, m), True) for m in repairs)]
        for c in run.conditions()], [1.7, 1.85, 1.45, 1.5])
    doc.add_paragraph("Bozuk bölgeyi bulma başarısı, disparite hatasından ayrı ölçüldü. "
                      "Aşağıda bütün görüntülerdeki seçilmiş sol pikseller toplanmıştır. Kesinlik, "
                      "seçilen piksellerin kaçının eklenen bozukluk içinde olduğunu; duyarlılık, "
                      "bu bozukluk içindeki piksellerin ne kadarının seçildiğini gösterir.")
    diagnostic_rows = read_csv(run.directory / "diagnostics.csv")
    items = []
    for cond in ("blur", "mixed"):
        subset = [r for r in diagnostic_rows if r["condition"] == cond]
        tp, fp, fn = [sum(int(r[k]) for r in subset) for k in ("tp", "fp", "fn")]
        items.append([CONDITIONS[cond], number(100*tp/(tp+fp)) if tp+fp else "—",
                      number(100*tp/(tp+fn)) if tp+fn else "—",
                      number(run.macro(cond, "blur_transfer", region="outside"), True)])
    table(doc, ["Bozukluk", "Kesinlik %", "Duyarlılık %", "Dış alanda Δ (puan)"], items,
          [1.55, 1.4, 1.45, 2.1])
    source(doc, "Temiz bölgede doğal optik bulanıklığın gerçek etiketi yoktur. Dolayısıyla "
                "dikdörtgen dışındaki bir seçim doğal bulanıklığa da karşılık gelebilir.")


def clean_results(doc, run):
    section(doc, "4. Özgün çiftlerde beş veri kümesi")
    doc.add_paragraph("Bu bölümde yapay bozulma uygulanmadı. Her satırdaki yöntem, o veri kümesinde "
                      "en düşük gözlenen ortalama hatayı verdi. Aynı veride yapılan bu sıralama "
                      "gelecek sahneler için doğrulanmış bir seçim kuralı oluşturmaz.")
    new_rows = []
    for d in run.datasets:
        candidates = [r for (ds, c, region, _), r in run.lookup.items()
                      if ds == d and c == "clean" and region == "all"]
        best = min(candidates, key=lambda r: (float(r["bad_macro_pct"]), r["method"] != "raw"))
        base = run.lookup[d, "clean", "all", "raw"]
        new_rows.append((DATASETS[d], number(base["bad_macro_pct"]), display_method(best["method"]),
                         number(best["bad_macro_pct"]), number(best["coverage_macro_pct"])))
    table(doc, ["Veri", "Ham %", "En düşük hatalı yöntem", "Hata %", "Kapsama %"],
          new_rows, [1.48, .76, 2.28, .86, 1.12])
    doc.add_heading("Fatih’in önceki 460 çiftlik deneyi", 2)
    doc.add_paragraph("Önceki deney aynı beş veri kümesinin standart çiftlerini veri kümesinin "
                      "çalışma çözünürlüğünde, 12 yöntemle değerlendirdi. Aşağıdaki eski puanlar "
                      "önceki karşılaştırma CSV’sinden alınmıştır. Finalde çözünürlük ve aday "
                      "yöntemler değiştiğinden sayısal farkı yalnız algoritmaya bağlayamayız.")
    historical = read_csv(PERSONAL_RESULTS / "archive" / "onceki_460_cift.csv")
    old = []
    for dataset in run.datasets:
        group = [row for row in historical if row["dataset"] == dataset]
        raw = next(r for r in group if r["method"] == "sgbm")
        best = min(group, key=lambda r: float(r["bad_macro_pct"]))
        name = {"adaptive_sgbm": "Ham / CLAHE aday seçimi", "bilateral_sgbm": "Bilateral"}[best["method"]]
        old.append((DATASETS[dataset], raw["pairs"], number(raw["bad_macro_pct"]), name,
                    number(best["bad_macro_pct"])))
    table(doc, ["Veri", "Çift", "Ham %", "Önceki en iyi yöntem", "Hata %"], old,
          [1.48, .63, .85, 2.67, .87])
    pub = next(r for r in historical if r["dataset"] == "kitti2015" and r["method"] == "sgbm")
    paragraph = doc.add_paragraph(f"KITTI 2015 için yayında RAFT-Stereo %{number(pub['raft_stereo_pct'])}, "
                                  f"Stereo Anywhere %{number(pub['stereo_anywhere_pct'])} Bad-3 bildiriyor. "
                                  "Bu değerler yayın protokolüne aittir. RAFT-Stereo’nun aynı girdilerdeki "
                                  "yerel çıkarımı, ortak test bölümünde ayrıca verildi. ")
    hyperlink(paragraph, "Stereo Anywhere, Tablo 2", PAPER_TABLE_URL)
    source(doc, "Önceki 33 çiftlik yerel deneyde bulanık bölgede sağdan aktarım %31,40, "
                "solun kendi ayrıntısı %35,96 hata verdi. Düşük kontrastta 9×9 normalizasyon "
                "%39,73’ü %18,53’e indirdi. Bu sonuçlar `onceki_33_cift.csv` dosyasındadır. "
                "Önceki deneyde hata eşiği çalışma görüntüsünde 2 pikseldi. "
                "460 çiftlik eski tarama `onceki_460_cift.csv` dosyasındadır.",
           PERSONAL_RESULTS / "archive")


def archive_receps(doc):
    section(doc, "Recep’in sonuçları aynı soruya ne söylüyor?")
    doc.add_paragraph("MGSR (field15b) sensör ve bulanıklık kestirimleri, iki yönlü rehber "
                      "eşleşme, ayrıntı aktarımı ve fotometrik kalibrasyonla iki renkli görüntü "
                      "üretir. Aşağıdaki yüzdeler Recep’in arşivindeki test kayıtlarındandır. "
                      "Kendi renkli SGBM’si, arama ayarları, giriş ölçeği ve referans maskesi "
                      "üzerinden hesaplanmıştır.")
    archive = {(r["suite"],r["group"]):r for r in read_csv(RESULTS / "recep_arsiv.csv")}
    cases = [("princeton","one_bad_day","Princeton, gündüz tek bozuk"),
             ("princeton","one_bad_night","Princeton, gece tek bozuk"),
             ("princeton","captured","Princeton, iki kamera aynı kötü hava"),
             ("princeton","clear","Princeton, iki kamera açık hava"),
             ("cross","all","Middlebury 2021, farklı pozlama"),
             ("m2021","all","Middlebury 2021, aynı pozlama")]
    table(doc, ["Recep’in arşiv grubu", "Çift", "Ham Bad-2 %", "MGSR Bad-2 %"], [
        (label,archive[s,g]["pairs"],number(archive[s,g]["raw_bad2"]),number(archive[s,g]["mgsr_bad2"]))
        for s,g,label in cases],
        [2.92, .66, 1.42, 1.5])
    doc.add_paragraph("Princeton’daki iki fiziksel test sahnesi birçok çekim ve hava durumu "
                      "kombinasyonu sağlar. Middlebury’de 344 farklı pozlama çifti 11 fiziksel "
                      "sahnenin 24 bakışından gelir. En belirgin kazanç tek kameranın gündüz "
                      "bozulduğu veya iki kameranın pozlamalarının ayrıştığı koşullarda görülür.")
    doc.add_paragraph("Recep’in geliştirme deneyinde 63 gürültülü çiftte ikinci onarım turu "
                      "hatayı %62,13’ten %62,55’e çıkardı. Başka bir geliştirme deneyinde, 169 "
                      "gürültülü çiftte bağımsız filtreleme %71,00, iki kameradan aktarım %62,88 "
                      "hata verdi. Bu iki sonuç, karşı kameranın varlığının ve işlemi tekrarlamanın "
                      "katkısını ayrı kontrollerle ölçmenin gerekçesidir.")
    source(doc, "Kaynak arşivini edinme bilgileri için `README.md` dosyasına bakın. Arşivdeki docs/EXPERIMENTS.md, docs/PROTOCOL.md "
                "ve results/hidden/ altındaki Princeton, cross ve m2021 field15b CSV’leri kullanıldı.",
           ROOT / "references")


def recovery_audit(doc):
    section(doc, "Bulanıklık genişliği ve piksel farkı doğru kestiriliyor mu?")
    blur = read_csv(PERSONAL_RESULTS / "onarim_tanisi_bulaniklik.csv")
    expo = read_csv(PERSONAL_RESULTS / "onarim_tanisi_pozlama.csv")
    doc.add_paragraph("Beş veri kümesinden ikişer gerçek çifte, düzeyi bilinen bozulmalar "
                      "eklendi. Aynı görüntünün farklı sürümleri eşlendiği için bu tanı temiz "
                      "koşulu da içerir. Seçilen 10 çift genel performansın bağımsız testi olarak kullanılmamalı.")
    by_sigma = defaultdict(list)
    for row in blur:
        by_sigma[float(row["injected_sigma_work_px"])].append(row)
    blur_table = []
    for sigma, group in sorted(by_sigma.items()):
        def avg(key):
            return number(mean(float(r[key]) for r in group))
        blur_table.append((number(sigma), avg("flagged_inside_pct"), avg("flagged_outside_pct"),
                           avg("selected_exact_sigma_roi_pct") if sigma else "—",
                           sum(float(r["roi_bad_after"]) < float(r["roi_bad_raw"]) for r in group)))
    table(doc, ["Eklenen σ (px)", "İçte seçilen %", "Dışta seçilen %", "Seçilende doğru σ %", "İyileşen çift"],
          blur_table, [1.06, 1.32, 1.35, 1.56, 1.21])
    doc.add_paragraph("Sütunlar sahne oranlarının ortalamasıdır. Doğru σ oranı sadece bölgede "
                      "seçilmiş pikseller üzerindedir. Düz alanlarda, örtülmelerde veya zayıf "
                      "eşleşmede yöntem bulanıklığı tanımlamak için yeterli destek bulamayabilir.")
    doc.add_heading("Hizalı piksel şiddetleri", 2)
    doc.add_paragraph("Sağ kameraya bilinen kazanç ve ofset eklendi. Modelin eşleme katsayıları "
                      "kendi stereo rehberinden kestirildi. Uydurmanın dışında bırakılan bloklarda "
                      "referans dispariteyle aynı fiziksel yüzeye gidilerek iki gri değer arasındaki "
                      "medyan mutlak fark ölçüldü. Rapor satırları bu medyanların sahne ortalamasıdır.")
    by_gain = defaultdict(list)
    for row in expo:
        by_gain[(float(row["right_injected_gain"]), float(row["right_injected_offset"]))].append(row)
    exposure_table = []
    for (gain, offset), group in sorted(by_gain.items()):
        accepted = sum(int(r["accepted"]) for r in group)
        exposure_table.append((number(gain), number(offset), f"{accepted}/{len(group)}",
                               number(mean(float(r["gt_warp_median_before"]) for r in group)),
                               number(mean(float(r["gt_warp_median_after"]) for r in group))))
    table(doc, ["Sağ kazanç", "Ofset", "Kabul", "Önce (gri düzey)", "Sonra"], exposure_table,
          [1.3, 1.1, 1.05, 1.75, 1.3])
    source(doc, "Temiz kontrol kazanç 1 / ofset 0 satırıdır. Referansla aynı koordinata taşınan iki "
                "kamera, bozulma eklenmeden önce de farklı parlaklık gösterebilir. Kaynaklar: "
                "`onarim_tanisi_bulaniklik.csv` ve `onarim_tanisi_pozlama.csv`.", PERSONAL_RESULTS)


def paired_recep(doc):
    section(doc, "İlk aday taramasında 41 çift/koşul üzerinde MGSR ve SGBM")
    records = read_csv(RESULTS / "recep_local_summary.csv")
    doc.add_paragraph("MGSR’nin özgün görüntü onarımı 41 yerel çift/koşulda yeniden çalıştırıldı. "
                      "Aşağıdaki dört yöntem aynı sol referansla ve aynı gri, üç yönlü SGBM "
                      "ile puanlandı. Arşivdeki renkli SGBM protokolünün sonuçları ayrı tutuldu.")
    suites = {"mb21_default": "2021, standart", "mb14_perfect_default": "2014, standart",
              "mb14_trainingH_EL": "2014 H, E/L ve kontroller", "mb21_controlled": "2021, yapay bozulma"}
    index = {(r["suite"],r["group"],r["region"],r["method"]):r for r in records
             if r["matcher"] == "final_gray"}
    table(doc, ["Veri", "Çift", "Ham %", "MGSR %", "Bulan. aktarım %", "Pozlama %"], [
        [name, index[s, "all", "all", "raw"]["pairs"],
         *(number(index[s, "all", "all", m]["bad2_macro"]) for m in ["raw","mgsr","blur_transfer","exposure"])]
        for s, name in suites.items()], [1.65,.62,.8,.88,1.43,1.12])
    items = []
    for s, group, region, m in index:
        if s == "mb21_controlled" and m == "raw" and group != "all" and region in {"roi", "all"}:
            items.append([CONDITIONS.get(group, group), {"roi":"Bozuk bölge","all":"Tüm kare"}[region], index[s,group,region,m]["pairs"],
                          *(number(index[s,group,region,a]["bad2_macro"]) for a in ["raw","mgsr","exposure_blur"])])
    doc.add_heading("Üç sahnede ortak bozulma deneyi", 2)
    table(doc, ["Koşul", "Bölge", "Çift", "Ham %", "MGSR %", "Birleşik %"],
          sorted(items), [1.65, .85, .65, 1.05, 1.05, 1.25])
    def bad(condition, region, method):
        return number(index["mb21_controlled", condition, region, method]["bad2_macro"])
    doc.add_paragraph(f"Üç sahnenin bulanık bölgesinde üçüncü tur aktarım %{bad('blur','roi','transfer_3')}, "
                      f"karşı ayrıntı %{bad('blur','roi','donor_detail')} hata verdi. Kontrast "
                      f"kaybında yerel normalizasyon %{bad('contrast','roi','normalize')}; genel "
                      f"pozlamada yalnız kazanç/ofset düzeltmesi %{bad('exposure','all','exposure')}. "
                      "Her koşulda yalnız üç sahne bulunduğu için bu sıralama dar örnekleme aittir.")
    doc.add_paragraph("Yapay bulanıklık ve kontrastın bozuk bölgesindeki sonuçlar tüm görüntüye "
                      "göre daha büyük değişim gösterebilir. Middlebury 2014 H grubunda iki "
                      "standart kontrol ve üç gerçek E/L çifti vardır. E farklı pozlama, L farklı "
                      "aydınlatma demektir. Ölçü 2014 H pikselidir; farklı çözünürlük ve maske "
                      "nedeniyle buradaki 24 standart 2021 çifti eski 344 farklı pozlamalı çiftin "
                      "yerini tutmaz.")
    source(doc, "Çift ölçümleri `recep_local_pairs.csv`, grup ölçümleri `recep_local_summary.csv`, "
                "arşiv değerleri `recep_arsiv.csv` dosyasındadır. Eşli yerel koşulun rengi "
                "ve piksel eşiği raporda belirtilen protokole aittir.", RESULTS)


def final_takeaways(doc, run):
    section(doc, "Sonuçların kapsamı ve önerilen ek yöntem")
    doc.add_heading("Görüntü kılavuzlu ağırlıklı medyan", 2)
    par = doc.add_paragraph("Son SGBM çıktısında, 3×3 komşuluğun çoğunluğundan ayrılan geçerli "
                             "piksel yeniden değerlendirildi. Parlaklığı ve konumu benzer komşular "
                             "medyanda daha çok ağırlık alır. Boş dispariteler korunur. ")
    hyperlink(par, "Ma ve arkadaşlarının ağırlıklı medyan çalışması",
              "https://www.cv-foundation.org/openaccess/content_iccv_2013/html/Ma_Constant_Time_Weighted_2013_ICCV_paper.html")
    par.add_run(" bu küçük kontrol kolunun dayanağıdır.")
    delta_clean = format(run.macro("clean","edge_median"),"+.4f").replace(".",",")
    delta_blur = format(run.macro("blur","edge_median"),"+.4f").replace(".",",")
    doc.add_paragraph("Temiz çiftlerde ve bulanık bölgelerde ham SGBM’ye göre eşit-küme ortalama "
                      f"farkı sırasıyla {delta_clean} ve {delta_blur} yüzde puandır. "
                      "Bu müdahale görüntüyü onarmadan disparite haritasını değiştirir.")
    doc.add_heading("Hangi sonuç ne kadar taşınabilir?", 2)
    doc.add_paragraph("Gerçek görüntülere sayısal bozulma eklemek, konumu ve şiddeti bilinen bir "
                      "deney sağlar. Sensör titreşimi, hareket bulanıklığı ve uzamsal olarak "
                      "değişen gerçek optik bulanıklık aynı dağılımdan gelmeyebilir. Girdi "
                      "çözünürlüğü değiştiğinde sigma, filtre boyutu ve arama genişliği de yeni "
                      "ölçekte yorumlanmalıdır.")
    doc.add_paragraph("Recep’in DrivingStereo geliştirme kaydında yağmurlu 500 karede Bad-2 "
                      "%47,63 → %44,09, sisli 500 karede %44,74 → %44,67. StereoWaterdrop’ta "
                      "R1 kuru mercek tahminiyle uyuşmazlığı ölçer. Bu değer gerçek disparite "
                      "Bad-2 ile karşılaştırılamaz. Princeton ve gerçek 2021 çoklu pozlama "
                      "çekimleri için özgün kayıtlara başvuruldu. Bu finalde yeniden işlenen "
                      "ETH3D, KITTI ve Middlebury deneyleri yukarıda tanımlanan ölçektedir. "
                      "Recep’in eski Middlebury 2005/06, Spring ve RobustSpring geliştirme "
                      "serileri burada yeni eşli test sağlamadı.")
    doc.add_heading("Gelecek deney", 2)
    p = doc.add_paragraph("Önce yerel ve küresel pozlama farkını ayrı pozlanmış yeni fiziksel "
                          "sahnelerde karşılaştırın. Çeyrek, yarım ve tam ölçekte aynı çiftleri "
                          "işleyerek arama alanı ile müdahale boyutunu ayrı kontrol edin. "
                          "Düşük ışık genellemesi için ")
    hyperlink(p, "DSEC’in RGB referanslı dizileri", "https://dsec.ifi.uzh.ch/data-format/")
    p.add_run(" sürüş bazında ayrılabilir. Aydınlık ve karanlık sonuçları ayrı verin.")
    source(doc, "İlgili kaynaklar ve her yöntemin ders konularıyla ilişkisi `LITERATUR.md` dosyasındadır. "
                "Filtre ve yöntem ayarları bu çalışmada eğitimle öğrenilmedi.", PERSONAL)


PAPER_TABLE_URL = "https://arxiv.org/html/2412.04472v2#S5.T2"
# Bartolomei ve ark., CVPR 2025, Tablo 2: örtülme durumuyla ayrılmamış All sütunları.
# Aşağıdaki değerler DATASETS sırasındadır. Yerel çıkarım sonucuyla karıştırılmaz.
TABLE2 = {
    "RAFT-Stereo": (11.15, 12.05, 2.59, 4.80, 5.44),
    "Stereo Anywhere": (6.96, 7.97, 1.66, 3.90, 3.93),
}
SHORT_HEADERS = ("MB14 H", "MB21", "ETH3D", "KITTI12", "KITTI15")


def common_inputs(doc):
    """Sabit dosya adlarının yanında koşunun gerçek çift ve yöntem sayısını doğrula."""
    directory = RESULTS / "ortak_test"
    meta = json.loads((directory / "run.json").read_text(encoding="utf-8-sig"))
    manifest = read_csv(directory / "manifest.csv")
    records = read_csv(directory / "summary.csv")
    lookup = {(r["dataset"], r["method"]): r for r in records}
    expected = {d: sum(r["dataset"] == d for r in manifest) for d in DATASETS}
    if len(set(r["case_id"] for r in manifest)) != len(manifest):
        raise ValueError("Ortak testte aynı kimlikle birden fazla kayıt var.")
    if any(int(lookup[d, m]["pairs"]) != n for d, n in expected.items() for m in meta["methods"]):
        raise ValueError("Yöntemlerin sahne sayıları ortak çift manifestiyle uyuşmuyor.")
    section(doc, "Ortak test görüntüleri, referanslar ve maskeler")
    doc.add_paragraph(f"Recep’in dondurulmuş MGSR sürümü ve Fatih’in {len(meta['methods'])-1} "
                      f"kolu aynı {len(manifest)} standart çiftte yeniden çalıştırıldı. Bu bölümde "
                      "temiz koşul, görüntülere deney amaçlı ek bozulma uygulanmadığı anlamına gelir. "
                      "Her çift için sol ve sağ girdi, referans disparite ve puanlama maskesi "
                      "ayrı ayrı SHA-256 ile tanımlandı. İki yöntemin ayrı kopyalarla aldığı girdiler "
                      "aynı içeriğe sahip. Onarımdan çıkan görüntülerin farklı olması deneyin amacıdır.")
    doc.add_paragraph(f"Her iki uygulamada çalışma genişliği en çok {meta['max_width']} piksel. "
                      "MGSR çıktısı ve Fatih’in yöntemleri aynı gri, üç yönlü, 5×5 SGBM ile ölçüldü. "
                      "Sonlu, pozitif ve 5.000 pikselin altındaki referanslar değerlendirildi. "
                      "Eksik tahmin hata sayıldı. Paydada her yöntem aynı referans piksellerini kullandı. "
                      "Her çiftin yüzde hatası önce ayrı hesaplandı, sonra veri kümesinde çiftler "
                      "eşit ağırlıkla ortalandı.")
    doc.add_heading("Yazarların yayımladığı sayılar ve bu bilgisayardaki deney", 2)
    doc.add_paragraph("İlk iki sonuç sütunu ortak yerel çalıştırmadır. Son iki sütun "
                      "Bartolomei ve arkadaşlarının hedef veri üzerinde ek eğitim yapmadan değerlendirdiği "
                      "modellerin yayımlanmış All skorlarıdır. Seçilen yerel kollar için tam döküm "
                      "izleyen tabloda yer alır. Tüm hücreler hata yüzdesidir.")
    rows = []
    for j, (d, label) in enumerate(DATASETS.items()):
        raw, mgsr = lookup[d, "raw"], lookup[d, "mgsr"]
        rows.append((label, expected[d], f"Bad-{raw['threshold_px']}",
                     number(raw["bad_macro_pct"]), number(mgsr["bad_macro_pct"]),
                     number(TABLE2["RAFT-Stereo"][j]), number(TABLE2["Stereo Anywhere"][j])))
    table(doc, ["Veri", "Çift", "Ölçü", "Ham SGBM", "MGSR", "RAFT¹", "Stereo Anywhere¹"],
          rows, [1.38,.55,.80,.96,.82,.83,1.16])
    p = doc.add_paragraph("¹ Yayımlanmış değerler. Makale Middlebury 2014 H, Middlebury 2021, "
                          "ETH3D ve KITTI’nin etiketli gerçek çiftlerinde aynı eşik adlarını kullanır. "
                          "Çalışmamız 384 piksele küçültür. Yazarların görüntü baytları, maskesi ve "
                          "seyrek tahmin davranışı bizim kayıtlarımızla bire bir doğrulanmadı. "
                          "Yayının RAFT satırı, yazarların RAFT-Stereo değerlendirmesidir. ")
    hyperlink(p, "Bartolomei ve ark., §5.2 ve Tablo 2", PAPER_TABLE_URL)
    doc.add_paragraph("Örneğin Adirondack çifti için kaynaklar im0.png, im1.png ve disp0GT.pfm "
                      "dosyalarıdır. Aynı kayıt, üç dosyanın özgün baytlarını, işlenen görüntüleri ve "
                      "puanlanan maskeyi tek bir çift kimliğine bağlar. KITTI’de görüntü ve referans "
                      "için aynı yola ait kare kimliği kullanılır. Veri sağlayıcılarının yerelde "
                      "etiketleri açık bölümleri bu çalışmada test amaçlı kullanıldı. Bunlar gizli "
                      "test sunucusuna gönderilmiş sonuçlar değildir.")
    source(doc, "`source_manifest.csv` 1.380 kaynak görüntü ve etiket kaydını, "
                "`manifest.csv` 460 çalışma çiftini, `run.json` ise kullanılan kod sürümlerini tanımlar. "
                "`fatih_recep_makaleler.csv` her Fatih kolunu, eşlenmiş MGSR sonucunu ve ilgili yayın "
                "değerlerini aynı satırda verir.", COMMON_RESULTS)

    section(doc, "Her final yönteminin aynı çiftlerdeki hatası")
    doc.add_paragraph("Her sütunda aynı çiftlerin sonuçları bulunur. Birinci satır Recep’in "
                      "MGSR çıktısıdır. İzleyen satırlar Fatih’in sabit SGBM başlangıcını ve "
                      "koddaki adlarıyla tüm yöntemleri verir. Küçük değer daha iyidir.")
    source(doc, "Çift başına değişimler ve kapsama oranları `pairs.csv` "
                "ve `summary.csv` içinde kayıtlıdır.", COMMON_RESULTS)
    method_order = ["mgsr", *(m for m in meta["methods"] if m != "mgsr")]
    table(doc, ["Yöntem", *SHORT_HEADERS], [
        ("Recep · mgsr" if m == "mgsr" else m,
         *(number(lookup[d, m]["bad_macro_pct"]) for d in DATASETS)) for m in method_order],
         [1.78,.94,.94,.94,.95,.95])
    doc.add_heading("MGSR’ye göre fark ve kapsam", 2)
    rowdata = []
    for d, label in DATASETS.items():
        best = min((lookup[d,m] for m in method_order if m != "mgsr"), key=lambda r: float(r["bad_macro_pct"]))
        rowdata.append((label, best["method"], number(best["delta_mgsr_pp"], True),
                        number(best["coverage_macro_pct"]), number(lookup[d,"mgsr"]["coverage_macro_pct"])))
    table(doc, ["Veri", "En düşük yerel hata", "Δ hata (puan)", "Kapsama %", "MGSR kapsama %"],
          rowdata, [1.4,1.6,1.08,1.12,1.3])
    source(doc, "Δ hata = ilgili kolun ortalaması − MGSR ortalaması. En iyi kol, ölçümden sonra "
                "küme başına seçildi. Bu özet, bozulmayı veya veri kümesini otomatik teşhis eden "
                "tek bir modelin performansını ölçmez.")
    same = [lookup[d, "exposure"] for d in DATASETS]
    improved, tied, worsened = (sum(int(r[k]) for r in same)
                                for k in ("wins_mgsr", "ties_mgsr", "losses_mgsr"))
    doc.add_paragraph(f"Karşılaştırma bütün çiftlerde tek bir Fatih yöntemiyle sabitlendiğinde "
                      f"pozlama kolu MGSR’ye göre {improved} çiftte daha düşük, {tied} çiftte eşit, "
                      f"{worsened} çiftte daha yüksek hata üretti. Bu sayılar ortak standart "
                      "çiftler içindir. Yapay pozlama değişimi uygulanan test aşağıda ayrıca incelenir.")


def paired_damage(doc):
    """MGSR ve Fatih'in aynı bozuk piksellerde ölçülen farklarını yaz."""
    directory = RESULTS / "ortak_test"
    all_rows = read_csv(directory / "kosul_ozet.csv")
    labels = [("blur", "Bulanık"), ("contrast", "Kontrast"), ("noise", "Gürültü"),
              ("mixed", "Karma"), ("exposure", "Pozlama")]
    cells = {(r["condition"], r["method"]): r for r in all_rows if r["dataset"] == "bes_kume"
             and r["region"] == ("all" if r["condition"] == "exposure" else "roi")}
    methods = json.loads((directory / "run.json").read_text(encoding="utf-8-sig"))["methods"]
    counts = {int(row["pairs"]) for row in cells.values()}
    if len(counts) != 1:
        raise ValueError("Kontrollü karşılaştırmada yöntemlerin örnek sayıları farklı.")
    size = counts.pop()
    section(doc, "Aynı bozulmayı alan MGSR ve 15 aday yöntem")
    doc.add_paragraph(f"Beş veri kümesinden toplam {size} standart çift kullanıldı. Her çifte beş "
                      f"bozulma uygulandı ve iki proje aynı {size*len(labels)} çift/koşulu işledi. "
                      "Sol görüntüdeki bozuk dikdörtgende hata ölçüldü. Tüm sol kamerayı etkileyen "
                      "pozlama değişiminde ölçüm tüm kareyi kapsadı. Aşağıdaki değerler yöntemin "
                      "hatasından MGSR hatasının çıkarılmasıyla elde edildi. Negatif değer "
                      "Fatih’in kolunda daha az hatalı veya boş piksel olduğunu gösterir.")
    table(doc, ["Fatih’in kolu", *(label for _, label in labels)], [
        [name, *(number(cells[c,name]["delta_mgsr_pp"], True) for c,_ in labels)]
        for name in methods if name != "mgsr"], [1.6,.97,.98,.98,.98,.99])
    examples = [("blur","transfer_3"), ("contrast","normalize"), ("exposure","exposure")]
    for cond, method in examples:
        r = cells[cond, method]
        doc.add_paragraph(f"{CONDITIONS[cond]} koşulunda {display_method(method).lower()} "
                          f"ile MGSR arasındaki fark {number(r['delta_mgsr_pp'], True)} "
                          f"puan. Fatih’in kolu {r['wins_mgsr']} çiftte daha düşük, "
                          f"{r['ties_mgsr']} çiftte aynı, {r['losses_mgsr']} çiftte daha yüksek hata üretti.")
    source(doc, "Her kümede aynı sayıda çift vardır. Kaynak görüntüye göre tanımlanan eşikler "
                "Middlebury’de 2, ETH3D’de 1, KITTI’de 3 pikseldir. Sütunlar bu eşikler altındaki "
                "eşlenmiş farkların ortalamasını verir. Çift sonuçları ve maskelerin kimlikleri "
                "`kosul_ciftler.csv` ve `kosul_manifest.csv` dosyalarında yer alır.", COMMON_RESULTS)


def original_pair_evidence(doc):
    rows = read_csv(RESULTS / "ortak_test" / "onceki_41_manifest.csv")
    cols = ("suite", "scene", "frame", "kind", "level", "views")
    count = len({tuple(r[k] for k in cols) for r in rows})
    verified = sum(int(r["verified_metric_rows"]) for r in rows)
    doc.add_paragraph(f"Önceki {count} çift/koşul da özgün okuyucudan yeniden kuruldu. "
                      f"{len(rows)} olgu/bölge için görüntü, referans ve maske kimlikleri kaydedildi "
                      f"ve {verified} eski yöntem/ölçüm kaydı yeniden hesaplanan değerlerle "
                      "karşılaştırıldı. Bozuk alanı ve çevresini ayrıca puanlamak yeni sahne eklemez.")
    source(doc, "`onceki_41_manifest.csv` önceki eşli deneyin denetim kaydıdır. "
                "Tekil arşiv imzası kontrolü Recep’in eski benchmark satırlarını kapsar. "
                "Yeni SHA-256 özetleri ise ortak yerel girdilerin izlenmesini sağlar.", COMMON_RESULTS)


def hcs_scene_comparison(doc):
    """Sahne adına göre kaynak tabloya bağlanmış yayımlanmış HCS değerleri."""
    rows = read_csv(RESULTS / "ortak_test" / "hcs_eslesmesi.csv")
    section(doc, "Middlebury 2014 H üzerinde sahne sahne karşılaştırma")
    doc.add_paragraph("Shabanian ve Balasubramanian’ın Tablo 5’i 15 sahnenin ayrı Bad-2 "
                      "değerini yayınlıyor. Aşağıdaki yerel koşu görüntüleri önceki 384 piksellik "
                      "sınır olmadan, dağıtılan trainingH boyutunda işledi. Recep ve Fatih için "
                      "girdi, maske, eşik, gri SGBM ve ortalama kuralı aynıdır. Fatih’in pozlama "
                      "kolu bütün satırlarda sabit tutuldu. Her sahne için yeniden bir kazanan seçilmedi.")
    table(doc, ["Sahne", "Yayın: HCS", "Ham SGBM", "Recep: MGSR", "Fatih: pozlama"],
          [(r["scene"], number(r["hcs_published_bad02"]), number(r["raw"]),
            number(r["mgsr"]), number(r["exposure"])) for r in rows],
          [1.42,1.22,1.22,1.29,1.35])
    hcs_macro = mean(float(r["hcs_published_bad02"]) for r in rows if r["scene"] != "AVG")
    published = next(r["hcs_published_bad02"] for r in rows if r["scene"] == "AVG")
    p = doc.add_paragraph("HCS’nin çalışma çözünürlüğü ve eksik tahmin politikası tam doğrulanamadı. "
                          f"Yazarların AVG satırı %{number(published)}. Yayımlanan 15 sahne "
                          f"yüzdesinin basit ortalaması %{number(hcs_macro)}. Fark iki ondalık "
                          "basamağa yuvarlamayla açıklanamayacak kadar büyük; kaynak gerekçe vermiyor. "
                          "Yerel AVG, sahnelere eşit ağırlık verir. "
                          "Kaynak tablodaki “Jadelant” yazımı dağıtımdaki tekil “Jadeplant” sahnesine eşlendi. ")
    hyperlink(p, "Shabanian ve Balasubramanian (2021), Tablo 5",
              "https://doi.org/10.2352/ISSN.2470-1173.2021.2.SDA-059")
    source(doc, "`hcs_eslesmesi.csv` her sahne ve AVG satırı için Fatih’in "
                "tüm yöntemlerini, MGSR’yi ve yayın değerini birlikte içerir.", COMMON_RESULTS)


def published_protocols(doc):
    section(doc, "Benzer yöntemler hangi veri ve ölçüyle sınandı?")
    papers = read_csv(RESULTS / "ortak_test" / "literatur_protokolleri.csv")
    doc.add_paragraph("Aynı veri kümesinin farklı çekimlerinde, farklı şiddette bozulma veya "
                      "farklı hata tanımıyla yapılan ölçümler ayrı deneylerdir. Aşağıdaki "
                      "sonuçlar, benzerlik kurulan yöntem bileşeni ve deney kapsamıyla verilmiştir.")
    table(doc, ["İlgili proje kolu", "Yayın deneyi ve sonuç", "Birlikte okurken"], [
        ("Ham SGBM ve maliyet toplama", "Einecke ve Eggert, Middlebury v3 beta "
         "training H, Tablo III: MBM %19,8 ve SGM %17,6 Bad-2.",
         "Resmî sunucu tam çözünürlükte puanlar ve sahneleri ağırlıklandırır. Biz H görüntü "
         "pikselinde eşikler ve sahnelere eşit ağırlık veririz."),
        ("Sabit filtreler: ham, bilateral; CLAHE, normalizasyon ve keskinleştirme kontrolleri",
         "Sánchez Trejo ve ark., KITTI 2015 Tablo 3: bilateral 8723,74; filtresiz 8723,78 (yayının MAE ölçeği).",
         "Filtre başına 400 çift bildiriliyor. Kimlikler ve ölçek doğrulanamadı. Bizde 200 etiketli çift ve Bad-3 var."),
        ("Tekrarlı ve karşıdan aktarım: transfer_1–3, own_detail, donor_detail, donor_opening",
         "Jiao ve ark., KITTI ve Gaussian gürültüsü (σ=25). Şekil 17 alt örneğinde ortak stereo/gürültü giderme Bad-3 %17,86.",
         "Tek örnek. Aynı maske, gerçeklenmiş gürültü ve morfolojik açmayı tek tek sınayan yayın sonucu bulunmadı."),
        ("Bulanıklık kestirimi ve aktarım: blur_transfer, exposure_blur",
         "Zhu, Tan ve Li, Middlebury 2021. Tablo 3’teki dört satırın eşit ağırlıklı mismatch ortalaması %29,22 → %26,62.",
         "Artroom, Curule, Skiboots, Traproom aileleri ortak. Çekim numarası, eşik, maske ve bozuk görüntü kimliği belirsiz."),
        ("Kameralar arası pozlama: exposure, exposure_blur",
         "Hirschmüller ve Scharstein, altı fiziksel Middlebury sahnesinde pozlama/ışık çiftleri ile Census ve diğer eşleşme maliyetlerini karşılaştırdı.",
         "Örtülmeyen piksellerde Bad-1 de raporlanıyor. Çalışmamızın aynı pikselleri için ortak Bad-2 değeri yok."),
        ("Disparite son işlemi: edge_median",
         "Ma ve ark., Tsukuba, Şekil 1. Ağırlıklı medyanın eklendiği örnekte Bad-1 %4,68 → %1,66.",
         "Tsukuba bu koşunun içinde yok. Yayının başlangıç haritası ve delik doldurması farklı."),
    ], [1.6,2.62,2.28])
    doc.add_paragraph("Her projede aynı maskede ölçülmüş değerler ortak test tablolarında yer alır. "
                      "Özellikle kendi ayrıntısı–donör ayrıntısı karşılaştırması ve morfolojik açma "
                      "için literatür eşlemesi, aynı yöntemin yayımlanmış bir replikasyonu sayılmaz.")
    for prefix in ("Einecke", "Sánchez", "Jiao", "Zhu,", "Hirschmüller", "Ma ve"):
        r = next(item for item in papers if item["paper"].startswith(prefix))
        p = doc.add_paragraph(style="Caption")
        hyperlink(p, f"{r['paper']} ({r['year']}) · {r['table_or_figure']}", r["source_url"])
    source(doc, "Her çalışmanın veri bölümü, maske, eşik, kaynak tablosu ve birimi "
                "`literatur_protokolleri.csv` içinde kayıtlıdır.", COMMON_RESULTS)


def matched_raft(doc):
    directory = RESULTS / "ortak_test"
    full_mb14 = directory / "raft_middlebury2014"
    model = "raft_stereo_sceneflow"
    meta = json.loads((directory / "raft_run.json").read_text(encoding="utf-8-sig"))
    subsets = [(d, DATASETS[d], directory) for d in DATASETS]
    subsets.append(("middlebury2014", "MB14 H, tümü", full_mb14))
    columns = [{r["method"]: r for r in read_csv(path / "raft_subset_summary.csv")
                if r["dataset"] == dataset} for dataset, _, path in subsets]
    methods = json.loads((directory / "run.json").read_text(encoding="utf-8-sig"))["methods"]
    order = [model, "mgsr", *(m for m in methods if m != "mgsr")]
    rows = [[("RAFT-Stereo" if method == model else method),
             *(number(c[method]["bad_macro_pct"]) for c in columns)] for method in order]
    section(doc, "Öğrenilmiş bir modeli aynı girdilerde çalıştırma")
    doc.add_paragraph("Aşağıdaki RAFT-Stereo sonuçları yerel çıkarımdan geldi. Aynı görüntü "
                      "çiftleri, aynı maskeler ve aynı Bad-k puanlayıcısı MGSR’ye ve Fatih’in tüm "
                      "yöntemlerine uygulandı. Öğrenilmiş model iki renkli görüntüyü alır. Klasik "
                      "kollar sonuçlarını ortak gri SGBM ile üretir. Tüm hücreler yerel Bad-k yüzdesidir.")
    table(doc, ["Yerel yöntem", *SHORT_HEADERS, "MB14 H tümü"], rows, [1.52,.83,.83,.8,.83,.83,.86])
    coverage = [float(c[model]["coverage_macro_pct"]) for c in columns]
    coverage_text = (f"%{number(coverage[0])}" if min(coverage) == max(coverage) else
                     f"%{number(min(coverage))}–%{number(max(coverage))}")
    doc.add_paragraph(f"İlk beş veri sütununun her birinde önceden tohumla seçilmiş üç çift bulunur. "
                      f"Son sütun aynı çözünürlükte 15 Middlebury 2014 H çiftinin tamamını içerir. "
                      f"İlk sütundaki üç çift bu 15 çiftin içindedir. RAFT’ın geçerli referanstaki "
                      f"kapsaması grup ortalamalarında {coverage_text}. "
                      f"Çıkarım, Scene Flow üzerinde "
                      f"eğitilmiş {meta['checkpoint']} ağırlığı ve {meta['iterations']} güncelleme "
                      f"ile, en çok {meta['width']} piksel genişlikte yapıldı.")
    mb14 = read_csv(full_mb14 / "raft_subset_summary.csv")
    local = next(r for r in mb14 if r["method"] == model)
    doc.add_paragraph(f"Middlebury 2014 H’de RAFT için yayımlanan %{number(TABLE2['RAFT-Stereo'][0])} "
                      f"ve 15 çiftlik yerel %{number(local['bad_macro_pct'])} iki ayrı ölçümdür. "
                      "Yerel değer ~384 pikseldeki ortak protokole, yayın değeri yazarların kendi "
                      "testine aittir. Bu fark, model eğitiminin veya tek bir ayarın etkisini yalıtmaz.")
    p = doc.add_paragraph("Model kaynağı: ")
    hyperlink(p, "RAFT-Stereo, yazar deposu ve yayımlanan ağırlıklar",
              "https://github.com/princeton-vl/RAFT-Stereo")
    source(doc, "`raft_subset_summary.csv` ile `raft_middlebury2014/raft_subset_summary.csv` "
                "15 adayın tümünü, MGSR’yi ve RAFT’ı içerir. Görüntü, referans ve maske "
                "kimlikleri `raft_pairs.csv` ve `raft_middlebury2014/raft_pairs.csv` "
                "dosyalarındadır. Ağırlık ve kaynak kod kimlikleri `raft_run.json` ve "
                "`raft_middlebury2014/raft_run.json` dosyalarındadır.", COMMON_RESULTS)


def save_markdown(doc):
    """Aynı raporu VS Code önizlemesinde okunabilecek Markdown olarak da sakla."""
    blocks = []
    for block in doc.element.body:
        if block.tag == qn("w:tbl"):
            rows = []
            for row in block.findall(qn("w:tr")):
                cells = ["".join(cell.itertext(qn("w:t"))).replace("|", r"\|")
                         for cell in row.findall(qn("w:tc"))]
                rows.append("| " + " | ".join(cells) + " |")
            count = len(block.find(qn("w:tr")).findall(qn("w:tc")))
            rows.insert(1, "| " + " | ".join(["---"] * count) + " |")
            blocks.append("\n".join(rows))
        elif block.tag == qn("w:p"):
            style = block.find("./w:pPr/w:pStyle", namespaces={"w": qn("w:p").split("}")[0][1:]})
            prefix = {"Title":"# ", "Heading1":"## ", "Heading2":"### "}.get(
                style.get(qn("w:val")) if style is not None else "", "")
            parts = []
            for content in block:
                words = "".join(content.itertext(qn("w:t")))
                if content.tag == qn("w:hyperlink"):
                    url = doc.part.rels[content.get(qn("r:id"))].target_ref
                    words = f"[{words}]({url})"
                parts.append(words)
            text = "".join(parts).strip()
            if text:
                blocks.append(prefix + text)
    (REPORTS / "FINAL_RAPOR.md").write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def main():
    run = Measurements(PERSONAL_RESULTS / "full")
    doc = make_document()
    selected = selected_methods(doc)
    recep_selected_tables(doc, selected)
    study_design(doc, run, run)
    fixed_results(doc, run)
    transfer_results(doc, run)
    repair_results(doc, run)
    recovery_audit(doc)
    clean_results(doc, run)
    archive_receps(doc)
    paired_recep(doc)
    original_pair_evidence(doc)
    common_inputs(doc)
    paired_damage(doc)
    matched_raft(doc)
    hcs_scene_comparison(doc)
    published_protocols(doc)
    final_takeaways(doc, run)
    # Önce tamamlanmış DOCX paketini yaz. Windows açık Word dosyasını kilitlerse
    # okuyucunun oturumuna dokunmadan aynı içeriği ayrı bir adla yayımla.
    REPORTS.mkdir(exist_ok=True)
    destination = REPORTS / "FINAL_RAPOR.docx"
    with NamedTemporaryFile(dir=REPORTS, prefix="rapor-", suffix=".tmp", delete=False) as out:
        temporary = Path(out.name)
    try:
        doc.save(temporary)
        try:
            temporary.replace(destination)
        except PermissionError:
            destination = REPORTS / "FINAL_RAPOR_guncel.docx"
            temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    save_markdown(doc)
    print(destination)


if __name__ == "__main__":
    main()
