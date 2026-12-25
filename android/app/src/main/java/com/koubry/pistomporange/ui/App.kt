package com.koubry.pistomporange.ui

import android.app.Activity
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.Crossfade
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.window.Dialog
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
import androidx.compose.material.icons.outlined.PlayCircleOutline
import androidx.compose.material.icons.outlined.Settings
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

/** Screen tests draw sheets in place: a real bottom sheet is its own window, which they can't capture. */
val LocalInlineSheets = staticCompositionLocalOf { false }

/** A bottom sheet that opens fully. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Sheet(onDismiss: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    if (LocalInlineSheets.current) {
        Column(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.5f))) {
            Spacer(Modifier.weight(1f))
            Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)).background(C.cell).padding(top = 22.dp), content = content)
        }
    } else ModalBottomSheet(onDismissRequest = onDismiss, containerColor = C.cell,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), content = content)
}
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
            Dest(Screen.Play, "Play", Icons.Outlined.PlayCircleOutline), Dest(Screen.Presets, "Presets", Icons.Outlined.LibraryMusic),
            Dest(Screen.Settings, "Settings", Icons.Outlined.Settings),
        )
    }
    val showNav = dests.isNotEmpty() && screen != Screen.Classic
    // The tab that stays lit: Tones lives under Presets, and a page opened from a tab (the Band from Play) keeps its tab.
    val lit = when {
        screen == Screen.Amps -> Screen.Presets
        screen == Screen.Settings && vm.settingsPage != null && vm.pageFrom != null && dests.any { it.screen == vm.pageFrom } -> vm.pageFrom!!
        else -> screen
    }

    Box(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
            if (showNav && wide) Rail(dests, lit) { vm.go(it) }
            Column(Modifier.weight(1f).fillMaxHeight()) {
                // A short fade between screens: you see where you went without waiting for it.
                Crossfade(screen, Modifier.weight(1f).fillMaxWidth(), animationSpec = tween(140), label = "screen") { shown ->
                    Box(Modifier.fillMaxSize()) {
                        when (shown) {
                            Screen.Pedals -> PedalsScreen(vm)
                            Screen.Board -> BoardScreen(vm)
                            Screen.Gig -> GigScreen(vm)
                            Screen.Play -> PlayScreen(vm)
                            Screen.Presets -> PresetsScreen(vm)
                            Screen.Amps -> AmpsScreen(vm)
                            Screen.Settings -> SettingsScreen(vm)
                            Screen.Classic -> ClassicEditor(vm)
                        }
                    }
                }
                if (showNav && !wide) BottomBar(dests, lit) { vm.go(it) }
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
        if (vm.tourOpen) Tour(vm, wide)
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

/** One page of the quick tour. */
private data class TourPage(val title: String, val text: String, val icon: ImageVector, val screen: Screen?)

private val TOUR = listOf(
    TourPage("Board", "Your signal chain, left to right. Tap a block to change its knobs, hold a knob for a big slider, " +
        "drag a block to move it, tap + to add an effect.", Icons.Outlined.AccountTree, Screen.Board),
    TourPage("Gig", "Big buttons for playing live: scenes, stomps and the next or previous preset. Easy to hit with " +
        "the phone on a music stand.", Icons.Outlined.ViewModule, Screen.Gig),
    TourPage("Play", "A band that follows you, a looper, music from your phone through the pedal, and Tone match: a " +
        "preset built from the guitar in a song.", Icons.Outlined.PlayCircleOutline, Screen.Play),
    TourPage("Presets and Tones", "Every preset on the pedal, with tags and setlists for a gig. Tones next to it: amp " +
        "and pedal captures from TONE3000 to try while you play.", Icons.Outlined.LibraryMusic, Screen.Presets),
)

/** A page for each part of the app; shown after the first pedal connects, and from Settings. */
@Composable
private fun Tour(vm: PedalViewModel, wide: Boolean) {
    var page by remember { mutableIntStateOf(0) }
    val last = page == TOUR.size - 1
    fun close() { vm.tourOpen = false }
    Dialog(onDismissRequest = ::close) {
        Column(Modifier.widthIn(max = if (wide) 520.dp else 400.dp).clip(R6).background(C.raised).padding(24.dp)) {
            AnimatedContent(page, transitionSpec = {
                val dir = if (targetState > initialState) 1 else -1
                (slideInHorizontally(tween(200)) { it / 4 * dir } + fadeIn(tween(200))) togetherWith fadeOut(tween(120))
            }, label = "tour") { i ->
                val p = TOUR[i]
                Column {
                    Icon(p.icon, null, tint = C.accent, modifier = Modifier.size(40.dp))
                    Spacer(Modifier.height(16.dp))
                    Text(p.title, style = T.title)
                    Spacer(Modifier.height(8.dp))
                    Text(p.text, style = T.body)
                }
            }
            Spacer(Modifier.height(20.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("${page + 1} of ${TOUR.size}", style = T.small, modifier = Modifier.weight(1f))
                if (!last) TextButton(onClick = ::close) { Text("Skip", style = T.button.copy(color = C.text2)) }
                if (page > 0) TextButton(onClick = { page-- }) { Text("Back", style = T.button.copy(color = C.text)) }
                TextButton(onClick = {
                    if (last) close() else page++
                }) { Text(if (last) "Start playing" else "Next", style = T.button.copy(color = C.accent)) }
            }
        }
    }
}
