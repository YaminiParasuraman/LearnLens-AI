import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import ocr_service as ocr_mod


def test_resolve_tessdata_dir_uses_tessdata_prefix_when_valid(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        (td / "eng.traineddata").write_bytes(b"fake")
        monkeypatch.setenv("TESSDATA_PREFIX", str(td))
        assert ocr_mod._resolve_tessdata_dir() == td


def test_resolve_tessdata_dir_falls_back_to_system_candidate(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        sys_td = Path(tmp) / "tessdata"
        sys_td.mkdir()
        (sys_td / "eng.traineddata").write_bytes(b"fake")
        monkeypatch.delenv("TESSDATA_PREFIX", raising=False)
        monkeypatch.setattr(ocr_mod, "TESSDATA_DEFAULT", Path(tmp) / "missing")
        monkeypatch.setattr(ocr_mod, "SYSTEM_TESSDATA_CANDIDATES", (sys_td,))
        assert ocr_mod._resolve_tessdata_dir() == sys_td
