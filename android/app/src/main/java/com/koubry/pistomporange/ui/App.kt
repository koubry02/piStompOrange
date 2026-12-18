package com.koubry.pistomporange.ui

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
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AccountTree
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.LibraryMusic
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.Speaker
import androidx.compose.material.icons.outlined.Stadium
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.koubry.pistomporange.Link
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.Screen

/** True on tablets and phones in landscape: side-by-side layouts. */
val LocalWide = androidx.compose.runtime.staticCompositionLocalOf { false }
/** Landscape phone: wide but short, so big tiles give way to compact controls. */
val LocalShort = androidx.compose.runtime.staticCompositionLocalOf { false }

@Composable
fun App(vm: PedalViewModel, openUrl: (String) -> Unit) {
    PsoTheme { androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxSize()) {
    androidx.compose.runtime.CompositionLocalProvider(LocalWide provides (maxWidth >= 720.dp), LocalShort provides (maxHeight < 520.dp)) {
        val snack = remember { SnackbarHostState() }
        LaunchedEffect(vm.message) { vm.message?.let { snack.showSnackbar(it); vm.message = null } }
        val connected = vm.linkState == Link.Wifi || vm.linkState == Link.Bluetooth
        val screen = when {
            !connected && vm.screen == Screen.Settings -> Screen.Settings
            !connected -> Screen.Pedals
            vm.linkState == Link.Bluetooth && vm.screen !in setOf(Screen.Gig, Screen.Settings) -> Screen.Gig
            else -> vm.screen
        }
        Box(Modifier.fillMaxSize().background(C.bg)) {
            Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
                if (connected && screen != Screen.Classic) TopBar(vm)
                Box(Modifier.weight(1f).fillMaxWidth()) {
                    when (screen) {
                        Screen.Pedals -> PedalsScreen(vm)
                        Screen.Board -> BoardScreen(vm)
                        Screen.Gig -> GigScreen(vm)
                        Screen.Presets -> PresetsScreen(vm)
                        Screen.Amps -> AmpsScreen(vm)
                        Screen.Settings -> SettingsScreen(vm, openUrl)
                        Screen.Classic -> ClassicEditor(vm)
                    }
                }
                if (connected && screen != Screen.Classic) BottomNav(vm, screen)
            }
            SnackbarHost(snack, Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(bottom = 72.dp)) { d ->
                Snackbar(d, containerColor = C.surface3, contentColor = C.text, shape = RoundedCornerShape(10.dp))
            }
            if (vm.tunerOpen) TunerOverlay(vm)
            vm.pendingPreset?.let { p ->
                AlertDialog(
                    onDismissRequest = { vm.pendingPreset = null }, containerColor = C.surface1,
                    title = { Text("Unsaved changes", style = T.heading) },
                    text = { Text("\"${vm.status.board}\" has edits. Save them before loading \"${p.title}\"?", style = T.body2) },
                    confirmButton = { TextButton(onClick = { vm.savePreset(vm.status.board, false); vm.loadPreset(p, force = true) }) { Text("Save and load", color = C.accent) } },
                    dismissButton = { TextButton(onClick = { vm.loadPreset(p, force = true) }) { Text("Discard", color = C.bad) } },
                )
            }
            vm.busy?.let { Busy(it) }
            vm.deviceCode?.let { dc ->
                AlertDialog(
                    onDismissRequest = {}, containerColor = C.surface1,
                    confirmButton = { TextButton(onClick = { openUrl(dc.verifyUrlComplete) }) { Text("Open tone3000.com", color = C.accent) } },
                    title = { Text("Connect TONE3000", style = T.heading) },
                    text = {
                        Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("Confirm this code on tone3000.com/activate", style = T.body2, textAlign = TextAlign.Center)
                            Spacer(Modifier.height(14.dp))
                            Text(dc.userCode, style = T.display.copy(fontSize = 34.sp, fontFamily = FontFamily.Monospace, color = C.accent))
                            Spacer(Modifier.height(14.dp))
                            Text("This closes by itself once you confirm.", style = T.micro)
                        }
                    },
                )
            }
        }
    } } }
}

@Composable
private fun TopBar(vm: PedalViewModel) {
    Row(Modifier.fillMaxWidth().height(48.dp).padding(start = 16.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(8.dp).clip(CircleShape).background(if (vm.linkState == Link.Wifi) C.ok else C.warn))
        Spacer(Modifier.width(8.dp))
        Text(vm.status.name.ifBlank { "piStomp" }, style = T.label.copy(color = C.text), maxLines = 1, overflow = TextOverflow.Ellipsis)
        Spacer(Modifier.width(8.dp))
        Text(if (vm.demo) "Demo" else if (vm.status.variant == "rt") "v0.2 rt" else "v0.1 stable",
            style = T.micro.copy(color = if (vm.demo) C.warn else C.text3))
        Spacer(Modifier.weight(1f))
        IconAction(Icons.Outlined.Close, "Disconnect", { vm.disconnect() })
    }
}

@Composable
private fun BottomNav(vm: PedalViewModel, current: Screen) {
    val items = if (vm.linkState == Link.Bluetooth) listOf(
        Triple(Screen.Gig, "Gig", Icons.Outlined.Stadium), Triple(Screen.Settings, "Settings", Icons.Outlined.Settings),
    ) else listOf(
        Triple(Screen.Board, "Board", Icons.Outlined.AccountTree), Triple(Screen.Gig, "Gig", Icons.Outlined.Stadium),
        Triple(Screen.Presets, "Presets", Icons.Outlined.LibraryMusic), Triple(Screen.Amps, "Amps", Icons.Outlined.Speaker),
        Triple(Screen.Settings, "Settings", Icons.Outlined.Settings),
    )
    Column {
        Box(Modifier.fillMaxWidth().height(1.dp).background(C.line))
        Row(Modifier.fillMaxWidth().height(if (LocalShort.current) 52.dp else 64.dp).background(C.surface1), horizontalArrangement = Arrangement.SpaceAround) {
            items.forEach { (s, label, icon) -> NavItem(label, icon, s == current, Modifier.weight(1f)) { vm.screen = s } }
        }
    }
}

@Composable
private fun NavItem(label: String, icon: ImageVector, selected: Boolean, modifier: Modifier, onClick: () -> Unit) {
    Column(modifier.fillMaxSize().clickable(onClick = onClick), horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center) {
        Box(Modifier.width(48.dp).height(28.dp).clip(RoundedCornerShape(14.dp)).background(if (selected) C.surface3 else C.surface1),
            contentAlignment = Alignment.Center) {
            Icon(icon, label, tint = if (selected) C.accent else C.text2, modifier = Modifier.size(22.dp))
        }
        Text(label, style = T.micro.copy(color = if (selected) C.text else C.text3))
    }
}

@Composable
private fun Busy(text: String) {
    Box(Modifier.fillMaxSize().background(C.bg.copy(alpha = 0.6f)).clickable(enabled = true, onClick = {}), contentAlignment = Alignment.Center) {
        Row(Modifier.clip(RoundedCornerShape(12.dp)).background(C.surface2).padding(20.dp), verticalAlignment = Alignment.CenterVertically) {
            CircularProgressIndicator(Modifier.size(22.dp), color = C.accent, strokeWidth = 2.5.dp)
            Spacer(Modifier.width(14.dp))
            Text(text, style = T.body)
        }
    }
}
