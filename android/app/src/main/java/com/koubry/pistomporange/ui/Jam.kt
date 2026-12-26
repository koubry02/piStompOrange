package com.koubry.pistomporange.ui

import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.background
import androidx.compose.animation.core.tween
import androidx.compose.animation.animateColorAsState
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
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
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.repeatOnLifecycle
import com.koubry.pistomporange.JamState
import com.koubry.pistomporange.PedalViewModel
import kotlinx.coroutines.delay

/** What the band is doing, in a bandleader's words. */
internal fun jamWord(j: JamState) = when (j.state) {
    "waiting" -> "Play to start"
    "intro" -> "Count in"
    "playing" -> if (j.part == "chorus") "Chorus" else "Verse"
    "ending" -> "Ending"
    else -> "Start"
}

/** The beat now: the last reading moved on by the time since (the beat lights keep time between reads). */
@Composable
internal fun liveBeat(vm: PedalViewModel, j: JamState, beats: Int): Int {
    var now by remember { mutableLongStateOf(vm.uiClock()) }
    LaunchedEffect(j.state) { while (j.playing) { delay(30); now = vm.uiClock() } }
    if (!j.playing || j.bpm <= 0) return 0
    val moved = ((now - vm.jamAt).coerceAtLeast(0) / 1000.0 * j.bpm / 60.0).toInt()
    return (j.beat - 1 + moved) % beats + 1
}

/** The band's big switch: start (or wait for the player), stop at the end of the bar; the beat lights along its foot. */
@Composable
fun JamPad(vm: PedalViewModel, height: Dp, modifier: Modifier = Modifier) {
    val j = vm.jam
    val haptics = LocalHapticFeedback.current
    val beats = j.styles.getOrNull(j.style)?.beats ?: 4
    val beat = liveBeat(vm, j, beats)
    val active = j.state != "stopped"
    val color = when (j.state) { "waiting" -> C.warn; "playing", "intro" -> C.ok; "ending" -> C.raised; else -> C.cell }
    // the switch's colour eases from one state to the next instead of jumping
    val bg by animateColorAsState(color, tween(180), label = "band")
    Column(modifier.press(j.available) { haptics.performHapticFeedback(HapticFeedbackType.LongPress); vm.jamDo("startstop") }
        .height(height).clip(R4).background(bg)
        .padding(horizontal = 12.dp, vertical = 10.dp)) {
        // a short pad (a phone) puts the tempo up by the style's name, so nothing is cut off at the bottom
        val compact = height < 100.dp
        val info = if (j.state == "stopped") (if (j.followTempo) "Starts when you play" else "%.0f bpm".format(j.bpm))
            else "%.0f bpm".format(j.bpm) + (if (j.chord.isNotBlank() && j.followChords) "  ${j.chord}" else "")
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(j.styleName.ifBlank { "Band" }, style = T.label.copy(color = if (active) C.onAccent.copy(alpha = 0.7f) else C.text3),
                maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            if (compact) Text(info, style = T.small.copy(color = if (active) C.onAccent.copy(alpha = 0.8f) else C.text3), maxLines = 1)
        }
        Spacer(Modifier.weight(1f))
        Text(if (!j.available) "No drum kits" else jamWord(j),
            style = T.heading.copy(fontSize = if (height >= 110.dp) 24.sp else 20.sp, color = if (active) C.onAccent else C.text2), maxLines = 1)
        Spacer(Modifier.height(6.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            (1..beats).forEach { b ->
                Box(Modifier.weight(1f).height(4.dp).clip(R4).background(
                    if (active && b == beat) C.onAccent else (if (active) C.onAccent else C.text3).copy(alpha = 0.25f)))
            }
        }
        if (!compact) Text(info, style = T.small.copy(color = if (active) C.onAccent.copy(alpha = 0.8f) else C.text3),
            modifier = Modifier.padding(top = 3.dp), maxLines = 1)
    }
}

@Composable
private fun JamButton(text: String, enabled: Boolean, height: Dp, modifier: Modifier, on: Boolean = false, onClick: () -> Unit) {
    Box(modifier.press(enabled, onClick = onClick).height(height).clip(R4).background(if (on) C.accent else C.raised),
        contentAlignment = Alignment.Center) {
        Text(text, style = T.title.copy(color = if (on) C.onAccent else if (enabled) C.text else C.text3))
    }
}

/** On the Gig screen: the band's switch, a fill and verse or chorus; the title opens the whole page. */
@Composable
fun JamStrip(vm: PedalViewModel, height: Dp, titled: Boolean = true) {
    val j = vm.jam
    if (titled) Row(Modifier.fillMaxWidth().clickable { vm.openPage("jam"); vm.loadJam() }.padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text("Band", style = T.heading)
            Text(when {
                !j.available -> "Needs an update"
                j.soloing -> "Solo, keeping the changes"
                j.playing && j.key.isNotBlank() && j.followChords -> "${j.styles.getOrNull(j.style)?.name ?: ""}, ${j.key}".trimStart(',', ' ')
                else -> j.styles.getOrNull(j.style)?.name ?: ""
            }, style = T.small, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        Icon(Icons.Outlined.ChevronRight, "Band", tint = C.text3)
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        JamPad(vm, height, Modifier.weight(2f))
        JamButton("Fill", j.state == "playing", height, Modifier.weight(1f)) { vm.jamDo("fill") }
        JamButton(if (j.part == "chorus") "Verse" else "Chorus", j.state == "playing", height, Modifier.weight(1f)) { vm.jamDo("toggle") }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun JamPage(vm: PedalViewModel, onBack: () -> Unit) {
    val j = vm.jam
    val lifecycle = androidx.compose.ui.platform.LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(androidx.lifecycle.Lifecycle.State.RESUMED) { while (true) { vm.loadJam(); delay(400) } }
    }
    Column(Modifier.fillMaxSize()) {
        Header("Band", onBack = onBack) {
            GuideButton("Band", "A drummer and a bass player that follow your tempo, your chords and how hard you play, and keep the changes going under a solo.",
                "Start when I play: a press makes the band wait; it listens, then comes in on the one once it has your tempo, and the pedal's tempo follows it (delays and the looper too). The style you pick tells it roughly how fast to expect.",
                "Half time, Double time: when the band took half or twice your beat, one press puts it right.",
                "Follow my chords: the bass plays the chord you play; under a solo it keeps the progression it heard.",
                "Follow how hard I play: dig in and the band goes to the chorus groove, play softly and it comes back down.",
                "Stop when I stop: the band plays a fill and ends with you. A bar's rest doesn't stop it; a last chord on the one, left to ring, does. Ending: a fill and the style's last bar, one big hit on the one, or a fade over two bars; End plays it too. Count in: a bar of sticks first.",
                "Human players: the drummer learned from ten drummers' playing (ghost notes, accents, never the same bar twice); the bass player from the bass lines of 12,000 songs (it settles into a groove close to the style's and varies it at the end of a phrase). Off plays the grooves as written.",
                "A footswitch can start and stop the band, play a fill or switch verse and chorus: Settings, Foot controllers.")
        }
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            if (!j.available) Notice("Drum kits come with the next update", C.warn, "Update") { vm.openPage("updates") }
            Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                JamPad(vm, 110.dp, Modifier.weight(2f))
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    JamButton("Fill", j.state == "playing", 52.dp, Modifier.fillMaxWidth()) { vm.jamDo("fill") }
                    JamButton(if (j.part == "chorus") "Verse" else "Chorus", j.state == "playing", 52.dp, Modifier.fillMaxWidth()) { vm.jamDo("toggle") }
                }
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    JamButton("End", j.state == "playing", 52.dp, Modifier.fillMaxWidth()) { vm.jamDo("stop") }
                    JamButton("Stop", j.state != "stopped", 52.dp, Modifier.fillMaxWidth()) { vm.jamDo("stopnow") }
                }
            }
            if (j.playing && (j.followChords || j.soloing)) {
                val hears = buildList {
                    if (j.chord.isNotBlank()) add("Chord ${j.chord}")
                    if (j.key.isNotBlank()) add("key of ${j.key}")
                    if (j.cycle > 0) add(if (j.cycle == 1) "one chord" else "${j.cycle}-bar progression")
                }
                if (hears.isNotEmpty()) Text(hears.joinToString(", ") + (if (j.soloing) ", solo" else ""),
                    style = T.body2, modifier = Modifier.padding(bottom = 8.dp))
            }

            SectionHeader("Style")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                j.styles.forEachIndexed { i, s -> Choice(s.name, j.style == i) { vm.setJam(style = i) } }
            }
            if (!j.followTempo) LevelSlider("Tempo", vm.bpm.toFloat(), 40f..240f, "%.0f bpm".format(vm.bpm)) { vm.setTempo(it.toInt().toDouble()) }
            else if (!j.playing) ListRow("Tempo", value = "From your playing")
            else ListRow("Tempo", detail = "%.0f bpm".format(j.bpm), trailing = {
                // the band took half or double your beat: one press puts it right
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Choice("Half time", false) { vm.jamDo("half") }
                    Choice("Double time", false) { vm.jamDo("double") }
                }
            })

            SectionHeader("Drums")
            val kitNow = if (j.kit >= 0) j.kit else j.styles.getOrNull(j.style)?.kit ?: 0
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                j.kits.forEachIndexed { i, k -> Choice(k, kitNow == i) { vm.setJam(kit = i) } }
            }
            LevelSlider("Drums level", j.drums * 100f, 0f..150f, "%.0f".format(j.drums * 100)) { vm.setJam(drums = it.toInt() / 100f) }

            SectionHeader("Bass")
            val bassNow = if (j.bass >= 0) j.bass else j.styles.getOrNull(j.style)?.bass ?: 0
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                j.basses.forEachIndexed { i, b -> Choice(b, bassNow == i) { vm.setJam(bass = i) } }
            }
            LevelSlider("Bass level", j.bassLevel * 100f, 0f..150f, if (j.bassLevel <= 0f) "Off" else "%.0f".format(j.bassLevel * 100)) {
                vm.setJam(bassLevel = it.toInt() / 100f)
            }

            SectionHeader("Following you")
            ListRow("Start when I play", trailing = { Toggle(j.followTempo, { vm.setJam(followTempo = it) }) })
            ListRow("Follow my chords", trailing = { Toggle(j.followChords, { vm.setJam(followChords = it) }) })
            ListRow("Follow how hard I play", trailing = { Toggle(j.followDynamics, { vm.setJam(followDynamics = it) }) })
            ListRow("Stop when I stop", trailing = { Toggle(j.stopWithMe, { vm.setJam(stopWithMe = it) }) })
            Text("Ending", style = T.body, modifier = Modifier.padding(top = 6.dp, bottom = 6.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("Fill and end", "One hit", "Fade out").forEachIndexed { i, label -> Choice(label, j.ending == i) { vm.setJam(ending = i) } }
            }
            ListRow("Count in", trailing = { Toggle(j.countIn, { vm.setJam(countIn = it) }) })
            if (j.hasDrummer) ListRow("Human players", trailing = { Toggle(j.drummer, { vm.setJam(drummer = it) }) })
            Spacer(Modifier.height(24.dp))
        }
    }
}
