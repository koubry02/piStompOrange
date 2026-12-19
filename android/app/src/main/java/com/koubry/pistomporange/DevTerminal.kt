package com.koubry.pistomporange

import android.net.Network
import com.jcraft.jsch.ChannelShell
import com.jcraft.jsch.JSch
import com.jcraft.jsch.KeyPair
import com.jcraft.jsch.Session
import com.jcraft.jsch.SocketFactory
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.InputStream
import java.io.OutputStream
import java.net.InetSocketAddress
import java.net.Socket

/**
 * The developer terminal: a root shell on the pedal over SSH. The app makes its own key (RSA 3072,
 * kept in app-private storage) and hands the public half to the pedal; the pedal takes it only from a
 * phone on its own hotspot. The pedal's host key is trusted the first time and checked after that.
 */
class DevTerminal(private val folder: () -> File) {
    private val dir by lazy(folder)
    private val keyFile by lazy { File(dir, "dev_key") }
    private val pubFile by lazy { File(dir, "dev_key.pub") }

    /** The public key ("ssh-rsa AAAA..."), made the first time it's asked for. */
    fun publicKey(): String {
        if (!keyFile.exists() || !pubFile.exists()) {
            val kp = KeyPair.genKeyPair(JSch(), KeyPair.RSA, 3072)
            val priv = ByteArrayOutputStream().also { kp.writePrivateKey(it) }.toByteArray()
            val pub = ByteArrayOutputStream().also { kp.writePublicKey(it, "pso-app") }.toByteArray()
            kp.dispose()
            File(dir, "dev_key.part").apply { writeBytes(priv); setReadable(false, false); setReadable(true, true) }.renameTo(keyFile)
            pubFile.writeBytes(pub)
        }
        return pubFile.readText().trim().split(" ").take(2).joinToString(" ")
    }

    fun forgetKey() { keyFile.delete(); pubFile.delete() }

    class HostKeyChanged(val fingerprint: String) : Exception("The pedal's SSH key changed")

    private var session: Session? = null
    private var channel: ChannelShell? = null
    private var out: OutputStream? = null

    /**
     * Log in as root and start a shell. Blocks while the shell runs, handing its output to [onOutput];
     * returns when it ends. [trusted] is the fingerprint seen before ("" = first time; [onTrust] stores it).
     */
    fun run(host: String, network: Network?, trusted: String, onTrust: (String) -> Unit, cols: Int, rows: Int, onOutput: (ByteArray) -> Unit) {
        val jsch = JSch()
        jsch.addIdentity("pso-app", keyFile.readBytes(), pubFile.readBytes(), null)
        val s = jsch.getSession("root", host, 22)
        s.setConfig("StrictHostKeyChecking", "no")      // checked by fingerprint just below
        s.setConfig("PreferredAuthentications", "publickey")
        s.setServerAliveInterval(15000)
        s.setSocketFactory(object : SocketFactory {
            override fun createSocket(h: String, p: Int): Socket =
                (network?.socketFactory?.createSocket() ?: Socket()).apply { connect(InetSocketAddress(h, p), 8000) }
            override fun getInputStream(socket: Socket): InputStream = socket.getInputStream()
            override fun getOutputStream(socket: Socket): OutputStream = socket.getOutputStream()
        })
        session = s
        try {
            s.connect(10000)
            val fp = s.hostKey.getFingerPrint(jsch)
            if (trusted.isNotEmpty() && trusted != fp) throw HostKeyChanged(fp)
            if (trusted.isEmpty()) onTrust(fp)
            val ch = s.openChannel("shell") as ChannelShell
            ch.setPtyType("xterm-256color", cols, rows, 0, 0)
            ch.setEnv("LANG", "C.UTF-8")
            val input = ch.inputStream
            out = ch.outputStream
            channel = ch
            ch.connect(8000)
            val buf = ByteArray(8192)
            while (true) {
                val n = input.read(buf)
                if (n < 0) break
                if (n > 0) onOutput(buf.copyOf(n))
            }
        } finally {
            close()
        }
    }

    fun write(bytes: ByteArray) {
        runCatching { out?.apply { write(bytes); flush() } }
    }

    fun resize(cols: Int, rows: Int) {
        runCatching { channel?.setPtySize(cols, rows, 0, 0) }
    }

    fun close() {
        runCatching { channel?.disconnect() }
        runCatching { session?.disconnect() }
        channel = null; session = null; out = null
    }
}
