package com.koubry.pistomporange.ui

import android.annotation.SuppressLint
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.Image
import androidx.compose.ui.res.painterResource
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Bluetooth
import androidx.compose.material.icons.outlined.Wifi
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.koubry.pistomporange.FoundPedal
import com.koubry.pistomporange.Link
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.Screen

// ------------------------------------------------------------------ Pedals
@Composable
fun PedalsScreen(vm: PedalViewModel) {
    var address by remember { mutableStateOf(vm.prefs.manualAddress) }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
    LazyColumn(Modifier.widthIn(max = 560.dp).fillMaxSize().padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item {
            Spacer(Modifier.height(24.dp))
            Image(painterResource(com.koubry.pistomporange.R.drawable.logo_mark), null, Modifier.size(72.dp))
            Spacer(Modifier.height(12.dp))
            Text("piStompOrange", style = T.display.copy(fontSize = T.title.fontSize))
            Text(if (vm.ble.available) "Looking for pedals nearby" else "Turn on Bluetooth to find pedals", style = T.body2)
            Spacer(Modifier.height(12.dp))
        }
        items(vm.found.sortedByDescending { it.rssi }, key = { it.address }) { p -> PedalRow(vm, p) }
        item {
            if (vm.found.isEmpty()) Panel(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp)) {
                    Text("No pedal in range yet", style = T.heading)
                    Text("Power it on and wait about 40 seconds. First boot takes 2 minutes.", style = T.body2)
                }
            }
            Spacer(Modifier.height(8.dp))
            RowButton("Connect without Bluetooth", { vm.connectWifi(null) }, Modifier.fillMaxWidth())
            Spacer(Modifier.height(8.dp))
            RowButton("Try the demo", { vm.startDemo() }, Modifier.fillMaxWidth())
            SectionLabel("Pedal on your own network")
            Row(verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(address, { address = it }, Modifier.weight(1f), singleLine = true,
                    placeholder = { Text("pistomp-xxxx.local or 192.168.1.50", style = T.body2) })
                Spacer(Modifier.width(8.dp))
                RowButton("Go", { if (address.isNotBlank()) vm.connectAddress(address) })
            }
            TextButton(onClick = { vm.screen = Screen.Settings }, modifier = Modifier.padding(top = 8.dp)) {
                Text("App settings", style = T.label.copy(color = C.accent))
            }
        }
    }
    }
}

@Composable
private fun PedalRow(vm: PedalViewModel, p: FoundPedal) {
    Panel(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(8.dp).clip(CircleShape).background(C.ok))
                Spacer(Modifier.width(10.dp))
                Text(p.name, style = T.heading, modifier = Modifier.weight(1f))
                Text(when { p.rssi > -60 -> "Very close"; p.rssi > -75 -> "Near"; else -> "Far" }, style = T.micro)
            }
            Spacer(Modifier.height(12.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                RowButton("Connect", { vm.connectWifi(p) }, Modifier.weight(1f), primary = true)
                RowButton("Stage mode", { vm.connectBluetooth(p) }, Modifier.weight(1f))
            }
        }
    }
}

// ------------------------------------------------------------------ Presets
@Composable
fun PresetsScreen(vm: PedalViewModel) {
    var q by remember { mutableStateOf("") }
    var saveAs by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().padding(horizontal = if (LocalWide.current) 32.dp else 16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
            Text("Presets", style = T.title, modifier = Modifier.weight(1f))
            TextButton(onClick = { vm.savePreset(vm.status.board, false) }) { Text("Save", style = T.label.copy(color = C.accent)) }
            TextButton(onClick = { saveAs = true }) { Text("Save as", style = T.label.copy(color = C.accent)) }
        }
        OutlinedTextField(q, { q = it }, Modifier.fillMaxWidth().padding(vertical = 8.dp), singleLine = true,
            placeholder = { Text("Search presets", style = T.body2) })
        LazyColumn(Modifier.fillMaxSize()) {
            items(vm.presets.filter { q.isBlank() || it.title.contains(q, true) }, key = { it.i }) { p ->
                val active = p.i == vm.currentIndex
                Row(Modifier.fillMaxWidth().height(56.dp).clickable { vm.loadPreset(p) }, verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.width(3.dp).height(28.dp).background(if (active) C.accent else C.bg))
                    Spacer(Modifier.width(12.dp))
                    Text("%02d".format(p.i + 1), style = T.micro, modifier = Modifier.width(28.dp))
                    Text(p.title, style = T.body.copy(color = if (active) C.accent else C.text), maxLines = 1,
                        overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                }
                Box(Modifier.fillMaxWidth().height(1.dp).background(C.line))
            }
        }
    }
    if (saveAs) NameDialog("Save preset as", vm.status.board, "Save", onDismiss = { saveAs = false }) { vm.savePreset(it, true) }
}

// ------------------------------------------------------------------ Amps (TONE3000)
@Composable
fun AmpsScreen(vm: PedalViewModel) {
    if (!vm.prefs.t3kEnabled || !vm.t3kSignedIn) {
        Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
            Text("TONE3000 amps", style = T.title)
            Spacer(Modifier.height(8.dp))
            Text("Connect your TONE3000 account in Settings to browse NAM A2 captures and send them to the pedal.",
                style = T.body2, textAlign = TextAlign.Center)
            Spacer(Modifier.height(16.dp))
            RowButton("Open Settings", { vm.screen = Screen.Settings }, primary = true)
        }
        return
    }
    val tone = vm.openTone
    if (tone != null) {
        Column(Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
            TextButton(onClick = { vm.openTone = null }) { Text("‹ Tones", style = T.label.copy(color = C.accent)) }
            Text(tone.title, style = T.title, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (tone.subtitle.isNotBlank()) Text(tone.subtitle, style = T.micro)
            Text("The pedal runs A2 captures in Lite mode. Use makes it the amp in the NAM presets now.",
                style = T.body2, modifier = Modifier.padding(vertical = 8.dp))
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(vm.toneModels, key = { it.id }) { m ->
                    Panel(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp)) {
                            Text(m.name, style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            val heavy = m.arch == "1" && m.size == "standard"
                            Text(listOf(when (m.arch) { "2" -> "A2"; "1" -> "A1"; else -> m.arch }, m.size).filter { it.isNotBlank() }.joinToString(" · "),
                                style = T.micro.copy(color = if (heavy) C.bad else C.text3))
                            if (heavy) Text("A1 Standard is too heavy for this pedal", style = T.micro.copy(color = C.bad))
                            Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                RowButton("Use", { vm.sendModel(m, true) }, Modifier.weight(1f), primary = true)
                                RowButton("Save to pedal", { vm.sendModel(m, false) }, Modifier.weight(1f))
                            }
                        }
                    }
                }
            }
        }
        return
    }
    var q by remember { mutableStateOf("") }
    var tab by remember { mutableStateOf("trending") }
    LaunchedEffect(Unit) { if (vm.tones.isEmpty()) vm.loadTones("trending") }
    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
        Text("Amps", style = T.title, modifier = Modifier.padding(top = 8.dp))
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Pill("Trending amps", tab == "trending", { tab = "trending"; vm.loadTones("trending") })
            Pill("Favorites", tab == "favorites", { tab = "favorites"; vm.loadTones("favorites") })
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(q, { q = it }, Modifier.weight(1f), singleLine = true, placeholder = { Text("Search A2 tones", style = T.body2) })
            Spacer(Modifier.width(8.dp))
            RowButton("Search", { if (q.isNotBlank()) { tab = "search"; vm.loadTones("search", q) } })
        }
        Spacer(Modifier.height(8.dp))
        LazyColumn {
            items(vm.tones, key = { it.id }) { t ->
                Column(Modifier.fillMaxWidth().clickable { vm.showTone(t) }.padding(vertical = 12.dp)) {
                    Text(t.title, style = T.body, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    if (t.subtitle.isNotBlank()) Text(t.subtitle, style = T.micro, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Box(Modifier.fillMaxWidth().height(1.dp).background(C.line))
            }
        }
    }
}

// ------------------------------------------------------------------ Settings
@Composable
fun SettingsScreen(vm: PedalViewModel, openUrl: (String) -> Unit) {
    val onPedal = vm.linkState == Link.Wifi
    LaunchedEffect(onPedal) { if (onPedal) vm.loadConfig() }
    val c = vm.config
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
    Column(Modifier.widthIn(max = 720.dp).fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
            if (vm.linkState == Link.None) TextButton(onClick = { vm.screen = Screen.Pedals }) { Text("‹", style = T.title) }
            Text("Settings", style = T.title)
        }

        SectionLabel("This phone")
        var psk by remember { mutableStateOf(vm.prefs.hotspotPassword) }
        Field("Hotspot password the app uses", psk, { psk = it }, secret = true)
        RowButton("Save", { if (psk.length >= 8) { vm.prefs.hotspotPassword = psk; vm.message = "Saved" } else vm.message = "Use 8 or more characters" })

        if (onPedal) {
            SectionLabel("Editor")
            Panel(Modifier.fillMaxWidth().clickable { vm.screen = Screen.Classic }) {
                Column(Modifier.padding(14.dp)) {
                    Text("Classic editor", style = T.heading)
                    Text("MOD's full web editor: cables, every plugin setting, MIDI mapping. Best in landscape.", style = T.body2)
                }
            }
        }

        if (onPedal && c.isNotEmpty()) {
            SectionLabel("Pedal Wi-Fi")
            var mode by remember(c) { mutableStateOf(c["PSO_WIFI_MODE"] ?: "auto") }
            var apSsid by remember(c) { mutableStateOf(c["PSO_AP_SSID"] ?: "") }
            var apPsk by remember(c) { mutableStateOf(c["PSO_AP_PSK"] ?: "") }
            var band by remember(c) { mutableStateOf(c["PSO_AP_BAND"] ?: "bg") }
            var cSsid by remember(c) { mutableStateOf(c["PSO_CLIENT_SSID"] ?: "") }
            var cPsk by remember(c) { mutableStateOf(c["PSO_CLIENT_PSK"] ?: "") }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("auto" to "Auto", "ap" to "Hotspot", "client" to "Join only").forEach { (k, l) -> Pill(l, mode == k, { mode = k }) }
            }
            Text("Auto joins the network below when it's in range (your phone's hotspot or home Wi-Fi), otherwise it starts the pedal's hotspot.",
                style = T.micro, modifier = Modifier.padding(vertical = 8.dp))
            Field("Hotspot name (empty = ${vm.status.name})", apSsid, { apSsid = it })
            Field("Hotspot password", apPsk, { apPsk = it }, secret = true)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(vertical = 6.dp)) {
                Pill("2.4 GHz", band == "bg", { band = "bg" }); Pill("5 GHz", band == "a", { band = "a" })
            }
            Field("Network to join", cSsid, { cSsid = it })
            Field("Its password", cPsk, { cPsk = it }, secret = true)
            RowButton("Save Wi-Fi", {
                if (apPsk.length < 8) vm.message = "Hotspot password needs 8 or more characters"
                else vm.saveConfig(mapOf("PSO_WIFI_MODE" to mode, "PSO_AP_SSID" to apSsid, "PSO_AP_PSK" to apPsk, "PSO_AP_BAND" to band,
                    "PSO_AP_CHANNEL" to (if (band == "a") "36" else "6"), "PSO_CLIENT_SSID" to cSsid, "PSO_CLIENT_PSK" to cPsk))
            }, primary = true)

            SectionLabel("Audio buffer")
            val buf = c["PSO_BUFFER"] ?: "auto"
            Text("Auto finds the lowest latency that stays clean. Changes apply at the next audio start.", style = T.micro)
            Row(Modifier.horizontalScroll(rememberScrollState()).padding(vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("auto", "64x3", "128x2", "128x3", "256x3").forEach { b -> Pill(b, buf == b, { vm.saveConfig(mapOf("PSO_BUFFER" to b)) }) }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                RowButton("Apply now", { vm.command("apply") })
                RowButton("Reset tuning", { vm.command("tune:reset") })
            }
            Text("Now ${vm.status.buffer} · %.1f ms · %d dropouts since boot".format(vm.status.latency, vm.status.xruns),
                style = T.micro, modifier = Modifier.padding(top = 8.dp))
        }

        if (onPedal) {
            SectionLabel("Bluetooth audio in")
            LaunchedEffect(Unit) { vm.loadBtAudio() }
            BtAudioPanel(vm)
        }

        SectionLabel("TONE3000")
        var enabled by remember { mutableStateOf(vm.prefs.t3kEnabled) }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Browse and send NAM captures", style = T.body, modifier = Modifier.weight(1f))
            Switch(enabled, { enabled = it; vm.prefs.t3kEnabled = it },
                colors = SwitchDefaults.colors(checkedTrackColor = C.accent, checkedThumbColor = C.onAccent,
                    uncheckedTrackColor = C.surface3, uncheckedThumbColor = C.text3, uncheckedBorderColor = C.line))
        }
        if (enabled) {
            var key by remember { mutableStateOf(if (vm.prefs.t3kKeyIsCustom) vm.prefs.t3kKey else "") }
            Field("Publishable key (empty = community key)", key, { key = it })
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (vm.t3kSignedIn) RowButton("Disconnect", { vm.t3kSignOut() }, danger = true)
                else RowButton("Connect", { vm.prefs.t3kKey = key; vm.t3kConnect(openUrl) }, primary = true)
                RowButton("Save key", { vm.prefs.t3kKey = key; vm.message = "Key saved" })
            }
            Text(if (vm.t3kSignedIn) "Connected" else "Not connected", style = T.micro.copy(color = if (vm.t3kSignedIn) C.ok else C.text3),
                modifier = Modifier.padding(top = 6.dp))
        }

        if (onPedal) {
            SectionLabel("Pedal")
            Text("${vm.status.name} · ${vm.status.version} · ${vm.status.variant}", style = T.body2)
            Text("Kernel ${vm.status.kernel} · interface ${vm.status.interfaceName.ifBlank { "none" }}", style = T.micro)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 10.dp)) {
                RowButton("Reboot", { vm.power("reboot") })
                RowButton("Power off", { vm.power("poweroff") }, danger = true)
            }
        }
        Spacer(Modifier.height(32.dp))
    }
    }
}

@Composable
private fun Field(label: String, value: String, onChange: (String) -> Unit, secret: Boolean = false) {
    OutlinedTextField(value, onChange, Modifier.fillMaxWidth().padding(vertical = 4.dp), singleLine = true,
        label = { Text(label, style = T.micro) },
        visualTransformation = if (secret) PasswordVisualTransformation() else androidx.compose.ui.text.input.VisualTransformation.None)
}

// ------------------------------------------------------------------ Classic editor (mod-ui)
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun ClassicEditor(vm: PedalViewModel) {
    DisposableEffect(Unit) {
        vm.link.bindForWebView()
        onDispose { vm.link.unbind() }
    }
    Column(Modifier.fillMaxSize()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = { vm.screen = Screen.Board }) { Text("‹ Board", style = T.label.copy(color = C.accent)) }
            Text("Classic editor", style = T.heading)
        }
        if (vm.demo) {
            Text("The classic editor runs on the pedal itself. Connect a real pedal to open it.", style = T.body2,
                modifier = Modifier.padding(16.dp))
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
                webViewClient = WebViewClient()
                loadUrl(vm.link.webUrl)
            }
        })
    }
}
