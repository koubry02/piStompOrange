package com.koubry.pistomporange

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import org.json.JSONObject

enum class Screen { Pedals, Live, Edit, Amps, Settings }
enum class Link { None, Connecting, Wifi, Bluetooth }

data class Preset(val i: Int, val title: String, val bundle: String = "")

data class PedalStatus(
    val name: String = "", val variant: String = "", val wifi: String = "", val ssid: String = "",
    val ip: String = "", val latency: Double = 0.0, val buffer: String = "", val xruns15: Int = 0,
    val xruns: Int = 0, val cpu: Double = 0.0, val temp: Double = 0.0, val board: String = "",
    val interfaceOk: Boolean = false, val interfaceName: String = "", val pending: Boolean = false,
    val pendingLatency: Double? = null, val kernel: String = "", val version: String = "",
    val auto: Boolean = true,
) {
    companion object {
        fun fromApi(o: JSONObject) = PedalStatus(
            name = o.optString("name"), variant = o.optString("variant"), wifi = o.optString("wifi"),
            ssid = o.optString("ssid"), ip = o.optString("ip"), latency = o.optDouble("latency_ms", 0.0),
            buffer = "${o.optInt("period")}x${o.optInt("nperiods")}", xruns15 = o.optInt("xruns_15m"),
            xruns = o.optInt("xruns"), cpu = o.optDouble("cpu", 0.0), temp = o.optDouble("temp", 0.0),
            board = o.optString("board"), interfaceOk = o.optBoolean("interface_ok"),
            interfaceName = o.optString("interface"), pending = !o.isNull("pending") && o.has("pending"),
            pendingLatency = if (o.isNull("pending_latency_ms")) null else o.optDouble("pending_latency_ms"),
            kernel = o.optString("kernel"), version = o.optString("version"), auto = o.optBoolean("auto", true),
        )

        fun fromBle(o: JSONObject) = PedalStatus(
            name = o.optString("n"), variant = o.optString("v"), wifi = o.optString("w"), ssid = o.optString("s"),
            ip = o.optString("ip"), latency = o.optDouble("l", 0.0), buffer = o.optString("b"),
            xruns15 = o.optInt("x"), cpu = o.optDouble("c", 0.0), temp = o.optDouble("t", 0.0),
            board = o.optString("pb"), interfaceOk = o.optInt("i") == 1, pending = o.optBoolean("p"),
        )
    }
}

class PedalViewModel(app: Application) : AndroidViewModel(app) {
    val prefs = Prefs(app)
    val link = PedalLink(app)
    val ble = PedalBle(app)
    val t3k = Tone3000(prefs, link)

    var screen by mutableStateOf(Screen.Pedals)
    var linkState by mutableStateOf(Link.None)
    var status by mutableStateOf(PedalStatus())
    var message by mutableStateOf<String?>(null)
    var busy by mutableStateOf<String?>(null)
    val found = mutableStateListOf<FoundPedal>()
    val presets = mutableStateListOf<Preset>()
    var currentBundle by mutableStateOf("")
    var currentIndex by mutableStateOf(-1)
    var config by mutableStateOf<Map<String, String>>(emptyMap())

    // TONE3000
    var deviceCode by mutableStateOf<DeviceCode?>(null)
    var t3kSignedIn by mutableStateOf(t3k.signedIn)
    val tones = mutableStateListOf<Tone>()
    var openTone by mutableStateOf<Tone?>(null)
    val toneModels = mutableStateListOf<T3kModel>()

    private var poller: Job? = null
    private var selected: FoundPedal? = null

    init {
        ble.onStatus = { text ->
            runCatching { JSONObject(text) }.getOrNull()?.let { o ->
                if (linkState == Link.Bluetooth) status = PedalStatus.fromBle(o)
            }
        }
        ble.onDisconnect = {
            if (linkState == Link.Bluetooth) { linkState = Link.None; screen = Screen.Pedals }
        }
    }

    // ---------------------------------------------------------------- discovery
    fun startScan() {
        if (!ble.available) return
        ble.startScan { p ->
            viewModelScope.launch {
                val i = found.indexOfFirst { it.address == p.address }
                if (i >= 0) found[i] = p else found.add(p)
            }
        }
    }

    fun stopScan() = ble.stopScan()

    // ---------------------------------------------------------------- connecting
    /** Wi-Fi via the SSID read over Bluetooth (falls back to the advertised name). */
    fun connectWifi(p: FoundPedal?) {
        selected = p
        linkState = Link.Connecting
        busy = "Joining the pedal's Wi-Fi…"
        viewModelScope.launch {
            var ssid: String? = p?.name?.takeIf { it.startsWith("piStomp") }
            if (p != null && ble.connect(p.address)) {
                ble.read(PedalBle.STATUS)?.let { t ->
                    runCatching { JSONObject(t) }.getOrNull()?.let { o ->
                        status = PedalStatus.fromBle(o)
                        if (o.optString("w") == "off") {
                            busy = "Turning the pedal's Wi-Fi on…"
                            ble.command("wifi:on")
                            delay(12_000)
                        } else if (o.optString("w") == "hotspot" && o.optString("s").isNotBlank()) {
                            ssid = o.optString("s")
                        } else if (o.optString("w") == "client" && o.optString("ip").isNotBlank()) {
                            // Pedal is on a normal network: talk to it there.
                            link.useAddress(o.optString("ip"))
                            onConnected(); return@launch
                        }
                    }
                }
            }
            link.join(ssid, prefs.hotspotPassword) { net, err ->
                viewModelScope.launch {
                    if (net != null) onConnected()
                    else {
                        if (linkState == Link.Wifi || linkState == Link.Connecting) {
                            linkState = Link.None; busy = null
                            if (screen != Screen.Pedals) screen = Screen.Pedals
                        }
                        err?.let { message = it }
                    }
                }
            }
        }
    }

    fun connectAddress(address: String) {
        prefs.manualAddress = address
        link.useAddress(address)
        linkState = Link.Connecting
        viewModelScope.launch { onConnected() }
    }

    /** Stage mode: Bluetooth only (Wi-Fi may be off on the pedal). */
    fun connectBluetooth(p: FoundPedal) {
        selected = p
        linkState = Link.Connecting
        busy = "Connecting over Bluetooth…"
        viewModelScope.launch {
            if (!ble.connect(p.address)) { busy = null; linkState = Link.None; message = "Bluetooth connection failed"; return@launch }
            linkState = Link.Bluetooth
            busy = null
            refreshBlePresets()
            ble.read(PedalBle.STATUS)?.let { t -> runCatching { status = PedalStatus.fromBle(JSONObject(t)) } }
            screen = Screen.Live
        }
    }

    private suspend fun onConnected() {
        busy = "Talking to the pedal…"
        for (attempt in 1..10) {
            val ok = runCatching { refreshStatus(); refreshPresets() }.isSuccess
            if (ok) {
                linkState = Link.Wifi
                busy = null
                screen = Screen.Live
                startPolling()
                return
            }
            delay(1500)
        }
        busy = null
        linkState = Link.None
        message = "Joined the Wi-Fi but the pedal did not answer. Is it still booting?"
    }

    fun disconnect() {
        poller?.cancel()
        link.leave()
        ble.disconnect()
        linkState = Link.None
        screen = Screen.Pedals
        presets.clear()
        status = PedalStatus()
    }

    private fun startPolling() {
        poller?.cancel()
        poller = viewModelScope.launch {
            var n = 0
            while (isActive && linkState == Link.Wifi) {
                runCatching { refreshStatus() }
                if (n % 5 == 0) runCatching { refreshPresets() }
                n++
                delay(2000)
            }
        }
    }

    private suspend fun refreshStatus() {
        status = PedalStatus.fromApi(JSONObject(link.getJson("/api/status")))
    }

    private suspend fun refreshPresets() {
        val o = JSONObject(link.getJson("/api/presets"))
        val a = o.optJSONArray("presets")
        val list = (0 until (a?.length() ?: 0)).mapNotNull { i ->
            a?.optJSONObject(i)?.let { Preset(it.optInt("i"), it.optString("title"), it.optString("bundle")) }
        }
        currentBundle = o.optString("current")
        currentIndex = list.firstOrNull { it.bundle == currentBundle }?.i ?: -1
        if (list != presets.toList()) { presets.clear(); presets.addAll(list) }
    }

    private suspend fun refreshBlePresets() {
        val t = ble.read(PedalBle.PRESETS) ?: return
        val o = runCatching { JSONObject(t) }.getOrNull() ?: return
        val a = o.optJSONArray("p") ?: return
        val list = (0 until a.length()).mapNotNull { i -> a.optJSONArray(i)?.let { Preset(it.optInt(0), it.optString(1)) } }
        presets.clear(); presets.addAll(list)
        currentIndex = o.optInt("c", -1)
    }

    // ---------------------------------------------------------------- actions
    fun command(cmd: String, quiet: Boolean = false) {
        viewModelScope.launch {
            val ok = runCatching {
                if (linkState == Link.Bluetooth) ble.command(cmd) else link.command(cmd)
            }.getOrDefault(false)
            if (!ok && !quiet) message = "The pedal did not accept that"
            if (linkState == Link.Bluetooth) { delay(800); refreshBlePresets() }
            else runCatching { refreshPresets(); refreshStatus() }
        }
    }

    fun loadPreset(p: Preset) {
        currentIndex = p.i
        command("load:${p.i}")
    }

    fun stageMode(on: Boolean) {
        val p = selected
        if (on) {
            if (p == null) { message = "Stage mode needs Bluetooth (pedal not found over Bluetooth)"; return }
            viewModelScope.launch {
                runCatching { link.command("wifi:off") }
                poller?.cancel(); link.leave()
                connectBluetooth(p)
            }
        } else {
            connectWifi(p)
        }
    }

    fun loadConfig() {
        viewModelScope.launch {
            runCatching {
                val o = JSONObject(link.getJson("/api/config"))
                config = o.keys().asSequence().associateWith { o.optString(it) }
            }
        }
    }

    fun saveConfig(updates: Map<String, String>) {
        viewModelScope.launch {
            runCatching {
                link.post("/api/config", JSONObject(updates).toString().toByteArray(), "application/json")
                message = if (updates.keys.any { it.startsWith("PSO_AP") || it.startsWith("PSO_CLIENT") || it == "PSO_WIFI_MODE" })
                    "Saved. The pedal restarts its Wi-Fi; reconnect in a few seconds." else "Saved. Applies at the next audio start."
                updates["PSO_AP_PSK"]?.let { prefs.hotspotPassword = it }
                loadConfig()
            }.onFailure { message = it.message }
        }
    }

    fun power(action: String) {
        viewModelScope.launch {
            runCatching { link.post("/api/power?action=$action", ByteArray(0)) }
            disconnect()
            message = if (action == "reboot") "Rebooting (about 40 s)" else "Shutting down. Unplug when the LED stops blinking."
        }
    }

    // ---------------------------------------------------------------- TONE3000
    fun t3kConnect(openBrowser: (String) -> Unit) {
        viewModelScope.launch {
            runCatching {
                val dc = t3k.startDeviceFlow()
                deviceCode = dc
                openBrowser(dc.verifyUrlComplete)
                val err = t3k.waitForApproval(dc)
                deviceCode = null
                if (err == null) { t3kSignedIn = true; message = "TONE3000 connected" } else message = err
            }.onFailure { deviceCode = null; message = "TONE3000: ${it.message}" }
        }
    }

    fun t3kSignOut() { t3k.signOut(); t3kSignedIn = false; tones.clear() }

    fun loadTones(kind: String, query: String = "") {
        viewModelScope.launch {
            busy = "Loading tones…"
            runCatching {
                val list = when (kind) {
                    "favorites" -> t3k.favorites()
                    "search" -> t3k.search(query)
                    else -> t3k.trending()
                }
                tones.clear(); tones.addAll(list)
                if (list.isEmpty()) message = "Nothing found"
            }.onFailure { message = it.message }
            busy = null
        }
    }

    fun showTone(t: Tone) {
        openTone = t
        toneModels.clear()
        viewModelScope.launch {
            busy = "Loading captures…"
            runCatching { toneModels.addAll(t3k.models(t.id)) }.onFailure { message = it.message }
            busy = null
        }
    }

    fun sendModel(m: T3kModel, makeDefault: Boolean) {
        viewModelScope.launch {
            if (linkState != Link.Wifi) { message = "Connect to the pedal over Wi-Fi first"; return@launch }
            busy = "Downloading ${m.name}…"
            runCatching {
                val bytes = t3k.download(m)
                busy = "Sending to the pedal…"
                val title = openTone?.title ?: "tone"
                val name = (title + " - " + m.name).take(90) + ".nam"
                link.uploadModel(name, bytes, makeDefault)
                message = if (makeDefault) "Now playing: ${m.name}" else "Saved on the pedal: NAM Models/Tone3000"
            }.onFailure { message = it.message }
            busy = null
        }
    }

    override fun onCleared() {
        ble.stopScan(); ble.disconnect(); link.leave()
        super.onCleared()
    }
}
