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
import androidx.compose.runtime.mutableIntStateOf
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
import com.koubry.pistomporange.KAT_STEPS
import com.koubry.pistomporange.KnobTarget
import com.koubry.pistomporange.MidiMap
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.STOMP_KINDS
import com.koubry.pistomporange.actionWords
import kotlinx.coroutines.delay

/**
 * Foot controllers: what is plugged in or connected over Bluetooth, what each switch does, and the last
 * messages that came in (so you can see a switch works). The AIRSTEP Kat gets a setup that asks for each switch.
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
    var kat by remember { mutableStateOf(false) }
    var searched by remember { mutableStateOf(false) }
    val m = vm.midi
    Column(Modifier.fillMaxSize()) {
        Header("Foot controllers", onBack = onBack)
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            if (m == null) { Text("Asking the pedal", style = T.body2, modifier = Modifier.padding(top = 12.dp)); return@Column }
            Btn("Set up an AIRSTEP Kat", { kat = true }, Modifier.fillMaxWidth().padding(top = 8.dp), kind = Kind.Primary)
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
    if (kat) KatSetup(vm) { kat = false }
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
        if (key.startsWith("cc:")) add("knob" to "Moves a knob")
        if (key.startsWith("pc:")) add("program" to "The preset with that number")
    }
    SectionHeader("What it does")
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        actions.forEach { (a, words) ->
            Choice(words, action == a) {
                onChange(a, when (a) { "preset", "scene" -> (arg as? Number)?.toInt() ?: 0; "stomp" -> arg as? String; "knob" -> arg as? KnobTarget; else -> null })
            }
        }
    }
    when (action) {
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
            (arg as? KnobTarget)?.let { Text("Heel down: lowest, toe down: highest. Moves ${it.label}.", style = T.body2, modifier = Modifier.padding(top = 8.dp)) }
        }
    }
}

/**
 * The AIRSTEP Kat, one switch at a time: press it (then hold it, for the long presses), pick what it does.
 * Whatever the Kat sends for it is learned, Katana messages too, so it works in the mode the Kat is set to.
 */
@Composable
private fun KatSetup(vm: PedalViewModel, onDismiss: () -> Unit) {
    var step by remember { mutableIntStateOf(-1) }
    val picked = remember { mutableStateListOf<MidiMap>() }
    var action by remember { mutableStateOf("") }
    var arg by remember { mutableStateOf<Any?>(null) }
    val m = vm.midi
    val connected = m?.inputs?.any { it.name.contains("AIRSTEP", true) || it.name.contains("Kat", true) } == true
    val done = step >= KAT_STEPS.size
    LaunchedEffect(step) {
        if (step in KAT_STEPS.indices) {
            action = KAT_STEPS[step].action; arg = KAT_STEPS[step].arg
            vm.midiLearn()
        }
    }
    fun next() { step++ }
    Dialog(onDismissRequest = { vm.midiStopLearning(); onDismiss() }, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Column(Modifier.fillMaxSize().background(C.bg).navigationBarsPadding()) {
            Header("AIRSTEP Kat", onBack = { vm.midiStopLearning(); onDismiss() }) {
                if (done) SmallButton("Save", primary = true) {
                    onDismiss(); vm.midiSave(picked.toList(), merge = true, ok = "AIRSTEP Kat set up")
                }
            }
            Column(Modifier.fillMaxSize().widthIn(max = 720.dp).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
                when {
                    step < 0 -> {
                        Text("Set the Kat to the mode you play in (Channel or Effect mode both work), then press each switch when " +
                            "asked. Skip the ones you don't use.", style = T.body)
                        if (!connected) Box2 {
                            Notice("The Kat isn't connected to the pedal yet. Switch it on, then find it under Bluetooth controllers, " +
                                "or plug it into the pedal's USB port.", C.warn)
                        }
                        Btn("Start", { step = 0 }, Modifier.fillMaxWidth().padding(top = 16.dp), kind = Kind.Primary)
                    }
                    !done -> {
                        val s = KAT_STEPS[step]
                        Text("Switch ${step + 1} of ${KAT_STEPS.size}", style = T.small)
                        Text(if (s.long) "Hold ${s.name}" else "Press ${s.name}", style = T.title, modifier = Modifier.padding(vertical = 8.dp))
                        if (s.long) Text("Keep it down until the Kat shows the long press. It sends something only if its long press is set.", style = T.body2)
                        val heard = m?.learned?.takeIf { !m.learning }
                        when {
                            heard != null -> {
                                Text("Heard: ${heard.heard}", style = T.body, modifier = Modifier.padding(top = 8.dp))
                                picked.firstOrNull { it.key == heard.key }?.let { p ->
                                    Text("That is the same as switch ${p.name}. Press again, or skip this one.", style = T.body2.copy(color = C.warn))
                                }
                                ActionPicker(vm, heard.key, action, arg) { a, g -> action = a; arg = g }
                                Row(Modifier.padding(top = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Btn("Next", {
                                        if (needsTarget(action, arg)) vm.message = "Pick what it ${if (action == "knob") "moves" else "turns on and off"}"
                                        else {
                                            picked.removeAll { it.key == heard.key }
                                            picked.add(MidiMap(heard.key, heard.label, action, arg, heard.every, s.name + if (s.long) " held" else ""))
                                            next()
                                        }
                                    }, kind = Kind.Primary)
                                    Btn("Press again", { vm.midiLearn() })
                                    Btn("Skip", { next() })
                                }
                            }
                            m?.learning == true -> Row(Modifier.padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                                CircularProgressIndicator(Modifier.size(18.dp), color = C.accent, strokeWidth = 2.dp)
                                Spacer(Modifier.width(12.dp))
                                Text("Waiting for the Kat", style = T.body2, modifier = Modifier.weight(1f))
                                TextButton(onClick = { next() }) { Text("Skip", style = T.button.copy(color = C.text2)) }
                            }
                            else -> Row(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text("Nothing came in.", style = T.body2, modifier = Modifier.weight(1f))
                                Btn("Listen again", { vm.midiLearn() })
                                Btn("Skip", { next() })
                            }
                        }
                    }
                    else -> {
                        Text(if (picked.isEmpty()) "No switches picked." else "Tap Save to keep these.", style = T.body)
                        picked.forEach { p -> ListRow(p.name, detail = actionWords(p, vm.presets, vm.scenes)); Hairline() }
                        Btn("Start again", { picked.clear(); step = 0 }, Modifier.fillMaxWidth().padding(top = 16.dp))
                    }
                }
                Spacer(Modifier.height(24.dp))
            }
        }
    }
}

@Composable
private fun Box2(content: @Composable () -> Unit) = Column(Modifier.padding(top = 12.dp)) { content() }
