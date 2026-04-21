"""Download the small English Vosk model into ./vosk_models/en-us-small/.

Run once. ~50 MB.
"""
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
DEST = Path(__file__).parent / "vosk_models" / "en-us-small"


def main() -> None:
    if DEST.exists() and any(DEST.iterdir()):
        print(f"already present: {DEST}")
        return
    DEST.mkdir(parents=True, exist_ok=True)
    print(f"downloading {URL} ...")
    with urllib.request.urlopen(URL) as resp:
        data = resp.read()
    print(f"  got {len(data) / 1e6:.1f} MB. unpacking...")
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        # zip has a top-level dir 'vosk-model-small-en-us-0.15/' - flatten it
        for member in zf.namelist():
            parts = Path(member).parts
            if len(parts) <= 1:
                continue
            target = DEST.joinpath(*parts[1:])
            if member.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member) as src, open(target, "wb") as dst:
                    dst.write(src.read())
    print(f"done -> {DEST}")


if __name__ == "__main__":
    main()
