#!/usr/bin/env python3
"""Enrich mailler.csv with company metadata and rule-based personalization."""
import csv
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from bs4 import BeautifulSoup

from yardimci import kisa_ad, tr_kucuk
from mail_bul import csv_ayirici, sayfa_getir

FREEMAIL = {"gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "yandex.com", "yandex.com.tr",
            "icloud.com", "live.com", "hotmail.com.tr", "outlook.com.tr", "yahoo.com.tr", "msn.com"}
ATLA_LOCAL = {"muhasebe", "fatura", "accounting", "finans", "satis", "satinalma", "teknopark", "noreply", "no-reply"}

AI_ANAHTAR = ["yapay zeka", "yapay zekâ", "artificial intelligence", "machine learning", "makine öğren",
              "derin öğren", "deep learning", "veri bilim", "data science", "görüntü işleme",
              "computer vision", "doğal dil", "nlp", "llm", "üretken yapay"]

                                                       
KATEGORILER = [
    ("ai", AI_ANAHTAR,
     "Yapay zeka çalışmalarınız ilgimi çekti; veri hazırlama ve model doğrulama süreçlerinde sorumluluk almaya açığım."),
    ("kimlik", ["e-imza", "e imza", "e-signature", "electronic signature", "elektronik imza",
                "kimlik doğrulama", "identity verification", "biyometrik", "biometric", "kart okuyucu",
                "dijital kimlik"],
     "E-imza ve kimlik doğrulama çözümleriniz dikkatimi çekti; JWT/IdentityServer deneyimim bu alandaki güvenli backend akışlarına doğrudan uyuyor."),
    ("siber", ["siber güvenlik", "siber", "cyber", "bilgi güvenliği", "güvenlik duvarı", "pentest"],
     "Siber güvenlik ürünleriniz ilgimi çekti; JWT ve IdentityServer ile kimlik doğrulama/yetkilendirme akışları geliştirdim ve bu deneyimi backend tarafına taşımak isterim."),
    ("egitim", ["eğitim teknolojileri", "e-öğrenme", "uzaktan eğitim", "öğrenme yönetim", "learning management system",
                "okul yönetim", "edtech", "eğitim yazılım", "lms"],
     "Eğitim teknolojileri alanındaki ürünleriniz ilgimi çekti; kullanıcıların öğrenme süreçlerini destekleyen yazılımlara katkı sunmak isterim."),
    ("finans", ["fintech", "finansal teknoloji", "bankacılık", "ödeme sistem", "finansal yazılım", "sigorta"],
     "Finansal işlemlerde doğrulama ve izlenebilirliğin önemini toplu işlem akışları geliştirirken deneyimledim; bu birikimi ürünlerinize taşımak isterim."),
    ("erp", ["erp", "kurumsal yazılım", "iş süreçleri", "iş zekası", "muhasebe yazılım", "kurumsal kaynak"],
     "ERP ve kurumsal yazılım ürünleriniz dikkatimi çekti; iş süreçlerini kolaylaştıran backend çözümlerine katkı sunmak isterim."),
    ("danismanlik", ["it consultancy", "it consulting", "managed services", "custom software development",
                     "software consultancy", "software consulting", "outsourcing", "yazılım danışmanlığı",
                     "bilgi teknolojileri danışmanlığı", "özel yazılım"],
     "Farklı sektörlere özel yazılım projeleriniz ilgimi çekti; .NET, API ve SQL deneyimimle müşteri ihtiyaçlarına dönük backend çözümlerine katkı sunmak isterim."),
    ("bulut", ["bulut", "cloud", "azure", "aws", "devops", "kubernetes", "docker", "managed cloud"],
     "Azure'da uygulama yayına alma deneyimim var; bulut tabanlı ürünlerinizin backend ve dağıtım süreçlerinde katkı sunmak isterim."),
    ("veri", ["büyük veri", "big data", "veri analitiği", "analitik", "veri ambarı", "etl", "veri yönetimi"],
     "Veri ve analitik çözümleriniz ilgimi çekti; veri akışları ve bu verilerden yararlanan yazılım özellikleri üzerinde çalışmak isterim."),
    ("mobil", ["mobil uygulama", "android", "ios uygulama", "flutter", "react native"],
     "Mobil ürünlerinizin servis tarafı dikkatimi çekti; REST API ve kimlik doğrulama deneyimimle uygulamalarınızın backend'ine katkı sunabilirim."),
    ("oyun", ["oyun", "game", "gaming", "unity"],
     "Oyun ürünlerinizin backend ve veri ihtiyaçları ilgimi çekti; API ve toplu işlem deneyimimle servis tarafına katkı sunmak isterim."),
    ("saglik", ["sağlık teknolojileri", "medikal yazılım", "hastane", "e-sağlık", "tıbbi yazılım", "klinik"],
     "Sağlık çözümlerinizde güvenilir veri akışı önemli; backend ve doğrulama deneyimimle ürünlerinizin yazılım tarafına katkı sunmak isterim."),
    ("savunma", ["savunma sanayi", "savunma", "havacılık", "uzay"],
     "Savunma projelerinizin yazılım tarafı ilgimi çekti; .NET, REST API ve toplu işlem deneyimimle güvenilir backend akışlarına katkı sunmak isterim."),
    ("enerji", ["enerji", "akıllı şebeke", "güneş", "yenilenebilir"],
     "Enerji çözümlerinizdeki izleme ve veri boyutu ilgimi çekti; ETL ve backend akışları üzerinde çalışma deneyimim var."),
    ("eticaret", ["e-ticaret", "e ticaret", "e-commerce", "ecommerce", "pazaryeri", "marketplace",
                  "stok yönetim", "sipariş yönetim", "omnichannel", "perakende teknoloji"],
     "Pazaryeri ve sipariş akışlarını tek noktadan yönetme yaklaşımınız dikkatimi çekti; API entegrasyonları ve toplu veri işlemleri geliştirdim."),
    ("otomasyon", ["scada", "iot", "internet of things", "endüstriyel otomasyon", "industrial automation",
                   "robotik", "robotics", "gömülü sistem", "embedded system", "otonom platform",
                   "autonomous platform", "saha otomasyon", "üretim otomasyon"],
     "SCADA, IoT ve otomasyon projeleriniz ilgimi çekti; servisler ve veri akışları geliştirme deneyimimle ürünlerinizin backend tarafına katkı sunabilirim."),
    ("kamu", ["kamu yazılım", "kamu hizmet", "public sector", "public service", "bordro", "özlük",
              "ebys", "belediye", "e-devlet", "e devlet", "belge yönetim", "doküman yönetim"],
     "Kamu ve kurum süreçlerini dijitalleştiren ürünleriniz ilgimi çekti; güvenilir ve kullanışlı yazılım çözümlerine katkı sunmak isterim."),
    ("insaat", ["hakediş", "yaklaşık maliyet", "metraj", "keşif", "inşaat sektörü", "construction software",
                "construction management", "şantiye yönetim"],
     "Hakediş, metraj ve maliyet süreçlerini kolaylaştıran yazılımlarınız dikkatimi çekti; veri ve iş kuralı yoğun modüller geliştirme deneyimim var."),
    ("tarim", ["tarım teknolojileri", "tarımsal", "agritech", "agriculture", "agricultural", "foodtech",
               "gıda verileri", "tarım verileri", "akıllı tarım", "precision agriculture", "tarımsal ticaret"],
     "Tarım verilerini analiz edilebilir hale getiren çözümleriniz ilgimi çekti; ETL ve veri akışları deneyimimi bu alana taşımak isterim."),
    ("lojistik", ["lojistik", "logistics", "rota optimizasyon", "route optimization", "fleet management",
                  "fleet efficiency", "filo yönetim", "depo yönetim", "warehouse management",
                  "supply chain", "tedarik zinciri", "kargo yazılım"],
     "Lojistik ve rota optimizasyonu çözümleriniz dikkatimi çekti; operasyonel veri akışları ve API entegrasyonları geliştirme deneyimim var."),
    ("telekom", ["telekom", "telecom", "telecommunication", "telecommunications", "haberleşme",
                 "fiber altyapı", "veri merkezi", "data center", "5g", "network infrastructure",
                 "ağ altyapısı", "kurumsal iletişim"],
     "Telekom ve haberleşme altyapılarını destekleyen çözümleriniz ilgimi çekti; backend servisleri ve API geliştirme deneyimimle katkı sunmak isterim."),
    ("pazarlama", ["dijital pazarlama", "digital marketing", "reklam ajansı", "reklam teknolojileri",
                   "adtech", "performance marketing", "marketing automation", "kampanya yönetim",
                   "campaign management"],
     "Dijital pazarlama çözümleriniz dikkatimi çekti; ölçümleme ve veri akışlarını destekleyen yazılım ürünlerine katkı sunmak isterim."),
    ("elektronik", ["asic", "ic design", "integrated circuit", "semiconductor", "microelectronics",
                    "mikroelektronik", "test and measurement", "ölçüm sistemleri", "elektronik tasarım"],
     "Elektronik ve mikroelektronik ürünlerinizin entegrasyon ve veri tarafı ilgimi çekti; API ve backend servisleri geliştirme deneyimimle katkı sunmak isterim."),
    ("proje_yonetim", ["iş takibi", "iş takip programı", "task management", "project management",
                       "project tracking", "müşteri takibi", "work management", "proje yönetim",
                       "iş yönetim platformu"],
     "İş ve proje yönetimini tek platformda birleştiren ürünleriniz ilgimi çekti; modüler iş akışları ve kullanıcı odaklı backend geliştirme deneyimim var."),
]

YENI_SUTUN = ["firma_kisa", "sablon", "oneri", "oneri_nedeni", "site_ozet"]


def site_metni(site):
    html = sayfa_getir(site)
    if not html:
        return "", "", ""
    soup = BeautifulSoup(html, "html.parser")
    baslik = soup.title.get_text(" ", strip=True) if soup.title else ""
    ozet = ""
    for ad in ({"name": "description"}, {"property": "og:description"}):
        el = soup.find("meta", attrs=ad)
        if el and el.get("content"):
            ozet = el["content"].strip()
            break
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    govde = " ".join(soup.get_text(" ", strip=True).split())[:6000]
    return baslik, ozet, govde


def _say(anahtarlar, metin):
    n = 0
    for k in anahtarlar:
        if k in {"erp", "nlp", "llm", "aws", "etl", "ios uygulama"}:
            n += len(re.findall(r"(?<!\w)" + re.escape(k) + r"(?!\w)", metin))
        else:
            n += metin.count(k)
    return n


def kategori_sec(baslik, ozet, govde, firma):
    onemli = tr_kucuk(f"{baslik} {ozet} {firma}")
    metin = tr_kucuk(govde)
    skorlar = {}
    for kat, anahtarlar, _ in KATEGORILER:
        s = 3 * _say(anahtarlar, onemli) + _say(anahtarlar, metin)
        if s >= 3:
            skorlar[kat] = s
    ai_var = skorlar.get("ai", 0) >= 3
    if not skorlar:
        return None, False
    en_iyi = max(skorlar, key=lambda k: (k == "ai" and ai_var, skorlar[k]))
    return en_iyi, ai_var


def oneri_hesapla(satir):
    mail = (satir.get("hedef_mail") or "").lower()
    if not mail:
        return "atla", "mail yok"
    yerel, _, alan = mail.partition("@")
    if alan in FREEMAIL:
        return "atla", "kişisel e-posta adresi (gmail/hotmail vb.)"
    if yerel in ATLA_LOCAL or any(yerel.startswith(x) for x in ("muhasebe", "fatura")):
        return "atla", "muhasebe/satış tipi adres"
    skor = int(satir.get("uygunluk_skoru") or 0)
    if skor >= 2:
        return "gonder", f"yazılım/AI uygunluk skoru {skor}"
    if skor == 1:
        return "dusuk", "uygunluk skoru düşük (1)"
    return "atla", "site yazılım/AI ile ilgili görünmüyor"


def isle(satir, hizli):
    c = dict(satir)
    c["firma_kisa"] = kisa_ad(satir.get("firma", ""))
    c["oneri"], c["oneri_nedeni"] = oneri_hesapla(satir)
    c.setdefault("sablon", "")
    if not satir.get("hedef_mail") or hizli or c["oneri"] == "atla":
        c["sablon"] = c["sablon"] or "backend"
        return c
    if not (satir.get("website") or "").strip():
        c["sablon"] = c["sablon"] or "backend"
        return c
    baslik, ozet, govde = site_metni(satir["website"])
    c["site_ozet"] = ozet[:200]
    kat, ai_var = kategori_sec(baslik, ozet, govde, satir.get("firma", ""))
    c["sablon"] = "ml" if ai_var else "backend"
    if not (satir.get("ozel_cumle") or "").strip() and kat:
        cumle = next(s for k, _, s in KATEGORILER if k == kat)
        if kat == "ai" and not ai_var:
            cumle = ""
        if c["sablon"] == "backend" and kat == "ai":
            cumle = ""
        c["ozel_cumle"] = cumle
    return c


def main():
    hizli = "--hizli" in sys.argv
    ayirici = csv_ayirici("mailler.csv")                                                         
    with open("mailler.csv", encoding="utf-8-sig", newline="") as f:
        okuyucu = csv.DictReader(f, delimiter=ayirici)
        alanlar = list(okuyucu.fieldnames)
        satirlar = list(okuyucu)
    for s in YENI_SUTUN:
        if s not in alanlar:
            alanlar.append(s)

    sonuc = [None] * len(satirlar)
    with ThreadPoolExecutor(max_workers=8) as ex:
        isler = {ex.submit(isle, r, hizli): i for i, r in enumerate(satirlar)}
        for n, is_ in enumerate(as_completed(isler), 1):
            i = isler[is_]
            try:
                sonuc[i] = is_.result()
            except Exception as e:
                sonuc[i] = dict(satirlar[i], oneri="atla", oneri_nedeni=f"hata: {str(e)[:50]}")
            if n % 50 == 0:
                print(f"{n}/{len(satirlar)} işlendi...")

    if "--isaretle" in sys.argv:
        for r in sonuc:
            if r.get("oneri") == "gonder" and not (r.get("gonder") or "").strip() and not (r.get("durum") or "").strip():
                r["gonder"] = "e"

    with open("mailler.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=alanlar, delimiter=ayirici, extrasaction="ignore")
        w.writeheader()
        w.writerows(sonuc)
    sayac = {}
    for r in sonuc:
        sayac[r["oneri"]] = sayac.get(r["oneri"], 0) + 1
    ozel = sum(1 for r in sonuc if (r.get("ozel_cumle") or "").strip())
    print(f"Bitti. Öneri dağılımı: {sayac} | özel cümle yazılan: {ozel} | ml şablonu: "
          f"{sum(1 for r in sonuc if r.get('sablon') == 'ml')}")


if __name__ == "__main__":
    main()
