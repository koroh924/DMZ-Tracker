import os, sys, traceback
from pathlib import Path
from datetime import datetime

def run():
    folder = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "DMZAutoTracker"
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / "startup.log"
    def write(message):
        with log.open("a", encoding="utf-8") as f:
            f.write(str(datetime.now()) + " " + message + "\n")
    try:
        write("1.0.2 startup")
        import dmz_tracker
        write("Imports OK")
        if "--smoke-test" in sys.argv:
            from PIL import Image, ImageDraw
            sample = Image.new("RGB", (400, 100), "white")
            ImageDraw.Draw(sample).text((20, 20), "12345", fill="black")
            dmz_tracker.ocr_engine.image_to_string(sample, lang="eng", config="--psm 7")
            dmz_tracker.ocr_engine.image_to_string(sample, lang="kor", config="--psm 7")
            write("OCR smoke OK")
        dmz_tracker.main(smoke="--smoke-test" in sys.argv)
        write("Normal exit")
        return 0
    except BaseException:
        write(traceback.format_exc())
        if sys.platform == "win32" and "--smoke-test" not in sys.argv:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "Call of Duty 4 DMZ Tracker startup failed. Log: " + str(log), "DMZ Tracker", 16)
        return 1

if __name__ == "__main__":
    sys.exit(run())
