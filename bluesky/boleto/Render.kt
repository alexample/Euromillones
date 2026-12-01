import com.quinielas.app.*
import java.awt.*
import java.awt.geom.*
import java.awt.image.BufferedImage
import java.io.File
import javax.imageio.ImageIO
import kotlin.random.Random

class AwtLienzo(val g: Graphics2D, val fonts: Map<Lienzo.Fuente, Font>) : Lienzo {
    private fun col(c: Int) = Color(c, true)
    override fun papel(l: Float, t: Float, r: Float, b: Float, semilla: Int) {
        val w = (r - l).toInt(); val h = (b - t).toInt()
        val img = BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB)
        val rnd = Random(semilla)
        for (y in 0 until h) for (x in 0 until w) {
            val n = (rnd.nextFloat() - 0.5f) * 18f
            val v = (x.toFloat() / w - 0.5f).let { it * it } + (y.toFloat() / h - 0.5f).let { it * it }
            val dark = v * 30f
            img.setRGB(x, y, Color((239 + n - dark).toInt().coerceIn(0, 255), (227 + n - dark).toInt().coerceIn(0, 255), (182 + n * 0.8f - dark * 1.3f).toInt().coerceIn(0, 255)).rgb)
        }
        val gg = img.createGraphics(); gg.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
        repeat(260) { gg.color = Color(150, 120, 70, 18 + rnd.nextInt(20)); val x = rnd.nextInt(w); val y = rnd.nextInt(h)
            gg.draw(QuadCurve2D.Float(x.toFloat(), y.toFloat(), x + rnd.nextFloat() * 10, y + rnd.nextFloat() * 6, x + rnd.nextFloat() * 18, y + rnd.nextFloat() * 4)) }
        g.drawImage(img, l.toInt(), t.toInt(), null)
    }
    private fun stroke(w: Float) { g.stroke = BasicStroke(w, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND) }
    override fun linea(x1: Float, y1: Float, x2: Float, y2: Float, color: Int, ancho: Float) { g.color = col(color); stroke(ancho); g.draw(Line2D.Float(x1, y1, x2, y2)) }
    override fun curva(x0: Float, y0: Float, cx: Float, cy: Float, x1: Float, y1: Float, color: Int, ancho: Float) { g.color = col(color); stroke(ancho); g.draw(QuadCurve2D.Float(x0, y0, cx, cy, x1, y1)) }
    override fun rect(l: Float, t: Float, r: Float, b: Float, color: Int, relleno: Boolean, ancho: Float) { g.color = col(color); stroke(ancho); val s = Rectangle2D.Float(l, t, r - l, b - t); if (relleno) g.fill(s) else g.draw(s) }
    override fun circulo(cx: Float, cy: Float, r: Float, color: Int) { g.color = col(color); g.fill(Ellipse2D.Float(cx - r, cy - r, 2 * r, 2 * r)) }
    override fun mancha(cx: Float, cy: Float, r: Float, color: Int) { g.paint = RadialGradientPaint(cx, cy, r, floatArrayOf(0f, 1f), arrayOf(col(color), Color(0, 0, 0, 0))); g.fill(Ellipse2D.Float(cx - r, cy - r, 2 * r, 2 * r)) }
    override fun texto(s: String, x: Float, y: Float, f: Lienzo.Fuente, tam: Float, color: Int, alinear: Int, espaciado: Float, giro: Float) {
        val font = fonts[f]!!.deriveFont(tam).let { if (espaciado != 0f) it.deriveFont(mapOf(java.awt.font.TextAttribute.TRACKING to espaciado / tam)) else it }
        g.font = font; g.color = col(color)
        val w = g.fontMetrics.stringWidth(s).toFloat()
        val dx = when (alinear) { 1 -> -w / 2; 2 -> -w; else -> 0f }
        val old = g.transform; g.rotate(Math.toRadians(giro.toDouble()), x.toDouble(), y.toDouble())
        g.drawString(s, x + dx, y); g.transform = old
    }
    override fun medir(s: String, f: Lienzo.Fuente, tam: Float): Float { g.font = fonts[f]!!.deriveFont(tam); return g.fontMetrics.stringWidth(s).toFloat() }
}

/**
 * Dibuja el boleto de quiniela de 1984 (la misma plantilla que la app) a partir de un fichero de texto:
 *   jornada|fecha|numero
 *   local|visitante        (14 líneas)
 *   local|visitante        (pleno al 15)
 *   columna                (1 a 8 líneas de 14 signos)
 * Uso: java -cp ... RenderKt entrada.txt salida.png carpeta_fuentes
 */
fun main(args: Array<String>) {
    val l = File(args[0]).readLines().filter { it.isNotBlank() }
    val (jor, fecha, num) = l[0].split("|")
    val partidos = l.subList(1, 15).map { it.split("|").let { p -> p[0] to p[1] } }
    val pleno = l[15].split("|").let { it[0] to it[1] }
    val cols = l.drop(16)
    val D = args[2].trimEnd('/') + "/"
    fun ttf(n: String) = Font.createFont(Font.TRUETYPE_FONT, File(D + n))
    val fonts = mapOf(Lienzo.Fuente.MAQUINA to ttf("maquina.ttf"), Lienzo.Fuente.IMPRENTA to ttf("imprenta.ttf"), Lienzo.Fuente.ESTRECHA to ttf("estrecha.ttf"),
        Lienzo.Fuente.ESTRECHA_NEGRITA to ttf("estrecha_negrita.ttf"), Lienzo.Fuente.LAPIZ to ttf("lapiz.ttf"))
    val S = 1.6
    val img = BufferedImage((Boleto80.ANCHO * S).toInt(), (Boleto80.ALTO * S).toInt(), BufferedImage.TYPE_INT_RGB)
    val g = img.createGraphics()
    g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON); g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON)
    g.color = Color(60, 50, 40); g.fillRect(0, 0, img.width, img.height)
    g.scale(S, S)
    Boleto80.dibujar(AwtLienzo(g, fonts), DatosBoleto(num.toIntOrNull() ?: 1, 1, partidos, pleno, cols, jor.toIntOrNull(), fecha, null))
    ImageIO.write(img, "png", File(args[1]))
    println("ok ${img.width}x${img.height}")
}
