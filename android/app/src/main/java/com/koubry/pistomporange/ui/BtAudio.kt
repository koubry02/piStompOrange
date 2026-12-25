package com.koubry.pistomporange.ui

import androidx.lifecycle.repeatOnLifecycle
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.koubry.pistomporange.BtDevice
import com.koubry.pistomporange.PedalViewModel
import kotlinx.coroutines.delay

internal fun panLabel(p: Int) = when { p == 0 -> "C"; p < 0 -> "L$p".replace("-", ""); else -> "R$p" }

/**
 * Play along: the pedal shows up as a Bluetooth speaker. Music from a phone or tablet (YouTube, a
 * backing track, a lesson) plays through the pedal's outputs next to the guitar, with its own level.
 * The guitar never waits for Bluetooth; only the music arrives a moment late.
 */
@Composable
fun PlayAlongPage(vm: PedalViewModel, onBack: () -> Unit) {
    val b = vm.btAudio
    var forget by remember { mutableStateOf<BtDevice?>(null) }
    // Every few seconds while open: a phone starting to play, or something that stops the sound, shows up here.
    // Only while the app is in front.
    val lifecycle = androidx.compose.ui.platform.LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(androidx.lifecycle.Lifecycle.State.RESUMED) { while (true) { delay(3000); vm.loadBtAudio(poll = true, check = true) } }
    }
    Column(Modifier.fillMaxSize()) {
        Header("Play along", onBack = onBack) {
            GuideButton("Play along", "Music from your phone or tablet plays through the pedal, mixed with your guitar: backing tracks, YouTube, lessons.",
                "Pair once, then pick the pedal as a speaker in the phone's Bluetooth settings. It connects without a code.",
                "Pan moves the music between the left and right outputs, so it can go to one speaker and the guitar to the other.",
                "Delay: Short arrives sooner but can crackle when 2.4 GHz is busy; Best sound uses the best codec with a bigger margin; Balanced sits between.",
                "Bluetooth always delays music by about 0.2 s, so a video looks slightly ahead of its sound. Your guitar isn't delayed.")
        }
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            if (b == null) {
                val err = vm.btAudioError
                if (err == null) { Text("Loading", style = T.body2); return@Column }
                Text("Couldn't load ($err)", style = T.body2, modifier = Modifier.padding(bottom = 12.dp))
                SmallButton("Try again", primary = true) { vm.btAudioError = null; vm.loadBtAudio(check = true) }
                return@Column
            }
            ListRow("Pedal as a speaker", value = if (b.enabled) vm.status.name else null,
                trailing = { Toggle(b.enabled, { vm.setBtAudio(enabled = it) }) })
            Hairline()
            if (!b.enabled) return@Column

            if (b.problem.isNotBlank()) Notice(b.problem, C.warn, "Restart") { vm.restartBtAudio() }
            SectionHeader("Playing now")
            if (b.device.isNotBlank()) ListRow(b.device, value = listOfNotNull(b.playing?.let { if (it) "Playing" else "Paused" }, b.codec.ifBlank { null })
                .joinToString(", ").ifBlank { null })
            else Text("Nothing playing", style = T.body2)
            LevelSlider("Volume", b.volume.toFloat(), 0f..100f, "${b.volume}") { vm.setBtAudio(volume = it.toInt()) }
            LevelSlider("Pan", b.pan.toFloat(), -100f..100f, panLabel(b.pan)) { vm.setBtAudio(pan = (it / 5).toInt() * 5) }

            SectionHeader("Devices")
            if (b.devices.isEmpty()) Text("None paired", style = T.body2, modifier = Modifier.padding(bottom = 8.dp))
            b.devices.forEach { d ->
                ListRow(d.name, value = if (d.connected) "Connected" else null, trailing = {
                    Text("Forget", style = T.button.copy(color = C.text2),
                        modifier = Modifier.clickable { forget = d }.padding(horizontal = 12.dp, vertical = 12.dp))
                })
                Hairline()
            }
            Btn(if (b.pairing) "Pairing, 2 min" else "Pair a device", { vm.pairBt() },
                Modifier.fillMaxWidth().padding(top = 12.dp), kind = if (b.pairing) Kind.Secondary else Kind.Primary)
            if (b.pairing) Text("Pick ${vm.status.name} in the device's Bluetooth settings", style = T.body2, modifier = Modifier.padding(top = 8.dp))

            SectionHeader("Delay")
            val modes = listOf("low", "balanced", "quality")
            Segmented(listOf("Short", "Balanced", "Best sound"), modes.indexOf(b.mode).coerceAtLeast(0), { vm.setBtAudio(mode = modes[it]) })
            Spacer(Modifier.height(40.dp))
        }
    }
    forget?.let { d ->
        Confirm("Forget ${d.name}?", "It has to be paired again.", "Forget",
            { vm.forgetBt(d.address) }, { forget = null }, danger = true)
    }
}

