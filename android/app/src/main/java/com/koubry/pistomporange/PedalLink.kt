package com.koubry.pistomporange

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.wifi.WifiNetworkSpecifier
import android.os.PatternMatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/**
 * Wi-Fi link to a pedal. The pedal's hotspot is joined as an app-only network
 * (WifiNetworkSpecifier), so the phone keeps its mobile data for everything else.
 */
class PedalLink(context: Context) {
    private val cm = context.getSystemService(ConnectivityManager::class.java)
    private var callback: ConnectivityManager.NetworkCallback? = null

    @Volatile var network: Network? = null
        private set
    @Volatile var baseUrl: String = "http://10.42.0.1"
        private set
    @Volatile var bound = false
        private set
    /** The pedal's API key; sent with every call (the pedal ignores it on its own hotspot). */
    @Volatile var key: String = ""
    /** Demo mode: a pretend pedal inside the app answers every API call. */
    @Volatile var demo: DemoPedal? = null

    val webUrl: String get() = baseUrl
    val apiUrl: String get() = "$baseUrl:8090"

    /** Joins the pedal hotspot. [ssid] null = any network named piStomp-*. */
    fun join(ssid: String?, password: String, onState: (Network?, String?) -> Unit) {
        leave()
        val spec = WifiNetworkSpecifier.Builder().apply {
            if (ssid.isNullOrBlank()) setSsidPattern(PatternMatcher("piStomp-", PatternMatcher.PATTERN_PREFIX))
            else setSsid(ssid)
            setWpa2Passphrase(password)
        }.build()
        val req = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
            .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            .setNetworkSpecifier(spec)
            .build()
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(n: Network) {
                network = n
                baseUrl = "http://10.42.0.1"
                onState(n, null)
            }
            override fun onLost(n: Network) {
                if (network == n) network = null
                onState(null, "Pedal Wi-Fi lost")
            }
            override fun onUnavailable() {
                onState(null, "Couldn't join the pedal's Wi-Fi. Switch the pedal off and on and connect within 3 minutes: " +
                    "this phone pairs and gets the password. Or type it in Settings, Hotspot password (a phone that " +
                    "already connects shows it there).")
            }
        }
        callback = cb
        cm.requestNetwork(req, cb, 60_000)
    }

    /** A pedal on the phone's own network (home Wi-Fi, phone hotspot). */
    fun useAddress(address: String) {
        leave()
        network = null
        baseUrl = if (address.startsWith("http")) address.trimEnd('/') else "http://${address.trim()}"
    }

    fun leave() {
        demo = null
        unbind()
        callback?.let { runCatching { cm.unregisterNetworkCallback(it) } }
        callback = null
        network = null
    }

    /** The WebView only follows the process network, so bind while the editor is open. */
    fun bindForWebView() {
        network?.let { bound = cm.bindProcessToNetwork(it) }
    }

    fun unbind() {
        if (bound) cm.bindProcessToNetwork(null)
        bound = false
    }

    /** The phone's internet connection (mobile data or home Wi-Fi), never the pedal hotspot. */
    @Suppress("DEPRECATION")
    fun internet(): Network? {
        val pedal = network
        return cm.allNetworks.firstOrNull { n ->
            n != pedal && cm.getNetworkCapabilities(n)?.let {
                it.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
                    it.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
            } == true
        } ?: cm.activeNetwork?.takeIf { it != pedal }
    }

    fun open(url: String): HttpURLConnection {
        val u = URL(url)
        val c = (network?.openConnection(u) ?: u.openConnection()) as HttpURLConnection
        c.connectTimeout = 4000
        c.readTimeout = 20000
        if (key.isNotEmpty() && url.startsWith(apiUrl)) c.setRequestProperty("Authorization", "Bearer $key")
        return c
    }

    suspend fun getJson(path: String, readTimeoutMs: Int = 20000): String = withContext(Dispatchers.IO) {
        demo?.let { return@withContext it.get(path) }
        val c = open(apiUrl + path)
        c.readTimeout = readTimeoutMs
        try {
            if (c.responseCode == 401) throw NoKey()
            if (c.responseCode !in 200..299) {
                val err = runCatching { c.errorStream?.bufferedReader()?.readText() }.getOrNull().orEmpty()
                throw Exception(runCatching { JSONObject(err).optString("error") }.getOrNull()?.ifBlank { null } ?: "HTTP ${c.responseCode}")
            }
            c.inputStream.bufferedReader().readText()
        } finally { c.disconnect() }
    }

    suspend fun getBytes(path: String, readTimeoutMs: Int = 60000): ByteArray = withContext(Dispatchers.IO) {
        demo?.let { return@withContext it.bytes(path) }
        val c = open(apiUrl + path)
        c.readTimeout = readTimeoutMs
        try {
            if (c.responseCode == 401) throw NoKey()
            if (c.responseCode !in 200..299) {
                val err = c.errorStream?.bufferedReader()?.readText().orEmpty()
                throw Exception(runCatching { JSONObject(err).optString("error") }.getOrNull()?.ifBlank { null } ?: "HTTP ${c.responseCode}")
            }
            c.inputStream.use { it.readBytes() }
        } finally { c.disconnect() }
    }

    suspend fun post(path: String, body: ByteArray, contentType: String = "text/plain", timeoutMs: Int = 20000): JSONObject =
        withContext(Dispatchers.IO) {
            demo?.let { return@withContext it.post(path, String(body)) }
            val c = open(apiUrl + path)
            try {
                c.requestMethod = "POST"
                c.doOutput = true
                c.readTimeout = timeoutMs
                c.setRequestProperty("Content-Type", contentType)
                c.setFixedLengthStreamingMode(body.size)
                c.outputStream.use { it.write(body) }
                val text = (if (c.responseCode in 200..299) c.inputStream else c.errorStream)?.bufferedReader()?.readText() ?: "{}"
                val obj = runCatching { JSONObject(text) }.getOrDefault(JSONObject())
                if (c.responseCode == 401) throw NoKey()
                if (c.responseCode !in 200..299) throw Exception(obj.optString("error", "HTTP ${c.responseCode}"))
                obj
            } finally { c.disconnect() }
        }

    /** A big upload (a preset zip with models) straight from a file, not held in memory. */
    suspend fun postStream(path: String, size: Long, timeoutMs: Int, open: () -> java.io.InputStream): JSONObject =
        withContext(Dispatchers.IO) {
            demo?.let { return@withContext it.post(path, "") }
            val c = open(apiUrl + path)
            try {
                c.requestMethod = "POST"
                c.doOutput = true
                c.readTimeout = timeoutMs
                c.setRequestProperty("Content-Type", "application/zip")
                if (size >= 0) c.setFixedLengthStreamingMode(size) else c.setChunkedStreamingMode(1 shl 16)
                open().use { input -> c.outputStream.use { input.copyTo(it, 1 shl 16) } }
                val text = (if (c.responseCode in 200..299) c.inputStream else c.errorStream)?.bufferedReader()?.readText() ?: "{}"
                val obj = runCatching { JSONObject(text) }.getOrDefault(JSONObject())
                if (c.responseCode == 401) throw NoKey()
                if (c.responseCode !in 200..299) throw Exception(obj.optString("error", "HTTP ${c.responseCode}"))
                obj
            } finally { c.disconnect() }
        }

    suspend fun command(cmd: String): Boolean = post("/api/command", cmd.toByteArray()).optBoolean("ok")

    suspend fun uploadModel(name: String, bytes: ByteArray, makeDefault: Boolean): JSONObject =
        post("/api/models?name=" + URLEncoder.encode(name, "UTF-8") + if (makeDefault) "&default=1" else "",
            bytes, "application/octet-stream", 60000)
}

/** The pedal wants its API key and this phone doesn't have it (or it was renewed). */
class NoKey : Exception("This phone doesn't have the pedal's key yet. Connect once through the pedal's own Wi-Fi, or pair over Bluetooth.")
