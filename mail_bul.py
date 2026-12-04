#!/usr/bin/env python3
"""
ADIM 2 - firmalar.csv'deki her firmanın sitesinden İK / kariyer / iletişim mailini bulur
         ve yazılım/yapay zeka alanına uygunluk puanı verir  ->  mailler.csv

Çalıştırma:
    python mail_bul.py              # hepsi
    python mail_bul.py --limit 30   # ilk 30 firma ile dene
    python mail_bul.py --eksikleri  # adresi bulunamayan kayıtları yeniden tara
"""
import csv
import html as htmllib
import os
import re
import sys
import time
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlparse, urlunparse, quote_plus, unquote, urldefrag

import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings()
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

MAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
YASAK_UZANTI = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js", ".woff", ".ico")
IK_TOKEN = {"ik", "hr", "cv", "job", "jobs", "staj", "basvuru", "career", "careers"}
IK_UZUN = ("kariyer", "career", "recruit", "insankaynak", "humanresource", "talent", "isbasvuru", "ikbasvuru")
GENEL_TOKEN = {"info", "iletisim", "contact", "bilgi", "hello", "merhaba", "office", "ofis", "destek"}

ILETISIM_LINK = ("iletisim", "iletişim", "contact", "bize ulaş", "bize-ulas", "get-in-touch",
                 "reach-us", "connect", "e-posta", "email", "adres", "communication")
KARIYER_LINK = ("kariyer", "career", "jobs", "insan-kaynak", "insan kaynak", "insankaynak",
                "acik-pozisyon", "açık pozisyon", "ise-alim", "işe alım", "recruit", "join-us")
HAKKIMIZDA_LINK = ("hakkimizda", "hakkımızda", "about", "company", "kurumsal", "ekibimiz", "team")
TARAMA_LINK = ILETISIM_LINK + KARIYER_LINK + HAKKIMIZDA_LINK
SABIT_YOLLAR = (
    "/iletisim", "/iletisim.html", "/contact", "/contact-us", "/bize-ulasin",
    "/tr/iletisim", "/en/contact", "/kariyer", "/career", "/careers", "/jobs",
    "/insan-kaynaklari", "/insankaynaklari", "/human-resources", "/about-us", "/hakkimizda",
)
SAYFA_KURTARMA_YOLLARI = (
    "/iletisim/", "/contact/", "/tr/iletisim/", "/en/contact/",
    "/contact-us/", "/bize-ulasin/",
)
MAKS_SITE_SAYFASI = 18
MAKS_TARAYICI_SAYFASI = 6
ISTEK_ZAMAN_ASIMI = 10
BEKLEME = (0.5, 1.0)
SOSYAL_ALAN_ADLARI = (
    "facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com",
    "youtube.com", "tiktok.com", "github.com", "wa.me", "whatsapp.com",
)

UYGUNLUK = ["yazılım", "software", "yapay zeka", "artificial intelligence", "machine learning",
            "makine öğrenme", "veri bilim", "data science", "backend", "web uygulama",
            "mobil uygulama", "bulut", "cloud", ".net", "c#", "java", "python", "gömülü",
            "embedded", "siber", "bilişim", "erp", "otomasyon", "büyük veri", "big data"]

SUTUNLAR = ["park", "firma", "website", "uygunluk_skoru", "hedef_mail", "ik_mail", "genel_mail",
            "diger_mailler", "kariyer_sayfasi", "linkedin_arama", "gonder", "ozel_cumle",
            "durum", "hata", "firma_kisa", "sablon", "oneri", "oneri_nedeni", "site_ozet"]


def tr_kucuk(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def cf_coz(h):
    """Cloudflare e-posta koruması (data-cfemail) çözücü."""
    r = int(h[:2], 16)
    return "".join(chr(int(h[i:i + 2], 16) ^ r) for i in range(2, len(h), 2))


def kok(url_veya_host):
    host = urlparse(url_veya_host).netloc.lower() if "//" in url_veya_host else url_veya_host.lower()
    return host[4:] if host.startswith("www.") else host


def sayfa_getir(url):
    metin = None
    for dogrula in (True, False):
        try:
            r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "tr,en;q=0.8"},
                             timeout=ISTEK_ZAMAN_ASIMI, verify=dogrula)
            if r.status_code != 200:
                break
            if r.encoding in (None, "ISO-8859-1"):
                r.encoding = r.apparent_encoding
            metin = r.text
            break
        except requests.exceptions.SSLError:
            continue
        except requests.RequestException:
            break
    time.sleep(random.uniform(*BEKLEME))
    return metin


def profil_kaynagi_mi(url):
    p = urlparse(url)
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host == "ankarateknokent.com" and p.path.startswith("/firma/"):
        return True
    if host == "odtuteknokent.com.tr" and p.path.endswith("/detail.php") and "id" in p.query:
        return True
    if host == "hacettepeteknokent.com.tr" and p.path.startswith("/tr/firma/"):
        return True
    return False


def profil_sirket_sitesi(html, profil_url):
    profil_host = kok(profil_url)
    adaylar = []
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        url = urljoin(profil_url, a["href"].strip())
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.netloc or kok(url) == profil_host:
            continue
        host = p.netloc.lower()
        if any(host == d or host.endswith("." + d) for d in SOSYAL_ALAN_ADLARI):
            continue
        if p.path.lower().endswith((".pdf", ".jpg", ".jpeg", ".png", ".svg", ".zip")):
            continue
        text = tr_kucuk(a.get_text(" ", strip=True) + " " + a["href"])
        priority = 0 if any(k in text for k in ("website", "web sitesi", "official website", "internet")) else 1
        adaylar.append((priority, url))
    adaylar.sort(key=lambda item: item[0])
    return adaylar[0][1] if adaylar else ""


def profil_mailleri_bul(html, profil_url):
    profil_host = kok(profil_url)
    return {
        m for m in mailleri_cikar(html, ham_html=False)
        if not (
            kok(m.split("@", 1)[1]) == profil_host
            or kok(m.split("@", 1)[1]).endswith("." + profil_host)
            or profil_host.endswith("." + kok(m.split("@", 1)[1]))
        )
    }


def sitemap_linkleri(site):
    kok_url = f"{urlparse(site).scheme}://{urlparse(site).netloc}"
    sitemap_urls = [urljoin(kok_url, "/sitemap.xml"), urljoin(kok_url, "/sitemap_index.xml")]
    bulunan, okunan = [], set()

    def oku(url):
        if url in okunan or len(okunan) >= 3:
            return []
        okunan.add(url)
        metin = sayfa_getir(url)
        if not metin:
            return []
        return [htmllib.unescape(x.strip()) for x in
                re.findall(r"<loc[^>]*>\s*(.*?)\s*</loc>", metin, flags=re.I | re.S)]

    for sitemap_url in sitemap_urls:
        for adres in oku(sitemap_url):
            if "sitemap" in urlparse(adres).path.lower():
                for alt in oku(adres):
                    if kok(alt) == kok(site) and urlparse(alt).scheme in ("http", "https"):
                        bulunan.append(alt)
            elif kok(adres) == kok(site) and urlparse(adres).scheme in ("http", "https"):
                bulunan.append(adres)
    return sorted(set(bulunan), key=site_link_onceligi)[:80]


def mailleri_cikar(html, ham_html=True):
    bulunan = set()
    soup = BeautifulSoup(html, "html.parser")
    for el in soup.select("[data-cfemail]"):
        try:
            bulunan.add(cf_coz(el["data-cfemail"]))
        except Exception:
            pass
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.lower().startswith("mailto:"):
            bulunan.update(MAIL_RE.findall(unquote(href[7:].split("?")[0])))
        koruma = re.search(r"/cdn-cgi/l/email-protection#([0-9a-f]+)", href, flags=re.I)
        if koruma:
            try:
                bulunan.update(MAIL_RE.findall(htmllib.unescape(cf_coz(koruma.group(1)))))
            except (ValueError, IndexError):
                pass
    metin = soup.get_text(" ")
    metin = re.sub(r"\s*[\[\(\{]\s*(?:at|AT)\s*[\]\)\}]\s*", "@", metin, flags=re.I)
    metin = re.sub(r"\s*[\[\(\{]\s*(?:dot|DOT|nokta)\s*[\]\)\}]\s*", ".", metin, flags=re.I)
    metin = re.sub(r"\s+(?:at)\s+", "@", metin, flags=re.I)
    metin = re.sub(r"\s+(?:dot|nokta)\s+", ".", metin, flags=re.I)
    bulunan.update(MAIL_RE.findall(metin))
    if ham_html:
        bulunan.update(MAIL_RE.findall(htmllib.unescape(html)))
    temiz = set()
    for m in bulunan:
        m = m.lower().strip(".")
        if m.endswith(YASAK_UZANTI) or any(x in m for x in ("example", "sentry", "@2x", "your")):
            continue
        temiz.add(m)
    return temiz


def mail_sinifla(mailler, site_kok, iletisim_mailleri=None):
    ayni, diger = [], []
    for m in sorted(mailler):
        d = kok(m.split("@")[1])
        (ayni if (d == site_kok or d.endswith("." + site_kok) or site_kok.endswith("." + d)) else diger).append(m)
    ik, genel = None, None
    for m in ayni:
        lp = m.split("@")[0]
        tokenler = set(re.split(r"[._\-+]", lp))
        if not ik and (tokenler & IK_TOKEN or any(k in lp for k in IK_UZUN)):
            ik = m
        elif not genel and tokenler & GENEL_TOKEN:
            genel = m
    if not genel:
        genel = next((m for m in ayni if m != ik), None)
    for m in diger:
        lp = m.split("@")[0]
        tokenler = set(re.split(r"[._\-+]", lp))
        if not ik and (tokenler & IK_TOKEN or any(k in lp for k in IK_UZUN)):
            ik = m
        elif not genel and tokenler & GENEL_TOKEN:
            genel = m
    for m in sorted(iletisim_mailleri or ()):
        if m in mailler and m != ik and not genel:
            genel = m
    secilenler = {m for m in (ik, genel) if m}
    diger = list(dict.fromkeys(diger + [m for m in sorted(mailler) if m not in secilenler]))
    return ik, genel, diger


def iletisim_url_alternatifleri(urls):
    bulunan = []
    for url in urls:
        bulunan.append(url)
        p = urlparse(url)
        parcalar = p.path.strip("/").split("/")
        if parcalar and parcalar[0].lower() in {"tr", "en", "tr-tr", "en-us"}:
            continue
        for dil in ("tr", "en"):
            yol = "/" + dil + "/" + p.path.lstrip("/")
            bulunan.append(urlunparse(p._replace(path=yol, fragment="")))
    return list(dict.fromkeys(bulunan))


def link_bul(soup, taban, anahtarlar):
    bulunan = []
    for a in soup.find_all("a", href=True):
        h = urljoin(taban, a["href"])
        if urlparse(h).scheme not in ("http", "https") or kok(h) != kok(taban):
            continue
        ham = tr_kucuk(a.get_text(" ", strip=True) + " " + a["href"])
        if any(k in ham for k in anahtarlar) and h not in bulunan:
            bulunan.append(h)
    return bulunan


def site_link_onceligi(url):
    metin = tr_kucuk(unquote(url))
    if any(k in metin for k in ILETISIM_LINK):
        return 0
    if any(k in metin for k in KARIYER_LINK):
        return 1
    if any(k in metin for k in HAKKIMIZDA_LINK):
        return 2
    return 3


def site_ic_linkler(soup, taban):
    bulunan = []
    uzantilar = (".css", ".gif", ".ico", ".jpeg", ".jpg", ".js", ".pdf", ".png",
                 ".svg", ".webp", ".woff", ".woff2", ".zip")
    for a in soup.find_all("a", href=True):
        url = urldefrag(urljoin(taban, a["href"].strip())).url
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.netloc or kok(url) != kok(taban):
            continue
        if p.path.lower().endswith(uzantilar):
            continue
        bulunan.append(url)
    return sorted(set(bulunan), key=site_link_onceligi)


def iletisim_sayfasi_mi(url):
    yol = tr_kucuk(unquote(urlparse(url).path))
    return any(k in yol for k in (
        "iletisim", "contact", "get-in-touch", "bize-ulas", "reach-us", "connect",
        "e-posta", "email", "communication", "enquiry", "inquiry",
    ))


def tarayici_mailleri_bul(urls, site):
    try:
        from playwright.sync_api import Error as PlaywrightError, sync_playwright
    except ImportError as e:
        return set(), set(), f"Playwright kullanılamıyor: {e}"

    mailler, iletisim_mailleri, hatalar = set(), set(), []
    try:
        with sync_playwright() as p:
            tarayici = p.chromium.launch(headless=True)
            try:
                sayfa = tarayici.new_page(user_agent=UA)
                sayfa.set_default_navigation_timeout(10000)
                kuyruk = list(urls)
                gorulen = set()
                while kuyruk and len(gorulen) < MAKS_TARAYICI_SAYFASI:
                    url = kuyruk.pop(0)
                    if url in gorulen or kok(url) != kok(site):
                        continue
                    gorulen.add(url)
                    try:
                        sayfa.goto(url, wait_until="domcontentloaded")
                        sayfa.wait_for_timeout(700)
                        html = sayfa.content()
                        metin = sayfa.locator("body").inner_text(timeout=3000)
                    except PlaywrightError as e:
                        hatalar.append(str(e).splitlines()[0][:120])
                        continue
                    bulunan = mailleri_cikar(html + "\n" + metin)
                    yayinlanan = mailleri_cikar(html, ham_html=False)
                    yayinlanan |= mailleri_cikar(metin, ham_html=False)
                    sayfa_soup = BeautifulSoup(html, "html.parser")
                    kuyruk.extend(site_ic_linkler(sayfa_soup, sayfa.url))
                    for frame in sayfa.frames:
                        if frame == sayfa.main_frame:
                            continue
                        try:
                            frame_html = frame.content()
                            bulunan |= mailleri_cikar(frame_html)
                            yayinlanan |= mailleri_cikar(frame_html, ham_html=False)
                        except PlaywrightError as e:
                            hatalar.append(str(e).splitlines()[0][:120])
                    mailler |= bulunan
                    if len(gorulen) == 1 or iletisim_sayfasi_mi(sayfa.url) or iletisim_sayfasi_mi(url):
                        iletisim_mailleri |= yayinlanan
            finally:
                tarayici.close()
    except PlaywrightError as e:
        return mailler, iletisim_mailleri, f"Tarayıcı başlatılamadı: {str(e).splitlines()[0][:160]}"
    return mailler, iletisim_mailleri, "; ".join(hatalar[:2])


def analiz(satir):
    site = (satir.get("website") or "").strip()
    profil_url = (satir.get("kaynak") or "").strip()
    profil_html = None
    profil_mailleri = set()
    cikti = {k: "" for k in SUTUNLAR}
    cikti.update({"park": satir.get("park", ""), "firma": satir["firma"], "website": site})
    q = f'{satir["firma"]} (recruiter OR "talent acquisition" OR "insan kaynakları" OR "teknik işe alım")'
    cikti["linkedin_arama"] = "https://www.linkedin.com/search/results/people/?keywords=" + quote_plus(q)

    if not site and profil_kaynagi_mi(profil_url):
        profil_html = sayfa_getir(profil_url)
        if profil_html:
            profil_mailleri = profil_mailleri_bul(profil_html, profil_url)
            site = profil_sirket_sitesi(profil_html, profil_url)
            cikti["website"] = site
        if not site and profil_mailleri:
            ik, genel, diger = mail_sinifla(
                profil_mailleri, kok(profil_url), profil_mailleri
            )
            cikti["ik_mail"], cikti["genel_mail"] = ik or "", genel or ""
            cikti["diger_mailler"] = "; ".join(diger[:3])
            cikti["hedef_mail"] = ik or genel or ""
            if cikti["hedef_mail"]:
                return cikti
        if not site:
            cikti["hata"] = "web sitesi veya profilde yayımlanmış e-posta bulunamadı"
            return cikti
    if not site:
        cikti["hata"] = "web sitesi bulunamadi"
        return cikti

    ana = sayfa_getir(site)
    if not ana and urlparse(site).scheme == "http":
        guvenli_site = "https://" + site[len("http://"):]
        ana = sayfa_getir(guvenli_site)
        if ana:
            site = guvenli_site
            cikti["website"] = site
    ana_url = site
    if not ana:
        p = urlparse(site)
        kok_site = f"{p.scheme}://{p.netloc}/"
        kurtarma_adaylari = [kok_site] + [urljoin(kok_site, yol) for yol in SAYFA_KURTARMA_YOLLARI]
        for aday in dict.fromkeys(kurtarma_adaylari):
            ana = sayfa_getir(aday)
            if ana:
                ana_url = aday
                break
    if not ana:
        cikti["hata"] = "siteye ulasilamadi"
        return cikti
    soup = BeautifulSoup(ana, "html.parser")
    iletisim = iletisim_url_alternatifleri(
        link_bul(soup, ana_url, ILETISIM_LINK)
    )
    kariyer = link_bul(soup, ana_url, KARIYER_LINK)
    sayfalar = iletisim + kariyer + link_bul(soup, ana_url, HAKKIMIZDA_LINK)
    sayfalar += sitemap_linkleri(site)
    sayfalar += [urljoin(site, y) for y in SABIT_YOLLAR]
    sayfalar += site_ic_linkler(soup, ana_url)
    if kariyer:
        cikti["kariyer_sayfasi"] = kariyer[0]

    metin, mailler, gorulen = tr_kucuk(soup.get_text(" ")), mailleri_cikar(ana), {ana_url}
    iletisim_mailleri = mailleri_cikar(ana, ham_html=False)
    kuyruk = list(dict.fromkeys(sayfalar))
    while kuyruk and len(gorulen) < MAKS_SITE_SAYFASI:
        url = kuyruk.pop(0)
        if url in gorulen or kok(url) != kok(site):
            continue
        gorulen.add(url)
        h = sayfa_getir(url)
        if h:
            sayfa_mailleri = mailleri_cikar(h)
            mailler |= sayfa_mailleri
            if iletisim_sayfasi_mi(url):
                iletisim_mailleri |= mailleri_cikar(h, ham_html=False)
            sayfa = BeautifulSoup(h, "html.parser")
            metin += " " + tr_kucuk(sayfa.get_text(" "))
            kuyruk.extend(link_bul(sayfa, url, TARAMA_LINK))
            kuyruk.extend(site_ic_linkler(sayfa, url))

    ik, genel, diger = mail_sinifla(mailler, kok(site), iletisim_mailleri)
    cikti["ik_mail"], cikti["genel_mail"] = ik or "", genel or ""
    cikti["hedef_mail"] = ik or genel or ""
    if not cikti["hedef_mail"]:
        tarayici_adaylari = [ana_url] + sayfalar
        tarayici_adaylari = [
            url for url in dict.fromkeys(tarayici_adaylari)
            if kok(url) == kok(site)
        ]
        js_mailler, js_iletisim_mailleri, tarayici_hatasi = tarayici_mailleri_bul(
            tarayici_adaylari, site
        )
        mailler |= js_mailler
        iletisim_mailleri |= js_iletisim_mailleri
        ik, genel, diger = mail_sinifla(mailler, kok(site), iletisim_mailleri)
        cikti["ik_mail"], cikti["genel_mail"] = ik or "", genel or ""
        cikti["hedef_mail"] = ik or genel or ""
        cikti["diger_mailler"] = "; ".join(diger[:3])
        if tarayici_hatasi and not cikti["hedef_mail"]:
            cikti["hata"] = "mail bulunamadi; tarayici: " + tarayici_hatasi
    if not cikti["hedef_mail"] and profil_kaynagi_mi(profil_url):
        if not profil_html:
            profil_html = sayfa_getir(profil_url)
        if profil_html:
            profil_mailleri |= profil_mailleri_bul(profil_html, profil_url)
            mailler |= profil_mailleri
            iletisim_mailleri |= profil_mailleri
            ik, genel, diger = mail_sinifla(mailler, kok(site), iletisim_mailleri)
            cikti["ik_mail"], cikti["genel_mail"] = ik or "", genel or ""
            cikti["diger_mailler"] = "; ".join(diger[:3])
            cikti["hedef_mail"] = ik or genel or ""
    cikti["diger_mailler"] = "; ".join(diger[:3])
    cikti["uygunluk_skoru"] = sum(1 for k in UYGUNLUK if k in metin)
    if not cikti["hedef_mail"]:
        cikti["hata"] = "mail bulunamadi (kariyer sayfasini veya LinkedIn'i dene)"
    return cikti


def firma_anahtari(satir):
    site = (satir.get("website") or "").strip()
    if site:
        return "site", site
    return "firma", satir.get("park", ""), satir.get("firma", "")


def csv_ayirici(dosya):
    with open(dosya, encoding="utf-8-sig", newline="") as f:
        baslik = f.readline()
    return ";" if baslik.count(";") > baslik.count(",") else ","


def main():
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    eksikleri_tara = "--eksikleri" in sys.argv
    with open("firmalar.csv", encoding="utf-8-sig") as f:
        firmalar = list(csv.DictReader(f))
    onceki = []
    ayirici = csv_ayirici("mailler.csv") if os.path.exists("mailler.csv") else ","
    if os.path.exists("mailler.csv"):          # kaldığın yerden devam
        with open("mailler.csv", encoding="utf-8-sig") as f:
            onceki = list(csv.DictReader(f, delimiter=ayirici))
    if eksikleri_tara:
        kaynaklar = {firma_anahtari(r): r.get("kaynak", "") for r in firmalar}
        sitesi_olmayan = sum(
            1 for r in onceki
            if not (r.get("hedef_mail") or "").strip()
            and not (r.get("website") or "").strip()
            and not profil_kaynagi_mi(kaynaklar.get(firma_anahtari(r), ""))
        )
        kuyruk = []
        for r in onceki:
            if (r.get("hedef_mail") or "").strip():
                continue
            firma = dict(r)
            firma["kaynak"] = kaynaklar.get(firma_anahtari(r), "")
            if (firma.get("website") or "").strip() or profil_kaynagi_mi(firma["kaynak"]):
                kuyruk.append((r, firma))
        kuyruk = kuyruk[:limit]
        print(f"{len(kuyruk)} eksik kayıt yeniden taranacak; "
              f"{sitesi_olmayan} kaydın web sitesi veya taranabilir firma profili olmadığı için atlanacak.")
    else:
        yapilan = {firma_anahtari(r) for r in onceki}
        kuyruk = [(None, r) for r in firmalar if firma_anahtari(r) not in yapilan][:limit]
        print(f"{len(kuyruk)} firma taranacak...")

    sonuc = list(onceki)
    yeni_adres_sayisi = 0
    try:
        with ThreadPoolExecutor(max_workers=8) as ex:
            isler = {ex.submit(analiz, firma): (onceki_satiri, firma)
                     for onceki_satiri, firma in kuyruk}
            for n, is_ in enumerate(as_completed(isler), 1):
                onceki_satiri, firma = isler[is_]
                try:
                    c = is_.result()
                except Exception as e:
                    c = {k: "" for k in SUTUNLAR}
                    c.update({"firma": firma["firma"], "website": firma.get("website", ""),
                              "hata": str(e)[:80]})
                if eksikleri_tara:
                    if not (onceki_satiri.get("hedef_mail") or "").strip() \
                            and (c.get("hedef_mail") or "").strip():
                        yeni_adres_sayisi += 1
                    for alan in ("uygunluk_skoru", "hedef_mail", "ik_mail", "genel_mail",
                                 "diger_mailler", "kariyer_sayfasi", "linkedin_arama", "hata",
                                 "website"):
                        onceki_satiri[alan] = c.get(alan, "")
                else:
                    sonuc.append(c)
                print(f"[{n}/{len(kuyruk)}] {c['firma'][:40]:40} {c['hedef_mail'] or '-'}")
    except KeyboardInterrupt:
        print("\nDurduruldu, o ana kadarki sonuçlar kaydediliyor...")

    if not eksikleri_tara:
        sonuc.sort(key=lambda r: -int(r.get("uygunluk_skoru") or 0))
    with open("mailler.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=SUTUNLAR, delimiter=ayirici)
        w.writeheader()
        w.writerows(sonuc)
    bulunan = sum(1 for r in sonuc if r.get("hedef_mail"))
    if eksikleri_tara:
        print(f"\nYeniden tarama bitti: {yeni_adres_sayisi} yeni adres; "
              f"toplam {bulunan}/{len(sonuc)} firmada mail bulundu -> mailler.csv")
    else:
        print(f"\nBitti: {len(sonuc)} firma, {bulunan} tanesinde mail bulundu -> mailler.csv")


if __name__ == "__main__":
    main()
