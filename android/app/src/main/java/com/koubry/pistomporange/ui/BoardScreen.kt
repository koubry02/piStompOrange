package com.koubry.pistomporange.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.detectTapGestures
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
import androidx.compose.material.icons.automirrored.outlined.Undo
import androidx.compose.material.icons.outlined.Add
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
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalHapticFeedback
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
    var adding by remember { mutableStateOf(false) }
    val short = LocalShort.current
    val top: @Composable () -> Unit = {
        PresetHeader(vm)
        ScenesRow(vm)
        ChainView(vm, onAdd = { vm.loadPlugins(); adding = true })
    }
    if (short) {
        Row(Modifier.fillMaxSize()) {
            Column(Modifier.weight(1f).fillMaxHeight().verticalScroll(rememberScrollState())) { top() }
            Box(Modifier.width(1.dp).fillMaxHeight().background(C.line))
            Box(Modifier.weight(1f).fillMaxHeight()) { Inspector(vm) }
        }
    } else {
        Column(Modifier.fillMaxSize()) {
            top()
            Hairline()
            Box(Modifier.weight(1f).fillMaxWidth()) { Inspector(vm) }
        }
    }
    if (adding) AddBlockSheet(vm, onDismiss = { adding = false })
}

/** "04  Friedman Crunch": number in the accent, name in italic while it has unsaved edits. */
@Composable
fun PresetHeader(vm: PedalViewModel) {
    var menu by remember { mutableStateOf(false) }
    var saveAs by remember { mutableStateOf(false) }
    val short = LocalShort.current
    Column(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp, top = if (short) 4.dp else 10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Row(Modifier.weight(1f).clickable { vm.go(Screen.Presets) }, verticalAlignment = Alignment.Bottom) {
                if (vm.currentIndex >= 0) {
                    Text("%02d".format(vm.currentIndex + 1), style = T.hero.copy(color = C.accent, fontSize = if (short) 26.sp else 34.sp))
                    Spacer(Modifier.width(10.dp))
                }
                Text(vm.status.board.ifBlank { "No preset" },
                    style = T.hero.copy(fontSize = if (short) 26.sp else 34.sp, fontStyle = if (vm.boardEdited) FontStyle.Italic else FontStyle.Normal),
                    maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Box {
                IconBtn(Icons.Outlined.MoreVert, "Preset options", { menu = true })
                DropdownMenu(menu, { menu = false }, containerColor = C.raised) {
                    MenuItem("Save as new preset") { menu = false; saveAs = true }
                    MenuItem("Pedal status") { menu = false; vm.systemOpen = true }
                    MenuItem("Classic editor") { menu = false; vm.go(Screen.Classic) }
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(top = 6.dp, end = 12.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TempoButton(vm)
            SmallButton("Tuner") { vm.openTuner(true) }
            IconBtn(Icons.AutoMirrored.Outlined.Undo, "Undo", { vm.undoLast() }, enabled = vm.undo.isNotEmpty(), tint = C.text)
            Spacer(Modifier.weight(1f))
            HealthChip(vm)
            SmallButton("Save", primary = vm.boardEdited) { vm.savePreset(vm.status.board, false) }
        }
        if (vm.status.pending) Notice("A safer buffer (%.1f ms) is ready.".format(vm.status.pendingLatency ?: 0.0), C.warn, "Use now") { vm.command("apply") }
        if (vm.linkStateWifi() && !vm.status.interfaceOk && !vm.demo) Notice("No audio interface. Plug it into the USB-A port.", C.bad)
    }
    if (saveAs) NameDialog("Save as new preset", vm.status.board, "Save", onDismiss = { saveAs = false }) { vm.savePreset(it, true) }
}

/** Latency in quiet grey; turns into a warning only when something is wrong. Opens the status sheet. */
@Composable
fun HealthChip(vm: PedalViewModel) {
    val s = vm.status
    val (text, color) = when {
        vm.demo -> "Demo" to C.text3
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
    Box(Modifier.height(40.dp).clip(R4).background(if (primary) C.accent else C.raised).clickable(onClick = onClick).padding(horizontal = 14.dp),
        contentAlignment = Alignment.Center) {
        Text(text, style = T.button.copy(fontSize = 15.sp, color = if (primary) C.onAccent else C.text))
    }
}

@Composable
fun MenuItem(text: String, color: Color = C.text, onClick: () -> Unit) {
    DropdownMenuItem(text = { Text(text, style = T.body.copy(color = color)) }, onClick = onClick)
}

/** Tap = tap tempo, hold = type a BPM. */
@Composable
fun TempoButton(vm: PedalViewModel, big: Boolean = false, modifier: Modifier = Modifier) {
    var typing by remember { mutableStateOf(false) }
    val haptics = LocalHapticFeedback.current
    Box(modifier.height(if (big) 88.dp else 40.dp).clip(R4).background(C.raised)
        .pointerInput(Unit) {
            detectTapGestures(onTap = { haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove); vm.tapTempo() }, onLongPress = { typing = true })
        }.padding(horizontal = 14.dp), contentAlignment = Alignment.Center) {
        if (big) Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text("%.0f".format(vm.bpm), style = T.title)
            Text("Tap tempo", style = T.small)
        } else Text("%.0f BPM".format(vm.bpm), style = T.value)
    }
    if (typing) NameDialog("Tempo in BPM", "%.0f".format(vm.bpm), "Set", keyboard = KeyboardType.Number, onDismiss = { typing = false }) { t ->
        t.trim().toDoubleOrNull()?.let { vm.setTempo(it) }
    }
}

/** Scenes A, B, C, D: letter and name. The active one is filled. Hold a scene for its options. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun ScenesRow(vm: PedalViewModel) {
    var naming by remember { mutableStateOf(false) }
    var menuFor by remember { mutableStateOf<Scene?>(null) }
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
                }
            }
        }
        Box(Modifier.size(44.dp).clip(R4).border(1.dp, C.line, R4).clickable { naming = true }, contentAlignment = Alignment.Center) {
            Icon(Icons.Outlined.Add, "New scene", tint = C.text2)
        }
    }
    if (naming) NameDialog("New scene from current settings", "Scene ${vm.scenes.size + 1}", "Add", onDismiss = { naming = false }) { vm.saveSceneAs(it) }
}

@Composable
fun ChainView(vm: PedalViewModel, onAdd: () -> Unit) {
    val wide = LocalWide.current && !LocalShort.current
    val size = if (wide) 72.dp else 56.dp
    val cols = vm.blocks.groupBy { it.col }.toSortedMap()
    var menuFor by remember { mutableStateOf<Block?>(null) }
    val haptics = LocalHapticFeedback.current
    Box(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(vertical = 16.dp)) {
        // The cable runs behind the blocks, through their centres.
        Box(Modifier.padding(top = size / 2).fillMaxWidth().height(1.dp).background(C.text3))
        Row(Modifier.padding(horizontal = 12.dp), verticalAlignment = Alignment.Top) {
            Endpoint("In", size)
            cols.values.forEach { col ->
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    col.sortedBy { it.row }.forEach { b ->
                        Box {
                            BlockTile(b.name, b.category, b.bypassed, vm.selected == b.id, size,
                                onClick = { vm.select(b.id) },
                                onLongClick = { haptics.performHapticFeedback(HapticFeedbackType.LongPress); menuFor = b })
                            DropdownMenu(menuFor == b, { menuFor = null }, containerColor = C.raised) {
                                BlockMenu(vm, b) { menuFor = null }
                            }
                        }
                    }
                }
            }
            Column(Modifier.width(size + 16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Box(Modifier.size(size).clip(R6).background(C.bg).border(1.dp, C.line, R6).clickable(onClick = onAdd),
                    contentAlignment = Alignment.Center) { Icon(Icons.Outlined.Add, "Add a block", tint = C.text2) }
                Spacer(Modifier.height(6.dp))
                Text("Add", style = T.small)
            }
            Endpoint("Out", size)
        }
    }
    if (vm.boardLoading) Text("Loading preset", style = T.small, modifier = Modifier.padding(start = 16.dp))
}

@Composable
private fun Endpoint(label: String, size: androidx.compose.ui.unit.Dp) {
    Box(Modifier.width(44.dp).height(size), contentAlignment = Alignment.Center) {
        Text(label, style = T.small.copy(color = C.text2), modifier = Modifier.background(C.bg).padding(horizontal = 4.dp))
    }
}

@Composable
private fun BlockMenu(vm: PedalViewModel, b: Block, close: () -> Unit) {
    MenuItem(if (b.bypassed) "Turn on" else "Turn off") { close(); vm.setBypass(b.id, !b.bypassed) }
    MenuItem("Move left") { close(); vm.moveBlock(b.id, -1) }
    MenuItem("Move right") { close(); vm.moveBlock(b.id, 1) }
    MenuItem("Remove", C.bad) { close(); vm.confirmRemove = b }
}

/** The selected block's controls, laid out as a grid of cells. */
@Composable
fun Inspector(vm: PedalViewModel) {
    val d = vm.detail
    if (d == null) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Text(if (vm.selected != null) "Loading" else "Select a block to edit it", style = T.body2)
        }
        return
    }
    var entering by remember { mutableStateOf<Control?>(null) }
    var picking by remember { mutableStateOf<FileParam?>(null) }
    var menu by remember { mutableStateOf(false) }
    val color = C.category(d.category)
    Column(Modifier.fillMaxSize()) {
        // Header, tinted with the block's colour so you always know what you are editing.
        Row(Modifier.fillMaxWidth().height(60.dp).background(color.copy(alpha = 0.16f)).padding(start = 16.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Icon(C.icon(d.category), null, tint = color.copy(alpha = if (d.bypassed) 0.4f else 1f), modifier = Modifier.size(24.dp))
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(C.categoryName(d.category), style = T.small.copy(color = color))
                Text(d.name, style = T.heading, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Box {
                IconBtn(Icons.Outlined.MoreVert, "Block options", { menu = true })
                DropdownMenu(menu, { menu = false }, containerColor = C.raised) {
                    vm.blocks.firstOrNull { it.id == d.id }?.let { b -> BlockMenu(vm, b) { menu = false } }
                }
            }
            PowerButton(!d.bypassed, color) { vm.setBypass(d.id, !d.bypassed) }
        }
        BoxWithConstraints(Modifier.fillMaxSize()) {
            val cols = (maxWidth / 190.dp).toInt().coerceIn(2, 6)
            val knobs = d.controls.filter { !it.toggle && it.options.isEmpty() }
            val toggles = d.controls.filter { it.toggle }
            val enums = d.controls.filter { !it.toggle && it.options.isNotEmpty() }
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(top = 2.dp),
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
                val cells: List<@Composable (Modifier) -> Unit> =
                    knobs.map { c -> @Composable { m: Modifier ->
                        ParamCell(c, color, !d.bypassed, onChange = { v -> vm.setParam(d.id, c.symbol, v) },
                            onReset = { vm.setParam(d.id, c.symbol, c.default) }, onEnter = { entering = c }, modifier = m)
                    } } + toggles.map { c -> @Composable { m: Modifier ->
                        ToggleCell(c.name, c.value > 0.5f, color, { vm.setParam(d.id, c.symbol, if (c.value > 0.5f) c.min else c.max) }, m)
                    } }
                cells.chunked(cols).forEach { row ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                        row.forEach { cell -> cell(Modifier.weight(1f)) }
                        repeat(cols - row.size) { Box(Modifier.weight(1f)) }
                    }
                }
                enums.forEach { c ->
                    ChoiceCell(c.name, c.options.map { it.label }, c.options.indexOfFirst { it.value == c.value }, color,
                        { i -> vm.setParam(d.id, c.symbol, c.options[i].value) }, Modifier.fillMaxWidth())
                }
                Spacer(Modifier.height(24.dp))
            }
        }
    }
    entering?.let { c ->
        NameDialog("${c.name}: ${c.display(c.min)} to ${c.display(c.max)}", c.display().substringBefore(' '), "Set",
            keyboard = KeyboardType.Decimal, onDismiss = { entering = null }) { t ->
            t.replace(',', '.').trim().toFloatOrNull()?.let { vm.setParam(d.id, c.symbol, it.coerceIn(c.min, c.max)) }
        }
    }
    picking?.let { f -> FilePickerSheet(vm, f, onPick = { path -> vm.setFile(d.id, f.uri, path) }, onDismiss = { picking = null }) }
    vm.confirmRemove?.let { b ->
        Confirm("Remove ${b.name}?", "The cable reconnects around it. The saved preset keeps it until you press Save.",
            "Remove", { vm.removeBlock(b.id) }, { vm.confirmRemove = null }, danger = true)
    }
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
    var cat by remember { mutableStateOf<String?>(null) }
    var q by remember { mutableStateOf("") }
    val after = vm.blocks.firstOrNull { it.id == vm.selected }?.name
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = C.cell, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().height(560.dp)) {
            Text(if (after != null) "Add after $after" else "Add at the start", style = T.heading, modifier = Modifier.padding(horizontal = 16.dp))
            SearchField(q, { q = it }, "Search effects", Modifier.padding(16.dp))
            Row(Modifier.fillMaxSize()) {
                val present = C.categories.filter { c -> vm.plugins.any { it.category == c } }
                LazyColumn(Modifier.width(132.dp).fillMaxHeight()) {
                    item { CatRow("All", null, cat == null) { cat = null } }
                    items(present) { c -> CatRow(C.categoryName(c), c, cat == c) { cat = c } }
                }
                Box(Modifier.width(1.dp).fillMaxHeight().background(C.line))
                val list = vm.plugins.filter { (cat == null || it.category == cat) && (q.isBlank() || it.name.contains(q, true) || it.brand.contains(q, true)) }
                LazyColumn(Modifier.weight(1f).fillMaxHeight()) {
                    if (vm.plugins.isEmpty()) item { Text("Loading effects", style = T.body2, modifier = Modifier.padding(16.dp)) }
                    items(list, key = { it.uri }) { p ->
                        Column(Modifier.fillMaxWidth().clickable { onDismiss(); vm.addBlock(p.uri, vm.selected) }.padding(horizontal = 16.dp, vertical = 12.dp)) {
                            Text(p.name, style = T.body, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            if (p.brand.isNotBlank()) Text(p.brand, style = T.small, maxLines = 1)
                        }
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
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = C.cell, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().height(560.dp)) {
            Text(f.name, style = T.heading, modifier = Modifier.padding(horizontal = 16.dp))
            SearchField(q, { q = it }, "Search files", Modifier.padding(16.dp))
            val list = vm.files.filter { q.isBlank() || it.name.contains(q, true) || it.folder.contains(q, true) }
            LazyColumn(Modifier.fillMaxSize()) {
                if (vm.files.isEmpty()) item {
                    Text("No files on the pedal yet. Get NAM captures in Amps.", style = T.body2, modifier = Modifier.padding(16.dp))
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
    onDismiss: () -> Unit, onConfirm: (String) -> Unit,
) {
    var text by remember { mutableStateOf(initial) }
    AlertDialog(
        onDismissRequest = onDismiss, containerColor = C.raised, shape = R6,
        title = { Text(title, style = T.heading) },
        text = {
            OutlinedTextField(text, { text = it }, singleLine = true, textStyle = T.body, shape = R4,
                keyboardOptions = KeyboardOptions(keyboardType = keyboard),
                colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = C.line, focusedBorderColor = C.text2, cursorColor = C.accent))
        },
        confirmButton = { TextButton(onClick = { onDismiss(); onConfirm(text) }, enabled = text.isNotBlank()) { Text(confirm, style = T.button.copy(color = C.accent)) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel", style = T.button.copy(color = C.text2)) } },
    )
}
