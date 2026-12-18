package com.koubry.pistomporange.ui

import android.app.Activity
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AccountTree
import androidx.compose.material.icons.outlined.LibraryMusic
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.Speaker
import androidx.compose.material.icons.outlined.ViewModule
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.koubry.pistomporange.Link
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.Screen

/** Tablets, and phones in landscape: side-by-side layouts and a navigation rail. */
val LocalWide = staticCompositionLocalOf { false }
/** Landscape phone: little height, so headers shrink. */
val LocalShort = staticCompositionLocalOf { false }

private data class Dest(val screen: Screen, val label: String, val icon: ImageVector)

@Composable
fun App(vm: PedalViewModel, openUrl: (String) -> Unit) {
    PsoTheme {
        BoxWithConstraints(Modifier.fillMaxSize().background(C.bg)) {
            val wide = maxWidth >= 720.dp
            CompositionLocalProvider(LocalWide provides wide, LocalShort provides (maxHeight < 520.dp)) {
                AppBody(vm, openUrl, wide)
            }
        }
    }
}

@Composable
private fun AppBody(vm: PedalViewModel, openUrl: (String) -> Unit, wide: Boolean) {
    val snack = remember { SnackbarHostState() }
    val activity = LocalContext.current as? Activity
    var lastBack by remember { mutableLongStateOf(0L) }
    LaunchedEffect(vm.message) { vm.message?.let { snack.showSnackbar(it); vm.message = null } }

    val connected = vm.linkState == Link.Wifi || vm.linkState == Link.Bluetooth
    val screen = vm.visibleScreen()

    // One place decides what Back does (see docs/UX-AUDIT.md): close the top layer, then go home,
    // and only leave the app on a second press, so a stray thumb mid-song doesn't drop the pedal.
    BackHandler {
        if (vm.back()) return@BackHandler
        val now = System.currentTimeMillis()
        if (connected && now - lastBack > 2500) {
            lastBack = now
            vm.message = "Press back again to disconnect and close"
        } else {
            vm.disconnect(); activity?.finish()
        }
    }

    val dests = when {
        !connected -> emptyList()
        vm.linkState == Link.Bluetooth -> listOf(Dest(Screen.Gig, "Gig", Icons.Outlined.ViewModule), Dest(Screen.Settings, "Settings", Icons.Outlined.Settings))
        else -> listOf(
            Dest(Screen.Board, "Board", Icons.Outlined.AccountTree), Dest(Screen.Gig, "Gig", Icons.Outlined.ViewModule),
            Dest(Screen.Presets, "Presets", Icons.Outlined.LibraryMusic), Dest(Screen.Amps, "Tones", Icons.Outlined.Speaker),
            Dest(Screen.Settings, "Settings", Icons.Outlined.Settings),
        )
    }
    val showNav = dests.isNotEmpty() && screen != Screen.Classic

    Box(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
            if (showNav && wide) Rail(dests, screen) { vm.go(it) }
            Column(Modifier.weight(1f).fillMaxHeight()) {
                Box(Modifier.weight(1f).fillMaxWidth()) {
                    when (screen) {
                        Screen.Pedals -> PedalsScreen(vm)
                        Screen.Board -> BoardScreen(vm)
                        Screen.Gig -> GigScreen(vm)
                        Screen.Presets -> PresetsScreen(vm)
                        Screen.Amps -> AmpsScreen(vm)
                        Screen.Settings -> SettingsScreen(vm)
                        Screen.Classic -> ClassicEditor(vm)
                    }
                }
                if (showNav && !wide) BottomBar(dests, screen) { vm.go(it) }
            }
        }
        SnackbarHost(snack, Modifier.align(Alignment.BottomCenter).navigationBarsPadding()
            .padding(bottom = if (showNav && !wide) 72.dp else 16.dp, start = 12.dp, end = 12.dp)) { d ->
            Snackbar(d, containerColor = C.high, contentColor = C.text, shape = R6)
        }
        if (vm.tunerOpen) TunerOverlay(vm)
        if (vm.systemOpen) SystemSheet(vm)
        vm.pendingPreset?.let { p ->
            Confirm(
                title = "Save changes to ${vm.status.board}?",
                text = "You edited this preset. Loading ${p.title} without saving drops those edits.",
                confirm = "Save and load", onConfirm = { vm.savePreset(vm.status.board, false); vm.loadPreset(p, force = true) },
                other = "Don't save", onOther = { vm.loadPreset(p, force = true) },
                onDismiss = { vm.pendingPreset = null },
            )
        }
        vm.busy?.let { Busy(it) }
        vm.deviceCode?.let { dc -> Tone3000SignIn(vm, dc, openUrl) }
    }
}

@Composable
private fun BottomBar(dests: List<Dest>, current: Screen, onGo: (Screen) -> Unit) {
    Column {
        Hairline()
        Row(Modifier.fillMaxWidth().height(if (LocalShort.current) 52.dp else 64.dp).background(C.bg)) {
            dests.forEach { d -> NavItem(d, d.screen == current, Modifier.weight(1f)) { onGo(d.screen) } }
        }
    }
}

@Composable
private fun Rail(dests: List<Dest>, current: Screen, onGo: (Screen) -> Unit) {
    Row {
        Column(Modifier.width(80.dp).fillMaxHeight().padding(top = 12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            dests.forEach { d -> NavItem(d, d.screen == current, Modifier.fillMaxWidth().height(68.dp)) { onGo(d.screen) } }
        }
        Box(Modifier.width(1.dp).fillMaxHeight().background(C.line))
    }
}

@Composable
private fun NavItem(d: Dest, selected: Boolean, modifier: Modifier, onClick: () -> Unit) {
    Column(modifier.fillMaxHeight().clickable(onClick = onClick), horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center) {
        Icon(d.icon, null, tint = if (selected) C.accent else C.text3, modifier = Modifier.size(24.dp))
        Spacer(Modifier.height(2.dp))
        Text(d.label, style = T.small.copy(color = if (selected) C.text else C.text3))
    }
}

@Composable
fun Confirm(
    title: String, text: String, confirm: String, onConfirm: () -> Unit, onDismiss: () -> Unit,
    other: String? = null, onOther: () -> Unit = {}, danger: Boolean = false,
) {
    AlertDialog(
        onDismissRequest = onDismiss, containerColor = C.raised, shape = R6,
        title = { Text(title, style = T.heading) },
        text = { Text(text, style = T.body2) },
        confirmButton = {
            TextButton(onClick = { onDismiss(); onConfirm() }) { Text(confirm, style = T.button.copy(color = if (danger) C.bad else C.accent)) }
        },
        dismissButton = {
            Row {
                if (other != null) TextButton(onClick = { onDismiss(); onOther() }) { Text(other, style = T.button.copy(color = C.text)) }
                TextButton(onClick = onDismiss) { Text("Cancel", style = T.button.copy(color = C.text2)) }
            }
        },
    )
}

@Composable
private fun Busy(text: String) {
    Box(Modifier.fillMaxSize().background(C.bg.copy(alpha = 0.7f)).clickable(enabled = true, onClick = {}), contentAlignment = Alignment.Center) {
        Row(Modifier.background(C.raised, R6).padding(horizontal = 20.dp, vertical = 18.dp), verticalAlignment = Alignment.CenterVertically) {
            CircularProgressIndicator(Modifier.size(22.dp), color = C.accent, strokeWidth = 2.5.dp)
            Spacer(Modifier.width(14.dp))
            Text(text, style = T.body)
        }
    }
}

/**
 * TONE3000 sign-in. Nothing leaves the app until you tap "Open tone3000.com"; the code is shown too,
 * so you can approve on a computer instead. Cancel, Back or tapping outside stops waiting.
 */
@Composable
private fun Tone3000SignIn(vm: PedalViewModel, dc: com.koubry.pistomporange.DeviceCode, openUrl: (String) -> Unit) {
    AlertDialog(
        onDismissRequest = { vm.t3kCancel() }, containerColor = C.raised, shape = R6,
        title = { Text(if (vm.t3kWaiting) "Waiting for TONE3000" else "Connect TONE3000", style = T.heading) },
        text = {
            Column {
                Text(if (vm.t3kWaiting) "Approve piStompOrange on tone3000.com, then come back here. This closes by itself."
                    else "tone3000.com opens in your browser. Sign in and approve piStompOrange, then come back to the app.", style = T.body2)
                Spacer(Modifier.height(16.dp))
                Text("On another device? Go to tone3000.com/activate and enter", style = T.small)
                Text(dc.userCode, style = T.title.copy(color = C.accent, letterSpacing = 3.sp))
                if (vm.t3kWaiting) Row(Modifier.padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(Modifier.size(16.dp), color = C.text3, strokeWidth = 2.dp)
                    Spacer(Modifier.width(10.dp))
                    Text("Waiting", style = T.small)
                }
            }
        },
        confirmButton = {
            TextButton(onClick = { vm.t3kOpen(openUrl) }) {
                Text(if (vm.t3kWaiting) "Open again" else "Open tone3000.com", style = T.button.copy(color = C.accent))
            }
        },
        dismissButton = { TextButton(onClick = { vm.t3kCancel() }) { Text("Cancel", style = T.button.copy(color = C.text2)) } },
    )
}
