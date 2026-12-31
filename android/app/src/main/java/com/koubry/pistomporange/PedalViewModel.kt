package com.koubry.pistomporange

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.withContext
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

/** A pedal not heard over Bluetooth for this long is taken off the list (it was switched off or carried away). */
const val FORGET_PEDAL_MS = 15_000L

enum class Screen { Pedals, Board, Gig, Play, Presets, Amps, Settings, Classic }
enum class Link { None, Connecting, Wifi, Bluetooth }

data class Preset(val i: Int, val title: String, val bundle: String = "", val tags: List<String> = emptyList(), val mtime: Long = 0,
                  val plays: Int = 0,
                  /** The Empty preset: always there to start from scratch; never saved over, renamed or in a setlist. */
                  val empty: Boolean = false) {
    /** The bundle's folder name: what tags and setlists are keyed by on the pedal. */
    val key get() = bundle.trimEnd('/').substringAfterLast('/')
}

/** An ordered pick of presets for one gig: the step buttons and Gig mode go through it while it is in use. */
data class Setlist(val name: String, val bundles: List<String>)

/** What a preset zip would add, before it is added: its presets (and which names are taken here)
 *  and its amp models and cabinet files (new here, the same as here, or different under the same name). */
data class ImportPreview(val presets: List<Pair<String, Boolean>>, val files: List<Pair<String, String>>) {
    val clashes get() = presets.count { it.second }
}

data class PedalStatus(
    val name: String = "", val variant: String = "", val wifi: String = "", val ssid: String = "",
    val ip: String = "", val latency: Double = 0.0, val buffer: String = "", val xruns15: Int = 0,
    val xruns: Int = 0, val cpu: Double = 0.0, val temp: Double = 0.0, val board: String = "",
    val interfaceOk: Boolean = false, val interfaceName: String = "", val pending: Boolean = false,
    val pendingLatency: Double? = null, val kernel: String = "", val version: String = "",
    val auto: Boolean = true, val dsp: Double? = null, val band: String = "",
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
            dsp = if (o.isNull("dsp") || !o.has("dsp")) null else o.optDouble("dsp"), band = o.optString("band"),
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
    val updates = Updates(link, app)

    var screen by mutableStateOf(Screen.Pedals)
    var systemOpen by mutableStateOf(false)
    var tempoOpen by mutableStateOf(false)
    /** The quick tour: four screens on what each part of the app is for. */
    var tourOpen by mutableStateOf(false)
    /** Settings sub-page ("wifi", "latency", "playalong", "tone3000", "phone"), and where Back returns to from it. */
    var settingsPage by mutableStateOf<String?>(null)
    var pageFrom: Screen? = null
        private set
    /** The page a page was opened from (Tone match, when it opened Play along); Back returns to it. */
    private var parentPage: String? = null
    /** Board or Gig when Presets was opened from its preset name: picking a preset goes back there. */
    private var presetsFrom: Screen? = null
    var adding by mutableStateOf(false)

    /** Open the effect browser for [target]. */
    fun startAdd(target: AddTarget) {
        addTarget = target; loadPlugins(); adding = true
    }
    var confirmRemove by mutableStateOf<Block?>(null)
    var confirmLane by mutableStateOf<Pair<Block, Int>?>(null)
    var linkState by mutableStateOf(Link.None)
    var status by mutableStateOf(PedalStatus())
    var message by mutableStateOf<String?>(null)
    var busy by mutableStateOf<String?>(null)
    val found = mutableStateListOf<FoundPedal>()
    val presets = mutableStateListOf<Preset>()
    val setlists = mutableStateListOf<Setlist>()
    /** Your own preset order (bundle folder names); presets not in it follow in bank order. */
    val presetOrder = mutableStateListOf<String>()
    var importPreview by mutableStateOf<ImportPreview?>(null)
    /** A preset zip opened from another app before the pedal was connected: added once it is. */
    var pendingImport by mutableStateOf<android.net.Uri?>(null)
    var activeSetlist by mutableStateOf("")
    var currentBundle by mutableStateOf("")
    private var currentIndexState by mutableStateOf(-1)
    /** The preset playing; a change (from here, a footswitch or the pedal) offers the way back for a few seconds. */
    var currentIndex: Int
        get() = currentIndexState
        set(v) {
            val old = currentIndexState
            currentIndexState = v
            if (old >= 0 && v >= 0 && old != v) presets.firstOrNull { it.i == old }?.takeIf { !it.empty }?.let { offerBack(it) }
        }
    /** The preset just left, offered for a few seconds ("Back to Clean Sparkle"): a wrong press on stage is one tap away. */
    /** The pedal hasn't answered for a few seconds (unplugged, out of range): shown, never left to look connected. */
    var pedalQuiet by mutableStateOf(false)
        private set
    private var quietSince = 0L
    var backTo by mutableStateOf<Preset?>(null)
        private set
    private var backJob: Job? = null
    private fun offerBack(p: Preset) {
        backTo = p
        backJob?.cancel()
        backJob = viewModelScope.launch { delay(8000); backTo = null }
    }
    fun goBackToPrevious() {
        val p = backTo ?: return
        backTo = null; backJob?.cancel()
        // the list may have changed since (a preset deleted or renamed): go by its folder, not its old number
        val now = presets.firstOrNull { it.bundle == p.bundle && p.bundle.isNotBlank() } ?: presets.firstOrNull { it.title == p.title }
        if (now == null) { message = "${p.title} isn't on the pedal any more"; return }
        loadPreset(now)
    }
    /** The preset playing is the Empty one: Save makes a new preset. */
    val onEmpty get() = presets.firstOrNull { it.i == currentIndex }?.empty == true
    var config by mutableStateOf<Map<String, String>>(emptyMap())

    // TONE3000
    var deviceCode by mutableStateOf<DeviceCode?>(null)
    var t3kSignedIn by mutableStateOf(t3k.signedIn)
    val tones = mutableStateListOf<Tone>()
    var openTone by mutableStateOf<Tone?>(null)
    val toneModels = mutableStateListOf<T3kModel>()

    private var poller: Job? = null
    private var selectedPedal: FoundPedal? = null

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

    // ---------------------------------------------------------------- navigation
    private val connected get() = linkState == Link.Wifi || linkState == Link.Bluetooth
    /** The screen you land on and Back returns to. */
    val home get() = if (linkState == Link.Bluetooth) Screen.Gig else lastTab()
    /** The tab used last (Board, Gig or Play), where the app opens. */
    private fun lastTab() = when (prefs.lastTab) { "Gig" -> Screen.Gig; "Play" -> Screen.Play; else -> Screen.Board }

    fun linkStateWifi() = linkState == Link.Wifi

    /** What is on screen given the link: disconnected shows Connect (or Settings), Bluetooth only has Gig and Settings. */
    fun visibleScreen(): Screen = when {
        !connected && screen == Screen.Settings -> Screen.Settings
        !connected -> Screen.Pedals
        linkState == Link.Bluetooth && screen !in setOf(Screen.Gig, Screen.Settings) -> Screen.Gig
        else -> screen
    }

    fun go(s: Screen) {
        // Settings from the bar opens its list, also from a page that another tab opened (that page belongs there)
        if (s == Screen.Settings && (screen != Screen.Settings || pageFrom != null)) settingsPage = null
        parentPage = null
        presetsFrom = if (s == Screen.Presets && (screen == Screen.Board || screen == Screen.Gig)) screen else null
        screen = s
        if (s == Screen.Board || s == Screen.Gig || s == Screen.Play) prefs.lastTab = s.name
        pageFrom = null
        if (s == Screen.Settings && linkState == Link.Wifi) loadConfig()
    }

    /** Open a settings page directly, e.g. Play along from the Gig screen; Back returns there. */
    fun openPage(page: String) {
        // from another page (Tone match to Play along): Back returns to that page, and the tab it came from stays
        parentPage = if (screen == Screen.Settings && settingsPage != null && settingsPage != page) settingsPage else null
        if (parentPage == null) pageFrom = if (screen != Screen.Settings) screen else null
        screen = Screen.Settings
        settingsPage = page
        if (linkState == Link.Wifi) { loadConfig(); loadBtAudio(); if (page == "wifi") loadHomeNets() }
    }

    /**
     * System Back, one rule for the whole app: close what's on top (tuner, status sheet), then step back
     * inside the screen (tone details, the selected block), then go home. Returns false at home.
     */
    fun back(): Boolean {
        if (tourOpen) { tourOpen = false; return true }
        if (tunerOpen) { openTuner(false); return true }
        if (systemOpen) { systemOpen = false; return true }
        if (tempoOpen) { tempoOpen = false; return true }
        val s = visibleScreen()
        when {
            s == Screen.Settings && settingsPage != null && parentPage != null -> {
                settingsPage = parentPage; parentPage = null
                return true
            }
            s == Screen.Settings && settingsPage != null -> {
                settingsPage = null
                pageFrom?.let { screen = it; pageFrom = null }
                return true
            }
            s == Screen.Board && selected != null -> { select(null); return true }
            s == Screen.Classic -> { screen = Screen.Settings; return true }
            s == Screen.Amps && openTone != null -> { openTone = null; return true }
            // Tones lives in the Presets tab: Back goes to Presets, then home
            s == Screen.Amps && connected -> { go(Screen.Presets); return true }
            s == Screen.Presets && presetsFrom != null -> { go(presetsFrom!!); return true }
            s == Screen.Settings && !connected -> { screen = Screen.Pedals; return true }
            connected && s != home -> { screen = home; return true }
        }
        return false
    }

    // ---------------------------------------------------------------- discovery
    private var pruner: Job? = null

    fun startScan() {
        runCatching { phoneWifiName(getApplication())?.takeIf { !it.startsWith("piStomp", true) }?.let { prefs.lastPhoneWifi = it } }
        finder.start()
        if (!ble.available) return
        ble.startScan { p ->
            viewModelScope.launch {
                val i = found.indexOfFirst { it.address == p.address }
                if (i >= 0) found[i] = p else found.add(p)
            }
        }
        // A pedal that was switched off stops advertising: drop it once it hasn't been heard for a while.
        pruner?.cancel()
        pruner = viewModelScope.launch {
            while (isActive) {
                delay(3000)
                val cutoff = System.currentTimeMillis() - FORGET_PEDAL_MS
                found.removeAll { it.seen < cutoff && it.address != ble.connectedAddress }
            }
        }
    }

    fun stopScan() { ble.stopScan(); pruner?.cancel(); finder.stop() }

    /** Pedals on the phone's own Wi-Fi (they announce themselves): name to address. */
    var lanPedals by mutableStateOf<List<Pair<String, String>>>(emptyList())
    private val finder = PedalFinder(app) { l -> viewModelScope.launch { lanPedals = l } }

    // ---------------------------------------------------------------- connecting
    /** Wi-Fi via the SSID read over Bluetooth (falls back to the advertised name). */
    fun connectWifi(p: FoundPedal?) {
        selectedPedal = p
        linkState = Link.Connecting
        busy = "Joining the pedal's Wi-Fi…"
        viewModelScope.launch {
            var ssid: String? = p?.name?.takeIf { it.startsWith("piStomp") }
            if (p != null && ble.connect(p.address)) {
                ble.read(PedalBle.STATUS)?.let { t ->
                    runCatching { JSONObject(t) }.getOrNull()?.let { o ->
                        status = PedalStatus.fromBle(o)
                        pairForWifi(o)?.let { w -> ssid = w.optString("s").ifBlank { ssid } }
                        if (o.optString("w") == "off") {
                            if (!ble.bonded()) { notPaired(); linkState = Link.None; busy = null; return@launch }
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

    /**
     * Pair with the pedal if it's in its pairing window (or already paired) and take its hotspot password, so
     * the phone always has the current one. Returns {s, p, m} or null.
     */
    private suspend fun pairForWifi(status: JSONObject): JSONObject? {
        if (!ble.bonded() && !status.optBoolean("pw")) return null
        if (!ble.bonded()) busy = "Pairing with the pedal…"
        val w = ble.readWifi() ?: return null
        w.optString("p").takeIf { it.length >= 8 }?.let { prefs.hotspotPassword = it }
        prefs.setPedalKey(status.optString("n"), w.optString("k"))
        return w
    }

    private fun notPaired() {
        message = "Not paired. Power-cycle the pedal, then connect within 3 minutes."
    }

    fun connectAddress(address: String) {
        prefs.manualAddress = address
        link.useAddress(address)
        linkState = Link.Connecting
        viewModelScope.launch { onConnected() }
    }

    /** Stage mode: Bluetooth only (Wi-Fi may be off on the pedal). */
    fun connectBluetooth(p: FoundPedal) {
        selectedPedal = p
        linkState = Link.Connecting
        busy = "Connecting over Bluetooth…"
        viewModelScope.launch {
            if (!ble.connect(p.address)) { busy = null; linkState = Link.None; message = "Bluetooth connection failed"; return@launch }
            ble.read(PedalBle.STATUS)?.let { t -> runCatching { JSONObject(t) }.getOrNull()?.let { pairForWifi(it) } }
            if (!ble.bonded()) notPaired()
            linkState = Link.Bluetooth
            busy = null
            refreshBlePresets()
            ble.read(PedalBle.STATUS)?.let { t -> runCatching { status = PedalStatus.fromBle(JSONObject(t)) } }
            screen = Screen.Gig
        }
    }

    var demo by mutableStateOf(false)

    /** Demo mode: the whole app against a pretend pedal. [poll] off for screenshots. */
    fun startDemo(poll: Boolean = true, pedal: DemoPedal = DemoPedal()) {
        link.leave()
        link.demo = pedal
        demo = true
        viewModelScope.launch {
            runCatching { refreshStatus(); refreshPresets(); refreshScenes(); refreshBoard(); loadBtAudio(); loadMetronome() }
            quietChecked = 0L; checkUpdatesQuietly()
            linkState = Link.Wifi
            screen = Screen.Board
            if (poll) startPolling()
        }
    }

    fun openAfterDemo(screenName: String?, block: String?, tunerOn: Boolean = false, page: String? = null, tempo: Boolean = false) {
        viewModelScope.launch {
            while (linkState != Link.Wifi) delay(50)
            if (tunerOn) openTuner(true)
            screenName?.let { n -> Screen.entries.firstOrNull { it.name.equals(n, true) }?.let { screen = it } }
            if (screen == Screen.Settings) loadConfig()
            page?.let { settingsPage = it }
            if (tempo) tempoOpen = true
            block?.let { select(it) }
        }
    }

    private suspend fun onConnected() {
        busy = "Talking to the pedal…"
        for (attempt in 1..10) {
            val r = runCatching { refreshStatus(); useKey(); refreshPresets() }
            if (r.exceptionOrNull() is NoKey) {
                busy = null
                linkState = Link.None
                link.leave()
                message = r.exceptionOrNull()?.message
                return
            }
            if (r.isSuccess) {
                linkState = Link.Wifi
                busy = null
                screen = lastTab()
                if (!prefs.toured) { prefs.toured = true; tourOpen = true }
                startPolling()
                pendingImport?.let { screen = Screen.Presets; importPresets(getApplication(), it) }
                if (!demo) sendHeldModels()
                return
            }
            delay(1500)
        }
        busy = null
        linkState = Link.None
        message = "On the pedal's Wi-Fi, no answer yet. Still starting?"
    }

    /**
     * The pedal's API key: what this phone already has for it, refreshed from the pedal when we're on its own
     * hotspot (the pedal only hands it out there), so the phone can reach it on other networks later.
     */
    private suspend fun useKey() {
        val name = status.name
        link.key = prefs.pedalKey(name)
        runCatching { JSONObject(link.getJson("/api/token")).optString("token") }.getOrNull()
            ?.takeIf { it.isNotBlank() }?.let { prefs.setPedalKey(name, it); link.key = it }
    }

    /** Lets the MOD editor and file manager answer this phone (off the hotspot they only answer phones with the key). */
    suspend fun openWeb() {
        runCatching { link.post("/api/web/allow", ByteArray(0)) }
    }

    /** A new pedal key: every other phone has to connect once through the pedal's Wi-Fi or Bluetooth again. */
    fun renewKey() = viewModelScope.launch {
        runCatching { link.post("/api/token/new", ByteArray(0)).optString("token") }
            .onSuccess { if (it.isNotBlank()) { prefs.setPedalKey(status.name, it); link.key = it; message = "Other phones are signed out" } }
            .onFailure { message = it.message ?: "Could not reach the pedal" }
    }

    fun disconnect() {
        demo = false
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
                if (n % 2 == 0) runCatching { refreshStatus() }
                    .onSuccess { quietSince = 0L; pedalQuiet = false }
                    .onFailure { if (quietSince == 0L) quietSince = System.currentTimeMillis()
                        pedalQuiet = System.currentTimeMillis() - quietSince > 6000 }
                if ((screen == Screen.Board || screen == Screen.Gig) && boardCalls == 0) runCatching { refreshBoard() }
                if (n % 6 == 0) runCatching { refreshPresets(); refreshScenes() }.onFailure {
                    // The pedal got a new key from another phone: this one has to meet it again.
                    if (it is NoKey) { message = it.message; disconnect() }
                }
                if (n % 6 == 3) { loadBtAudio(poll = true); loadMetronome() }
                if (screen == Screen.Gig || screen == Screen.Play || settingsPage == "looper") loadLooper()
                if (screen == Screen.Gig || screen == Screen.Play || settingsPage == "jam") loadJam()
                if (settingsPage == "tonematch" || (screen == Screen.Play && n % 2 == 0)) loadToneMatch()
                n++
                delay(1000)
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
            a?.optJSONObject(i)?.let { p ->
                val t = p.optJSONArray("tags")
                Preset(p.optInt("i"), p.optString("title"), p.optString("bundle"),
                    (0 until (t?.length() ?: 0)).map { t!!.optString(it) }, p.optLong("mtime"), p.optInt("plays"), p.optBoolean("empty"))
            }
        }
        currentBundle = o.optString("current")
        currentIndex = list.firstOrNull { it.bundle == currentBundle }?.i ?: -1
        if (list != presets.toList()) { presets.clear(); presets.addAll(list) }
        val sl = o.optJSONArray("setlists")
        val lists = (0 until (sl?.length() ?: 0)).mapNotNull { i ->
            sl?.optJSONObject(i)?.let { s -> val b = s.optJSONArray("bundles"); Setlist(s.optString("name"), (0 until (b?.length() ?: 0)).map { b!!.optString(it) }) }
        }
        if (lists != setlists.toList()) { setlists.clear(); setlists.addAll(lists) }
        activeSetlist = o.optString("active")
        val ord = o.optJSONArray("order")
        val ol = (0 until (ord?.length() ?: 0)).map { ord!!.optString(it) }
        if (ol != presetOrder.toList()) { presetOrder.clear(); presetOrder.addAll(ol) }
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

    var pendingPreset by mutableStateOf<Preset?>(null)

    /** Switching presets with unsaved edits asks first (Board/Presets); Gig switches straight away. */
    fun loadPreset(p: Preset, force: Boolean = false) {
        if (boardEdited && !force && screen != Screen.Gig) { pendingPreset = p; return }
        pendingPreset = null
        currentIndex = p.i
        selected = null; detail = null; autoSelected = false; undo.clear(); redo.clear()
        command("load:${p.i}")
        presetsFrom?.let { if (screen == Screen.Presets) { screen = it; presetsFrom = null } }
    }

    fun stageMode(on: Boolean) {
        val p = selectedPedal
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
                // Every pedal leaves the factory with the same public hotspot password. The first phone that connects
                // gives it a strong one and keeps it (paired phones read it over Bluetooth; Settings, Hotspot
                // password shows it). Headless pedals have no screen to show a made-up one on.
                if (config["PSO_AP_PSK_DEFAULT"] == "1" && !demo && !securing) {
                    securing = true
                    val psk = strongPassword()
                    link.post("/api/config", JSONObject(mapOf("PSO_AP_PSK" to psk)).toString().toByteArray(), "application/json")
                    prefs.hotspotPassword = psk
                    config = config + ("PSO_AP_PSK_DEFAULT" to "")
                    message = "New hotspot password set (Settings, Hotspot password). Tap the pedal to reconnect."
                }
                // The pedal's 5 GHz hotspot needs the Wi-Fi country; a new pedal takes the phone's (no Wi-Fi
                // restart, used from the pedal's next start).
                if (config["PSO_COUNTRY"] == "" && !demo) phoneCountry()?.let { cc ->
                    link.post("/api/config", JSONObject(mapOf("PSO_COUNTRY" to cc)).toString().toByteArray(), "application/json")
                    config = config + ("PSO_COUNTRY" to cc)
                }
            }
        }
    }

    private var securing = false

    /** A network the pedal can hear (for joining home Wi-Fi). */
    data class WifiNet(val ssid: String, val signal: Int, val secure: Boolean, val band: String)
    var wifiNets by mutableStateOf<List<WifiNet>?>(null)
    var wifiScanning by mutableStateOf(false)

    fun scanWifi() {
        if (wifiScanning) return
        wifiScanning = true
        viewModelScope.launch {
            runCatching {
                val a = JSONObject(link.getJson("/api/wifi/scan", 40000)).optJSONArray("networks") ?: JSONArray()
                (0 until a.length()).mapNotNull { a.optJSONObject(it) }.map {
                    WifiNet(it.optString("ssid"), it.optInt("signal"), it.optBoolean("secure"), it.optString("band"))
                }
            }.onSuccess { wifiNets = it }.onFailure { message = "The pedal couldn't look for networks: ${it.message}" }
            wifiScanning = false
        }
    }

    /** The networks the pedal joins, first one tried first (names only: passwords stay on the pedal). */
    val homeNets = mutableStateListOf<String>()
    var joinResult by mutableStateOf("")

    fun loadHomeNets() = viewModelScope.launch {
        runCatching { JSONObject(link.getJson("/api/wifi/home")) }.onSuccess { o ->
            val a = o.optJSONArray("networks")
            homeNets.clear(); homeNets.addAll((0 until (a?.length() ?: 0)).map { a!!.optString(it) })
            joinResult = o.optString("join")
        }
    }

    // ---------------------------------------------------------------- MIDI foot controllers
    var midi by mutableStateOf<MidiState?>(null)

    suspend fun loadMidi() {
        runCatching { midi = MidiState.from(JSONObject(link.getJson("/api/midi"))) }
    }

    fun midiCall(path: String, body: JSONObject = JSONObject(), ok: String? = null) = viewModelScope.launch {
        runCatching { midi = MidiState.from(link.post("/api/midi/$path", body.toString().toByteArray(), "application/json")) }
            .onSuccess { ok?.let { message = it } }
            .onFailure { message = it.message ?: "The pedal refused that" }
    }

    /** Listens for the next message; what was heard before is dropped at once, so it never shows as the new one. */
    fun midiLearn() { midi = midi?.copy(learning = true, learned = null); midiCall("learn", JSONObject().put("seconds", 20)) }
    fun midiStopLearning() = midiCall("learn/stop")
    fun midiScan() = midiCall("scan", JSONObject().put("seconds", 10))
    fun midiConnect(b: MidiBt) = midiCall("connect", JSONObject().put("address", b.address).put("name", b.name), "Connecting to ${b.name}")
    fun midiForget(b: MidiBt) = midiCall("forget", JSONObject().put("address", b.address))

    /** All mappings at once (merge: only those for the same switches change, as the controller setup does). */
    fun midiSave(maps: List<MidiMap>, merge: Boolean = false, ok: String? = "Saved") =
        midiCall("mappings", JSONObject().put("mappings", JSONArray(maps.map { it.json() })).put("merge", merge), ok)

    suspend fun blockControls(id: String): BlockDetail? =
        runCatching { BlockDetail.from(JSONObject(link.getJson("/api/block?id=" + enc(id)))) }.getOrNull()

    /** The phone's Wi-Fi name, or the last one it was on before it joined the pedal. */
    fun phoneWifi(): String = runCatching { phoneWifiName(getApplication()) }.getOrNull()
        ?.takeIf { !it.startsWith("piStomp", true) } ?: prefs.lastPhoneWifi

    fun addHomeNet(ssid: String, psk: String) = viewModelScope.launch {
        runCatching { link.post("/api/wifi/home", JSONObject().put("op", "add").put("ssid", ssid).put("psk", psk).toString().toByteArray(), "application/json") }
            .onSuccess {
                prefs.homeWifiSent = ssid
                message = "Saved. Trying $ssid; the hotspot returns if it fails."
            }
            .onFailure { message = it.message }
    }

    fun forgetHomeNet(ssid: String) = viewModelScope.launch {
        runCatching { link.post("/api/wifi/home", JSONObject().put("op", "remove").put("ssid", ssid).put("join", false).toString().toByteArray(), "application/json") }
            .onSuccess { homeNets.remove(ssid) }.onFailure { message = it.message }
    }

    /** Hands a home network to a pedal over Bluetooth (this phone stays on its own Wi-Fi), waits for it
     *  to join, then connects to it there. */
    fun sendHomeWifi(p: FoundPedal, ssid: String, psk: String) = viewModelScope.launch {
        if (demo) { message = "The demo pedal joined $ssid"; return@launch }
        busy = "Sending $ssid to ${p.name}…"
        if (!ble.connect(p.address)) { busy = null; message = "Bluetooth connection failed"; return@launch }
        val st = ble.read(PedalBle.STATUS)?.let { runCatching { JSONObject(it) }.getOrNull() }
        if (st != null) pairForWifi(st)
        if (!ble.bonded()) { busy = null; notPaired(); ble.disconnect(); return@launch }
        if (!ble.sendHomeWifi(ssid, psk)) { busy = null; message = "The pedal didn't take it. Check the name and password."; ble.disconnect(); return@launch }
        prefs.homeWifiSent = ssid
        busy = "${p.name} is joining $ssid…"
        delay(4000)
        var o: JSONObject? = null
        for (i in 1..30) {
            o = ble.read(PedalBle.STATUS)?.let { runCatching { JSONObject(it) }.getOrNull() }
            val j = o?.optString("j").orEmpty()
            if (j.isNotEmpty() && (j.startsWith("Couldn't") || (o?.optString("w") == "client" && o.optString("ip").isNotBlank()))) break
            delay(2500)
        }
        busy = null
        val j = o?.optString("j").orEmpty()
        if (o?.optString("w") == "client" && o.optString("ip").isNotBlank()) {
            message = j.ifBlank { "Joined $ssid" }
            if (phoneWifi() == ssid) { link.useAddress(o.optString("ip")); linkState = Link.Connecting; onConnected() }
        } else message = j.ifBlank { "No answer yet. The hotspot returns if it can't join." }
    }

    /** The Wi-Fi code on a router's sticker or another phone's share screen, read by Google Play services. */
    fun scanWifiCode(ctx: android.content.Context, onCode: (String, String) -> Unit) {
        val opts = com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions.Builder()
            .setBarcodeFormats(com.google.mlkit.vision.barcode.common.Barcode.FORMAT_QR_CODE).build()
        com.google.mlkit.vision.codescanner.GmsBarcodeScanning.getClient(ctx, opts).startScan()
            .addOnSuccessListener { b ->
                val w = b.wifi
                val pair = if (w?.ssid != null) w.ssid!! to (w.password ?: "") else WifiCode.parse(b.rawValue ?: "")
                if (pair == null) message = "That code isn't a Wi-Fi code" else onCode(pair.first, pair.second)
            }
            .addOnFailureListener { message = "The code scanner needs Google Play services: ${it.message}" }
    }

    private fun phoneCountry(): String? {
        val tm = getApplication<Application>().getSystemService(android.telephony.TelephonyManager::class.java)
        val cc = listOfNotNull(runCatching { tm?.networkCountryIso }.getOrNull(), runCatching { tm?.simCountryIso }.getOrNull(),
            java.util.Locale.getDefault().country).map { it.uppercase() }.firstOrNull { it.matches(Regex("[A-Z]{2}")) }
        return cc
    }

    fun saveConfig(updates: Map<String, String>) {
        viewModelScope.launch {
            runCatching {
                link.post("/api/config", JSONObject(updates).toString().toByteArray(), "application/json")
                message = if (updates.keys.any { it.startsWith("PSO_AP") || it.startsWith("PSO_CLIENT") || it == "PSO_WIFI_MODE" })
                    "Saved. Wi-Fi restarting." else "Saved. Applies at the next audio start."
                updates["PSO_AP_PSK"]?.takeIf { it.length >= 8 }?.let { prefs.hotspotPassword = it }
                loadConfig()
            }.onFailure { message = it.message }
        }
    }

    fun power(action: String) {
        viewModelScope.launch {
            runCatching { link.post("/api/power?action=$action", ByteArray(0)) }
            val gone = selectedPedal?.address
            disconnect()
            if (gone != null) found.removeAll { it.address == gone }  // it shows up again once it's back
            message = if (action == "reboot") "Rebooting (about 40 s)" else "Shutting down. Unplug when the LED stops blinking."
        }
    }

    // ---------------------------------------------------------------- TONE3000
    /** Sign-in waits in the app; nothing opens until the user taps "Open tone3000.com", and Cancel stops it. */
    var t3kWaiting by mutableStateOf(false)
    private var t3kJob: Job? = null

    fun t3kConnect() {
        t3kJob?.cancel()
        t3kWaiting = false
        t3kJob = viewModelScope.launch {
            busy = "Asking TONE3000 for a sign-in code…"
            runCatching {
                val dc = t3k.startDeviceFlow()
                busy = null
                deviceCode = dc
                val err = t3k.waitForApproval(dc)
                deviceCode = null; t3kWaiting = false
                if (err == null) { t3kSignedIn = true; message = "TONE3000 connected" } else message = err
            }.onFailure { e ->
                busy = null; deviceCode = null; t3kWaiting = false
                if (e !is kotlinx.coroutines.CancellationException) message = "TONE3000: ${e.message}"
            }
        }
    }

    fun t3kOpen(openBrowser: (String) -> Unit) {
        deviceCode?.let { openBrowser(it.verifyUrlComplete); t3kWaiting = true }
    }

    fun t3kCancel() { t3kJob?.cancel(); deviceCode = null; t3kWaiting = false; busy = null }

    fun t3kSignOut() { t3k.signOut(); t3kSignedIn = false; tones.clear() }

    /** Amps, pedals, cab IRs…; and which list: "trending", "newest" or "favorites". */
    var toneGroup by mutableStateOf(ToneGroup.Amps)
    var toneSort by mutableStateOf("trending")

    /** Capture size to look for ("" any, or standard, lite, feather, nano): smaller ones leave the pedal more room. */
    var toneSize by mutableStateOf("")
    /** NAM captures or AIDA-X models, for every group but cab IRs. */
    var toneFormat by mutableStateOf("nam")
    private val formatNow get() = if (toneGroup.format == "ir") "ir" else toneFormat
    var toneMore by mutableStateOf(false)
    var tonesLoadingMore by mutableStateOf(false)
    private var tonePage = 1
    private var toneQuery = ""
    /** The list's scroll place and search text live here, so opening a tone and coming back keeps both. */
    val toneList = androidx.compose.foundation.lazy.LazyListState()
    var toneSearch by mutableStateOf("")

    fun loadTones(query: String = "") {
        val group = toneGroup; val sort = toneSort; val format = formatNow; val size = if (format == "nam") toneSize else ""
        toneQuery = query; tonePage = 1
        viewModelScope.launch {
            busy = "Loading tones…"
            runCatching {
                val (list, more) = if (sort == "favorites") t3k.favorites(group, format).filter {
                    (query.isBlank() || it.title.contains(query, true)) && (size.isBlank() || it.sizes.isEmpty() || size in it.sizes)
                } to false else t3k.browse(group, sort, query, 1, size, format)
                tones.clear(); tones.addAll(list)
                toneList.scrollToItem(0)
                toneMore = more
                if (list.isEmpty() && !more) message = "Nothing found"
            }.onFailure { message = it.message }
            busy = null
        }
    }

    /** The next page of the same list, added below what is shown. */
    fun moreTones() {
        if (tonesLoadingMore || !toneMore) return
        val group = toneGroup; val sort = toneSort; val format = formatNow; val size = if (format == "nam") toneSize else ""
        val page = tonePage + 1
        tonesLoadingMore = true
        viewModelScope.launch {
            runCatching { t3k.browse(group, sort, toneQuery, page, size, format) }
                .onSuccess { (list, more) ->
                    tonePage = page
                    val have = tones.map { it.id }.toSet()
                    tones.addAll(list.filter { it.id !in have })
                    toneMore = more
                }.onFailure { message = it.message }
            tonesLoadingMore = false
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

    /** Favorite on TONE3000 (also shown in Favorites here). */
    fun toggleFavorite(t: Tone) {
        val on = !t.favorite
        val updated = t.copy(favorite = on, favorites = if (t.favorites >= 0) t.favorites + if (on) 1 else -1 else t.favorites)
        if (openTone?.id == t.id) openTone = updated
        tones.indexOfFirst { it.id == t.id }.takeIf { it >= 0 }?.let { tones[it] = updated }
        viewModelScope.launch {
            runCatching { t3k.setFavorite(t.id, on) }.onFailure {
                message = it.message
                if (openTone?.id == t.id) openTone = t
                tones.indexOfFirst { x -> x.id == t.id }.takeIf { i -> i >= 0 }?.let { i -> tones[i] = t }
            }
        }
    }

    /** A TONE3000 picture, null until it has loaded (or when it can't). */
    /** Off only in the screen tests, which have no internet. TONE3000 is real in demo mode too, pictures included. */
    var loadImages = true
    suspend fun toneImage(url: String, px: Int) = if (!loadImages) null else t3k.image(url, px)
    fun cachedToneImage(url: String, px: Int) = if (!loadImages) null else t3k.cachedImage(url, px)
    fun toneImageError(url: String): String? = t3k.imageErrors[url]

    /**
     * A capture or IR being tried from TONE3000: it plays in [block] instead of [before] (null when the block was
     * added or swapped in for it). Stop puts things back: the old file, or the added block goes; blocks the trial
     * turned [off] come back on and those it turned [on] go off again. A swapped-in block stays ([swapped] names
     * what it replaced): loading the preset again brings that back.
     */
    data class Trial(val model: T3kModel, val block: String, val blockName: String, val uri: String, val before: String?,
                     val added: Boolean = false, val swapped: String? = null,
                     val off: List<String> = emptyList(), val on: List<String> = emptyList())
    var trial by mutableStateOf<Trial?>(null)
        private set
    /** A capture waiting for the player to pick where it plays (the ways [TonePlan] found). */
    data class TonePick(val model: T3kModel, val plan: TonePlan, val path: String)
    var tonePick by mutableStateOf<TonePick?>(null)
    /** TONE3000 files already on the pedal this session (model id → path there), so playing one again is instant. */
    private val onPedal = HashMap<Long, String>()

    /** The file name a TONE3000 download gets: NAM captures .nam, AIDA-X models .json (or their own .aidax), IRs .wav. */
    internal fun t3kFileName(title: String, m: T3kModel, format: String): String {
        val base = (title + " - " + m.name.removeSuffix(".wav").removeSuffix(".nam").removeSuffix(".json").removeSuffix(".aidax")).take(90)
        return base + when {
            format == "ir" -> ".wav"
            format == "aida-x" -> if (m.name.endsWith(".aidax", true) || m.url.substringBefore('?').endsWith(".aidax", true)) ".aidax" else ".json"
            else -> ".nam"
        }
    }

    /** Downloads [m] once and stores it on the pedal; its path there. */
    private suspend fun toPedal(m: T3kModel, format: String): String {
        onPedal[m.id]?.let { return it }
        busy = "Downloading ${m.name}…"
        val bytes = t3k.download(m)
        busy = "Sending to the pedal…"
        val path = saveOnPedal(t3kFileName(openTone?.title ?: "tone", m, format), bytes)
        if (path.isBlank()) throw Exception("The pedal didn't keep the file. Try again.")
        onPedal[m.id] = path
        return path
    }

    private suspend fun effectList(): List<PluginEntry> {
        if (plugins.isNotEmpty()) return plugins.toList()
        val a = org.json.JSONArray(link.getJson("/api/plugins", 90000))
        return (0 until a.length()).mapNotNull { i -> a.optJSONObject(i)?.let(PluginEntry::from) }.also { if (it.isNotEmpty()) { plugins.clear(); plugins.addAll(it) } }
    }

    /**
     * "Play it now": the capture goes where it belongs on this preset (see [planTone]): straight into the right
     * block when there is one, else the player picks a way (add a NAM block, swap an amp sim, turn a cab off).
     * Stop puts back what was there; Keep leaves it in.
     */
    fun playModel(m: T3kModel) {
        viewModelScope.launch {
            if (linkState != Link.Wifi) { message = "Connect to the pedal over Wi-Fi first"; return@launch }
            val tone = openTone ?: return@launch
            runCatching {
                val path = toPedal(m, tone.format)
                refreshBoard()
                val kind = ToneKind.of(tone.format, tone.gear)
                val plan = planTone(kind, blocks.toList(), effectList())
                    ?: throw Exception("Saved on the pedal. This pedal has no ${if (tone.isIr) "cab IR loader" else "NAM"} effect to play it in")
                // Trying one after another: the block the last one went into is the place for the next of its kind.
                val tb = trial?.let { t -> blocks.firstOrNull { it.id == t.block } }
                val same = tb != null && (plan.ways.any { it.into == tb.id } ||
                    (tb.role != null && tb.role == kind.blockRole))
                when {
                    same -> playIn(m, path, ToneWay("", "", into = tb!!.id))
                    plan.direct -> playIn(m, path, plan.ways[0])
                    else -> tonePick = TonePick(m, plan, path)
                }
                if (plan.note.isNotBlank() && tonePick == null) message = plan.note
            }.onFailure { message = it.message }
            busy = null
        }
    }

    /** The way the player picked in the sheet. */
    fun pickWay(w: ToneWay) {
        val p = tonePick ?: return
        tonePick = null
        viewModelScope.launch {
            runCatching { playIn(p.model, p.path, w) }.onFailure { message = it.message }
            busy = null
            if (p.plan.note.isNotBlank()) message = p.plan.note
        }
    }

    private suspend fun bypassNow(id: String, off: Boolean) {
        link.post("/api/board/bypass", JSONObject().put("id", id).put("on", if (off) 1 else 0).toString().toByteArray(), "application/json")
    }

    /** Makes the board changes of [w], then loads the file on the pedal at [path] into its block. */
    internal suspend fun playIn(m: T3kModel, path: String, w: ToneWay) {
        busy = "Loading ${m.name}…"
        w.on.forEach { bypassNow(it, false) }
        w.off.forEach { bypassNow(it, true) }
        val swappedName = w.replace?.let { id -> blocks.firstOrNull { it.id == id }?.name }
        val id = when {
            w.replace != null -> link.post("/api/board/replace", JSONObject().put("id", w.replace).put("uri", w.add!!.uri)
                .apply { w.add.role?.let { put("role", it) } }.toString().toByteArray(), "application/json", 45000).getString("id")
            w.add != null -> link.post("/api/board/add", JSONObject().put("uri", w.add.uri).apply {
                w.add.role?.let { put("role", it) }
                if (w.add.before != null) put("before", w.add.before) else put("after", w.add.after ?: "input")
            }.toString().toByteArray(), "application/json", 45000).getString("id")
            else -> w.into ?: throw Exception("Nowhere to play it")
        }
        val d = BlockDetail.from(JSONObject(link.getJson("/api/block?id=" + java.net.URLEncoder.encode(id, "UTF-8"))))
        val f = d.files.firstOrNull() ?: throw Exception("Saved on the pedal. ${d.name} takes no file")
        link.post("/api/board/file", JSONObject().put("id", id).put("uri", f.uri).put("path", path).toString().toByteArray(),
            "application/json", 45000)
        // Trying one capture after another in the same block: Stop still goes back to how it was before the first.
        val prev = trial?.takeIf { it.block == id }
        trial = if (prev != null) prev.copy(model = m, off = (prev.off + w.off).distinct(), on = (prev.on + w.on).distinct())
            else Trial(m, id, d.name, f.uri, if (w.add != null || w.replace != null) null else f.value,
                added = w.add != null && w.replace == null, swapped = swappedName, off = w.off, on = w.on)
        busy = null
        runCatching { refreshBoard() }
    }

    /** Puts a file that is on the pedal into the place [planTone] picks without asking (the screen tests use it). */
    internal suspend fun playFile(m: T3kModel, path: String, ir: Boolean) {
        val plan = planTone(if (ir) ToneKind.Cab else ToneKind.Amp, blocks.toList(), effectList()) ?: throw Exception("Nowhere to play it")
        playIn(m, path, plan.ways[0])
    }

    /** Back to how the preset was before trying captures. */
    fun stopTrial() {
        val t = trial ?: return
        trial = null
        viewModelScope.launch {
            runCatching {
                when {
                    t.added -> link.post("/api/board/remove", JSONObject().put("id", t.block).toString().toByteArray(), "application/json", 30000)
                    t.before != null -> link.post("/api/board/file", JSONObject().put("id", t.block).put("uri", t.uri).put("path", t.before)
                        .toString().toByteArray(), "application/json", 45000)
                }
                t.off.forEach { bypassNow(it, false) }
                t.on.forEach { bypassNow(it, true) }
            }.onFailure { message = it.message }
            message = when {
                t.swapped != null -> "${t.blockName} stays in place of ${t.swapped} until you load the preset again"
                t.added -> "Back to how the preset was"
                else -> "Back to your ${if (t.blockName.isBlank()) "amp" else t.blockName}"
            }
            runCatching { refreshBoard() }
        }
    }

    /** The capture you're trying stays in; saving the preset keeps it there. */
    fun keepTrial() {
        val t = trial ?: return
        trial = null
        message = "Kept ${t.model.name}. Save the preset to keep it"
    }

    // ---------------------------------------------------------------- updates (no reflashing)
    var available by mutableStateOf<Available?>(null)
        private set
    var pedalUpdate by mutableStateOf<PedalUpdate?>(null)
        private set
    var updateError by mutableStateOf<String?>(null)
        private set

    /** What GitHub has (over the phone's internet) and where the pedal is (over its own network). */
    /** "App build 31 is ready", shown once per new build when the app starts or meets the pedal. */
    var updateNotice by mutableStateOf<String?>(null)
    private var quietChecked = 0L

    fun checkUpdatesQuietly() {
        if (demo || System.currentTimeMillis() - quietChecked < 30 * 60_000L) return
        quietChecked = System.currentTimeMillis()
        viewModelScope.launch {
            val a = runCatching { updates.available() }.getOrNull() ?: return@launch
            available = a
            val pedal = if (linkState == Link.Wifi) runCatching { PedalUpdate.from(JSONObject(link.getJson("/api/update"))) }.getOrNull() else null
            pedal?.let { pedalUpdate = it }
            if (linkState == Link.Wifi) runCatching { system = SystemStatus.from(JSONObject(link.getJson("/api/system", 40000))) }
            val appNew = a.appRun > BuildConfig.VERSION_CODE
            val pedalNew = pedal != null && pedal.run in 1 until a.pedalRun
            val sys = systemOffer()?.takeIf { system?.ab == true }
            val key = "${if (appNew) a.appRun else 0}/${if (pedalNew) a.pedalRun else 0}/${sys?.run ?: 0}"
            if ((appNew || pedalNew || sys != null) && key != prefs.updateSeen) updateNotice = when {
                appNew && (pedalNew || sys != null) -> "New app and pedal software are ready"
                appNew -> "A new app is ready (build ${a.appRun})"
                sys != null -> "A new pedal system is ready (${sys.version})"
                else -> "New pedal software is ready (build ${a.pedalRun})"
            }.also { prefs.updateSeen = key }
        }
    }

    fun checkUpdates() {
        viewModelScope.launch {
            updateError = null
            if (linkState == Link.Wifi && !demo) runCatching { pedalUpdate = PedalUpdate.from(JSONObject(link.getJson("/api/update"))) }
            if (linkState == Link.Wifi || demo) { refreshSystem(); refreshToneMap(fresh = true) }
            if (demo) {
                available = Available(appRun = BuildConfig.VERSION_CODE, systems = mapOf("rt" to SystemOffer(72, "v0.2.72", 412_000_000L)))
                return@launch
            }
            runCatching { available = updates.available() }.onFailure { updateError = "Couldn't reach GitHub: ${it.message}" }
        }
    }

    /** The phone downloads the pedal update, checks it, and sends it to the pedal, which installs it and checks itself. */
    fun updatePedal() {
        val a = available ?: return
        viewModelScope.launch {
            runCatching {
                busy = "Downloading the pedal update…"
                val bytes = updates.pedalUpdate(a)
                busy = "Sending it to the pedal…"
                val sig = if (a.pedalSig.isNotBlank()) "&sig=" + java.net.URLEncoder.encode(a.pedalSig, "UTF-8") else ""
                link.post("/api/update?sha256=${a.pedalSha}$sig", bytes, "application/octet-stream", 120_000)
                followUpdate()
            }.onFailure { message = it.message; busy = null }
        }
    }

    /** The pedal downloads the update itself (when it's on your home Wi-Fi or a cable). */
    fun pedalFetchesUpdate() {
        viewModelScope.launch {
            runCatching { link.post("/api/update/fetch", ByteArray(0)); followUpdate() }.onFailure { message = it.message; busy = null }
        }
    }

    fun pedalGoBack() {
        viewModelScope.launch {
            runCatching { link.post("/api/update/rollback", ByteArray(0)); followUpdate(back = true) }
                .onFailure { message = it.message; busy = null }
        }
    }

    /** Waits while the pedal installs (its app link restarts on the way) and says how it went. */
    private suspend fun followUpdate(back: Boolean = false) {
        busy = if (back) "Going back to the previous version…" else "The pedal is installing the update…"
        var last: PedalUpdate? = null
        repeat(60) {
            delay(3000)
            runCatching { PedalUpdate.from(JSONObject(link.getJson("/api/update"))) }.getOrNull()?.let { u ->
                last = u
                if (u.state in listOf("trial", "done", "failed", "rolled_back")) {
                    pedalUpdate = u
                    busy = null
                    message = when (u.state) {
                        "failed" -> "Update failed (${u.detail}). Nothing changed."
                        "rolled_back" -> "Back on ${u.version}."
                        else -> "Updated to ${u.version}. Checking for 3 minutes."
                    }
                    runCatching { refreshStatus() }
                    return
                }
            }
        }
        busy = null
        pedalUpdate = last
        message = "No word on the update. Check Updates in a minute."
    }

    // ---------------------------------------------------------------- full system updates (A/B)
    var system by mutableStateOf<SystemStatus?>(null)
        private set

    /** Tone match's map on the pedal: points in use, and whether a newer one is published for its software. */
    data class ToneMapState(val points: Int, val newer: Boolean, val busy: Boolean, val note: String, val error: String)
    var toneMap by mutableStateOf<ToneMapState?>(null)

    fun refreshToneMap(fresh: Boolean = false) {
        if (!(linkState == Link.Wifi || demo)) return
        viewModelScope.launch {
            runCatching {
                val o = JSONObject(link.getJson("/api/tonemap" + if (fresh) "?fresh=1" else "", 40000))
                toneMap = ToneMapState(o.optInt("points"), o.optBoolean("newer"), o.optBoolean("busy"), o.optString("note"), o.optString("error"))
            }
        }
    }

    /** Only on a tap: the pedal downloads the newer map (2.6 MB) and Tone match uses it from the next listen. */
    fun getToneMap() {
        viewModelScope.launch {
            runCatching { link.post("/api/tonemap/get", ByteArray(0)) }.onFailure { message = "Couldn't start: ${it.message}"; return@launch }
            toneMap = toneMap?.copy(busy = true)
            repeat(300) {
                kotlinx.coroutines.delay(2000)
                val o = runCatching { JSONObject(link.getJson("/api/tonemap?fresh=1", 40000)) }.getOrNull() ?: return@repeat
                val t = ToneMapState(o.optInt("points"), o.optBoolean("newer"), o.optBoolean("busy"), o.optString("note"), o.optString("error"))
                toneMap = t
                if (!t.busy) { if (t.note.isNotBlank()) message = t.note; return@launch }
            }
        }
    }
    private val relay by lazy { Relay({ u -> (link.internet()?.openConnection(u) ?: u.openConnection()) as java.net.HttpURLConnection }) }
    private var systemJob: kotlinx.coroutines.Job? = null

    fun refreshSystem() {
        if (demo && link.demo == null) return
        viewModelScope.launch {
            runCatching { system = SystemStatus.from(JSONObject(link.getJson("/api/system", 40000))) }
            if (system?.busy == true && systemJob?.isActive != true) followSystem()
        }
    }

    /** The newest full system for this pedal's image, when it's newer than what the pedal runs. */
    fun systemOffer(): SystemOffer? {
        val s = system ?: return null
        val o = available?.systems?.get(s.variant.ifBlank { "stable" }) ?: return null
        // against the image the system came from: quick updates move the software version on, not the kernel
        val have = Regex("""(\d+)\s*$""").find(s.system.ifBlank { s.version })?.groupValues?.get(1)?.toIntOrNull() ?: 0
        return o.takeIf { it.run > have }
    }

    /**
     * Writes the new system into the pedal's other slot while it plays on. The pedal downloads only what changed,
     * from GitHub itself when it has internet, else through this phone (the relay), and checks every part.
     */
    fun installSystem() {
        viewModelScope.launch {
            runCatching {
                busy = "Asking the pedal…"
                val direct = !demo && runCatching { link.post("/api/system/check?quick=1", ByteArray(0), timeoutMs = 30000) }
                    .map { !it.has("error") }.getOrDefault(false)
                val q = if (direct || demo) "" else withContext(Dispatchers.IO) {
                    relay.pedal = runCatching { java.net.InetAddress.getByName(java.net.URL(link.baseUrl).host) }.getOrNull()
                    "?relay=${relay.start()}"
                }
                link.post("/api/system/install$q", ByteArray(0), timeoutMs = 30000)
                busy = null
                message = if (q.isEmpty()) "The pedal is downloading the update" else "Downloading through this phone. Keep the app open."
                delay(1500)
                followSystem()
            }.onFailure { busy = null; message = "The update didn't start: ${it.message}" }
        }
    }

    private fun followSystem() {
        systemJob?.cancel()
        systemJob = viewModelScope.launch {
            // The pedal starts its updater a moment after it answers: until it is seen running (or 30 s went by),
            // "not running" means "not started yet", and the relay must stay up for it.
            val since = System.currentTimeMillis()
            var seen = false
            while (true) {
                runCatching { system = SystemStatus.from(JSONObject(link.getJson("/api/system", 40000))) }
                val s = system
                if (s?.busy == true) seen = true
                if (s != null && !s.busy && (seen || System.currentTimeMillis() - since > 30_000)) break
                delay(2000)
            }
            relay.stop()
            when (system?.state) {
                "ready" -> message = "The new system is ready. Restart the pedal to finish"
                "failed" -> message = "Update failed: ${system?.error}. Nothing changed."
            }
        }
    }

    fun cancelSystem() {
        viewModelScope.launch {
            runCatching { link.post("/api/system/cancel", ByteArray(0)) }
            relay.stop()
            refreshSystem()
            message = "Stopped. The pedal stays on the system it runs."
        }
    }

    /** Restarts into the new system (or the previous one, after Go back). It checks itself before keeping it. */
    fun restartForSystem() {
        viewModelScope.launch {
            runCatching { link.post("/api/system/restart", ByteArray(0)) }
                .onSuccess { message = "Restarting, about two minutes" }
                .onFailure { message = it.message }
        }
    }

    fun systemGoBack() {
        viewModelScope.launch {
            runCatching { link.post("/api/system/go-back", ByteArray(0)) }
                .onSuccess { refreshSystem(); message = "Restart the pedal to go back to ${system?.otherVersion}" }
                .onFailure { message = it.message }
        }
    }

    fun installApp() {
        val a = available ?: return
        viewModelScope.launch {
            busy = "Downloading the app…"
            runCatching { updates.installApp(a) }.onFailure { message = "The app update didn't download: ${it.message}" }
            busy = null
        }
    }

    var starterAmps by mutableStateOf(prefs.starterAmps || prefs.starterHeld)
        private set

    /**
     * Starter amps: the image carries no full amp captures (the A1 Standard ones are too heavy for this CPU, and
     * TONE3000's A2 captures belong to their makers), so the first amps come from TONE3000 with your account:
     * the trending amps that have an A2 capture, one capture each, saved under NAM Models/Tone3000.
     */
    fun getStarterAmps(count: Int = 8) {
        viewModelScope.launch {
            if (linkState != Link.Wifi) { message = "Connect to the pedal over Wi-Fi first"; return@launch }
            runCatching {
                busy = "Finding popular amps on TONE3000…"
                val tones = (t3k.browse(ToneGroup.Amps, "trending").first + t3k.browse(ToneGroup.Amps, "trending", page = 2).first)
                    .filter { it.a2 > 0 }.distinctBy { it.id }.take(count)
                var n = 0
                tones.forEachIndexed { i, t ->
                    val m = t3k.models(t.id).firstOrNull { it.arch == "2" } ?: return@forEachIndexed
                    busy = "Starter amps: ${i + 1} of ${tones.size}, ${t.title}…"
                    val bytes = t3k.download(m)
                    val name = (t.title + " - " + m.name.removeSuffix(".nam")).take(90) + ".nam"
                    if (saveOnPedal(name, bytes).isNotBlank()) n++
                }
                if (n > 0) { if (demo) prefs.starterHeld = true else prefs.starterAmps = true; starterAmps = true }
                message = when {
                    n == 0 -> "No A2 captures on TONE3000 right now"
                    demo -> "$n amps kept; they go to the pedal when you connect"
                    else -> "$n amps on the pedal"
                }
            }.onFailure { message = it.message }
            busy = null
        }
    }

    /**
     * A capture or IR to the pedal. In the demo it is also kept on this phone ([heldDir]) and goes to the real
     * pedal the first time one connects, so what you got while trying the app isn't lost.
     */
    private suspend fun saveOnPedal(name: String, bytes: ByteArray): String {
        if (demo) withContext(Dispatchers.IO) { heldDir.mkdirs(); java.io.File(heldDir, name.replace('/', '_')).writeBytes(bytes) }
        return link.uploadModel(name, bytes, false).optString("path")
    }

    private val heldDir get() = java.io.File(getApplication<Application>().filesDir, "demo-models")

    /** Sends what the demo kept to the pedal just connected; each file goes once and is then removed. */
    private suspend fun sendHeldModels() {
        val files = withContext(Dispatchers.IO) { heldDir.listFiles()?.filter { it.isFile }.orEmpty() }
        if (files.isEmpty()) return
        var n = 0
        var unchecked = 0
        files.forEachIndexed { i, f ->
            busy = "Sending what you got in the demo: ${i + 1} of ${files.size}, ${f.nameWithoutExtension}…"
            runCatching {
                val bytes = withContext(Dispatchers.IO) { f.readBytes() }
                val r = link.uploadModel(f.name, bytes, false)
                // The phone's copy goes only once the pedal says it holds the same bytes.
                val theirs = r.optString("sha256")
                when {
                    r.optString("path").isBlank() -> {}
                    theirs.isBlank() -> unchecked++
                    theirs.equals(sha256(bytes), true) -> { n++; withContext(Dispatchers.IO) { f.delete() } }
                }
            }
        }
        busy = null
        if (n == files.size && prefs.starterHeld) { prefs.starterHeld = false; prefs.starterAmps = true; starterAmps = true }
        message = when {
            n == files.size -> "$n files from the demo on the pedal"
            unchecked > 0 -> "Demo files sent"
            else -> "$n of ${files.size} demo files sent; the rest next time"
        }
    }

    private fun sha256(b: ByteArray) =
        java.security.MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }

    // ---------------------------------------------------------------- amp captures and cabinets on the pedal
    /** Null until asked; the pedal's amp captures and cabinet files. */
    var pedalFiles by mutableStateOf<List<PedalFile>?>(null)
        private set

    fun loadPedalFiles() {
        viewModelScope.launch {
            runCatching { pedalFiles = PedalFile.list(JSONObject(link.getJson("/api/userfiles", 30000))) }
                .onFailure { if (pedalFiles == null) message = "Couldn't list files (${it.message})" }
        }
    }

    fun removePedalFiles(files: List<PedalFile>) {
        viewModelScope.launch {
            busy = if (files.size == 1) "Deleting ${files[0].name}…" else "Deleting ${files.size} files…"
            runCatching {
                val r = link.post("/api/userfiles/remove", JSONObject().put("paths", JSONArray(files.map { it.path })).toString().toByteArray(),
                    "application/json", 30000)
                pedalFiles = PedalFile.list(r)
                val gone = r.optJSONArray("removed")?.length() ?: 0
                val kept = r.optJSONArray("kept")
                message = when {
                    kept != null && kept.length() > 0 -> (if (gone > 0) "Deleted $gone. " else "") +
                        "Kept ${kept.optJSONObject(0)?.optString("path")?.substringAfterLast('/')}: ${kept.optJSONObject(0)?.optString("why")}"
                    gone == 1 -> "Deleted"
                    else -> "Deleted $gone files"
                }
            }.onFailure { message = it.message }
            busy = null
        }
    }

    /** A new name in the same folder; the pedal points every preset that uses the file at it, and checks. */
    fun renamePedalFile(f: PedalFile, name: String) {
        viewModelScope.launch {
            busy = "Renaming ${f.name}…"
            runCatching {
                val r = link.post("/api/userfiles/rename", JSONObject().put("path", f.path).put("name", name).toString().toByteArray(),
                    "application/json", 60000)
                pedalFiles = PedalFile.list(r)
                // "Play it now" remembers where a capture went: not under the old name any more.
                onPedal.entries.removeAll { it.value.endsWith("/" + f.path) }
                val n = r.optJSONArray("presets")?.length() ?: 0
                val missed = r.optJSONArray("missed")?.let { a -> (0 until a.length()).map { a.optString(it) } }.orEmpty()
                message = when {
                    missed.isNotEmpty() -> "Renamed, but ${missed.joinToString(", ")} still ${if (missed.size == 1) "points" else "point"} at the old name"
                    n == 0 -> "Renamed"
                    n == 1 -> "Renamed, and the preset that uses it follows"
                    else -> "Renamed, and the $n presets that use it follow"
                }
            }.onFailure { message = it.message }
            busy = null
        }
    }

    /** The amp the factory presets play (_current.nam). */
    fun makeDefaultAmp(f: PedalFile) {
        viewModelScope.launch {
            busy = "Making ${f.name} the default amp…"
            runCatching {
                link.post("/api/models/default?path=" + java.net.URLEncoder.encode(f.path.removePrefix("NAM Models/"), "UTF-8"), ByteArray(0))
                pedalFiles = PedalFile.list(JSONObject(link.getJson("/api/userfiles", 30000)))
                message = "${f.name} is the default amp now"
            }.onFailure { message = it.message }
            busy = null
        }
    }

    fun saveModel(m: T3kModel) {
        viewModelScope.launch {
            if (linkState != Link.Wifi) { message = "Connect to the pedal over Wi-Fi first"; return@launch }
            val ir = openTone?.isIr == true
            runCatching {
                toPedal(m, openTone?.format ?: "nam")
                message = when {
                    demo -> "Kept; it goes to the pedal when you connect"
                    ir -> "Saved on the pedal: Speaker Cabinets IRs/Tone3000"
                    else -> "Saved on the pedal: NAM Models/Tone3000"
                }
            }.onFailure { message = it.message }
            busy = null
        }
    }


    // ---------------------------------------------------------------- board editor
    val blocks = mutableStateListOf<Block>()
    /** Board zoom from a pinch; null fits the chain on screen. */
    var chainZoom by mutableStateOf<Float?>(null)

    /** Status bar hidden (swipe down from the top to see it for a moment). */
    var fullScreen by mutableStateOf(prefs.fullScreen)
        private set
    fun changeFullScreen(on: Boolean) { fullScreen = on; prefs.fullScreen = on }
    var keepScreenOn by mutableStateOf(prefs.keepScreenOn)
        private set
    fun changeKeepScreenOn(on: Boolean) { keepScreenOn = on; prefs.keepScreenOn = on }
    val ins = mutableStateListOf<Jack>()
    val outs = mutableStateListOf<Jack>()
    var boardVersion by mutableStateOf(-1)
    var boardLoading by mutableStateOf(false)
    var selected by mutableStateOf<String?>(null)
    var detail by mutableStateOf<BlockDetail?>(null)
    val scenes = mutableStateListOf<Scene>()
    var currentScene by mutableStateOf<String?>(null)
    val plugins = mutableStateListOf<PluginEntry>()
    val files = mutableStateListOf<UserFile>()
    private var autoSelected = false
    private val pendingParams = LinkedHashMap<String, Triple<String, String, Float>>()
    private var flushJob: Job? = null

    var boardEdited by mutableStateOf(false)
    var bpm by mutableStateOf(120.0)
    /** The pedal's master input and output (dB): every jack, every preset. */
    var masterIn by mutableStateOf(0f)
    var masterOut by mutableStateOf(0f)
    /** The pedal's In/Out have a jack's own level and the master (false until the audio restarts after an update). */
    var jackLevels by mutableStateOf(false)

    private suspend fun refreshBoard() {
        val o = JSONObject(link.getJson("/api/board"))
        boardLoading = o.optBoolean("loading")
        boardEdited = o.optBoolean("edited")
        if (!tapping()) bpm = o.optDouble("bpm", bpm)
        val v = o.optInt("version")
        val a = o.optJSONArray("blocks")
        val list = (0 until (a?.length() ?: 0)).mapNotNull { i -> a?.optJSONObject(i)?.let(Block::from) }
        val ia = o.optJSONArray("ins"); val oa = o.optJSONArray("outs")
        val inList = (0 until (ia?.length() ?: 0)).mapNotNull { i -> ia?.optJSONObject(i)?.let { Jack.from(it, "next") } }
        val outList = (0 until (oa?.length() ?: 0)).mapNotNull { i -> oa?.optJSONObject(i)?.let { Jack.from(it, "prev") } }
        val ioSettled = System.currentTimeMillis() - ioTouchedAt > 1500  // don't snap a slider back mid-drag
        jackLevels = o.optBoolean("levels")
        o.optJSONObject("master")?.let { m ->
            if (ioSettled) { masterIn = m.optDouble("in", 0.0).toFloat(); masterOut = m.optDouble("out", 0.0).toFloat() }
        }
        if (ioSettled && inList != ins.toList()) { ins.clear(); ins.addAll(inList) }
        if (ioSettled && outList != outs.toList()) { outs.clear(); outs.addAll(outList) }
        if (v != boardVersion || list != blocks.toList()) {
            boardVersion = v
            blocks.clear(); blocks.addAll(list)
            if (selected != null && list.none { it.id == selected }) { selected = null; detail = null }
        }
    }

    private suspend fun refreshScenes() {
        val o = JSONObject(link.getJson("/api/scenes"))
        val a = o.optJSONArray("scenes")
        val list = (0 until (a?.length() ?: 0)).mapNotNull { i -> a?.optJSONObject(i)?.let { Scene(it.optInt("i"), it.optString("name")) } }
        if (list != scenes.toList()) { scenes.clear(); scenes.addAll(list) }
        currentScene = if (o.isNull("current")) null else o.optString("current")
    }

    fun select(id: String?) {
        selected = id
        detail = null
        if (id == null) return
        viewModelScope.launch {
            runCatching { detail = BlockDetail.from(JSONObject(link.getJson("/api/block?id=" + enc(id)))) }
                .onFailure { message = "Couldn't read that block: ${it.message}" }
        }
    }

    /** Knob moves: the UI updates at once, the pedal gets the latest value every 40 ms. */
    private val BYPASS = ":bypass"

    /** One edit to undo or redo: a knob (symbol) or a block on or off (symbol BYPASS, value 1 = off). */
    data class Edit(val id: String, val symbol: String, val before: Float, val at: Long)
    val undo = mutableStateListOf<Edit>()
    val redo = mutableStateListOf<Edit>()

    fun setParam(id: String, symbol: String, value: Float, recordUndo: Boolean = true) {
        if (recordUndo) {
            val prev = detail?.takeIf { it.id == id }?.controls?.firstOrNull { it.symbol == symbol }?.value
            val last = undo.lastOrNull()
            val now = System.currentTimeMillis()
            if (prev != null) redo.clear()
            if (prev != null && !(last != null && last.id == id && last.symbol == symbol && now - last.at < 1500)) {
                undo.add(Edit(id, symbol, prev, now)); if (undo.size > 50) undo.removeAt(0)
            } else if (last != null && last.id == id && last.symbol == symbol) undo[undo.size - 1] = last.copy(at = now)
        }
        detail = detail?.let { d -> if (d.id == id) d.copy(controls = d.controls.map { if (it.symbol == symbol) it.copy(value = value) else it }) else d }
        synchronized(pendingParams) { pendingParams["$id/$symbol"] = Triple(id, symbol, value) }
        if (flushJob?.isActive == true) return
        flushJob = viewModelScope.launch {
            while (true) {
                val batch = synchronized(pendingParams) { val b = pendingParams.values.toList(); pendingParams.clear(); b }
                if (batch.isEmpty()) break
                for ((bid, sym, v) in batch) runCatching {
                    link.post("/api/board/param", JSONObject().put("id", bid).put("symbol", sym).put("value", v.toDouble()).toString().toByteArray(), "application/json")
                }
                delay(40)
            }
        }
    }

    fun undoLast() {
        // an edit on a block that has gone since (removed) is skipped, not applied to nothing
        while (undo.isNotEmpty() && blocks.none { it.id == undo.last().id }) undo.removeAt(undo.size - 1)
        val e = undo.removeLastOrNull() ?: return
        redo.add(e.copy(before = valueNow(e)))
        apply(e)
        message = "Undone"
    }

    // ---------------------------------------------------------------- a block's saved settings
    data class BlockSetting(val name: String, val values: Map<String, Float>)
    /** The "Save these settings" name box is open. */
    var savingSetting by mutableStateOf(false)

    /** The settings saved for this kind of block (its plugin), newest first. */
    fun blockSettings(uri: String): List<BlockSetting> = runCatching {
        val a = JSONObject(prefs.blockSettings).optJSONArray(uri) ?: return emptyList()
        (0 until a.length()).map { i -> val o = a.getJSONObject(i); val v = o.getJSONObject("values")
            BlockSetting(o.getString("name"), v.keys().asSequence().associateWith { v.getDouble(it).toFloat() }) }
    }.getOrDefault(emptyList())

    /** The open block's knobs and switches saved under a name, for any preset with the same effect. */
    fun saveBlockSetting(name: String) {
        val d = detail ?: return
        val uri = blocks.firstOrNull { it.id == d.id }?.uri ?: return
        val n = name.trim().ifBlank { "My ${d.name}" }.take(32)
        val all = runCatching { JSONObject(prefs.blockSettings) }.getOrDefault(JSONObject())
        val old = all.optJSONArray(uri) ?: org.json.JSONArray()
        val a = org.json.JSONArray().put(JSONObject().put("name", n).put("values", JSONObject().apply { d.controls.forEach { put(it.symbol, it.value.toDouble()) } }))
        for (i in 0 until old.length()) old.getJSONObject(i).takeIf { it.optString("name") != n }?.let { a.put(it) }
        all.put(uri, a)
        prefs.blockSettings = all.toString()
        message = "Saved as $n"
    }

    /** Puts a saved setting on the open block (each knob one undo step back). */
    fun useBlockSetting(s: BlockSetting) {
        val d = detail ?: return
        // knobs the effect no longer has are left out; values are kept inside each knob's range (a newer plugin may
        // have changed it)
        var used = 0
        s.values.forEach { (sym, v) -> d.controls.firstOrNull { it.symbol == sym }?.let { c ->
            setParam(d.id, sym, v.coerceIn(minOf(c.min, c.max), maxOf(c.min, c.max))); used++ } }
        message = if (used == 0) "${s.name} doesn't fit this version of ${d.name}" else s.name
    }

    fun forgetBlockSetting(uri: String, name: String) {
        val all = runCatching { JSONObject(prefs.blockSettings) }.getOrDefault(JSONObject())
        val old = all.optJSONArray(uri) ?: return
        val a = org.json.JSONArray()
        for (i in 0 until old.length()) old.getJSONObject(i).takeIf { it.optString("name") != name }?.let { a.put(it) }
        all.put(uri, a); prefs.blockSettings = all.toString()
    }

    /** Puts back what Undo took away. */
    fun redoLast() {
        while (redo.isNotEmpty() && blocks.none { it.id == redo.last().id }) redo.removeAt(redo.size - 1)
        val e = redo.removeLastOrNull() ?: return
        undo.add(e.copy(before = valueNow(e)))
        apply(e)
        message = "Redone"
    }

    private fun valueNow(e: Edit): Float =
        if (e.symbol == BYPASS) (if (blocks.firstOrNull { it.id == e.id }?.bypassed == true) 1f else 0f)
        else detail?.takeIf { it.id == e.id }?.controls?.firstOrNull { it.symbol == e.symbol }?.value ?: e.before

    private fun apply(e: Edit) {
        if (e.symbol == BYPASS) { setBypass(e.id, e.before > 0.5f, recordUndo = false); return }
        if (selected != e.id) select(e.id)
        setParam(e.id, e.symbol, e.before, recordUndo = false)
    }

    fun setBypass(id: String, bypassed: Boolean, recordUndo: Boolean = true) {
        if (recordUndo) blocks.firstOrNull { it.id == id }?.let { b ->
            if (b.bypassed != bypassed) { redo.clear(); undo.add(Edit(id, BYPASS, if (b.bypassed) 1f else 0f, System.currentTimeMillis())); if (undo.size > 50) undo.removeAt(0) }
        }
        val i = blocks.indexOfFirst { it.id == id }
        if (i >= 0) blocks[i] = blocks[i].copy(bypassed = bypassed)
        detail = detail?.let { if (it.id == id) it.copy(bypassed = bypassed) else it }
        if (linkState == Link.Bluetooth) { message = "Stomp switching needs Wi-Fi"; return }
        boardCall("/api/board/bypass", JSONObject().put("id", id).put("on", if (bypassed) 1 else 0))
    }

    fun setFile(id: String, uri: String, path: String) {
        detail = detail?.let { d -> if (d.id == id) d.copy(files = d.files.map { if (it.uri == uri) it.copy(value = path) else it }) else d }
        boardCall("/api/board/file", JSONObject().put("id", id).put("uri", uri).put("path", path))
    }

    fun addBlock(uri: String, after: String?) {
        busy = "Adding block…"
        boardCall("/api/board/add", JSONObject().put("uri", uri).put("after", after ?: "input")) { r ->
            r.optString("id").takeIf { it.isNotBlank() }?.let { select(it) }
        }
    }

    fun removeBlock(id: String) {
        confirmRemove = null
        selected = null; detail = null
        boardCall("/api/board/remove", JSONObject().put("id", id), okMessage = "Block removed")
    }

    fun moveBlock(id: String, dir: Int) = boardCall("/api/board/move", JSONObject().put("id", id).put("dir", dir))

    /** Drag and drop in the chain: move [steps] places left (negative) or right. */
    fun moveBy(id: String, steps: Int) {
        if (steps == 0) return
        val local = movedLocally(blocks.toList(), ins.toList(), id, steps)
        if (local != null) {   // show it where it was dropped straight away; the pedal catches up
            blocks.clear(); blocks.addAll(local.first)
            ins.clear(); ins.addAll(local.second)
        } else busy = "Moving block…"
        boardCall("/api/board/moveby", JSONObject().put("id", id).put("steps", steps))
    }

    // ---------------------------------------------------------------- lanes
    /** Split into lanes around a block: it stays on lane A, lane B starts empty. */
    fun splitAt(id: String, lanes: Int = 2) { busy = "Making lanes…"; boardCall("/api/board/split", JSONObject().put("id", id).put("lanes", lanes), okMessage = "Lanes added: put effects on lane B") }
    fun addLane(split: String) = boardCall("/api/board/addlane", JSONObject().put("id", split))
    fun removeLane(split: String, lane: Int) { busy = "Removing lane…"; boardCall("/api/board/removelane", JSONObject().put("id", split).put("lane", lane)) }
    fun toLane(id: String, split: String, lane: Int) { busy = "Moving block…"; boardCall("/api/board/tolane", JSONObject().put("id", id).put("split", split).put("lane", lane)) }
    fun setInput(id: String, ports: List<String>) = boardCall("/api/board/input", JSONObject().put("id", id).put("inputs", org.json.JSONArray(ports)))
    fun setOutput(id: String, ports: List<String>) = boardCall("/api/board/output", JSONObject().put("id", id).put("outputs", org.json.JSONArray(ports)))

    /**
     * Empty lanes are inputs wired straight to outputs. This moves one from (oldIns → oldOuts) to
     * (newIns → newOuts): empty old = create, empty new = remove.
     */
    fun changeEmptyLane(oldIns: List<String>, oldOuts: List<String>, newIns: List<String>, newOuts: List<String>) {
        fun body(i: List<String>, o: List<String>, remove: Boolean) =
            JSONObject().put("inputs", org.json.JSONArray(i)).put("outputs", org.json.JSONArray(o)).put("remove", remove).toString().toByteArray()
        viewModelScope.launch {
            runCatching {
                if (oldIns.isNotEmpty() && oldOuts.isNotEmpty()) link.post("/api/board/emptylane", body(oldIns, oldOuts, true), "application/json", 45000)
                if (newIns.isNotEmpty() && newOuts.isNotEmpty()) link.post("/api/board/emptylane", body(newIns, newOuts, false), "application/json", 45000)
            }.onFailure { message = it.message ?: "The pedal refused that" }
            runCatching { refreshBoard() }
        }
    }

    // ---------------------------------------------------------------- In/Out levels
    private val pendingIo = LinkedHashMap<String, JSONObject>()
    private var ioJob: Job? = null
    private var ioTouchedAt = 0L

    /**
     * An input's trim ("gain", dB), "hum", "noise", "noise_thresh" or "noise_depth", or an output pair's
     * "level" (dB), "pan" (-100..100) or "mute".
     * Shown at once and sent like knob turns: the latest value every 40 ms.
     */
    fun setIo(jack: String, key: String, value: Any) {
        ioTouchedAt = System.currentTimeMillis()
        val f = (value as? Number)?.toFloat() ?: 0f
        fun upd(j: Jack) = when (key) {
            "gain" -> j.copy(gain = f); "level" -> j.copy(level = f); "pan" -> j.copy(pan = f); "own" -> j.copy(own = f)
            "hum" -> j.copy(hum = f.toInt()); "noise" -> j.copy(noise = f.toInt())
            "noise_thresh" -> j.copy(noiseThresh = f); "noise_depth" -> j.copy(noiseDepth = f)
            "pickup" -> j.copy(pickup = value == true || f > 0.5f); "pu_source" -> j.copy(puSource = f.toInt())
            "pu_target" -> j.copy(puTarget = f.toInt()); "pu_position" -> j.copy(puPosition = f.toInt()); "pu_tone" -> j.copy(puTone = f)
            else -> j.copy(mute = value == true)
        }
        val ii = ins.indexOfFirst { it.id == jack }
        if (ii >= 0) ins[ii] = upd(ins[ii])
        val pair = outs.firstOrNull { it.id == jack }?.pairLabel
        outs.indices.filter { outs[it].pairLabel == pair && pair != null && (key != "own" || outs[it].id == jack) }.forEach { outs[it] = upd(outs[it]) }
        synchronized(pendingIo) { pendingIo.getOrPut(jack) { JSONObject().put("jack", jack) }.put(key, if (value is Boolean) value else f.toDouble()) }
        if (ioJob?.isActive == true) return
        ioJob = viewModelScope.launch {
            while (true) {
                val batch = synchronized(pendingIo) { val b = pendingIo.values.toList(); pendingIo.clear(); b }
                if (batch.isEmpty()) break
                for (o in batch) runCatching { link.post("/api/board/io", o.toString().toByteArray(), "application/json", 45000) }
                    .onFailure { message = it.message ?: "The pedal refused that" }
                delay(40)
            }
        }
    }

    private var masterJob: Job? = null

    /** The master input or output level (dB), shown at once and sent like a slider: the latest every 40 ms. */
    fun setMaster(input: Boolean, db: Float) {
        ioTouchedAt = System.currentTimeMillis()
        if (input) masterIn = db else masterOut = db
        if (masterJob?.isActive == true) return
        masterJob = viewModelScope.launch {
            var sent: Pair<Float, Float>? = null
            while (sent != masterIn to masterOut) {
                val now = masterIn to masterOut
                runCatching { link.post("/api/master", JSONObject().put("in", now.first.toDouble()).put("out", now.second.toDouble()).toString().toByteArray(), "application/json", 45000) }
                    .onFailure { message = it.message ?: "The pedal refused that" }
                sent = now
                delay(40)
            }
        }
    }

    /** Interface jacks the pedal has (all of them, used or not). */
    val hwIns get() = ins.map { it.id }
    val hwOuts get() = outs.map { it.id }

    /** Where the effect browser puts the next block. */
    sealed class AddTarget {
        data class After(val ref: String?, val lane: Int? = null) : AddTarget()
        data class Before(val ref: String) : AddTarget()
        data class Replace(val ref: String) : AddTarget()
        data class NewLane(val inputs: List<String>, val outputs: List<String>) : AddTarget()
    }
    var addTarget by mutableStateOf<AddTarget>(AddTarget.After(null))

    fun addTo(uri: String) {
        busy = "Adding block…"
        val body = when (val t = addTarget) {
            is AddTarget.After -> JSONObject().put("uri", uri).put("after", t.ref ?: "input").apply { t.lane?.let { put("lane", it) } } to "/api/board/add"
            is AddTarget.Before -> JSONObject().put("uri", uri).put("before", t.ref) to "/api/board/add"
            is AddTarget.Replace -> JSONObject().put("uri", uri).put("id", t.ref) to "/api/board/replace"
            is AddTarget.NewLane -> JSONObject().put("uri", uri).put("inputs", org.json.JSONArray(t.inputs)).put("outputs", org.json.JSONArray(t.outputs)) to "/api/board/newlane"
        }
        boardCall(body.second, body.first) { r -> r.optString("id").takeIf { it.isNotBlank() }?.let { select(it) } }
    }

    fun loadScene(s: Scene) {
        currentScene = s.name
        boardCall("/api/scene/load", JSONObject().put("i", s.i)) { viewModelScope.launch { delay(300); runCatching { refreshScenes(); select(selected) } } }
    }

    fun saveScene() = boardCall("/api/scene/save", JSONObject(), okMessage = "Scene saved")

    fun saveSceneAs(name: String) = boardCall("/api/scene/saveas", JSONObject().put("title", name), okMessage = "Scene added") {
        viewModelScope.launch { runCatching { refreshScenes() } }
    }

    fun renameScene(s: Scene, name: String) = boardCall("/api/scene/rename", JSONObject().put("i", s.i).put("title", name)) {
        if (currentScene == s.name) currentScene = name
        viewModelScope.launch { runCatching { refreshScenes() } }
    }

    fun deleteScene(s: Scene) = boardCall("/api/scene/remove", JSONObject().put("i", s.i), okMessage = "${s.name} deleted") {
        if (currentScene == s.name) currentScene = null
        viewModelScope.launch { runCatching { refreshScenes() } }
    }

    /** Save, or save as new; a new one gets [tags] (the app picks the playing preset's by default). */
    fun savePreset(title: String, asNew: Boolean, tags: List<String> = emptyList()) {
        val before = presets.map { it.key }.toSet()
        boardCall("/api/preset/save", JSONObject().put("title", title).put("asNew", if (asNew) 1 else 0),
            okMessage = if (asNew) "Saved as $title" else "Preset saved") { r ->
            if (asNew && tags.isNotEmpty()) viewModelScope.launch { tagNewPreset(r, title, before, tags) }
        }
    }

    /** The pedal says where the new preset went; if it doesn't, it's the new one with that name once the list has it. */
    private suspend fun tagNewPreset(r: JSONObject, title: String, before: Set<String>, tags: List<String>) {
        var bundle = r.optJSONObject("res")?.optString("bundlepath").orEmpty()
        repeat(6) {
            if (bundle.isNotBlank()) return@repeat
            delay(700)
            runCatching { refreshPresets() }
            bundle = presets.firstOrNull { it.key !in before && it.title.equals(title, true) }?.bundle.orEmpty()
        }
        if (bundle.isNotBlank()) libraryCall("/api/preset/tags", JSONObject().put("bundle", bundle).put("tags", JSONArray(tags)))
    }

    /** Tags in use on any preset, A to Z. */
    fun tagsInUse(): List<String> = presets.flatMap { it.tags }.distinctBy { it.lowercase() }.sortedBy { it.lowercase() }

    /** Null while the effect list loads, or why it didn't come. */
    var pluginsError by mutableStateOf<String?>(null)
    /** The add sheet lists every effect the pedal has, not only the picks. */
    var allEffects by mutableStateOf(false)
    private var pluginsJob: kotlinx.coroutines.Job? = null

    fun loadPlugins() {
        if (plugins.isNotEmpty() || pluginsJob?.isActive == true) return
        pluginsError = null
        pluginsJob = viewModelScope.launch {
            // The pedal builds the list once after it starts, which can take a minute on its CPU.
            repeat(3) { attempt ->
                runCatching {
                    val a = org.json.JSONArray(link.getJson("/api/plugins", 90000))
                    val list = (0 until a.length()).mapNotNull { i -> a.optJSONObject(i)?.let(PluginEntry::from) }
                    if (list.isEmpty()) throw Exception("the pedal has no effects listed yet")
                    plugins.clear(); plugins.addAll(list)
                }.onSuccess { return@launch }
                    .onFailure { if (attempt == 2) pluginsError = "The pedal didn't send its effects (${it.message ?: "no answer"})." }
                delay(2000)
            }
        }
    }

    fun loadFiles(types: List<String>) {
        files.clear()
        viewModelScope.launch {
            runCatching {
                val o = JSONObject(link.getJson("/api/files?types=" + enc(types.ifEmpty { listOf("nammodel", "cabsim") }.joinToString(","))))
                val a = o.optJSONArray("files")
                files.addAll((0 until (a?.length() ?: 0)).mapNotNull { i -> a?.optJSONObject(i)?.let {
                    UserFile(it.optString("fullname"), it.optString("basename"), it.optString("dirname")) } })
            }.onFailure { message = it.message }
        }
    }

    /** Board edits on their way to the pedal; the poller leaves the Board alone until they're done. */
    private var boardCalls = 0

    /** Board changes go to the pedal one at a time, in the order they were made: two quick taps (an effect on then
     *  off, a change then Undo) must not arrive the other way round on separate connections. */
    private val boardOrder = kotlinx.coroutines.sync.Mutex()

    private fun boardCall(path: String, body: JSONObject, okMessage: String? = null, then: ((JSONObject) -> Unit)? = null) {
        boardCalls++
        viewModelScope.launch {
            val res = runCatching { boardOrder.withLock { link.post(path, body.toString().toByteArray(), "application/json", 45000) } }
            boardCalls--
            // the board is read back once the last change is in: an earlier answer would show a state already gone
            res.onSuccess { r ->
                    busy = null
                    okMessage?.let { message = it }
                    then?.invoke(r)
                    if (boardCalls == 0) runCatching { refreshBoard() }
                }
                .onFailure { busy = null; message = it.message ?: "The pedal refused that"; runCatching { refreshBoard() } }
        }
    }

    // ---------------------------------------------------------------- tempo
    private val taps = ArrayList<Long>()
    private fun tapping() = taps.isNotEmpty() && System.currentTimeMillis() - taps.last() < 2500

    fun tapTempo() {
        val now = System.currentTimeMillis()
        if (taps.isNotEmpty() && now - taps.last() > 2000) taps.clear()
        taps.add(now); if (taps.size > 5) taps.removeAt(0)
        if (taps.size >= 2) {
            val avg = (taps.last() - taps.first()).toDouble() / (taps.size - 1)
            setTempo(60000.0 / avg)
        }
    }

    fun setTempo(v: Double) {
        bpm = v.coerceIn(20.0, 300.0)
        boardCall("/api/board/tempo", JSONObject().put("bpm", bpm))
    }

    // ---------------------------------------------------------------- tuner
    var tunerOpen by mutableStateOf(false)
    var tuner by mutableStateOf(TunerReading())
    var tunerRef by mutableStateOf(440)
    var tunerMute by mutableStateOf(prefs.tunerMute)
        private set
    /** The tuner as a strobe instead of a needle (remembered). */
    var tunerStrobe by mutableStateOf(prefs.tunerStrobe)
        private set
    fun showStrobe(on: Boolean) { tunerStrobe = on; prefs.tunerStrobe = on }
    private var tunerJob: Job? = null

    fun openTuner(open: Boolean) {
        tunerOpen = open
        tunerJob?.cancel()
        if (!open) { viewModelScope.launch { runCatching { link.post("/api/tuner/stop", ByteArray(0)) } }; return }
        tunerJob = viewModelScope.launch {
            runCatching { link.post("/api/tuner/start?ref=$tunerRef&mute=${if (tunerMute) 1 else 0}", ByteArray(0)) }.onFailure { message = it.message }
            while (isActive && tunerOpen) {
                runCatching { tuner = TunerReading.from(JSONObject(link.getJson("/api/tuner"))) }
                delay(80)
            }
        }
    }

    /** Mute the sound while tuning (remembered); the pedal brings it back when the tuner closes. */
    fun muteWhileTuning(on: Boolean) {
        tunerMute = on; prefs.tunerMute = on
        if (tunerOpen) viewModelScope.launch { runCatching { link.post("/api/tuner/mute?on=${if (on) 1 else 0}", ByteArray(0)) } }
    }

    fun changeTunerRef(hz: Int) {
        tunerRef = hz
        viewModelScope.launch { runCatching { link.post("/api/tuner/start?ref=$hz", ByteArray(0)) } }
    }

    // ---------------------------------------------------------------- Bluetooth audio in
    var btAudio by mutableStateOf<BtAudio?>(null)
    /** Why the Play along settings couldn't be read; shown on the page instead of waiting for ever. */
    var btAudioError by mutableStateOf<String?>(null)

    private var btLoad: Job? = null
    private var btTouched = 0L

    /**
     * [poll]: skipped while a change is on its way or one is still loading, so a slider never jumps back.
     * [check]: the pedal also works out why no music is heard (only the Play along page asks: it costs the pedal).
     */
    fun loadBtAudio(poll: Boolean = false, check: Boolean = false) {
        if (poll && (btLoad?.isActive == true || btJob?.isActive == true || System.currentTimeMillis() - btTouched < 2500)) return
        btLoad = viewModelScope.launch {
            val started = System.currentTimeMillis()
            runCatching { JSONObject(link.getJson("/api/btaudio" + if (check) "?check=1" else "", readTimeoutMs = 12000)) }.onSuccess { o ->
                val b = BtAudio.from(o).let { if (o.has("problem")) it else it.copy(problem = btAudio?.problem.orEmpty()) }
                if (btTouched < started) btAudio = b
                btAudioError = null
            }.onFailure { if (it !is kotlinx.coroutines.CancellationException && btAudio == null) btAudioError = when {
                it is java.net.SocketTimeoutException -> "it took too long to answer"
                it.message?.startsWith("HTTP") == true -> "it hit an error: ${it.message}"
                else -> it.message ?: "no answer"
            } }
        }
    }

    /** Starts the pedal's Bluetooth audio receiver and player again. */
    fun restartBtAudio() {
        viewModelScope.launch {
            busy = "Restarting Bluetooth audio"
            runCatching { btAudio = BtAudio.from(link.post("/api/btaudio/restart", ByteArray(0), timeoutMs = 20000)) }
                .onFailure { message = it.message }
            busy = null
        }
    }

    private var btJob: Job? = null
    fun setBtAudio(enabled: Boolean? = null, mode: String? = null, volume: Int? = null, pan: Int? = null) {
        val cur = btAudio ?: return
        btTouched = System.currentTimeMillis()
        btAudio = cur.copy(enabled = enabled ?: cur.enabled, mode = mode ?: cur.mode, volume = volume ?: cur.volume, pan = pan ?: cur.pan)
        btJob?.cancel()
        btJob = viewModelScope.launch {
            delay(if (volume != null || pan != null) 120 else 0)
            val b = btAudio ?: return@launch
            runCatching {
                link.post("/api/btaudio", JSONObject().put("enabled", b.enabled).put("mode", b.mode).put("volume", b.volume)
                    .put("pan", b.pan).toString().toByteArray(), "application/json")
            }.onFailure { message = it.message }
        }
    }

    fun forgetBt(address: String) {
        viewModelScope.launch {
            runCatching { btAudio = BtAudio.from(link.post("/api/btaudio/forget", JSONObject().put("address", address).toString().toByteArray(), "application/json")) }
                .onFailure { message = it.message }
        }
    }

    // ---------------------------------------------------------------- signal levels
    /** Latest levels; polled ten times a second while a screen that shows them is open. */
    var levels by mutableStateOf(Levels())
    private val clipUntil = mutableMapOf<String, Long>()
    private var levelWatchers = 0
    private var levelJob: Job? = null

    /** A jack shows red for a moment after it clips, so a short peak is still seen. */
    fun clipping(name: String) = (clipUntil[name] ?: 0L) > System.currentTimeMillis()

    fun watchLevels(on: Boolean) {
        levelWatchers = (levelWatchers + if (on) 1 else -1).coerceAtLeast(0)
        if (levelWatchers == 0) { levelJob?.cancel(); levelJob = null; return }
        if (levelJob?.isActive == true) return
        levelJob = viewModelScope.launch {
            while (isActive) {
                if (linkState == Link.Wifi) runCatching {
                    val l = Levels.from(JSONObject(link.getJson("/api/levels")))
                    val now = System.currentTimeMillis()
                    (l.inputs + l.outputs).forEach { if (it.db >= -0.5) clipUntil[it.name] = now + 1500 }
                    levels = l
                }
                delay(100)
            }
        }
    }

    fun resetLevels() {
        viewModelScope.launch { runCatching { levels = Levels.from(link.post("/api/levels/reset", ByteArray(0))) } }
    }

    // ---------------------------------------------------------------- boot time
    var boot by mutableStateOf<BootInfo?>(null)

    fun loadBoot() {
        viewModelScope.launch { runCatching { boot = BootInfo.from(JSONObject(link.getJson("/api/boot"))) } }
    }

    // ---------------------------------------------------------------- developer terminal
    val terminal = DevTerminal { getApplication<Application>().filesDir }
    /** null = not asked yet; true = the pedal has this phone's key. */
    var devOn by mutableStateOf<Boolean?>(null)
    var devBusy by mutableStateOf(false)
    /** "", "connecting", "open", "ended", or what went wrong. */
    var termState by mutableStateOf("")
    /** The pedal's new SSH key fingerprint, when it no longer matches the one trusted before. */
    var termNewHostKey by mutableStateOf<String?>(null)
    private var termJob: Job? = null

    fun loadDev() {
        viewModelScope.launch { devOn = runCatching { JSONObject(link.getJson("/api/dev")).optBoolean("on") }.getOrNull() }
    }

    fun devEnable() {
        devBusy = true
        viewModelScope.launch {
            runCatching {
                val key = withContext(Dispatchers.Default) { terminal.publicKey() }
                devOn = link.post("/api/dev/key", JSONObject().put("key", key).toString().toByteArray(), "application/json").optBoolean("on")
            }.onFailure { message = it.message ?: "The pedal refused that" }
            devBusy = false
        }
    }

    fun devDisable() {
        stopTerminal()
        devBusy = true
        viewModelScope.launch {
            runCatching {
                devOn = link.post("/api/dev/off", ByteArray(0), "application/json").optBoolean("on")
                terminal.forgetKey()
            }.onFailure { message = it.message ?: "The pedal refused that" }
            devBusy = false
        }
    }

    /** Start the root shell; [onOutput] runs on a background thread with what the pedal prints. */
    fun startTerminal(cols: Int, rows: Int, onOutput: (ByteArray) -> Unit) {
        if (termJob?.isActive == true || demo) return
        termState = "connecting"; termNewHostKey = null
        val host = link.baseUrl.substringAfter("://").substringBefore('/').substringBefore(':')
        termJob = viewModelScope.launch(Dispatchers.IO) {
            try {
                terminal.publicKey()
                terminal.run(host, link.network, prefs.sshHostKey, { prefs.sshHostKey = it }, cols, rows) { b ->
                    if (termState != "open") termState = "open"
                    onOutput(b)
                }
                termState = "ended"
            } catch (e: DevTerminal.HostKeyChanged) {
                termNewHostKey = e.fingerprint; termState = "The pedal's SSH key changed"
            } catch (e: Exception) {
                termState = when {
                    e.message?.contains("Auth", true) == true -> "Key refused. Turn the terminal off and on."
                    e.message?.contains("refused", true) == true -> "The pedal's SSH server isn't running"
                    else -> e.message ?: "Couldn't reach the pedal"
                }
            }
        }
    }

    /** After a reflash the pedal has a new SSH key: trust it and connect again. */
    fun trustNewHostKey() { termNewHostKey?.let { prefs.sshHostKey = it }; termNewHostKey = null; termState = "" }

    /** The whole terminal session (screen and scrollback) as a .txt, through the share sheet. */
    // ---------------------------------------------------------------- preset library
    /** The presets of a setlist in its order (missing ones skipped), or every preset. */
    fun presetsOf(setlist: String): List<Preset> {
        val s = setlists.firstOrNull { it.name == setlist } ?: return presets.filter { !it.empty }
        val byKey = presets.associateBy { it.key }
        return s.bundles.mapNotNull { byKey[it] }
    }

    private fun libraryCall(path: String, body: JSONObject, okMessage: String? = null) = viewModelScope.launch {
        runCatching { link.post(path, body.toString().toByteArray(), "application/json") }
            .onSuccess { okMessage?.let { m -> message = m }; runCatching { refreshPresets() } }
            .onFailure { message = it.message ?: "The pedal refused that" }
    }

    fun setTags(p: Preset, tags: List<String>) =
        libraryCall("/api/preset/tags", JSONObject().put("bundle", p.bundle).put("tags", JSONArray(tags)))

    fun saveSetlist(name: String, bundles: List<String>, old: String? = null, fresh: Boolean = false) {
        // a new list, or a rename, onto a name another list already has would replace that list: it gets a number
        // instead ("Gig 2"). Saving a list under its own name (adding a preset to it) is an edit.
        val base = name.trim().take(40).ifBlank { "Setlist" }
        val renaming = old != null && !old.equals(base, true)
        val taken = setlists.filter { !it.name.equals(old ?: "\u0000", true) }.map { it.name.lowercase() }.toSet()
        val free = if (!(fresh || renaming) || base.lowercase() !in taken) base
            else generateSequence(2) { it + 1 }.map { "$base $it" }.first { it.lowercase() !in taken }
        if (free != base) message = "Named $free ($base exists)"
        libraryCall("/api/setlist/save", JSONObject().put("name", free).put("bundles", JSONArray(bundles)).apply { old?.let { put("old", it) } })
    }

    fun removeSetlist(name: String) = libraryCall("/api/setlist/remove", JSONObject().put("name", name), "Setlist deleted")

    /** A preset off the pedal (not the one playing, never Empty: the pedal says why). */
    fun deletePreset(p: Preset) = libraryCall("/api/preset/delete", JSONObject().put("bundle", p.bundle), "${p.title} deleted")

    /** The presets in your own order. */
    fun presetsInOwnOrder(): List<Preset> {
        val rank = presetOrder.withIndex().associate { (i, b) -> b to i }
        return presets.filter { !it.empty }.sortedWith(compareBy({ rank[it.key] ?: Int.MAX_VALUE }, { it.i }))
    }

    fun savePresetOrder(order: List<Preset>) {
        presetOrder.clear(); presetOrder.addAll(order.map { it.key })
        libraryCall("/api/preset/order", JSONObject().put("bundles", JSONArray(order.map { it.bundle })), "Order saved")
    }

    fun useSetlist(name: String) { activeSetlist = name; libraryCall("/api/setlist/use", JSONObject().put("name", name)) }

    /** One level for the whole preset (every output's Out block), saved with it. */
    fun presetVolume(db: Double) {
        busy = "Setting the preset volume"
        boardCall("/api/preset/volume", JSONObject().put("db", db), "Preset volume set and saved")
    }

    /** A zip of presets (with their scenes and tags), to the share sheet. */
    fun exportPresets(ctx: android.content.Context, chosen: List<Preset>?) = viewModelScope.launch {
        busy = "Packing presets"
        runCatching {
            val q = if (chosen == null) "all=1" else "bundles=" + java.net.URLEncoder.encode(chosen.joinToString("|") { it.bundle }, "UTF-8")
            val bytes = link.getBytes("/api/preset/export?$q", 120000)
            val stamp = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(java.util.Date())
            val name = if (chosen?.size == 1) chosen[0].title else "${status.name.ifBlank { "pedal" }}-presets-$stamp"
            val f = Share.file(ctx, "$name.zip")
            withContext(Dispatchers.IO) { f.writeBytes(bytes) }
            busy = null
            Share.send(ctx, f, "application/zip", "Export presets")
        }.onFailure { busy = null; message = "Couldn't export: ${it.message}" }
    }

    /** A preset zip picked on the phone goes to the pedal, which says what it holds (and what clashes)
     *  before anything is added: the dialog then adds it with [importNow]. */
    fun importPresets(ctx: android.content.Context, uri: android.net.Uri) = viewModelScope.launch {
        if (link.demo == null && linkState != Link.Wifi) { pendingImport = uri; message = "Needs Wi-Fi to the pedal"; return@launch }
        pendingImport = null
        busy = "Sending the presets"
        runCatching {
            // the pedal needs the size first; a share from some apps doesn't say it, so copy it here then
            val (size, from) = withContext(Dispatchers.IO) {
                val n = runCatching { ctx.contentResolver.openAssetFileDescriptor(uri, "r")?.use { it.length } }.getOrNull() ?: -1L
                if (n >= 0) n to { ctx.contentResolver.openInputStream(uri)!! }
                else {
                    val f = java.io.File(ctx.cacheDir, "import.zip")
                    ctx.contentResolver.openInputStream(uri)!!.use { i -> f.outputStream().use { i.copyTo(it) } }
                    f.length() to { f.inputStream() }
                }
            }
            if (size > 400L * 1024 * 1024) error("that file is too big")
            val r = link.postStream("/api/preset/import?preview=1", size, 300000, from)
            val pa = r.optJSONArray("presets")
            val fa = r.optJSONArray("files")
            ImportPreview((0 until (pa?.length() ?: 0)).map { pa!!.getJSONObject(it).let { p -> p.optString("title") to p.optBoolean("clash") } },
                (0 until (fa?.length() ?: 0)).map { fa!!.getJSONObject(it).let { f -> f.optString("path") to f.optString("state") } })
        }.onSuccess { busy = null; importPreview = it }
            .onFailure { busy = null; message = "Couldn't read that zip: ${it.message}" }
    }

    /** A zip from another app: to the Presets screen, and on to the pedal (now, or once it is connected). */
    fun openSharedZip(ctx: android.content.Context, uri: android.net.Uri) {
        if (linkState == Link.Wifi || link.demo != null) screen = Screen.Presets
        importPresets(ctx, uri)
    }

    /** Adds the zip the pedal is holding. mode, for a preset whose name is taken: keep (both), replace, skip. */
    fun importNow(mode: String) = viewModelScope.launch {
        importPreview = null
        busy = "Adding presets"
        runCatching { link.post("/api/preset/import?mode=$mode", ByteArray(0), "application/zip", 300000) }
            .onSuccess { r ->
                busy = null
                val n = r.optInt("added")
                message = (if (n == 1) "1 preset added" else "$n presets added") +
                    (r.optInt("replaced").takeIf { it > 0 }?.let { ", $it replaced" } ?: "") +
                    (r.optInt("skipped").takeIf { it > 0 }?.let { ", $it left out" } ?: "")
                runCatching { refreshPresets() }
            }.onFailure { busy = null; message = "Couldn't add presets: ${it.message}" }
    }

    /** True while the log report is being fetched from the pedal. */
    var logsBusy by mutableStateOf(false)

    /** The pedal's log report (every address, name and password taken out on the pedal), shared as a .txt file. */
    fun shareLogs(ctx: android.content.Context) {
        if (logsBusy) return
        logsBusy = true
        viewModelScope.launch {
            runCatching {
                val text = link.getBytes("/api/logs", 60000)
                val stamp = java.text.SimpleDateFormat("yyyy-MM-dd_HHmm", java.util.Locale.US).format(java.util.Date())
                val f = Share.file(ctx, "piStompOrange-logs-$stamp.txt")
                withContext(Dispatchers.IO) { f.writeBytes(text) }
                Share.send(ctx, f, "text/plain", "Send logs")
            }.onFailure { message = if (it is NoKey) "Sign in to the pedal again" else "Couldn't get the logs: ${it.message}" }
            logsBusy = false
        }
    }

    fun exportTerminal(ctx: android.content.Context, text: String) {
        if (text.isBlank()) { message = "Nothing to export yet"; return }
        runCatching {
            val stamp = java.text.SimpleDateFormat("yyyy-MM-dd_HHmm", java.util.Locale.US).format(java.util.Date())
            val f = Share.file(ctx, "${status.name.ifBlank { "pedal" }}-terminal-$stamp.txt")
            f.writeText(text)
            Share.send(ctx, f, "text/plain", "Export terminal")
        }.onFailure { message = "Couldn't export: ${it.message}" }
    }

    fun terminalInput(bytes: ByteArray) { viewModelScope.launch(Dispatchers.IO) { terminal.write(bytes) } }
    fun terminalResize(cols: Int, rows: Int) { viewModelScope.launch(Dispatchers.IO) { terminal.resize(cols, rows) } }
    fun stopTerminal() { termJob?.cancel(); terminal.close(); termJob = null; if (termState == "open" || termState == "connecting") termState = "" }

    /** The clock the live loop and beat displays run on (a fixed one in screenshot tests). */
    var uiClock: () -> Long = System::currentTimeMillis

    // ---------------------------------------------------------------- tone match
    var toneMatch by mutableStateOf(ToneMatchState())
    /** The preset each guitar of the listen on show was saved as (Use this), so a second press doesn't make a copy. */
    val tmUsed = mutableStateMapOf<String, String>()

    fun loadToneMatch() {
        viewModelScope.launch { runCatching { toneMatch = ToneMatchState.from(JSONObject(link.getJson("/api/tonematch"))) } }
    }

    /** listen, use (part, name), try (part, preset), tune (part), amount (value), remove_eq, save (name), reset. */
    fun toneMatchDo(action: String, part: Int? = null, preset: String? = null, value: Int? = null, name: String? = null,
                    id: String? = null, then: (String) -> Unit = {}) {
        viewModelScope.launch {
            runCatching {
                val b = JSONObject().put("action", action)
                part?.let { b.put("part", it) }; preset?.let { b.put("preset", it) }; value?.let { b.put("value", it) }; name?.let { b.put("name", it) }
                id?.let { b.put("id", it) }
                val r = link.post("/api/tonematch", b.toString().toByteArray(), "application/json", 30000)
                if (r.has("state")) toneMatch = ToneMatchState.from(r)
                r.optString("saved").takeIf { it.isNotBlank() }?.let {
                    if (action == "use" && part != null) tmUsed[r.optString("listen") + ":" + part] = it
                    message = "Saved as $it"; then(it); refreshPresets()
                }
            }.onFailure { message = it.message }
        }
    }

    /** Captures of the song's player's own gear, looked up on TONE3000 by themselves when tone match is ready. */
    val rigTones = mutableStateListOf<Tone>()
    /** Captures from [rigTones] put on the pedal (tone id), so the next build can use them. */
    val rigGot = mutableStateListOf<Long>()
    var rigLooking by mutableStateOf(false)
        private set
    private var rigWords = ""

    /** Looks up the player's gear (amps and full rigs, a few of each word), once per set of words. */
    fun lookUpRig(words: List<String>) {
        val key = words.joinToString("|")
        if (key.isBlank() || key == rigWords || !prefs.t3kEnabled || !t3kSignedIn || !loadImages) return
        rigWords = key
        viewModelScope.launch {
            rigLooking = true
            runCatching {
                val found = ArrayList<Tone>()
                for (w in words.take(3)) {
                    found += t3k.browse(ToneGroup.Amps, "trending", w, 1, "", "nam").first.take(2)
                    if (w == words.first()) found += t3k.browse(ToneGroup.AmpCab, "trending", w, 1, "", "nam").first.take(2)
                }
                rigTones.clear(); rigTones.addAll(found.distinctBy { it.id }.take(5))
            }.onFailure { rigWords = "" }
            rigLooking = false
        }
    }

    /** One of [rigTones] onto the pedal: its A2 capture (standard size first; A1 if it has no A2). */
    fun getRigTone(t: Tone) {
        viewModelScope.launch {
            if (linkState != Link.Wifi) { message = "Connect to the pedal over Wi-Fi first"; return@launch }
            runCatching {
                busy = "Looking at ${t.title}…"
                val order = listOf("standard", "lite", "feather", "nano")
                val m = t3k.models(t.id).filter { it.arch in listOf("2", "1") }
                    .minByOrNull { (if (it.arch == "2") 0 else 10) + order.indexOf(it.size).let { i -> if (i < 0) 5 else i } }
                    ?: throw Exception("No NAM capture in ${t.title}")
                busy = "Downloading ${m.name}…"
                val bytes = t3k.download(m)
                busy = "Sending to the pedal…"
                val path = saveOnPedal(t3kFileName(t.title, m, "nam"), bytes)
                if (path.isBlank()) throw Exception("The pedal didn't keep the file. Try again.")
                onPedal[m.id] = path
                if (t.id !in rigGot) rigGot.add(t.id)
                message = "${t.title} is on the pedal"
            }.onFailure { message = it.message }
            busy = null
        }
    }

    /** The famous player's amp, looked up on TONE3000 (the Tones screen, searched). */
    fun searchTone3000(words: String) {
        toneGroup = ToneGroup.Amps; toneSearch = words; screen = Screen.Amps; settingsPage = null
        loadTones(words)
    }

    // ---------------------------------------------------------------- jam
    var jam by mutableStateOf(JamState())
    var jamAt by mutableStateOf(0L)

    fun loadJam() {
        viewModelScope.launch { runCatching { jam = JamState.from(JSONObject(link.getJson("/api/jam"))); jamAt = uiClock() } }
    }

    private suspend fun jamPost(body: JSONObject) {
        val r = link.post("/api/jam", body.toString().toByteArray(), "application/json")
        if (r.has("state")) { jam = JamState.from(r); jamAt = uiClock() }
        if (r.has("error")) message = r.optString("error")
    }

    /** start, stop, fill, toggle (verse and chorus), verse, chorus, arm (start when I play), startstop. */
    fun jamDo(cmd: String) {
        viewModelScope.launch { runCatching { jamPost(JSONObject().put("action", cmd)) }.onFailure { message = it.message } }
    }

    private var jamJob: Job? = null
    fun setJam(style: Int? = null, kit: Int? = null, bass: Int? = null, drums: Float? = null, bassLevel: Float? = null,
               followTempo: Boolean? = null, followChords: Boolean? = null, followDynamics: Boolean? = null,
               stopWithMe: Boolean? = null, countIn: Boolean? = null, drummer: Boolean? = null, ending: Int? = null) {
        val j = jam
        jam = j.copy(style = style ?: j.style, kit = if (style != null && kit == null) -1 else kit ?: j.kit,
            bass = if (style != null && bass == null) -1 else bass ?: j.bass, drums = drums ?: j.drums, bassLevel = bassLevel ?: j.bassLevel,
            followTempo = followTempo ?: j.followTempo, followChords = followChords ?: j.followChords,
            followDynamics = followDynamics ?: j.followDynamics, stopWithMe = stopWithMe ?: j.stopWithMe, countIn = countIn ?: j.countIn,
            drummer = drummer ?: j.drummer, ending = ending ?: j.ending)
        if (style != null) j.styles.getOrNull(style)?.let { if (!j.followTempo) bpm = it.bpm.toDouble() }   // the pedal sets the board tempo itself
        jamJob?.cancel()
        jamJob = viewModelScope.launch {
            if (drums != null || bassLevel != null) delay(150)
            val b = JSONObject()
            style?.let { b.put("style", it) }; kit?.let { b.put("kit", it) }; bass?.let { b.put("bass", it) }
            drums?.let { b.put("drums", it) }; bassLevel?.let { b.put("bass_level", it) }
            followTempo?.let { b.put("follow_tempo", it) }; followChords?.let { b.put("follow_chords", it) }
            followDynamics?.let { b.put("follow_dynamics", it) }; stopWithMe?.let { b.put("stop_with_me", it) }
            countIn?.let { b.put("count_in", it) }; drummer?.let { b.put("drummer", it) }; ending?.let { b.put("ending", it) }
            runCatching { jamPost(b) }.onFailure { message = it.message }
        }
    }

    // ---------------------------------------------------------------- looper
    var looper by mutableStateOf(LooperState())
    /** When [looper] was read: the progress bars move on from it between reads. */
    var looperAt by mutableStateOf(0L)
    var looperSelected by mutableStateOf(0)

    fun loadLooper() {
        viewModelScope.launch { runCatching { looper = LooperState.from(JSONObject(link.getJson("/api/looper"))); looperAt = uiClock() } }
    }

    private suspend fun looperPost(body: JSONObject, path: String = "/api/looper") {
        val r = link.post(path, body.toString().toByteArray(), "application/json")
        if (r.has("tracks")) { looper = LooperState.from(r); looperAt = uiClock() }
    }

    /** A looper command: button (record, overdub, play: what a loop pedal's switch does), stop, undo, redo, clear,
     *  multiply, reverse, half, fade, playall, stopall, clearall. */
    fun looperDo(cmd: String, track: Int = looperSelected) {
        viewModelScope.launch {
            runCatching { looperPost(JSONObject().put("action", cmd).put("track", track)) }.onFailure { message = it.message }
        }
    }

    private var looperJob: Job? = null
    fun setLooper(autorec: Boolean? = null, sync: Boolean? = null, setTempo: Boolean? = null, decay: Float? = null,
                  threshold: Float? = null, level: Pair<Int, Float>? = null, countIn: Boolean? = null, dry: Boolean? = null,
                  bars: Int? = null) {
        val l = looper
        looper = l.copy(autorec = autorec ?: l.autorec, sync = sync ?: l.sync, setTempo = setTempo ?: l.setTempo, countIn = countIn ?: l.countIn,
            dry = dry ?: l.dry, bars = bars ?: l.bars,
            decay = decay ?: l.decay, threshold = threshold ?: l.threshold,
            tracks = level?.let { (k, v) -> l.tracks.mapIndexed { i, t -> if (i == k) t.copy(level = v) else t } } ?: l.tracks)
        looperJob?.cancel()
        looperJob = viewModelScope.launch {
            if (decay != null || threshold != null || level != null) delay(150)
            val b = JSONObject()
            autorec?.let { b.put("autorec", it) }; sync?.let { b.put("sync", it) }; setTempo?.let { b.put("set_tempo", it) }
            countIn?.let { b.put("countin", it) }; dry?.let { b.put("dry", it) }; bars?.let { b.put("bars", it) }
            decay?.let { b.put("decay", it) }; threshold?.let { b.put("threshold", it) }
            level?.let { b.put("track", it.first).put("level", it.second) }
            runCatching { looperPost(b) }.onFailure { message = it.message }
        }
    }

    fun saveLoop(name: String, track: Int = -1) {
        viewModelScope.launch {
            runCatching { link.post("/api/looper/save", JSONObject().put("name", name).put("track", track).toString().toByteArray(), "application/json") }
                .onSuccess { message = "Loop saved on the pedal"; loadLooper() }.onFailure { message = it.message }
        }
    }

    fun loadLoop(name: String, track: Int) {
        viewModelScope.launch {
            runCatching { looperPost(JSONObject().put("name", name).put("track", track), "/api/looper/load") }
                .onSuccess { message = "Loaded into track ${track + 1}: press Play" }.onFailure { message = it.message }
        }
    }

    fun deleteLoop(name: String) {
        viewModelScope.launch {
            runCatching { link.post("/api/looper/delete", JSONObject().put("name", name).toString().toByteArray(), "application/json") }
            loadLooper()
        }
    }

    /** A saved loop to the phone's share sheet (WAV). */
    fun shareLoop(ctx: android.content.Context, name: String) = viewModelScope.launch {
        busy = "Getting the loop"
        runCatching {
            val bytes = link.getBytes("/api/looper/file?name=" + java.net.URLEncoder.encode(name, "UTF-8"), 120000)
            val f = Share.file(ctx, "$name.wav")
            withContext(Dispatchers.IO) { f.writeBytes(bytes) }
            busy = null
            Share.send(ctx, f, "audio/wav", "Share loop")
        }.onFailure { busy = null; message = "Couldn't get the loop: ${it.message}" }
    }

    // ---------------------------------------------------------------- metronome
    var metronome by mutableStateOf(Metronome())

    fun loadMetronome() {
        viewModelScope.launch { runCatching { metronome = Metronome.from(JSONObject(link.getJson("/api/metronome"))) } }
    }

    private var metroJob: Job? = null
    fun setMetronome(on: Boolean? = null, volume: Int? = null, beats: Int? = null, accent: Boolean? = null, sound: String? = null) {
        val m = metronome
        metronome = m.copy(on = on ?: m.on, volume = volume ?: m.volume, beats = beats ?: m.beats, accent = accent ?: m.accent, sound = sound ?: m.sound)
        metroJob?.cancel()
        metroJob = viewModelScope.launch {
            if (volume != null) delay(120)
            val n = metronome
            runCatching {
                link.post("/api/metronome", JSONObject().put("on", n.on).put("volume", n.volume).put("beats", n.beats)
                    .put("accent", n.accent).put("sound", n.sound).toString().toByteArray(), "application/json")
            }.onFailure { message = it.message }
        }
    }

    fun pairBt() {
        viewModelScope.launch {
            runCatching { link.post("/api/btaudio/pair", ByteArray(0)) }
                .onSuccess {
                    message = "Pairing for 2 minutes: pick ${status.name} in Bluetooth"
                    loadBtAudio()
                }
                .onFailure { message = it.message }
        }
    }

    private fun enc(s: String) = java.net.URLEncoder.encode(s, "UTF-8")

    override fun onCleared() {
        ble.stopScan(); ble.disconnect(); link.leave()
        super.onCleared()
    }
}

/** 14 characters from letters and digits that can't be mixed up when read out (no 0/O, 1/l/I). */
fun strongPassword(): String {
    val abc = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    val r = java.security.SecureRandom()
    return (1..14).map { abc[r.nextInt(abc.length)] }.joinToString("")
}
