package com.koubry.pistomporange.ui

import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.ui.graphics.Color
import androidx.compose.animation.core.animateFloatAsState
import android.annotation.SuppressLint
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.ui.draw.clip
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
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.grid.items as gridItems
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.ui.platform.LocalContext
import androidx.compose.material.icons.outlined.Close
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.ui.graphics.graphicsLayer
import androidx.activity.compose.PredictiveBackHandler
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
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.koubry.pistomporange.FoundPedal
import com.koubry.pistomporange.Link
import com.koubry.pistomporange.Prefs
import com.koubry.pistomporange.strongPassword
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.R
import com.koubry.pistomporange.Screen
import com.koubry.pistomporange.ToneGroup
import com.koubry.pistomporange.TONE_FORMATS
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material3.Icon
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalUriHandler
import com.koubry.pistomporange.Tone
import com.koubry.pistomporange.gearLabel
import com.koubry.pistomporange.licenseLabel
import com.koubry.pistomporange.sizeLabel

/** Screen title with an optional back arrow and trailing actions. */
@Composable
fun Header(title: String, onBack: (() -> Unit)? = null, actions: @Composable () -> Unit = {}) =
    Header({ Text(title, style = T.title, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = it) }, onBack, actions)

/** The same header with its own title (Presets and Tones share one). */
@Composable
fun Header(title: @Composable (Modifier) -> Unit, onBack: (() -> Unit)? = null, actions: @Composable () -> Unit = {}) {
    Row(Modifier.fillMaxWidth().height(64.dp).padding(start = if (onBack != null) 4.dp else 16.dp, end = 4.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (onBack != null) IconBtn(Icons.AutoMirrored.Outlined.ArrowBack, "Back", onBack, tint = C.text)
        title(Modifier.weight(1f))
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
    var homeWifi by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { vm.checkUpdatesQuietly() }
    if (homeWifi) HomeWifiDialog(vm) { homeWifi = false }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        LazyColumn(Modifier.widthIn(max = 560.dp).fillMaxSize().padding(horizontal = 16.dp)) {
            item {
                Row(Modifier.padding(top = 32.dp, bottom = 28.dp), verticalAlignment = Alignment.CenterVertically) {
                    Image(painterResource(R.drawable.logo_mark), null, Modifier.size(52.dp))
                    Spacer(Modifier.width(14.dp))
                    Text("piStompOrange", style = T.title)
                }
                vm.updateNotice?.let { n -> Notice(n, C.accent, "Update") { vm.updateNotice = null; vm.openPage("updates") } }
                Text("Pedals nearby", style = T.heading, modifier = Modifier.padding(top = 8.dp))
                Spacer(Modifier.height(4.dp))
            }
            items(vm.found.sortedByDescending { it.rssi }, key = { it.address }) { p -> PedalRow(vm, p); Hairline() }
            if (vm.lanPedals.isNotEmpty()) item { SectionHeader("On this Wi-Fi") }
            items(vm.lanPedals, key = { "lan" + it.first }) { (name, host) ->
                Row(Modifier.fillMaxWidth().heightIn(min = 64.dp).clickable { vm.connectAddress(host) }.padding(vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(name, style = T.heading)
                        Text(host, style = T.body2)
                    }
                    Btn("Connect", { vm.connectAddress(host) }, kind = Kind.Primary)
                }
                Hairline()
            }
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
                if (vm.found.isNotEmpty()) {
                    Spacer(Modifier.height(8.dp))
                    Btn("Put a pedal on your Wi-Fi", { homeWifi = true }, Modifier.fillMaxWidth())
                }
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

/** Hands your Wi-Fi to a pedal nearby over Bluetooth: this phone stays on its own network the whole time. */
@Composable
fun HomeWifiDialog(vm: PedalViewModel, onDismiss: () -> Unit) {
    val pedals = vm.found.sortedByDescending { it.rssi }
    var pick by remember { mutableStateOf(pedals.firstOrNull()) }
    var ssid by remember { mutableStateOf(vm.phoneWifi()) }
    var psk by remember { mutableStateOf("") }
    androidx.compose.ui.window.Dialog(onDismissRequest = onDismiss,
        properties = androidx.compose.ui.window.DialogProperties(usePlatformDefaultWidth = false)) {
        Column(Modifier.fillMaxSize().background(C.bg).navigationBarsPadding()) {
            Header("Put a pedal on your Wi-Fi", onBack = onDismiss) {}
            Column(Modifier.fillMaxSize().widthIn(max = 560.dp).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
                Text("The pedal joins this network from now on, and makes its own hotspot again when it's out of range. " +
                    "It goes over Bluetooth, so the phone needs to be paired with the pedal.", style = T.body2)
                if (pedals.size > 1) {
                    SectionHeader("Pedal")
                    pedals.forEach { p ->
                        Row(Modifier.fillMaxWidth().clip(R4).background(if (p == pick) C.raised else C.bg).clickable { pick = p }
                            .padding(horizontal = 8.dp, vertical = 12.dp)) {
                            Text(p.name, style = T.body.copy(color = if (p == pick) C.accent else C.text))
                        }
                    }
                }
                SectionHeader("Network")
                AddHomeNet(vm, ssid, { ssid = it }, psk, { psk = it }, pedalScan = false)
                Btn("Send to ${pick?.name ?: "the pedal"}", {
                    val p = pick
                    when {
                        p == null -> vm.message = "No pedal nearby"
                        ssid.isBlank() -> vm.message = "Type or pick the network's name first"
                        psk.isNotEmpty() && psk.length !in 8..63 -> vm.message = "A Wi-Fi password has 8 to 63 characters"
                        else -> { onDismiss(); vm.sendHomeWifi(p, ssid.trim(), psk) }
                    }
                }, Modifier.fillMaxWidth().padding(top = 16.dp), kind = Kind.Primary)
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
// ------------------------------------------------------------------ Amps (TONE3000)
@Composable
fun AmpsScreen(vm: PedalViewModel) {
    if (!vm.prefs.t3kEnabled || !vm.t3kSignedIn) {
        Column(Modifier.fillMaxSize()) {
            Header({ LibraryTitle(vm, presets = false, modifier = it) })
            Column(Modifier.padding(horizontal = 16.dp)) {
                Text("Get captures from TONE3000", style = T.heading)
                Spacer(Modifier.height(6.dp))
                Text("Browse thousands of NAM captures of real amps, pedals and full rigs, and cab IRs, and send them straight to the pedal. It needs a free TONE3000 account.",
                    style = T.body2)
                Spacer(Modifier.height(16.dp))
                Btn("Connect TONE3000", { vm.openPage("tone3000") }, kind = Kind.Primary)
            }
        }
        return
    }
    val tone = vm.openTone
    if (tone != null) { ToneDetail(vm, tone); return }
    val q = vm.toneSearch
    LaunchedEffect(Unit) { if (vm.tones.isEmpty()) vm.loadTones() }
    Column(Modifier.fillMaxSize()) {
        Header({ LibraryTitle(vm, presets = false, modifier = it) }) {
            if (vm.linkState == Link.Wifi) {
                SmallButton("On the pedal") { vm.openPage("files") }
            }
        }
        // What kind of capture: the gear TONE3000 files each tone under.
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            ToneGroup.entries.forEach { g ->
                val on = vm.toneGroup == g
                Text(g.label, style = T.button.copy(color = if (on) C.onAccent else C.text),
                    modifier = Modifier.clip(R4).background(if (on) C.accent else C.raised)
                        .clickable { vm.toneGroup = g; vm.loadTones(q) }.padding(horizontal = 14.dp, vertical = 10.dp))
            }
        }
        Column(Modifier.padding(horizontal = 16.dp).padding(top = 10.dp)) {
            val sorts = listOf("trending", "newest", "favorites")
            Segmented(listOf("Trending", "Newest", "Favorites"), sorts.indexOf(vm.toneSort).coerceAtLeast(0),
                { i -> vm.toneSort = sorts[i]; vm.loadTones(q) })
            if (vm.toneGroup.format == "nam") {
                // AIDA-X models play in the NAM block too.
                Spacer(Modifier.height(8.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    TONE_FORMATS.forEach { (k, label) -> Choice(label, vm.toneFormat == k) { vm.toneFormat = k; vm.loadTones(q) } }
                }
            }
            if (vm.toneGroup.format == "nam" && vm.toneFormat == "nam") {
                // Smaller captures use less of the pedal; Standard sounds the most like the amp.
                Spacer(Modifier.height(8.dp))
                val sizes = listOf("" to "Any size", "standard" to "Standard", "lite" to "Lite", "feather" to "Feather", "nano" to "Nano")
                Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    sizes.forEach { (k, label) -> Choice(label, vm.toneSize == k) { vm.toneSize = k; vm.loadTones(q) } }
                }
            }
            Spacer(Modifier.height(10.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                SearchField(q, { vm.toneSearch = it }, "Search ${vm.toneGroup.label.lowercase()}", Modifier.weight(1f))
                Spacer(Modifier.width(8.dp))
                Btn(if (q.isBlank()) "Reload" else "Search", { vm.loadTones(q) })
            }
        }
        LazyColumn(Modifier.fillMaxSize().padding(top = 8.dp), state = vm.toneList) {
            if (!vm.starterAmps && vm.toneGroup == ToneGroup.Amps && vm.linkState == Link.Wifi) item("starter") {
                Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                    Text("Starter amps", style = T.heading)
                    Text("Eight popular amps from TONE3000, saved on the pedal in one go. A2 captures, light enough for " +
                        "this pedal.", style = T.body2, modifier = Modifier.padding(top = 4.dp, bottom = 8.dp))
                    Btn("Get starter amps", { vm.getStarterAmps() }, kind = Kind.Primary)
                }
                Hairline(Modifier.padding(horizontal = 16.dp))
            }
            items(vm.tones, key = { it.id }) { t ->
                ToneRow(vm, t)
                Hairline(Modifier.padding(horizontal = 16.dp))
            }
            if (vm.toneMore) item("more") {
                // Reaching the end asks for the next page; the button is there if that fails.
                LaunchedEffect(vm.tones.size) { vm.moreTones() }
                Box(Modifier.fillMaxWidth().padding(16.dp), contentAlignment = Alignment.Center) {
                    if (vm.tonesLoadingMore) CircularProgressIndicator(color = C.accent, modifier = Modifier.size(28.dp))
                    else Btn("Show more", { vm.moreTones() })
                }
            }
        }
    }
}

/** What you're trying from TONE3000, while you scroll: Stop goes back to your own amp, Keep leaves it in. */
@Composable
private fun TrialBar(vm: PedalViewModel, t: PedalViewModel.Trial) {
    Hairline()
    Row(Modifier.fillMaxWidth().background(C.bg).padding(horizontal = 16.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Text("Playing ${t.model.name}", style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f).padding(end = 12.dp))
        Btn("Stop", { vm.stopTrial() }, kind = Kind.Primary)
        Spacer(Modifier.width(8.dp))
        Btn("Keep", { vm.keepTrial() })
    }
}

/** A TONE3000 picture or avatar; a plain tile until it has loaded. */
@Composable
private fun RemoteImage(vm: PedalViewModel, url: String?, px: Int, modifier: Modifier) {
    var bmp by remember(url) { mutableStateOf(url?.let { vm.cachedToneImage(it, px) }?.asImageBitmap()) }
    var failed by remember(url) { mutableStateOf<String?>(null) }
    var attempt by remember(url) { mutableStateOf(0) }
    LaunchedEffect(url, attempt) {
        if (url == null || bmp != null) return@LaunchedEffect
        bmp = vm.toneImage(url, px)?.asImageBitmap()
        failed = if (bmp == null) vm.toneImageError(url) else null
    }
    // A picture that didn't load says why (small tiles just stay plain); tap to try again.
    Box(modifier.background(C.raised).then(if (failed != null) Modifier.clickable { failed = null; attempt++ } else Modifier),
        contentAlignment = Alignment.Center) {
        bmp?.let { Image(it, null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop) }
        failed?.let { why ->
            if (px >= 300) Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.padding(12.dp)) {
                Text("Picture didn't load. Tap to try again.", style = T.body2)
                Text(why, style = T.small, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

@Composable
private fun ToneRow(vm: PedalViewModel, t: Tone) {
    Row(Modifier.fillMaxWidth().heightIn(min = 76.dp).clickable { vm.showTone(t) }.padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically) {
        RemoteImage(vm, t.images.firstOrNull(), 160, Modifier.size(56.dp).clip(R4))
        Column(Modifier.weight(1f).padding(start = 12.dp)) {
            Text(t.title, style = T.body, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (t.subtitle.isNotBlank()) Text(t.subtitle, style = T.body2, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        if (t.favorite) Icon(Icons.Filled.Favorite, "Favorite", tint = C.accent, modifier = Modifier.padding(start = 8.dp).size(18.dp))
    }
}

/** What TONE3000 says about one fact, on one line. */
@Composable
private fun Fact(label: String, value: String) {
    if (value.isBlank()) return
    Row(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
        Text(label, style = T.body2, modifier = Modifier.width(110.dp))
        Text(value, style = T.body, modifier = Modifier.weight(1f))
    }
}

@Composable
private fun ToneDetail(vm: PedalViewModel, tone: Tone) {
    val uri = LocalUriHandler.current
    val open = { url: String -> runCatching { uri.openUri(url) }; Unit }
    var more by remember(tone.id) { mutableStateOf(false) }
    Column(Modifier.fillMaxSize()) {
        Header(tone.title, onBack = { vm.openTone = null })
        LazyColumn(Modifier.weight(1f)) {
            if (tone.images.isNotEmpty()) item("pics") {
                LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(tone.images) { url ->
                        RemoteImage(vm, url, 900,
                            (if (tone.images.size == 1) Modifier.fillParentMaxWidth() else Modifier.width(300.dp)).height(210.dp).clip(R4))
                    }
                }
            }
            item("about") {
                Column(Modifier.padding(horizontal = 16.dp).padding(top = 12.dp)) {
                    if (tone.creator.isNotBlank()) Row(verticalAlignment = Alignment.CenterVertically) {
                        RemoteImage(vm, tone.avatar.ifBlank { null }, 96, Modifier.size(32.dp).clip(CircleShape))
                        Text("by ${tone.creator}", style = T.body, modifier = Modifier.padding(start = 10.dp))
                        if (tone.creatorVerified) Text("Verified creator", style = T.small.copy(color = C.text2), modifier = Modifier.padding(start = 8.dp))
                    }
                    Row(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Btn(if (tone.favorite) "In favorites" else "Add to favorites", { vm.toggleFavorite(tone) }, Modifier.weight(1f),
                            kind = if (tone.favorite) Kind.Primary else Kind.Secondary)
                        if (tone.url.isNotBlank()) Btn("Open on TONE3000", { open(tone.url) }, Modifier.weight(1f))
                    }
                    if (tone.description.isNotBlank()) {
                        Text(tone.description, style = T.body, maxLines = if (more) Int.MAX_VALUE else 4, overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.padding(top = 14.dp).clickable { more = !more })
                        if (!more && tone.description.length > 180)
                            Text("More", style = T.button.copy(color = C.accent), modifier = Modifier.clickable { more = true }.padding(vertical = 8.dp))
                    }
                    Spacer(Modifier.height(10.dp))
                    Fact("Type", gearLabel(tone.gear))
                    Fact("Gear", tone.makes.joinToString(", "))
                    Fact("Captures", tone.captures)
                    Fact("Sizes", tone.sizes.joinToString(", ") { sizeLabel(it) })
                    Fact("Downloads", if (tone.downloads >= 0) "%,d".format(tone.downloads) else "")
                    Fact("Favorites", if (tone.favorites >= 0) "%,d".format(tone.favorites) else "")
                    Fact("License", licenseLabel(tone.license))
                    Fact("Published", tone.published)
                    if (tone.tags.isNotEmpty()) Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(vertical = 8.dp),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        tone.tags.forEach { Text(it, style = T.small, modifier = Modifier.clip(R4).background(C.raised).padding(horizontal = 10.dp, vertical = 6.dp)) }
                    }
                    tone.links.forEach { l ->
                        Text(l.removePrefix("https://").removePrefix("http://").removePrefix("www."), style = T.body2.copy(color = C.accent),
                            maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.fillMaxWidth().clickable { open(l) }.padding(vertical = 8.dp))
                    }
                    Text(if (tone.isIr) "IRs" else "Captures", style = T.heading, modifier = Modifier.padding(top = 18.dp, bottom = 4.dp))
                }
                Hairline(Modifier.padding(horizontal = 16.dp))
            }
            items(vm.toneModels, key = { it.id }) { m ->
                val heavy = tone.format == "nam" && m.arch == "1" && m.size == "standard"
                Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp)) {
                    Text(m.name, style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    Text(if (heavy) "Too heavy for this pedal (A1 standard)"
                        else if (tone.isIr) "Cab IR, loads into the cab block"
                        else if (tone.format == "aida-x") "AIDA-X model, plays in a NAM block"
                        else m.kind,
                        style = T.body2.copy(color = if (heavy) C.bad else C.text2))
                    if (!heavy) Row(Modifier.padding(top = 10.dp).widthIn(max = 520.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (vm.trial?.model?.id == m.id) {
                            Btn("Stop", { vm.stopTrial() }, Modifier.weight(1f), kind = Kind.Primary)
                            Btn("Keep", { vm.keepTrial() }, Modifier.weight(1f))
                        } else {
                            // one orange button at a time: while another capture plays, this one waits its turn
                            Btn("Play it now", { vm.playModel(m) }, Modifier.weight(1f), kind = if (vm.trial == null) Kind.Primary else Kind.Secondary)
                            Btn("Save to pedal", { vm.saveModel(m) }, Modifier.weight(1f))
                        }
                    }
                }
                Hairline(Modifier.padding(horizontal = 16.dp))
            }
            item("end") { Spacer(Modifier.height(24.dp)) }
        }
        vm.trial?.let { t -> TrialBar(vm, t) }
    }
    vm.tonePick?.let { p -> TonePickSheet(vm, p) }
}

/** Where a capture plays when the preset has no block for it yet: a few ways, the best first. */
@Composable
private fun TonePickSheet(vm: PedalViewModel, p: PedalViewModel.TonePick) {
    val close = { vm.tonePick = null; vm.message = "Saved on the pedal"; Unit }
    Sheet(close) {
        Column(Modifier.padding(horizontal = 24.dp).padding(bottom = 16.dp)) {
            Text("Play ${p.model.name}", style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (p.plan.note.isNotBlank()) Text(p.plan.note, style = T.body2, modifier = Modifier.padding(top = 6.dp))
            Spacer(Modifier.height(8.dp))
            p.plan.ways.forEachIndexed { i, w ->
                if (i > 0) Hairline()
                Column(Modifier.fillMaxWidth().clickable { vm.pickWay(w) }.padding(vertical = 14.dp)) {
                    Text(w.label, style = T.body.copy(color = if (i == 0) C.accent else C.text))
                    if (w.detail.isNotBlank()) Text(w.detail, style = T.body2, modifier = Modifier.padding(top = 2.dp))
                }
            }
            Spacer(Modifier.height(8.dp))
            Btn("Cancel", close, Modifier.fillMaxWidth())
        }
    }
}

// ------------------------------------------------------------------ Settings
/**
 * Settings, ordered by what a player looks for: the pedal, the sound, the connection, amp captures,
 * then the rarely used things. Each group opens its own page with a back arrow; nothing sprawls.
 */
@Composable
fun SettingsScreen(vm: PedalViewModel) {
    val onPedal = vm.linkState == Link.Wifi
    val connected = vm.linkState == Link.Wifi || vm.linkState == Link.Bluetooth
    LaunchedEffect(onPedal) { if (onPedal) { vm.loadConfig(); vm.loadBtAudio(); vm.loadMetronome(); vm.loadBoot(); vm.loadDev() } }
    val back = { vm.back(); Unit }
    // predictive Back, as Android 15 and 16 draw it: while the thumb swipes back, the page shrinks a little and follows
    // it, so you see where you'd land; let go to go back, slide back to stay
    var swipe by remember { mutableFloatStateOf(0f) }
    var fromLeft by remember { mutableStateOf(true) }
    PredictiveBackHandler(enabled = vm.settingsPage != null) { events ->
        try {
            events.collect { e -> swipe = e.progress; fromLeft = e.swipeEdge == androidx.activity.BackEventCompat.EDGE_LEFT }
            vm.back()
        } finally { swipe = 0f }
    }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        Box(Modifier.widthIn(max = 720.dp).fillMaxSize().graphicsLayer {
            val p = swipe
            scaleX = 1f - 0.1f * p; scaleY = 1f - 0.1f * p
            translationX = (if (fromLeft) 1 else -1) * p * 32.dp.toPx()
            shape = RoundedCornerShape((24 * p).dp); clip = p > 0f
        }) {
            when (vm.settingsPage) {
                "wifi" -> WifiPage(vm, back)
                "latency" -> LatencyPage(vm, back)
                "playalong" -> PlayAlongPage(vm, back)
                "looper" -> LooperPage(vm, back)
                "jam" -> JamPage(vm, back)
                "tonematch" -> ToneMatchPage(vm, back)
                "tone3000" -> Tone3000Page(vm, back)
                "phone" -> PhonePage(vm, back)
                "boot" -> BootPage(vm, back)
                "updates" -> UpdatesPage(vm, onPedal, back)
                "level" -> Page("Input level", back) { InputLevelPage(vm) }
                "terminal" -> TerminalPage(vm, back)
                "controllers" -> ControllersPage(vm, back)
                "files" -> PedalFilesPage(vm, back)
                else -> SettingsMain(vm, onPedal, connected)
            }
        }
    }
}

@Composable
private fun Group(title: String) = Text(title, style = T.label.copy(color = C.text3), modifier = Modifier.padding(top = 24.dp, bottom = 2.dp))

@Composable
private fun SettingsMain(vm: PedalViewModel, onPedal: Boolean, connected: Boolean) {
    var confirmPower by remember { mutableStateOf<String?>(null) }
    var confirmSignOut by remember { mutableStateOf(false) }
    val s = vm.status
    Column(Modifier.fillMaxSize()) {
        Header("Settings", onBack = if (!connected) ({ vm.go(Screen.Pedals) }) else null)
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            if (onPedal && vm.config["PSO_AP_PSK_DEFAULT"] == "1") {
                Box(Modifier.padding(top = 12.dp)) {
                    Notice("The pedal still has the factory hotspot password, which anyone can look up.", C.warn, "Change it") {
                        vm.settingsPage = "phone"
                    }
                }
            }
            if (connected) {
                Group("Pedal")
                ListRow(s.name.ifBlank { "piStomp" }, detail = when {
                    vm.demo -> "Demo pedal"
                    vm.linkState == Link.Bluetooth -> "Stage mode, Bluetooth"
                    else -> "Connected over Wi-Fi"
                }, value = "Status", chevron = true, onClick = { vm.systemOpen = true })
            }
            if (onPedal) {
                Hairline()
                ListRow("Startup time", detail = "How long the pedal takes to play after you plug it in",
                    value = vm.boot?.sound?.let { "%.1f s".format(it) }, chevron = true, onClick = { vm.settingsPage = "boot" })
            }
            Group("Screen")
            ListRow("Full screen", detail = "Hides the status bar. Swipe down from the top to see it.",
                trailing = { Toggle(vm.fullScreen, { vm.changeFullScreen(it) }) })
            Hairline()
            ListRow("Keep the screen on", detail = "While the app is open, so the phone doesn't lock mid-song.",
                trailing = { Toggle(vm.keepScreenOn, { vm.changeKeepScreenOn(it) }) })
            if (onPedal) {
                Group("Sound")
                ListRow("Input level", detail = "Set the interface's gain knob so the pedal gets a strong, clean signal",
                    chevron = true, onClick = { vm.settingsPage = "level" })
                Hairline()
                val b = vm.btAudio
                ListRow("Play along", detail = "Music from your phone or tablet through the pedal",
                    value = when { b == null -> null; !b.enabled -> "Off"; b.device.isNotBlank() -> b.device; else -> "On" },
                    chevron = true, onClick = { vm.settingsPage = "playalong" })
                Hairline()
                ListRow("Tempo and metronome", value = "%.0f BPM%s".format(vm.bpm, if (vm.metronome.on) ", click on" else ""),
                    chevron = true, onClick = { vm.tempoOpen = true })
                Hairline()
                ListRow("Latency", detail = "How fast the pedal responds, and how it avoids dropouts",
                    value = "%.1f ms".format(s.latency), chevron = true, onClick = { vm.settingsPage = "latency" })
            }
            Group("Connection")
            if (onPedal) {
                ListRow("Pedal Wi-Fi", detail = "Hotspot or your network", value = when (vm.config["PSO_WIFI_MODE"]) {
                    "ap" -> "Own hotspot"; "client" -> "Joins a network"; else -> "Automatic" }, chevron = true, onClick = { vm.settingsPage = "wifi" })
                Hairline()
            }
            if (onPedal) {
                ListRow("Foot controllers", detail = "MIDI switches and expression pedals, USB or Bluetooth",
                    value = vm.midi?.inputs?.size?.takeIf { it > 0 }?.let { if (it == 1) vm.midi!!.inputs[0].name else "$it connected" },
                    chevron = true, onClick = { vm.settingsPage = "controllers" })
                Hairline()
            }
            ListRow("Hotspot password", detail = if (onPedal) "Change the password of the pedal's own hotspot" else "What this phone uses to join the pedal's own hotspot", chevron = true,
                onClick = { vm.settingsPage = "phone" })
            if (onPedal) {
                Hairline()
                ListRow("Sign out other phones", detail = "If a phone is lost or sold",
                    onClick = { confirmSignOut = true })
            }
            Group("Amp captures")
            ListRow("TONE3000", detail = "Browse NAM captures and send them to the pedal",
                value = if (vm.t3kSignedIn) "Connected" else if (vm.prefs.t3kEnabled) "Not connected" else "Off",
                chevron = true, onClick = { vm.settingsPage = "tone3000" })
            if (onPedal) {
                Hairline()
                ListRow("On the pedal", detail = "Amp captures and cabinet files saved on the pedal",
                    chevron = true, onClick = { vm.settingsPage = "files" })
            }
            if (onPedal) {
                Group("Developer")
                ListRow("Terminal", detail = "A root shell on the pedal, for logs and fixing things by hand",
                    value = if (vm.devOn == true) "On" else "Off", chevron = true, onClick = { vm.settingsPage = "terminal" })
            }
            Group("Help")
            ListRow("Quick tour", detail = "What each part of the app is for", chevron = true, onClick = { vm.tourOpen = true })
            Group("Updates")
            ListRow("Updates", detail = "New versions of the app and the pedal, without reflashing", chevron = true,
                onClick = { vm.settingsPage = "updates" })
            if (connected) {
                Group("More")
                if (onPedal) { ListRow("Classic editor", detail = "MOD's full web editor: cables, every setting, MIDI", chevron = true,
                    onClick = { vm.go(Screen.Classic) }); Hairline() }
                if (onPedal) { ListRow("Restart pedal", onClick = { confirmPower = "reboot" }); Hairline()
                    ListRow("Shut down pedal", titleColor = C.bad, onClick = { confirmPower = "poweroff" }); Hairline() }
                ListRow("Disconnect", titleColor = C.bad, onClick = { vm.disconnect() })
            }
            Text("piStompOrange app ${com.koubry.pistomporange.BuildConfig.VERSION_NAME}${s.version.takeIf { it.isNotBlank() }?.let { ", pedal $it" } ?: ""}",
                style = T.small, modifier = Modifier.padding(top = 28.dp, bottom = 32.dp))
        }
    }
    confirmPower?.let { a ->
        Confirm(if (a == "reboot") "Restart the pedal?" else "Shut the pedal down?",
            if (a == "reboot") "Sound stops for about 40 seconds." else "Sound stops. Unplug the power when the light stops blinking.",
            if (a == "reboot") "Restart" else "Shut down", { vm.power(a) }, { confirmPower = null }, danger = a != "reboot")
    }
    if (confirmSignOut) {
        Confirm("Sign out other phones?",
            "Phones on your home network can't reach the pedal until they connect once through its own Wi-Fi or Bluetooth. This phone stays in.",
            "Sign out", { vm.renewKey() }, { confirmSignOut = false }, danger = true)
    }
}

@Composable
private fun Page(title: String, onBack: () -> Unit, content: @Composable () -> Unit) {
    Column(Modifier.fillMaxSize()) {
        Header(title, onBack = onBack)
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            content()
            Spacer(Modifier.height(40.dp))
        }
    }
}

@Composable
private fun WifiPage(vm: PedalViewModel, onBack: () -> Unit) = Page("Pedal Wi-Fi", onBack) {
    val c = vm.config
    if (c.isEmpty()) { Text("Reading the pedal's settings", style = T.body2); return@Page }
    var mode by remember(c) { mutableStateOf(c["PSO_WIFI_MODE"] ?: "auto") }
    var apSsid by remember(c) { mutableStateOf(c["PSO_AP_SSID"] ?: "") }
    var apPsk by remember(c) { mutableStateOf(c["PSO_AP_PSK"] ?: "") }
    var band by remember(c) { mutableStateOf(c["PSO_AP_BAND"] ?: "a") }
    var cSsid by remember { mutableStateOf("") }
    var cPsk by remember { mutableStateOf("") }
    val modes = listOf("auto", "ap", "client")
    Text("How the pedal gets on Wi-Fi", style = T.label, modifier = Modifier.padding(bottom = 8.dp))
    Segmented(listOf("Automatic", "Own hotspot", "Join a network"), modes.indexOf(mode).coerceAtLeast(0), { mode = modes[it] })
    Text(when (mode) {
        "ap" -> "The pedal always makes its own hotspot. Your phone joins it."
        "client" -> "The pedal only joins the networks below, for example your home Wi-Fi or your phone's hotspot."
        else -> "The pedal joins one of the networks below when it's in range, otherwise it makes its own hotspot. Best for most people."
    }, style = T.body2, modifier = Modifier.padding(top = 8.dp))
    if (mode != "client") {
        SectionHeader("Pedal hotspot")
        Field("Name (leave empty for ${vm.status.name})", apSsid, { apSsid = it })
        Field("New password (empty keeps the current one)", apPsk, { apPsk = it }, secret = true)
        Text("Band", style = T.label, modifier = Modifier.padding(top = 8.dp, bottom = 8.dp))
        Segmented(listOf("2.4 GHz", "5 GHz"), if (band == "a") 1 else 0, { band = if (it == 1) "a" else "bg" })
        Text(if (band == "a" && vm.status.band == "2.4 GHz")
            "The pedal couldn't start 5 GHz here, so its hotspot runs on 2.4 GHz. Older phones may only see 2.4 GHz."
        else "5 GHz keeps Wi-Fi out of Bluetooth's way when you play along. Older phones may only see 2.4 GHz.",
            style = T.body2, modifier = Modifier.padding(top = 8.dp))
    }
    if (mode != "ap") {
        SectionHeader("Networks to join")
        if (vm.joinResult.isNotBlank()) Text(if (vm.joinResult.startsWith("Joined ")) "The pedal is on " + vm.joinResult.removePrefix("Joined ") + " now" else vm.joinResult, style = T.body2.copy(color = if (vm.joinResult.startsWith("Joined")) C.text2 else C.warn),
            modifier = Modifier.padding(bottom = 6.dp))
        if (vm.homeNets.isEmpty()) Text("None yet. Add your home Wi-Fi below.", style = T.body2)
        vm.homeNets.forEachIndexed { i, n ->
            Row(Modifier.fillMaxWidth().heightIn(min = 52.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(n, style = T.body, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    if (i == 0 && vm.homeNets.size > 1) Text("Tried first when several are in range", style = T.small)
                }
                IconBtn(Icons.Outlined.Close, "Forget $n", { vm.forgetHomeNet(n) }, tint = C.text3)
            }
        }
        AddHomeNet(vm, cSsid, { cSsid = it }, cPsk, { cPsk = it })
        Btn("Add and join", {
            if (cSsid.isBlank()) vm.message = "Type or pick the network's name first"
            else if (cPsk.isNotEmpty() && cPsk.length !in 8..63) vm.message = "A Wi-Fi password has 8 to 63 characters"
            else { vm.addHomeNet(cSsid.trim(), cPsk); cSsid = ""; cPsk = "" }
        }, Modifier.fillMaxWidth().padding(top = 8.dp))
        Text("The pedal remembers three networks. The newest is tried first.", style = T.small, modifier = Modifier.padding(top = 6.dp))
    }
    Btn("Save and restart Wi-Fi", {
        if (apPsk.isNotEmpty() && apPsk.length !in 8..63) vm.message = "The hotspot password needs 8 to 63 characters"
        else vm.saveConfig(mapOf("PSO_WIFI_MODE" to mode, "PSO_AP_SSID" to apSsid, "PSO_AP_PSK" to apPsk, "PSO_AP_BAND" to band,
            "PSO_AP_CHANNEL" to (if (band == "a") "36" else "6")))
    }, Modifier.fillMaxWidth().padding(top = 20.dp), kind = Kind.Primary)
    Text("The app reconnects by itself after a few seconds.", style = T.small, modifier = Modifier.padding(top = 8.dp))
}

/** Name and password of a network for the pedal, without typing where it can be helped: the phone's own
 *  Wi-Fi, the Wi-Fi code on a router or another phone, or a network the pedal hears. */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun AddHomeNet(vm: PedalViewModel, ssid: String, onSsid: (String) -> Unit, psk: String, onPsk: (String) -> Unit, pedalScan: Boolean = true) {
    val ctx = LocalContext.current
    // Android 12 and up ignore a request for fine location alone: both, together
    val askLocation = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { res ->
        val ok = res[android.Manifest.permission.ACCESS_FINE_LOCATION] == true
        val n = vm.phoneWifi()
        if (n.isNotBlank()) onSsid(n) else vm.message = if (ok) "The phone isn't on a Wi-Fi network right now" else "Android tells the Wi-Fi name only with location allowed"
    }
    androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)) {
        SmallButton("This phone's Wi-Fi") {
            val n = vm.phoneWifi()
            if (n.isNotBlank()) onSsid(n) else askLocation.launch(arrayOf(android.Manifest.permission.ACCESS_FINE_LOCATION,
                android.Manifest.permission.ACCESS_COARSE_LOCATION))
        }
        SmallButton("Scan a Wi-Fi code") { vm.scanWifiCode(ctx) { n, p -> onSsid(n); onPsk(p) } }
        if (pedalScan) {
            if (vm.wifiScanning) CircularProgressIndicator(color = C.accent, modifier = Modifier.size(24.dp))
            else SmallButton(if (vm.wifiNets == null) "What the pedal hears" else "Look again") { vm.scanWifi() }
        }
    }
    if (pedalScan) {
        if (vm.wifiNets?.isEmpty() == true) Text("The pedal hears no networks here.", style = T.body2, modifier = Modifier.padding(top = 6.dp))
        vm.wifiNets?.forEach { n ->
            val on = n.ssid == ssid
            Row(Modifier.fillMaxWidth().clip(R4).background(if (on) C.raised else C.bg).clickable { onSsid(n.ssid) }
                .padding(horizontal = 8.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(n.ssid, style = T.body.copy(color = if (on) C.accent else C.text), maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                Text(listOfNotNull(n.band, if (n.secure) null else "open", when { n.signal >= 70 -> "strong"; n.signal >= 40 -> "good"; else -> "weak" })
                    .joinToString(", "), style = T.small)
            }
        }
    }
    Field("Network name", ssid, onSsid)
    Field("Password", psk, onPsk, secret = true)
    Text("Phones can't hand over a saved Wi-Fi password, so type it once or scan the code.", style = T.small)
}

@Composable
private fun LatencyPage(vm: PedalViewModel, onBack: () -> Unit) = Page("Latency", onBack) {
    val s = vm.status
    Text("%.1f ms".format(s.latency), style = T.hero)
    Text("From the guitar input to the outputs, buffer ${s.buffer}. Under 12 ms feels like an amp.", style = T.body2)
    if (s.pending) Notice("The pedal found a safer setting (%.1f ms).".format(s.pendingLatency ?: 0.0), C.warn, "Use now") { vm.command("apply") }
    SectionHeader("Buffer")
    val bufs = listOf("auto", "64x3", "128x2", "128x3", "256x3")
    Segmented(listOf("Auto", "64x3", "128x2", "128x3", "256x3"), bufs.indexOf(vm.config["PSO_BUFFER"] ?: "auto").coerceAtLeast(0),
        { vm.saveConfig(mapOf("PSO_BUFFER" to bufs[it])) })
    Text("Auto starts low and backs off by itself if it hears dropouts, then tries lower again after two clean hours. " +
        "A fixed buffer never changes. Changes apply the next time the audio starts, never while you play.",
        style = T.body2, modifier = Modifier.padding(top = 8.dp))
    SectionHeader("Dropouts")
    ListRow("Last 15 minutes", value = "${s.xruns15}", valueColor = if (s.xruns15 > 0) C.warn else C.text2)
    Hairline()
    ListRow("Since the audio started", value = "${s.xruns}")
    Row(Modifier.padding(top = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Btn("Restart audio now", { vm.command("apply") }, Modifier.weight(1f))
        Btn("Start learning again", { vm.command("tune:reset") }, Modifier.weight(1f))
    }
    Text("Restarting the audio silences the pedal for about two seconds.", style = T.small, modifier = Modifier.padding(top = 8.dp))
}

/** Plain names for the services that show up as slow at startup. */
private fun serviceName(unit: String) = mapOf(
    "mod-ui.service" to "Editor (mod-ui)", "mod-host.service" to "Effects host (mod-host)", "jack.service" to "Audio engine (JACK)",
    "aw859a-wifi.service" to "Wi-Fi chip firmware", "aw859a-bluetooth.service" to "Bluetooth chip", "bluetooth.service" to "Bluetooth",
    "NetworkManager.service" to "Network manager", "pso-network.service" to "Pedal Wi-Fi", "pso-agent.service" to "App link",
    "armbian-ramlog.service" to "Log folder in memory", "armbian-zram-config.service" to "Compressed memory",
    "armbian-resize-filesystem.service" to "SD card expand (first start)", "pso-firstboot.service" to "Board name",
).getOrElse(unit) { unit.removeSuffix(".service") }

private fun secs(s: Double?) = s?.let { "%.1f s".format(it) } ?: "Not yet"

@Composable
private fun BootPage(vm: PedalViewModel, onBack: () -> Unit) = Page("Startup time", onBack) {
    LaunchedEffect(Unit) { vm.loadBoot() }
    val b = vm.boot
    if (b == null) { Text("Asking the pedal…", style = T.body2, modifier = Modifier.padding(top = 16.dp)); return@Page }
    Text("Times count from when Linux starts. ${b.beforeLinux.replaceFirstChar { it.uppercase() }}.",
        style = T.body2, modifier = Modifier.padding(top = 8.dp))
    SectionHeader("This start")
    b.steps.sortedBy { it.s ?: Double.MAX_VALUE }.forEachIndexed { i, s ->
        if (i > 0) Hairline()
        ListRow(s.name, value = secs(s.s), valueColor = if (s.name.startsWith("Sound")) C.text else C.text2)
    }
    if (b.audioStarts > 1) Text("The audio engine has started ${b.audioStarts} times since the pedal was switched on " +
        "(buffer changes, interface plugged in, or it stopped). Times above are its first start.",
        style = T.body2, modifier = Modifier.padding(top = 8.dp))
    if (b.restart.isNotEmpty()) {
        SectionHeader("Last audio restart")
        b.restart.forEachIndexed { i, s ->
            if (i > 0) Hairline()
            ListRow(s.name, value = secs(s.s), valueColor = if (s.name == "Total") C.text else C.text2)
        }
    }
    if (b.slowest.isNotEmpty()) {
        SectionHeader("Slowest parts")
        b.slowest.forEachIndexed { i, s ->
            if (i > 0) Hairline()
            ListRow(serviceName(s.name), detail = s.name.takeIf { serviceName(it) != it.removeSuffix(".service") }, value = secs(s.s))
        }
    }
    if (b.history.isNotEmpty()) {
        SectionHeader("Earlier starts")
        val fmt = java.text.SimpleDateFormat("d MMM, HH:mm", java.util.Locale.getDefault())
        b.history.forEachIndexed { i, r ->
            if (i > 0) Hairline()
            ListRow(fmt.format(java.util.Date(r.at * 1000)), detail = r.version.ifBlank { null },
                value = r.sound?.let { "Sound at %.1f s".format(it) } ?: "No sound")
        }
    }
    Btn("Check again", { vm.loadBoot() }, Modifier.fillMaxWidth().padding(top = 20.dp))
}

@Composable
private fun UpdatesPage(vm: PedalViewModel, onPedal: Boolean, onBack: () -> Unit) = Page("Updates", onBack) {
    LaunchedEffect(onPedal) { vm.checkUpdates() }
    val a = vm.available
    val p = vm.pedalUpdate
    val appRun = com.koubry.pistomporange.BuildConfig.VERSION_CODE
    vm.updateError?.let { Text(it, style = T.body2, modifier = Modifier.padding(bottom = 8.dp)) }
    SectionHeader("App")
    ListRow("This app", value = "Build $appRun")
    if (a != null) {
        Hairline()
        if (a.appRun > appRun) {
            ListRow("Newer app", value = "Build ${a.appRun}")
            Btn("Download and install", { vm.installApp() }, Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Primary)
            Text("Android asks once to allow installs from this app. Your settings stay.", style = T.small,
                modifier = Modifier.padding(top = 8.dp))
        } else ListRow("Newest on GitHub", value = if (a.appRun > 0) "Build ${a.appRun}, you have it" else "Not found")
    }
    SectionHeader("Pedal")
    if (!onPedal) {
        Text("Connect to the pedal over Wi-Fi to update it.", style = T.body2)
        return@Page
    }
    ListRow("Software", value = p?.version ?: vm.status.version.ifBlank { "Asking…" })
    if (p != null && p.state in listOf("trial", "done") && p.previous.isNotBlank() && p.previous != p.version) {
        Hairline()
        ListRow("Last update", value = "From ${p.previous}")
    }
    if (p?.restartAudio == true) {
        Text("Updated. Restart audio to finish: about 5 s of silence, the preset and your changes stay.", style = T.body2,
            modifier = Modifier.padding(top = 12.dp))
        Btn("Restart audio now", { vm.command("apply"); vm.message = "Audio restarting, about 5 s of silence"; vm.checkUpdates() },
            Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Primary)
    }
    if (a != null && p != null) {
        Hairline()
        if (a.pedalRun > p.run && a.pedalUrl.isNotBlank()) {
            ListRow("Newer pedal software", value = "Build ${a.pedalRun}")
            Btn("Update the pedal", { vm.updatePedal() }, Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Primary)
            if (vm.status.wifi == "client") Btn("Let the pedal download it", { vm.pedalFetchesUpdate() },
                Modifier.fillMaxWidth().padding(top = 8.dp))
            Text("Scripts, services and the app link update in place. The sound doesn't stop. If the pedal doesn't " +
                "answer afterwards, it goes back to this version by itself. Kernel, plugins and presets come with a new " +
                "image.", style = T.small, modifier = Modifier.padding(top = 8.dp))
        } else ListRow("Newest on GitHub", value = if (a.pedalRun > 0) "Build ${a.pedalRun}, the pedal has it" else "Not found")
    }
    if (p?.canGoBack == true) {
        Btn("Go back to the previous version", { vm.pedalGoBack() }, Modifier.fillMaxWidth().padding(top = 16.dp))
    }
    if (p?.state == "failed") Text("The last update didn't go in: ${p.detail}", style = T.body2, modifier = Modifier.padding(top = 8.dp))
    if (p?.state == "rolled_back") Text("The pedal went back: ${p.detail}", style = T.body2, modifier = Modifier.padding(top = 8.dp))
    SystemUpdates(vm)
    Btn("Check again", { vm.checkUpdates() }, Modifier.fillMaxWidth().padding(top = 20.dp))
}

/** Full system updates (docs/UPDATES.md): everything, written next to the running system, one restart. */
@Composable
private fun SystemUpdates(vm: PedalViewModel) {
    val s = vm.system ?: return
    var confirmBack by remember { mutableStateOf(false) }
    SectionHeader("Full updates")
    if (!s.ab) {
        Text("Kernel, plugins and factory content update with the newer card layout. Flash the newest card image " +
            "once: export your presets first (Presets menu, Export all presets).", style = T.body2)
        return
    }
    ListRow("System", value = s.system.ifBlank { s.version }.ifBlank { "Asking…" })
    if (s.otherVersion.isNotBlank()) {
        Hairline()
        ListRow("Kept to go back to", value = s.otherVersion)
    }
    // what the last update did, for a week
    val recent = s.lastAt > 0 && System.currentTimeMillis() / 1000 - s.lastAt < 7 * 86400
    if (recent) when (s.lastResult) {
        "kept" -> if (s.lastPrevious.isNotBlank() && s.lastPrevious != s.lastVersion)
            Note("Updated to ${s.lastVersion} (from ${s.lastPrevious}).")
        "went-back" -> Note("The new system${if (s.lastFailed.isNotBlank()) " (${s.lastFailed})" else ""} didn't start properly, " +
            "so the pedal went back to ${s.lastVersion}. Nothing of yours changed.", C.warn)
        "failed" -> if (!s.busy && s.state != "ready") Note("The last update didn't go in: ${s.error.ifBlank { "it stopped" }}. The pedal is as it was.", C.warn)
    }
    val offer = vm.systemOffer()
    when {
        s.busy -> {
            Text(s.note.ifBlank { "Updating…" }, style = T.body, modifier = Modifier.padding(top = 12.dp))
            ProgressLine(s.percent / 100f)
            if (s.downloadTotal > 0) Text("Downloaded %d of %d MB".format(s.downloaded / 1_000_000, s.downloadTotal / 1_000_000),
                style = T.small, modifier = Modifier.padding(top = 6.dp))
            Text("You can keep playing. The sound comes first; the update waits for it.", style = T.small,
                modifier = Modifier.padding(top = 4.dp))
            Btn("Stop", { vm.cancelSystem() }, Modifier.fillMaxWidth().padding(top = 10.dp))
        }
        s.state == "ready" -> {
            Note("${s.target.ifBlank { "The new system" }} is ready. Restart the pedal to finish: it checks the new " +
                "system for a minute or two and goes back by itself if something's wrong.")
            Btn("Restart now", { vm.restartForSystem() }, Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Primary)
        }
        s.state == "trial" -> Note("Checking the new system…")
        offer != null -> {
            Hairline()
            ListRow("Newer system", value = offer.version)
            Btn("Install", { vm.installSystem() }, Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Primary)
            Text("Kernel, plugins, factory content: everything. Written next to the running system while you play; " +
                "only what changed is downloaded (at most ${offer.size / 1_000_000} MB). One restart to finish. If the new " +
                "system doesn't start properly, the pedal goes back by itself.", style = T.small, modifier = Modifier.padding(top = 8.dp))
        }
    }
    if (s.canGoBack && !s.busy && s.state != "ready") {
        Btn("Go back to ${s.otherVersion}", { confirmBack = true }, Modifier.fillMaxWidth().padding(top = 12.dp))
    }
    if (confirmBack) Confirm("Go back to ${s.otherVersion}?", "The pedal restarts on the previous system. Your presets and settings stay.",
        "Go back", { vm.systemGoBack() }, { confirmBack = false })
}

@Composable
private fun Note(text: String, color: Color = C.text2) {
    Text(text, style = T.body2.copy(color = color), modifier = Modifier.padding(top = 10.dp))
}

@Composable
private fun ProgressLine(f: Float) {
    val anim by animateFloatAsState(f.coerceIn(0f, 1f), label = "progress")
    Box(Modifier.fillMaxWidth().padding(top = 8.dp).height(6.dp).clip(R4).background(C.accent.copy(alpha = 0.2f))) {
        Box(Modifier.fillMaxWidth(anim).fillMaxHeight().background(C.accent))
    }
}

@Composable
private fun PhonePage(vm: PedalViewModel, onBack: () -> Unit) = Page("Hotspot password", onBack) {
    val onPedal = vm.linkState == Link.Wifi && !vm.demo
    var psk by remember { mutableStateOf(if (onPedal) "" else vm.prefs.hotspotPassword) }
    if (onPedal) {
        Text("The password for the pedal's own hotspot. Anyone who has it can join and change your sounds. Phones paired " +
            "with the pedal over Bluetooth pick up a new password by themselves. Tell it to anyone else.",
            style = T.body2, modifier = Modifier.padding(bottom = 8.dp))
        if (vm.prefs.hotspotPassword != Prefs.DEFAULT_PSK && vm.config["PSO_AP_PSK_DEFAULT"] != "1")
            ListRow("Current password", value = vm.prefs.hotspotPassword)
        Field("New password, 8 to 63 characters", psk, { psk = it })
        Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Btn("Make a strong one", { psk = strongPassword() }, Modifier.weight(1f))
            Btn("Change it", {
                if (psk.length !in 8..63) vm.message = "Use 8 to 63 characters"
                else vm.saveConfig(mapOf("PSO_AP_PSK" to psk))
            }, Modifier.weight(1f), kind = Kind.Primary)
        }
        Text("The pedal restarts its hotspot and this phone joins it again with the new password.", style = T.small,
            modifier = Modifier.padding(top = 8.dp))
    } else {
        Text("The app gives each pedal its own hotspot password the first time it connects. Phones paired with the pedal " +
            "get it over Bluetooth by themselves. Type it here only for a phone that isn't paired (another phone with the " +
            "app shows it under Settings, Hotspot password).",
            style = T.body2, modifier = Modifier.padding(bottom = 8.dp))
        Field("Pedal hotspot password", psk, { psk = it }, secret = true)
        Btn("Save", { if (psk.length in 8..63) { vm.prefs.hotspotPassword = psk; vm.message = "Saved" } else vm.message = "Use 8 to 63 characters" },
            Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Primary)
    }
}

@Composable
private fun Tone3000Page(vm: PedalViewModel, onBack: () -> Unit) = Page("TONE3000", onBack) {
    var enabled by remember { mutableStateOf(vm.prefs.t3kEnabled) }
    Text("TONE3000 is a free library of NAM amp and pedal captures. Connect your account to browse it in Tones and send captures to the pedal.",
        style = T.body2, modifier = Modifier.padding(bottom = 8.dp))
    ListRow("Use TONE3000", trailing = { Toggle(enabled, { enabled = it; vm.prefs.t3kEnabled = it }) })
    Hairline()
    if (!enabled) return@Page
    ListRow("Account", value = if (vm.t3kSignedIn) "Connected" else "Not connected", valueColor = if (vm.t3kSignedIn) C.text else C.text3)
    if (vm.t3kSignedIn) Btn("Sign out", { vm.t3kSignOut() }, Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Danger)
    else Btn("Connect account", { vm.t3kConnect() }, Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Primary)
    SectionHeader("Developer key")
    var key by remember { mutableStateOf(if (vm.prefs.t3kKeyIsCustom) vm.prefs.t3kKey else "") }
    Text("Optional. Leave empty to use the app's own key.", style = T.body2)
    Field("Publishable key", key, { key = it })
    Btn("Save key", { vm.prefs.t3kKey = key; vm.message = "Key saved" }, Modifier.padding(top = 6.dp))
}

// ------------------------------------------------------------------ Pedal status
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SystemSheet(vm: PedalViewModel) {
    val s = vm.status
    Sheet({ vm.systemOpen = false }) {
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
            var ask by remember { mutableStateOf<String?>(null) }
            if (vm.linkState == Link.Wifi || vm.demo) {
                // two to a row: three side by side cut "Restart audio" short on a phone
                Row(Modifier.fillMaxWidth().padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Btn("Restart audio", { vm.command("apply"); vm.message = "Audio restarting, about 5 s of silence" }, Modifier.weight(1f))
                    Btn("Restart pedal", { ask = "reboot" }, Modifier.weight(1f))
                }
                Btn("Turn off", { ask = "poweroff" }, Modifier.fillMaxWidth().padding(top = 8.dp))
            }
            Btn("Disconnect", { vm.systemOpen = false; vm.disconnect() }, Modifier.fillMaxWidth().padding(top = 12.dp), kind = Kind.Danger)
            ask?.let { a ->
                Confirm(if (a == "reboot") "Restart the pedal?" else "Turn the pedal off?",
                    if (a == "reboot") "The sound stops for about 40 s. Connect again once it's back."
                    else "The sound stops. Unplug the power once the light stops blinking. Plug it back in to start it.",
                    if (a == "reboot") "Restart" else "Turn off",
                    onConfirm = { vm.systemOpen = false; vm.power(a) }, onDismiss = { ask = null }, danger = a == "poweroff")
            }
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
    // Off the pedal's hotspot the editor only answers phones that showed the pedal's key, so ask first.
    var ready by remember { mutableStateOf(vm.demo) }
    LaunchedEffect(Unit) { vm.openWeb(); ready = true }
    // Back walks the editor's own history first, then returns to Settings.
    BackHandler(enabled = canBack) { web?.goBack() }
    Column(Modifier.fillMaxSize()) {
        Header("Classic editor", onBack = { vm.go(Screen.Settings) })
        if (vm.demo) {
            Text("The classic editor runs on the pedal. Connect a real pedal to open it.", style = T.body2, modifier = Modifier.padding(16.dp))
            return@Column
        }
        if (!ready) return@Column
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
