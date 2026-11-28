"""카드뉴스용 한글 폰트(Pretendard, 무료 상업용)를 내려받아 assets/fonts 에 넣어요."""
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://github.com/orioncactus/pretendard/releases/download/v1.3.9/Pretendard-1.3.9.zip"
OUT = Path(__file__).resolve().parent / "assets" / "fonts"
WEIGHTS = ["Regular", "Medium", "Bold", "ExtraBold", "Black"]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if all((OUT / f"Pretendard-{w}.otf").exists() for w in WEIGHTS):
        print("폰트가 이미 있어요.")
        return
    data = urllib.request.urlopen(URL, timeout=120).read()
    z = zipfile.ZipFile(io.BytesIO(data))
    for w in WEIGHTS:
        (OUT / f"Pretendard-{w}.otf").write_bytes(z.read(f"public/static/Pretendard-{w}.otf"))
    (OUT / "LICENSE.txt").write_bytes(z.read("LICENSE.txt"))
    print("폰트 준비 완료")


if __name__ == "__main__":
    main()
