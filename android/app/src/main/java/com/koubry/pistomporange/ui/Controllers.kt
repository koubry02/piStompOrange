package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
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
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.koubry.pistomporange.BlockDetail
import com.koubry.pistomporange.KnobTarget
import com.koubry.pistomporange.LOOPER_CMDS
import com.koubry.pistomporange.JAM_CMDS
import com.koubry.pistomporange.MidiMap
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.SETUP_DEFAULTS
import com.koubry.pistomporange.STOMP_KINDS
import com.koubry.pistomporange.actionWords
import kotlinx.coroutines.delay

/**
 * Foot controllers: what is plugged in or connected over Bluetooth, what each switch does, and the last
 * messages that came in (so you can see a switch works). Any controller can be set up one switch at a time.
 */
@Composable
fun ControllersPage(vm: PedalViewModel, onBack: () -> Unit) {
    LaunchedEffect(Unit) {
        while (true) {
            vm.loadMidi()
            delay(if (vm.midi?.learning == true || vm.midi?.scanning == true) 500 else 1500)
        }
    }
    var adding by remember { mutableStateOf(false) }
    var editing by remember { mutableStateOf<MidiMap?>(null) }
    var setup by remember { mutableStateOf(false) }
    var searched by remember { mutableStateOf(false) }
    val m = vm.midi
    Column(Modifier.fillMaxSize()) {
        Header("Foot controllers", onBack = onBack)
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            if (m == null) { Text("Asking the pedal", style = T.body2, modifier = Modifier.padding(top = 12.dp)); return@Column }
            Btn("Set up a controller", { setup = true }, Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Primary)
            SectionHeader("Connected")
            if (m.inputs.isEmpty()) Text("Nothing yet. Plug a MIDI controller into the pedal's USB port, or connect a Bluetooth one below.", style = T.body2)
            m.inputs.forEach { i ->
                ListRow(i.name, value = when (i.kind) { "bluetooth" -> "Bluetooth"; "usb" -> "USB"; else -> null })
                Hairline()
            }
            SectionHeader("Bluetooth controllers")
            m.bluetooth.forEach { b ->
                ListRow(b.name, detail = when {
                    b.connected -> "Connected"
                    b.connecting -> "Connecting"
                    else -> "Not connected. Switch it on and the pedal connects by itself."
                }, trailing = { IconBtn(Icons.Outlined.Close, "Forget ${b.name}", { vm.midiForget(b) }, tint = C.text3) })
                Hairline()
            }
            if (m.scanning) Row(Modifier.padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.size(18.dp), color = C.text3, strokeWidth = 2.dp)
                Spacer(Modifier.width(12.dp))
                Text("Looking. Switch the controller on and keep it close.", style = T.body2)
            }
            m.found.forEach { f ->
                ListRow(f.name, detail = when { f.rssi == null -> null; f.rssi > -65 -> "Close"; else -> "Far away" },
                    trailing = { SmallButton("Connect", primary = true) { vm.midiConnect(f) } })
                Hairline()
            }
            if (searched && !m.scanning && m.found.isEmpty()) Text("No Bluetooth MIDI controller found. Is it switched on, and not connected to another phone or amp?",
                style = T.body2, modifier = Modifier.padding(top = 8.dp))
            if (!m.scanning) Btn("Find Bluetooth controllers", { searched = true; vm.midiScan() }, Modifier.fillMaxWidth().padding(top = 8.dp))

            SectionHeader("What the switches do")
            if (m.mappings.isEmpty()) Text("No switches set yet.", style = T.body2)
            m.mappings.forEach { mp ->
                ListRow(mp.name.ifBlank { mp.label }, detail = (if (mp.name.isNotBlank()) mp.label + ": " else "") + actionWords(mp, vm.presets, vm.scenes),
                    onClick = { editing = mp },
                    trailing = { IconBtn(Icons.Outlined.Close, "Remove ${mp.name.ifBlank { mp.label }}", { vm.midiSave(m.mappings - mp, ok = null) }, tint = C.text3) })
                Hairline()
            }
            Btn("Add a switch", { adding = true; vm.midiLearn() }, Modifier.fillMaxWidth().padding(top = 8.dp))

            SectionHeader("Last messages")
            if (m.last.isEmpty()) Text("Press a switch to see what it sends.", style = T.body2)
            m.last.take(6).forEach { l ->
                Row(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
                    Text(l.label, style = T.body, modifier = Modifier.weight(1f))
                    Text(l.from, style = T.small)
                }
            }
        }
    }
    if (adding) LearnDialog(vm, "Press the switch", onCancel = { adding = false; vm.midiStopLearning() }) { l ->
        adding = false
        editing = m?.mappings?.firstOrNull { it.key == l.key } ?: MidiMap(l.key, l.label, "next", every = l.every)
    }
    editing?.let { mp ->
        ActionDialog(vm, mp, onDismiss = { editing = null }) { new ->
            editing = null
            vm.midiSave((m?.mappings ?: emptyList()).filter { it.key != new.key } + new)
        }
    }
    if (setup) ControllerSetup(vm) { setup = false }
}

/** Waits for the next message; [onHeard] gets it once the switch has let go. */
@Composable
private fun LearnDialog(vm: PedalViewModel, title: String, onCancel: () -> Unit, onHeard: (com.koubry.pistomporange.MidiLearned) -> Unit) {
    val m = vm.midi
    val heard = m?.learned?.takeIf { m.learning.not() }
    AlertDialog(
        onDismissRequest = onCancel, containerColor = C.raised, shape = R6,
        title = { Text(if (heard != null) "Heard it" else title, style = T.heading) },
        text = {
            Column {
                when {
                    heard != null -> Text("${heard.heard}, from ${heard.from}", style = T.body)
                    m?.learning == true -> Row(verticalAlignment = Alignment.CenterVertically) {
                        CircularProgressIndicator(Modifier.size(18.dp), color = C.accent, strokeWidth = 2.dp)
                        Spacer(Modifier.width(12.dp))
                        Text("Waiting for your controller", style = T.body2)
                    }
                    else -> Text("Nothing came in. Is the controller connected?", style = T.body2)
                }
            }
        },
        confirmButton = {
            if (heard != null) TextButton(onClick = { onHeard(heard) }) { Text("Use it", style = T.button.copy(color = C.accent)) }
            else if (m?.learning != true) TextButton(onClick = { vm.midiLearn() }) { Text("Listen again", style = T.button.copy(color = C.accent)) }
        },
        dismissButton = {
            Row {
                if (heard != null) TextButton(onClick = { vm.midiLearn() }) { Text("Press again", style = T.button.copy(color = C.text)) }
                TextButton(onClick = onCancel) { Text("Cancel", style = T.button.copy(color = C.text2)) }
            }
        },
    )
}

/** What one switch does: pick it, and for some its target (a preset, a scene, an effect, a knob). */
@Composable
private fun ActionDialog(vm: PedalViewModel, mp: MidiMap, onDismiss: () -> Unit, onSave: (MidiMap) -> Unit) {
    var name by remember { mutableStateOf(mp.name) }
    var action by remember { mutableStateOf(mp.action) }
    var arg by remember { mutableStateOf(mp.arg) }
    var every by remember { mutableStateOf(mp.every) }
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Column(Modifier.fillMaxSize().background(C.bg).navigationBarsPadding()) {
            Header(mp.label, onBack = onDismiss) {
                SmallButton("Save", primary = true) {
                    if (needsTarget(action, arg)) vm.message = "Pick what it ${if (action == "knob") "moves" else "turns on and off"}"
                    else onSave(mp.copy(action = action, arg = arg, every = every, name = name.trim()))
                }
            }
            Column(Modifier.fillMaxSize().widthIn(max = 720.dp).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
                Field("Name, such as A or Left switch", name, { name = it.take(24) })
                ActionPicker(vm, mp.key, action, arg) { a, g -> action = a; arg = g }
                if (mp.key.startsWith("cc:") || mp.key.startsWith("note:")) {
                    SectionHeader("How the switch counts")
                    ListRow("Every message is a press", detail = "For switches that send on and off by turns. Leave it off for switches " +
                        "that send one message when pressed and another when let go.", trailing = { Toggle(every, { every = it }) })
                }
                Spacer(Modifier.height(24.dp))
            }
        }
    }
}

private fun needsTarget(action: String, arg: Any?) = (action == "stomp" && arg !is String) || (action == "knob" && arg !is KnobTarget)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ActionPicker(vm: PedalViewModel, key: String, action: String, arg: Any?, onChange: (String, Any?) -> Unit) {
    val actions = buildList {
        add("prev" to "Previous preset"); add("next" to "Next preset"); add("scene_next" to "Next scene"); add("tap" to "Tap tempo")
        add("stomp" to "Effect on or off"); add("preset" to "A preset"); add("scene" to "A scene")
        add("looper" to "Looper"); add("jam" to "Band")
        if (key.startsWith("cc:")) add("knob" to "Moves a knob")
        if (key.startsWith("pc:")) add("program" to "The preset with that number")
    }
    SectionHeader("What it does")
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        actions.forEach { (a, words) ->
            Choice(words, action == a) {
                onChange(a, when (a) { "preset", "scene" -> (arg as? Number)?.toInt() ?: 0; "stomp" -> arg as? String; "knob" -> arg as? KnobTarget
                    "looper" -> (arg as? String)?.takeIf { it.contains(":") } ?: "button:0"; "jam" -> (arg as? String)?.takeIf { it in JAM_CMDS.map { c -> c.first } } ?: "startstop"
                    else -> null })
            }
        }
    }
    when (action) {
        "looper" -> {
            val (cmd, track) = (arg as? String ?: "button:0").split(":").let { it[0] to (it.getOrNull(1)?.toIntOrNull() ?: 0) }
            SectionHeader("What the looper does")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                LOOPER_CMDS.forEach { (c, words) -> Choice(words, cmd == c) { onChange(action, "$c:$track") } }
            }
            if (cmd !in listOf("playall", "stopall")) {
                SectionHeader("Which track")
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    (0..2).forEach { k -> Choice("Track ${k + 1}", track == k) { onChange(action, "$cmd:$k") } }
                }
            }
            if (cmd == "button") Text("Hold it for a second and a half to undo, three seconds to clear the track.", style = T.body2, modifier = Modifier.padding(top = 8.dp))
        }
        "jam" -> {
            SectionHeader("What the band does")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                JAM_CMDS.forEach { (c, words) -> Choice(words, arg == c) { onChange(action, c) } }
            }
        }
        "preset" -> {
            SectionHeader("Which preset")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                vm.presets.forEach { p -> Choice(p.title, (arg as? Number)?.toInt() == p.i) { onChange(action, p.i) } }
            }
        }
        "scene" -> {
            SectionHeader("Which scene")
            Text("Scenes are numbered in each preset; this one picks the same number in any preset.", style = T.body2, modifier = Modifier.padding(bottom = 6.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                val n = maxOf(4, vm.scenes.size)
                (0 until n).forEach { i ->
                    val here = vm.scenes.firstOrNull { it.i == i }?.name
                    Choice(if (here != null) "${i + 1} $here" else "${i + 1}", (arg as? Number)?.toInt() == i) { onChange(action, i) }
                }
            }
        }
        "stomp" -> {
            SectionHeader("Which effect")
            Text("A kind works in every preset: the first effect of that kind turns on or off.", style = T.body2, modifier = Modifier.padding(bottom = 6.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                STOMP_KINDS.forEach { (k, words) -> Choice(words, arg == k) { onChange(action, k) } }
            }
            if (vm.blocks.isNotEmpty()) {
                Text("Or one block of this preset", style = T.label, modifier = Modifier.padding(top = 12.dp, bottom = 6.dp))
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    vm.blocks.filter { it.category != "split" }.forEach { b -> Choice(b.name, arg == b.id) { onChange(action, b.id) } }
                }
            }
        }
        "knob" -> {
            var block by remember { mutableStateOf<BlockDetail?>(null) }
            var loadingId by remember { mutableStateOf<String?>(null) }
            LaunchedEffect(loadingId) { loadingId?.let { block = vm.blockControls(it) } }
            SectionHeader("Which block")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                vm.blocks.filter { it.category != "split" }.forEach { b ->
                    Choice(b.name, (block?.id ?: (arg as? KnobTarget)?.id) == b.id) { loadingId = b.id }
                }
            }
            block?.let { d ->
                SectionHeader("Which knob")
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    d.controls.filter { !it.toggle && it.options.isEmpty() }.forEach { c ->
                        Choice(c.name, (arg as? KnobTarget)?.let { it.id == d.id && it.symbol == c.symbol } == true) {
                            onChange(action, KnobTarget(d.id, c.symbol, c.min, c.max, "${d.name} ${c.name}"))
                        }
                    }
                }
            }
            (arg as? KnobTarget)?.let { t ->
                Text("Heel down: lowest, toe down: highest. Moves ${t.label}.", style = T.body2, modifier = Modifier.padding(top = 8.dp))
                SectionHeader("How it moves")
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf("even" to "Evenly", "slow" to "Slow at the heel", "fast" to "Fast at the heel").forEach { (c, words) ->
                        Choice(words, t.curve == c) { onChange(action, t.copy(curve = c)) }
                    }
                }
                Text(when (t.curve) { "slow" -> "More travel at the heel, like a volume pedal: fine control of quiet settings."
                    "fast" -> "Most of the change in the first part of the travel."; else -> "The knob follows the pedal evenly." },
                    style = T.small, modifier = Modifier.padding(top = 6.dp))
            }
        }
    }
}

/**
 * Any controller, one switch at a time: press a switch (or hold it, for a long press), pick what it does, press the next.
 * Whatever the controller sends is learned, so it works with program changes, CCs, notes or Katana messages alike.
 */
@Composable
private fun ControllerSetup(vm: PedalViewModel, onDismiss: () -> Unit) {
    var started by remember { mutableStateOf(false) }
    val picked = remember { mutableStateListOf<MidiMap>() }
    var action by remember { mutableStateOf("") }
    var arg by remember { mutableStateOf<Any?>(null) }
    var name by remember { mutableStateOf("") }
    val m = vm.midi
    val n = picked.size
    val heard = m?.learned?.takeIf { started && !m.learning }
    LaunchedEffect(started, n) { if (started) vm.midiLearn() }
    LaunchedEffect(heard?.key, n) {
        if (heard == null) return@LaunchedEffect
        val had = m.mappings.firstOrNull { it.key == heard.key }
        val d = SETUP_DEFAULTS.getOrNull(n) ?: ("next" to null)
        action = had?.action ?: d.first; arg = if (had != null) had.arg else d.second
        name = had?.name?.ifBlank { null } ?: "Switch ${n + 1}"
    }
    fun close() { vm.midiStopLearning(); onDismiss() }
    Dialog(onDismissRequest = { close() }, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Column(Modifier.fillMaxSize().background(C.bg).navigationBarsPadding()) {
            Header("Set up a controller", onBack = { close() }) {
                if (picked.isNotEmpty()) SmallButton("Save", primary = true) {
                    close(); vm.midiSave(picked.toList(), merge = true, ok = if (n == 1) "1 switch set" else "$n switches set")
                }
            }
            Column(Modifier.fillMaxSize().widthIn(max = 720.dp).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
                if (!started) {
                    Text("Press each switch in turn and pick what it does. For a switch with a long press, hold it down once " +
                        "more to set that too. Save when you have the ones you use.", style = T.body)
                    if (m?.inputs.isNullOrEmpty()) Box2 {
                        Notice("Nothing is connected to the pedal yet. Plug the controller into the pedal's USB port, or switch " +
                            "it on and find it under Bluetooth controllers.", C.warn)
                    }
                    Btn("Start", { started = true }, Modifier.fillMaxWidth().padding(top = 16.dp), kind = Kind.Primary)
                } else {
                    Text("Switch ${n + 1}", style = T.title, modifier = Modifier.padding(vertical = 8.dp))
                    when {
                        heard != null -> {
                            Text("Heard ${heard.heard}, from ${heard.from}", style = T.body)
                            picked.firstOrNull { it.key == heard.key }?.let { p ->
                                Text("That is ${p.name} again. Press another switch, or hold one for its long press.",
                                    style = T.body2.copy(color = C.warn), modifier = Modifier.padding(top = 4.dp))
                            }
                            Field("Name, such as A or Left switch", name, { name = it.take(24) })
                            ActionPicker(vm, heard.key, action, arg) { a, g -> action = a; arg = g }
                            Row(Modifier.padding(top = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Btn("Keep it", {
                                    if (needsTarget(action, arg)) vm.message = "Pick what it ${if (action == "knob") "moves" else "turns on and off"}"
                                    else {
                                        picked.removeAll { it.key == heard.key }
                                        picked.add(MidiMap(heard.key, heard.label, action, arg, heard.every, name.trim().ifBlank { "Switch ${n + 1}" }))
                                    }
                                }, kind = Kind.Primary)
                                Btn("Press again", { vm.midiLearn() })
                            }
                        }
                        m?.learning == true -> Row(Modifier.padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(Modifier.size(18.dp), color = C.accent, strokeWidth = 2.dp)
                            Spacer(Modifier.width(12.dp))
                            Text(if (n == 0) "Press a switch" else "Press the next switch, or Save", style = T.body2)
                        }
                        else -> Row(Modifier.padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text("Nothing came in.", style = T.body2, modifier = Modifier.weight(1f))
                            Btn("Listen again", { vm.midiLearn() })
                        }
                    }
                    if (picked.isNotEmpty()) {
                        SectionHeader("Set so far")
                        picked.forEach { p ->
                            ListRow(p.name, detail = p.label + ": " + actionWords(p, vm.presets, vm.scenes),
                                trailing = { IconBtn(Icons.Outlined.Close, "Leave out ${p.name}", { picked.remove(p) }, tint = C.text3) })
                            Hairline()
                        }
                    }
                }
                Spacer(Modifier.height(24.dp))
            }
        }
    }
}

@Composable
private fun Box2(content: @Composable () -> Unit) = Column(Modifier.padding(top = 12.dp)) { content() }
