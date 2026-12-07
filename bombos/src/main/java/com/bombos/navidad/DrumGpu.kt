package com.bombos.navidad

import android.opengl.EGL14
import android.opengl.EGLConfig
import android.opengl.EGLContext
import android.opengl.EGLDisplay
import android.opengl.EGLExt
import android.opengl.EGLSurface
import android.opengl.GLES30
import android.opengl.GLES31
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.sqrt
import kotlin.random.Random

/**
 * EL BOMBO GRANDE EN 3D CALCULADO EN LA GPU (OpenGL ES 3.1, «compute shaders»).
 *
 * Es el mismo método que [Drum3D] (dinámica basada en posiciones, Jacobi, mismos parámetros), pero
 * cada bola la calcula un hilo de la tarjeta gráfica: miles a la vez. La rejilla de vecinas se rehace
 * en cada subpaso con contadores atómicos (cada celda de 2 radios guarda hasta [CAP] bolas).
 *
 * Todo el OpenGL va en un hilo propio con un contexto sin pantalla (pbuffer de 1×1); los números de las
 * bolas se quedan en la CPU y en la GPU solo viajan posiciones y velocidades. Cuando una bola cae por la
 * compuerta, la GPU la apunta en una lista y la CPU la quita moviendo la última a su hueco, como en 2D.
 */
class DrumGpu(override val radius: Float, capacity: Int, override val ballR: Float = 0.0094f) : Bombo3D {
    override var n = 0
        private set
    private var cap = capacity
    private var id = IntArray(cap)
    // Espejo en la CPU de las posiciones (para dibujar, la bola más baja y guardar)
    private var mx = FloatArray(cap); private var my = FloatArray(cap); private var mz = FloatArray(cap)
    private var espejoAlDia = true

    override var angle = 0f
    override var omega = 0f
    override var targetOmega = 0f
    override var gateOpen = false
        set(v) { field = v; if (v) quieto = 0f }
    override val exited = ArrayDeque<Int>()
    override val es3D = true

    private val g = 9.81f
    private val restitution = 0.25f
    private val wallFriction = 0.35f
    var gateRadius = ballR * 1.9f
    private var quieto = 0f
    var vMax = 3.5f
    var limCorr = 0.25f
    var hz = 480f
    var iters = 2

    // Bolas añadidas que aún no se han subido a la GPU
    private var pendDesde = -1

    // ---- Hilo y contexto de OpenGL ----
    private val hilo = Executors.newSingleThreadExecutor { r -> Thread(r, "bombo-gpu").apply { isDaemon = true; priority = Thread.MAX_PRIORITY } }
    private fun <T> gl(f: () -> T): T = hilo.submit(Callable { f() }).get()

    private var dpy: EGLDisplay = EGL14.EGL_NO_DISPLAY
    private var ctx: EGLContext = EGL14.EGL_NO_CONTEXT
    private var sfc: EGLSurface = EGL14.EGL_NO_SURFACE

    // Rejilla fija que cubre toda la esfera
    private val cell = ballR * 2f
    private val origen = -(radius + cell * 2f)
    private val D = ceil((2f * (radius + cell * 2f)) / cell).toInt() + 1
    private val celdas = D * D * D

    private val bPos = IntArray(1); private val bPrev = IntArray(1); private val bVel = IntArray(1); private val bCorr = IntArray(1)
    private val bCount = IntArray(1); private val bCeldas = IntArray(1); private val bMisc = IntArray(1)
    private var pClear = 0; private var pPredict = 0; private var pCorr = 0; private var pApply = 0; private var pVel = 0

    init {
        gl {
            iniciarEgl()
            pClear = programa(K_CLEAR); pPredict = programa(K_PREDICT); pCorr = programa(K_CORR)
            pApply = programa(K_APPLY); pVel = programa(K_VEL)
            crearBuffers(cap)
            GLES31.glGenBuffers(1, bCount, 0); buffer(bCount[0], celdas * 4L)
            GLES31.glGenBuffers(1, bCeldas, 0); buffer(bCeldas[0], celdas.toLong() * CAP * 4)
            GLES31.glGenBuffers(1, bMisc, 0); buffer(bMisc[0], (2 + MAX_SALIDAS) * 4L)
            ceroMisc()
        }
    }

    private fun iniciarEgl() {
        dpy = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY)
        val v = IntArray(2); EGL14.eglInitialize(dpy, v, 0, v, 1)
        val cfg = arrayOfNulls<EGLConfig>(1); val num = IntArray(1)
        EGL14.eglChooseConfig(dpy, intArrayOf(EGL14.EGL_RENDERABLE_TYPE, EGLExt.EGL_OPENGL_ES3_BIT_KHR,
            EGL14.EGL_SURFACE_TYPE, EGL14.EGL_PBUFFER_BIT, EGL14.EGL_NONE), 0, cfg, 0, 1, num, 0)
        check(num[0] > 0) { "Sin configuración EGL para OpenGL ES 3" }
        ctx = EGL14.eglCreateContext(dpy, cfg[0], EGL14.EGL_NO_CONTEXT, intArrayOf(EGL14.EGL_CONTEXT_CLIENT_VERSION, 3, EGL14.EGL_NONE), 0)
        check(ctx != EGL14.EGL_NO_CONTEXT) { "No se pudo crear el contexto OpenGL ES 3" }
        sfc = EGL14.eglCreatePbufferSurface(dpy, cfg[0], intArrayOf(EGL14.EGL_WIDTH, 1, EGL14.EGL_HEIGHT, 1, EGL14.EGL_NONE), 0)
        check(EGL14.eglMakeCurrent(dpy, sfc, sfc, ctx)) { "eglMakeCurrent" }
    }

    private fun programa(cuerpo: String): Int {
        val sh = GLES31.glCreateShader(GLES31.GL_COMPUTE_SHADER)
        GLES31.glShaderSource(sh, COMUN + cuerpo)
        GLES31.glCompileShader(sh)
        val ok = IntArray(1); GLES31.glGetShaderiv(sh, GLES31.GL_COMPILE_STATUS, ok, 0)
        check(ok[0] != 0) { "Shader: " + GLES31.glGetShaderInfoLog(sh) }
        val p = GLES31.glCreateProgram(); GLES31.glAttachShader(p, sh); GLES31.glLinkProgram(p)
        GLES31.glGetProgramiv(p, GLES31.GL_LINK_STATUS, ok, 0)
        check(ok[0] != 0) { "Programa: " + GLES31.glGetProgramInfoLog(p) }
        return p
    }

    private fun buffer(b: Int, bytes: Long) {
        GLES31.glBindBuffer(GLES31.GL_SHADER_STORAGE_BUFFER, b)
        GLES31.glBufferData(GLES31.GL_SHADER_STORAGE_BUFFER, bytes.toInt(), null, GLES31.GL_DYNAMIC_COPY)
    }

    private fun crearBuffers(c: Int) {
        for (b in arrayOf(bPos, bPrev, bVel, bCorr)) { GLES31.glGenBuffers(1, b, 0); buffer(b[0], c * 16L) }
    }

    private fun ceroMisc() {
        val z = ByteBuffer.allocateDirect(8).order(ByteOrder.nativeOrder())
        GLES31.glBindBuffer(GLES31.GL_SHADER_STORAGE_BUFFER, bMisc[0])
        GLES31.glBufferSubData(GLES31.GL_SHADER_STORAGE_BUFFER, 0, 8, z)
    }

    // ------------------------------------------------------------------ capacidad y subidas
    private fun ensure(k: Int) {
        if (k <= cap) return
        val c = max(k, cap * 2)
        id = id.copyOf(c); mx = mx.copyOf(c); my = my.copyOf(c); mz = mz.copyOf(c)
        gl {
            leerPosiciones()
            val vel = leerBuffer(bVel[0], n)
            for (b in arrayOf(bPos, bPrev, bVel, bCorr)) GLES31.glDeleteBuffers(1, b, 0)
            crearBuffers(c)
            subirPosiciones(0, n)
            subirBuffer(bVel[0], 0, vel)
        }
        cap = c
    }

    private fun subirPosiciones(desde: Int, hasta: Int) {
        if (hasta <= desde) return
        val m = hasta - desde
        val fb = ByteBuffer.allocateDirect(m * 16).order(ByteOrder.nativeOrder()).asFloatBuffer()
        for (k in desde until hasta) { fb.put(mx[k]); fb.put(my[k]); fb.put(mz[k]); fb.put(0f) }
        fb.flip()
        GLES31.glBindBuffer(GLES31.GL_SHADER_STORAGE_BUFFER, bPos[0])
        GLES31.glBufferSubData(GLES31.GL_SHADER_STORAGE_BUFFER, desde * 16, m * 16, fb)
        GLES31.glBindBuffer(GLES31.GL_SHADER_STORAGE_BUFFER, bVel[0])
        GLES31.glBufferSubData(GLES31.GL_SHADER_STORAGE_BUFFER, desde * 16, m * 16,
            ByteBuffer.allocateDirect(m * 16).order(ByteOrder.nativeOrder()))
    }

    private fun subirBuffer(b: Int, desde: Int, datos: FloatArray) {
        if (datos.isEmpty()) return
        val fb = ByteBuffer.allocateDirect(datos.size * 4).order(ByteOrder.nativeOrder()).asFloatBuffer().put(datos)
        fb.flip()
        GLES31.glBindBuffer(GLES31.GL_SHADER_STORAGE_BUFFER, b)
        GLES31.glBufferSubData(GLES31.GL_SHADER_STORAGE_BUFFER, desde * 16, datos.size * 4, fb)
    }

    private fun leerBuffer(b: Int, m: Int): FloatArray {
        if (m == 0) return FloatArray(0)
        GLES31.glMemoryBarrier(GLES31.GL_ALL_BARRIER_BITS)
        GLES31.glBindBuffer(GLES31.GL_SHADER_STORAGE_BUFFER, b)
        val bb = GLES30.glMapBufferRange(GLES31.GL_SHADER_STORAGE_BUFFER, 0, m * 16, GLES30.GL_MAP_READ_BIT) as ByteBuffer
        val out = FloatArray(m * 4)
        bb.order(ByteOrder.nativeOrder()).asFloatBuffer().get(out)
        GLES30.glUnmapBuffer(GLES31.GL_SHADER_STORAGE_BUFFER)
        return out
    }

    /** Trae las posiciones de la GPU al espejo de la CPU. */
    private fun leerPosiciones() {
        subirPendientes()
        val p = leerBuffer(bPos[0], n)
        for (k in 0 until n) { mx[k] = p[4 * k]; my[k] = p[4 * k + 1]; mz[k] = p[4 * k + 2] }
        espejoAlDia = true
    }

    private fun subirPendientes() {
        if (pendDesde in 0 until n) subirPosiciones(pendDesde, n)
        pendDesde = -1
    }

    private fun alDia() { if (!espejoAlDia || pendDesde >= 0) gl { leerPosiciones() } }

    // ------------------------------------------------------------------ interfaz Bombo
    override fun clear() { n = 0; pendDesde = -1; exited.clear(); quieto = 0f; espejoAlDia = true }

    override fun add(bx: Float, by: Float, ident: Int, ux: Float, uy: Float) = add3(bx, by, 0f, ident)

    fun add3(bx: Float, by: Float, bz: Float, ident: Int) {
        if (!espejoAlDia) gl { leerPosiciones() }
        ensure(n + 1)
        mx[n] = bx; my[n] = by; mz[n] = bz; id[n] = ident
        if (pendDesde < 0) pendDesde = n
        n++
        quieto = 0f
    }

    override fun removeAt(i: Int): Int {
        val ident = id[i]
        val l = n - 1
        gl {
            subirPendientes()
            if (i != l) for (b in arrayOf(bPos[0], bVel[0])) {
                GLES31.glBindBuffer(GLES31.GL_COPY_READ_BUFFER, b); GLES31.glBindBuffer(GLES31.GL_COPY_WRITE_BUFFER, b)
                GLES31.glCopyBufferSubData(GLES31.GL_COPY_READ_BUFFER, GLES31.GL_COPY_WRITE_BUFFER, l * 16, i * 16, 16)
            }
        }
        mx[i] = mx[l]; my[i] = my[l]; mz[i] = mz[l]; id[i] = id[l]
        n = l
        quieto = 0f
        return ident
    }

    override fun idAt(i: Int) = id[i]
    override fun setId(i: Int, v: Int) { id[i] = v }
    override fun isFree(bx: Float, by: Float) = true

    override fun fillSettled(ids: IntArray, rnd: Random) {
        clear()
        ensure(ids.size)
        colocarFCC(radius, ballR, ids, rnd) { bx, by, bz, b -> mx[n] = bx; my[n] = by; mz[n] = bz; id[n] = b; n++ }
        gl { subirPosiciones(0, n) }
        espejoAlDia = true; quieto = 0f
    }

    override fun lowest(): Int {
        alDia()
        var best = -1; var by = Float.MAX_VALUE
        for (k in 0 until n) {
            val score = my[k] + (mx[k] * mx[k] + mz[k] * mz[k]) * 4f
            if (score < by) { by = score; best = k }
        }
        return best
    }

    override fun activo(): Boolean = gateOpen || targetOmega != 0f || omega != 0f || quieto < 3f

    override fun stepFor(dt: Float, budgetNs: Long): Float {
        if (dt <= 0f) return 0f
        return gl {
            subirPendientes()
            val h = 1f / hz
            val t0 = System.nanoTime()
            var sim = 0f; var pasos = 0
            while (sim + h * 0.5f < dt) {
                val acc = 0.8f
                omega += (targetOmega - omega).coerceIn(-acc * h, acc * h)
                angle = (angle + omega * h) % (2f * Math.PI.toFloat())
                if (n > 0 && activo()) { subpaso(h); pasos++; espejoAlDia = false }
                sim += h
                if (gateOpen && n > 0) recogerSalidas()
                // La GPU trabaja en diferido: cada pocos subpasos se espera a que acabe para medir bien el tiempo
                if (pasos % 4 == 0) { GLES31.glFinish(); if (System.nanoTime() - t0 > budgetNs) break }
            }
            if (pasos > 0) actualizarQuieto(pasos, sim)
            sim
        }
    }

    private val NOMBRES = arrayOf("uN", "uCells", "uD", "uCell", "uOrigin", "uH", "uG", "uDamp", "uR", "uBallR",
        "uOmega", "uGate", "uGateR", "uLim", "uVMax", "uRest", "uFric", "uMover")
    private val locs = HashMap<Int, IntArray>()

    private fun usar(p: Int, h: Float, mover: Boolean = false) {
        GLES31.glUseProgram(p)
        val l = locs.getOrPut(p) { IntArray(NOMBRES.size) { GLES31.glGetUniformLocation(p, NOMBRES[it]) } }
        fun u(nombre: String) = l[NOMBRES.indexOf(nombre)]
        GLES31.glUniform1i(u("uN"), n); GLES31.glUniform1i(u("uCells"), celdas); GLES31.glUniform1i(u("uD"), D)
        GLES31.glUniform1f(u("uCell"), cell); GLES31.glUniform1f(u("uOrigin"), origen)
        GLES31.glUniform1f(u("uH"), h); GLES31.glUniform1f(u("uG"), g)
        GLES31.glUniform1f(u("uDamp"), if (omega == 0f && targetOmega == 0f) 0.985f else 0.9995f)
        GLES31.glUniform1f(u("uR"), radius); GLES31.glUniform1f(u("uBallR"), ballR)
        GLES31.glUniform1f(u("uOmega"), omega); GLES31.glUniform1i(u("uGate"), if (gateOpen) 1 else 0)
        GLES31.glUniform1f(u("uGateR"), gateRadius); GLES31.glUniform1f(u("uLim"), limCorr); GLES31.glUniform1f(u("uVMax"), vMax)
        GLES31.glUniform1f(u("uRest"), restitution); GLES31.glUniform1f(u("uFric"), wallFriction)
        GLES31.glUniform1i(u("uMover"), if (mover) 1 else 0)
        for ((k, b) in listOf(bPos, bPrev, bVel, bCorr, bCount, bCeldas, bMisc).withIndex())
            GLES31.glBindBufferBase(GLES31.GL_SHADER_STORAGE_BUFFER, k, b[0])
    }

    private fun lanzar(hilos: Int) {
        GLES31.glDispatchCompute((hilos + 255) / 256, 1, 1)
        GLES31.glMemoryBarrier(GLES31.GL_SHADER_STORAGE_BARRIER_BIT)
    }

    private fun subpaso(h: Float) {
        usar(pClear, h); lanzar(celdas)                    // 1) rejilla vacía
        usar(pPredict, h); lanzar(n)                       // 2) gravedad, predicción y a su celda
        repeat(iters) {                                    // 3) contactos (Jacobi)
            usar(pCorr, h); lanzar(n)
            usar(pApply, h); lanzar(n)
        }
        usar(pVel, h); lanzar(n)                           // 4) velocidades, jaula y compuerta
    }

    private fun leerMisc(cuantos: Int): IntArray {
        GLES31.glMemoryBarrier(GLES31.GL_ALL_BARRIER_BITS)
        GLES31.glBindBuffer(GLES31.GL_SHADER_STORAGE_BUFFER, bMisc[0])
        val bb = GLES30.glMapBufferRange(GLES31.GL_SHADER_STORAGE_BUFFER, 0, cuantos * 4, GLES30.GL_MAP_READ_BIT) as ByteBuffer
        val out = IntArray(cuantos); bb.order(ByteOrder.nativeOrder()).asIntBuffer().get(out)
        GLES30.glUnmapBuffer(GLES31.GL_SHADER_STORAGE_BUFFER)
        return out
    }

    /** Bolas que han caído por la compuerta en el último subpaso: salen de la más baja a la más alta. */
    private fun recogerSalidas() {
        val m = leerMisc(2)
        val k = m[0].coerceAtMost(MAX_SALIDAS)
        if (k <= 0) return
        val idx = leerMisc(2 + k).copyOfRange(2, 2 + k).filter { it in 0 until n }.distinct()
        // limpiar el contador de salidas (se conserva la suma de velocidades)
        val z = ByteBuffer.allocateDirect(4).order(ByteOrder.nativeOrder())
        GLES31.glBindBuffer(GLES31.GL_SHADER_STORAGE_BUFFER, bMisc[0]); GLES31.glBufferSubData(GLES31.GL_SHADER_STORAGE_BUFFER, 0, 4, z)
        val p = leerBuffer(bPos[0], n)
        idx.sortedBy { p[4 * it + 1] }.forEach { exited.addLast(id[it]) }
        for (i in idx.sortedDescending()) {
            val l = n - 1
            if (i != l) for (b in arrayOf(bPos[0], bVel[0], bPrev[0])) {
                GLES31.glBindBuffer(GLES31.GL_COPY_READ_BUFFER, b); GLES31.glBindBuffer(GLES31.GL_COPY_WRITE_BUFFER, b)
                GLES31.glCopyBufferSubData(GLES31.GL_COPY_READ_BUFFER, GLES31.GL_COPY_WRITE_BUFFER, l * 16, i * 16, 16)
            }
            id[i] = id[l]; n = l
        }
        espejoAlDia = false
        gateOpen = false                                   // la compuerta deja pasar una (o dos si caen juntas)
    }

    private fun actualizarQuieto(pasos: Int, sim: Float) {
        val m = leerMisc(2)
        val z = ByteBuffer.allocateDirect(4).order(ByteOrder.nativeOrder())
        GLES31.glBindBuffer(GLES31.GL_SHADER_STORAGE_BUFFER, bMisc[0]); GLES31.glBufferSubData(GLES31.GL_SHADER_STORAGE_BUFFER, 4, 4, z)
        // cada grupo suma v²×256 y lo divide entre 64 antes de acumular: v² medio = suma / 4 / n / pasos
        val media = if (n > 0) sqrt((m[1].toLong() and 0xFFFFFFFFL).toFloat() / 4f / n / pasos) else 0f
        quieto = if (omega == 0f && targetOmega == 0f && !gateOpen) quieto + sim * (if (media < 0.03f) 2f else 1f) else 0f
    }

    override fun snapshot(out: FloatArray?): FloatArray {
        val a = if (out != null && out.size >= n * 3) out else FloatArray(max(16, n * 3 + 96))
        alDia()
        for (k in 0 until n) { a[3 * k] = mx[k]; a[3 * k + 1] = my[k]; a[3 * k + 2] = mz[k] }
        return a
    }

    override fun close() {
        runCatching {
            gl {
                EGL14.eglMakeCurrent(dpy, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT)
                EGL14.eglDestroySurface(dpy, sfc); EGL14.eglDestroyContext(dpy, ctx); EGL14.eglTerminate(dpy)
            }
        }
        hilo.shutdown()
    }

    override fun escribir(o: java.io.DataOutputStream) {
        alDia()
        o.writeInt(n)
        for (k in 0 until n) { o.writeFloat(mx[k]); o.writeFloat(my[k]); o.writeFloat(mz[k]); o.writeInt(id[k]) }
    }

    override fun leer(i: java.io.DataInputStream, valida: (Int) -> Boolean) {
        clear()
        val m = i.readInt()
        ensure(m)
        repeat(m) {
            val bx = i.readFloat(); val by = i.readFloat(); val bz = i.readFloat(); val b = i.readInt()
            if (valida(b)) { mx[n] = bx; my[n] = by; mz[n] = bz; id[n] = b; n++ }
        }
        gl { subirPosiciones(0, n) }
    }

    companion object {
        const val CAP = 6
        const val MAX_SALIDAS = 62

        @Volatile private var _disponible: Boolean? = null
        var motivo: String = ""; private set

        /** ¿Tiene este móvil OpenGL ES 3.1 con lo necesario para la física en la GPU? (se prueba una vez) */
        fun disponible(): Boolean = _disponible ?: synchronized(this) {
            _disponible ?: runCatching {
                val d = DrumGpu(0.1f, 64)
                val r = d.gl { GLES31.glGetString(GLES31.GL_RENDERER) ?: "GPU" }
                d.close(); motivo = r; true
            }.getOrElse { motivo = it.message ?: "sin OpenGL ES 3.1"; false }.also { _disponible = it }
        }

        private const val COMUN = """#version 310 es
precision highp float;
precision highp int;
layout(local_size_x = 256) in;
layout(std430, binding = 0) buffer Pos { vec4 pos[]; };
layout(std430, binding = 1) buffer Prev { vec4 prev[]; };
layout(std430, binding = 2) buffer Vel { vec4 vel[]; };
layout(std430, binding = 3) buffer Corr { vec4 corr[]; };
layout(std430, binding = 4) buffer CellCount { uint cellCount[]; };
layout(std430, binding = 5) buffer CellBalls { int cellBalls[]; };
layout(std430, binding = 6) buffer Misc { uint misc[]; };
uniform int uN; uniform int uCells; uniform int uD; uniform float uCell; uniform float uOrigin;
uniform float uH; uniform float uG; uniform float uDamp; uniform float uR; uniform float uBallR;
uniform float uOmega; uniform int uGate; uniform float uGateR; uniform float uLim; uniform float uVMax;
uniform float uRest; uniform float uFric; uniform int uMover;
const int CAP = 6;
ivec3 celda(vec3 p) { return clamp(ivec3(floor((p - vec3(uOrigin)) / uCell)), ivec3(0), ivec3(uD - 1)); }
int indice(ivec3 c) { return (c.y * uD + c.z) * uD + c.x; }
bool enCompuerta(vec3 p) { return uGate == 1 && p.y < 0.0 && p.x * p.x + p.z * p.z < uGateR * uGateR; }
"""

        private const val K_CLEAR = """
void main() { int i = int(gl_GlobalInvocationID.x); if (i < uCells) cellCount[i] = 0u; }
"""

        private const val K_PREDICT = """
void main() {
    int i = int(gl_GlobalInvocationID.x); if (i >= uN) return;
    vec3 p = pos[i].xyz; vec3 v = vel[i].xyz;
    prev[i] = vec4(p, 0.0);
    v.y -= uG * uH; v *= uDamp; p += v * uH;
    pos[i] = vec4(p, 0.0); vel[i] = vec4(v, 0.0);
    int c = indice(celda(p));
    uint k = atomicAdd(cellCount[c], 1u);
    if (k < uint(CAP)) cellBalls[c * CAP + int(k)] = i;
}
"""

        private const val K_CORR = """
void main() {
    int i = int(gl_GlobalInvocationID.x); if (i >= uN) return;
    vec3 p = pos[i].xyz;
    float rr = 2.0 * uBallR; float rr2 = rr * rr;
    vec3 s = vec3(0.0); int cnt = 0;
    ivec3 c = celda(p);
    for (int oy = -1; oy <= 1; oy++) for (int oz = -1; oz <= 1; oz++) for (int ox = -1; ox <= 1; ox++) {
        ivec3 q = c + ivec3(ox, oy, oz);
        if (any(lessThan(q, ivec3(0))) || any(greaterThanEqual(q, ivec3(uD)))) continue;
        int cc = indice(q); int m = min(int(cellCount[cc]), CAP);
        for (int k = 0; k < m; k++) {
            int j = cellBalls[cc * CAP + k]; if (j == i) continue;
            vec3 e = p - pos[j].xyz; float d2 = dot(e, e);
            if (d2 < rr2 && d2 > 1e-14) { float d = sqrt(d2); s += e * ((rr - d) * 0.5 / d); cnt++; }
        }
    }
    float f = cnt <= 1 ? 1.0 : inversesqrt(float(cnt));
    vec3 m3 = s * f; float m2 = dot(m3, m3); float lim = uBallR * uLim;
    if (m2 > lim * lim) m3 *= lim * inversesqrt(m2);
    corr[i] = vec4(m3, 0.0);
}
"""

        private const val K_APPLY = """
void main() {
    int i = int(gl_GlobalInvocationID.x); if (i >= uN) return;
    vec3 m = corr[i].xyz; vec3 p = pos[i].xyz + m;
    float wallR = uR - uBallR; float d2 = dot(p, p);
    if (d2 > wallR * wallR && !enCompuerta(p)) { vec3 o = p; p *= wallR * inversesqrt(d2); m += p - o; }
    pos[i] = vec4(p, 0.0);
    if (uMover == 1) prev[i] += vec4(m, 0.0);
}
"""

        private const val K_VEL = """
shared uint suma;
void main() {
    int i = int(gl_GlobalInvocationID.x);
    if (gl_LocalInvocationIndex == 0u) suma = 0u;
    barrier();
    if (i < uN) {
        vec3 p = pos[i].xyz; vec3 v = (p - prev[i].xyz) / uH;
        float wallR = uR - uBallR; float d2 = dot(p, p); float lim = wallR - uBallR * 0.1;
        if (d2 > lim * lim) {
            float d = sqrt(d2);
            if (enCompuerta(p)) {
                if (p.y < -(uR + uBallR)) { uint k = atomicAdd(misc[0], 1u); if (k < 62u) misc[2u + k] = uint(i); }
            } else {
                vec3 u = p / d; float vn = dot(v, u);
                if (vn > 0.0) v -= u * (vn * (1.0 + uRest));
                vec3 w = vec3(-uOmega * p.y, uOmega * p.x, 0.0);
                vec3 r = v - w; r -= u * dot(r, u); v -= r * uFric;
            }
        }
        float v2 = dot(v, v);
        if (v2 > uVMax * uVMax) { v *= uVMax * inversesqrt(v2); v2 = uVMax * uVMax; }
        vel[i] = vec4(v, 0.0);
        atomicAdd(suma, uint(min(v2, 16.0) * 256.0));
    }
    barrier();
    if (gl_LocalInvocationIndex == 0u) atomicAdd(misc[1], suma / 64u);
}
"""
    }
}
