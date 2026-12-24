"""Test videolarını ffmpeg ile üretir; depoda hazır video yok."""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import videokontrol as vk


def uret(yol, boyut="1080x1920", sure=3, ses="volume=0.5", piksel="yuv420p", kaynak="testsrc2", ek=()):
    k = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
         f"{kaynak}=s={boyut}:r=30:d={sure}" if kaynak != "siyah" else f"color=black:s={boyut}:r=30:d={sure}"]
    if ses:
        k += ["-f", "lavfi", "-i", f"sine=f=440:r=48000:d={sure}", "-af", ses, "-c:a", "aac"]
    subprocess.run(k + ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", piksel, *ek, str(yol)], check=True)
    return yol


class Testler(unittest.TestCase):
    def setUp(self):
        self._g = tempfile.TemporaryDirectory()
        self.g = Path(self._g.name)

    def tearDown(self):
        self._g.cleanup()

    def bak(self, yol, hedef):
        m = vk.olc(yol)
        return (m, *vk.degerlendir(m, hedef))

    def test_yatay_video_reels_icin_hata(self):
        _, hata, _ = self.bak(uret(self.g / "a.mp4", "1920x1080"), "reels")
        self.assertTrue(any("dikey" in x for x in hata))

    def test_kare_shorts_olur_reels_olmaz(self):
        y = uret(self.g / "a.mp4", "1080x1080")
        self.assertEqual(self.bak(y, "shorts")[1], [])
        self.assertTrue(self.bak(y, "reels")[1])

    def test_shorts_sure_siniri(self):
        m = vk.olc(uret(self.g / "a.mp4"))
        self.assertEqual(vk.degerlendir({**m, "sure": 180.0}, "shorts")[0], [])
        self.assertTrue(vk.degerlendir({**m, "sure": 180.5}, "shorts")[0])
        self.assertEqual(vk.degerlendir({**m, "sure": 200.0}, "reels")[0], [])

    def test_siyah_ilk_kare_ve_sessiz_video(self):
        m, _, uyari = self.bak(uret(self.g / "a.mp4", kaynak="siyah", ses=None), "reels")
        self.assertTrue(m["ilk_kare_siyah"])
        self.assertTrue(any("Ses akışı yok" in x for x in uyari))

    def test_bastaki_sessizlik(self):
        m, _, uyari = self.bak(uret(self.g / "a.mp4", ses="volume='if(lt(t,1.5),0,0.5)':eval=frame"), "reels")
        self.assertAlmostEqual(m["bas_sessizlik"], 1.5, delta=0.1)
        self.assertTrue(any("sessiz" in x for x in uyari))

    def test_faststart(self):
        self.assertFalse(vk.hizli_baslangic(uret(self.g / "a.mp4")))
        self.assertTrue(vk.hizli_baslangic(uret(self.g / "b.mp4", ek=("-movflags", "+faststart"))))

    def test_duzelt_sorunlari_giderir_kaynaga_dokunmaz(self):
        y = uret(self.g / "a.mp4", ses="volume=0.05", piksel="yuv444p")
        once = y.read_bytes()
        m, hata, _ = self.bak(y, "reels")
        self.assertTrue(any("yuv420p" in x for x in hata))
        yeni = vk.duzelt(y, m)
        n, hata, uyari = self.bak(yeni, "reels")
        self.assertEqual((hata, uyari), ([], []))
        self.assertAlmostEqual(n["lufs"], -14, delta=1)
        self.assertLessEqual(n["tepe"], -1)
        self.assertAlmostEqual(n["sure"], m["sure"], delta=0.1)
        self.assertEqual(y.read_bytes(), once)

    def test_ikinci_cikti_ilkinin_uzerine_yazmaz(self):
        y = uret(self.g / "a.mp4")
        m = vk.olc(y)
        self.assertNotEqual(vk.duzelt(y, m), vk.duzelt(y, m))

    def test_hafif_sinirin_altinda_kalir(self):
        y = uret(self.g / "a.mp4", sure=6, ek=("-crf", "5"))
        m = vk.olc(y)
        self.assertGreater(m["boyut_mb"], 2)
        self.assertLessEqual(vk.hafiflet(y, m, 2).stat().st_size / 1e6, 2)
        with self.assertRaises(ValueError):
            vk.hafiflet(y, m, 0.05)

    def test_kontak(self):
        y = uret(self.g / "a.mp4")
        self.assertGreater(vk.kontak(y, vk.olc(y)).stat().st_size, 5000)

    def test_cikis_kodlari(self):
        iyi = uret(self.g / "a.mp4")
        with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO())), contextlib.redirect_stderr(io.TextIOWrapper(io.BytesIO())):
            self.assertEqual(vk.main([str(iyi), "--hedef", "reels"]), 0)
            self.assertEqual(vk.main([str(uret(self.g / "b.mp4", "1920x1080")), "--hedef", "reels"]), 1)
            self.assertEqual(vk.main([str(self.g / "yok.mp4")]), 2)


if __name__ == "__main__":
    unittest.main()
