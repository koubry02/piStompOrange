package com.koubry.pistomporange.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/**
 * Rotary control (DESIGN.md "Knob"): drag up/down, move sideways for fine control,
 * double-tap resets, long-press asks for an exact value.
 * [norm] and [defaultNorm] are 0..1.
 */
@Composable
fun Knob(
    label: String, norm: Float, defaultNorm: Float, valueText: String, color: Color,
    onChange: (Float) -> Unit, onReset: () -> Unit, onEnter: () -> Unit,
    modifier: Modifier = Modifier, size: Dp = 64.dp,
) {
    val haptics = LocalHapticFeedback.current
    val fullRangePx = with(LocalDensity.current) { 200.dp.toPx() }
    val fineStepPx = with(LocalDensity.current) { 40.dp.toPx() }
    var live by remember { mutableFloatStateOf(norm) }
    var dragging by remember { mutableFloatStateOf(0f) }
    val current = if (dragging > 0f) live else norm
    val change by rememberUpdatedState(onChange)
    val normNow by rememberUpdatedState(norm)
    val reset by rememberUpdatedState(onReset)
    val enter by rememberUpdatedState(onEnter)

    Column(modifier.width(size + 24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(
            Modifier.size(size)
                .pointerInput(Unit) {
                    detectTapGestures(onDoubleTap = {
                        haptics.performHapticFeedback(HapticFeedbackType.LongPress); reset()
                    }, onLongPress = { enter() })
                }
                .pointerInput(Unit) {
                    var startX = 0f
                    detectDragGestures(
                        onDragStart = { o -> startX = o.x; live = normNow; dragging = 1f },
                        onDragEnd = { dragging = 0f },
                        onDragCancel = { dragging = 0f },
                    ) { ch, delta ->
                        ch.consume()
                        val fine = 1f + min(9f, abs(ch.position.x - startX) / fineStepPx)
                        val before = live
                        live = (live - delta.y / fullRangePx / fine).coerceIn(0f, 1f)
                        val crossedDefault = (before - defaultNorm) * (live - defaultNorm) < 0f
                        if (crossedDefault || (live != before && (live == 0f || live == 1f)))
                            haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        change(live)
                    }
                },
            contentAlignment = Alignment.Center,
        ) {
            Canvas(Modifier.size(size)) {
                val stroke = 4.dp.toPx()
                val inset = stroke / 2 + 2.dp.toPx()
                val arcSize = Size(this.size.width - inset * 2, this.size.height - inset * 2)
                val tl = Offset(inset, inset)
                drawArc(C.line, 135f, 270f, false, tl, arcSize, style = Stroke(stroke, cap = StrokeCap.Round))
                if (current > 0.001f)
                    drawArc(color, 135f, 270f * current, false, tl, arcSize, style = Stroke(stroke, cap = StrokeCap.Round))
                val r = this.size.minDimension / 2 - inset - 7.dp.toPx()
                drawCircle(C.surface3, r)
                val ang = Math.toRadians((135.0 + 270.0 * current))
                val c = center
                val p1 = Offset(c.x + (r * 0.35f) * cos(ang).toFloat(), c.y + (r * 0.35f) * sin(ang).toFloat())
                val p2 = Offset(c.x + (r * 0.9f) * cos(ang).toFloat(), c.y + (r * 0.9f) * sin(ang).toFloat())
                drawLine(C.text, p1, p2, strokeWidth = 2.5.dp.toPx(), cap = StrokeCap.Round)
            }
        }
        Spacer(Modifier.height(4.dp))
        Text(valueText, style = T.value, maxLines = 1)
        Text(label, style = T.label, maxLines = 2, textAlign = TextAlign.Center, overflow = TextOverflow.Ellipsis)
    }
}

/** Signal-chain block tile (76 dp). */
@Composable
fun BlockTile(
    name: String, category: String, bypassed: Boolean, selected: Boolean,
    onClick: () -> Unit, onLongClick: () -> Unit, modifier: Modifier = Modifier, onPower: (() -> Unit)? = null,
    size: Dp = 76.dp,
) {
    val color = C.category(category)
    val shape = RoundedCornerShape(10.dp)
    val click by rememberUpdatedState(onClick)
    val longClick by rememberUpdatedState(onLongClick)
    Box(
        modifier.size(size).clip(shape)
            .background(if (selected) C.surface3 else C.surface2)
            .border(if (selected) 2.dp else 1.dp, if (selected) C.accent else C.line, shape)
            .pointerInput(Unit) { detectTapGestures(onTap = { click() }, onLongPress = { longClick() }) },
    ) {
        Box(Modifier.fillMaxWidth().height(3.dp).background(if (bypassed) C.line else color))
        Column(Modifier.padding(start = 8.dp, end = 8.dp, top = 10.dp, bottom = 6.dp)) {
            Icon(C.icon(category), null, tint = if (bypassed) C.text3 else color, modifier = Modifier.size(if (size > 80.dp) 28.dp else 22.dp))
            Spacer(Modifier.weight(1f))
            Text(name, style = T.label.copy(color = if (bypassed) C.text3 else C.text), maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        // On/off: the top-right corner is its own 32 dp tap target.
        Box(Modifier.align(Alignment.TopEnd).size(32.dp).clickable(enabled = onPower != null) { onPower?.invoke() },
            contentAlignment = Alignment.Center) {
            Box(Modifier.size(10.dp).clip(CircleShape).background(if (bypassed) C.surface3 else C.ok)
                .border(1.dp, if (bypassed) C.text3 else C.ok, CircleShape))
        }
    }
}

@Composable
fun Pill(text: String, selected: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier, onLongClick: (() -> Unit)? = null) {
    val shape = RoundedCornerShape(8.dp)
    val click by rememberUpdatedState(onClick)
    val longClick by rememberUpdatedState(onLongClick)
    Box(
        modifier.height(40.dp).clip(shape)
            .background(if (selected) C.accent else C.surface2)
            .border(1.dp, if (selected) C.accent else C.line, shape)
            .pointerInput(Unit) { detectTapGestures(onTap = { click() }, onLongPress = { longClick?.invoke() }) }
            .padding(horizontal = 14.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, style = T.label.copy(color = if (selected) C.onAccent else C.text), maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
fun SectionLabel(text: String, modifier: Modifier = Modifier) {
    Text(text, style = T.label, modifier = modifier.padding(top = 16.dp, bottom = 8.dp))
}

@Composable
fun Stat(label: String, value: String, color: Color = C.text) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(value, style = T.stat.copy(color = color), maxLines = 1)
        Text(label, style = T.micro, maxLines = 1)
    }
}

@Composable
fun IconAction(icon: ImageVector, label: String, onClick: () -> Unit, tint: Color = C.text2) {
    Box(Modifier.size(48.dp).clip(CircleShape).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Icon(icon, label, tint = tint, modifier = Modifier.size(22.dp))
    }
}

@Composable
fun Panel(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    val shape = RoundedCornerShape(12.dp)
    Box(modifier.clip(shape).background(C.surface1).border(1.dp, C.line, shape)) { content() }
}

@Composable
fun RowButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, primary: Boolean = false, danger: Boolean = false) {
    val shape = RoundedCornerShape(10.dp)
    val bg = if (primary) C.accent else C.surface2
    val fg = when { primary -> C.onAccent; danger -> C.bad; else -> C.text }
    Box(
        modifier.height(48.dp).clip(shape).background(bg).border(1.dp, if (primary) C.accent else C.line, shape)
            .clickable(onClick = onClick).padding(horizontal = 16.dp),
        contentAlignment = Alignment.Center,
    ) { Text(text, style = T.body.copy(color = fg, fontWeight = androidx.compose.ui.text.font.FontWeight.Medium), maxLines = 1) }
}

@Composable
fun SpacedRow(content: @Composable () -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) { content() }
}
