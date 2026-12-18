package com.koubry.pistomporange.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.koubry.pistomporange.BtAudio
import com.koubry.pistomporange.PedalViewModel

private val sliderColors @Composable get() = SliderDefaults.colors(
    thumbColor = C.text, activeTrackColor = C.accent, inactiveTrackColor = C.surface3,
    activeTickColor = C.accent, inactiveTickColor = C.surface3,
)

private fun panLabel(p: Int) = when { p == 0 -> "Center"; p < 0 -> "L ${-p}"; else -> "R $p" }

/** Settings: phone/tablet audio into the pedal (backing tracks, YouTube, lessons). */
@Composable
fun BtAudioPanel(vm: PedalViewModel) {
    val b = vm.btAudio
    if (b == null) { Text("Bluetooth audio status unavailable", style = T.body2); return }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text("Play phone audio through the pedal", style = T.body)
            Text(if (b.device.isNotBlank()) "${b.device}${if (b.codec.isNotBlank()) " · ${b.codec}" else ""}" else "No device streaming",
                style = T.micro.copy(color = if (b.device.isNotBlank()) C.ok else C.text3))
        }
        Switch(b.enabled, { vm.setBtAudio(enabled = it) }, colors = SwitchDefaults.colors(checkedTrackColor = C.accent,
            checkedThumbColor = C.onAccent, uncheckedTrackColor = C.surface3, uncheckedThumbColor = C.text3, uncheckedBorderColor = C.line))
    }
    if (!b.enabled) return
    Text("Mode", style = T.label, modifier = Modifier.padding(top = 12.dp, bottom = 6.dp))
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Pill("Low latency", b.mode == "low", { vm.setBtAudio(mode = "low") })
        Pill("Balanced", b.mode == "balanced", { vm.setBtAudio(mode = "balanced") })
        Pill("Quality", b.mode == "quality", { vm.setBtAudio(mode = "quality") })
    }
    Text(when (b.mode) {
        "low" -> "60 ms buffer, standard SBC. Snappiest, may crackle on a busy 2.4 GHz band."
        "quality" -> "200 ms buffer, best codec the phone offers (SBC-XQ+, aptX HD when available)."
        else -> "120 ms buffer, SBC-XQ. The best mix for playing along."
    }, style = T.micro, modifier = Modifier.padding(top = 6.dp))
    BtLevels(vm, b)
    RowButton(if (b.pairing) "Pairing open: pick ${vm.status.name} on your device" else "Pair a phone or tablet",
        { vm.pairBt() }, Modifier.fillMaxWidth().padding(top = 8.dp), primary = !b.pairing)
    Text("Bluetooth adds about 150 to 250 ms, so the track arrives a moment after the video. Your guitar stays at full speed. " +
        "With the pedal hotspot on 5 GHz, Wi-Fi and Bluetooth don't share the air.", style = T.micro, modifier = Modifier.padding(top = 8.dp))
}

@Composable
private fun BtLevels(vm: PedalViewModel, b: BtAudio) {
    Row(Modifier.fillMaxWidth().padding(top = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Text("Volume", style = T.label, modifier = Modifier.width(64.dp))
        Slider(b.volume.toFloat(), { vm.setBtAudio(volume = it.toInt()) }, Modifier.weight(1f), valueRange = 0f..100f, colors = sliderColors)
        Text("${b.volume}", style = T.value, modifier = Modifier.width(44.dp).padding(start = 8.dp))
    }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text("Pan", style = T.label, modifier = Modifier.width(64.dp))
        Slider(b.pan.toFloat(), { vm.setBtAudio(pan = ((it / 5).toInt() * 5)) }, Modifier.weight(1f), valueRange = -100f..100f, colors = sliderColors)
        Text(panLabel(b.pan), style = T.value, modifier = Modifier.width(44.dp).padding(start = 8.dp), maxLines = 1)
    }
}

/** Gig view strip: what's playing in, and its level. */
@Composable
fun BtAudioMini(vm: PedalViewModel, b: BtAudio) {
    Panel(Modifier.fillMaxWidth().padding(top = 10.dp)) {
        Column(Modifier.padding(horizontal = 14.dp, vertical = 8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Backing track", style = T.label, modifier = Modifier.weight(1f))
                Text(b.device.ifBlank { "Nothing streaming" }, style = T.micro.copy(color = if (b.device.isNotBlank()) C.ok else C.text3),
                    maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Spacer(Modifier.height(2.dp))
            BtLevels(vm, b)
        }
    }
}
