#!/usr/bin/env python3
"""Collect company names and website URLs from configured technopark directories."""
import csv
import json
import os
import re
import sys
import time
from urllib.parse import urljoin, urlparse

if os.name == "nt":
    import truststore
    truststore.inject_into_ssl()

import requests
from bs4 import BeautifulSoup

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

                                                                              
                                              
                                                                              
                                                                                            
                                                                              
PARKLAR = [
    {"ad": "ODTÜ Teknokent", "tip": "odtu",
     "url": "https://odtuteknokent.com.tr/tr/firmalar/tum-firmalar.php",
     "data_url": "https://odtuteknokent.com.tr/assets/data/companies.json"},
    {"ad": "Teknopark Ankara", "tip": "liste",
     "url": "https://www.teknoparkankara.com.tr/firmalar"},
    {"ad": "Ankara Üniversitesi Teknokent", "tip": "ankara",
     "url": "https://ankarateknokent.com/firmalar/"},
    {"ad": "Hacettepe Teknokent", "tip": "hacettepe",
     "url": "https://www.hacettepeteknokent.com.tr/tr/firma_rehberi/bilgisayar_ve_iletisim_teknolojileri-16"},
    {"ad": "Bilkent Cyberpark", "tip": "cyberpark",
     "url": "https://www.cyberpark.com.tr/firma-arsiv/{page}"},
    {"ad": "Gazi Teknopark", "tip": "gazi",
     "url": "https://www.gaziteknopark.com.tr/allcompany",
     "api_url": "https://api.gaziteknopark.com.tr/Unit/GetUnitByPaginationAll"},
                                                                                  
]

SOSYAL = ("facebook.com", "fb.com", "twitter.com", "x.com", "instagram.com",
          "linkedin.com", "youtube.com", "youtu.be", "t.me", "wa.me",
          "whatsapp.com", "google.com", "goo.gl", "g.page", "apple.com",
          "tiktok.com", "pinterest.com", "medium.com", "github.com")

YOK_BASLIK = {"firmalar", "menü", "menu", "ana sayfa", "firma detay", "firmalarımız",
              "teknokent", "odtü teknokent", "odtü ana kampüs",
              "odtü met yerleşkesi", "ostim merkezi", "firma bilgileri",
              "yerleşkeler"}

AD_ANAHTAR = ("name", "title", "firmaadi", "firma_adi", "ad", "unvan",
              "companyname", "company_name", "baslik")
URL_ANAHTAR = ("website", "web", "url", "link", "site", "websitesi", "web_site",
               "weburl", "webadresi")


def normalize(url):
    url = (url or "").strip()
    if not url or " " in url:
        return None
    if not url.lower().startswith(("http://", "https://")):
        if "." not in url:
            return None
        url = "https://" + url
    return url


def alan_adi(url):
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def harici_mi(url, park_url):
    n = normalize(url)
    if not n:
        return False
    d, pd = alan_adi(n), alan_adi(park_url)
    if not d or d == pd or d.endswith("." + pd):
        return False
    return not any(d == s or d.endswith("." + s) for s in SOSYAL)


def odtu_tara(park, deneme=False):
    oturum = requests.Session()
    oturum.headers["User-Agent"] = UA
    r = oturum.get(park["data_url"], timeout=30)
    r.raise_for_status()
    firmalar = r.json()
    if not isinstance(firmalar, list) or not firmalar:
        raise ValueError("ODTÜ Teknokent firma verisi boş veya beklenmeyen biçimde")

    if deneme:
        firmalar = firmalar[:30]

    sonuc = []
    for i, firma in enumerate(firmalar):
        ad = (firma.get("name") or "").strip()
        if not ad:
            continue
        site = normalize(firma.get("url"))
        if site and not harici_mi(site, park["url"]):
            site = None
        profil_url = urljoin(park["url"], f"detail.php?id={i}")
        sonuc.append((ad, site or "", profil_url))
    return sonuc


def json_tara(obj, cikti):
    if isinstance(obj, dict):
        low = {str(k).lower(): v for k, v in obj.items()}
        ad = next((low[k] for k in AD_ANAHTAR if isinstance(low.get(k), str)), None)
        url = next((low[k] for k in URL_ANAHTAR
                    if isinstance(low.get(k), str) and low[k].strip()), None)
        if ad and url:
            cikti.append((ad.strip(), url.strip()))
        for v in obj.values():
            json_tara(v, cikti)
    elif isinstance(obj, list):
        for v in obj:
            json_tara(v, cikti)


def liste_tara(park):
    from playwright.sync_api import sync_playwright
    ad_dosya = re.sub(r"\W+", "_", park["ad"])
    json_cevaplar, sonuc = [], []
    with sync_playwright() as p:
        tarayici = p.chromium.launch(headless=True)
        sayfa = tarayici.new_page(user_agent=UA)

        def yakala(resp):
            try:
                if "json" in (resp.headers.get("content-type") or ""):
                    json_cevaplar.append(resp.json())
            except Exception:
                pass

        sayfa.on("response", yakala)
        sayfa.goto(park["url"], wait_until="networkidle", timeout=60000)
        for _ in range(30):                                                              
            sayfa.mouse.wheel(0, 4000)
            sayfa.wait_for_timeout(700)
            for metin in ("Daha Fazla", "Devamı", "Load more", "Daha fazla yükle"):
                try:
                    sayfa.get_by_text(metin, exact=False).first.click(timeout=300)
                except Exception:
                    pass
        linkler = sayfa.eval_on_selector_all(
            "a[href]",
            "els => els.map(e => ({href: e.href, text: (e.innerText || e.title || '').trim()}))")
        tarayici.close()

                                                                   
    with open(f"debug_{ad_dosya}.json", "w", encoding="utf-8") as f:
        json.dump({"json_cevaplar": json_cevaplar, "linkler": linkler}, f,
                  ensure_ascii=False, indent=1)

                                                                          
    ham = []
    json_tara(json_cevaplar, ham)
    for ad, url in ham:
        if harici_mi(url, park["url"]):
            sonuc.append((ad, normalize(url), park["url"]))
                                    
    for l in linkler:
        if l["text"] and harici_mi(l["href"], park["url"]):
            sonuc.append((l["text"].split("\n")[0].strip(), normalize(l["href"]), park["url"]))
    return sonuc


def _sayfa_soup(oturum, url):
    r = oturum.get(url, timeout=30)
    r.raise_for_status()
    if r.encoding in (None, "ISO-8859-1"):
        r.encoding = r.apparent_encoding
    return BeautifulSoup(r.text, "html.parser")


def _mutlak_url(url, taban):
    if url.lower().startswith("www."):
        return normalize(url)
    return urljoin(taban, url)


def _harici_site_bul(soup, park_url):
    adaylar = re.findall(r"(?:https?://|www\.)[^\s<>\"'()]+",
                         soup.get_text(" ", strip=True), flags=re.IGNORECASE)
    adaylar += [a.get("href", "") for a in soup.select("a[href]")]
    for aday in adaylar:
        aday = aday.rstrip(".,;:!?)")
        url = _mutlak_url(aday, park_url)
        if harici_mi(url, park_url):
            return normalize(url)
    return None


def _firma_linkleri(soup, selector):
    bulunan, gorulen = [], set()
    for a in soup.select(selector):
        href = a.get("href", "").strip()
        ad_el = a.find(["h2", "h3", "h4"])
        ad = ad_el.get_text(" ", strip=True) if ad_el else a.get_text(" ", strip=True)
        if href and ad and href not in gorulen:
            gorulen.add(href)
            bulunan.append((ad, href))
    return bulunan


def ankara_tara(park):
    oturum = requests.Session()
    oturum.headers["User-Agent"] = UA
    liste = _sayfa_soup(oturum, park["url"])
    sonuc = []
    firmalar = _firma_linkleri(liste, 'a[href*="/firma/"]')
    if not firmalar:
        raise ValueError("Ankara Üniversitesi Teknokent firma bağlantısı bulunamadı")
    for ad, profil in firmalar:
        profil_url = urljoin(park["url"], profil)
        try:
            detay = _sayfa_soup(oturum, profil_url)
        except requests.RequestException as e:
            print(f"  {ad}: profil alınamadı ({e})")
            sonuc.append((ad, "", profil_url))
            continue
        site = _harici_site_bul(detay, park["url"])
        sonuc.append((ad, site or "", profil_url))
        time.sleep(0.3)
    return sonuc


def hacettepe_tara(park):
    oturum = requests.Session()
    oturum.headers["User-Agent"] = UA
    liste = _sayfa_soup(oturum, park["url"])
    sonuc = []
    firmalar = _firma_linkleri(liste, 'a[href*="/tr/firma/"]')
    if not firmalar:
        raise ValueError("Hacettepe Teknokent firma bağlantısı bulunamadı")
    for ad, profil in firmalar:
        profil_url = urljoin(park["url"], profil)
        try:
            detay = _sayfa_soup(oturum, profil_url)
        except requests.RequestException as e:
            print(f"  {ad}: profil alınamadı ({e})")
            sonuc.append((ad, "", profil_url))
            continue
        site = _harici_site_bul(detay, park["url"])
        sonuc.append((ad, site or "", profil_url))
        time.sleep(0.3)
    return sonuc


def cyberpark_tara(park):
    oturum = requests.Session()
    oturum.headers["User-Agent"] = UA
    ilk_url = park["url"].format(page=1)
    ilk_sayfa = _sayfa_soup(oturum, ilk_url)
    son_sayfa = 1
    for a in ilk_sayfa.select('a[href*="/firma-arsiv/"]'):
        match = re.search(r"/firma-arsiv/(\d+)", a.get("href", ""))
        if match:
            son_sayfa = max(son_sayfa, int(match.group(1)))

    sonuc = []
    for sayi in range(1, son_sayfa + 1):
        url = park["url"].format(page=sayi)
        soup = ilk_sayfa if sayi == 1 else _sayfa_soup(oturum, url)
        sayfa_firma_sayisi = 0
        for h3 in soup.select("h3"):
            ad = h3.get_text(" ", strip=True)
            if not ad or ad.lower() in YOK_BASLIK:
                continue
            a = h3.find_parent("a", href=True)
            site = _mutlak_url(a["href"], url) if a else None
            if site and not harici_mi(site, park["url"].format(page=1)):
                site = None
            sonuc.append((ad, site or "", url))
            sayfa_firma_sayisi += 1
        if not sayfa_firma_sayisi:
            raise ValueError(f"Bilkent Cyberpark arşiv sayfasında firma bulunamadı: {sayi}")
        time.sleep(0.3)
    return sonuc


def gazi_tara(park):
    oturum = requests.Session()
    oturum.headers["User-Agent"] = UA
    r = oturum.get(park["api_url"], timeout=30)
    r.raise_for_status()
    payload = r.json()
    if payload.get("resultType") != 1:
        raise ValueError(f"Gazi Teknopark API hatası: {payload.get('message') or 'bilinmeyen hata'}")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ValueError("Gazi Teknopark API yanıtında firma verisi bulunamadı")
    firmalar = data.get("unitUi") or []
    if not firmalar:
        firmalar = [firma for sayfa in data.get("unitUIPage", [])
                    for firma in sayfa.get("unitUi", [])]
    if not firmalar:
        raise ValueError("Gazi Teknopark API yanıtında şirket kaydı bulunamadı")

    sonuc = []
    for kayit in firmalar:
        unit = kayit.get("unit") or {}
        ad = (unit.get("name") or "").strip()
        site = _harici_site_bul(
            BeautifulSoup(str(unit.get("description") or ""), "html.parser"),
            park["url"])
        if ad:
            sonuc.append((ad, site or "", park["api_url"]))
    return sonuc


def main():
    deneme = "--deneme" in sys.argv
    tum = []
    for park in PARKLAR:
        print(f"\n== {park['ad']} ==")
        try:
            tip = park["tip"]
            if tip == "odtu":
                bulunan = odtu_tara(park, deneme)
            elif tip == "ankara":
                bulunan = ankara_tara(park)
            elif tip == "hacettepe":
                bulunan = hacettepe_tara(park)
            elif tip == "cyberpark":
                bulunan = cyberpark_tara(park)
            elif tip == "gazi":
                bulunan = gazi_tara(park)
            else:
                bulunan = liste_tara(park)
        except Exception as e:
            print("  HATA:", e)
            continue
        print(f"  -> {len(bulunan)} firma bulundu")
        tum += [(park["ad"], a, s, u) for a, s, u in bulunan]

    if os.path.exists("firmalar_manuel.csv"):
        with open("firmalar_manuel.csv", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                s = normalize(r.get("website"))
                if r.get("firma") and s:
                    tum.append((r.get("park", "Manuel"), r["firma"].strip(), s, "manuel"))

    gorulen, cikti = set(), []
    for park, ad, site, kaynak in tum:
        if site:
            anahtar = "site:" + alan_adi(site)
        else:
            firma_anahtari = " ".join(ad.casefold().split())
            anahtar = f"firma:{park.casefold()}:{firma_anahtari}"
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        cikti.append({"park": park, "firma": ad, "website": site, "kaynak": kaynak})

    with open("firmalar.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["park", "firma", "website", "kaynak"])
        w.writeheader()
        w.writerows(cikti)
    print(f"\nToplam {len(cikti)} firma firmalar.csv dosyasına yazıldı.")
    if len(cikti) < 20:
        print("Az firma çıktı. Oluşan debug_*.json dosyalarını bana gönderirsen "
              "o site için ayarı düzeltirim.")


if __name__ == "__main__":
    main()
