package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.animation.core.tween
import androidx.compose.animation.animateColorAsState
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.koubry.pistomporange.LoopTrack
import com.koubry.pistomporange.PedalViewModel
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.delay

/** What a track is doing, in a loop pedal's words. */
internal fun loopWord(t: LoopTrack) = when (t.state) {
    "armed" -> "Play to start"
    "counting" -> "Counting in"
    "recording" -> "Recording"
    "playing" -> "Playing"
    "overdubbing" -> "Overdub"
    "stopped" -> "Stopped"
    else -> "Record"
}

internal fun loopColor(t: LoopTrack): Color = when (t.state) {
    "recording", "armed", "counting" -> C.bad
    "overdubbing" -> C.warn
    "playing" -> C.ok
    else -> C.raised
}

/** The loop's position now: the last reading, moved on by the time since (smooth bars between reads). */
@Composable
internal fun livePosition(vm: PedalViewModel, t: LoopTrack): Double {
    var now by remember { mutableLongStateOf(vm.uiClock()) }
    LaunchedEffect(t.state) { while (t.state == "playing" || t.state == "overdubbing" || t.state == "recording") { delay(50); now = vm.uiClock() } }
    val moved = (now - vm.looperAt).coerceAtLeast(0) / 1000.0
    return when (t.state) {
        "playing", "overdubbing" -> if (t.length > 0) ((t.position + moved * (if (t.half) 0.5 else 1.0)) % t.length) else 0.0
        "recording" -> t.length + moved
        else -> t.position
    }
}

/** The big switch for one track: what it is doing, its loop going round, and how long it is. A tap does what a loop
 *  pedal's switch does: record, then play, overdub, play. */
@Composable
fun LoopPad(vm: PedalViewModel, k: Int, height: Dp, modifier: Modifier = Modifier) {
    val t = vm.looper.tracks.getOrElse(k) { LoopTrack() }
    val haptics = LocalHapticFeedback.current
    val pos = livePosition(vm, t)
    val active = t.state != "empty" && t.state != "stopped"
    val bg by animateColorAsState(if (active) loopColor(t) else C.cell, tween(180), label = "loop")
    Column(modifier.press { haptics.performHapticFeedback(HapticFeedbackType.LongPress); vm.looperSelected = k; vm.looperDo("button", k) }
        .height(height).clip(R4).background(bg)
        .padding(horizontal = 12.dp, vertical = 10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Track ${k + 1}", style = T.label.copy(color = if (active) C.onAccent.copy(alpha = 0.7f) else C.text3), modifier = Modifier.weight(1f))
            if (t.layers > 1) Text("${t.layers} layers", style = T.label.copy(color = if (active) C.onAccent.copy(alpha = 0.7f) else C.text3))
        }
        Spacer(Modifier.weight(1f))
        Text(loopWord(t), style = T.heading.copy(fontSize = if (height >= 110.dp) 24.sp else 20.sp, color = if (active) C.onAccent else C.text2),
            maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (t.length > 0 || t.state == "recording") {
            Spacer(Modifier.height(6.dp))
            Box(Modifier.fillMaxWidth().height(4.dp).clip(R4).background((if (active) C.onAccent else C.text3).copy(alpha = 0.25f))) {
                val f = if (t.state == "recording") 1f else if (t.length > 0) (pos / t.length).toFloat().coerceIn(0f, 1f) else 0f
                Box(Modifier.fillMaxWidth(f).fillMaxHeight().background(if (active) C.onAccent else C.text2))
            }
            Text(if (t.state == "recording") "%.1f s".format(pos) else "%.1f of %.1f s".format(pos, t.length),
                style = T.small.copy(color = if (active) C.onAccent.copy(alpha = 0.8f) else C.text3), modifier = Modifier.padding(top = 3.dp))
        }
    }
}

@Composable
private fun PadButton(text: String, enabled: Boolean, height: Dp, modifier: Modifier, onClick: () -> Unit) {
    Box(modifier.press(enabled, onClick = onClick).height(height).clip(R4).background(C.raised),
        contentAlignment = Alignment.Center) {
        Text(text, style = T.title.copy(color = if (enabled) C.text else C.text3))
    }
}

/** On the Gig screen: track 1's switch with Undo and Stop beside it; the title opens the whole looper. */
@Composable
fun LooperStrip(vm: PedalViewModel, height: Dp, titled: Boolean = true) {
    val k = vm.looperSelected
    val t = vm.looper.tracks.getOrElse(k) { LoopTrack() }
    if (titled) Row(Modifier.fillMaxWidth().clickable { vm.openPage("looper"); vm.loadLooper() }.padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text("Looper", style = T.heading)
            val playing = vm.looper.tracks.count { it.state == "playing" || it.state == "overdubbing" }
            Text(if (playing > 1) "$playing tracks playing" else if (playing == 1) "Playing" else if (vm.looper.anyLoop) "Stopped" else "Empty",
                style = T.small, maxLines = 1)
        }
        Icon(Icons.Outlined.ChevronRight, "Looper", tint = C.text3)
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        LoopPad(vm, k, height, Modifier.weight(2f))
        PadButton("Undo", t.undo, height, Modifier.weight(1f)) { vm.looperDo("undo", k) }
        PadButton("Stop", t.state == "playing" || t.state == "overdubbing" || t.state == "recording", height, Modifier.weight(1f)) {
            vm.looperDo(if (vm.looper.tracks.count { it.state == "playing" || it.state == "overdubbing" } > 1) "stopall" else "stop", k)
        }
    }
}

@Composable
fun LooperPage(vm: PedalViewModel, onBack: () -> Unit) {
    val l = vm.looper
    val ctx = LocalContext.current
    var confirmClear by remember { mutableStateOf(false) }
    val lifecycle = androidx.compose.ui.platform.LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(androidx.lifecycle.Lifecycle.State.RESUMED) { while (true) { vm.loadLooper(); delay(500) } }
    }
    Column(Modifier.fillMaxSize()) {
        Header("Looper", onBack = onBack) {
            GuideButton("Looper", "Three tracks that stay in time. Track 1 sets the loop; tracks 2 and 3 are whole multiples of it. Loops keep playing when you change presets.",
                "Start at the first note: a press arms the track and recording starts when you play, pick attack and all.",
                "Loops end on a whole bar: press late and the silence is cut, press early and the bar finishes. A bar shorter or longer puts it right if it guessed wrong.",
                "In time with the tempo: with the metronome or the band's drums playing, recording starts on their next one. Count in clicks a bar first.",
                "Off the tempo, the first loop can set it: delays, the metronome and the drums follow it.",
                "Record before the effects and the loops play through the preset: change presets and the loop changes sound with them.",
                "Saved loops stay on the pedal. Load one into an empty track to play over it, or share it to your phone.",
                "On a footswitch: hold for a second and a half to undo, three seconds to clear the track.")
        }
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            l.tracks.forEachIndexed { k, t ->
                TrackRow(vm, k, t)
                Hairline()
            }
            Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Btn("Play all", { vm.looperDo("playall", 0) }, Modifier.weight(1f), enabled = l.anyLoop)
                Btn("Stop all", { vm.looperDo("stopall", 0) }, Modifier.weight(1f), enabled = l.anyLoop)
                Btn("Clear all", { confirmClear = true }, Modifier.weight(1f), enabled = l.anyLoop)
            }
            if (l.running && l.sources == 0) Notice("The looper hears nothing from the preset", C.warn)
            if (confirmClear) Notice("Clear every track?", C.warn, "Clear all") { confirmClear = false; vm.looperDo("clearall", 0) }
            Text("Memory %d%% of %d s".format((l.memory * 100).toInt(), l.seconds), style = T.small, modifier = Modifier.padding(bottom = 8.dp))

            SectionHeader("Recording")
            ListRow("Start at the first note", trailing = { Toggle(l.autorec, { vm.setLooper(autorec = it) }) })
            if (l.autorec) LevelSlider("Threshold", l.threshold, -60f..-12f, "%.0f dB".format(l.threshold)) {
                vm.setLooper(threshold = (it / 2).toInt() * 2f)
            }
            ListRow("In time with the tempo", trailing = { Toggle(l.sync, { vm.setLooper(sync = it) }) })
            if (l.sync && !l.autorec) ListRow("Count in a bar", trailing = { Toggle(l.countIn, { vm.setLooper(countIn = it) }) })
            if (!l.sync) ListRow("First loop sets the tempo", value = if (l.foundTempo > 0) "%.1f bpm".format(l.foundTempo) else null,
                trailing = { Toggle(l.setTempo, { vm.setLooper(setTempo = it) }) })
            Text("Loop length", style = T.label, modifier = Modifier.padding(top = 12.dp, bottom = 8.dp))
            val lengths = listOf(0, 1, 2, 4, 8, 16)
            Segmented(listOf("Auto", "1", "2", "4", "8", "16"), lengths.indexOf(l.bars).coerceAtLeast(0), { vm.setLooper(bars = lengths[it]) })
            Text(if (l.bars == 0) "As many bars as you play. Press late and the silence is cut."
                else "Bars. With a count in, the metronome or the band's drums, recording ends by itself.",
                style = T.small, modifier = Modifier.padding(top = 6.dp, bottom = 4.dp))
            Text("Record", style = T.label, modifier = Modifier.padding(top = 12.dp, bottom = 8.dp))
            Segmented(listOf("After the effects", "Before the effects"), if (l.dry) 1 else 0, { vm.setLooper(dry = it == 1) })
            Text(when {
                l.dry != l.dryNow && l.anyLoop -> "Changes once the loops are cleared"
                l.dry -> "The loops play through the preset: change it and they change sound. They share it with your playing."
                else -> "The loops play back as recorded, sound and all."
            }, style = T.small, modifier = Modifier.padding(top = 6.dp, bottom = 4.dp))
            LevelSlider("Overdub fade", (1f - l.decay) * 100f, 0f..50f,
                if (l.decay >= 0.995f) "Off" else "%.0f%% each round".format((1f - l.decay) * 100)) { vm.setLooper(decay = 1f - (it.toInt() / 100f)) }

            SectionHeader("Saved loops")
            Row(Modifier.fillMaxWidth().padding(bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Btn("Save all tracks", { vm.saveLoop(java.text.SimpleDateFormat("'Loop' yyyy-MM-dd HH.mm.ss", java.util.Locale.US).format(java.util.Date())) },
                    Modifier.weight(1f), enabled = l.anyLoop)
            }
            if (l.loops.isEmpty()) Text("None", style = T.body2, modifier = Modifier.padding(bottom = 16.dp))
            l.loops.forEach { s ->
                var open by remember(s.name) { mutableStateOf(false) }
                ListRow(s.name, value = "%.1f MB".format(s.size / 1e6), chevron = true, onClick = { open = !open })
                if (open) Row(Modifier.fillMaxWidth().padding(bottom = 10.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    (0..2).forEach { k ->
                        Btn("Track ${k + 1}", { vm.loadLoop(s.name, k) }, Modifier.weight(1f), enabled = l.tracks.getOrNull(k)?.state == "empty")
                    }
                    Btn("Share", { vm.shareLoop(ctx, s.name) }, Modifier.weight(1f))
                    Btn("Delete", { vm.deleteLoop(s.name) }, Modifier.weight(1f))
                }
                Hairline()
            }
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun TrackRow(vm: PedalViewModel, k: Int, t: LoopTrack) {
    val has = t.length > 0 && t.state != "recording"
    Column(Modifier.fillMaxWidth().padding(vertical = 10.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            LoopPad(vm, k, 96.dp, Modifier.weight(2f))
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                PadButton("Undo", t.undo, 45.dp, Modifier.fillMaxWidth()) { vm.looperDo("undo", k) }
                PadButton("Redo", t.redo, 45.dp, Modifier.fillMaxWidth()) { vm.looperDo("redo", k) }
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                PadButton(if (t.state == "stopped") "Play" else "Stop", has, 45.dp, Modifier.fillMaxWidth()) {
                    vm.looperDo(if (t.state == "stopped") "play" else "stop", k)
                }
                PadButton("Clear", t.state != "empty", 45.dp, Modifier.fillMaxWidth()) { vm.looperDo("clear", k) }
            }
        }
        if (has) {
            Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Choice("Double length", false) { vm.looperDo("multiply", k) }
                Choice("Reverse", t.reverse) { vm.looperDo("reverse", k) }
                Choice("Half speed", t.half) { vm.looperDo("half", k) }
                Choice("Fade out", false) { vm.looperDo("fade", k) }
            }
            if (k == 0 && t.layers == 1) Row(Modifier.fillMaxWidth().padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Choice("A bar shorter", false) { vm.looperDo("shorter", k) }
                Choice("A bar longer", false) { vm.looperDo("longer", k) }
            }
            LevelSlider("Level", t.level * 100f, 0f..150f, "%.0f".format(t.level * 100)) { vm.setLooper(level = k to (it.toInt() / 100f)) }
        }
    }
}
