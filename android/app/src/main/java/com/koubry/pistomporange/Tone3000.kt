package com.koubry.pistomporange

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

data class DeviceCode(
    val deviceCode: String, val userCode: String, val verifyUrl: String,
    val verifyUrlComplete: String, val interval: Int, val expiresIn: Int,
)

data class Tone(val id: Long, val title: String, val subtitle: String, val gear: String = "", val format: String = "nam") {
    val isIr get() = format == "ir"
}

/**
 * The kinds of capture TONE3000 tags tones with (its "gear" field), as the app groups them. Cab IRs are
 * the "ir" format rather than a gear; they load into the cab block, the rest into the NAM block.
 */
enum class ToneGroup(val label: String, val gear: String?, val format: String) {
    Amps("Amps", "amp", "nam"),
    AmpCab("Amp + cab", "amp-cab", "nam"),
    Pedals("Pedals", "pedal", "nam"),
    Cabs("Cab IRs", null, "ir"),
    Outboard("Outboard", "outboard", "nam"),
}

fun gearLabel(g: String) = when (g) {
    "amp" -> "Amp"; "amp-cab", "full-rig" -> "Amp + cab"; "pedal" -> "Pedal"; "outboard" -> "Outboard"
    "cab", "ir" -> "Cab"; "space" -> "Space"; "experimental" -> "Experimental"; else -> g.replaceFirstChar { it.uppercase() }
}
data class T3kModel(val id: Long, val name: String, val size: String, val arch: String, val url: String)

/**
 * TONE3000 API client (https://www.tone3000.com/api). Sign-in uses the OAuth device flow,
 * so no redirect URI has to be registered: the app shows a code, the user confirms it on
 * tone3000.com. Calls always go out over the phone's internet network, never the pedal's.
 */
class Tone3000(private val prefs: Prefs, private val link: PedalLink) {
    private val base = "https://www.tone3000.com/api/v1"

    val signedIn: Boolean get() = prefs.t3kRefresh.isNotBlank() || prefs.t3kAccess.isNotBlank()

    private fun open(url: String): HttpURLConnection {
        val u = URL(url)
        val net = link.internet()
        val c = (net?.openConnection(u) ?: u.openConnection()) as HttpURLConnection
        c.connectTimeout = 10000
        c.readTimeout = 30000
        c.setRequestProperty("Accept", "application/json")
        return c
    }

    private fun form(map: Map<String, String>) =
        map.entries.joinToString("&") { URLEncoder.encode(it.key, "UTF-8") + "=" + URLEncoder.encode(it.value, "UTF-8") }

    private fun postForm(path: String, fields: Map<String, String>): Pair<Int, JSONObject> {
        val c = open(base + path)
        try {
            c.requestMethod = "POST"
            c.doOutput = true
            c.setRequestProperty("Content-Type", "application/x-www-form-urlencoded")
            c.outputStream.use { it.write(form(fields).toByteArray()) }
            val code = c.responseCode
            val text = (if (code in 200..299) c.inputStream else c.errorStream)?.bufferedReader()?.readText() ?: "{}"
            return code to runCatching { JSONObject(text) }.getOrDefault(JSONObject())
        } finally { c.disconnect() }
    }

    suspend fun startDeviceFlow(): DeviceCode = withContext(Dispatchers.IO) {
        val (code, o) = postForm("/oauth/device_authorization", mapOf("client_id" to prefs.t3kKey))
        if (code !in 200..299) throw Exception(o.optString("error_description", o.optString("error", "HTTP $code")))
        DeviceCode(
            o.getString("device_code"), o.getString("user_code"),
            o.optString("verification_uri", "https://www.tone3000.com/activate"),
            o.optString("verification_uri_complete", o.optString("verification_uri", "https://www.tone3000.com/activate")),
            o.optInt("interval", 5), o.optInt("expires_in", 600),
        )
    }

    /** Polls until the user confirms the code. Returns null on success, or an error message. */
    suspend fun waitForApproval(dc: DeviceCode): String? = withContext(Dispatchers.IO) {
        var interval = dc.interval.coerceAtLeast(5)
        val deadline = System.currentTimeMillis() + dc.expiresIn * 1000L
        while (System.currentTimeMillis() < deadline) {
            delay(interval * 1000L)
            val (code, o) = postForm("/oauth/token", mapOf(
                "grant_type" to "urn:ietf:params:oauth:grant-type:device_code",
                "device_code" to dc.deviceCode, "client_id" to prefs.t3kKey))
            if (code in 200..299 && o.has("access_token")) { saveTokens(o); return@withContext null }
            when (o.optString("error")) {
                "authorization_pending" -> Unit
                "slow_down" -> interval += 5
                "access_denied" -> return@withContext "Sign-in was declined"
                "expired_token" -> return@withContext "The code expired, try again"
                else -> return@withContext o.optString("error_description", o.optString("error", "HTTP $code"))
            }
        }
        "The code expired, try again"
    }

    private fun saveTokens(o: JSONObject) {
        prefs.t3kAccess = o.optString("access_token")
        if (o.optString("refresh_token").isNotBlank()) prefs.t3kRefresh = o.optString("refresh_token")
        prefs.t3kExpiry = System.currentTimeMillis() + o.optLong("expires_in", 3600) * 1000L
    }

    private fun token(): String {
        if (prefs.t3kAccess.isNotBlank() && System.currentTimeMillis() < prefs.t3kExpiry - 60_000) return prefs.t3kAccess
        if (prefs.t3kRefresh.isBlank()) throw Exception("Connect TONE3000 in Settings first")
        val (code, o) = postForm("/oauth/token", mapOf(
            "grant_type" to "refresh_token", "refresh_token" to prefs.t3kRefresh, "client_id" to prefs.t3kKey))
        if (code in 200..299 && o.has("access_token")) { saveTokens(o); return prefs.t3kAccess }
        prefs.clearT3k()
        throw Exception("TONE3000 sign-in expired, connect again in Settings")
    }

    private fun get(pathAndQuery: String): Any {
        var attempt = 0
        while (true) {
            val c = open(if (pathAndQuery.startsWith("http")) pathAndQuery else base + pathAndQuery)
            try {
                c.setRequestProperty("Authorization", "Bearer " + token())
                val code = c.responseCode
                if (code == 401 && attempt == 0) { prefs.t3kExpiry = 0; attempt++; continue }
                if (code == 429) throw Exception("TONE3000 rate limit, wait a minute")
                if (code !in 200..299) throw Exception("TONE3000: HTTP $code")
                val text = c.inputStream.bufferedReader().readText().trim()
                return if (text.startsWith("[")) JSONArray(text) else JSONObject(text)
            } finally { c.disconnect() }
        }
    }

    private fun items(res: Any): JSONArray = when (res) {
        is JSONArray -> res
        is JSONObject -> res.optJSONArray("data") ?: res.optJSONArray("tones") ?: res.optJSONArray("models") ?: JSONArray()
        else -> JSONArray()
    }

    private fun tone(o: JSONObject): Tone {
        val user = o.optJSONObject("user")?.optString("username").orEmpty()
        val gear = o.optString("gear").ifBlank { o.optJSONArray("gears")?.optString(0).orEmpty() }
        val sizes = o.optJSONArray("sizes")?.let { a -> (0 until a.length()).joinToString("/") { a.optString(it) } }.orEmpty()
        val dl = o.optInt("downloads_count", o.optInt("downloads", -1))
        val format = o.optString("format").ifBlank { o.optString("platform", "nam") }
        val makes = o.optJSONArray("makes")?.let { a -> (0 until a.length()).mapNotNull { a.optJSONObject(it)?.optString("name") ?: a.optString(it) } }
            ?.filter { it.isNotBlank() }?.take(2)?.joinToString(", ").orEmpty()
        val sub = listOf(listOf(gearLabel(gear), makes).filter { it.isNotBlank() }.joinToString(": "),
            user.let { if (it.isBlank()) "" else "by $it" }, sizes,
            if (dl >= 0) "$dl downloads" else "").filter { it.isNotBlank() }.joinToString(", ")
        return Tone(o.optLong("id"), o.optString("title", o.optString("name", "Tone")), sub, gear, format)
    }

    /** One group, trending or newest, optionally narrowed by a search; 25 a page. */
    suspend fun browse(group: ToneGroup, sort: String, q: String = "", page: Int = 1): List<Tone> = withContext(Dispatchers.IO) {
        val p = StringBuilder("/tones/search?page_size=25&page=$page&format=${group.format}")
        group.gear?.let { p.append("&gears=").append(it) }
        if (q.isNotBlank()) p.append("&query=").append(URLEncoder.encode(q, "UTF-8")) else p.append("&sort=").append(sort)
        list(get(p.toString())).filter { group.gear == null || it.gear.isBlank() || it.gear == group.gear || (group.gear == "amp-cab" && it.gear == "full-rig") }
    }

    suspend fun favorites(group: ToneGroup): List<Tone> = withContext(Dispatchers.IO) {
        list(get("/tones/favorited?page=1&page_size=100" + (group.gear?.let { "&gear=$it" } ?: "")))
            .filter { it.format == group.format }
    }

    private fun list(res: Any): List<Tone> {
        val a = items(res)
        return (0 until a.length()).mapNotNull { a.optJSONObject(it)?.let(::tone) }
    }

    suspend fun models(toneId: Long): List<T3kModel> = withContext(Dispatchers.IO) {
        val a = items(get("/models?tone_id=$toneId&page_size=300"))
        (0 until a.length()).mapNotNull { i ->
            val o = a.optJSONObject(i) ?: return@mapNotNull null
            val url = o.optString("model_url")
            if (url.isBlank()) return@mapNotNull null
            T3kModel(o.optLong("id"), o.optString("name", "model"), o.optString("size"),
                o.optString("architecture_version"), url)
        }.sortedWith(compareBy({ if (it.arch == "2") 0 else 1 }, { it.name }))
    }

    suspend fun download(m: T3kModel): ByteArray = withContext(Dispatchers.IO) {
        val c = open(m.url)
        try {
            c.setRequestProperty("Authorization", "Bearer " + token())
            c.instanceFollowRedirects = true
            if (c.responseCode !in 200..299) throw Exception("Download failed: HTTP ${c.responseCode}")
            c.inputStream.readBytes()
        } finally { c.disconnect() }
    }

    fun signOut() = prefs.clearT3k()
}
