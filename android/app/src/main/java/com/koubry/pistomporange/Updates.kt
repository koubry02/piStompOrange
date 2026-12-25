package com.koubry.pistomporange

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/** What GitHub's rolling "latest" release offers: the pedal update and the newest app. */
data class Available(
    val pedalRun: Int = 0, val pedalSha: String = "", val pedalSize: Long = 0, val pedalUrl: String = "",
    val appRun: Int = 0, val appUrl: String = "",
    /** Ed25519 signature of the pedal update (base64), when CI signs updates. */
    val pedalSig: String = "",
    /** The full system update for each image ("rt", "stable"): its run, version and the most it can download. */
    val systems: Map<String, SystemOffer> = emptyMap(),
)

data class SystemOffer(val run: Int, val version: String, val size: Long)

/** The pedal's answer to /api/system: full system updates (A/B slots, docs/UPDATES.md). */
data class SystemStatus(
    val ab: Boolean = false, val whyNot: String = "", val variant: String = "", val version: String = "",
    val slot: String = "", val otherVersion: String = "", val canGoBack: Boolean = false, val trial: String = "",
    val running: Boolean = false,
    /** checking, reading, writing, verifying, finishing, ready, failed, stopped, trial, idle */
    val state: String = "", val percent: Int = 0, val note: String = "", val error: String = "",
    val downloaded: Long = 0, val downloadTotal: Long = 0, val target: String = "",
    /** The last update's outcome: installed, kept, went-back, failed, going-back. */
    val lastResult: String = "", val lastVersion: String = "", val lastFailed: String = "", val lastPrevious: String = "",
    val lastAt: Long = 0,
    /** The image the running system came from (quick updates move [version] on, not this). */
    val system: String = "",
) {
    val busy get() = running || state in listOf("checking", "reading", "writing", "verifying", "finishing")

    companion object {
        fun from(o: JSONObject): SystemStatus {
            val p = o.optJSONObject("progress") ?: JSONObject()
            val l = o.optJSONObject("last") ?: JSONObject()
            val other = o.optJSONObject("other") ?: JSONObject()
            return SystemStatus(o.optBoolean("ab"), o.optString("why_not"), o.optString("variant"), o.optString("version"),
                o.optString("slot"), other.optString("version"), o.optBoolean("can_go_back"), o.optString("trial").takeIf { it != "null" } ?: "",
                o.optBoolean("running"), p.optString("state"), p.optInt("percent"), p.optString("note"), p.optString("error"),
                p.optLong("downloaded"), p.optLong("download_total"), p.optString("version"),
                l.optString("result"), l.optString("version"), l.optString("failed"), l.optString("previous"), l.optLong("at"),
                o.optString("system"))
        }
    }
}

/** The pedal's answer to /api/update. */
data class PedalUpdate(
    val version: String = "", val state: String = "", val detail: String = "", val canGoBack: Boolean = false,
    /** The version before the last update. */
    val previous: String = "",
    /** The update is in, but its In/Out/Split/Mixer wait for the next audio start. */
    val restartAudio: Boolean = false,
) {
    /** The run number in "v0.2.21". */
    val run: Int get() = version.substringAfterLast('.').toIntOrNull() ?: 0

    companion object {
        fun from(o: JSONObject) = PedalUpdate(o.optString("version"), o.optString("state"), o.optString("detail"),
            o.optBoolean("can_go_back"), o.optString("previous"), o.optBoolean("restart_audio"))
    }
}

/**
 * Updates without reflashing. Everything from GitHub goes over the phone's internet network, everything to the
 * pedal over the pedal's network (as with TONE3000).
 */
class Updates(private val link: PedalLink, private val ctx: Context) {
    private fun open(url: String): HttpURLConnection {
        val u = URL(url)
        val c = (link.internet()?.openConnection(u) ?: u.openConnection()) as HttpURLConnection
        c.connectTimeout = 10000
        c.readTimeout = 60000
        c.instanceFollowRedirects = true
        c.setRequestProperty("User-Agent", "piStompOrange")
        return c
    }

    private fun fetch(url: String): ByteArray {
        // GitHub sends release files through a redirect to another host; follow it by hand on the same network.
        var u = url
        repeat(5) {
            val c = open(u)
            c.instanceFollowRedirects = false
            try {
                when (c.responseCode) {
                    in 200..299 -> return c.inputStream.readBytes()
                    301, 302, 303, 307, 308 -> u = URL(URL(u), c.getHeaderField("Location")).toString()
                    else -> throw Exception("GitHub answered ${c.responseCode}")
                }
            } finally { c.disconnect() }
        }
        throw Exception("Too many redirects from GitHub")
    }

    suspend fun available(): Available = withContext(Dispatchers.IO) {
        val rel = JSONObject(String(fetch("$API/releases/tags/latest")))
        val assets = rel.optJSONArray("assets")
        var a = Available()
        for (i in 0 until (assets?.length() ?: 0)) {
            val o = assets!!.getJSONObject(i)
            val name = o.optString("name")
            val url = o.optString("browser_download_url")
            Regex("""piStompOrange-app-(\d+)\.apk""").matchEntire(name)?.let { m ->
                val run = m.groupValues[1].toInt()
                if (run > a.appRun) a = a.copy(appRun = run, appUrl = url)
            }
            if (name == "pso-update.json") {
                val j = JSONObject(String(fetch(url)))
                a = a.copy(pedalRun = j.optInt("run"), pedalSha = j.optString("sha256"), pedalSize = j.optLong("size"),
                    pedalSig = j.optString("sig"))
            }
            if (name == "pso-update.tar.gz") a = a.copy(pedalUrl = url)
            Regex("""pso-system-([a-z]+)\.json""").matchEntire(name)?.let { m ->
                runCatching {
                    val j = JSONObject(String(fetch(url)))
                    val pack = j.optJSONObject("pack")
                    a = a.copy(systems = a.systems + (m.groupValues[1] to SystemOffer(j.optInt("run"), j.optString("version"),
                        pack?.optLong("size") ?: 0L)))
                }
            }
        }
        a
    }

    /** Downloads the pedal update and checks it against GitHub's checksum before it goes anywhere. */
    suspend fun pedalUpdate(a: Available): ByteArray = withContext(Dispatchers.IO) {
        val bytes = fetch(a.pedalUrl)
        val sum = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        if (sum != a.pedalSha) throw Exception("The download is damaged. Try again.")
        bytes
    }

    /** Downloads the newer app and hands it to Android's installer (Android asks once to allow it). */
    suspend fun installApp(a: Available) {
        val bytes = withContext(Dispatchers.IO) { fetch(a.appUrl) }
        val dir = File(ctx.cacheDir, "updates").apply { mkdirs() }
        dir.listFiles()?.forEach { it.delete() }
        val f = File(dir, "piStompOrange-app-${a.appRun}.apk")
        withContext(Dispatchers.IO) { f.writeBytes(bytes) }
        // Android installs an update only when it is signed like the app on the phone (builds without the project's
        // signing key each have their own): say so plainly instead of Android's "App not installed".
        if (!sameSigner(f)) throw Exception("This build is signed differently from the app on this phone, so Android " +
            "can't install it over it. Uninstall the app first, then install the new one (your sounds stay on the pedal).")
        val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".updates", f)
        ctx.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    /** True when the APK is signed with the same certificate as this app (or that can't be told). */
    private fun sameSigner(apk: File): Boolean = runCatching {
        val pm = ctx.packageManager
        val flags = android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES
        val theirs = pm.getPackageArchiveInfo(apk.path, flags)?.signingInfo?.apkContentsSigners?.map { it.toByteArray().contentHashCode() }
        val mine = pm.getPackageInfo(ctx.packageName, flags).signingInfo?.apkContentsSigners?.map { it.toByteArray().contentHashCode() }
        theirs == null || mine == null || theirs.toSet() == mine.toSet()
    }.getOrDefault(true)

    companion object {
        const val API = "https://api.github.com/repos/koubry02/pistomporange"
    }
}
