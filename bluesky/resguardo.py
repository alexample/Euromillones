"""Resguardo de Euromillones simulado: la plantilla con la combinación del día, sin datos del boleto original
y con marca de agua «BOLETO FALSO · SIMULADO» (no es un resguardo válido)."""
import datetime as dt, io, os, random
from PIL import Image, ImageDraw, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(AQUI, "plantillas", "euromillones_base.jpg")
MONO = os.path.join(AQUI, "fuentes", "DejaVuSansMono-Bold.ttf")
TXT = os.path.join(AQUI, "fuentes", "FjallaOne.ttf")
MESES = "ENE FEB MAR ABR MAY JUN JUL AGO SEP OCT NOV DIC".split()
PAPEL = (252, 252, 252); TINTA = (22, 22, 22)


def _qr_falso(d, x0, y0, lado, rnd):
    """Un cuadrado con aspecto de QR pero sin datos (puro ruido)."""
    n = 29; c = lado / n
    d.rectangle((x0, y0, x0 + lado, y0 + lado), fill=PAPEL)
    for i in range(n):
        for j in range(n):
            if rnd.random() < 0.5: d.rectangle((x0 + i * c, y0 + j * c, x0 + (i + 1) * c, y0 + (j + 1) * c), fill=TINTA)
    for ox, oy in ((0, 0), (n - 7, 0), (0, n - 7)):           # los tres cuadros de las esquinas
        X, Y = x0 + ox * c, y0 + oy * c
        d.rectangle((X - c, Y - c, X + 8 * c, Y + 8 * c), fill=PAPEL)
        d.rectangle((X, Y, X + 7 * c, Y + 7 * c), fill=TINTA)
        d.rectangle((X + c, Y + c, X + 6 * c, Y + 6 * c), fill=PAPEL)
        d.rectangle((X + 2 * c, Y + 2 * c, X + 5 * c, Y + 5 * c), fill=TINTA)


DIAS = "lunes martes miércoles jueves viernes sábado domingo".split()


def proximo_sorteo(ahora: dt.datetime):
    """Euromillones se sortea martes y viernes; se puede apostar hasta las 19:30 del día del sorteo."""
    d = ahora.date()
    if not (d.weekday() in (1, 4) and ahora.time() < dt.time(19, 30)):
        d += dt.timedelta(days=1)
        while d.weekday() not in (1, 4): d += dt.timedelta(days=1)
    return d


def numero_sorteo(d: dt.date) -> int:
    """Nº del sorteo en el año (como en el resguardo: 057 = 19 JUL 22)."""
    ini = dt.date(d.year, 1, 1)
    return sum(1 for k in range((d - ini).days + 1) if (ini + dt.timedelta(days=k)).weekday() in (1, 4))


def resguardo(apuestas, fecha: dt.date, millon: str, rnd=None) -> bytes:
    """fecha: la del sorteo (martes o viernes)."""
    """apuestas: [([5 números], [2 estrellas]), ...] (1 a 4)."""
    rnd = rnd or random.Random()
    im = Image.open(BASE).convert("RGB")
    px = im.load(); W, H = im.size
    # 1) Fuera el recuadro rojo (y cualquier rosa fuerte en esa zona): se vuelve papel
    for y in range(550, 815):
        for x in range(150, 835):
            r, g, b = px[x, y]
            if r > 150 and r - g > 18 and r - b > 18: px[x, y] = PAPEL
    d = ImageDraw.Draw(im)
    for caja in ((150, 552, 834, 584), (150, 782, 834, 814), (150, 552, 184, 814), (800, 552, 834, 814)):   # el marco entero
        d.rectangle(caja, fill=PAPEL)
    d.rectangle((100, 767, 875, 769), fill=(45, 45, 45))                                              # la raya que cruzaba el marco
    f = ImageFont.truetype(MONO, 40)
    fecha_txt = f"{numero_sorteo(fecha):03d} {fecha.day:02d} {MESES[fecha.month - 1]} {fecha:%y}"

    # 2) Nº de apuestas
    d.rectangle((250, 272, 720, 318), fill=PAPEL)
    d.text((280, 275), f"{len(apuestas)}   APUESTA(S)", font=f, fill=TINTA)
    # 3) Combinaciones
    d.rectangle((98, 370, 880, 535), fill=PAPEL)
    for k, (nums, est) in enumerate(apuestas[:4]):
        y = 375 + k * 39.5
        d.text((104, y), f"{k + 1}.", font=f, fill=TINTA)
        for i, n in enumerate(sorted(nums)): d.text((210 + i * 86.5, y), f"{n:02d}", font=f, fill=TINTA)
        d.text((656, y), "+", font=f, fill=TINTA)
        for i, n in enumerate(sorted(est)): d.text((714 + i * 86, y), f"{n:02d}", font=f, fill=TINTA)
    # 4) El Millón: fecha y códigos nuevos
    d.rectangle((190, 672, 800, 758), fill=PAPEL)
    for txt, y in ((fecha_txt, 672), (millon if len(apuestas) == 1 else f"{millon} a {millon[:3]}{int(millon[3:]) + len(apuestas) - 1:05d}", 714)):
        l, t, r, b = d.textbbox((0, 0), txt, font=f); d.text((490 - (l + r) / 2, y), txt, font=f, fill=TINTA)
    # 5) Importe y fecha
    d.rectangle((165, 810, 820, 890), fill=PAPEL)
    imp = f"{2.5 * len(apuestas):.2f}".replace(".", ",")
    d.text((178, 812), f"{rnd.randint(10000, 99999)}-{rnd.randint(0, 9)}", font=f, fill=TINTA)
    d.text((800 - d.textlength(f"{imp} EUR", font=f), 812), f"{imp} EUR", font=f, fill=TINTA)
    l, t, r, b = d.textbbox((0, 0), fecha_txt, font=f); d.text((490 - (l + r) / 2, 850), fecha_txt, font=f, fill=TINTA)
    # 6) QR sin datos y códigos tapados
    _qr_falso(d, 96, 1160, 345, rnd)
    d.rectangle((95, 1545, 875, 1625), fill=PAPEL)
    fx = ImageFont.truetype(MONO, 30)
    for txt, y in (("SIMULADO-NO-VALIDO-SIMULADO-NO-VALIDO", 1552), ("SIN-VALOR-SIN-VALOR-SIN-VALOR", 1590)):
        l, t, r, b = d.textbbox((0, 0), txt, font=fx); d.text((485 - (l + r) / 2, y), txt, font=fx, fill=TINTA)

    # 7) Marca de agua
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fw = ImageFont.truetype(TXT, 92)
    sello = Image.new("RGBA", (1400, 140), (0, 0, 0, 0))
    ImageDraw.Draw(sello).text((0, 0), "BOLETO FALSO · SIMULADO", font=fw, fill=(210, 20, 30, 105))
    sello = sello.crop(sello.getbbox()).rotate(32, expand=True, resample=Image.BICUBIC)
    for cy in (120, 620, 1120):
        capa.alpha_composite(sello, ((W - sello.width) // 2, cy))
    banda = ImageDraw.Draw(capa)
    banda.rectangle((0, H - 70, W, H), fill=(210, 20, 30, 230))
    fb = ImageFont.truetype(TXT, 40)
    msg = "SIMULACIÓN · NO ES UN RESGUARDO VÁLIDO · RANDOM LOTTERY"
    l, t, r, b = banda.textbbox((0, 0), msg, font=fb); banda.text((W / 2 - (l + r) / 2, H - 35 - (t + b) / 2), msg, font=fb, fill="white")
    im = Image.alpha_composite(im.convert("RGBA"), capa).convert("RGB")
    out = io.BytesIO(); im.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue()


if __name__ == "__main__":
    r = random.Random(3)
    open("/tmp/resguardo.jpg", "wb").write(resguardo([(r.sample(range(1, 51), 5), r.sample(range(1, 13), 2))], dt.date(2026, 12, 1), "QXR48213"))
    open("/tmp/resguardo4.jpg", "wb").write(resguardo([(r.sample(range(1, 51), 5), r.sample(range(1, 13), 2)) for _ in range(4)], dt.date(2026, 12, 1), "QXR48213"))
