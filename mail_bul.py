#!/usr/bin/env python3
"""Find publicly listed contact addresses and career-page details for companies."""
import csv
import html as htmllib
import os
import re
import sys
import time
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlparse, quote_plus, unquote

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

ILETISIM_LINK = ("iletisim", "iletişim", "contact", "bize ulaş", "bize-ulas")
KARIYER_LINK = ("kariyer", "career", "jobs", "insan-kaynak", "insan kaynak", "insankaynak",
                "acik-pozisyon", "açık pozisyon", "ise-alim", "işe alım")
SABIT_YOLLAR = ("/iletisim", "/contact", "/kariyer", "/career", "/tr/iletisim", "/en/contact")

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
    for dogrula in (True, False):
        try:
            r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "tr,en;q=0.8"},
                             timeout=15, verify=dogrula)
            if r.status_code != 200:
                return None
            if r.encoding in (None, "ISO-8859-1"):
                r.encoding = r.apparent_encoding
            return r.text
        except requests.exceptions.SSLError:
            continue
        except requests.RequestException:
            return None
    return None


def mailleri_cikar(html):
    bulunan = set()
    soup = BeautifulSoup(html, "html.parser")
    for el in soup.select("[data-cfemail]"):
        try:
            bulunan.add(cf_coz(el["data-cfemail"]))
        except Exception:
            pass
    for a in soup.select('a[href^="mailto:"]'):
        bulunan.update(MAIL_RE.findall(unquote(a["href"][7:].split("?")[0])))
    metin = soup.get_text(" ")
    metin = re.sub(r"\s*[\[\(\{]\s*(?:at|AT)\s*[\]\)\}]\s*", "@", metin)
    metin = re.sub(r"\s*[\[\(\{]\s*(?:dot|DOT|nokta)\s*[\]\)\}]\s*", ".", metin)
    bulunan.update(MAIL_RE.findall(metin))
    bulunan.update(MAIL_RE.findall(htmllib.unescape(html)))
    temiz = set()
    for m in bulunan:
        m = m.lower().strip(".")
        if m.endswith(YASAK_UZANTI) or any(x in m for x in ("example", "sentry", "@2x", "your")):
            continue
        temiz.add(m)
    return temiz


def mail_sinifla(mailler, site_kok):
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
    return ik, genel, diger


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


def analiz(satir):
    site = (satir.get("website") or "").strip()
    cikti = {k: "" for k in SUTUNLAR}
    cikti.update({"park": satir.get("park", ""), "firma": satir["firma"], "website": site})
    q = f'{satir["firma"]} (recruiter OR "talent acquisition" OR "insan kaynakları" OR "teknik işe alım")'
    cikti["linkedin_arama"] = "https://www.linkedin.com/search/results/people/?keywords=" + quote_plus(q)

    if not site:
        cikti["hata"] = "web sitesi bulunamadi"
        return cikti

    ana = sayfa_getir(site)
    if not ana:
        cikti["hata"] = "siteye ulasilamadi"
        return cikti
    soup = BeautifulSoup(ana, "html.parser")
    iletisim = link_bul(soup, site, ILETISIM_LINK)[:2]
    kariyer = link_bul(soup, site, KARIYER_LINK)[:2]
    sayfalar = [site] + iletisim + kariyer
    if not iletisim:
        sayfalar += [urljoin(site, y) for y in SABIT_YOLLAR[:2]]
    if kariyer:
        cikti["kariyer_sayfasi"] = kariyer[0]

    metin, mailler, gorulen = tr_kucuk(soup.get_text(" ")), set(), set()
    for url in sayfalar:
        if url in gorulen:
            continue
        gorulen.add(url)
        h = ana if url == site else sayfa_getir(url)
        if h:
            mailler |= mailleri_cikar(h)
            if url != site:
                metin += " " + tr_kucuk(BeautifulSoup(h, "html.parser").get_text(" "))
        time.sleep(random.uniform(0.3, 0.8))

    ik, genel, diger = mail_sinifla(mailler, kok(site))
    cikti["ik_mail"], cikti["genel_mail"] = ik or "", genel or ""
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
    with open("firmalar.csv", encoding="utf-8-sig") as f:
        firmalar = list(csv.DictReader(f))
    onceki = []
    ayirici = csv_ayirici("mailler.csv") if os.path.exists("mailler.csv") else ","
    if os.path.exists("mailler.csv"):                                 
        with open("mailler.csv", encoding="utf-8-sig") as f:
            onceki = list(csv.DictReader(f, delimiter=ayirici))
    yapilan = {firma_anahtari(r) for r in onceki}
    kuyruk = [r for r in firmalar if firma_anahtari(r) not in yapilan][:limit]
    print(f"{len(kuyruk)} firma taranacak...")

    sonuc = list(onceki)
    try:
        with ThreadPoolExecutor(max_workers=8) as ex:
            isler = {ex.submit(analiz, r): r for r in kuyruk}
            for n, is_ in enumerate(as_completed(isler), 1):
                try:
                    c = is_.result()
                except Exception as e:
                    r = isler[is_]
                    c = {k: "" for k in SUTUNLAR}
                    c.update({"firma": r["firma"], "website": r["website"], "hata": str(e)[:80]})
                sonuc.append(c)
                print(f"[{n}/{len(kuyruk)}] {c['firma'][:40]:40} {c['hedef_mail'] or '-'}")
    except KeyboardInterrupt:
        print("\nDurduruldu, o ana kadarki sonuçlar kaydediliyor...")

    sonuc.sort(key=lambda r: -int(r.get("uygunluk_skoru") or 0))
    with open("mailler.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=SUTUNLAR, delimiter=ayirici)
        w.writeheader()
        w.writerows(sonuc)
    bulunan = sum(1 for r in sonuc if r.get("hedef_mail"))
    print(f"\nBitti: {len(sonuc)} firma, {bulunan} tanesinde mail bulundu -> mailler.csv")


if __name__ == "__main__":
    main()
