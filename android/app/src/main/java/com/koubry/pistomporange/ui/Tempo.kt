package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Remove
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.koubry.pistomporange.PedalViewModel

/**
 * Tempo and metronome in one place, like the TEMPO menu on hardware: the BPM, a big tap pad,
 * and the click (on/off, level, beats per bar, accent, sound). Delays set to sync follow this tempo.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TempoSheet(vm: PedalViewModel) {
    var typing by remember { mutableStateOf(false) }
    val m = vm.metronome
    LaunchedEffect(Unit) { vm.loadMetronome() }
    ModalBottomSheet(onDismissRequest = { vm.tempoOpen = false }, containerColor = C.cell,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).navigationBarsPadding().padding(bottom = 16.dp)) {
            Text("Tempo", style = T.title)
            Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                IconBtn(Icons.Outlined.Remove, "Slower", { vm.setTempo(Math.round(vm.bpm) - 1.0) }, tint = C.text)
                Text("%.0f".format(vm.bpm), style = T.hero.copy(fontSize = 64.sp, lineHeight = 66.sp), textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                    modifier = Modifier.weight(1f).pointerInput(Unit) { detectTapGestures(onTap = { typing = true }) })
                IconBtn(Icons.Outlined.Add, "Faster", { vm.setTempo(Math.round(vm.bpm) + 1.0) }, tint = C.text)
            }
            Text("BPM. Tap the number to type one.", style = T.small, modifier = Modifier.align(Alignment.CenterHorizontally))
            Spacer(Modifier.height(12.dp))
            TapPad(vm, 120.dp)
            SectionHeader("Metronome")
            ListRow("Click", detail = "Plays on the pedal's outputs, in time with this tempo",
                trailing = { Toggle(m.on, { vm.setMetronome(on = it) }) })
            Hairline()
            LevelSlider("Volume", m.volume.toFloat(), 0f..100f, "${m.volume}") { vm.setMetronome(volume = it.toInt()) }
            Text("Beats per bar", style = T.label, modifier = Modifier.padding(top = 8.dp, bottom = 8.dp))
            val beats = listOf(2, 3, 4, 5, 6, 7)
            Segmented(beats.map { "$it" }, beats.indexOf(m.beats).coerceAtLeast(0), { vm.setMetronome(beats = beats[it]) })
            ListRow("Accent the first beat", trailing = { Toggle(m.accent, { vm.setMetronome(accent = it) }) })
            Text("Sound", style = T.label, modifier = Modifier.padding(top = 4.dp, bottom = 8.dp))
            val sounds = listOf("click", "beep", "stick")
            Segmented(listOf("Click", "Beep", "Stick"), sounds.indexOf(m.sound).coerceAtLeast(0), { vm.setMetronome(sound = sounds[it]) })
            Spacer(Modifier.height(8.dp))
        }
    }
    if (typing) NameDialog("Tempo in BPM", "%.0f".format(vm.bpm), "Set", keyboard = KeyboardType.Number, onDismiss = { typing = false }) { t ->
        t.trim().toDoubleOrNull()?.let { vm.setTempo(it) }
    }
}

/** Big tap-tempo pad: tap in time, two taps set it, four make it steady. */
@Composable
fun TapPad(vm: PedalViewModel, height: Dp, modifier: Modifier = Modifier, onHold: (() -> Unit)? = null) {
    val haptics = LocalHapticFeedback.current
    Box(modifier.fillMaxWidth().height(height).clip(R4).background(C.raised)
        .pointerInput(onHold) {
            // Counts when the finger lands, not when it lifts: that's when you hit the beat.
            detectTapGestures(onPress = { haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove); vm.tapTempo() },
                onLongPress = onHold?.let { h -> { _ -> h() } })
        }, contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
            Text("Tap", style = T.title)
            if (onHold != null) Text("%.0f BPM".format(vm.bpm), style = T.small)
        }
    }
}
