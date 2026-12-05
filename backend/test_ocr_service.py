import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.core.config import settings
from app.services.ocr_service import TesseractOCRService, ocr_service
from app.utils.ffmpeg import extract_frames, get_ffmpeg_binary


class FakeTesseractAPI:
    def __init__(self, results):
        self.results = results
        self.current_result = 0

    def SetVariable(self, *_args):
        pass

    def SetPageSegMode(self, *_args):
        pass

    def SetImage(self, *_args):
        pass

    def GetUTF8Text(self):
        return self.results[self.current_result][0]

    def MeanTextConf(self):
        confidence = self.results[self.current_result][1]
        self.current_result = min(self.current_result + 1, len(self.results) - 1)
        return confidence


class OCRServiceTests(unittest.TestCase):
    def test_keeps_low_confidence_engine_text_verbatim(self):
        raw_text = "  x = 1O  \n!=\n\n  y_2 / 3\n"
        api = FakeTesseractAPI([
            (raw_text, 40),
            ("x = 10\n", 43),
        ])
        service = object.__new__(TesseractOCRService)
        service.tessdata_dir = Path(".")
        service._available = True
        service._api = api
        service._api_lock = threading.Lock()

        with tempfile.TemporaryDirectory(prefix="ocr-verbatim-test-") as temp_dir:
            frame_path = Path(temp_dir) / "frame.png"
            image = Image.new("RGB", (400, 200), "white")
            ImageDraw.Draw(image).point((100, 100), fill="black")
            image.save(frame_path)
            original_bytes = frame_path.read_bytes()

            result = service.extract_text_from_frame(frame_path)

            self.assertEqual(result, raw_text)
            self.assertEqual(frame_path.read_bytes(), original_bytes)

    @unittest.skipUnless(
        ocr_service.is_available and Path(r"C:\Windows\Fonts\arial.ttf").is_file(),
        "Tesseract English data and Windows test fonts are required",
    )
    def test_ocr_on_frame_extracted_from_a_slide_video(self):
        with tempfile.TemporaryDirectory(prefix="extracted-slide-ocr-") as temp_dir:
            root = Path(temp_dir)
            slide = Image.new("RGB", (1920, 1080), "white")
            draw = ImageDraw.Draw(slide)
            regular_font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 42)
            code_font = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 38)
            visible_lines = [
                ("Python 3.12", regular_font),
                (
                    "Normal sentence: Exact text, punctuation, and numbers 123.45.",
                    regular_font,
                ),
                ("for i in range(10):", code_font),
                ("    print(i)", code_font),
                ("x = 10; y = 20", code_font),
                ("result = x + y", code_font),
                ("% Complete", code_font),
                ("!=   ==   >=   <=   +   -   *   /   %   &   |   _", code_font),
                ("{}   []   ()   <>", code_font),
                ("https://example.com/a_b?x=10&y=20", code_font),
                ("dev.user-test_1@example-domain.org", code_font),
                ("Total | 12.50 | 8%", regular_font),
            ]
            for line_index, (text, font) in enumerate(visible_lines):
                draw.text((70, 50 + line_index * 78), text, font=font, fill="#111111")

            slide_path = root / "slide.png"
            video_path = root / "slide.mp4"
            slide.save(slide_path)
            result = subprocess.run(
                [
                    get_ffmpeg_binary(),
                    "-y",
                    "-loop", "1",
                    "-framerate", "1",
                    "-i", str(slide_path),
                    "-t", "1",
                    "-c:v", "libx264",
                    "-pix_fmt", "yuv420p",
                    str(video_path),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            self.assertEqual(
                result.returncode,
                0,
                result.stderr.decode("utf-8", errors="replace")[-1000:],
            )

            frames = extract_frames(
                video_path,
                root / "frames",
                interval_seconds=1,
                max_width=settings.FRAME_MAX_WIDTH,
                duration_seconds=1,
            )
            self.assertEqual(len(frames), 1)
            self.assertEqual(frames[0]["timestamp"], 0)

            detected_text = ocr_service.extract_text_from_frame(frames[0]["file_path"])

            self.assertIsNotNone(detected_text)
            self.assertIn(
                "Normal sentence: Exact text, punctuation, and numbers 123.45.",
                detected_text,
            )
            self.assertIn("for i in range(", detected_text)
            self.assertIn("result = x", detected_text)
            self.assertIn("% Complete", detected_text)
            self.assertIn("example.com/a_b?x=10&y=20", detected_text)
            self.assertIn("dev.user-test_1@example-domain.org", detected_text)
            self.assertIn("Total | 12.50 | 8%", detected_text)


if __name__ == "__main__":
    unittest.main()
