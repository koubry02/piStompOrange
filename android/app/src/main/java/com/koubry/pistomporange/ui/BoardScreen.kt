package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.ArrowForward
import androidx.compose.material.icons.automirrored.outlined.Undo
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.FolderOpen
import androidx.compose.material.icons.outlined.Save
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.koubry.pistomporange.Block
import com.koubry.pistomporange.BlockDetail
import com.koubry.pistomporange.Control
import com.koubry.pistomporange.FileParam
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.Screen

@Composable
fun BoardScreen(vm: PedalViewModel) {
    var adding by remember { mutableStateOf(false) }
    var saveAs by remember { mutableStateOf(false) }
    val wide = LocalWide.current
    val bigTiles = wide && !LocalShort.current
    val top: @Composable () -> Unit = {
        Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp, top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f).clickable { vm.screen = Screen.Presets }) {
                Text(if (vm.boardEdited) "Preset · edited" else "Preset", style = T.micro.copy(color = if (vm.boardEdited) C.warn else C.text3))
                Text(vm.status.board.ifBlank { "No preset" }, style = T.title, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            if (!bigTiles) {
                TempoButton(vm)
                IconAction(Icons.Outlined.Tune, "Tuner", { vm.openTuner(true) })
            }
            IconAction(Icons.Outlined.Save, "Save preset", { vm.savePreset(vm.status.board, false) }, tint = if (vm.boardEdited) C.accent else C.text2)
            TextButton(onClick = { saveAs = true }) { Text("Save as", style = T.label.copy(color = C.accent)) }
        }
        StatusStrip(vm)
        ScenesRow(vm)
        ChainView(vm, onAdd = { vm.loadPlugins(); adding = true })
    }
    val editor: @Composable () -> Unit = {
        val d = vm.detail
        if (d != null) BlockEditor(vm, d)
        else Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally) {
            Text(if (vm.selected != null) "Loading block…" else "Tap a block to edit it", style = T.heading)
            Spacer(Modifier.height(6.dp))
            Text("Long-press a block to switch it on or off. + adds a block after the one selected.",
                style = T.body2, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        }
    }
    if (wide) {
        Row(Modifier.fillMaxSize()) {
            Column(Modifier.weight(1f).fillMaxSize().verticalScroll(rememberScrollState())) {
                top()
                if (bigTiles) Row(Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.weight(1f)) { TempoButton(vm, big = true, modifier = Modifier.fillMaxWidth()) }
                    Box(Modifier.weight(1f).height(88.dp).clip(RoundedCornerShape(10.dp)).background(C.surface2)
                        .border(1.dp, C.line, RoundedCornerShape(10.dp)).clickable { vm.openTuner(true) }, contentAlignment = Alignment.Center) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Icon(Icons.Outlined.Tune, null, tint = C.text, modifier = Modifier.size(28.dp))
                            Text("Tuner", style = T.micro)
                        }
                    }
                }
                vm.btAudio?.let { b -> if (b.enabled) Box(Modifier.padding(horizontal = 16.dp)) { BtAudioMini(vm, b) } }
                Spacer(Modifier.height(16.dp))
            }
            Box(Modifier.width(1.dp).fillMaxSize().background(C.line))
            Box(Modifier.weight(1.1f).widthIn(max = 520.dp).fillMaxSize().background(C.surface1)) { editor() }
        }
    } else {
        Column(Modifier.fillMaxSize()) {
            top()
            Box(Modifier.fillMaxWidth().height(1.dp).background(C.line))
            Box(Modifier.weight(1f).fillMaxWidth()) { editor() }
        }
    }
    if (adding) AddBlockSheet(vm, onDismiss = { adding = false })
    if (saveAs) NameDialog("Save preset as", vm.status.board, "Save", onDismiss = { saveAs = false }) { vm.savePreset(it, true) }
}

/** Tap = tap tempo, hold = type a BPM. */
@Composable
fun TempoButton(vm: PedalViewModel, big: Boolean = false, modifier: Modifier = Modifier) {
    var typing by remember { mutableStateOf(false) }
    val shape = RoundedCornerShape(10.dp)
    Box(modifier.height(if (big) 88.dp else 40.dp).clip(shape).background(C.surface2).border(1.dp, C.line, shape)
        .pointerInput(Unit) { detectTapGestures(onTap = { vm.tapTempo() }, onLongPress = { typing = true }) }
        .padding(horizontal = 12.dp), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text("%.0f".format(vm.bpm), style = if (big) T.title else T.value)
            Text(if (big) "Tap tempo · BPM" else "BPM", style = T.micro)
        }
    }
    if (typing) NameDialog("Tempo (BPM)", "%.0f".format(vm.bpm), "Set", keyboard = KeyboardType.Number, onDismiss = { typing = false }) { t ->
        t.trim().toDoubleOrNull()?.let { vm.setTempo(it) }
    }
}

@Composable
fun StatusStrip(vm: PedalViewModel) {
    val s = vm.status
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        Stat("latency · ${s.buffer}", "%.1f ms".format(s.latency))
        val load = s.dsp ?: s.cpu
        Stat("DSP", "%.0f%%".format(load), if (load > 85) C.bad else if (load > 70) C.warn else C.text)
        Stat("dropouts 15 min", "${s.xruns15}", if (s.xruns15 > 0) C.bad else C.ok)
        Stat("temp", "%.0f°".format(s.temp), if (s.temp > 75) C.warn else C.text)
    }
    if (!s.interfaceOk) Banner("No audio interface. Plug it into the USB-A port.", C.bad)
    if (s.pending) Banner("Safer buffer ready (%.1f ms). It applies at next start.".format(s.pendingLatency ?: 0.0), C.warn,
        action = "Apply now") { vm.command("apply") }
}

@Composable
fun Banner(text: String, color: androidx.compose.ui.graphics.Color, action: String? = null, onAction: () -> Unit = {}) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp).clip(RoundedCornerShape(10.dp))
        .background(C.surface2).border(1.dp, color.copy(alpha = 0.5f), RoundedCornerShape(10.dp)).padding(start = 12.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(8.dp).clip(CircleShape).background(color))
        Text(text, style = T.body, modifier = Modifier.weight(1f).padding(horizontal = 10.dp, vertical = 10.dp))
        if (action != null) TextButton(onClick = onAction) { Text(action, style = T.label.copy(color = C.accent)) }
    }
}

@Composable
fun ScenesRow(vm: PedalViewModel) {
    var naming by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text("Scenes", style = T.micro)
        vm.scenes.forEachIndexed { idx, s ->
            val letter = ('A' + idx).toString()
            Pill("$letter · ${s.name}", vm.currentScene == s.name, { vm.loadScene(s) },
                onLongClick = { if (vm.currentScene == s.name) vm.saveScene() })
        }
        Pill("+ Scene", false, { naming = true })
    }
    if (naming) NameDialog("New scene from current settings", "Scene ${vm.scenes.size + 1}", "Add", onDismiss = { naming = false }) { vm.saveSceneAs(it) }
}

@Composable
fun ChainView(vm: PedalViewModel, onAdd: () -> Unit) {
    val cols = vm.blocks.groupBy { it.col }.toSortedMap()
    Row(
        Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Jack("In")
        cols.values.forEach { col ->
            Wire()
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                col.sortedBy { it.row }.forEach { b -> Tile(vm, b) }
            }
        }
        Wire()
        Box(Modifier.size(if (LocalWide.current) 92.dp else 76.dp).clip(RoundedCornerShape(10.dp)).border(1.dp, C.line, RoundedCornerShape(10.dp))
            .clickable(onClick = onAdd), contentAlignment = Alignment.Center) {
            Icon(Icons.Outlined.Add, "Add block", tint = C.text2, modifier = Modifier.size(28.dp))
        }
        Wire()
        Jack("Out")
    }
    if (vm.boardLoading) Text("Loading preset…", style = T.micro, modifier = Modifier.padding(start = 16.dp))
}

@Composable
private fun Tile(vm: PedalViewModel, b: Block) {
    BlockTile(b.name, b.category, b.bypassed, vm.selected == b.id, size = if (LocalWide.current) 92.dp else 76.dp,
        onClick = { vm.select(if (vm.selected == b.id) null else b.id) },
        onLongClick = { vm.setBypass(b.id, !b.bypassed) }, onPower = { vm.setBypass(b.id, !b.bypassed) })
}

@Composable
private fun Wire() = Box(Modifier.width(14.dp).height(2.dp).background(C.line))

/** A 1/4" jack socket seen from the front. */
@Composable
private fun Jack(label: String) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(22.dp).clip(CircleShape).background(C.surface3).border(2.dp, C.line, CircleShape),
            contentAlignment = Alignment.Center) {
            Box(Modifier.size(8.dp).clip(CircleShape).background(C.bg))
        }
        Spacer(Modifier.height(2.dp))
        Text(label, style = T.micro)
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun BlockEditor(vm: PedalViewModel, d: BlockDetail) {
    var entering by remember { mutableStateOf<Control?>(null) }
    var picking by remember { mutableStateOf<FileParam?>(null) }
    var confirmRemove by remember { mutableStateOf(false) }
    val color = C.category(d.category)
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(10.dp).clip(CircleShape).background(color))
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(d.name, style = T.heading, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(listOf(C.categoryName(d.category), d.plugin, d.brand).filter { it.isNotBlank() }.distinct().joinToString(" · "),
                    style = T.micro, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Switch(!d.bypassed, { on -> vm.setBypass(d.id, !on) },
                colors = SwitchDefaults.colors(checkedTrackColor = C.accent, checkedThumbColor = C.onAccent,
                    uncheckedTrackColor = C.surface3, uncheckedThumbColor = C.text3, uncheckedBorderColor = C.line))
        }
        Text("Drag knobs up or down · slide sideways for fine · double-tap resets · hold to type", style = T.micro,
            modifier = Modifier.padding(top = 4.dp))
        Row(Modifier.padding(top = 4.dp)) {
            IconAction(Icons.AutoMirrored.Outlined.Undo, "Undo", { vm.undoLast() }, tint = if (vm.undo.isEmpty()) C.text3 else C.text)
            IconAction(Icons.AutoMirrored.Outlined.ArrowBack, "Move left", { vm.moveBlock(d.id, -1) })
            IconAction(Icons.AutoMirrored.Outlined.ArrowForward, "Move right", { vm.moveBlock(d.id, 1) })
            Spacer(Modifier.weight(1f))
            IconAction(Icons.Outlined.DeleteOutline, "Remove block", { confirmRemove = true }, tint = C.bad)
        }
        d.files.forEach { f ->
            Row(Modifier.fillMaxWidth().padding(vertical = 6.dp).clip(RoundedCornerShape(10.dp)).background(C.surface2)
                .border(1.dp, C.line, RoundedCornerShape(10.dp)).clickable { picking = f; vm.loadFiles(f.types) }
                .padding(horizontal = 12.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Outlined.FolderOpen, null, tint = color, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text(f.name, style = T.micro)
                    Text(f.value.substringAfterLast('/').ifBlank { "Choose a file" }, style = T.body, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
        }
        val knobs = d.controls.filter { !it.toggle && it.options.isEmpty() }
        val toggles = d.controls.filter { it.toggle }
        val enums = d.controls.filter { !it.toggle && it.options.isNotEmpty() }
        if (knobs.isNotEmpty()) androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxWidth().padding(top = 8.dp)) {
            val wide = LocalWide.current
            val cell = if (wide) 104.dp else 92.dp
            val cols = (maxWidth / cell).toInt().coerceIn(2, 4)
            Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                knobs.chunked(cols).forEach { row ->
                    Row(Modifier.fillMaxWidth()) {
                        row.forEach { c ->
                            Box(Modifier.weight(1f), contentAlignment = Alignment.TopCenter) {
                                Knob(c.name, c.toNorm(c.value), c.toNorm(c.default), c.display(), color,
                                    onChange = { n -> vm.setParam(d.id, c.symbol, c.fromNorm(n)) },
                                    onReset = { vm.setParam(d.id, c.symbol, c.default) },
                                    onEnter = { entering = c }, size = if (wide) 76.dp else 64.dp)
                            }
                        }
                        repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
                    }
                }
            }
        }
        enums.forEach { c ->
            SectionLabel(c.name)
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                c.options.forEach { o -> Pill(o.label, o.value == c.value, { vm.setParam(d.id, c.symbol, o.value) }) }
            }
        }
        toggles.forEach { c ->
            Row(Modifier.fillMaxWidth().height(48.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(c.name, style = T.body, modifier = Modifier.weight(1f))
                Switch(c.value > 0.5f, { vm.setParam(d.id, c.symbol, if (it) c.max else c.min) },
                    colors = SwitchDefaults.colors(checkedTrackColor = color, uncheckedTrackColor = C.surface3,
                        uncheckedThumbColor = C.text3, uncheckedBorderColor = C.line))
            }
        }
        Spacer(Modifier.height(24.dp))
    }
    entering?.let { c ->
        NameDialog("${c.name} (${c.display(c.min)} to ${c.display(c.max)})", c.display().substringBefore(' '), "Set",
            keyboard = KeyboardType.Decimal, onDismiss = { entering = null }) { t ->
            t.replace(',', '.').trim().toFloatOrNull()?.let { vm.setParam(d.id, c.symbol, it.coerceIn(c.min, c.max)) }
        }
    }
    picking?.let { f -> FilePickerSheet(vm, f, onPick = { path -> vm.setFile(d.id, f.uri, path) }, onDismiss = { picking = null }) }
    if (confirmRemove) AlertDialog(
        onDismissRequest = { confirmRemove = false }, containerColor = C.surface1,
        title = { Text("Remove ${d.name}?", style = T.heading) },
        text = { Text("The chain reconnects around it. Save the preset to keep the change.", style = T.body2) },
        confirmButton = { TextButton(onClick = { confirmRemove = false; vm.removeBlock(d.id) }) { Text("Remove", color = C.bad) } },
        dismissButton = { TextButton(onClick = { confirmRemove = false }) { Text("Cancel", color = C.text2) } },
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun AddBlockSheet(vm: PedalViewModel, onDismiss: () -> Unit) {
    var cat by remember { mutableStateOf<String?>(null) }
    var q by remember { mutableStateOf("") }
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = C.surface1) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            Text(if (vm.selected != null) "Add after selected block" else "Add at the start of the chain", style = T.heading)
            OutlinedTextField(q, { q = it }, Modifier.fillMaxWidth().padding(top = 10.dp), singleLine = true,
                placeholder = { Text("Search effects", style = T.body2) })
            Row(Modifier.horizontalScroll(rememberScrollState()).padding(vertical = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Pill("All", cat == null, { cat = null })
                C.categories.forEach { c -> Pill(C.categoryName(c), cat == c, { cat = c }) }
            }
            val list = vm.plugins.filter { (cat == null || it.category == cat) && (q.isBlank() || it.name.contains(q, true) || it.brand.contains(q, true)) }
            if (vm.plugins.isEmpty()) Text("Loading effects…", style = T.body2, modifier = Modifier.padding(16.dp))
            LazyColumn(Modifier.fillMaxWidth().height(420.dp)) {
                items(list, key = { it.uri }) { p ->
                    Row(Modifier.fillMaxWidth().clickable { onDismiss(); vm.addBlock(p.uri, vm.selected) }
                        .padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(C.icon(p.category), null, tint = C.category(p.category), modifier = Modifier.size(22.dp))
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(p.name, style = T.body, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Text(listOf(C.categoryName(p.category), p.brand).filter { it.isNotBlank() }.joinToString(" · "), style = T.micro)
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun FilePickerSheet(vm: PedalViewModel, f: FileParam, onPick: (String) -> Unit, onDismiss: () -> Unit) {
    var q by remember { mutableStateOf("") }
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = C.surface1) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            Text(f.name, style = T.heading)
            OutlinedTextField(q, { q = it }, Modifier.fillMaxWidth().padding(vertical = 10.dp), singleLine = true,
                placeholder = { Text("Search files", style = T.body2) })
            val list = vm.files.filter { q.isBlank() || it.name.contains(q, true) || it.folder.contains(q, true) }
            if (vm.files.isEmpty()) Text("No files yet. Add NAM captures from Amps.", style = T.body2, modifier = Modifier.padding(16.dp))
            LazyColumn(Modifier.fillMaxWidth().height(440.dp)) {
                items(list, key = { it.path }) { uf ->
                    val current = uf.path == f.value
                    Column(Modifier.fillMaxWidth().clickable { onPick(uf.path); onDismiss() }.padding(vertical = 10.dp)) {
                        Text(uf.name.removeSuffix(".nam").removeSuffix(".wav"), style = T.body.copy(color = if (current) C.accent else C.text),
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                        if (uf.folder.isNotBlank()) Text(uf.folder, style = T.micro, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
            }
        }
    }
}

@Composable
fun NameDialog(
    title: String, initial: String, confirm: String, keyboard: KeyboardType = KeyboardType.Text,
    onDismiss: () -> Unit, onConfirm: (String) -> Unit,
) {
    var text by remember { mutableStateOf(initial) }
    AlertDialog(
        onDismissRequest = onDismiss, containerColor = C.surface1,
        title = { Text(title, style = T.heading) },
        text = { OutlinedTextField(text, { text = it }, singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = keyboard)) },
        confirmButton = { TextButton(onClick = { onDismiss(); onConfirm(text) }, enabled = text.isNotBlank()) { Text(confirm, color = C.accent) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel", color = C.text2) } },
    )
}
