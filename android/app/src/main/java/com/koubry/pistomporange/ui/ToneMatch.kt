package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import androidx.lifecycle.repeatOnLifecycle
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.TmPart
import kotlinx.coroutines.delay

/** Tone match: a preset built to sound like the guitar in a song playing on the phone. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ToneMatchPage(vm: PedalViewModel, onBack: () -> Unit) {
    val t = vm.toneMatch
    val lifecycle = androidx.compose.ui.platform.LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(androidx.lifecycle.Lifecycle.State.RESUMED) { while (true) { vm.loadToneMatch(); delay(700) } }
    }
    Column(Modifier.fillMaxSize()) {
        Header("Tone match", onBack = onBack)
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            when {
                t.busy -> Busy(t.step, t.progress, t.elapsed, t.state)
                t.state == "error" -> {
                    Notice(t.error, C.warn)
                    Spacer(Modifier.height(12.dp))
                    Start(vm)
                }
                t.parts.isEmpty() -> Start(vm)
                else -> Results(vm)
            }
            if (!t.busy) Earlier(vm)
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun Start(vm: PedalViewModel) {
    val b = vm.btAudio
    Text("Play a song on your phone over Bluetooth. At a part where the guitar plays, press Listen and play along for eight seconds. " +
        "The pedal finds the guitars in the song and builds a preset for each, from its own amps, pedals and cabs.",
        style = T.body2, modifier = Modifier.padding(vertical = 8.dp))
    ListRow("Playing on the phone", value = when { b == null || !b.enabled -> "Play along is off"; b.device.isNotBlank() -> b.device; else -> "Nothing yet" })
    Hairline()
    ListRow("Guitar separation", detail = if (vm.toneMatch.separation) "On this pedal: the guitar is picked out of the mix"
        else "Not on this pedal: the guitar is found by where it sits in the mix")
    Hairline()
    Spacer(Modifier.height(12.dp))
    Btn("Listen", { vm.toneMatchDo("listen") }, Modifier.fillMaxWidth(), kind = Kind.Primary,
        enabled = b?.enabled == true)
    if (b?.enabled != true) Btn("Set up Play along", { vm.openPage("playalong") }, Modifier.padding(top = 6.dp).fillMaxWidth())
    Text("You don't have to play along, but playing along fits the match to your guitar. The sound stops for about a minute while the pedal builds.",
        style = T.small, modifier = Modifier.padding(top = 10.dp))
}

@Composable
private fun Busy(step: String, progress: Float, elapsed: Double, state: String) {
    Spacer(Modifier.height(16.dp))
    Text(step.ifBlank { "Working" }, style = T.heading)
    Spacer(Modifier.height(10.dp))
    Box(Modifier.fillMaxWidth().height(6.dp).clip(R4).background(C.raised)) {
        Box(Modifier.fillMaxWidth(progress.coerceIn(0.02f, 1f)).fillMaxHeight().background(C.accent))
    }
    Text(if (state == "listening") "Play along now, %.0f s left".format((8.0 - elapsed).coerceAtLeast(0.0)) else "%.0f s".format(elapsed),
        style = T.small, modifier = Modifier.padding(top = 6.dp))
    if (state == "separating" || state == "building")
        Text("The sound is off while the pedal works. It comes back on by itself.", style = T.body2, modifier = Modifier.padding(top = 12.dp))
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Results(vm: PedalViewModel) {
    val t = vm.toneMatch
    val song = listOf(t.artist, t.title).filter { it.isNotBlank() }.joinToString(" - ")
    if (song.isNotBlank()) Text(song, style = T.heading, modifier = Modifier.padding(top = 8.dp))
    if (t.player.isNotBlank()) Text("${t.player}'s rig: ${t.playerSound}", style = T.body2, modifier = Modifier.padding(top = 2.dp))
    if (!t.played) Text("Built with a stand-in guitar. Listen again and play along for a match that fits yours.", style = T.small,
        modifier = Modifier.padding(top = 6.dp))
    Text(if (t.parts.size > 1) "${t.parts.size} guitars in this part of the song. Pick the one you want:" else "The guitar in this part of the song:",
        style = T.body2, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
    t.parts.forEachIndexed { k, p -> PartCard(vm, k, p, k == t.part && (t.tried.isNotBlank())) }
    if (t.tried.isNotBlank()) {
        SectionHeader("Fine-tune")
        Text("Playing: ${t.tried}. Play the same part again and the pedal adds a matching EQ.", style = T.body2, modifier = Modifier.padding(bottom = 8.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Btn("Match the EQ", { vm.toneMatchDo("tune", part = t.part) }, Modifier.weight(1f))
            Btn("Save as new", { vm.toneMatchDo("save") }, Modifier.weight(1f))
        }
        Btn("See it on the board", { vm.go(com.koubry.pistomporange.Screen.Board) }, Modifier.padding(top = 6.dp).fillMaxWidth())
        if (t.tuned) {
            LevelSlider("EQ amount", t.amount.toFloat(), 0f..100f, "${t.amount}%") { vm.toneMatchDo("amount", value = it.toInt()) }
            val hints = buildList {
                if (t.tuneGain == "more") add("The song has more gain: turn the drive up a little")
                if (t.tuneGain == "less") add("The song has less gain: turn the drive down a little")
                if (t.tuneEcho == "add") add("The song has an echo: add a delay")
            }
            hints.forEach { Text(it, style = T.body2, modifier = Modifier.padding(top = 4.dp)) }
            Btn("Take the EQ out", { vm.toneMatchDo("remove_eq") }, Modifier.padding(top = 8.dp))
        }
    }
    if (t.tone3000.isNotEmpty()) {
        LaunchedEffect(t.tone3000) { vm.lookUpRig(t.tone3000) }
        SectionHeader("Captures of the real rig")
        if (vm.rigTones.isNotEmpty()) {
            // found on TONE3000 by themselves: one tap puts a capture on the pedal, then the build can use it
            Text("${t.player.ifBlank { "The player" }}'s gear on TONE3000. Get one and build again: it's tried as the amp.",
                style = T.body2, modifier = Modifier.padding(bottom = 4.dp))
            vm.rigTones.forEach { r ->
                val got = r.id in vm.rigGot
                ListRow(r.title, detail = listOf(com.koubry.pistomporange.gearLabel(r.gear), r.creator).filter { it.isNotBlank() }.joinToString(", "),
                    value = if (got) "On the pedal" else null,
                    trailing = if (got) null else { { SmallButton("Get it") { vm.getRigTone(r) } } })
                Hairline()
            }
            if (vm.rigGot.isNotEmpty() && t.again)
                Btn("Build again with it", { vm.toneMatchDo("again") }, Modifier.padding(top = 10.dp).fillMaxWidth(), kind = Kind.Primary)
        } else {
            Text(if (vm.rigLooking) "Looking on TONE3000…" else
                "Look for ${t.player.ifBlank { "the player" }}'s amp on TONE3000. A capture you add is tried the next time you listen.",
                style = T.body2, modifier = Modifier.padding(bottom = 8.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                t.tone3000.forEach { w -> Choice(w, false) { vm.searchTone3000(w) } }
            }
        }
    }
    Spacer(Modifier.height(16.dp))
    // this listen stays kept (under Earlier listens): listening again loses nothing
    Btn("Listen to another part", { vm.toneMatchDo("listen") }, Modifier.fillMaxWidth())
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PartCard(vm: PedalViewModel, k: Int, p: TmPart, playing: Boolean) {
    Column(Modifier.fillMaxWidth().padding(vertical = 6.dp).clip(R4).background(if (playing) C.raised else C.cell).padding(12.dp)) {
        Text(p.name.replaceFirstChar { it.uppercase() }, style = T.title)
        Text(p.sounds.replaceFirstChar { it.uppercase() }, style = T.body2, modifier = Modifier.padding(top = 2.dp))
        p.built?.let { b ->
            Text("Built: ${b.sounds}", style = T.body, modifier = Modifier.padding(top = 8.dp))
            Text("${b.match}% match", style = T.small)
            // hear it first: it plays without being saved; Use this keeps it as a preset
            val trying = vm.toneMatch.trying == k
            Btn(if (trying) "Playing now, not saved" else "Try it", { vm.toneMatchDo("try_built", part = k) },
                Modifier.padding(top = 8.dp).fillMaxWidth(), enabled = !trying)
            val saved = vm.tmUsed[vm.toneMatch.listen + ":" + k]
            if (saved != null) Btn("Saved as $saved", {}, Modifier.padding(top = 6.dp).fillMaxWidth(), enabled = false)
            else Btn("Use this", { vm.toneMatchDo("use", part = k) }, Modifier.padding(top = 6.dp).fillMaxWidth(), kind = Kind.Primary)
        } ?: Text("Couldn't build this one.", style = T.small, modifier = Modifier.padding(top = 6.dp))
        if (p.presets.isNotEmpty()) {
            Text("Or a preset you have:", style = T.small, modifier = Modifier.padding(top = 10.dp, bottom = 4.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                p.presets.take(3).forEach { q -> Choice("${q.name} ${q.match}%", false) { vm.toneMatchDo("try", part = k, preset = q.name) } }
            }
        }
    }
}

/** The last listens kept on the pedal: tap one to see its guitars and built tones again, without listening again. */
@Composable
private fun Earlier(vm: PedalViewModel) {
    val others = vm.toneMatch.history.filter { !it.current || vm.toneMatch.parts.isEmpty() }
    if (others.isEmpty()) return
    SectionHeader("Earlier listens")
    val fmt = remember { java.text.SimpleDateFormat("EEE d MMM, HH:mm", java.util.Locale.getDefault()) }
    others.forEach { h ->
        ListRow(h.name, detail = fmt.format(java.util.Date(h.at * 1000)) + ", " + if (h.guitars == 1) "1 guitar" else "${h.guitars} guitars",
            chevron = true, onClick = { vm.toneMatchDo("open", id = h.id) })
        Hairline()
    }
}
