"""Cupón de la ONCE simulado (Cupón Diario o Cuponazo) con el número del día y marca «CUPÓN FALSO · SIMULADO»."""
import io, os
from PIL import Image, ImageDraw, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
TXT = os.path.join(AQUI, "fuentes", "FjallaOne.ttf")
# plantilla: (fichero, centros x de las 5 cifras, (y arriba, y abajo) de las cifras, zona a borrar)
PLANTILLAS = {
    "diario": ("cupon_diario.jpg", [520, 597, 673, 750, 827], (40, 121), (498, 32, 862, 130), (535, 498)),
    "cuponazo": ("cuponazo.jpg", [1478, 1660, 1844, 2024, 2207], (76, 298), (1425, 58, 2295, 315), (980, 1215)),
}


def cupon(tipo: str, numero: str, serie: int, fecha_txt: str) -> bytes:
    fich, xs, (y0, y1), borra, pos_serie = PLANTILLAS[tipo]
    im = Image.open(os.path.join(AQUI, "plantillas", fich)).convert("RGB")
    W, H = im.size; k = W / 973
    d = ImageDraw.Draw(im)
    d.rectangle(borra, fill=(255, 255, 255))
    alto = y1 - y0
    f = ImageFont.truetype(TXT, int(alto / 0.70))
    for x, c in zip(xs, numero):
        l, t, r, b = d.textbbox((0, 0), c, font=f)
        d.text((x - (l + r) / 2, y0 - t + (alto - (b - t)) / 2), c, font=f, fill=(28, 28, 30))
    fs = ImageFont.truetype(TXT, int(26 * k))
    d.text(pos_serie, f"SERIE {serie:03d} · {fecha_txt}", font=fs, fill=(60, 60, 60))
    # marca de agua y banda
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sello = Image.new("RGBA", (int(1100 * k), int(130 * k)), (0, 0, 0, 0))
    ImageDraw.Draw(sello).text((0, 0), "CUPÓN FALSO · SIMULADO", font=ImageFont.truetype(TXT, int(78 * k)), fill=(210, 20, 30, 120))
    sello = sello.crop(sello.getbbox()).rotate(14, expand=True, resample=Image.BICUBIC)
    capa.alpha_composite(sello, ((W - sello.width) // 2, int(H * 0.36)))
    b = ImageDraw.Draw(capa)
    hb = int(44 * k)
    b.rectangle((0, H - hb, W, H), fill=(210, 20, 30, 235))
    msg = "SIMULACIÓN · NO ES UN CUPÓN VÁLIDO · RANDOM LOTTERY"
    fb = ImageFont.truetype(TXT, int(26 * k))
    l, t, r, bb = b.textbbox((0, 0), msg, font=fb); b.text((W / 2 - (l + r) / 2, H - hb / 2 - (t + bb) / 2), msg, font=fb, fill="white")
    im = Image.alpha_composite(im.convert("RGBA"), capa).convert("RGB")
    if W > 1600: im = im.resize((1600, int(H * 1600 / W)), Image.LANCZOS)
    out = io.BytesIO(); im.save(out, "JPEG", quality=86, optimize=True)
    return out.getvalue()


if __name__ == "__main__":
    open("/tmp/cupon_diario.jpg", "wb").write(cupon("diario", "07254", 37, "MARTES 01/12/2026"))
    open("/tmp/cuponazo.jpg", "wb").write(cupon("cuponazo", "93810", 112, "VIERNES 04/12/2026"))
