package com.koubry.pistomporange.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.koubry.pistomporange.PedalViewModel

private fun panLabel(p: Int) = when { p == 0 -> "C"; p < 0 -> "L${-p}"; else -> "R$p" }

/** Settings section: phone or tablet audio into the pedal (backing tracks, YouTube, lessons). */
@Composable
fun BtAudioSection(vm: PedalViewModel) {
    val b = vm.btAudio
    if (b == null) { Text("Not available on this pedal.", style = T.body2); return }
    ListRow("Play phone audio through the pedal",
        detail = if (b.device.isNotBlank()) listOf(b.device, b.codec).filter { it.isNotBlank() }.joinToString(", ") else "Nothing connected",
        trailing = { Toggle(b.enabled, { vm.setBtAudio(enabled = it) }) })
    if (!b.enabled) return
    Hairline()
    Column(Modifier.fillMaxWidth().padding(vertical = 12.dp)) {
        Text("Latency", style = T.label)
        Spacer(Modifier.height(8.dp))
        val modes = listOf("low", "balanced", "quality")
        Segmented(listOf("Low", "Balanced", "Quality"), modes.indexOf(b.mode).coerceAtLeast(0), { vm.setBtAudio(mode = modes[it]) })
        Spacer(Modifier.height(8.dp))
        Text(when (b.mode) {
            "low" -> "60 ms buffer and plain SBC. Fastest; can crackle on a crowded 2.4 GHz band."
            "quality" -> "200 ms buffer and the best codec the phone offers."
            else -> "120 ms buffer and SBC-XQ. Best for playing along."
        }, style = T.body2)
    }
    LevelSlider("Volume", b.volume.toFloat(), 0f..100f, "${b.volume}") { vm.setBtAudio(volume = it.toInt()) }
    LevelSlider("Pan", b.pan.toFloat(), -100f..100f, panLabel(b.pan)) { vm.setBtAudio(pan = (it / 5).toInt() * 5) }
    Btn(if (b.pairing) "Pairing is open: pick ${vm.status.name} on your device" else "Pair a phone or tablet", { vm.pairBt() },
        Modifier.fillMaxWidth().padding(top = 8.dp), kind = if (b.pairing) Kind.Secondary else Kind.Primary)
    Text("The track arrives about 0.2 s after the video because of Bluetooth. Your guitar isn't delayed.",
        style = T.body2, modifier = Modifier.padding(top = 10.dp))
}
