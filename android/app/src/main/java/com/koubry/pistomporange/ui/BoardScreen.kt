package com.koubry.pistomporange.ui

import androidx.compose.runtime.LaunchedEffect
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.material.icons.outlined.Language
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.SaveAs
import androidx.compose.material.icons.automirrored.outlined.Undo
import androidx.compose.material.icons.automirrored.outlined.Redo
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.PowerSettingsNew
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import com.koubry.pistomporange.Preset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.koubry.pistomporange.Block
import com.koubry.pistomporange.BlockDetail
import com.koubry.pistomporange.Control
import com.koubry.pistomporange.FileParam
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.Scene
import com.koubry.pistomporange.Screen

/**
 * Board: preset, scenes, the signal chain, and the selected block's controls docked underneath
 * (beside the chain on a landscape phone). Same arrangement as hardware modelers, so it reads at a glance.
 */
@Composable
fun BoardScreen(vm: PedalViewModel) {
    val short = LocalShort.current
    val open = vm.selected != null
    // The panel's size is the player's: drag its edge (up and down in portrait, sideways in landscape).
    // Dragging it nearly shut closes the block; the size is kept for next time.
    var tall by remember { mutableFloatStateOf(vm.prefs.panelTall.coerceIn(PANEL_MIN, PANEL_MAX)) }
    var wide by remember { mutableFloatStateOf(vm.prefs.panelWide.coerceIn(PANEL_MIN, PANEL_MAX)) }
    if (short) {
        BoxWithConstraints(Modifier.fillMaxSize()) {
            val total = maxWidth
            val density = LocalDensity.current
            Row(Modifier.fillMaxSize()) {
                Column(Modifier.weight(1f).fillMaxHeight()) {
                    PresetHeader(vm); ScenesRow(vm); ChainView(vm, Modifier.weight(1f).fillMaxWidth())
                }
                AnimatedVisibility(open, enter = slideInHorizontally { it }, exit = slideOutHorizontally { it }) {
                    Row(Modifier.fillMaxHeight().width(total * wide)) {
                        PanelHandle(vertical = false, onDrag = { px ->
                            wide = (wide - with(density) { px.toDp() } / total).coerceIn(0.1f, PANEL_MAX)
                        }, onEnd = {
                            if (wide < PANEL_MIN) { wide = vm.prefs.panelWide.coerceIn(PANEL_MIN, PANEL_MAX); vm.select(null) }
                            else vm.prefs.panelWide = wide
                        })
                        Inspector(vm)
                    }
                }
            }
        }
    } else {
        Column(Modifier.fillMaxSize()) {
            PresetHeader(vm)
            ScenesRow(vm)
            BoxWithConstraints(Modifier.weight(1f).fillMaxWidth()) {
                val total = maxHeight
                val density = LocalDensity.current
                val panel = total * tall
                ChainView(vm, Modifier.fillMaxSize(), bottomPad = if (open) panel else 0.dp)
                // The editor slides up over the lower part; the chain stays in view above it.
                androidx.compose.animation.AnimatedVisibility(visible = open, modifier = Modifier.align(Alignment.BottomCenter), enter = slideInVertically { it }, exit = slideOutVertically { it }) {
                    Column(Modifier.fillMaxWidth().height(panel).background(C.bg)) {
                        PanelHandle(vertical = true, onDrag = { px ->
                            tall = (tall - with(density) { px.toDp() } / total).coerceIn(0.1f, PANEL_MAX)
                        }, onEnd = {
                            if (tall < PANEL_MIN) { tall = vm.prefs.panelTall.coerceIn(PANEL_MIN, PANEL_MAX); vm.select(null) }
                            else vm.prefs.panelTall = tall
                        })
                        Inspector(vm)
                    }
                }
            }
        }
    }
    if (vm.adding) AddBlockSheet(vm, onDismiss = { vm.adding = false })
    if (vm.tempoOpen) TempoSheet(vm)
    vm.confirmRemove?.let { b ->
        if (b.isSplit || b.isMixer) Confirm("Remove the lanes?", "Lanes B to D and their effects go. Lane A stays in the chain.",
            "Remove lanes", { vm.removeBlock(b.id) }, { vm.confirmRemove = null }, danger = true)
        else Confirm("Remove ${b.name}?", "The cable reconnects around it. The saved preset keeps it until you press Save.",
            "Remove", { vm.removeBlock(b.id) }, { vm.confirmRemove = null }, danger = true)
    }
    vm.confirmLane?.let { (sp, lane) ->
        Confirm("Remove lane ${'A' + lane}?", "Its effects go with it. The other lanes keep playing.",
            "Remove lane", { vm.removeLane(sp.id, lane) }, { vm.confirmLane = null }, danger = true)
    }
}

private const val PANEL_MIN = 0.25f
private const val PANEL_MAX = 0.9f

/**
 * The block panel's edge: a bar with a grip to drag (top edge in portrait, left edge in landscape).
 * Big enough to grab with a thumb; the line marks where the chain ends and the panel starts.
 */
@Composable
private fun PanelHandle(vertical: Boolean, onDrag: (Float) -> Unit, onEnd: () -> Unit) {
    val drag = Modifier.pointerInput(vertical) {
        if (vertical) detectVerticalDragGestures(onDragEnd = onEnd, onDragCancel = onEnd) { c, dy -> c.consume(); onDrag(dy) }
        else detectHorizontalDragGestures(onDragEnd = onEnd, onDragCancel = onEnd) { c, dx -> c.consume(); onDrag(dx) }
    }
    if (vertical) {
        Box(Modifier.fillMaxWidth().height(20.dp).background(C.bg).then(drag).semantics { contentDescription = "Resize the block panel" },
            contentAlignment = Alignment.Center) {
            Box(Modifier.fillMaxWidth().height(1.dp).background(C.line).align(Alignment.TopCenter))
            Box(Modifier.size(width = 40.dp, height = 4.dp).clip(R4).background(C.text3))
        }
    } else {
        Box(Modifier.fillMaxHeight().width(20.dp).background(C.bg).then(drag).semantics { contentDescription = "Resize the block panel" },
            contentAlignment = Alignment.Center) {
            Box(Modifier.fillMaxHeight().width(1.dp).background(C.line).align(Alignment.CenterStart))
            Box(Modifier.size(width = 4.dp, height = 40.dp).clip(R4).background(C.text3))
        }
    }
}

/** "04  Orange Crunch": number in the accent, name in italic while it has unsaved edits. */
@Composable
fun PresetHeader(vm: PedalViewModel) {
    var menu by remember { mutableStateOf(false) }
    var saveAs by remember { mutableStateOf(false) }
    val short = LocalShort.current
    Column(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp, top = if (short) 4.dp else 10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Row(Modifier.weight(1f).clickable { vm.go(Screen.Presets) }, verticalAlignment = Alignment.Bottom) {
                if (vm.currentIndex >= 0 && !vm.onEmpty) {
                    Text("%02d".format(vm.currentIndex + 1), style = T.hero.copy(color = C.accent, fontSize = if (short) 26.sp else 34.sp))
                    // the scene playing, right after the number (as hardware shows "3A"): which version of the preset this is
                    vm.scenes.indexOfFirst { it.name == vm.currentScene }.takeIf { it in 0..25 && vm.scenes.size > 1 }?.let { i ->
                        Text(('A' + i).toString(), style = T.hero.copy(color = C.text2, fontSize = if (short) 26.sp else 34.sp))
                    }
                    Spacer(Modifier.width(10.dp))
                }
                Text(vm.status.board.ifBlank { "No preset" },
                    style = T.hero.copy(fontSize = if (short) 26.sp else 34.sp, fontStyle = if (vm.boardEdited) FontStyle.Italic else FontStyle.Normal),
                    maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Box {
                IconBtn(Icons.Outlined.MoreVert, "Preset options", { menu = true })
                DropdownMenu(menu, { menu = false }, containerColor = C.raised) {
                    MenuItem("Save as new preset", icon = Icons.Outlined.SaveAs) { menu = false; saveAs = true }
                    MenuItem("Pedal status", icon = Icons.Outlined.Info) { menu = false; vm.systemOpen = true }
                    MenuItem("Classic editor", icon = Icons.Outlined.Language) { menu = false; vm.go(Screen.Classic) }
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(top = 6.dp, end = 12.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TempoButton(vm)
            SmallButton("Tuner") { vm.openTuner(true) }
            IconBtn(Icons.AutoMirrored.Outlined.Undo, "Undo", { vm.undoLast() }, enabled = vm.undo.isNotEmpty(), tint = C.text)
            if (vm.redo.isNotEmpty()) IconBtn(Icons.AutoMirrored.Outlined.Redo, "Redo", { vm.redoLast() }, tint = C.text)
            Spacer(Modifier.weight(1f))
            HealthChip(vm)
            SmallButton("Save", primary = vm.boardEdited) { saveAs = true }
        }
        vm.backTo?.let { p -> BackToPrevious(vm, p, Modifier.padding(top = 6.dp)) }
        if (vm.status.pending) Notice("A safer buffer (%.1f ms) is ready.".format(vm.status.pendingLatency ?: 0.0), C.warn, "Use now") { vm.command("apply") }
        vm.updateNotice?.let { n -> Notice(n, C.accent, "Update") { vm.updateNotice = null; vm.openPage("updates") } }
        if (vm.pedalQuiet && !vm.demo) Notice("The pedal isn't answering. Is it on, and is this phone on its Wi-Fi? The app keeps trying.", C.bad)
        else if (vm.linkStateWifi() && !vm.status.interfaceOk && !vm.demo) Notice("No audio interface. Plug it into the USB-A port.", C.bad)
    }
    if (saveAs) SaveDialog(vm) { saveAs = false }
    if (vm.savingSetting) SaveSettingDialog(vm)
}

/** For a few seconds after a preset change: one tap back to the one before (a wrong press on stage). */
@Composable
fun BackToPrevious(vm: PedalViewModel, p: Preset, modifier: Modifier = Modifier) {
    Text("Back to ${p.title}", style = T.button.copy(color = C.accent), maxLines = 1, overflow = TextOverflow.Ellipsis,
        modifier = modifier.press { vm.goBackToPrevious() }.clip(R4).background(C.raised).padding(horizontal = 14.dp, vertical = 12.dp))
}

/** A name for the open block's settings, kept on this phone for any preset with the same effect. */
@Composable
private fun SaveSettingDialog(vm: PedalViewModel) {
    val d = vm.detail ?: run { vm.savingSetting = false; return }
    var name by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = { vm.savingSetting = false }, containerColor = C.raised,
        title = { Text("Save ${d.name} settings", style = T.heading) },
        text = { Column {
            Text("Keeps its knobs and switches as they are now, for this effect in any preset (block menu, Use).", style = T.body2)
            Field("Name, such as Warm lead", name, { name = it.take(32) })
            // the ones already kept for this effect: the same name replaces one, Forget removes it
            val uri = vm.blocks.firstOrNull { it.id == d.id }?.uri.orEmpty()
            var kept by remember { mutableStateOf(vm.blockSettings(uri)) }
            if (kept.isNotEmpty()) {
                Text("Kept for this effect", style = T.label, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
                kept.forEach { k ->
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Text(k.name, style = T.body, modifier = Modifier.weight(1f).clickable { name = k.name }.padding(vertical = 10.dp))
                        Text("Forget", style = T.button.copy(color = C.bad), modifier = Modifier.clip(R4)
                            .clickable { vm.forgetBlockSetting(uri, k.name); kept = vm.blockSettings(uri) }.padding(12.dp))
                    }
                }
            }
        } },
        confirmButton = { TextButton(onClick = { vm.saveBlockSetting(name); vm.savingSetting = false }) {
            Text("Save", style = T.button.copy(color = C.accent)) } },
        dismissButton = { TextButton(onClick = { vm.savingSetting = false }) { Text("Cancel", style = T.button.copy(color = C.text2)) } })
}

/**
 * Save asks first: keep the changes in this preset, or save them as a new one under the name typed here,
 * which leaves the preset as it was.
 */
@Composable
fun SaveDialog(vm: PedalViewModel, onDismiss: () -> Unit) {
    // From Empty there is only Save as new: Empty itself always stays empty.
    val empty = vm.onEmpty
    val current = if (empty) "" else vm.status.board
    var name by remember { mutableStateOf(current) }
    // A new preset starts with the tags of the one it came from.
    var tags by remember { mutableStateOf(vm.presets.firstOrNull { it.i == vm.currentIndex }?.tags ?: emptyList()) }
    var picking by remember { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = onDismiss, containerColor = C.raised, shape = R6,
        title = { Text("Save preset", style = T.heading) },
        text = {
            Column {
                OutlinedTextField(name, { name = it }, singleLine = true, textStyle = T.body, shape = R4, label = { Text("Name", style = T.small) },
                    colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = C.line, focusedBorderColor = C.text2, cursorColor = C.accent))
                Text(if (empty) "Empty stays empty: what you built becomes a new preset."
                    else if (current.isBlank()) "Save as new keeps these settings as a new preset."
                    else "Save replaces $current with what you hear now. Save as new keeps $current as it was.",
                    style = T.body2, modifier = Modifier.padding(top = 10.dp))
                Row(Modifier.fillMaxWidth().padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(if (tags.isEmpty()) "Tags for the new one: none" else "Tags for the new one: " + tags.joinToString(", "),
                        style = T.body2, modifier = Modifier.weight(1f))
                    TextButton(onClick = { picking = true }) { Text("Change", style = T.button.copy(color = C.text)) }
                }
            }
        },
        confirmButton = {
            Row {
                TextButton(onClick = { onDismiss(); vm.savePreset(name.trim(), true, tags) }, enabled = name.isNotBlank()) {
                    Text("Save as new", style = T.button.copy(color = C.text))
                }
                if (current.isNotBlank()) TextButton(onClick = { onDismiss(); vm.savePreset(name.trim().ifBlank { current }, false) }) {
                    Text("Save", style = T.button.copy(color = C.accent))
                }
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel", style = T.button.copy(color = C.text2)) } },
    )
    if (picking) TagsDialog(vm, "Tags for the new preset", tags, { picking = false }, confirm = "Done") { tags = it }
}

/** Latency in quiet grey; turns into a warning only when something is wrong. Opens the status sheet. */
@Composable
fun HealthChip(vm: PedalViewModel) {
    val s = vm.status
    val (text, color) = when {
        vm.demo -> "Demo" to C.text3
        vm.pedalQuiet -> "Not answering" to C.bad
        !s.interfaceOk -> "No interface" to C.bad
        s.xruns15 > 0 -> "${s.xruns15} dropout${if (s.xruns15 == 1) "" else "s"}" to C.warn
        else -> "%.1f ms".format(s.latency) to C.text3
    }
    Text(text, style = T.value.copy(color = color), modifier = Modifier.clip(R4).clickable { vm.systemOpen = true }.padding(horizontal = 8.dp, vertical = 12.dp))
}

@Composable
fun Notice(text: String, color: Color, action: String? = null, onAction: () -> Unit = {}) {
    Row(Modifier.fillMaxWidth().padding(top = 8.dp, end = 12.dp).background(color.copy(alpha = 0.14f), R4).padding(start = 12.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Text(text, style = T.body.copy(color = color), modifier = Modifier.weight(1f).padding(vertical = 10.dp))
        if (action != null) TextButton(onClick = onAction) { Text(action, style = T.button.copy(color = C.text)) }
    }
}

@Composable
fun SmallButton(text: String, primary: Boolean = false, onClick: () -> Unit) {
    Box(Modifier.press(onClick = onClick).height(44.dp).clip(R4).background(if (primary) C.accent else C.raised).padding(horizontal = 14.dp),
        contentAlignment = Alignment.Center) {
        Text(text, style = T.button.copy(fontSize = 15.sp, color = if (primary) C.onAccent else C.text))
    }
}

@Composable
fun MenuItem(text: String, color: Color = C.text, icon: ImageVector? = null, onClick: () -> Unit) {
    DropdownMenuItem(text = { Text(text, style = T.body.copy(color = color)) }, onClick = onClick,
        leadingIcon = icon?.let { { Icon(it, null, tint = if (color == C.text) C.text2 else color, modifier = Modifier.size(20.dp)) } })
}

/** BPM button: opens the tempo sheet (tap tempo, exact BPM, metronome). Orange while the click is running. */
@Composable
fun TempoButton(vm: PedalViewModel) {
    Box(Modifier.press { vm.tempoOpen = true }.height(44.dp).clip(R4).background(C.raised).padding(horizontal = 14.dp),
        contentAlignment = Alignment.Center) {
        Text("%.0f BPM".format(vm.bpm), style = T.value.copy(color = if (vm.metronome.on) C.accent else C.text))
    }
}

/** Scenes A, B, C, D: letter and name. The active one is filled. Hold a scene for its options. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun ScenesRow(vm: PedalViewModel) {
    var naming by remember { mutableStateOf(false) }
    var menuFor by remember { mutableStateOf<Scene?>(null) }
    var renaming by remember { mutableStateOf<Scene?>(null) }
    var deleting by remember { mutableStateOf<Scene?>(null) }
    val haptics = LocalHapticFeedback.current
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(start = 16.dp, end = 16.dp, top = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        vm.scenes.forEachIndexed { i, s ->
            val on = vm.currentScene == s.name
            Box {
                Row(Modifier.height(44.dp).clip(R4).background(if (on) C.accent else C.raised)
                    .combinedClickable(onClick = { haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove); vm.loadScene(s) },
                        onLongClick = { menuFor = s })
                    .padding(horizontal = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(('A' + i).toString(), style = T.heading.copy(color = if (on) C.onAccent else C.accent))
                    Spacer(Modifier.width(8.dp))
                    Text(s.name, style = T.body.copy(color = if (on) C.onAccent else C.text), maxLines = 1)
                }
                DropdownMenu(menuFor == s, { menuFor = null }, containerColor = C.raised) {
                    if (on) MenuItem("Store current settings in ${('A' + i)}") { menuFor = null; vm.saveScene() }
                    MenuItem("Save as new scene") { menuFor = null; naming = true }
                    MenuItem("Rename") { menuFor = null; renaming = s }
                    MenuItem("Delete scene") { menuFor = null; deleting = s }
                }
            }
        }
        Box(Modifier.size(44.dp).clip(R4).border(1.dp, C.line, R4).clickable { naming = true }, contentAlignment = Alignment.Center) {
            Icon(Icons.Outlined.Add, "New scene", tint = C.text2)
        }
    }
    if (naming) NameDialog("New scene from current settings",
        generateSequence(vm.scenes.size + 1) { it + 1 }.map { "Scene $it" }.first { n -> vm.scenes.none { it.name.equals(n, true) } }, "Add", onDismiss = { naming = false }) { vm.saveSceneAs(it) }
    renaming?.let { sc -> NameDialog("Rename scene", sc.name, "Rename", onDismiss = { renaming = null }) { vm.renameScene(sc, it) } }
    deleting?.let { sc ->
        Confirm("Delete ${sc.name}?", "The scene goes from this preset. The other scenes and the preset stay as they are.", "Delete",
            onConfirm = { vm.deleteScene(sc) }, onDismiss = { deleting = null }, danger = true)
    }
}

/** The selected block's controls, laid out as a grid of cells. */
@Composable
fun Inspector(vm: PedalViewModel) {
    val d = vm.detail
    if (d == null) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { Text("Loading", style = T.body2) }
        return
    }
    var entering by remember { mutableStateOf<Control?>(null) }
    var picking by remember { mutableStateOf<FileParam?>(null) }
    var menu by remember { mutableStateOf(false) }
    // The knob being turned and its value: shown big in the header, where the finger doesn't cover it.
    var live by remember { mutableStateOf<Pair<String, String>?>(null) }
    val color = C.category(d.category)
    Column(Modifier.fillMaxSize()) {
        // Header, tinted with the block's colour so you always know what you are editing.
        Row(Modifier.fillMaxWidth().height(60.dp).background(color.copy(alpha = 0.16f)).padding(start = 16.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Icon(C.icon(d.category), null, tint = color.copy(alpha = if (d.bypassed) 0.4f else 1f), modifier = Modifier.size(24.dp))
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                val l = live
                Text(l?.first ?: C.categoryName(d.category), style = T.small.copy(color = color), maxLines = 1)
                Text(l?.second ?: d.name, style = if (l != null) T.heading.copy(fontSize = 22.sp) else T.heading,
                    maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Box {
                IconBtn(Icons.Outlined.MoreVert, "Block options", { menu = true })
                DropdownMenu(menu, { menu = false }, containerColor = C.raised) {
                    vm.blocks.firstOrNull { it.id == d.id }?.let { b -> BlockMenu(vm, b) { menu = false } }
                }
            }
            PowerButton(!d.bypassed, color) { vm.setBypass(d.id, !d.bypassed) }
            IconBtn(Icons.Outlined.Close, "Close", { vm.select(null) }, tint = C.text)
        }
        BoxWithConstraints(Modifier.fillMaxSize()) {
            val isMixer = d.category == "mixer"
            val cols = if (isMixer) 3 else (maxWidth / 190.dp).toInt().coerceIn(2, 6)
            val shown = routingControls(vm, d)
            val knobs = shown.filter { !it.toggle && it.options.isEmpty() }
            val toggles = shown.filter { it.toggle }
            val enums = shown.filter { !it.toggle && it.options.isNotEmpty() }
            val scroll = rememberScrollState()
            Row(Modifier.fillMaxSize()) {
            Column(Modifier.weight(1f).fillMaxHeight().verticalScroll(scroll).padding(top = 2.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp)) {
                d.files.forEach { f ->
                    Row(Modifier.fillMaxWidth().background(C.cell).clickable { picking = f; vm.loadFiles(f.types) }
                        .padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(f.name, style = T.label)
                            Text(f.value.substringAfterLast('/').removeSuffix(".nam").removeSuffix(".wav").ifBlank { "None" },
                                style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        }
                        Text("Change", style = T.button.copy(color = C.accent))
                    }
                }
                if (d.isPickup) {
                    PickupFound(d)
                    // what it is and what it becomes come first, the knobs after
                    enums.forEach { c ->
                        ChoiceCell(c.name, c.options.map { it.label }, c.options.indexOfFirst { it.value == c.value }, color,
                            { i -> vm.setParam(d.id, c.symbol, c.options[i].value) }, Modifier.fillMaxWidth())
                    }
                }
                val ordered = if (isMixer) shown.filter { it.options.isEmpty() } else knobs + toggles
                val cells: List<@Composable (Modifier) -> Unit> = ordered.map { c ->
                    if (c.toggle) @Composable { m: Modifier ->
                        ToggleCell(c.name, c.value > 0.5f, color, { vm.setParam(d.id, c.symbol, if (c.value > 0.5f) c.min else c.max) }, m)
                    } else @Composable { m: Modifier ->
                        ParamCell(c, color, !d.bypassed, onChange = { v -> vm.setParam(d.id, c.symbol, v) },
                            onReset = { vm.setParam(d.id, c.symbol, c.default) }, onEnter = { entering = c }, modifier = m,
                            onLive = { v -> live = v?.let { c.name to it } })
                    }
                }
                cells.chunked(cols).forEach { row ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                        row.forEach { cell -> cell(Modifier.weight(1f)) }
                        repeat(cols - row.size) { Box(Modifier.weight(1f)) }
                    }
                }
                if (!d.isPickup) enums.forEach { c ->
                    ChoiceCell(c.name, c.options.map { it.label }, c.options.indexOfFirst { it.value == c.value }, color,
                        { i -> vm.setParam(d.id, c.symbol, c.options[i].value) }, Modifier.fillMaxWidth())
                }
                Spacer(Modifier.height(24.dp))
            }
            // Knob cells take vertical drags, so long editors scroll with this bar (or a drag on the gaps).
            GrabScrollbar(scroll)
            }
        }
    }
    entering?.let { c ->
        ValuePanel(c, d.name, color, onChange = { v -> vm.setParam(d.id, c.symbol, v) }, onDismiss = { entering = null })
    }
    picking?.let { f -> FilePickerSheet(vm, f, onPick = { path -> vm.setFile(d.id, f.uri, path) }, onDismiss = { picking = null }) }
}

/** The Pickup block on Auto: the pickup it heard, or that it is still listening. */
@Composable
private fun PickupFound(d: com.koubry.pistomporange.BlockDetail) {
    if ((d.controls.firstOrNull { it.symbol == "source" }?.value ?: 0f) != 0f) return
    val type = d.readings["found_type"]?.toInt() ?: 0
    val hz = d.readings["found_hz"] ?: 0f
    val sure = (d.readings["sure"] ?: 0f) >= 0.3f && type in 1..5
    val names = listOf("", "a single coil", "a hot single coil", "a P90", "a humbucker", "a hot humbucker")
    Column(Modifier.fillMaxWidth().background(C.cell).padding(horizontal = 16.dp, vertical = 12.dp)) {
        Text(if (sure) "Your guitar sounds like " + names[type] else "Listening to your guitar", style = T.heading)
        Text(if (sure) "Its peak is at %.1f kHz. Heard while you play, and followed if you switch pickups.".format(hz / 1000f)
             else "Play a few notes and chords. Until then you hear your guitar as it is.",
            style = T.small.copy(color = C.text2))
    }
}

/**
 * Split and Mixer show only what applies: the Mixer only the lanes in use, the Split "Route A/B" only
 * for type A/B and "Crossover" only for type Crossover. Other blocks show everything.
 */
private fun routingControls(vm: PedalViewModel, d: com.koubry.pistomporange.BlockDetail): List<Control> = when (d.category) {
    "mixer" -> {
        val used = vm.blocks.firstOrNull { it.isSplit && it.mixer == d.id }?.lanes?.map { ('a' + it.lane).toString() }?.toSet() ?: setOf("a", "b")
        d.controls.filter { c -> c.symbol == "level" || c.symbol.substringBefore('_') in used }
    }
    "split" -> {
        val type = d.controls.firstOrNull { it.symbol == "type" }?.value?.toInt() ?: 0
        d.controls.filter { c -> c.symbol == "type" || (c.symbol == "route" && type == 1) || (c.symbol == "freq" && type == 2) }
    }
    else -> d.controls
}

/** Big on/off for the block: lit in its colour when on. */
@Composable
fun PowerButton(on: Boolean, color: Color, onClick: () -> Unit) {
    Box(Modifier.size(60.dp).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Box(Modifier.size(40.dp).clip(R4).background(if (on) color else C.high), contentAlignment = Alignment.Center) {
            Icon(Icons.Outlined.PowerSettingsNew, if (on) "Turn off" else "Turn on", tint = if (on) C.onAccent else C.text3, modifier = Modifier.size(22.dp))
        }
    }
}

/** Effect browser: categories down the side, models in the list, search on top. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun AddBlockSheet(vm: PedalViewModel, onDismiss: () -> Unit) {
    val t = vm.addTarget
    // Replace opens on the effect type of the block it replaces; any other type is one tap away.
    var cat by remember { mutableStateOf((t as? PedalViewModel.AddTarget.Replace)?.let { r -> vm.blocks.firstOrNull { it.id == r.ref }?.category }) }
    var q by remember { mutableStateOf("") }
    val title = when (t) {
        is PedalViewModel.AddTarget.NewLane -> "First effect on the new lane (${jackLabel(t.inputs, true)})"
        is PedalViewModel.AddTarget.Replace -> "Replace ${vm.blocks.firstOrNull { it.id == t.ref }?.name ?: "this effect"}"
        is PedalViewModel.AddTarget.Before -> "Add before ${vm.blocks.firstOrNull { it.id == t.ref }?.name ?: "this effect"}"
        is PedalViewModel.AddTarget.After -> {
            val ref = vm.blocks.firstOrNull { it.id == t.ref }
            when {
                ref == null -> "Add at the start"
                ref.isSplit && t.lane != null -> "Add on lane ${'A' + t.lane}"
                else -> "Add after ${ref.name}"
            }
        }
    }
    Sheet(onDismiss) {
        Column(Modifier.fillMaxWidth().height(560.dp)) {
            Text(title, style = T.heading, modifier = Modifier.padding(horizontal = 16.dp))
            SearchField(q, { q = it }, "Search effects", Modifier.padding(16.dp))
            Row(Modifier.fillMaxSize()) {
                // The picks first; every effect with "Show all effects" or a search.
                val hidden = vm.plugins.count { !it.best }
                val base = if (vm.allEffects || hidden == 0 || q.isNotBlank()) vm.plugins else vm.plugins.filter { it.best }
                val present = C.categories.filter { c -> base.any { it.category == c } }
                val shown = cat?.takeIf { it in present }
                LazyColumn(Modifier.width(132.dp).fillMaxHeight()) {
                    item { CatRow("All", null, shown == null) { cat = null } }
                    items(present) { c -> CatRow(C.categoryName(c), c, shown == c) { cat = c } }
                }
                Box(Modifier.width(1.dp).fillMaxHeight().background(C.line))
                val list = base.filter { (shown == null || it.category == shown) && (q.isBlank() || it.name.contains(q, true) || it.brand.contains(q, true)) }
                    .sortedBy { !it.best }
                LazyColumn(Modifier.weight(1f).fillMaxHeight()) {
                    if (vm.plugins.isEmpty()) item {
                        val err = vm.pluginsError
                        Column(Modifier.padding(16.dp)) {
                            Text(err ?: "Getting the pedal's effects. The first time after it starts can take up to a minute.", style = T.body2)
                            if (err != null) Btn("Try again", { vm.loadPlugins() }, Modifier.padding(top = 12.dp))
                        }
                    }
                    items(list, key = { it.uri }) { p ->
                        Column(Modifier.fillMaxWidth().clickable {
                            onDismiss()
                            vm.addTo(p.uri)
                        }.padding(horizontal = 16.dp, vertical = 12.dp)) {
                            Text(p.name, style = T.body, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            if (p.brand.isNotBlank()) Text(p.brand, style = T.small, maxLines = 1)
                        }
                    }
                    if (hidden > 0 && q.isBlank()) item {
                        Text(if (vm.allEffects) "Show the best only" else "Show all effects ($hidden more)",
                            style = T.label.copy(color = C.accent),
                            modifier = Modifier.fillMaxWidth().clickable { vm.allEffects = !vm.allEffects }.padding(horizontal = 16.dp, vertical = 16.dp))
                    }
                }
            }
        }
    }
}

@Composable
private fun CatRow(name: String, cat: String?, on: Boolean, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().height(52.dp).background(if (on) C.raised else C.cell).clickable(onClick = onClick).padding(start = 14.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (cat != null) Icon(C.icon(cat), null, tint = C.category(cat), modifier = Modifier.size(20.dp)) else Spacer(Modifier.size(20.dp))
        Spacer(Modifier.width(10.dp))
        Text(name, style = T.label.copy(color = if (on) C.text else C.text2), maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun FilePickerSheet(vm: PedalViewModel, f: FileParam, onPick: (String) -> Unit, onDismiss: () -> Unit) {
    var q by remember { mutableStateOf("") }
    Sheet(onDismiss) {
        Column(Modifier.fillMaxWidth().height(560.dp)) {
            Text(f.name, style = T.heading, modifier = Modifier.padding(horizontal = 16.dp))
            SearchField(q, { q = it }, "Search files", Modifier.padding(16.dp))
            val list = vm.files.filter { q.isBlank() || it.name.contains(q, true) || it.folder.contains(q, true) }
            LazyColumn(Modifier.fillMaxSize()) {
                if (vm.files.isEmpty()) item {
                    Text("No files on the pedal yet. Get NAM captures in Tones.", style = T.body2, modifier = Modifier.padding(16.dp))
                }
                items(list, key = { it.path }) { uf ->
                    val current = uf.path == f.value
                    Column(Modifier.fillMaxWidth().background(if (current) C.raised else C.cell).clickable { onPick(uf.path); onDismiss() }
                        .padding(horizontal = 16.dp, vertical = 12.dp)) {
                        Text(uf.name.removeSuffix(".nam").removeSuffix(".wav"), style = T.body.copy(color = if (current) C.accent else C.text),
                            maxLines = 2, overflow = TextOverflow.Ellipsis)
                        if (uf.folder.isNotBlank()) Text(uf.folder, style = T.small, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
            }
        }
    }
}

@Composable
fun SearchField(value: String, onChange: (String) -> Unit, hint: String, modifier: Modifier = Modifier) {
    OutlinedTextField(value, onChange, modifier.fillMaxWidth(), singleLine = true, textStyle = T.body,
        leadingIcon = { Icon(Icons.Outlined.Search, null, tint = C.text3) },
        placeholder = { Text(hint, style = T.body2) }, shape = R4,
        colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = C.line, focusedBorderColor = C.text2,
            unfocusedContainerColor = C.bg, focusedContainerColor = C.bg, cursorColor = C.accent))
}

@Composable
fun NameDialog(
    title: String, initial: String, confirm: String, keyboard: KeyboardType = KeyboardType.Text,
    maxLength: Int = 40, onDismiss: () -> Unit, onConfirm: (String) -> Unit,
) {
    // a name already longer than the limit (a long file name) can still be edited, never only shortened
    val limit = maxOf(maxLength, initial.length)
    // the name comes up selected with the keyboard open, so typing replaces it; Done on the keyboard confirms;
    // spaces at the ends go and names stay short enough for a tile (40)
    var text by remember { mutableStateOf(TextFieldValue(initial, TextRange(0, initial.length))) }
    val focus = remember { FocusRequester() }
    val ok = text.text.isNotBlank()
    val done = { if (ok) { onDismiss(); onConfirm(text.text.trim().replace(Regex("\\s+"), " ")) } }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
    AlertDialog(
        onDismissRequest = onDismiss, containerColor = C.raised, shape = R6,
        title = { Text(title, style = T.heading) },
        text = {
            OutlinedTextField(text, { if (it.text.length <= limit) text = it }, singleLine = true, textStyle = T.body, shape = R4,
                modifier = Modifier.focusRequester(focus),
                keyboardOptions = KeyboardOptions(keyboardType = keyboard, imeAction = ImeAction.Done,
                    capitalization = if (keyboard == KeyboardType.Text) KeyboardCapitalization.Words else KeyboardCapitalization.None),
                keyboardActions = KeyboardActions(onDone = { done() }),
                colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = C.line, focusedBorderColor = C.text2, cursorColor = C.accent))
        },
        confirmButton = { TextButton(onClick = { done() }, enabled = ok) { Text(confirm, style = T.button.copy(color = C.accent)) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel", style = T.button.copy(color = C.text2)) } },
    )
}


/**
 * One knob on the whole screen (hold a knob, or tap its value): the value big, a slider as wide as the screen,
 * steps for fine changes, typing an exact value, and Reset to the plugin's default.
 */
@Composable
fun ValuePanel(c: Control, block: String, color: Color, onChange: (Float) -> Unit, onDismiss: () -> Unit) {
    var v by remember { mutableFloatStateOf(c.value) }
    var typing by remember { mutableStateOf(false) }
    fun set(x: Float) { v = (if (c.integer) Math.round(x).toFloat() else x).coerceIn(c.min, c.max); onChange(v) }
    fun step(dir: Int) = if (c.integer || c.max - c.min <= 0f) set(v + dir)
        else set(c.fromNorm((c.toNorm(v) + dir * 0.01f).coerceIn(0f, 1f)))
    androidx.compose.ui.window.Dialog(onDismissRequest = onDismiss,
        properties = androidx.compose.ui.window.DialogProperties(usePlatformDefaultWidth = false)) {
        Column(Modifier.fillMaxSize().background(C.bg).navigationBarsPadding()) {
            Row(Modifier.fillMaxWidth().height(60.dp).background(color.copy(alpha = 0.16f)).padding(start = 16.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(block, style = T.small.copy(color = color), maxLines = 1)
                    Text(c.name, style = T.heading, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                IconBtn(Icons.Outlined.Close, "Close", onDismiss, tint = C.text)
            }
            Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 24.dp),
                horizontalAlignment = Alignment.CenterHorizontally) {
                Spacer(Modifier.height(24.dp))
                Text(c.display(v), style = T.title.copy(fontSize = 56.sp, color = color), maxLines = 1,
                    modifier = Modifier.clickable { typing = true })
                Text("${c.display(c.min)} to ${c.display(c.max)}", style = T.body2)
                Spacer(Modifier.height(24.dp))
                androidx.compose.material3.Slider(c.toNorm(v), { n -> set(c.fromNorm(n)) }, Modifier.fillMaxWidth().height(64.dp),
                    colors = androidx.compose.material3.SliderDefaults.colors(thumbColor = color, activeTrackColor = color,
                        inactiveTrackColor = C.raised))
                Row(Modifier.fillMaxWidth().padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Btn("Less", { step(-1) }, Modifier.weight(1f))
                    Btn("More", { step(1) }, Modifier.weight(1f))
                }
                Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Btn("Type a value", { typing = true }, Modifier.weight(1f))
                    Btn("Reset to ${c.display(c.default)}", { set(c.default) }, Modifier.weight(1f), enabled = v != c.default)
                }
                Spacer(Modifier.height(24.dp))
            }
        }
    }
    if (typing) NameDialog("${c.name}: ${c.display(c.min)} to ${c.display(c.max)}", c.display(v).substringBefore(' '), "Set",
        keyboard = KeyboardType.Decimal, onDismiss = { typing = false }) { t ->
        t.replace(',', '.').trim().toFloatOrNull()?.let { set(it) }
    }
}
