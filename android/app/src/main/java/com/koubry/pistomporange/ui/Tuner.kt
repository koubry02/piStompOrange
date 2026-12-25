package com.koubry.pistomporange.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.runtime.setValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.remember
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.animation.core.spring
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.koubry.pistomporange.PedalViewModel
import kotlin.math.abs

private val NOTES = listOf("C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B")

private fun neighbours(note: String): Pair<String, String> {
    val n = note.replace('#', '♯')
    val i = NOTES.indexOf(n).takeIf { it >= 0 } ?: return "" to ""
    return NOTES[(i + 11) % 12] to NOTES[(i + 1) % 12]
}

/**
 * Full-screen tuner. Black, one big white note, the flat and sharp neighbours faded either side,
 * a centred needle. Everything turns green inside ±3 cents. Back or the cross closes it.
 */
@Composable
fun TunerOverlay(vm: PedalViewModel) {
    val t = vm.tuner
    val has = t.note.isNotBlank()
    // a spring, like a meter's needle: it settles on the note instead of jumping with every reading
    val cents by animateFloatAsState(if (has) t.cents.toFloat().coerceIn(-50f, 50f) else 0f,
        spring(dampingRatio = 0.8f, stiffness = 140f), label = "cents")
    val inTune = has && abs(t.cents) <= 3.0
    val color = if (inTune) C.ok else C.text
    val (flat, sharp) = if (has) neighbours(t.note) else "" to ""
    val short = LocalShort.current
    Box(Modifier.fillMaxSize().background(C.bg).clickable(enabled = true, onClick = {})) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().padding(horizontal = 20.dp),
            horizontalAlignment = Alignment.CenterHorizontally) {
            Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(if (has) "%+.1f".format(t.cents) else "", style = T.title.copy(color = color), modifier = Modifier.weight(1f))
                // silent while tuning: lit when the sound is off (on is lit)
                Text("Mute", style = T.button.copy(color = if (vm.tunerMute) C.onAccent else C.text),
                    modifier = Modifier.clip(R4).background(if (vm.tunerMute) C.accent else C.raised)
                        .press { vm.muteWhileTuning(!vm.tunerMute) }.padding(horizontal = 16.dp, vertical = 14.dp))
                Spacer(Modifier.width(4.dp))
                IconBtn(Icons.Outlined.Close, "Close tuner", { vm.openTuner(false) }, tint = C.text)
            }
            Spacer(Modifier.weight(1f))
            Row(Modifier.widthIn(max = 640.dp).fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(flat, style = T.title.copy(color = C.text3), modifier = Modifier.weight(1f))
                Text(if (has) t.note.replace('#', '♯') else "–", style = T.hero.copy(fontSize = if (short) 96.sp else 150.sp,
                    lineHeight = if (short) 100.sp else 156.sp, color = if (has) color else C.text3))
                Text(sharp, style = T.title.copy(color = C.text3), textAlign = TextAlign.End, modifier = Modifier.weight(1f))
            }
            Text(if (has) "%s%d   %.1f Hz".format(t.note.replace('#', '♯'), t.octave, t.hz) else "Play a string", style = T.body2)
            Spacer(Modifier.height(if (short) 12.dp else 36.dp))
            if (vm.tunerStrobe) Strobe(if (has) t.cents.toFloat() else 0f, has, color)
            else Canvas(Modifier.widthIn(max = 640.dp).fillMaxWidth().height(56.dp)) {
                val w = size.width; val h = size.height; val mid = w / 2; val span = w / 2 - 6.dp.toPx()
                for (c in -50..50 step 10) {
                    val x = mid + c / 50f * span
                    drawLine(if (c == 0) C.text2 else C.line, Offset(x, if (c == 0) 0f else h * 0.3f), Offset(x, if (c == 0) h else h * 0.7f),
                        strokeWidth = if (c == 0) 2.dp.toPx() else 1.dp.toPx())
                }
                val x = mid + cents / 50f * span
                drawRect(if (has) color else C.text3, Offset(x - 4.dp.toPx(), 0f), Size(8.dp.toPx(), h))
            }
            Row(Modifier.widthIn(max = 640.dp).fillMaxWidth().padding(top = 4.dp)) {
                Text("♭", style = T.heading.copy(color = C.text3), modifier = Modifier.weight(1f))
                Text("♯", style = T.heading.copy(color = C.text3), textAlign = TextAlign.End, modifier = Modifier.weight(1f))
            }
            Spacer(Modifier.height(16.dp))
            InputMeter(t.db)
            Spacer(Modifier.weight(1f))
            Segmented(listOf("Needle", "Strobe"), if (vm.tunerStrobe) 1 else 0, { vm.showStrobe(it == 1) },
                Modifier.widthIn(max = 640.dp).fillMaxWidth().padding(bottom = 8.dp))
            Row(Modifier.widthIn(max = 640.dp).fillMaxWidth().padding(bottom = 12.dp), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("A =", style = T.label)
                Segmented(listOf("432", "440", "442", "444"), listOf(432, 440, 442, 444).indexOf(vm.tunerRef), { i ->
                    vm.changeTunerRef(listOf(432, 440, 442, 444)[i])
                }, Modifier.weight(1f))
            }
        }
    }
}

/** Input level, so a dead cable or a too-hot interface gain shows up here and not on stage. */
@Composable
private fun InputMeter(db: Double) {
    val level = ((db + 60.0) / 60.0).toFloat().coerceIn(0f, 1f)
    val clip = db > -1.0
    Column(Modifier.widthIn(max = 640.dp).fillMaxWidth()) {
        Row {
            Text("Input", style = T.small, modifier = Modifier.weight(1f))
            Text(if (clip) "Clipping: turn the interface gain down" else if (db < -59) "No signal" else "%.0f dB".format(db),
                style = T.small.copy(color = if (clip) C.bad else C.text3))
        }
        Canvas(Modifier.fillMaxWidth().height(4.dp).padding(top = 0.dp)) {
            drawRect(C.high)
            drawRect(if (clip) C.bad else C.text2, size = Size(size.width * level, size.height))
        }
    }
}

/**
 * A strobe, as on the tuners players set intonation with: three bands of stripes (the note and two octaves up) drift
 * right when sharp and left when flat, faster the further off, and stand still in tune. It reads the smallest drift,
 * where a needle barely moves.
 */
@Composable
private fun Strobe(cents: Float, has: Boolean, color: androidx.compose.ui.graphics.Color) {
    var phase by remember { mutableFloatStateOf(0f) }
    val now by rememberUpdatedState(cents)
    LaunchedEffect(Unit) {
        var last = 0L
        while (true) withFrameNanos { t ->
            if (last != 0L) phase += now.coerceIn(-50f, 50f) * 2.2f * ((t - last) / 1e9f)   // stripes a second per cent
            last = t
        }
    }
    Canvas(Modifier.widthIn(max = 640.dp).fillMaxWidth().height(84.dp).clipToBounds()) {
        val bands = 3; val gap = 4.dp.toPx(); val bh = (size.height - gap * (bands - 1)) / bands
        for (b in 0 until bands) {
            val stripe = 22.dp.toPx() / (1 shl b) * 2f           // finer stripes for the higher bands
            val off = ((phase * (1 shl b) * stripe / 4f) % (stripe * 2) + stripe * 2) % (stripe * 2)
            val y = b * (bh + gap)
            var x = -stripe * 2 + off
            while (x < size.width) {
                drawRect(if (has) color.copy(alpha = 0.9f - b * 0.2f) else C.line, Offset(x, y), Size(stripe, bh))
                x += stripe * 2
            }
        }
    }
}
