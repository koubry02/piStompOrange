package com.koubry.pistomporange.ui

import android.annotation.SuppressLint
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.koubry.pistomporange.FoundPedal
import com.koubry.pistomporange.Link
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.R
import com.koubry.pistomporange.Screen

/** Screen title with an optional back arrow and trailing actions. */
@Composable
fun Header(title: String, onBack: (() -> Unit)? = null, actions: @Composable () -> Unit = {}) {
    Row(Modifier.fillMaxWidth().height(64.dp).padding(start = if (onBack != null) 4.dp else 16.dp, end = 4.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (onBack != null) IconBtn(Icons.AutoMirrored.Outlined.ArrowBack, "Back", onBack, tint = C.text)
        Text(title, style = T.title, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        actions()
    }
}

@Composable
fun Field(label: String, value: String, onChange: (String) -> Unit, secret: Boolean = false, modifier: Modifier = Modifier) {
    OutlinedTextField(value, onChange, modifier.fillMaxWidth().padding(vertical = 4.dp), singleLine = true, textStyle = T.body,
        label = { Text(label, style = T.small) }, shape = R4,
        visualTransformation = if (secret) PasswordVisualTransformation() else VisualTransformation.None,
        colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = C.line, focusedBorderColor = C.text2,
            focusedLabelColor = C.text2, cursorColor = C.accent))
}

// ------------------------------------------------------------------ Connect
@Composable
fun PedalsScreen(vm: PedalViewModel) {
    var address by remember { mutableStateOf(vm.prefs.manualAddress) }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        LazyColumn(Modifier.widthIn(max = 560.dp).fillMaxSize().padding(horizontal = 16.dp)) {
            item {
                Row(Modifier.padding(top = 32.dp, bottom = 28.dp), verticalAlignment = Alignment.CenterVertically) {
                    Image(painterResource(R.drawable.logo_mark), null, Modifier.size(52.dp))
                    Spacer(Modifier.width(14.dp))
                    Text("piStompOrange", style = T.title)
                }
                Text("Pedals nearby", style = T.heading)
                Spacer(Modifier.height(4.dp))
            }
            items(vm.found.sortedByDescending { it.rssi }, key = { it.address }) { p -> PedalRow(vm, p); Hairline() }
            item {
                if (vm.found.isEmpty()) Row(Modifier.padding(vertical = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                    if (vm.ble.available) {
                        CircularProgressIndicator(Modifier.size(18.dp), color = C.text3, strokeWidth = 2.dp)
                        Spacer(Modifier.width(12.dp))
                    }
                    Text(if (vm.ble.available) "Searching. A pedal shows up about 40 seconds after power-on (2 minutes the first time)."
                        else "Turn on Bluetooth to find pedals, or connect by Wi-Fi below.", style = T.body2)
                }
                Spacer(Modifier.height(20.dp))
                Btn("Join the pedal's Wi-Fi", { vm.connectWifi(null) }, Modifier.fillMaxWidth())
                Spacer(Modifier.height(8.dp))
                Btn("Try the demo", { vm.startDemo() }, Modifier.fillMaxWidth())
                SectionHeader("Pedal on another network")
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Field("Address", address, { address = it }, modifier = Modifier.weight(1f))
                    Spacer(Modifier.width(8.dp))
                    Btn("Connect", { if (address.isNotBlank()) vm.connectAddress(address) }, enabled = address.isNotBlank())
                }
                Text("For example pistomp-4f2a.local or 192.168.1.50", style = T.small)
                Spacer(Modifier.height(24.dp))
                ListRow("App settings", chevron = true, onClick = { vm.go(Screen.Settings) })
                Spacer(Modifier.height(24.dp))
            }
        }
    }
}

@Composable
private fun PedalRow(vm: PedalViewModel, p: FoundPedal) {
    Row(Modifier.fillMaxWidth().heightIn(min = 72.dp).clickable { vm.connectWifi(p) }.padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(p.name, style = T.heading)
            Text(when { p.rssi > -60 -> "Right here"; p.rssi > -75 -> "Close"; else -> "Far away" }, style = T.body2)
        }
        Text("Stage mode", style = T.button.copy(color = C.text2),
            modifier = Modifier.clickable { vm.connectBluetooth(p) }.padding(horizontal = 12.dp, vertical = 14.dp))
        Btn("Connect", { vm.connectWifi(p) }, kind = Kind.Primary)
    }
}

// ------------------------------------------------------------------ Presets
@Composable
fun PresetsScreen(vm: PedalViewModel) {
    var q by remember { mutableStateOf("") }
    var saveAs by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize()) {
        Header("Presets") {
            SmallButton("Save", primary = vm.boardEdited) { vm.savePreset(vm.status.board, false) }
            Box {
                IconBtn(Icons.Outlined.MoreVert, "More", { menu = true })
                DropdownMenu(menu, { menu = false }, containerColor = C.raised) {
                    MenuItem("Save as new preset") { menu = false; saveAs = true }
                }
            }
        }
        SearchField(q, { q = it }, "Search presets", Modifier.padding(horizontal = 16.dp))
        Spacer(Modifier.height(8.dp))
        LazyColumn(Modifier.fillMaxSize()) {
            items(vm.presets.filter { q.isBlank() || it.title.contains(q, true) }, key = { it.i }) { p ->
                val on = p.i == vm.currentIndex
                Row(Modifier.fillMaxWidth().height(56.dp).background(if (on) C.raised else C.bg).clickable { vm.loadPreset(p) }
                    .padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text("%02d".format(p.i + 1), style = T.value.copy(color = if (on) C.accent else C.text3), modifier = Modifier.width(40.dp))
                    Text(p.title, style = T.body.copy(color = if (on) C.accent else C.text), maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f))
                    if (on && vm.boardEdited) Text("Edited", style = T.small.copy(color = C.text2))
                }
            }
        }
    }
    if (saveAs) NameDialog("Save as new preset", vm.status.board, "Save", onDismiss = { saveAs = false }) { vm.savePreset(it, true) }
}

// ------------------------------------------------------------------ Amps (TONE3000)
@Composable
fun AmpsScreen(vm: PedalViewModel) {
    if (!vm.prefs.t3kEnabled || !vm.t3kSignedIn) {
        Column(Modifier.fillMaxSize()) {
            Header("Amps")
            Column(Modifier.padding(horizontal = 16.dp)) {
                Text("Get amp captures from TONE3000", style = T.heading)
                Spacer(Modifier.height(6.dp))
                Text("Browse thousands of NAM captures of real amps and send them straight to the pedal. It needs a free TONE3000 account.",
                    style = T.body2)
                Spacer(Modifier.height(16.dp))
                Btn("Connect TONE3000", { vm.go(Screen.Settings) }, kind = Kind.Primary)
            }
        }
        return
    }
    val tone = vm.openTone
    if (tone != null) {
        Column(Modifier.fillMaxSize()) {
            Header(tone.title, onBack = { vm.openTone = null })
            if (tone.subtitle.isNotBlank()) Text(tone.subtitle, style = T.body2, modifier = Modifier.padding(horizontal = 16.dp))
            LazyColumn(Modifier.fillMaxSize().padding(top = 8.dp)) {
                items(vm.toneModels, key = { it.id }) { m ->
                    val heavy = m.arch == "1" && m.size == "standard"
                    Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp)) {
                        Text(m.name, style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text(if (heavy) "Too heavy for this pedal (A1 standard)"
                            else listOf(when (m.arch) { "2" -> "A2"; "1" -> "A1"; else -> m.arch }, m.size).filter { it.isNotBlank() }.joinToString(", "),
                            style = T.body2.copy(color = if (heavy) C.bad else C.text2))
                        if (!heavy) Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Btn("Play it now", { vm.sendModel(m, true) }, Modifier.weight(1f), kind = Kind.Primary)
                            Btn("Save to pedal", { vm.sendModel(m, false) }, Modifier.weight(1f))
                        }
                    }
                    Hairline(Modifier.padding(horizontal = 16.dp))
                }
            }
        }
        return
    }
    var q by remember { mutableStateOf("") }
    var tab by remember { mutableStateOf(0) }
    LaunchedEffect(Unit) { if (vm.tones.isEmpty()) vm.loadTones("trending") }
    Column(Modifier.fillMaxSize()) {
        Header("Amps")
        Column(Modifier.padding(horizontal = 16.dp)) {
            Segmented(listOf("Trending", "Favorites"), tab, { i -> tab = i; q = ""; vm.loadTones(if (i == 0) "trending" else "favorites") })
            Spacer(Modifier.height(10.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                SearchField(q, { q = it }, "Search A2 captures", Modifier.weight(1f))
                Spacer(Modifier.width(8.dp))
                Btn("Search", { if (q.isNotBlank()) vm.loadTones("search", q) }, enabled = q.isNotBlank())
            }
        }
        LazyColumn(Modifier.fillMaxSize().padding(top = 8.dp)) {
            items(vm.tones, key = { it.id }) { t ->
                ListRow(t.title, Modifier.padding(horizontal = 16.dp), detail = t.subtitle.ifBlank { null }, chevron = true,
                    onClick = { vm.showTone(t) })
                Hairline(Modifier.padding(horizontal = 16.dp))
            }
        }
    }
}

// ------------------------------------------------------------------ Settings
@Composable
fun SettingsScreen(vm: PedalViewModel, openUrl: (String) -> Unit) {
    val onPedal = vm.linkState == Link.Wifi
    val connected = vm.linkState != Link.None && vm.linkState != Link.Connecting
    LaunchedEffect(onPedal) { if (onPedal) { vm.loadConfig(); vm.loadBtAudio() } }
    val c = vm.config
    var confirmPower by remember { mutableStateOf<String?>(null) }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        Column(Modifier.widthIn(max = 720.dp).fillMaxSize()) {
            Header("Settings", onBack = if (!connected) ({ vm.go(Screen.Pedals) }) else null)
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
                if (connected) {
                    Text("Pedal", style = T.heading, modifier = Modifier.padding(top = 4.dp, bottom = 4.dp))
                    ListRow(vm.status.name.ifBlank { "piStomp" }, detail = if (vm.demo) "Demo pedal" else
                        "${if (vm.linkState == Link.Bluetooth) "Bluetooth" else "Wi-Fi"}${vm.status.version.takeIf { it.isNotBlank() }?.let { ", $it" } ?: ""}",
                        value = "Status", chevron = true, onClick = { vm.systemOpen = true })
                    Hairline()
                    if (onPedal) { ListRow("Classic editor", detail = "MOD's full web editor: cables, every setting, MIDI.", chevron = true,
                        onClick = { vm.go(Screen.Classic) }); Hairline() }
                    ListRow("Disconnect", titleColor = C.bad, onClick = { vm.disconnect() })
                }

                if (onPedal && c.isNotEmpty()) {
                    SectionHeader("Pedal Wi-Fi")
                    var mode by remember(c) { mutableStateOf(c["PSO_WIFI_MODE"] ?: "auto") }
                    var apSsid by remember(c) { mutableStateOf(c["PSO_AP_SSID"] ?: "") }
                    var apPsk by remember(c) { mutableStateOf(c["PSO_AP_PSK"] ?: "") }
                    var band by remember(c) { mutableStateOf(c["PSO_AP_BAND"] ?: "bg") }
                    var cSsid by remember(c) { mutableStateOf(c["PSO_CLIENT_SSID"] ?: "") }
                    var cPsk by remember(c) { mutableStateOf(c["PSO_CLIENT_PSK"] ?: "") }
                    val modes = listOf("auto", "ap", "client")
                    Segmented(listOf("Auto", "Own hotspot", "Join a network"), modes.indexOf(mode).coerceAtLeast(0), { mode = modes[it] })
                    Text(when (mode) {
                        "ap" -> "The pedal always makes its own hotspot."
                        "client" -> "The pedal only joins the network below."
                        else -> "Joins the network below when it's in range (your phone's hotspot or home Wi-Fi), otherwise makes its own hotspot."
                    }, style = T.body2, modifier = Modifier.padding(vertical = 8.dp))
                    if (mode != "client") {
                        Field("Hotspot name (empty uses ${vm.status.name})", apSsid, { apSsid = it })
                        Field("Hotspot password", apPsk, { apPsk = it }, secret = true)
                        Segmented(listOf("2.4 GHz", "5 GHz"), if (band == "a") 1 else 0, { band = if (it == 1) "a" else "bg" },
                            Modifier.padding(vertical = 6.dp))
                    }
                    if (mode != "ap") {
                        Field("Network to join", cSsid, { cSsid = it })
                        Field("Its password", cPsk, { cPsk = it }, secret = true)
                    }
                    Btn("Save Wi-Fi", {
                        if (mode != "client" && apPsk.length < 8) vm.message = "The hotspot password needs 8 or more characters"
                        else vm.saveConfig(mapOf("PSO_WIFI_MODE" to mode, "PSO_AP_SSID" to apSsid, "PSO_AP_PSK" to apPsk, "PSO_AP_BAND" to band,
                            "PSO_AP_CHANNEL" to (if (band == "a") "36" else "6"), "PSO_CLIENT_SSID" to cSsid, "PSO_CLIENT_PSK" to cPsk))
                    }, Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Primary)

                    SectionHeader("Audio buffer")
                    val bufs = listOf("auto", "64x3", "128x2", "128x3", "256x3")
                    Segmented(listOf("Auto", "64x3", "128x2", "128x3", "256x3"), bufs.indexOf(c["PSO_BUFFER"] ?: "auto").coerceAtLeast(0),
                        { vm.saveConfig(mapOf("PSO_BUFFER" to bufs[it])) })
                    Text("Now %s, %.1f ms. Auto finds the lowest latency that plays clean. A change applies the next time audio starts."
                        .format(vm.status.buffer, vm.status.latency), style = T.body2, modifier = Modifier.padding(vertical = 8.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Btn("Restart audio now", { vm.command("apply") }, Modifier.weight(1f))
                        Btn("Forget learned buffer", { vm.command("tune:reset") }, Modifier.weight(1f))
                    }
                }

                if (onPedal) {
                    SectionHeader("Bluetooth audio in")
                    BtAudioSection(vm)
                }

                SectionHeader("TONE3000")
                var enabled by remember { mutableStateOf(vm.prefs.t3kEnabled) }
                ListRow("Amp captures from TONE3000", detail = if (vm.t3kSignedIn) "Connected" else "Not connected",
                    trailing = { Toggle(enabled, { enabled = it; vm.prefs.t3kEnabled = it }) })
                if (enabled) {
                    var key by remember { mutableStateOf(if (vm.prefs.t3kKeyIsCustom) vm.prefs.t3kKey else "") }
                    Field("Your own publishable key (optional)", key, { key = it })
                    Row(Modifier.padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (vm.t3kSignedIn) Btn("Sign out", { vm.t3kSignOut() }, Modifier.weight(1f), kind = Kind.Danger)
                        else Btn("Connect", { vm.prefs.t3kKey = key; vm.t3kConnect(openUrl) }, Modifier.weight(1f), kind = Kind.Primary)
                        Btn("Save key", { vm.prefs.t3kKey = key; vm.message = "Key saved" }, Modifier.weight(1f))
                    }
                }

                SectionHeader("This phone")
                var psk by remember { mutableStateOf(vm.prefs.hotspotPassword) }
                Field("Pedal hotspot password", psk, { psk = it }, secret = true)
                Btn("Save", { if (psk.length >= 8) { vm.prefs.hotspotPassword = psk; vm.message = "Saved" } else vm.message = "Use 8 or more characters" },
                    Modifier.padding(top = 6.dp))

                if (onPedal) {
                    SectionHeader("Power")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Btn("Restart pedal", { confirmPower = "reboot" }, Modifier.weight(1f))
                        Btn("Shut down", { confirmPower = "poweroff" }, Modifier.weight(1f), kind = Kind.Danger)
                    }
                }
                Spacer(Modifier.height(40.dp))
            }
        }
    }
    confirmPower?.let { a ->
        Confirm(if (a == "reboot") "Restart the pedal?" else "Shut the pedal down?",
            if (a == "reboot") "Sound stops for about 40 seconds." else "Sound stops. Unplug the power when the light stops blinking.",
            if (a == "reboot") "Restart" else "Shut down", { vm.power(a) }, { confirmPower = null }, danger = a != "reboot")
    }
}

// ------------------------------------------------------------------ Pedal status
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SystemSheet(vm: PedalViewModel) {
    val s = vm.status
    ModalBottomSheet(onDismissRequest = { vm.systemOpen = false }, containerColor = C.cell,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp).navigationBarsPadding().padding(bottom = 16.dp)) {
            Text(s.name.ifBlank { "Pedal" }, style = T.title)
            Text(if (vm.demo) "Demo pedal" else listOf(if (vm.linkState == Link.Bluetooth) "Bluetooth" else "Wi-Fi", s.ssid, s.ip)
                .filter { it.isNotBlank() }.joinToString(", "), style = T.body2)
            Spacer(Modifier.height(8.dp))
            val load = s.dsp ?: s.cpu
            listOf(
                Triple("Latency", "%.1f ms (%s)".format(s.latency, s.buffer), C.text),
                Triple("DSP load", "%.0f%%".format(load), if (load > 85) C.bad else if (load > 70) C.warn else C.text),
                Triple("Dropouts, last 15 min", "${s.xruns15}", if (s.xruns15 > 0) C.warn else C.text),
                Triple("Dropouts since start", "${s.xruns}", C.text),
                Triple("Temperature", "%.0f °C".format(s.temp), if (s.temp > 75) C.warn else C.text),
                Triple("Audio interface", s.interfaceName.ifBlank { if (s.interfaceOk) "Connected" else "None" }, if (s.interfaceOk) C.text else C.bad),
                Triple("Image", listOf(s.version, s.variant).filter { it.isNotBlank() }.joinToString(" ").ifBlank { "–" }, C.text),
                Triple("Kernel", s.kernel.ifBlank { "–" }, C.text),
            ).forEach { (k, v, col) -> ListRow(k, value = v, valueColor = col); Hairline() }
            if (s.pending) Btn("Use the safer buffer (%.1f ms)".format(s.pendingLatency ?: 0.0), { vm.command("apply") },
                Modifier.fillMaxWidth().padding(top = 12.dp), kind = Kind.Primary)
            Btn("Disconnect", { vm.systemOpen = false; vm.disconnect() }, Modifier.fillMaxWidth().padding(top = 12.dp), kind = Kind.Danger)
        }
    }
}

// ------------------------------------------------------------------ Classic editor (mod-ui)
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun ClassicEditor(vm: PedalViewModel) {
    DisposableEffect(Unit) {
        vm.link.bindForWebView()
        onDispose { vm.link.unbind() }
    }
    var web by remember { mutableStateOf<WebView?>(null) }
    var canBack by remember { mutableStateOf(false) }
    // Back walks the editor's own history first, then returns to Settings.
    BackHandler(enabled = canBack) { web?.goBack() }
    Column(Modifier.fillMaxSize()) {
        Header("Classic editor", onBack = { vm.go(Screen.Settings) })
        if (vm.demo) {
            Text("The classic editor runs on the pedal. Connect a real pedal to open it.", style = T.body2, modifier = Modifier.padding(16.dp))
            return@Column
        }
        AndroidView(modifier = Modifier.fillMaxSize(), factory = { ctx ->
            WebView(ctx).apply {
                settings.javaScriptEnabled = true
                settings.domStorageEnabled = true
                settings.useWideViewPort = true
                settings.loadWithOverviewMode = true
                settings.builtInZoomControls = true
                settings.displayZoomControls = false
                setBackgroundColor(android.graphics.Color.BLACK)
                webViewClient = object : WebViewClient() {
                    override fun doUpdateVisitedHistory(view: WebView?, url: String?, isReload: Boolean) { canBack = view?.canGoBack() == true }
                }
                loadUrl(vm.link.webUrl)
                web = this
            }
        })
    }
}
