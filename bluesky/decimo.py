"""Pone el número premiado en la imagen del décimo (y deja claro que es un sorteo virtual)."""
import io, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

AQUI = os.path.dirname(os.path.abspath(__file__))
F_NUM = os.path.join(AQUI, "fuentes", "DejaVuSerif-Bold.ttf")
F_TXT = os.path.join(AQUI, "fuentes", "FjallaOne.ttf")
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


def _centro(d, xy, txt, fuente, color, **kw):
    x, y = xy
    l, t, r, b = d.textbbox((0, 0), txt, font=fuente)
    d.text((x - (l + r) / 2, y - (t + b) / 2), txt, font=fuente, fill=color, **kw)


def decimo(numero: str, premio: str, importe: str, fecha, serie: int, fraccion: int) -> bytes:
    im = Image.open(os.path.join(AQUI, "decimo_base.jpg")).convert("RGB")
    W, H = im.size
    d = ImageDraw.Draw(im)
    papel = (254, 254, 251)

    # 1) Los cinco bombos de la cabecera se sustituyen por las cinco cifras
    d.rectangle((505, 72, 1125, 200), fill=papel)
    f = ImageFont.truetype(F_NUM, 128)
    for i, c in enumerate(numero):
        _centro(d, (585 + i * 117, 136), c, f, (20, 20, 22))

    # 2) Fecha: la del sorteo virtual
    d.rectangle((540, 372, 1110, 428), fill=papel)
    _centro(d, (825, 400), f"Sorteo virtual · {fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}",
            ImageFont.truetype(F_TXT, 40), (60, 60, 62))

    # 3) Serie y fracción en sus óvalos; nº de sorteo arriba
    d.rectangle((1205, 30, 1375, 80), fill=(253, 249, 238))
    _centro(d, (1290, 55), "SIMUL.", ImageFont.truetype(F_TXT, 34), (60, 60, 62))
    _centro(d, (1290, 200), str(serie), ImageFont.truetype(F_NUM, 58), (30, 30, 30))
    _centro(d, (1290, 345), str(fraccion), ImageFont.truetype(F_NUM, 40), (30, 30, 30))

    # 4) Banda del premio cruzando el décimo (sello rojo)
    banda = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    b = ImageDraw.Draw(banda)
    b.rounded_rectangle((520, 455, 1120, 560), 18, fill=(190, 20, 30, 230), outline=(255, 255, 255, 255), width=4)
    _centro(b, (820, 488), premio.upper(), ImageFont.truetype(F_TXT, 46), (255, 255, 255, 255))
    _centro(b, (820, 535), importe, ImageFont.truetype(F_TXT, 34), (255, 230, 150, 255))
    im = Image.alpha_composite(im.convert("RGBA"), banda)

    # 5) Marca de agua: no es un décimo real
    m = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(m).text((0, 0), "SIMULACIÓN · NO VÁLIDO", font=ImageFont.truetype(F_TXT, 70), fill=(200, 0, 0, 70))
    m = m.crop(m.getbbox()).rotate(14, expand=True)
    im.alpha_composite(m, ((W - m.width) // 2 - 60, 230))

    out = io.BytesIO()
    im.convert("RGB").save(out, "JPEG", quality=86, optimize=True)
    return out.getvalue()


if __name__ == "__main__":
    import datetime
    open("/tmp/decimo_prueba.jpg", "wb").write(decimo("07254", "El Gordo", "400.000 € al décimo", datetime.date(2026, 12, 1), 87, 4))
