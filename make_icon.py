"""Draws icon.ico / icon.png (run again after editing colors)."""
import math
from PIL import Image, ImageDraw, ImageFilter

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((40, 40, S - 40, S - 40), radius=220, fill=(10, 14, 26, 255))

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

# gradient gauge arc (cyan -> magenta), 270 degrees
glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
g = ImageDraw.Draw(glow)
box = (180, 190, S - 180, S - 170)
steps = 120
for i in range(steps):
    t = i / steps
    a0 = 135 + 270 * t
    col = lerp((0, 229, 255), (255, 61, 242), t)
    g.arc(box, a0, a0 + 270 / steps + 0.8, fill=col + (255,), width=95)
img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(28)))
img.alpha_composite(glow)

# needle + hub
cx, cy = S / 2, (box[1] + box[3]) / 2
ang = math.radians(135 + 270 * 0.68)
r = 250
d.line((cx, cy, cx + r * math.cos(ang), cy + r * math.sin(ang)), fill=(235, 245, 255, 255), width=46)
d.ellipse((cx - 62, cy - 62, cx + 62, cy + 62), fill=(235, 245, 255, 255))
d.ellipse((cx - 26, cy - 26, cx + 26, cy + 26), fill=(10, 14, 26, 255))

img.save("icon.png")
img.save("icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon written")
