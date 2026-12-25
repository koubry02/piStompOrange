package com.koubry.pistomporange

import java.io.BufferedInputStream
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.URL
import java.util.concurrent.atomic.AtomicLong
import kotlin.concurrent.thread

/**
 * For a pedal without internet (on its own hotspot): the phone fetches the full update's files from GitHub over
 * its own internet and hands them to the pedal, which asks for them in parts (HTTP range requests) as it builds
 * the new system. The pedal checks every part against the signed manifest, so the phone only carries bytes.
 * Serves only the update's own files, to the pedal only, while the app is open.
 */
class Relay(
    /** Opens a connection over the phone's internet network (the pedal's network has none). */
    private val open: (URL) -> HttpURLConnection,
    private val base: String = BASE,
) {
    private var server: ServerSocket? = null
    @Volatile var pedal: InetAddress? = null
    val sent = AtomicLong(0)
    val port get() = server?.localPort ?: 0

    fun start(): Int {
        server?.let { return it.localPort }
        val s = ServerSocket(0)
        server = s
        thread(isDaemon = true, name = "pso-relay") {
            while (!s.isClosed) {
                val c = runCatching { s.accept() }.getOrNull() ?: break
                thread(isDaemon = true) { runCatching { serve(c) }; runCatching { c.close() } }
            }
        }
        return s.localPort
    }

    fun stop() {
        runCatching { server?.close() }
        server = null
    }

    private fun serve(c: Socket) {
        c.soTimeout = 120_000
        // Only the pedal itself (when it's known) may use the relay.
        pedal?.let { if (c.inetAddress != it && !c.inetAddress.isLoopbackAddress) return }
        val input = BufferedInputStream(c.getInputStream())
        val out = c.getOutputStream()
        while (true) {
            val req = readLine(input) ?: return
            val headers = mutableMapOf<String, String>()
            while (true) {
                val h = readLine(input) ?: return
                if (h.isEmpty()) break
                val i = h.indexOf(':')
                if (i > 0) headers[h.substring(0, i).trim().lowercase()] = h.substring(i + 1).trim()
            }
            val parts = req.split(" ")
            val name = parts.getOrNull(1)?.removePrefix("/r/") ?: ""
            if (parts.getOrNull(0) != "GET" || !NAME.matches(name)) {
                respond(out, 404, "Not Found", emptyMap(), ByteArray(0)); return
            }
            val keep = proxy(name, headers["range"], out)
            if (!keep || headers["connection"]?.equals("close", true) == true) return
        }
    }

    /** True when the connection can carry the next request (the answer had its length). */
    private fun proxy(name: String, range: String?, out: OutputStream): Boolean {
        var url = "$base/$name"
        repeat(5) {
            val u = URL(url)
            val conn = open(u)
            conn.instanceFollowRedirects = false
            conn.connectTimeout = 15_000
            conn.readTimeout = 60_000
            conn.setRequestProperty("User-Agent", "piStompOrange")
            conn.setRequestProperty("Accept-Encoding", "identity")    // the bytes as they are: ranges count them
            range?.let { conn.setRequestProperty("Range", it) }
            try {
                val code = conn.responseCode
                if (code in 301..308 && conn.getHeaderField("Location") != null) {
                    url = URL(u, conn.getHeaderField("Location")).toString(); return@repeat
                }
                val length = conn.getHeaderField("Content-Length")
                val head = buildMap {
                    length?.let { put("Content-Length", it) }
                    conn.getHeaderField("Content-Range")?.let { put("Content-Range", it) }
                    put("Content-Type", "application/octet-stream")
                    if (length == null) put("Connection", "close")    // its end is where the connection ends
                }
                out.write("HTTP/1.1 $code ${if (code == 206) "Partial Content" else conn.responseMessage ?: ""}\r\n".toByteArray())
                head.forEach { (k, v) -> out.write("$k: $v\r\n".toByteArray()) }
                out.write("\r\n".toByteArray())
                val body = if (code >= 400) conn.errorStream else conn.inputStream
                body?.use { s ->
                    val buf = ByteArray(64 * 1024)
                    while (true) {
                        val n = s.read(buf)
                        if (n < 0) break
                        out.write(buf, 0, n)
                        sent.addAndGet(n.toLong())
                    }
                }
                out.flush()
                return length != null
            } finally { conn.disconnect() }
        }
        respond(out, 502, "Bad Gateway", emptyMap(), ByteArray(0))
        return false
    }

    private fun respond(out: OutputStream, code: Int, msg: String, head: Map<String, String>, body: ByteArray) {
        out.write("HTTP/1.1 $code $msg\r\nContent-Length: ${body.size}\r\nConnection: close\r\n".toByteArray())
        head.forEach { (k, v) -> out.write("$k: $v\r\n".toByteArray()) }
        out.write("\r\n".toByteArray())
        out.write(body)
        out.flush()
    }

    private fun readLine(s: BufferedInputStream): String? {
        val b = StringBuilder()
        while (true) {
            val c = s.read()
            if (c < 0) return if (b.isEmpty()) null else b.toString()
            if (c == '\n'.code) return b.toString().trimEnd('\r')
            if (b.length > 8192) return null
            b.append(c.toChar())
        }
    }

    companion object {
        const val BASE = "https://github.com/koubry02/pistomporange/releases/download/latest"
        /** The full update's files (the pack in parts: NAME.pack.000, ...), nothing else. */
        val NAME = Regex("""pso-system-[a-z]+\.(json|json\.sig|idx|pack|pack\.[0-9]{3})|pso-sysupdate""")
    }
}
