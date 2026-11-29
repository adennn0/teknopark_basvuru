# Teknopark Firma Araçları

Ankara teknoparklarının herkese açık firma rehberlerini taramak, firma web sitelerinde yayımlanan iletişim adreslerini bulmak ve başvuru e-postalarını gözden geçirip göndermek için Python araçları.

Bu kopyada kişisel CV, e-posta listesi, firma çıktısı veya gönderen bilgisi bulunmaz. CSV ve PDF çıktıları Git tarafından yok sayılır.

## Gereksinimler

- Python 3.10 veya üzeri
- Playwright'ın desteklediği bir tarayıcı
- E-posta göndermek istersen, SMTP erişimi olan bir e-posta hesabı

## Kurulum (Windows / PowerShell)

Proje klasöründe terminal açıp çalıştır:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py -m playwright install chromium
```

## Kullanım

Komutları proje klasöründeki terminalden çalıştır.

### 1. Firma listesini oluştur

```powershell
py firma_topla.py --deneme
```

`--deneme`, ODTÜ listesini ilk 30 kayıtla sınırlar; diğer parkların taraması devam eder. Tam tarama için:

```powershell
py firma_topla.py
```

Çıktı `firmalar.csv` dosyasıdır. Web sitelerinin kullanım koşullarına uy, sitelere aşırı istek göndermemek için tarama hızını artırma.

### 2. İletişim adreslerini bul

Önce küçük bir deneme:

```powershell
py mail_bul.py --limit 30
```

Devam etmek veya tüm firmaları işlemek için:

```powershell
py mail_bul.py
```

Sonuçlar `mailler.csv` dosyasına yazılır. Bulunan adresleri ve önerileri göndermeden önce elle kontrol et.

### 3. Firmalara göre cümleleri hazırla

```powershell
py ozel_cumle_uret.py --hizli
```

Bu seçenek mevcut kayıtlarla çalışır ve yeni site isteği göndermez. Site bilgilerini yeniden incelemek için `--hizli` olmadan çalıştırabilirsin. Oluşturulan `ozel_cumle` alanlarını kontrol edip yanlış olanları düzelt veya sil.

### 4. E-posta şablonlarını düzenle

`sablon_backend.txt` ve `sablon_ml.txt` örnek şablonlardır. Kendi becerilerini ve deneyimini ekleyip göndermeden önce metinleri gözden geçir.

Desteklenen yer tutucular:

- `{firma}`: CSV'deki firma adı
- `{ozel_cumle}`: firma için hazırlanmış cümle; boşsa bu satır e-postadan kaldırılır
- `{ad_soyad}`: `GONDEREN_ADI` ortam değişkeni

CV'ni proje klasörüne `CV.pdf` adıyla koyabilirsin. Farklı bir yol kullanacaksan `CV_DOSYASI` ortam değişkenini ayarla. CV dosyaları Git'e eklenmez.

### 5. Alıcıları kontrol et ve gönder

`mailler.csv` dosyasını Excel'de açıp yalnızca göndermek istediklerinin `gonder` sütununa `e` yaz. Önce deneme modu:

```powershell
py mail_gonder.py
```

Bu komut seçili adayların önizlemesini verir, e-posta göndermez. Önizlemede alıcıları ve içeriği kontrol et. `--gonder` seçili, geçerli adresli ve `durum` alanı boş olan tüm adaylara gerçek e-posta gönderir:

```powershell
py mail_gonder.py --gonder
```

Varsayılan günlük uygulama sınırı 25 e-postadır; gönderimler arasında 60–150 saniye beklenir. Bu ayarlar e-posta sağlayıcısının limitlerini veya teslimatı garanti etmez. Yalnızca başvuru göndermen için uygun adresleri kullan; istenmeyen toplu e-posta göndermemeye ve geri dönen adresleri tekrar denememeye dikkat et.

Gmail için normal hesap şifresi yerine Google'ın izin verdiği kimlik doğrulama yöntemini kullan. Uygulama şifresi kullanılabiliyorsa hesapta 2 Adımlı Doğrulama gerekir. Hesap bilgilerini sohbete, koda veya GitHub'a koyma.

PowerShell'de gönderen bilgilerini ayarlamak için:

```powershell
$env:GONDEREN_ADI = "Ad Soyad"
$env:GMAIL_ADRES = "sen@example.com"
$env:CV_DOSYASI = "CV.pdf"
$secure = Read-Host "E-posta sağlayıcısının uygulama şifresi" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $env:GMAIL_UYGULAMA_SIFRESI = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) -replace '\s',''
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
}
```

Bu değerler yalnızca mevcut PowerShell oturumu için ayarlanır. Sağlayıcın OAuth2 gerektiriyorsa, gönderim kodunu bu yöntemle kullanmadan önce OAuth2 desteği eklenmelidir.

## GitHub'a yüklemeden önce

`firmalar.csv`, `mailler.csv`, PDF dosyaları, debug çıktıları ve `.env` Git tarafından yok sayılır. Yine de yüklemeden önce commit'e hangi dosyaların gireceğini kontrol et; kişisel CV, e-posta adresleri, parolalar veya kişisel şablonları paylaşma.

## Lisans

Bu proje için lisans eklenmemiştir. Kod GitHub'da görülebilir; ancak yeniden kullanım için açık bir lisans izni verilmiş değildir.
