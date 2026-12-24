# Exosy VideoKontrol

Videoyu Reels, Shorts ya da YouTube'a yüklemeden önce denetleyen terminal aracı. Sorun varsa söyler, istersen düzeltilmiş bir kopya çıkarır. Asıl dosyaya dokunmaz.

```text
$ python videokontrol.py klip.mp4 --hedef reels

klip.mp4 > reels
  1080x1920, 60.00 fps, 15.0 sn, 17.6 MB
  h264 / yuv420p, ses: aac, -17.7 LUFS, tepe -1.9 dBTP
  UYARI  Ses -17.7 LUFS; hedef -14 ±2.
  SONUÇ  paylaşılabilir, uyarılara bak
```

## Kurulum

Python 3.9 ve üstü ile [FFmpeg](https://ffmpeg.org/download.html) gerekir. Ek Python paketi yok.

```bash
git clone https://github.com/Exosy/Exosy-VideoKontrol.git
cd Exosy-VideoKontrol
```

## Kullanım

| Komut | Ne yapar |
|---|---|
| `python videokontrol.py klip.mp4` | Denetler, hedefi videonun yönünden seçer |
| `python videokontrol.py klip.mp4 --hedef shorts` | `reels`, `shorts` ya da `youtube` kurallarıyla denetler |
| `python videokontrol.py klip.mp4 --duzelt` | `klip-hazir.mp4` çıkarır |
| `python videokontrol.py klip.mp4 --hafif 25` | 25 MB altında `klip-hafif.mp4` çıkarır |
| `python videokontrol.py klip.mp4 --kontak` | 12 kareyi tek resimde toplar |

Birden çok dosya verilebilir. Hata varsa çıkış kodu 1 olur.

## Neye bakar

- Yön, oran, çözünürlük, süre
- Video ve ses kodeği, piksel biçimi, faststart
- Ses seviyesi (LUFS), tepe, kırpılma
- Baştaki sessizlik, siyah ilk kare
- Ses ile görüntünün süre farkı

`--duzelt` ses seviyesini, piksel biçimini ve faststart ayarını düzeltir. Videoyu kırpmaz, süresini değiştirmez; yön ve süre hataları sana kalır.

## Sınırlar hakkında

Shorts için 3 dakika sınırı [YouTube Yardım](https://support.google.com/youtube/answer/15424877) sayfasından alındı. Reels'in üst sınırı kaynaktan kaynağa değiştiği için 3 dakikanın üstü hata değil, uyarı. -14 LUFS platformların resmî değeri değil, yaygın kullanılan bir hedef. Hepsi `videokontrol.py` dosyasının başındaki `HEDEFLER` bölümünden değiştirilebilir.

Testler: `python -m unittest discover -s test`

Lisans: MIT
