#!/usr/bin/env python3
"""Exosy VideoKontrol: videoyu paylaşmadan önce denetler, istenirse düzeltilmiş kopya üretir.

  python videokontrol.py video.mp4 --hedef reels
  python videokontrol.py video.mp4 --hedef shorts --duzelt
  python videokontrol.py video.mp4 --hafif 25
  python videokontrol.py video.mp4 --kontak

Kaynak dosyaya hiçbir zaman yazmaz; çıktılar yanına ayrı dosya olarak kaydedilir.
Gereken: Python 3.9+, PATH'te ffmpeg ve ffprobe. Ek Python paketi yok.
Çıkış kodu: 0 = paylaşıma hazır, 1 = hata bulundu, 2 = kullanım ya da dosya sorunu.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# Hedef başına ölçütler. Platformlar bunları değiştirir; değişince yalnız burayı düzenle.
# sure_hata: kesin sınır (sn). sure_uyari: aşılınca yalnız uyarı (sn).
HEDEFLER = {
    # Kaynaklar Reels'in üst sınırında çelişiyor (3 / 15 / 20 dk); ortak nokta 3 dk'dan uzunların
    # yeni izleyiciye önerilmediği. Bu yüzden hata değil, uyarı.
    "reels": {"yon": "dikey", "en": 1080, "boy": 1920, "sure_hata": None, "sure_uyari": 180},
    # https://support.google.com/youtube/answer/15424877 : kare ya da dikey, en fazla 3 dakika.
    "shorts": {"yon": "dikey-kare", "en": 1080, "boy": 1920, "sure_hata": 180, "sure_uyari": None},
    "youtube": {"yon": "yatay", "en": 1920, "boy": 1080, "sure_hata": None, "sure_uyari": None},
}
# Platformlar resmî bir ses hedefi yayımlamıyor; -14 LUFS / -1 dBTP yaygın kullanılan güvenli değerler.
LUFS_HEDEF, LUFS_PAY, TEPE_SINIR = -14.0, 2.0, -1.0


def calistir(komut):
    return subprocess.run(komut, capture_output=True, text=True, encoding="utf-8", errors="replace")


def olc(dosya):
    """ffprobe + ffmpeg ile ham ölçümleri toplar."""
    r = calistir(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(dosya)])
    if r.returncode:
        raise ValueError(f"Dosya okunamadı: {r.stderr.strip() or dosya}")
    p = json.loads(r.stdout)
    v = next((s for s in p["streams"] if s["codec_type"] == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in p["streams"] if s["codec_type"] == "audio"), None)
    if v is None:
        raise ValueError("Dosyada video akışı yok.")
    en, boy = int(v["width"]), int(v["height"])
    donme = next((abs(int(float(d["rotation"]))) for d in v.get("side_data_list", []) if "rotation" in d), 0)
    if donme % 180 == 90:  # telefon kayıtları yan yazılıp döndürme bilgisi taşır
        en, boy = boy, en
    pay, _, payda = v.get("avg_frame_rate", "0/1").partition("/")
    sure = float(p["format"].get("duration") or v.get("duration") or 0)
    m = {
        "en": en, "boy": boy, "sure": sure,
        "fps": float(pay) / float(payda or 1) if float(payda or 1) else 0.0,
        "video_kodek": v.get("codec_name"), "piksel": v.get("pix_fmt"),
        "ses_kodek": a.get("codec_name") if a else None,
        "video_sure": float(v.get("duration") or sure),
        "ses_sure": float(a.get("duration") or sure) if a else None,
        "boyut_mb": Path(dosya).stat().st_size / 1e6,
        "hizli_baslangic": hizli_baslangic(dosya),
        "lufs": None, "tepe": None, "bas_sessizlik": 0.0,
    }
    if a:
        m.update(ses_olc(dosya))
    m["ilk_kare_siyah"] = ilk_kare_siyah(dosya)
    return m


def ses_olc(dosya):
    r = calistir(["ffmpeg", "-hide_banner", "-nostats", "-i", str(dosya), "-vn", "-af",
                  "silencedetect=noise=-50dB:d=0.3,ebur128=peak=true", "-f", "null", "-"])
    ozet = r.stderr[r.stderr.rfind("Summary:"):]
    lufs = re.search(r"I:\s*(-?[\d.]+|-inf)\s*LUFS", ozet)
    tepe = re.search(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS", ozet)
    sessiz = 0.0
    ilk = re.search(r"silence_start:\s*(-?[\d.]+)", r.stderr)
    if ilk and float(ilk.group(1)) <= 0.05:
        son = re.search(r"silence_end:\s*([\d.]+)", r.stderr)
        sessiz = float(son.group(1)) if son else math.inf
    return {"lufs": float(lufs.group(1)) if lufs else None,
            "tepe": float(tepe.group(1)) if tepe else None, "bas_sessizlik": sessiz}


def ilk_kare_siyah(dosya):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(dosya), "-frames:v", "1", "-vf",
                        "scale=64:64,format=gray", "-f", "rawvideo", "-"], capture_output=True)
    return bool(r.stdout) and max(r.stdout) < 32


def hizli_baslangic(dosya):
    """MP4/MOV: moov kutusu mdat'tan önce mi? Başka kapsayıcıda None."""
    with open(dosya, "rb") as f:
        konum, toplam = 0, os.path.getsize(dosya)
        while konum + 8 <= toplam:
            f.seek(konum)
            bas = f.read(16)
            boy, tur = int.from_bytes(bas[:4], "big"), bas[4:8]
            if konum == 0 and tur != b"ftyp":
                return None
            if tur == b"moov":
                return True
            if tur == b"mdat":
                return False
            if boy == 1:
                boy = int.from_bytes(bas[8:16], "big")
            if boy < 8:
                return None
            konum += boy
    return None


def degerlendir(m, hedef):
    """Ölçümleri ölçütlerle karşılaştırır > (hatalar, uyarılar). Dosyaya dokunmaz."""
    h, hata, uyari = HEDEFLER[hedef], [], []
    oran = m["en"] / m["boy"]
    boyut = f'{m["en"]}x{m["boy"]}'
    if h["yon"] == "dikey" and oran >= 1:
        hata.append(f"{hedef} dikey ister, video {boyut}.")
    elif h["yon"] == "dikey-kare" and oran > 1:
        hata.append(f"{hedef} dikey ya da kare ister, video {boyut}.")
    elif h["yon"] == "yatay" and oran <= 1:
        uyari.append(f"Video yatay değil ({boyut}); kısa ise Shorts sayılabilir.")
    elif abs(oran - h["en"] / h["boy"]) > 0.01:
        uyari.append(f'Oran {boyut}; tam ekran için {h["en"]}x{h["boy"]} önerilir.')
    if min(m["en"], m["boy"]) < 1080:
        uyari.append(f"Kısa kenar {min(m['en'], m['boy'])} piksel; 1080 altı bulanık görünebilir.")
    if h["sure_hata"] and m["sure"] > h["sure_hata"]:
        hata.append(f'Süre {m["sure"]:.1f} sn, sınır {h["sure_hata"]} sn.')
    if h["sure_uyari"] and m["sure"] > h["sure_uyari"]:
        uyari.append(f'Süre {m["sure"]:.1f} sn; {h["sure_uyari"]} sn üstü yeni izleyiciye önerilmeyebilir.')
    if m["video_kodek"] != "h264":
        uyari.append(f'Video kodeği {m["video_kodek"]}; en sorunsuzu h264.')
    if m["piksel"] not in ("yuv420p", "yuvj420p"):
        hata.append(f'Piksel biçimi {m["piksel"]}; telefonlarda açılması için yuv420p gerekir.')
    if m["hizli_baslangic"] is False:
        uyari.append("Dosya başlığı sonda (faststart yok); web'de geç açılır.")
    if m["ilk_kare_siyah"]:
        uyari.append("İlk kare siyah; kapak ve otomatik oynatma boş görünür.")
    if m["ses_kodek"] is None:
        uyari.append("Ses akışı yok.")
        return hata, uyari
    if m["ses_kodek"] != "aac":
        uyari.append(f'Ses kodeği {m["ses_kodek"]}; en sorunsuzu aac.')
    fark = abs(m["video_sure"] - m["ses_sure"])
    if fark > 0.1:
        uyari.append(f"Ses ile görüntü süresi {fark:.2f} sn farklı.")
    if m["lufs"] is None or m["lufs"] <= -70:
        uyari.append("Ses akışı var ama duyulur ses yok.")
        return hata, uyari
    if abs(m["lufs"] - LUFS_HEDEF) > LUFS_PAY:
        uyari.append(f'Ses {m["lufs"]:.1f} LUFS; hedef {LUFS_HEDEF:.0f} ±{LUFS_PAY:.0f}.')
    if m["tepe"] is not None and m["tepe"] > 0:
        hata.append(f'Ses kırpılıyor: tepe {m["tepe"]:.1f} dBTP.')
    elif m["tepe"] is not None and m["tepe"] > TEPE_SINIR + 0.05:
        uyari.append(f'Ses tepesi {m["tepe"]:.1f} dBTP; {TEPE_SINIR:.0f} altı güvenli.')
    if 1.0 < m["bas_sessizlik"]:
        uyari.append(f'İlk {m["bas_sessizlik"]:.1f} sn sessiz; izleyici kaydırabilir.')
    return hata, uyari


def cikti_yolu(kaynak, ek, uzanti=".mp4"):
    kaynak = Path(kaynak)
    yol, n = kaynak.with_name(f"{kaynak.stem}-{ek}{uzanti}"), 2
    while yol.exists():
        yol, n = kaynak.with_name(f"{kaynak.stem}-{ek}-{n}{uzanti}"), n + 1
    return yol


def ffmpeg(*a):
    r = calistir(["ffmpeg", "-v", "error", "-n", *map(str, a)])
    if r.returncode:
        raise ValueError("ffmpeg: " + r.stderr.strip()[-600:])


def ses_filtresi(dosya, m):
    """İki geçişli loudnorm; ses zaten uygunsa None (sese dokunma)."""
    if m["lufs"] is None or m["lufs"] <= -70:
        return None
    if abs(m["lufs"] - LUFS_HEDEF) <= LUFS_PAY and (m["tepe"] is None or m["tepe"] <= TEPE_SINIR + 0.05):
        return None
    # AAC'ye çevirmek tepeyi biraz yükseltir, bu yüzden sınırdan 0,5 dB pay bırakılır.
    temel = f"loudnorm=I={LUFS_HEDEF}:TP={TEPE_SINIR - 0.5}:LRA=11"
    r = calistir(["ffmpeg", "-hide_banner", "-nostats", "-i", str(dosya), "-vn", "-af",
                  temel + ":print_format=json", "-f", "null", "-"])
    o = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
    return (f"{temel}:measured_I={o['input_i']}:measured_TP={o['input_tp']}:measured_LRA={o['input_lra']}"
            f":measured_thresh={o['input_thresh']}:offset={o['target_offset']}:linear=true,aresample=48000")


def duzelt(dosya, m):
    """Yalnız gereken akışı yeniden kodlar. Kırpmaz, oranı ya da süreyi değiştirmez."""
    yol = cikti_yolu(dosya, "hazir")
    goruntu_iyi = m["video_kodek"] == "h264" and m["piksel"] in ("yuv420p", "yuvj420p")
    a = ["-i", dosya, "-map", "0:v:0", "-map", "0:a:0?"]
    a += ["-c:v", "copy"] if goruntu_iyi else [
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p"]
    if m["ses_kodek"]:
        f = ses_filtresi(dosya, m)
        if f:
            a += ["-af", f, "-c:a", "aac", "-b:a", "192k"]
        else:
            a += ["-c:a", "copy"] if m["ses_kodek"] == "aac" else ["-c:a", "aac", "-b:a", "192k"]
    ffmpeg(*a, "-movflags", "+faststart", yol)
    return yol


def hafiflet(dosya, m, mb):
    """İki geçişli kodlama ile hedef boyutun altında kopya."""
    ses_kbps = 128 if m["ses_kodek"] else 0
    video_kbps = int(mb * 8000 * 0.96 / m["sure"]) - ses_kbps
    if video_kbps < 150:
        raise ValueError(f"{mb:g} MB bu süre için çok küçük ({m['sure']:.0f} sn); görüntüye {max(video_kbps, 0)} kbps kalıyor.")
    if m["boyut_mb"] <= mb:
        raise ValueError(f"Dosya zaten {m['boyut_mb']:.1f} MB; {mb:g} MB hedefi için küçültmeye gerek yok.")
    yol = cikti_yolu(dosya, "hafif")
    with tempfile.TemporaryDirectory() as g:
        ortak = ["-map", "0:v:0", "-c:v", "libx264", "-preset", "slow", "-b:v", f"{video_kbps}k",
                 "-maxrate", f"{int(video_kbps * 1.5)}k", "-bufsize", f"{video_kbps * 2}k",
                 "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-pix_fmt", "yuv420p", "-passlogfile", os.path.join(g, "gecis")]
        ffmpeg("-i", dosya, *ortak, "-pass", 1, "-an", "-f", "null", os.devnull)
        ses = ["-map", "0:a:0", "-c:a", "aac", "-b:a", f"{ses_kbps}k"] if ses_kbps else []
        ffmpeg("-i", dosya, *ortak, "-pass", 2, *ses, "-movflags", "+faststart", yol)
    return yol


def kontak(dosya, m, adet=12):
    """Videoya eşit aralıkla yayılmış karelerden tek resim."""
    sutun = 6 if m["boy"] > m["en"] else 4
    yol = cikti_yolu(dosya, "kontak", ".jpg")
    ffmpeg("-i", dosya, "-vf", f"fps={adet / m['sure']:.6f}:round=up,scale=320:-2,tile={sutun}x{adet // sutun}:margin=8:padding=8",
           "-frames:v", 1, "-q:v", 3, yol)
    return yol


def yazdir(dosya, m, hedef, hata, uyari):
    lufs = "yok" if m["lufs"] is None else f'{m["lufs"]:.1f} LUFS, tepe {m["tepe"]:.1f} dBTP'
    print(f'\n{Path(dosya).name}  >  {hedef}')
    print(f'  {m["en"]}x{m["boy"]}, {m["fps"]:.2f} fps, {m["sure"]:.1f} sn, {m["boyut_mb"]:.1f} MB')
    print(f'  {m["video_kodek"]} / {m["piksel"]}, ses: {m["ses_kodek"] or "yok"}, {lufs}')
    for x in hata:
        print("  HATA   " + x)
    for x in uyari:
        print("  UYARI  " + x)
    print("  SONUÇ  " + ("paylaşma, önce düzelt" if hata else "paylaşılabilir, uyarılara bak" if uyari else "paylaşıma hazır"))


def main(argv=None):
    for akis in (sys.stdout, sys.stderr):
        akis.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Videoyu paylaşmadan önce denetler.")
    ap.add_argument("video", nargs="+")
    ap.add_argument("--hedef", choices=HEDEFLER, help="verilmezse yön ve süreye göre seçilir")
    ap.add_argument("--duzelt", action="store_true", help="ses seviyesi, piksel biçimi ve başlığı düzeltilmiş kopya üret")
    ap.add_argument("--hafif", type=float, metavar="MB", help="bu boyutun altında kopya üret")
    ap.add_argument("--kontak", action="store_true", help="12 karelik önizleme resmi üret")
    a = ap.parse_args(argv)
    kod = 0
    for dosya in a.video:
        try:
            if not Path(dosya).is_file():
                raise ValueError(f"Dosya yok: {dosya}")
            m = olc(dosya)
            hedef = a.hedef or ("youtube" if m["en"] > m["boy"] else "reels")
            hata, uyari = degerlendir(m, hedef)
            yazdir(dosya, m, hedef, hata, uyari)
            if a.kontak:
                print("  Kontak: " + str(kontak(dosya, m)))
            if a.hafif:
                y = hafiflet(dosya, m, a.hafif)
                print(f"  Hafif:  {y}  ({y.stat().st_size / 1e6:.1f} MB)")
            if a.duzelt:
                y = duzelt(dosya, m)
                m = olc(y)
                hata, uyari = degerlendir(m, hedef)
                yazdir(y, m, hedef, hata, uyari)
            kod = max(kod, 1 if hata else 0)
        except FileNotFoundError:
            print("ffmpeg ya da ffprobe bulunamadı; kurup PATH'e ekle.", file=sys.stderr)
            return 2
        except ValueError as e:
            print(f"\n{dosya}: {e}", file=sys.stderr)
            kod = 2
    return kod


if __name__ == "__main__":
    sys.exit(main())
