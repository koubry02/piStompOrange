package com.koubry.pistomporange

import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test
import java.io.BufferedInputStream
import java.net.HttpURLConnection
import java.net.Socket
import kotlin.random.Random

/**
 * The phone's relay for a pedal without internet: what the pedal's updater asks (ranges, several on one
 * connection) comes back byte for byte from "GitHub" (a local server that redirects to its storage, as GitHub
 * does), and nothing but the update's files is served.
 */
class RelayTest {
    private val pack = Random(7).nextBytes(300_000)
    private lateinit var relay: Relay

    /** "GitHub": /dl/NAME answers 302 to /store/NAME, which serves the pack with ranges (one request a connection). */
    private fun serveGithub(): java.net.ServerSocket {
        val srv = java.net.ServerSocket(0, 50, java.net.InetAddress.getByName("127.0.0.1"))
        kotlin.concurrent.thread(isDaemon = true) {
            while (!srv.isClosed) {
                val c = runCatching { srv.accept() }.getOrNull() ?: break
                kotlin.concurrent.thread(isDaemon = true) {
                    c.use {
                        val inp = BufferedInputStream(c.getInputStream()); val out = c.getOutputStream()
                        val path = line(inp).split(" ")[1].substringBefore('?')
                        var range: String? = null
                        while (true) { val h = line(inp); if (h.isEmpty()) break
                            if (h.lowercase().startsWith("range:")) range = h.substringAfter(':').trim() }
                        if (path.startsWith("/dl/")) {
                            out.write("HTTP/1.1 302 Found\r\nLocation: /store/${path.removePrefix("/dl/")}?t=1\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".toByteArray())
                        } else if (range != null) {
                            val (a, b) = range.removePrefix("bytes=").split("-").map { it.toInt() }
                            val body = pack.copyOfRange(a, b + 1)
                            out.write("HTTP/1.1 206 Partial Content\r\nContent-Range: bytes $a-$b/${pack.size}\r\nContent-Length: ${body.size}\r\nConnection: close\r\n\r\n".toByteArray())
                            out.write(body)
                        } else {
                            out.write("HTTP/1.1 200 OK\r\nContent-Length: ${pack.size}\r\nConnection: close\r\n\r\n".toByteArray())
                            out.write(pack)
                        }
                        out.flush()
                    }
                }
            }
        }
        return srv
    }

    private lateinit var github: java.net.ServerSocket

    @Before fun up() {
        github = serveGithub()
        relay = Relay({ u -> u.openConnection() as HttpURLConnection }, "http://127.0.0.1:${github.localPort}/dl")
        relay.start()
    }

    @After fun down() { relay.stop(); github.close() }

    /** Raw HTTP/1.1 on one connection, as Python's http.client does: [(status, body)]. */
    private fun ask(vararg reqs: Pair<String, String?>): List<Pair<Int, ByteArray>> {
        Socket("127.0.0.1", relay.port).use { s ->
            val out = s.getOutputStream(); val inp = BufferedInputStream(s.getInputStream())
            return reqs.map { (path, range) ->
                out.write(("GET $path HTTP/1.1\r\nHost: x\r\n" + (range?.let { "Range: $it\r\n" } ?: "") + "\r\n").toByteArray())
                out.flush()
                val status = line(inp).split(" ")[1].toInt()
                var len = 0
                while (true) { val h = line(inp); if (h.isEmpty()) break
                    if (h.lowercase().startsWith("content-length:")) len = h.substringAfter(':').trim().toInt() }
                val body = ByteArray(len); var n = 0
                while (n < len) { val k = inp.read(body, n, len - n); if (k < 0) break; n += k }
                status to body
            }
        }
    }

    private fun line(s: BufferedInputStream): String {
        val b = StringBuilder()
        while (true) { val c = s.read(); if (c < 0 || c == '\n'.code) return b.toString().trimEnd('\r'); b.append(c.toChar()) }
    }

    @Test fun rangesComeBackByteForByteOnOneConnection() {
        val res = ask("/r/pso-system-rt.pack" to "bytes=100-4195", "/r/pso-system-rt.pack" to "bytes=250000-299999")
        assertEquals(206, res[0].first)
        assertArrayEquals(pack.copyOfRange(100, 4196), res[0].second)
        assertEquals(206, res[1].first)
        assertArrayEquals(pack.copyOfRange(250000, 300000), res[1].second)
        assertEquals(4096L + 50000L, relay.sent.get())
    }

    @Test fun packPartsToo() {
        val res = ask("/r/pso-system-stable.pack.001" to "bytes=0-99")
        assertEquals(206, res[0].first)
        assertArrayEquals(pack.copyOfRange(0, 100), res[0].second)
        assertEquals(404, ask("/r/pso-system-rt.pack.1" to null)[0].first)
    }

    @Test fun wholeFile() {
        val res = ask("/r/pso-system-rt.json" to null)
        assertEquals(200, res[0].first)
        assertArrayEquals(pack, res[0].second)
    }

    @Test fun onlyTheUpdatesFiles() {
        assertEquals(404, ask("/r/../../etc/passwd" to null)[0].first)
        assertEquals(404, ask("/r/piStompOrange-app-70.apk" to null)[0].first)
        assertEquals(404, ask("/x" to null)[0].first)
    }
}
