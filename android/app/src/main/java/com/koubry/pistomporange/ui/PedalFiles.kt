package com.koubry.pistomporange.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.koubry.pistomporange.PedalFile
import com.koubry.pistomporange.PedalViewModel

private val KINDS = listOf("amp" to "Amps", "cab" to "Cabinets", "reverb" to "Reverb IRs")

internal fun sizeWords(bytes: Long): String = when {
    bytes >= 1_000_000 -> "%.1f MB".format(bytes / 1_000_000.0)
    bytes >= 1_000 -> "${bytes / 1_000} KB"
    else -> "$bytes bytes"
}

private fun usedWords(f: PedalFile): String = when {
    f.presets.isEmpty() -> "not in any preset"
    f.presets.size <= 2 -> "in " + f.presets.joinToString(" and ")
    else -> "in ${f.presets.size} presets"
}

/**
 * The amp captures and cabinet files on the pedal: by kind and folder, with their size, the presets that use
 * them and the default amp. Tap one for what you can do with it; Select picks several (or all the unused ones)
 * to delete in one go. The default amp can't be deleted: the factory presets play it.
 */
@Composable
fun PedalFilesPage(vm: PedalViewModel, onBack: () -> Unit) {
    LaunchedEffect(Unit) { vm.loadPedalFiles() }
    val all = vm.pedalFiles
    var kind by remember { mutableStateOf("amp") }
    var q by remember { mutableStateOf("") }
    var selecting by remember { mutableStateOf(false) }
    val picked = remember { mutableStateListOf<String>() }
    var open by remember { mutableStateOf<PedalFile?>(null) }
    var deleting by remember { mutableStateOf<List<PedalFile>?>(null) }
    var renaming by remember { mutableStateOf<PedalFile?>(null) }
    Column(Modifier.fillMaxSize()) {
        Header("Amps and cabinets", onBack = onBack) {
            if (all != null && selecting) {
                SmallButton("Done") { selecting = false; picked.clear() }
                Spacer(Modifier.width(6.dp))
                SmallButton(if (picked.isEmpty()) "Delete" else "Delete ${picked.size}", primary = picked.isNotEmpty()) {
                    if (picked.isNotEmpty()) deleting = all.filter { it.path in picked }
                }
            } else if (all != null && all.isNotEmpty()) SmallButton("Select") { selecting = true }
        }
        if (all == null) { Text("Asking the pedal", style = T.body2, modifier = Modifier.padding(16.dp)); return@Column }
        val kinds = KINDS.filter { (k, _) -> k == "amp" || all.any { it.kind == k } }
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            kinds.forEach { (k, words) -> Choice("$words ${all.count { it.kind == k }}", kind == k) { kind = k } }
        }
        Row(Modifier.padding(horizontal = 16.dp).padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            SearchField(q, { q = it }, "Search by name", Modifier.weight(1f))
        }
        val shown = all.filter { it.kind == kind && (q.isBlank() || it.name.contains(q, true) || it.folder.contains(q, true)) }
        val unused = shown.filter { it.presets.isEmpty() && !it.current }
        Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("${shown.size} file${if (shown.size == 1) "" else "s"}, ${sizeWords(shown.sumOf { it.size })}", style = T.small,
                modifier = Modifier.weight(1f))
            if (selecting && unused.isNotEmpty()) SmallButton("Pick the unused ones") {
                unused.forEach { if (it.path !in picked) picked.add(it.path) }
            }
        }
        if (shown.isEmpty()) Text(if (q.isBlank()) "None on the pedal." else "Nothing matches.", style = T.body2, modifier = Modifier.padding(16.dp))
        LazyColumn(Modifier.fillMaxSize()) {
            // Grouped by folder: Tone3000 (what the app brought), then your own folders.
            shown.groupBy { it.top + "/" + it.folder }.forEach { (group, files) ->
                item(key = "h:$group") {
                    SectionHeader(files[0].folder.ifBlank { files[0].top }, Modifier.padding(horizontal = 16.dp))
                }
                items(files, key = { it.path }) { f ->
                    val on = f.path in picked
                    ListRow(f.name, Modifier.padding(horizontal = 16.dp),
                        detail = listOfNotNull(if (f.current) "default amp" else null, usedWords(f), sizeWords(f.size)).joinToString(", ")
                            .replaceFirstChar { it.uppercase() },
                        valueColor = C.accent,
                        onClick = {
                            if (!selecting) open = f
                            else if (f.current) vm.message = "The default amp stays: make another one the default first"
                            else if (on) picked.remove(f.path) else picked.add(f.path)
                        },
                        trailing = if (selecting) ({
                            Checkbox(on, null, enabled = !f.current,
                                colors = CheckboxDefaults.colors(checkedColor = C.accent, uncheckedColor = C.text3, checkmarkColor = C.onAccent))
                        }) else null)
                    Hairline(Modifier.padding(horizontal = 16.dp))
                }
            }
            item { Spacer(Modifier.height(24.dp)) }
        }
    }
    open?.let { f ->
        AlertDialog(
            onDismissRequest = { open = null }, containerColor = C.raised, shape = R6,
            title = { Text(f.name, style = T.heading, maxLines = 3, overflow = TextOverflow.Ellipsis) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text(listOf(f.top, f.folder).filter { it.isNotBlank() }.joinToString(" / ") + ", " + sizeWords(f.size), style = T.body2)
                    if (f.current) Text("The default amp: the factory presets play it.", style = T.body2, modifier = Modifier.padding(top = 8.dp))
                    Text(if (f.presets.isEmpty()) "Not in any preset." else "In " + f.presets.joinToString(", ") + ".",
                        style = T.body2, modifier = Modifier.padding(top = 8.dp))
                    TextButton(onClick = { open = null; renaming = f }, modifier = Modifier.padding(top = 8.dp)) {
                        Text("Rename", style = T.button.copy(color = C.text))
                    }
                    if (f.kind == "amp" && !f.current && f.path.endsWith(".nam", true)) TextButton(
                        onClick = { open = null; vm.makeDefaultAmp(f) }, modifier = Modifier.padding(top = 8.dp)) {
                        Text("Make it the default amp", style = T.button.copy(color = C.text))
                    }
                }
            },
            confirmButton = {
                if (!f.current) TextButton(onClick = { open = null; deleting = listOf(f) }) { Text("Delete", style = T.button.copy(color = C.bad)) }
            },
            dismissButton = { TextButton(onClick = { open = null }) { Text("Close", style = T.button.copy(color = C.text2)) } },
        )
    }
    renaming?.let { f ->
        NameDialog("Rename ${f.name}", f.name, "Rename", maxLength = 120, onDismiss = { renaming = null }) { n ->
            renaming = null
            if (n.isNotBlank() && n.trim() != f.name) vm.renamePedalFile(f, n.trim())
        }
    }
    deleting?.let { list ->
        val used = list.flatMap { it.presets }.distinct()
        AlertDialog(
            onDismissRequest = { deleting = null }, containerColor = C.raised, shape = R6,
            title = { Text(if (list.size == 1) "Delete ${list[0].name}?" else "Delete ${list.size} files?", style = T.heading,
                maxLines = 3, overflow = TextOverflow.Ellipsis) },
            text = {
                Text(if (used.isEmpty()) "No preset uses ${if (list.size == 1) "it" else "them"}. This can't be undone."
                    else "Used by ${used.joinToString(", ")}. Those presets lose ${if (list.size == 1) "it" else "them"} and play without. " +
                        "This can't be undone.", style = T.body2)
            },
            confirmButton = {
                TextButton(onClick = { deleting = null; picked.clear(); selecting = false; vm.removePedalFiles(list) }) {
                    Text("Delete", style = T.button.copy(color = C.bad))
                }
            },
            dismissButton = { TextButton(onClick = { deleting = null }) { Text("Cancel", style = T.button.copy(color = C.text2)) } },
        )
    }
}
