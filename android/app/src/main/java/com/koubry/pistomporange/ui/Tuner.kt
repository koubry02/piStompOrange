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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.koubry.pistomporange.PedalViewModel
import kotlin.math.abs

/** Full-screen chromatic tuner: readable from standing height, in tune = green. */
@Composable
fun TunerOverlay(vm: PedalViewModel) {
    val t = vm.tuner
    val hasNote = t.note.isNotBlank()
    val cents by animateFloatAsState(if (hasNote) t.cents.toFloat() else 0f, tween(90), label = "cents")
    val inTune = hasNote && abs(t.cents) <= 3.0
    val color = when { !hasNote -> C.text3; inTune -> C.ok; abs(t.cents) <= 12 -> C.warn; else -> C.bad }
    Box(Modifier.fillMaxSize().background(C.bg).clickable(enabled = true, onClick = {})) {
        Column(Modifier.fillMaxSize().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("Tuner", style = T.title, modifier = Modifier.weight(1f))
                IconAction(Icons.Outlined.Close, "Close tuner", { vm.openTuner(false) })
            }
            Spacer(Modifier.weight(1f))
            Text(if (hasNote) t.note else "—", style = T.display.copy(fontSize = 120.sp, lineHeight = 124.sp, color = color))
            Text(if (hasNote) "%s%d · %.1f Hz".format(t.note, t.octave, t.hz) else "Play a string", style = T.body2)
            Spacer(Modifier.height(32.dp))
            Canvas(Modifier.widthIn(max = 560.dp).fillMaxWidth().height(64.dp)) {
                val w = size.width; val h = size.height; val mid = w / 2
                for (c in -50..50 step 5) {
                    val x = mid + c / 50f * (w / 2 - 8.dp.toPx())
                    val tall = c % 25 == 0
                    drawLine(if (c == 0) C.ok else C.line, Offset(x, if (tall) 0f else h * 0.3f), Offset(x, if (tall) h else h * 0.7f),
                        strokeWidth = if (c == 0) 3.dp.toPx() else 1.5.dp.toPx())
                }
                val x = mid + (cents.coerceIn(-50f, 50f) / 50f) * (w / 2 - 8.dp.toPx())
                drawRoundRect(color, Offset(x - 5.dp.toPx(), 0f), Size(10.dp.toPx(), h), CornerRadius(5.dp.toPx()))
            }
            Row(Modifier.widthIn(max = 560.dp).fillMaxWidth().padding(top = 6.dp)) {
                Text("♭ 50", style = T.micro, modifier = Modifier.weight(1f))
                Text(if (hasNote) "%+.1f cents".format(t.cents) else "", style = T.value.copy(color = color), textAlign = TextAlign.Center,
                    modifier = Modifier.weight(1f))
                Text("50 ♯", style = T.micro, textAlign = TextAlign.End, modifier = Modifier.weight(1f))
            }
            Spacer(Modifier.height(24.dp))
            LevelBar(t.db)
            Spacer(Modifier.weight(1f))
            Text("Reference", style = T.label)
            Row(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(432, 440, 442, 444).forEach { r -> Pill("$r Hz", vm.tunerRef == r, { vm.changeTunerRef(r) }) }
            }
            Spacer(Modifier.height(8.dp))
        }
    }
}

@Composable
private fun LevelBar(db: Double) {
    val level = ((db + 60.0) / 60.0).toFloat().coerceIn(0f, 1f)
    val clip = db > -1.0
    Column(Modifier.widthIn(max = 560.dp).fillMaxWidth()) {
        Row { Text("Input", style = T.micro, modifier = Modifier.weight(1f)); Text(if (clip) "Clipping: lower the gain" else "%.0f dB".format(db), style = T.micro.copy(color = if (clip) C.bad else C.text3)) }
        Canvas(Modifier.fillMaxWidth().height(6.dp).padding(top = 2.dp)) {
            drawRoundRect(C.surface3, cornerRadius = CornerRadius(3.dp.toPx()))
            drawRoundRect(if (clip) C.bad else if (level > 0.85f) C.warn else C.ok, size = Size(size.width * level, size.height),
                cornerRadius = CornerRadius(3.dp.toPx()))
        }
    }
}
