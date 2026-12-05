#!/usr/bin/env python3
"""Preview or send application emails for selected rows in mailler.csv."""
import csv
import os
import random
import re
import smtplib
import ssl
import sys
import time
from datetime import date, datetime
from email.message import EmailMessage

CV_DOSYASI = os.environ.get("CV_DOSYASI", "CV.pdf")
GUNLUK_LIMIT = 25
BEKLEME = (60, 150)
SMTP_OTURUM_MESAJ_LIMITI = 20
EVET = {"e", "evet", "x", "1", "yes", "y"}
MAIL_GECERLI = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def csv_ayirici(dosya):
    with open(dosya, encoding="utf-8-sig", newline="") as f:
        baslik = f.readline()
    return ";" if baslik.count(";") > baslik.count(",") else ","


def sablon_oku(ad):
    for yol in (f"sablon_{ad}.txt", "sablon.txt"):
        if os.path.exists(yol):
            with open(yol, encoding="utf-8") as f:
                metin = f.read()
            ilk, _, govde = metin.partition("\n")
            return ilk.replace("Konu:", "").strip(), govde.strip("\n")
    sys.exit(f"sablon_{ad}.txt bulunamadı.")


def doldur(sablon, satir):
    ozel = (satir.get("ozel_cumle") or "").strip()
    if ozel:
        s = sablon.replace("{ozel_cumle}", ozel)
    else:
        s = re.sub(r"^[ \t]*\{ozel_cumle\}[ \t]*\n(?:[ \t]*\n)?", "", sablon, flags=re.M)
        s = s.replace("{ozel_cumle}", "")
    ad = (satir.get("firma_kisa") or "").strip() or satir["firma"].strip()
    gonderen = os.environ.get("GONDEREN_ADI", "").strip() or "Ad Soyad"
    return s.replace("{firma}", ad).replace("{ad_soyad}", gonderen)


def kaydet(satirlar, alanlar, ayirici):
    with open("mailler.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=alanlar, delimiter=ayirici)
        w.writeheader()
        w.writerows(satirlar)


def smtp_baglantisi_ac(adres, sifre):
    baglanti = smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context())
    try:
        baglanti.login(adres, sifre)
    except (smtplib.SMTPException, OSError):
        baglanti.close()
        raise
    return baglanti


def main():
    gercek = "--gonder" in sys.argv
    sablonlar = {}
    baglanti = None
    ayirici = csv_ayirici("mailler.csv")
    with open("mailler.csv", encoding="utf-8-sig") as f:
        okuyucu = csv.DictReader(f, delimiter=ayirici)
        alanlar = okuyucu.fieldnames
        satirlar = list(okuyucu)

    bugun = date.today().isoformat()
    bugun_giden = sum(1 for r in satirlar if (r.get("durum") or "").startswith("gonderildi " + bugun))
    kalan = GUNLUK_LIMIT - bugun_giden
    adaylar = [r for r in satirlar
               if (r.get("gonder") or "").strip().lower() in EVET
               and not (r.get("durum") or "").strip()
               and MAIL_GECERLI.match((r.get("hedef_mail") or "").strip())]
    print(f"Gönderilecek aday: {len(adaylar)} | bugün kalan hak: {max(kalan, 0)}")
    if kalan <= 0 or not adaylar:
        return

    if gercek:
        adres, sifre = os.environ.get("GMAIL_ADRES"), os.environ.get("GMAIL_UYGULAMA_SIFRESI")
        if not adres or not sifre:
            sys.exit("GMAIL_ADRES ve GMAIL_UYGULAMA_SIFRESI ortam değişkenlerini ayarla.")
        if not os.environ.get("GONDEREN_ADI", "").strip():
            sys.exit("GONDEREN_ADI ortam değişkenini ayarla.")
        if not os.path.exists(CV_DOSYASI):
            sys.exit(f"{CV_DOSYASI} bulunamadı.")
        with open(CV_DOSYASI, "rb") as f:
            cv = f.read()
        baglanti = smtp_baglantisi_ac(adres, sifre)
    smtp_oturum_mesaj_sayisi = 0

    for r in adaylar[:kalan]:
        ad = (r.get("sablon") or "backend").strip().lower()
        if ad not in sablonlar:
            sablonlar[ad] = sablon_oku(ad)
        konu_s, govde_s = sablonlar[ad]
        govde = doldur(govde_s, r)
        if not gercek:
            print(f"\n--- {r['hedef_mail']} ({r['firma']}) ---\nKonu: {konu_s}\n\n{govde}\n")
            continue
        if smtp_oturum_mesaj_sayisi >= SMTP_OTURUM_MESAJ_LIMITI:
            baglanti.close()
            baglanti = None
            smtp_oturum_mesaj_sayisi = 0
        if baglanti is None:
            try:
                baglanti = smtp_baglantisi_ac(adres, sifre)
                smtp_oturum_mesaj_sayisi = 0
            except (smtplib.SMTPException, OSError) as e:
                print(f"SMTP bağlantısı yenilenemedi; kalan adaylar beklemede: {e}")
                break
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = adres, r["hedef_mail"].strip(), konu_s
        msg.set_content(govde)
        msg.add_attachment(cv, maintype="application", subtype="pdf",
                           filename=os.path.basename(CV_DOSYASI))
        try:
            baglanti.send_message(msg)
            r["durum"] = "gonderildi " + datetime.now().strftime("%Y-%m-%d %H:%M")
            print("Gönderildi:", r["firma"], r["hedef_mail"])
        except (smtplib.SMTPException, OSError) as e:
            r["durum"] = "hata: " + str(e)[:60]
            print("HATA:", r["firma"], e)
            if isinstance(e, smtplib.SMTPServerDisconnected) or (
                    isinstance(e, smtplib.SMTPResponseException) and e.smtp_code == 421):
                baglanti.close()
                baglanti = None
                smtp_oturum_mesaj_sayisi = 0
        smtp_oturum_mesaj_sayisi += 1
        kaydet(satirlar, alanlar, ayirici)                                
        time.sleep(random.uniform(*BEKLEME))

    if gercek and baglanti is not None:
        baglanti.quit()
    else:
        print("Bu bir denemeydi, hiçbir şey gönderilmedi. Göndermek için: python mail_gonder.py --gonder")


if __name__ == "__main__":
    main()
