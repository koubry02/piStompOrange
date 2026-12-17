package com.koubry.pistomporange.ui

import android.annotation.SuppressLint
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bluetooth
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.GraphicEq
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material.icons.filled.Speaker
import androidx.compose.material.icons.filled.Wifi
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.koubry.pistomporange.FoundPedal
import com.koubry.pistomporange.Link
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.Screen

private val Orange = Color(0xFFFF7A1A)
private val Bg = Color(0xFF0E0F12)
private val Surface = Color(0xFF181A1F)
private val Muted = Color(0xFF9AA0A6)
private val Good = Color(0xFF3DDC84)
private val Bad = Color(0xFFFF5252)

private val Colors = darkColorScheme(
    primary = Orange, onPrimary = Color.Black, background = Bg, surface = Surface,
    surfaceVariant = Color(0xFF22252B), onSurface = Color(0xFFECEDEE), secondary = Orange,
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun App(vm: PedalViewModel, openUrl: (String) -> Unit) {
    MaterialTheme(colorScheme = Colors) {
        val snack = remember { SnackbarHostState() }
        LaunchedEffect(vm.message) {
            vm.message?.let { snack.showSnackbar(it); vm.message = null }
        }
        val connected = vm.linkState == Link.Wifi || vm.linkState == Link.Bluetooth
        Scaffold(
            containerColor = Bg,
            snackbarHost = { SnackbarHost(snack) },
            topBar = {
                TopAppBar(
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = Bg),
                    title = {
                        Column {
                            Text(if (connected) vm.status.name.ifBlank { "piStomp" } else "piStompOrange", fontWeight = FontWeight.Bold)
                            if (connected) Text(
                                (if (vm.linkState == Link.Bluetooth) "Bluetooth (stage mode)" else "Wi-Fi") +
                                    " · " + (if (vm.status.variant == "rt") "v0.2 rt" else "v0.1 stable"),
                                fontSize = 12.sp, color = Muted)
                        }
                    },
                    actions = {
                        if (connected) IconButton(onClick = { vm.disconnect() }) { Icon(Icons.Filled.Close, "Disconnect") }
                    },
                )
            },
            bottomBar = {
                if (connected) NavigationBar(containerColor = Surface) {
                    NavItem(vm, Screen.Live, "Live", Icons.Filled.GraphicEq)
                    if (vm.linkState == Link.Wifi) {
                        NavItem(vm, Screen.Edit, "Edit", Icons.Filled.Edit)
                        NavItem(vm, Screen.Amps, "Amps", Icons.Filled.Speaker)
                    }
                    NavItem(vm, Screen.Settings, "Settings", Icons.Filled.Settings)
                }
            },
        ) { pad ->
            Box(Modifier.padding(pad).fillMaxSize()) {
                when (if (connected) vm.screen else if (vm.screen == Screen.Settings) Screen.Settings else Screen.Pedals) {
                    Screen.Pedals -> PedalsScreen(vm)
                    Screen.Live -> LiveScreen(vm)
                    Screen.Edit -> EditScreen(vm)
                    Screen.Amps -> AmpsScreen(vm)
                    Screen.Settings -> SettingsScreen(vm, openUrl)
                }
                vm.busy?.let { BusyOverlay(it) }
                vm.deviceCode?.let { dc ->
                    AlertDialog(
                        onDismissRequest = {},
                        confirmButton = { TextButton(onClick = { openUrl(dc.verifyUrlComplete) }) { Text("Open tone3000.com") } },
                        title = { Text("Connect TONE3000") },
                        text = {
                            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
                                Text("Confirm this code on tone3000.com/activate:", color = Muted)
                                Spacer(Modifier.height(12.dp))
                                Text(dc.userCode, fontSize = 34.sp, fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Bold, color = Orange)
                                Spacer(Modifier.height(12.dp))
                                Text("This window closes by itself once you confirm.", color = Muted, fontSize = 12.sp)
                            }
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun androidx.compose.foundation.layout.RowScope.NavItem(
    vm: PedalViewModel, s: Screen, label: String, icon: androidx.compose.ui.graphics.vector.ImageVector,
) {
    NavigationBarItem(selected = vm.screen == s, onClick = { vm.screen = s },
        icon = { Icon(icon, label) }, label = { Text(label) })
}

@Composable
private fun BusyOverlay(text: String) {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Card(colors = CardDefaults.cardColors(containerColor = Surface)) {
            Row(Modifier.padding(20.dp), verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.size(24.dp), color = Orange, strokeWidth = 3.dp)
                Spacer(Modifier.width(16.dp))
                Text(text)
            }
        }
    }
}

// ------------------------------------------------------------------ Pedals
@Composable
private fun PedalsScreen(vm: PedalViewModel) {
    var address by remember { mutableStateOf(vm.prefs.manualAddress) }
    Column(Modifier.fillMaxSize().padding(16.dp)) {
        Text("Pedals nearby", style = MaterialTheme.typography.titleLarge)
        Text(if (vm.ble.available) "Searching over Bluetooth…" else "Bluetooth is off: turn it on to find pedals",
            color = Muted, fontSize = 13.sp)
        Spacer(Modifier.height(12.dp))
        LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(vm.found.sortedByDescending { it.rssi }, key = { it.address }) { p -> PedalCard(vm, p) }
            item {
                Spacer(Modifier.height(8.dp))
                OutlinedButton(onClick = { vm.connectWifi(null) }, modifier = Modifier.fillMaxWidth()) {
                    Icon(Icons.Filled.Wifi, null); Spacer(Modifier.width(8.dp)); Text("Connect without Bluetooth")
                }
                Spacer(Modifier.height(16.dp))
                Text("Pedal on your own Wi-Fi or Ethernet", color = Muted, fontSize = 13.sp)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    OutlinedTextField(address, { address = it }, Modifier.weight(1f), singleLine = true,
                        placeholder = { Text("192.168.1.50 or pistomp-xxxx.local") })
                    Spacer(Modifier.width(8.dp))
                    Button(onClick = { vm.connectAddress(address) }, enabled = address.isNotBlank()) { Text("Go") }
                }
                Spacer(Modifier.height(16.dp))
                TextButton(onClick = { vm.screen = Screen.Settings }) { Text("App settings") }
            }
        }
    }
}

@Composable
private fun PedalCard(vm: PedalViewModel, p: FoundPedal) {
    Card(colors = CardDefaults.cardColors(containerColor = Surface), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(p.name, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                Text(signal(p.rssi), color = Muted, fontSize = 12.sp)
            }
            Spacer(Modifier.height(12.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { vm.connectWifi(p) }, modifier = Modifier.weight(1f)) {
                    Icon(Icons.Filled.Wifi, null); Spacer(Modifier.width(6.dp)); Text("Connect")
                }
                OutlinedButton(onClick = { vm.connectBluetooth(p) }, modifier = Modifier.weight(1f)) {
                    Icon(Icons.Filled.Bluetooth, null); Spacer(Modifier.width(6.dp)); Text("Stage")
                }
            }
        }
    }
}

private fun signal(rssi: Int) = when {
    rssi > -60 -> "very close"
    rssi > -75 -> "near"
    else -> "far"
}

// ------------------------------------------------------------------ Live
@Composable
private fun LiveScreen(vm: PedalViewModel) {
    val s = vm.status
    Column(Modifier.fillMaxSize().padding(horizontal = 12.dp)) {
        Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Stat("Latency", "%.1f ms".format(s.latency), s.buffer)
            Stat("CPU", "%.0f%%".format(s.cpu), if (s.cpu > 85) "high" else "audio cores", if (s.cpu > 85) Bad else null)
            Stat("Temp", "%.0f°C".format(s.temp), if (s.temp > 75) "hot" else "ok", if (s.temp > 75) Bad else null)
            Stat("Dropouts", "${s.xruns15}", "last 15 min", if (s.xruns15 > 0) Bad else Good)
        }
        if (!s.interfaceOk && vm.linkState == Link.Wifi) Banner("No audio interface detected: plug the Scarlett into the USB-A port.")
        if (s.pending) {
            Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF2A2116)), modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
                Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        "New buffer ready" + (s.pendingLatency?.let { " (%.1f ms)".format(it) } ?: "") +
                            ". Applies at next power-on, or now (5 s of silence).",
                        Modifier.weight(1f), fontSize = 13.sp)
                    TextButton(onClick = { vm.command("apply") }) { Text("Apply") }
                }
            }
        }
        Text(s.board.ifBlank { "—" }, style = MaterialTheme.typography.headlineSmall, color = Orange,
            maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(vertical = 6.dp))
        LazyVerticalGrid(GridCells.Adaptive(150.dp), Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp),
            contentPadding = PaddingValues(bottom = 8.dp)) {
            items(vm.presets, key = { it.i }) { p ->
                val active = p.i == vm.currentIndex
                Card(
                    colors = CardDefaults.cardColors(containerColor = if (active) Orange else Surface),
                    border = if (active) null else BorderStroke(1.dp, Color(0xFF2C2F36)),
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.fillMaxWidth().height(84.dp).clickable { vm.loadPreset(p) },
                ) {
                    Box(Modifier.fillMaxSize().padding(10.dp), contentAlignment = Alignment.Center) {
                        Text(p.title, textAlign = TextAlign.Center, fontWeight = FontWeight.SemiBold, fontSize = 17.sp,
                            color = if (active) Color.Black else Color.White, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    }
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { vm.command("prev") }, Modifier.weight(1f).height(56.dp),
                colors = ButtonDefaults.buttonColors(containerColor = Surface, contentColor = Color.White)) {
                Icon(Icons.Filled.SkipPrevious, null)
            }
            Button(onClick = { vm.command("next") }, Modifier.weight(1f).height(56.dp),
                colors = ButtonDefaults.buttonColors(containerColor = Surface, contentColor = Color.White)) {
                Icon(Icons.Filled.SkipNext, null)
            }
            OutlinedButton(onClick = { vm.stageMode(vm.linkState != Link.Bluetooth) }, Modifier.weight(1.4f).height(56.dp)) {
                Text(if (vm.linkState == Link.Bluetooth) "Wi-Fi on" else "Stage mode", fontSize = 13.sp)
            }
        }
    }
}

@Composable
private fun Stat(label: String, value: String, sub: String, color: Color? = null) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(label, color = Muted, fontSize = 11.sp)
        Text(value, fontWeight = FontWeight.Bold, fontSize = 18.sp, color = color ?: Color.White)
        Text(sub, color = Muted, fontSize = 10.sp)
    }
}

@Composable
private fun Banner(text: String) {
    Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF3A1A1A)), modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        Text(text, Modifier.padding(12.dp), fontSize = 13.sp)
    }
}

// ------------------------------------------------------------------ Edit (mod-ui)
@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun EditScreen(vm: PedalViewModel) {
    DisposableEffect(Unit) {
        vm.link.bindForWebView()
        onDispose { vm.link.unbind() }
    }
    AndroidView(modifier = Modifier.fillMaxSize(), factory = { ctx ->
        WebView(ctx).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.useWideViewPort = true
            settings.loadWithOverviewMode = true
            settings.builtInZoomControls = true
            settings.displayZoomControls = false
            settings.setSupportZoom(true)
            webViewClient = WebViewClient()
            loadUrl(vm.link.webUrl)
        }
    })
}

// ------------------------------------------------------------------ Amps (TONE3000)
@Composable
private fun AmpsScreen(vm: PedalViewModel) {
    if (!vm.prefs.t3kEnabled || !vm.t3kSignedIn) {
        Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally) {
            Text("TONE3000 amps", style = MaterialTheme.typography.titleLarge)
            Spacer(Modifier.height(8.dp))
            Text("Connect your TONE3000 account in Settings to browse NAM A2 captures and send them to the pedal.",
                color = Muted, textAlign = TextAlign.Center)
            Spacer(Modifier.height(16.dp))
            Button(onClick = { vm.screen = Screen.Settings }) { Text("Open Settings") }
        }
        return
    }
    val tone = vm.openTone
    if (tone != null) {
        Column(Modifier.fillMaxSize().padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { vm.openTone = null }) { Text("‹ Tones") }
                Text(tone.title, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Text("The pedal runs A2 captures in Lite mode. \"Use\" makes it the amp in the NAM presets now.",
                color = Muted, fontSize = 12.sp)
            Spacer(Modifier.height(8.dp))
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(vm.toneModels, key = { it.id }) { m ->
                    Card(colors = CardDefaults.cardColors(containerColor = Surface), modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp)) {
                            Text(m.name, fontWeight = FontWeight.SemiBold)
                            Text(listOf(if (m.arch == "2") "A2" else if (m.arch == "1") "A1" else m.arch, m.size)
                                .filter { it.isNotBlank() }.joinToString(" · "), color = Muted, fontSize = 12.sp)
                            if (m.arch == "1" && m.size == "standard")
                                Text("A1 Standard is too heavy for this pedal", color = Bad, fontSize = 12.sp)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp)) {
                                Button(onClick = { vm.sendModel(m, true) }) { Text("Use") }
                                OutlinedButton(onClick = { vm.sendModel(m, false) }) { Text("Save to pedal") }
                            }
                        }
                    }
                }
            }
        }
        return
    }
    var query by remember { mutableStateOf("") }
    var tab by remember { mutableStateOf("trending") }
    LaunchedEffect(Unit) { if (vm.tones.isEmpty()) vm.loadTones("trending") }
    Column(Modifier.fillMaxSize().padding(12.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(tab == "trending", { tab = "trending"; vm.loadTones("trending") }, { Text("Trending amps") })
            FilterChip(tab == "favorites", { tab = "favorites"; vm.loadTones("favorites") }, { Text("Favorites") })
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(query, { query = it }, Modifier.weight(1f), singleLine = true, placeholder = { Text("Search A2 tones") })
            Spacer(Modifier.width(8.dp))
            Button(onClick = { tab = "search"; vm.loadTones("search", query) }, enabled = query.isNotBlank()) { Text("Search") }
        }
        Spacer(Modifier.height(8.dp))
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(vm.tones, key = { it.id }) { t ->
                Card(colors = CardDefaults.cardColors(containerColor = Surface),
                    modifier = Modifier.fillMaxWidth().clickable { vm.showTone(t) }) {
                    Column(Modifier.padding(12.dp)) {
                        Text(t.title, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        if (t.subtitle.isNotBlank()) Text(t.subtitle, color = Muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ Settings
@Composable
private fun SettingsScreen(vm: PedalViewModel, openUrl: (String) -> Unit) {
    val onPedal = vm.linkState == Link.Wifi
    LaunchedEffect(onPedal) { if (onPedal) vm.loadConfig() }
    val c = vm.config
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (vm.linkState == Link.None) TextButton(onClick = { vm.screen = Screen.Pedals }) { Text("‹ Pedals") }

        Section("This phone")
        var psk by remember { mutableStateOf(vm.prefs.hotspotPassword) }
        OutlinedTextField(psk, { psk = it }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text("Pedal hotspot password used to connect") }, visualTransformation = PasswordVisualTransformation())
        Button(onClick = { vm.prefs.hotspotPassword = psk; vm.message = "Saved" }, enabled = psk.length >= 8) { Text("Save") }

        if (onPedal && c.isNotEmpty()) {
            HorizontalDivider()
            Section("Pedal Wi-Fi")
            var mode by remember(c) { mutableStateOf(c["PSO_WIFI_MODE"] ?: "auto") }
            var apSsid by remember(c) { mutableStateOf(c["PSO_AP_SSID"] ?: "") }
            var apPsk by remember(c) { mutableStateOf(c["PSO_AP_PSK"] ?: "") }
            var band by remember(c) { mutableStateOf(c["PSO_AP_BAND"] ?: "bg") }
            var cSsid by remember(c) { mutableStateOf(c["PSO_CLIENT_SSID"] ?: "") }
            var cPsk by remember(c) { mutableStateOf(c["PSO_CLIENT_PSK"] ?: "") }
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("auto" to "Auto", "ap" to "Hotspot", "client" to "Join only").forEach { (k, l) ->
                    FilterChip(mode == k, { mode = k }, { Text(l) })
                }
            }
            Text("Auto: join the network below if it's in range (phone hotspot or home), else start the pedal's hotspot.",
                color = Muted, fontSize = 12.sp)
            OutlinedTextField(apSsid, { apSsid = it }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text("Hotspot name (empty = ${vm.status.name})") })
            OutlinedTextField(apPsk, { apPsk = it }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text("Hotspot password (8+)") }, visualTransformation = PasswordVisualTransformation())
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                FilterChip(band == "bg", { band = "bg" }, { Text("2.4 GHz") })
                FilterChip(band == "a", { band = "a" }, { Text("5 GHz") })
            }
            OutlinedTextField(cSsid, { cSsid = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Network to join (SSID)") })
            OutlinedTextField(cPsk, { cPsk = it }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text("Its password") }, visualTransformation = PasswordVisualTransformation())
            Button(onClick = {
                vm.saveConfig(mapOf("PSO_WIFI_MODE" to mode, "PSO_AP_SSID" to apSsid, "PSO_AP_PSK" to apPsk,
                    "PSO_AP_BAND" to band, "PSO_AP_CHANNEL" to (if (band == "a") "36" else "6"),
                    "PSO_CLIENT_SSID" to cSsid, "PSO_CLIENT_PSK" to cPsk))
            }, enabled = apPsk.length >= 8) { Text("Save Wi-Fi") }

            HorizontalDivider()
            Section("Audio buffer")
            val buf = c["PSO_BUFFER"] ?: "auto"
            Text("Auto finds the lowest latency without dropouts. Changes apply at the next audio start.",
                color = Muted, fontSize = 12.sp)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
                listOf("auto", "64x3", "128x2", "128x3", "256x3").forEach { b ->
                    FilterChip(buf == b, { vm.saveConfig(mapOf("PSO_BUFFER" to b)) }, { Text(b, fontSize = 12.sp) })
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { vm.command("apply") }) { Text("Apply now") }
                OutlinedButton(onClick = { vm.command("tune:reset") }) { Text("Reset tuning") }
            }
            Text("Now: ${vm.status.buffer} · %.1f ms · %d dropouts since boot".format(vm.status.latency, vm.status.xruns),
                color = Muted, fontSize = 12.sp)
        }

        HorizontalDivider()
        Section("TONE3000")
        var enabled by remember { mutableStateOf(vm.prefs.t3kEnabled) }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Browse and send NAM captures", Modifier.weight(1f))
            Switch(enabled, { enabled = it; vm.prefs.t3kEnabled = it })
        }
        if (enabled) {
            var key by remember { mutableStateOf(if (vm.prefs.t3kKeyIsCustom) vm.prefs.t3kKey else "") }
            OutlinedTextField(key, { key = it }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text("Publishable key (empty = community key)") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Ascii))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { vm.prefs.t3kKey = key; vm.message = "Key saved" }) { Text("Save key") }
                if (vm.t3kSignedIn) OutlinedButton(onClick = { vm.t3kSignOut() }) { Text("Disconnect") }
                else Button(onClick = { vm.prefs.t3kKey = key; vm.t3kConnect(openUrl) }) { Text("Connect") }
            }
            Text(if (vm.t3kSignedIn) "Connected" else "Not connected", color = if (vm.t3kSignedIn) Good else Muted, fontSize = 12.sp)
        }

        if (onPedal) {
            HorizontalDivider()
            Section("Pedal")
            Text("${vm.status.name} · ${vm.status.version} · kernel ${vm.status.kernel}", color = Muted, fontSize = 12.sp)
            Text("Interface: ${vm.status.interfaceName.ifBlank { "none" }} · editor at ${vm.link.webUrl}", color = Muted, fontSize = 12.sp)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { vm.power("reboot") }) { Text("Reboot") }
                OutlinedButton(onClick = { vm.power("poweroff") }) { Text("Power off") }
            }
        }
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
private fun Section(t: String) {
    Text(t, style = MaterialTheme.typography.titleMedium, color = Orange)
}
