package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ChevronLeft
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.koubry.pistomporange.Link
import com.koubry.pistomporange.PedalViewModel

/** Gig view: four things, huge, nothing that edits by accident. */
@Composable
fun GigScreen(vm: PedalViewModel) {
    if (LocalWide.current && vm.linkState != Link.Bluetooth) { GigWide(vm); return }
    val ble = vm.linkState == Link.Bluetooth
    val wide = LocalWide.current
    Column(Modifier.fillMaxSize().padding(horizontal = if (wide) 24.dp else 16.dp)) {
        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Stat("latency", "%.1f ms".format(vm.status.latency))
            Stat("dropouts", "${vm.status.xruns15}", if (vm.status.xruns15 > 0) C.bad else C.ok)
            Stat("link", if (ble) "Bluetooth" else "Wi-Fi", if (ble) C.warn else C.ok)
        }
        Text(vm.status.board.ifBlank { "—" }, style = T.display, maxLines = 2, overflow = TextOverflow.Ellipsis,
            modifier = Modifier.padding(vertical = 8.dp))
        if (ble) {
            Text("Stage mode: Wi-Fi is off on the pedal. Presets switch over Bluetooth.", style = T.body2)
            Spacer(Modifier.height(12.dp))
            LazyVerticalGrid(GridCells.Fixed(if (wide) 4 else 2), Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                items(vm.presets, key = { it.i }) { p -> BigTile(p.title, null, p.i == vm.currentIndex, C.accent) { vm.loadPreset(p) } }
            }
        } else {
            Text("Scenes", style = T.label)
            Spacer(Modifier.height(8.dp))
            val scenes = vm.scenes.take(8)
            if (scenes.isEmpty()) Text("This preset has no scenes. Add them on the Board.", style = T.body2)
            val perRow = if (wide) 8 else 4
            LazyVerticalGrid(GridCells.Fixed(perRow), Modifier.height(if (scenes.size > perRow) 176.dp else 84.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp),
                userScrollEnabled = false) {
                items(scenes.size) { i ->
                    val s = scenes[i]
                    BigTile(('A' + i).toString(), s.name, vm.currentScene == s.name, C.accent, height = 84) { vm.loadScene(s) }
                }
            }
            Spacer(Modifier.height(16.dp))
            Text("Stomps", style = T.label)
            Spacer(Modifier.height(8.dp))
            val stomps = vm.blocks.filter { it.category !in setOf("amp", "nam", "cab", "utility") }.take(6)
            if (stomps.isEmpty()) Text("No effects to switch in this preset.", style = T.body2)
            LazyVerticalGrid(GridCells.Fixed(if (wide) 3 else 2), Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                items(stomps, key = { it.id }) { b ->
                    BigTile(b.name, if (b.bypassed) "Off" else "On", !b.bypassed, C.category(b.category)) { vm.setBypass(b.id, !b.bypassed) }
                }
            }
        }
        if (!ble) vm.btAudio?.let { b -> if (b.enabled) BtAudioMini(vm, b) }
        Row(Modifier.fillMaxWidth().padding(vertical = 12.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            if (!ble) {
                Box(Modifier.weight(1f)) { TempoButton(vm, big = true) }
                NavTile(Icons.Outlined.Tune, "Tuner", Modifier.weight(1f)) { vm.openTuner(true) }
            }
            NavTile(Icons.Outlined.ChevronLeft, "Previous preset", Modifier.weight(1f)) { vm.command("prev", quiet = true) }
            NavTile(Icons.Outlined.ChevronRight, "Next preset", Modifier.weight(1f)) { vm.command("next", quiet = true) }
        }
    }
}

@Composable
private fun BigTile(title: String, sub: String?, active: Boolean, color: Color, height: Int = 96, onClick: () -> Unit) {
    val shape = RoundedCornerShape(12.dp)
    Box(
        Modifier.fillMaxWidth().height(height.dp).clip(shape)
            .background(if (active) color.copy(alpha = 0.18f) else C.surface2)
            .border(if (active) 2.dp else 1.dp, if (active) color else C.line, shape)
            .clickable(onClick = onClick).padding(12.dp),
    ) {
        Box(Modifier.width(24.dp).height(3.dp).background(if (active) color else C.line))
        Column(Modifier.align(Alignment.BottomStart)) {
            Text(title, style = T.heading, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (sub != null) Text(sub, style = T.micro.copy(color = if (active) color else C.text3), maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun NavTile(icon: androidx.compose.ui.graphics.vector.ImageVector, label: String, modifier: Modifier, onClick: () -> Unit) {
    val shape = RoundedCornerShape(12.dp)
    Box(modifier.height(88.dp).clip(shape).background(C.surface2).border(1.dp, C.line, shape).clickable(onClick = onClick),
        contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Icon(icon, label, tint = C.text, modifier = Modifier.size(36.dp))
            Text(label, style = T.micro, textAlign = TextAlign.Center)
        }
    }
}

/** Tablet / landscape gig view: performance on the left, utilities on the right. */
@Composable
private fun GigWide(vm: PedalViewModel) {
    Row(Modifier.fillMaxSize().padding(horizontal = 24.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(24.dp)) {
        Column(Modifier.weight(1f).fillMaxHeight()) {
            Text(vm.status.board.ifBlank { "—" }, style = T.display, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Spacer(Modifier.height(12.dp))
            Text("Scenes", style = T.label)
            Spacer(Modifier.height(8.dp))
            val scenes = vm.scenes.take(8)
            LazyVerticalGrid(GridCells.Fixed(4), Modifier.height(if (scenes.size > 4) 196.dp else 96.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp), userScrollEnabled = false) {
                items(scenes.size) { i ->
                    val s = scenes[i]
                    BigTile(('A' + i).toString(), s.name, vm.currentScene == s.name, C.accent, height = 96) { vm.loadScene(s) }
                }
            }
            Spacer(Modifier.height(16.dp))
            Text("Stomps", style = T.label)
            Spacer(Modifier.height(8.dp))
            val stomps = vm.blocks.filter { it.category !in setOf("amp", "nam", "cab", "utility") }.take(8)
            LazyVerticalGrid(GridCells.Fixed(4), Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                items(stomps, key = { it.id }) { b ->
                    BigTile(b.name, if (b.bypassed) "Off" else "On", !b.bypassed, C.category(b.category), height = 110) { vm.setBypass(b.id, !b.bypassed) }
                }
            }
        }
        Column(Modifier.width(340.dp).fillMaxHeight(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Stat("latency", "%.1f ms".format(vm.status.latency))
                Stat("dropouts", "${vm.status.xruns15}", if (vm.status.xruns15 > 0) C.bad else C.ok)
                Stat("temp", "%.0f°".format(vm.status.temp))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.weight(1f)) { TempoButton(vm, big = true) }
                NavTile(Icons.Outlined.Tune, "Tuner", Modifier.weight(1f)) { vm.openTuner(true) }
            }
            vm.btAudio?.let { b -> if (b.enabled) BtAudioMini(vm, b) }
            Spacer(Modifier.weight(1f))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                NavTile(Icons.Outlined.ChevronLeft, "Previous preset", Modifier.weight(1f)) { vm.command("prev", quiet = true) }
                NavTile(Icons.Outlined.ChevronRight, "Next preset", Modifier.weight(1f)) { vm.command("next", quiet = true) }
            }
        }
    }
}
