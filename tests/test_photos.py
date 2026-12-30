import os
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image

from photo_selector.photos import Photo, check_output, discover, export, load


class PhotoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "source"
        self.src.mkdir()
        self.out = self.root / "selected"

    def test_discovery_is_recursive_case_insensitive_and_skips_links(self):
        deep = self.src / "year" / "event" / "phone"
        deep.mkdir(parents=True)
        expected = [self.src / "a.jpg", deep / "b.JpEg", deep / "c.PNG"]
        for path in [*expected, deep / "d.heic", self.src / "e.gif"]:
            path.touch()
        (deep / "alias.jpg").symlink_to(expected[0])
        (deep / "loop").symlink_to(self.src)
        self.assertEqual(discover(self.src), expected)
        self.assertEqual(discover(deep), expected[1:])

    def test_preview_rotates_for_exif_and_reads_nested_capture_time(self):
        path = self.src / "phone.jpg"
        exif = Image.Exif()
        exif[274] = 6
        exif[34665] = {36867: "2021:05:04 15:00:00", 36881: "+02:00", 37521: "125"}
        image = Image.new("RGB", (2400, 1600), "blue")
        image.paste("red", (0, 0, 1200, 1600))
        image.save(path, exif=exif)
        photo, pixels = load(path)
        self.assertEqual(pixels.shape, (3, 256, 256))
        self.assertGreater(pixels[0, 30, 128], 240)
        self.assertGreater(pixels[2, 210, 128], 240)
        self.assertEqual(photo.taken, datetime(2021, 5, 4, 13, tzinfo=UTC).timestamp() + 0.125)

    def test_export_is_chronological_and_preserves_bytes_and_mtime(self):
        paths = [self.src / "a.jpg", self.src / "b.png"]
        exif = Image.Exif()
        exif[36867] = "2021:02:01 00:00:00"
        Image.new("RGB", (500, 300), "green").save(paths[0], exif=exif)
        exif[36867] = "invalid"
        Image.new("RGBA", (30, 50)).save(paths[1], exif=exif)
        for i, path in enumerate(paths):
            os.utime(path, (1000 + i, 1000 + i))
        originals = [p.read_bytes() for p in paths]
        photos = [load(p)[0] for p in paths]
        export(photos, self.out)
        self.assertEqual([p.read_bytes() for p in paths], originals)
        copies = sorted(self.out.iterdir())
        self.assertEqual([p.name for p in copies], ["0001_b.png", "0002_a.jpg"])
        self.assertEqual([p.read_bytes() for p in copies], originals[::-1])
        self.assertEqual([p.stat().st_mtime for p in copies], [1001, 1000])

    def test_refuses_unsafe_destinations_and_never_follows_existing_file(self):
        source = self.src / "x.jpg"
        source.write_bytes(b"untouched")
        self.out.mkdir()
        check_output(self.src, self.out)
        (self.out / "0001_x.jpg").symlink_to(source)
        for dest in (self.src, self.root, self.out, source):
            with self.assertRaises(ValueError):
                check_output(self.src, dest)
        with self.assertRaises(FileExistsError):
            export([Photo(source, 0)], self.out)
        self.assertEqual(source.read_bytes(), b"untouched")
