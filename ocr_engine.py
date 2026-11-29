"""PIL-only Tesseract adapter; no NumPy or pandas dependency."""
import os
import shlex
import subprocess
import tempfile
from pathlib import Path

tesseract_cmd = 'tesseract'

def image_to_string(image, lang='eng', config=''):
    with tempfile.TemporaryDirectory(prefix='dmz-ocr-') as folder:
        source = Path(folder) / 'input.png'
        image.save(source, format='PNG')
        args = [tesseract_cmd, str(source), 'stdout', '-l', lang, *shlex.split(config)]
        result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=20, check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return result.stdout.decode('utf-8', errors='replace')
