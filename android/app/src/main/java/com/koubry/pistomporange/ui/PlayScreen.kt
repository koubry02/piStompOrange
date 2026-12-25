package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.width
import androidx.compose.ui.graphics.Color
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Groups
import androidx.compose.material.icons.outlined.Hearing
import androidx.compose.material.icons.outlined.Loop
import androidx.compose.material.icons.outlined.PhoneAndroid
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.koubry.pistomporange.Link
import com.koubry.pistomporange.PedalViewModel

/**
 * Play: the things you play with rather than set up. The band, the looper, music from the phone and a tone from a
 * song, each a big tile that says what it is doing right now (lit while it runs), then the band's and the looper's
 * own pads, so you can start without leaving the tab. Tuner and tap tempo close it off.
 */
@Composable
fun PlayScreen(vm: PedalViewModel) {
    val wide = LocalWide.current && !LocalShort.current
    val short = LocalShort.current                    // a phone on its side: four low tiles, the pads in view
    val pad = if (wide) 24.dp else 12.dp
    val wifi = vm.linkState == Link.Wifi
    val j = vm.jam
    val l = vm.looper
    val b = vm.btAudio
    val tm = vm.toneMatch
    val loopsPlaying = l.tracks.count { it.state == "playing" || it.state == "overdubbing" }
    val recording = l.tracks.any { it.state == "recording" }

    val tiles = listOf(
        Tile("Band", Icons.Outlined.Groups, j.playing,
            when {
                !j.available -> "Comes with the next pedal update"
                j.soloing -> "Keeping the changes under your solo"
                j.playing && j.key.isNotBlank() -> "In ${j.key}, ${if (j.part == "chorus") "chorus" else "verse"}"
                j.playing -> "Playing ${j.styleName.ifBlank { "along" }}"
                else -> "Drums and bass that follow you"
            }, live = if (j.playing) { ink -> BeatLights(vm, ink) } else null) { vm.openPage("jam"); vm.loadJam() },
        Tile("Looper", Icons.Outlined.Loop, recording || loopsPlaying > 0,
            when {
                recording -> "Recording"
                loopsPlaying > 1 -> "$loopsPlaying tracks playing"
                loopsPlaying == 1 -> "Playing"
                l.anyLoop -> "Stopped, loop kept"
                l.autorec -> "Starts at your first note"
                else -> "Three tracks, overdubs, undo"
            }, live = if (loopsPlaying > 0) { ink -> LoopRound(vm, ink) } else null) { vm.openPage("looper"); vm.loadLooper() },
        Tile("Play along", Icons.Outlined.PhoneAndroid, b?.playing == true,
            when {
                b == null -> "Music from your phone"
                !b.enabled -> "Off"
                b.problem.isNotBlank() -> b.problem
                b.device.isNotBlank() -> b.device
                else -> "Music from your phone, over Bluetooth"
            }) { vm.openPage("playalong") },
        Tile("Tone match", Icons.Outlined.Hearing, tm.busy,
            when {
                tm.busy -> tm.step.ifBlank { "Working" }
                tm.state == "error" -> "The last try didn't work"
                tm.state == "ready" && tm.title.isNotBlank() -> "Ready: ${tm.title}"
                tm.state == "ready" -> "Your presets are ready"
                else -> "A preset from the guitar in a song"
            }, live = if (tm.busy) { ink -> Bar(tm.progress, ink) } else null) { vm.openPage("tonematch"); vm.loadToneMatch() },
    )

    Column(Modifier.fillMaxSize()) {
        Header("Play")
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = pad)) {
            if (!wifi) {
                Text("These need the pedal on Wi-Fi.", style = T.body2, modifier = Modifier.padding(bottom = 8.dp))
            }
            val cols = if (LocalWide.current) 4 else 2
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                tiles.chunked(cols).forEach { row ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        row.forEach { t -> FeatureTile(t, if (short) 104.dp else if (wide) 220.dp else 132.dp, wifi, Modifier.weight(1f)) }
                    }
                }
            }
            if (wifi) {
                // The band's and the looper's own pads (their tiles above open the full pages)
                val h = if (wide) 140.dp else 84.dp
                Spacer(Modifier.height(if (short) 8.dp else 20.dp))
                JamStrip(vm, h, titled = false)
                Spacer(Modifier.height(6.dp))
                LooperStrip(vm, h, titled = false)
                Spacer(Modifier.height(6.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    TapPad(vm, h, Modifier.weight(1f), onHold = { vm.tempoOpen = true })
                    BigSwitch("Click", "Metronome", vm.metronome.on, C.accent, Modifier.weight(1f), h) { vm.setMetronome(on = !vm.metronome.on) }
                    Box(Modifier.weight(1f).press { vm.openTuner(true) }.height(h).clip(R4).background(C.raised),
                        contentAlignment = Alignment.Center) { Text("Tuner", style = T.title) }
                }
                if (vm.tempoOpen) TempoSheet(vm)
            }
            Spacer(Modifier.height(24.dp))
        }
    }
}

private data class Tile(val name: String, val icon: ImageVector, val on: Boolean, val line: String,
                        val live: (@Composable (Color) -> Unit)? = null, val open: () -> Unit)

/** A big entry tile: dark when idle, lit in the accent while it runs (on is lit, off is dim). */
@Composable
private fun FeatureTile(t: Tile, height: Dp, enabled: Boolean, modifier: Modifier) {
    val haptics = LocalHapticFeedback.current
    val fg = if (t.on) C.onAccent else C.text
    val sub = if (t.on) C.onAccent.copy(alpha = 0.75f) else C.text2
    Column(modifier.press(enabled) { haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove); t.open() }
        .height(height).clip(R4).background(if (t.on) C.accent else C.raised)
        .padding(14.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(t.icon, null, tint = if (enabled) fg else C.text3, modifier = Modifier.size(28.dp))
            Spacer(Modifier.width(12.dp))
            // what it is doing, drawn live: the band's beat, the loop going round, the build's progress
            if (t.live != null && enabled) Box(Modifier.weight(1f)) { t.live.invoke(fg) }
        }
        Spacer(Modifier.weight(1f))
        Text(t.name, style = T.heading.copy(fontSize = 22.sp, color = if (enabled) fg else C.text3), maxLines = 1)
        Text(t.line, style = T.small.copy(color = if (enabled) sub else C.text3), maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
}

/** "Presets  Tones" as the title of both screens: the one you're on in white, the other dim and a tap away. */
@Composable
fun LibraryTitle(vm: PedalViewModel, presets: Boolean, modifier: Modifier = Modifier) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically) {
        TitleTab("Presets", presets) { if (!presets) vm.go(com.koubry.pistomporange.Screen.Presets) }
        Spacer(Modifier.size(16.dp))
        TitleTab("Tones", !presets) { if (presets) vm.go(com.koubry.pistomporange.Screen.Amps) }
    }
}

@Composable
private fun TitleTab(text: String, on: Boolean, onClick: () -> Unit) {
    Text(text, style = T.title.copy(color = if (on) C.text else C.text3), maxLines = 1,
        modifier = Modifier.clip(R4).clickable(enabled = !on, onClick = onClick).padding(vertical = 6.dp))
}

/** The band's beats in the bar, the one playing now lit. */
@Composable
private fun BeatLights(vm: PedalViewModel, ink: Color) {
    val j = vm.jam
    val beats = j.styles.getOrNull(j.style)?.beats ?: 4
    val beat = liveBeat(vm, j, beats)
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        (1..beats).forEach { b ->
            Box(Modifier.weight(1f).height(6.dp).clip(R4).background(if (b == beat) ink else ink.copy(alpha = 0.25f)))
        }
    }
}

/** How far round the playing loop is. */
@Composable
private fun LoopRound(vm: PedalViewModel, ink: Color) {
    val t = vm.looper.tracks.firstOrNull { it.state == "playing" || it.state == "overdubbing" } ?: return
    val pos = livePosition(vm, t)
    Bar(if (t.length > 0) (pos / t.length).toFloat() else 0f, ink)
}

@Composable
private fun Bar(f: Float, ink: Color) {
    Box(Modifier.fillMaxWidth().height(6.dp).clip(R4).background(ink.copy(alpha = 0.25f))) {
        Box(Modifier.fillMaxWidth(f.coerceIn(0f, 1f)).fillMaxHeight().background(ink))
    }
}
