package com.koubry.pistomporange.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.koubry.pistomporange.Level
import com.koubry.pistomporange.PedalViewModel
import kotlinx.coroutines.delay

/** Meter scale: -60 dBFS at the left, 0 at the right. */
private fun frac(db: Double) = ((db + 60.0) / 60.0).toFloat().coerceIn(0f, 1f)

/** Good input peaks for amp models: loud enough to drive them, with room before clipping. */
const val TARGET_LOW = -12.0
const val TARGET_HIGH = -6.0

/** Keeps levels coming while the calling screen is on show. */
@Composable
fun WatchLevels(vm: PedalViewModel) {
    DisposableEffect(Unit) { vm.watchLevels(true); onDispose { vm.watchLevels(false) } }
}

/**
 * A peak meter: the bar is the level now, the tick is the highest since the last reset, red means it
 * clipped. [target] shades the band a guitar input should peak in.
 */
@Composable
fun LevelBar(db: Double, modifier: Modifier = Modifier, hold: Double? = null, clip: Boolean = false, target: Boolean = false, height: Dp = 4.dp) {
    Canvas(modifier.fillMaxWidth().height(height)) {
        drawRect(C.high)
        if (target) drawRect(C.raised.copy(alpha = 1f), Offset(size.width * frac(TARGET_LOW), 0f),
            Size(size.width * (frac(TARGET_HIGH) - frac(TARGET_LOW)), size.height))
        drawRect(if (clip) C.bad else C.text2, size = Size(size.width * frac(db), size.height))
        if (hold != null && hold > -60.0) {
            val x = size.width * frac(hold)
            drawRect(if (clip) C.bad else C.text, Offset((x - 2.dp.toPx()).coerceAtLeast(0f), 0f), Size(2.dp.toPx(), size.height))
        }
    }
}

/** What to do with the interface's gain knob after a hard-playing test, from the highest peak. */
fun levelAdvice(l: Level): Pair<String, Boolean> = when {
    l.clip || l.hold >= -1.0 -> "Clipping. Turn the gain knob on the interface down a little and check again." to false
    l.hold > TARGET_HIGH -> "A bit hot. Turn the gain knob down a touch." to false
    l.hold >= TARGET_LOW -> "Good level. Leave the knob where it is." to true
    l.hold >= -24.0 -> "A bit low. Turn the gain knob up a little and check again." to false
    l.hold > -60.0 -> "Low. Turn the gain knob up, and set the input to Inst if it has that switch." to false
    else -> "No signal. Check the cable, and that the guitar is in this input." to false
}

/**
 * Settings, Input level: play your hardest for ten seconds and the page says which way to turn the
 * interface's gain knob. The knob is on the interface itself (most can't be set from software).
 */
@Composable
fun InputLevelPage(vm: PedalViewModel) {
    WatchLevels(vm)
    var left by remember { mutableIntStateOf(0) }
    var done by remember { mutableStateOf(false) }
    LaunchedEffect(left > 0) {
        if (left > 0) { vm.resetLevels(); while (left > 0) { delay(1000); left-- }; done = true }
    }
    val inputs = vm.levels.inputs
    Column {
        Text("Plug the guitar into the interface and play the loudest part you play on stage, on your hottest pickup. " +
            "The shaded band is where the peaks should land.", style = T.body2, modifier = Modifier.padding(top = 8.dp))
        if (inputs.isEmpty()) Text("Waiting for the pedal...", style = T.body2, modifier = Modifier.padding(top = 20.dp))
        inputs.forEach { l ->
            Column(Modifier.padding(top = 20.dp)) {
                Row {
                    Text(l.name, style = T.body, modifier = Modifier.weight(1f))
                    Text(if (l.db <= -60.0) "No signal" else "%.0f dB".format(l.db),
                        style = T.value.copy(color = if (vm.clipping(l.name)) C.bad else C.text2))
                }
                LevelBar(l.db, Modifier.padding(top = 8.dp), hold = l.hold, clip = l.clip, target = true, height = 14.dp)
                if (done) {
                    val (text, good) = levelAdvice(l)
                    if (l.hold > -60.0 || inputs.none { it.hold > -60.0 })
                        Text(text, style = T.body.copy(color = if (good) C.text else if (l.clip) C.bad else C.text),
                            modifier = Modifier.padding(top = 8.dp))
                }
            }
        }
        Btn(when { left > 0 -> "Keep playing... $left"; done -> "Check again"; else -> "Check my level" },
            { if (left == 0) { done = false; left = 10 } }, Modifier.fillMaxWidth().padding(top = 24.dp), kind = Kind.Primary, enabled = left == 0)
        Text("The highest peak is marked on each bar. Most interfaces have the gain knob on the front, " +
            "and the pedal can't turn it for you.", style = T.small, modifier = Modifier.padding(top = 12.dp))
    }
}
