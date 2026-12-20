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

/** A TONE3000 tone (one capture set) with what TONE3000 tells about it. */
data class Tone(
    val id: Long, val title: String, val gear: String = "", val format: String = "nam",
    val description: String = "", val images: List<String> = emptyList(),
    val creator: String = "", val creatorVerified: Boolean = false, val avatar: String = "",
    val makes: List<String> = emptyList(), val tags: List<String> = emptyList(), val sizes: List<String> = emptyList(),
    val license: String = "", val models: Int = 0, val a1: Int = 0, val a2: Int = 0, val irs: Int = 0, val custom: Int = 0,
    val downloads: Int = -1, val favorites: Int = -1, val favorite: Boolean = false,
    val published: String = "", val url: String = "", val links: List<String> = emptyList(),
) {
    val isIr get() = format == "ir"

    /** One line for the list: what it is, by whom, how popular. */
    val subtitle: String get() = listOf(
        listOf(gearLabel(gear), makes.take(2).joinToString(", ")).filter { it.isNotBlank() }.joinToString(": "),
        if (creator.isBlank()) "" else "by $creator",
        if (downloads >= 0) "$downloads downloads" else "",
    ).filter { it.isNotBlank() }.joinToString(", ")

    /** "12 captures: 8 A2, 4 A1" or "3 IRs". */
    val captures: String get() {
        if (isIr || (models == 0 && irs > 0)) return plural(irs.coerceAtLeast(models), "IR")
        val kinds = listOf(a2 to "A2", a1 to "A1", custom to "custom").filter { it.first > 0 }.joinToString(", ") { "${it.first} ${it.second}" }
        return plural(models, "capture") + if (kinds.isNotBlank()) ": $kinds" else ""
    }
}

private fun plural(n: Int, word: String) = "$n $word" + if (n == 1) "" else "s"

/** TONE3000's license codes in plain words. */
fun licenseLabel(l: String) = when (l) {
    "t3k" -> "TONE3000 license"; "cc-by" -> "CC BY"; "cc-by-sa" -> "CC BY-SA"; "cc-by-nc" -> "CC BY-NC (not for commercial use)"
    "cc-by-nc-sa" -> "CC BY-NC-SA (not for commercial use)"; "cc-by-nd" -> "CC BY-ND"; "cc-by-nc-nd" -> "CC BY-NC-ND (not for commercial use)"
    "cco", "cc0" -> "Public domain (CC0)"; else -> l
}

fun sizeLabel(s: String) = when (s) {
    "standard" -> "Standard"; "lite" -> "Lite"; "feather" -> "Feather"; "nano" -> "Nano"; "custom" -> "Custom"; else -> s
}

/** A JSON string field, "" when missing or null (optString turns null into the text "null"). */
internal fun JSONObject.str(k: String): String = if (isNull(k)) "" else optString(k)

private fun JSONObject.names(k: String): List<String> = optJSONArray(k)?.let { a ->
    (0 until a.length()).mapNotNull { i ->
        val o = a.optJSONObject(i)
        (if (o != null) o.str("name") else if (a.isNull(i)) "" else a.optString(i)).takeIf { it.isNotBlank() }
    }
}.orEmpty()

/** Model formats TONE3000 has for amps, pedals and rigs: NAM captures, or AIDA-X models (the NAM block plays both). */
val TONE_FORMATS = listOf("nam" to "NAM", "aida-x" to "AIDA-X")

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
data class T3kModel(val id: Long, val name: String, val size: String, val arch: String, val url: String) {
    /** "A2, standard"; nothing for IRs (no architecture). */
    val kind: String get() = listOf(when (arch) { "2" -> "A2"; "1" -> "A1"; "custom" -> "Custom"; else -> arch }, sizeLabel(size))
        .filter { it.isNotBlank() }.joinToString(", ")
}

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
        val u = o.optJSONObject("user")
        val gear = o.str("gear").ifBlank { o.optJSONArray("gears")?.optString(0).orEmpty() }
        return Tone(
            id = o.optLong("id"), title = o.str("title").ifBlank { o.str("name") }.ifBlank { "Tone" },
            gear = gear, format = o.str("format").ifBlank { o.str("platform") }.ifBlank { "nam" },
            description = o.str("description").trim(), images = o.names("images").filter { it.startsWith("http") },
            creator = u?.let { it.str("display_name").ifBlank { it.str("username") } }.orEmpty(),
            creatorVerified = u?.optBoolean("is_verified") == true, avatar = u?.str("avatar_url").orEmpty(),
            makes = o.names("makes"), tags = o.names("tags"), sizes = o.names("sizes"), license = o.str("license"),
            models = o.optInt("models_count"), a1 = o.optInt("a1_models_count"), a2 = o.optInt("a2_models_count"),
            irs = o.optInt("irs_count"), custom = o.optInt("custom_models_count"),
            downloads = o.optInt("downloads_count", o.optInt("downloads", -1)),
            favorites = o.optInt("favorites_count", -1), favorite = o.optBoolean("is_favorite"),
            published = o.str("published_at").ifBlank { o.str("created_at") }.take(10),
            url = o.str("url"), links = o.names("links").filter { it.startsWith("http") },
        )
    }

    /**
     * One group, trending or newest, optionally narrowed by a search and a capture size; [PAGE] a page.
     * The second value says whether TONE3000 has more after this page.
     */
    suspend fun browse(group: ToneGroup, sort: String, q: String = "", page: Int = 1, size: String = "",
                       format: String = group.format): Pair<List<Tone>, Boolean> =
        withContext(Dispatchers.IO) {
            val p = StringBuilder("/tones/search?page_size=$PAGE&page=$page&format=$format")
            group.gear?.let { p.append("&gears=").append(it) }
            if (size.isNotBlank()) p.append("&sizes=").append(size)
            if (q.isNotBlank()) p.append("&query=").append(URLEncoder.encode(q, "UTF-8")) else p.append("&sort=").append(sort)
            val all = list(get(p.toString()))
            all.filter { (group.gear == null || it.gear.isBlank() || it.gear == group.gear || (group.gear == "amp-cab" && it.gear == "full-rig")) &&
                (size.isBlank() || it.sizes.isEmpty() || size in it.sizes) } to (all.size >= PAGE)
        }

    companion object { const val PAGE = 25 }

    suspend fun favorites(group: ToneGroup, format: String = group.format): List<Tone> = withContext(Dispatchers.IO) {
        list(get("/tones/favorited?page=1&page_size=100" + (group.gear?.let { "&gear=$it" } ?: "")))
            .filter { it.format == format }
    }

    private fun list(res: Any): List<Tone> {
        val a = items(res)
        return (0 until a.length()).mapNotNull { a.optJSONObject(it)?.let(::tone) }
    }

    suspend fun models(toneId: Long): List<T3kModel> = withContext(Dispatchers.IO) {
        val a = items(get("/models?tone_id=$toneId&page_size=300"))
        (0 until a.length()).mapNotNull { i ->
            val o = a.optJSONObject(i) ?: return@mapNotNull null
            val url = o.str("model_url")
            if (url.isBlank()) return@mapNotNull null
            T3kModel(o.optLong("id"), o.str("name").ifBlank { "model" }, o.str("size"), o.str("architecture_version"), url)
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

    /** Marks or unmarks a tone as a favorite on TONE3000. */
    suspend fun setFavorite(id: Long, on: Boolean) = withContext(Dispatchers.IO) {
        val c = open("$base/tones/$id/favorite")
        try {
            c.requestMethod = if (on) "PUT" else "DELETE"
            c.setRequestProperty("Authorization", "Bearer " + token())
            if (c.responseCode !in 200..299) throw Exception("TONE3000: HTTP ${c.responseCode}")
        } finally { c.disconnect() }
    }

    private val images = object : android.util.LruCache<String, android.graphics.Bitmap>(24 * 1024 * 1024) {
        override fun sizeOf(key: String, value: android.graphics.Bitmap) = value.byteCount
    }

    /** A picture already downloaded at this size, without waiting. */
    fun cachedImage(url: String, px: Int): android.graphics.Bitmap? = images.get("$px:$url")

    /** Why the last picture didn't load, by URL, so the tile can say so instead of staying blank. */
    val imageErrors = java.util.concurrent.ConcurrentHashMap<String, String>()

    /**
     * A tone picture or avatar, scaled down to about [px] wide, over the phone's internet; cached. Pictures
     * live on assets.tone3000.com behind Cloudflare, which can turn away Android's default "Dalvik" client,
     * so this asks like a browser does, follows redirects itself (also http to https), and tries the
     * phone's default network when the internet network fails.
     */
    suspend fun image(url: String, px: Int): android.graphics.Bitmap? = withContext(Dispatchers.IO) {
        val key = "$px:$url"
        images.get(key)?.let { return@withContext it }
        var why = ""
        for (direct in listOf(false, true)) {
            try {
                val bytes = fetchImage(url.replaceFirst("http://", "https://"), direct)
                val bmp = decode(bytes, px)
                if (bmp != null) { imageErrors.remove(url); images.put(key, bmp); return@withContext bmp }
                why = "unreadable picture (${bytes.size / 1024} kB)"
            } catch (e: Exception) {
                why = e.message ?: e.javaClass.simpleName
            }
        }
        android.util.Log.w("pso", "TONE3000 picture $url: $why")
        imageErrors[url] = why
        null
    }

    private fun fetchImage(start: String, direct: Boolean): ByteArray {
        var url = start
        repeat(4) {
            val u = URL(url)
            val net = if (direct) null else link.internet()
            val c = (net?.openConnection(u) ?: u.openConnection()) as HttpURLConnection
            try {
                c.connectTimeout = 10000; c.readTimeout = 30000
                c.instanceFollowRedirects = false
                c.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android) piStompOrange")
                c.setRequestProperty("Accept", "image/webp,image/jpeg,image/png,image/*;q=0.8")
                val code = c.responseCode
                if (code in 300..399) { url = URL(u, c.getHeaderField("Location") ?: throw Exception("HTTP $code")).toString(); return@repeat }
                if (code !in 200..299) throw Exception("HTTP $code")
                return c.inputStream.use { it.readBytes() }
            } finally { c.disconnect() }
        }
        throw Exception("too many redirects")
    }

    private fun decode(bytes: ByteArray, px: Int): android.graphics.Bitmap? {
        val bounds = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
        android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
        var sample = 1
        while (bounds.outWidth > 0 && bounds.outWidth / (sample * 2) >= px) sample *= 2
        android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size,
            android.graphics.BitmapFactory.Options().apply { inSampleSize = sample })?.let { return it }
        // Formats BitmapFactory can't read on older phones (HEIF, AVIF): ImageDecoder where it exists.
        if (android.os.Build.VERSION.SDK_INT >= 28) return runCatching {
            android.graphics.ImageDecoder.decodeBitmap(android.graphics.ImageDecoder.createSource(java.nio.ByteBuffer.wrap(bytes))) { d, info, _ ->
                val w = info.size.width
                if (w > px) d.setTargetSampleSize(maxOf(1, w / px))
                d.allocator = android.graphics.ImageDecoder.ALLOCATOR_SOFTWARE
            }
        }.getOrNull()
        return null
    }

    fun signOut() = prefs.clearT3k()
}
