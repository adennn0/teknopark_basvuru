"""Helpers for Turkish text casing and company-name cleanup."""
import re


def tr_kucuk(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def tr_buyuk(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


                                               
_EK = re.compile(
    r"(?<!\w)(anonim\s+şirketi|anonim\s+sirketi|limited\s+şirketi|limited\s+sirketi|"
    r"ltd\.?\s*şti\.?|ltd\.?|şti\.?|a\.\s?ş\.?|aş|"
    r"sanayi\s+ve\s+ticaret|san\.?\s*ve\s*tic\.?|san\.?\s*tic\.?|"
    r"dış\s+tic\.?|ith\.?\s*ihr\.?|"
    r"(?:ivedik\s+)?teknopark\s+şubesi|ankara\s+teknopark\s+şubesi|şubesi|"
    r"sanayi|ticaret)(?!\w)"
)
_KISALTMA_KORU = {"ai", "ar-ge", "erp", "it", "ik", "r&d", "tr"}


def kisa_ad(firma, maks=38):
    """Return a shortened and consistently formatted company name."""
    s = " ".join((firma or "").split())
    if not s:
        return ""
    low = tr_kucuk(s)
    aralik = [m.span() for m in _EK.finditer(low)]
    parca, son = [], 0
    for a, b in aralik:
        parca.append(s[son:a])
        son = b
    parca.append(s[son:])
    s = re.sub(r"\s+", " ", "".join(parca)).strip(" .,-–&")
    if not s:
        s = " ".join((firma or "").split())
    if tr_buyuk(s) == s:                                                              
        kelimeler = []
        for k in s.split():
            if tr_kucuk(k) in _KISALTMA_KORU or (len(k) <= 3 and k.isupper() and k.isalpha() and len(s.split()) > 1):
                kelimeler.append(k)
            else:
                kelimeler.append(tr_buyuk(k[:1]) + tr_kucuk(k[1:]))
        s = " ".join(kelimeler)
    if len(s) > maks:
        s = " ".join(s.split()[:3])
    return s
