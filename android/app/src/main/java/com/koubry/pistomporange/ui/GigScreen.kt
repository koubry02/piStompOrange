package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ChevronLeft
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material3.Icon
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.koubry.pistomporange.Link
import com.koubry.pistomporange.PedalViewModel
import com.koubry.pistomporange.Screen

/**
 * Gig view: everything you'd stomp on, nothing you'd tweak. Big targets, readable at arm's length.
 * Active scene and stomps that are on are filled solid, the rest stay dark, like lit and unlit switches.
 */
@Composable
fun GigScreen(vm: PedalViewModel) {
    val wide = LocalWide.current && !LocalShort.current
    val ble = vm.linkState == Link.Bluetooth
    val pad = if (wide) 24.dp else 12.dp
    val cols = if (wide) 4 else 2
    val scenes = vm.scenes.take(8)
    val stomps = vm.blocks.filter { it.category !in setOf("amp", "nam", "cab", "split", "mixer") }.take(8)
    BoxWithConstraints(Modifier.fillMaxSize()) {
    // The pads share the height that's left, so on a tablet they grow into big targets instead of leaving the
    // bottom of the screen empty; on a small screen they keep a usable minimum and the page scrolls.
    val rows = (scenes.size + cols - 1) / cols + (stomps.size + cols - 1) / cols + 1
    val play = vm.btAudio?.enabled == true
    val fixed = 124f + (if (scenes.isNotEmpty()) 36f else 0f) + (if (stomps.isNotEmpty()) 36f else 0f) + 16f + 24f +
        (if (play) 16f + 44f + 52f else 0f) + 6f * rows
    val padH = ((maxHeight.value - fixed) / rows).coerceIn(if (wide) 96f else 84f, if (wide) 200f else 120f).dp
    Column(Modifier.fillMaxSize().padding(horizontal = pad).verticalScroll(rememberScrollState())) {
        PresetSwitcher(vm)
        if (vm.pedalQuiet && !vm.demo) Notice("The pedal isn't answering. The app keeps trying.", C.bad)
        vm.backTo?.let { p -> BackToPrevious(vm, p, Modifier.align(Alignment.CenterHorizontally).padding(bottom = 6.dp)) }
        if (vm.tempoOpen) TempoSheet(vm)
        if (ble) {
            Text("Stage mode: the pedal's Wi-Fi is off. Presets switch over Bluetooth. Stomps and scenes need Wi-Fi.",
                style = T.body2, modifier = Modifier.padding(vertical = 8.dp))
            Grid(vm.presetsOf(vm.activeSetlist).map { p -> @Composable { m: Modifier ->
                BigSwitch(p.title, "%02d".format(p.i + 1), p.i == vm.currentIndex, C.accent, m, 80.dp) { vm.loadPreset(p) }
            } }, if (wide) 4 else 2)
            return@Column
        }
        if (scenes.isNotEmpty()) {
            GroupTitle("Scenes")
            Grid(scenes.mapIndexed { i, s -> @Composable { m: Modifier ->
                BigSwitch(s.name, "", vm.currentScene == s.name, C.accent, m, padH, letter = ('A' + i).toString()) { vm.loadScene(s) }
            } }, cols)
        }
        if (stomps.isNotEmpty()) {
            GroupTitle("Stomps")
            Grid(stomps.map { b -> @Composable { m: Modifier ->
                BigSwitch(b.name, C.categoryName(b.category), !b.bypassed, C.category(b.category), m, padH, icon = C.icon(b.category)) { vm.setBypass(b.id, !b.bypassed) }
            } }, cols)
        }
        Spacer(Modifier.height(16.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            // Tap in time; hold for the tempo and metronome settings.
            TapPad(vm, padH, Modifier.weight(1f), onHold = { vm.tempoOpen = true })
            BigSwitch("Click", "Metronome", vm.metronome.on, C.accent, Modifier.weight(1f), padH) { vm.setMetronome(on = !vm.metronome.on) }
            Box(Modifier.weight(1f).press { vm.openTuner(true) }.height(padH).clip(R4).background(C.raised), contentAlignment = Alignment.Center) {
                Text("Tuner", style = T.title)
            }
        }
        Spacer(Modifier.height(16.dp))
        LooperStrip(vm, padH)
        Spacer(Modifier.height(16.dp))
        JamStrip(vm, padH)
        vm.btAudio?.let { b ->
            if (b.enabled) {
                Spacer(Modifier.height(16.dp))
                Row(Modifier.fillMaxWidth().clickable { vm.openPage("playalong") }.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Play along", style = T.heading)
                        Text(b.device.ifBlank { "Nothing playing" }, style = T.small, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    Icon(Icons.Outlined.ChevronRight, "Play along settings", tint = C.text3)
                }
                LevelSlider("Volume", b.volume.toFloat(), 0f..100f, "${b.volume}") { vm.setBtAudio(volume = it.toInt()) }
            }
        }
        Spacer(Modifier.height(24.dp))
    }
    }
}

/** Preset number and name between big previous/next buttons. */
@Composable
private fun PresetSwitcher(vm: PedalViewModel) {
    val haptics = LocalHapticFeedback.current
    Row(Modifier.fillMaxWidth().padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        StepButton(Icons.Outlined.ChevronLeft, "Previous preset") { haptics.performHapticFeedback(HapticFeedbackType.LongPress); vm.command("prev", quiet = true) }
        // Tap the name for the full preset list.
        Column(Modifier.weight(1f).clip(R4).clickable { vm.go(Screen.Presets) }.padding(horizontal = 12.dp, vertical = 4.dp),
            horizontalAlignment = Alignment.CenterHorizontally) {
            if (vm.currentIndex >= 0) Text("%02d".format(vm.currentIndex + 1), style = T.heading.copy(fontSize = 24.sp, color = C.accent))
            Text(vm.status.board.ifBlank { "No preset" }, style = T.hero.copy(fontSize = 42.sp, lineHeight = 44.sp), maxLines = 2,
                overflow = TextOverflow.Ellipsis, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        }
        StepButton(Icons.Outlined.ChevronRight, "Next preset") { haptics.performHapticFeedback(HapticFeedbackType.LongPress); vm.command("next", quiet = true) }
    }
}

@Composable
private fun StepButton(icon: androidx.compose.ui.graphics.vector.ImageVector, label: String, onClick: () -> Unit) {
    Box(Modifier.press(onClick = onClick).size(width = 64.dp, height = 88.dp).clip(R4).background(C.raised), contentAlignment = Alignment.Center) {
        Icon(icon, label, tint = C.text, modifier = Modifier.size(36.dp))
    }
}

@Composable
private fun GroupTitle(text: String) = Text(text, style = T.label, modifier = Modifier.padding(top = 14.dp, bottom = 6.dp))

@Composable
private fun Grid(cells: List<@Composable (Modifier) -> Unit>, cols: Int) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        cells.chunked(cols).forEach { row ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                row.forEach { it(Modifier.weight(1f)) }
                repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
            }
        }
    }
}

/**
 * A footswitch on screen, after the hardware: on = filled with its colour and dark text, off = dark with grey text.
 * [letter] (a scene's A to D) sits large in the corner like a switch's label; [icon] (an effect's) sits in a small frame
 * in its colour, struck through while the effect is off, so on and off read at a glance from the back of a stage.
 */
@Composable
fun BigSwitch(title: String, tag: String, on: Boolean, color: Color, modifier: Modifier, height: Dp,
              icon: ImageVector? = null, letter: String? = null, onClick: () -> Unit) {
    val haptics = LocalHapticFeedback.current
    val ink = if (on) C.onAccent else C.text2
    Column(modifier.press { haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove); onClick() }
        .height(height).clip(R4).background(if (on) color else C.cell)
        .padding(horizontal = 12.dp, vertical = 10.dp)) {
        Row(verticalAlignment = Alignment.Top) {
            if (icon != null) {
                Box(Modifier.size(34.dp).clip(R4).background(Color.Black.copy(alpha = if (on) 0.85f else 1f))
                    .border(1.5.dp, if (on) Color.Black else color.copy(alpha = 0.5f), R4)
                    .drawWithContent {
                        drawContent()
                        if (!on) drawLine(C.text3, Offset(-4.dp.toPx(), size.height / 2), Offset(size.width + 4.dp.toPx(), size.height / 2), 1.5.dp.toPx())
                    }, contentAlignment = Alignment.Center) {
                    Icon(icon, null, tint = if (on) color else C.text3, modifier = Modifier.size(20.dp))
                }
                Spacer(Modifier.width(8.dp))
            }
            Text(tag, style = T.label.copy(color = if (on) C.onAccent.copy(alpha = 0.7f) else C.text3), maxLines = 1,
                modifier = Modifier.weight(1f).padding(top = if (icon != null) 8.dp else 0.dp))
            if (letter != null) Text(letter, style = T.hero.copy(fontSize = if (height >= 120.dp) 36.sp else 28.sp, lineHeight = 36.sp,
                color = if (on) C.onAccent.copy(alpha = 0.55f) else C.text3))
        }
        Spacer(Modifier.weight(1f))
        Text(title, style = T.heading.copy(fontSize = if (height >= 130.dp) 26.sp else 20.sp, color = ink), maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
fun LevelSlider(label: String, value: Float, range: ClosedFloatingPointRange<Float>, text: String, onChange: (Float) -> Unit) {
    Row(Modifier.fillMaxWidth().height(52.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, style = T.label, modifier = Modifier.width(72.dp))
        Slider(value, onChange, Modifier.weight(1f), valueRange = range,
            colors = SliderDefaults.colors(thumbColor = C.text, activeTrackColor = C.accent, inactiveTrackColor = C.high,
                activeTickColor = Color.Transparent, inactiveTickColor = Color.Transparent))
        Text(text, style = T.value, modifier = Modifier.width(48.dp).padding(start = 10.dp), maxLines = 1)
    }
}
