package com.koubry.pistomporange.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items as gridItems
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.KeyboardArrowDown
import androidx.compose.material.icons.outlined.KeyboardArrowUp
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.koubry.pistomporange.Link
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.Preset
import com.koubry.pistomporange.Setlist

/** Tags a guitarist reaches for first; any other can be typed. */
private val COMMON_TAGS = listOf("Clean", "Crunch", "Lead", "Metal", "Blues", "Ambient", "Acoustic", "Bass", "Fun", "Live")

enum class PresetSort(val label: String) { Bank("Bank order"), Own("Your order"), Name("A to Z"), Saved("Last saved"), Played("Most played") }

/** A choice button that is on or off; long-press does a second thing where there is one (edit a setlist). */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun Choice(text: String, on: Boolean, onLong: (() -> Unit)? = null, onClick: () -> Unit) {
    Text(text, style = T.button.copy(color = if (on) C.onAccent else C.text), maxLines = 1,
        modifier = Modifier.press(onLong = onLong, onClick = onClick).clip(R4).background(if (on) C.accent else C.raised)
            .padding(horizontal = 14.dp, vertical = 10.dp))
}

@Composable
fun PresetsScreen(vm: PedalViewModel) {
    val ctx = LocalContext.current
    var q by remember { mutableStateOf("") }
    var saveAs by remember { mutableStateOf(false) }
    var more by remember { mutableStateOf(false) }
    var sort by remember { mutableStateOf(PresetSort.Bank) }
    var tag by remember { mutableStateOf<String?>(null) }
    var menuFor by remember { mutableStateOf<Preset?>(null) }
    var editing by remember { mutableStateOf<Setlist?>(null) }
    var arranging by remember { mutableStateOf(false) }
    val wifi = vm.linkState == Link.Wifi
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> uri?.let { vm.importPresets(ctx, it) } }
    val inList = vm.setlists.firstOrNull { it.name == vm.activeSetlist }

    Column(Modifier.fillMaxSize()) {
        Header({ LibraryTitle(vm, presets = true, modifier = it) }) {
            if (wifi) Box {
                IconBtn(Icons.Outlined.MoreVert, "More", { more = true })
                DropdownMenu(more, { more = false }, containerColor = C.raised) {
                    MenuItem("New setlist") { more = false; editing = Setlist("", emptyList()) }
                    MenuItem("Arrange presets") { more = false; arranging = true }
                    MenuItem("Add presets from a file") { more = false; pick.launch(arrayOf("application/zip", "application/octet-stream")) }
                    MenuItem("Export all presets") { more = false; vm.exportPresets(ctx, null) }
                }
            }
            SmallButton("Save", primary = vm.boardEdited) { saveAs = true }
        }
        // Setlists: the one picked is what the step buttons and Gig mode go through. Hold one to change it.
        if (vm.setlists.isNotEmpty()) {
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Choice("All presets", inList == null) { vm.useSetlist("") }
                vm.setlists.forEach { s -> Choice(s.name, s.name == vm.activeSetlist, onLong = { editing = s }) { vm.useSetlist(s.name) } }
            }
        }
        Row(Modifier.padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            SearchField(q, { q = it }, "Search presets", Modifier.weight(1f))
            if (inList == null) {
                Spacer(Modifier.width(8.dp))
                SmallButton(sort.label) { sort = PresetSort.entries[(sort.ordinal + 1) % PresetSort.entries.size] }
            } else {
                Spacer(Modifier.width(8.dp))
                SmallButton("Change") { editing = inList }
            }
        }
        val allTags = vm.tagsInUse()
        if (allTags.isNotEmpty()) {
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(top = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Choice("Any style", tag == null) { tag = null }
                allTags.forEach { t -> Choice(t, tag.equals(t, true)) { tag = if (tag.equals(t, true)) null else t } }
            }
        }
        Spacer(Modifier.height(8.dp))
        val own = vm.presets.filter { !it.empty }
        val base = if (inList != null) vm.presetsOf(inList.name) else when (sort) {
            PresetSort.Bank -> own
            PresetSort.Name -> own.sortedBy { it.title.lowercase() }
            PresetSort.Saved -> own.sortedByDescending { it.mtime }
            PresetSort.Played -> own.sortedWith(compareByDescending<Preset> { it.plays }.thenBy { it.i })
            PresetSort.Own -> vm.presetsInOwnOrder()
        }
        // Empty sits on top of the whole list: the place to start a preset from scratch.
        val empty = vm.presets.firstOrNull { it.empty }?.takeIf { inList == null && q.isBlank() && tag == null }
        val shown = base.withIndex().filter { (_, p) ->
            (q.isBlank() || p.title.contains(q, true)) && (tag == null || p.tags.any { it.equals(tag, true) })
        }
        if (shown.isEmpty() && empty == null) Text(
            when {
                inList != null && inList.bundles.isEmpty() -> "${inList.name} has no presets yet. Tap Change to pick them."
                vm.presets.isEmpty() -> "No presets on the pedal yet."
                else -> "No preset matches."
            }, style = T.body2, modifier = Modifier.padding(16.dp))
        // In a setlist the number is the song's place in it.
        fun number(pos: Int, p: Preset) = if (inList != null) pos + 1 else p.i + 1
        if (LocalWide.current && !LocalShort.current) {
            LazyVerticalGrid(GridCells.Adaptive(280.dp), Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp, 4.dp, 16.dp, 16.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                empty?.let { e -> item("empty") { EmptyRow(vm, e, Modifier.clip(R4).background(if (e.i == vm.currentIndex) C.raised else C.cell), 76.dp) } }
                gridItems(shown, key = { it.value.bundle.ifBlank { it.value.i.toString() } + "#" + it.index }) { (pos, p) ->
                    PresetRow(vm, p, number(pos, p), Modifier.clip(R4).background(if (p.i == vm.currentIndex) C.raised else C.cell), 76.dp) { menuFor = p }
                }
            }
        } else LazyColumn(Modifier.fillMaxSize()) {
            empty?.let { e -> item("empty") { EmptyRow(vm, e, Modifier.background(if (e.i == vm.currentIndex) C.raised else C.bg), 64.dp) } }
            items(shown, key = { it.value.bundle.ifBlank { it.value.i.toString() } + "#" + it.index }) { (pos, p) ->
                PresetRow(vm, p, number(pos, p), Modifier.background(if (p.i == vm.currentIndex) C.raised else C.bg), 64.dp) { menuFor = p }
            }
        }
    }
    if (saveAs) SaveDialog(vm) { saveAs = false }
    menuFor?.let { p -> PresetMenu(vm, p) { menuFor = null } }
    editing?.let { s -> SetlistEditor(vm, s) { editing = null } }
    if (arranging) ArrangePresets(vm) { arranging = false; sort = PresetSort.Own }
    vm.importPreview?.let { ImportDialog(vm, it) }
}

/** Your own order of every preset: Your order in the sort button shows it. */
@Composable
private fun ArrangePresets(vm: PedalViewModel, onDismiss: () -> Unit) {
    val order = remember { mutableStateListOf<Preset>().apply { addAll(vm.presetsInOwnOrder()) } }
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Column(Modifier.fillMaxSize().background(C.bg).navigationBarsPadding()) {
            Header("Arrange presets", onBack = onDismiss) {
                SmallButton("A to Z") { val a = order.sortedBy { it.title.lowercase() }; order.clear(); order.addAll(a) }
                Spacer(Modifier.width(6.dp))
                SmallButton("Save", primary = true) { onDismiss(); vm.savePresetOrder(order.toList()) }
            }
            LazyColumn(Modifier.fillMaxSize().widthIn(max = 720.dp)) {
                itemsIndexed(order, key = { _, p -> p.key + p.i }) { i, p ->
                    Row(Modifier.fillMaxWidth().height(56.dp).padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text("%02d".format(i + 1), style = T.value.copy(color = C.text3), modifier = Modifier.width(40.dp))
                        Text(p.title, style = T.body, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                        IconBtn(Icons.Outlined.KeyboardArrowUp, "Earlier", { order.add(i - 1, order.removeAt(i)) }, enabled = i > 0)
                        IconBtn(Icons.Outlined.KeyboardArrowDown, "Later", { order.add(i + 1, order.removeAt(i)) }, enabled = i < order.size - 1)
                    }
                }
            }
        }
    }
}

/** What a preset zip holds, before it is added. A name that is taken: keep both, replace yours, or leave it out. */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun ImportDialog(vm: PedalViewModel, pv: com.koubry.pistomporange.ImportPreview) {
    var mode by remember { mutableStateOf("keep") }
    val fresh = pv.files.count { it.second == "new" }
    val same = pv.files.count { it.second == "same" }
    val other = pv.files.count { it.second == "different" }
    AlertDialog(
        onDismissRequest = { vm.importPreview = null }, containerColor = C.raised, shape = R6,
        title = { Text(if (pv.presets.size == 1) "Add ${pv.presets[0].first}?" else "Add ${pv.presets.size} presets?",
            style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                if (pv.presets.size > 1) pv.presets.forEach { (t, clash) ->
                    Row(Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
                        Text(t, style = T.body, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                        if (clash) Text("You have one", style = T.small.copy(color = C.text2))
                    }
                }
                if (pv.files.isNotEmpty()) {
                    val n = pv.files.size
                    Text(buildString {
                        append(if (n == 1) "It brings 1 amp model or cabinet file" else "It brings $n amp models and cabinet files")
                        val parts = listOfNotNull(fresh.takeIf { it > 0 }?.let { "$it new" }, same.takeIf { it > 0 }?.let { "$it you already have" })
                        if (parts.isNotEmpty()) append(": " + parts.joinToString(", "))
                        append(".")
                        if (other > 0) append(if (other == 1) " One has the name of a different file of yours. It comes in under a new name and yours stays."
                            else " $other have the names of different files of yours. They come in under new names and yours stay.")
                    }, style = T.body2, modifier = Modifier.padding(top = 10.dp))
                }
                if (pv.clashes > 0) {
                    Text(if (pv.clashes == 1 && pv.presets.size == 1) "You already have a preset with this name."
                        else if (pv.clashes == 1) "You already have one of these names." else "You already have ${pv.clashes} of these names.",
                        style = T.body2, modifier = Modifier.padding(top = 10.dp, bottom = 8.dp))
                    androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Choice("Keep both", mode == "keep") { mode = "keep" }
                        Choice("Replace mine", mode == "replace") { mode = "replace" }
                        Choice("Leave those out", mode == "skip") { mode = "skip" }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { vm.importNow(mode) }) { Text("Add", style = T.button.copy(color = C.accent)) } },
        dismissButton = { TextButton(onClick = { vm.importPreview = null }) { Text("Cancel", style = T.button.copy(color = C.text2)) } },
    )
}

/** The Empty preset: no number, no menu (it can't be renamed, tagged or saved over). */
@Composable
private fun EmptyRow(vm: PedalViewModel, p: Preset, modifier: Modifier, height: Dp) {
    val on = p.i == vm.currentIndex
    Row(modifier.fillMaxWidth().heightIn(min = height).clickable { vm.loadPreset(p) }.padding(horizontal = 16.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Text("+", style = T.value.copy(fontSize = 20.sp, color = if (on) C.accent else C.text3), modifier = Modifier.width(44.dp))
        Column(Modifier.weight(1f)) {
            Text("Empty", style = T.heading.copy(fontSize = 20.sp, color = if (on) C.accent else C.text))
            Text("Start from scratch", style = T.small, maxLines = 1)
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun PresetRow(vm: PedalViewModel, p: Preset, number: Int, modifier: Modifier, height: Dp, onMenu: () -> Unit) {
    val on = p.i == vm.currentIndex
    Row(modifier.fillMaxWidth().heightIn(min = height)
        .combinedClickable(onLongClick = if (vm.linkState == Link.Wifi) onMenu else null) { vm.loadPreset(p) }
        .padding(horizontal = 16.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Text("%02d".format(number), style = T.value.copy(fontSize = 17.sp, color = if (on) C.accent else C.text3), modifier = Modifier.width(44.dp))
        Column(Modifier.weight(1f)) {
            Text(p.title, style = T.heading.copy(fontSize = 20.sp, color = if (on) C.accent else C.text), maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (p.tags.isNotEmpty()) Text(p.tags.joinToString(", "), style = T.small, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (on && vm.boardEdited) Text("Edited", style = T.small.copy(color = C.text2))
        if (vm.linkState == Link.Wifi) IconBtn(Icons.Outlined.MoreVert, "More for ${p.title}", onMenu, tint = C.text3)
    }
}

/** What you can do with one preset: tags, setlists, its volume (the one playing), export. */
@Composable
private fun PresetMenu(vm: PedalViewModel, p: Preset, onDismiss: () -> Unit) {
    val ctx = LocalContext.current
    var page by remember { mutableStateOf("") }
    when (page) {
        "tags" -> TagsDialog(vm, "Tags for ${p.title}", p.tags, onDismiss) { vm.setTags(p, it) }
        "lists" -> SetlistsDialog(vm, p, onDismiss)
        "volume" -> VolumeDialog(vm, p, onDismiss)
        "delete" -> Confirm("Delete ${p.title}?", "It goes from the pedal, with its tags and its place in setlists. Export it first to keep a copy.",
            "Delete", { vm.deletePreset(p) }, onDismiss, danger = true)
        else -> AlertDialog(
            onDismissRequest = onDismiss, containerColor = C.raised, shape = R6,
            title = { Text(p.title, style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis) },
            text = {
                Column {
                    MenuLine("Play it") { onDismiss(); vm.loadPreset(p) }
                    MenuLine("Tags") { page = "tags" }
                    MenuLine("Setlists") { page = "lists" }
                    if (p.i == vm.currentIndex) MenuLine("Preset volume") { page = "volume" }
                    MenuLine("Export") { onDismiss(); vm.exportPresets(ctx, listOf(p)) }
                    // the one destructive action, last and red; the one playing can't go (pick another first)
                    if (!p.empty) MenuLine("Delete", if (p.i == vm.currentIndex) C.text3 else C.bad) {
                        if (p.i == vm.currentIndex) vm.message = "It's playing now. Pick another preset first." else page = "delete"
                    }
                }
            },
            confirmButton = { TextButton(onClick = onDismiss) { Text("Close", style = T.button.copy(color = C.text2)) } },
        )
    }
}

@Composable
private fun MenuLine(text: String, color: Color = C.text, onClick: () -> Unit) {
    Text(text, style = T.body.copy(color = color), modifier = Modifier.fillMaxWidth().clip(R4).clickable(onClick = onClick).padding(vertical = 14.dp, horizontal = 4.dp))
}

/**
 * Pick tags: the common ones and every tag already on a preset, or type a new one and Add (or Enter).
 * Up to 8 per preset.
 */
@Composable
fun TagsDialog(vm: PedalViewModel, title: String, initial: List<String>, onDismiss: () -> Unit, confirm: String = "Save", onSave: (List<String>) -> Unit) {
    val chosen = remember { mutableStateListOf<String>().apply { addAll(initial) } }
    var typed by remember { mutableStateOf("") }
    val offered = (COMMON_TAGS + vm.tagsInUse()).distinctBy { it.lowercase() }
    fun add() {
        val clean = typed.trim().take(24)
        if (clean.isNotBlank() && chosen.none { it.equals(clean, true) } && chosen.size < 8) chosen.add(offered.firstOrNull { it.equals(clean, true) } ?: clean)
        typed = ""
    }
    AlertDialog(
        onDismissRequest = onDismiss, containerColor = C.raised, shape = R6,
        title = { Text(title, style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    OutlinedTextField(typed, { typed = it.take(24) }, singleLine = true, textStyle = T.body, shape = R4,
                        label = { Text("New tag", style = T.small) }, modifier = Modifier.weight(1f),
                        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Words, imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { add() }),
                        colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = C.line, focusedBorderColor = C.text2, cursorColor = C.accent))
                    TextButton(onClick = { add() }, enabled = typed.isNotBlank() && chosen.size < 8) { Text("Add", style = T.button.copy(color = C.accent)) }
                }
                Spacer(Modifier.height(10.dp))
                FlowChoices(offered + chosen.filter { c -> offered.none { it.equals(c, true) } }, chosen) { t ->
                    val had = chosen.firstOrNull { it.equals(t, true) }
                    if (had != null) chosen.remove(had) else if (chosen.size < 8) chosen.add(t)
                }
                if (chosen.size >= 8) Text("8 tags is the most a preset takes.", style = T.small, modifier = Modifier.padding(top = 8.dp))
            }
        },
        confirmButton = { TextButton(onClick = { onDismiss(); onSave(chosen.toList()) }) { Text(confirm, style = T.button.copy(color = C.accent)) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel", style = T.button.copy(color = C.text2)) } },
    )
}

/** Choice buttons that wrap onto as many lines as they need. */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun FlowChoices(all: List<String>, chosen: List<String>, onToggle: (String) -> Unit) {
    androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        all.forEach { t -> Choice(t, chosen.any { it.equals(t, true) }) { onToggle(t) } }
    }
}

@Composable
private fun SetlistsDialog(vm: PedalViewModel, p: Preset, onDismiss: () -> Unit) {
    var naming by remember { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = onDismiss, containerColor = C.raised, shape = R6,
        title = { Text("Setlists with ${p.title}", style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                if (vm.setlists.isEmpty()) Text("No setlists yet.", style = T.body2, modifier = Modifier.padding(bottom = 8.dp))
                vm.setlists.forEach { s ->
                    val has = p.key in s.bundles
                    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(s.name, style = T.body, modifier = Modifier.weight(1f))
                        Toggle(has, { on -> vm.saveSetlist(s.name, if (on) s.bundles + p.key else s.bundles - p.key) })
                    }
                }
                TextButton(onClick = { naming = true }) { Text("New setlist with it", style = T.button.copy(color = C.text)) }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Done", style = T.button.copy(color = C.accent)) } },
    )
    if (naming) NameDialog("New setlist", "", "Make", onDismiss = { naming = false }) { n -> vm.saveSetlist(n.trim(), listOf(p.key), fresh = true) }
}

/** How loud this preset is against the others: every output's level, saved with the preset. */
@Composable
private fun VolumeDialog(vm: PedalViewModel, p: Preset, onDismiss: () -> Unit) {
    var db by remember { mutableFloatStateOf((vm.outs.firstOrNull()?.level ?: 0f).coerceIn(-30f, 12f)) }
    AlertDialog(
        onDismissRequest = onDismiss, containerColor = C.raised, shape = R6,
        title = { Text("Preset volume", style = T.heading) },
        text = {
            Column {
                Text("%+.1f dB".format(db), style = T.value.copy(fontSize = 32.sp, color = C.accent))
                Slider(db, { db = Math.round(it * 2) / 2f }, valueRange = -30f..12f,
                    colors = SliderDefaults.colors(thumbColor = C.accent, activeTrackColor = C.accent, inactiveTrackColor = C.line))
                Text("Sets the level of every output for ${p.title} and saves it, so presets match when you switch.", style = T.body2)
            }
        },
        confirmButton = { TextButton(onClick = { onDismiss(); vm.presetVolume(db.toDouble()) }) { Text("Set and save", style = T.button.copy(color = C.accent)) } },
        dismissButton = {
            Row {
                TextButton(onClick = { db = 0f }) { Text("0 dB", style = T.button.copy(color = C.text)) }
                TextButton(onClick = onDismiss) { Text("Cancel", style = T.button.copy(color = C.text2)) }
            }
        },
    )
}

/** A setlist's presets in playing order: move them up and down, take them out, add more from the rest. */
@Composable
fun SetlistEditor(vm: PedalViewModel, s: Setlist, onDismiss: () -> Unit) {
    var name by remember { mutableStateOf(s.name.ifBlank { "Setlist ${vm.setlists.size + 1}" }) }
    val order = remember { mutableStateListOf<String>().apply { addAll(s.bundles) } }
    var renaming by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    val byKey = vm.presets.associateBy { it.key }
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Column(Modifier.fillMaxSize().background(C.bg).navigationBarsPadding()) {
            Header(name, onBack = onDismiss) {
                SmallButton("Rename") { renaming = true }
                if (s.name.isNotBlank()) { Spacer(Modifier.width(6.dp)); SmallButton("Delete") { deleting = true } }
                Spacer(Modifier.width(6.dp))
                SmallButton("Save", primary = true) {
                    onDismiss(); vm.saveSetlist(name.trim(), order.toList(), s.name.ifBlank { null }, fresh = s.name.isBlank())
                    if (s.name.isBlank()) vm.useSetlist(name.trim())
                }
            }
            LazyColumn(Modifier.fillMaxSize().widthIn(max = 720.dp)) {
                item { SectionHeader("In this setlist", Modifier.padding(horizontal = 16.dp)) }
                if (order.isEmpty()) item { Text("Nothing yet. Tap presets below to add them in the order you play them.", style = T.body2, modifier = Modifier.padding(16.dp)) }
                itemsIndexed(order, key = { i, k -> "in$i$k" }) { i, k ->
                    Row(Modifier.fillMaxWidth().height(56.dp).padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text("%02d".format(i + 1), style = T.value.copy(color = C.text3), modifier = Modifier.width(40.dp))
                        Text(byKey[k]?.title ?: k.removeSuffix(".pedalboard"), style = T.body, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                        IconBtn(Icons.Outlined.KeyboardArrowUp, "Earlier", { order.add(i - 1, order.removeAt(i)) }, enabled = i > 0)
                        IconBtn(Icons.Outlined.KeyboardArrowDown, "Later", { order.add(i + 1, order.removeAt(i)) }, enabled = i < order.size - 1)
                        IconBtn(Icons.Outlined.Close, "Take out", { order.removeAt(i) })
                    }
                }
                item { SectionHeader("Add", Modifier.padding(horizontal = 16.dp).padding(top = 16.dp)) }
                items(vm.presets.filter { it.key !in order && !it.empty }, key = { "add" + it.key + it.i }) { p ->
                    Text(p.title, style = T.body, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.fillMaxWidth().clickable { order.add(p.key) }.padding(horizontal = 16.dp, vertical = 16.dp))
                }
            }
        }
    }
    if (renaming) NameDialog("Setlist name", name, "Rename", onDismiss = { renaming = false }) { name = it.trim() }
    if (deleting) Confirm("Delete ${s.name}?", "The presets stay on the pedal. Only this list goes.", "Delete",
        { onDismiss(); vm.removeSetlist(s.name) }, { deleting = false }, danger = true)
}
