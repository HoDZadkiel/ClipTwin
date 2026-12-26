"""由和 icon.svg 相同的圖形產生 Windows 圖示。改了 icon.svg 才需要重跑：uv run python src/scripts/make_icon.py"""

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).parents[1] / "cliptwin" / "ui" / "cliptwin.ico"
S = 1024 // 32  # icon.svg 的座標是 32×32
big = Image.new("RGBA", (1024, 1024))
d = ImageDraw.Draw(big)
for x, color in ((3, "#8fb8e8"), (11, "#1d5fad")):
    d.rounded_rectangle((x * S, x * S, (x + 18) * S - 1, (x + 18) * S - 1), 4 * S, fill=color)
sizes = [256, 128, 64, 48, 32, 24, 16]
images = [big.resize((n, n), Image.Resampling.LANCZOS) for n in sizes]
images[0].save(OUT, format="ICO", sizes=[(n, n) for n in sizes], append_images=images[1:],
               bitmap_format="bmp")  # 小尺寸用 PNG 時，部分程式讀不到
print(OUT)
