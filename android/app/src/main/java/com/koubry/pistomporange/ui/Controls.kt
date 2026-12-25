package com.koubry.pistomporange.ui

import androidx.compose.foundation.Canvas
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.material3.ripple
import androidx.compose.ui.composed
import androidx.compose.ui.graphics.graphicsLayer
import kotlinx.coroutines.launch
import androidx.compose.ui.draw.drawBehind
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.KeyboardArrowRight
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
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
import com.koubry.pistomporange.Control
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/** Corner radii: small parts square-ish like hardware, nothing pill-shaped except the scene letters. */
val R4 = RoundedCornerShape(4.dp)
val R6 = RoundedCornerShape(6.dp)

/** The knob face only: track arc, value arc in [color], white pointer. */
@Composable
fun KnobFace(norm: Float, color: Color, size: Dp, modifier: Modifier = Modifier) {
    Canvas(modifier.size(size)) {
        val stroke = (size.value / 11f).dp.toPx()
        val inset = stroke / 2 + 1.dp.toPx()
        val arc = Size(this.size.width - inset * 2, this.size.height - inset * 2)
        val tl = Offset(inset, inset)
        drawArc(C.high, 135f, 270f, false, tl, arc, style = Stroke(stroke, cap = StrokeCap.Butt))
        if (norm > 0.002f) drawArc(color, 135f, 270f * norm, false, tl, arc, style = Stroke(stroke, cap = StrokeCap.Butt))
        val r = this.size.minDimension / 2 - inset - stroke * 0.9f
        drawCircle(Color(0xFF0A0A0B), r)
        drawCircle(C.line, r, style = Stroke(1.dp.toPx()))
        val ang = Math.toRadians(135.0 + 270.0 * norm)
        val c = center
        val p1 = Offset(c.x + r * 0.25f * cos(ang).toFloat(), c.y + r * 0.25f * sin(ang).toFloat())
        val p2 = Offset(c.x + r * 0.92f * cos(ang).toFloat(), c.y + r * 0.92f * sin(ang).toFloat())
        drawLine(C.text, p1, p2, strokeWidth = 2.dp.toPx(), cap = StrokeCap.Round)
    }
}

/**
 * One parameter, laid out like a hardware editor cell: name top left, value bottom left, knob right.
 * The whole cell is the drag target (bigger than a knob, so no precise aiming with a pick in hand):
 * drag up/down to change, move sideways while dragging for fine steps, double-tap for the default,
 * tap the value to type one. While dragging, [onLive] gets the value so the editor can show it where the
 * finger doesn't cover it.
 */
@Composable
fun ParamCell(
    c: Control, color: Color, enabled: Boolean, onChange: (Float) -> Unit, onReset: () -> Unit, onEnter: () -> Unit,
    modifier: Modifier = Modifier, knob: Dp = 46.dp, onLive: (String?) -> Unit = {},
) {
    val haptics = LocalHapticFeedback.current
    val fullRange = with(LocalDensity.current) { 240.dp.toPx() }
    val fineStep = with(LocalDensity.current) { 36.dp.toPx() }
    var live by remember { mutableFloatStateOf(c.toNorm(c.value)) }
    var dragging by remember { mutableStateOf(false) }
    val norm = if (dragging) live else c.toNorm(c.value)
    val change by rememberUpdatedState(onChange)
    val reset by rememberUpdatedState(onReset)
    val enter by rememberUpdatedState(onEnter)
    val now by rememberUpdatedState(c)
    val showLive by rememberUpdatedState(onLive)
    Row(
        modifier.heightIn(min = 76.dp).background(if (dragging) C.raised else C.cell)
            .pointerInput(Unit) {
                detectTapGestures(onDoubleTap = { haptics.performHapticFeedback(HapticFeedbackType.LongPress); reset() },
                    onLongPress = { enter() })
            }
            .pointerInput(Unit) {
                var startX = 0f
                var x = 0f
                detectVerticalDragGestures(
                    onDragStart = { o -> startX = o.x; x = o.x; live = now.toNorm(now.value); dragging = true; showLive(now.display(now.value)) },
                    onDragEnd = { dragging = false; showLive(null) }, onDragCancel = { dragging = false; showLive(null) },
                ) { ch, dy ->
                    ch.consume()
                    x = ch.position.x
                    val fine = 1f + min(9f, abs(x - startX) / fineStep)
                    val before = live
                    live = (live - dy / fullRange / fine).coerceIn(0f, 1f)
                    val d = now.toNorm(now.default)
                    if ((before - d) * (live - d) < 0f || (live != before && (live == 0f || live == 1f)))
                        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                    change(now.fromNorm(live))
                    showLive(now.display(now.fromNorm(live)))
                }
            }
            .padding(start = 12.dp, end = 8.dp, top = 10.dp, bottom = 10.dp)
            .alpha(if (enabled) 1f else 0.45f),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(c.name, style = T.label, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Spacer(Modifier.weight(1f, fill = false).height(6.dp))
            Text(c.display(if (dragging) c.fromNorm(live) else c.value), style = T.value, maxLines = 1,
                modifier = Modifier.clickable { enter() })
        }
        KnobFace(norm, color, knob)
    }
}

/** On/off parameter: the cell is the switch. */
@Composable
fun ToggleCell(name: String, on: Boolean, color: Color, onToggle: () -> Unit, modifier: Modifier = Modifier) {
    Row(modifier.heightIn(min = 76.dp).background(C.cell).clickable(onClick = onToggle).padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(name, style = T.label, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Spacer(Modifier.height(6.dp))
            Text(if (on) "On" else "Off", style = T.value.copy(color = if (on) C.text else C.text3))
        }
        // A small switch: the thumb's side says on or off, not only the colour.
        Box(Modifier.size(width = 40.dp, height = 24.dp).clip(R4).background(if (on) color else C.high).padding(3.dp),
            contentAlignment = if (on) Alignment.CenterEnd else Alignment.CenterStart) {
            Box(Modifier.size(18.dp).clip(R4).background(if (on) C.onAccent else C.text3))
        }
    }
}

/** A choice between a few named values (wave shape, division, mode). */
@Composable
fun ChoiceCell(name: String, options: List<String>, selected: Int, color: Color, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    Column(modifier.background(C.cell).padding(12.dp)) {
        Text(name, style = T.label)
        Spacer(Modifier.height(8.dp))
        if (options.size <= 4) Segmented(options, selected, onSelect, fill = color)
        else Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            // a long list in rows of three, so every name stays readable on a phone
            options.chunked(3).forEachIndexed { r, row ->
                Segmented(row + List(3 - row.size) { "" }, (selected - 3 * r).takeIf { it in row.indices } ?: -1,
                    { i -> if (i < row.size) onSelect(3 * r + i) }, fill = color, blanks = true)
            }
        }
    }
}

@Composable
fun Segmented(options: List<String>, selected: Int, onSelect: (Int) -> Unit, modifier: Modifier = Modifier, fill: Color = C.accent,
              blanks: Boolean = false) {
    Row(modifier.fillMaxWidth().height(44.dp).clip(R4).background(if (blanks) Color.Transparent else C.bg),
        horizontalArrangement = Arrangement.spacedBy(2.dp)) {
        options.forEachIndexed { i, o ->
            if (blanks && o.isEmpty()) { Box(Modifier.weight(1f)); return@forEachIndexed }
            val on = i == selected
            val bg by androidx.compose.animation.animateColorAsState(if (on) fill else C.raised, label = "segment")
            Box(Modifier.weight(1f).height(44.dp).background(bg).clickable { onSelect(i) }.padding(horizontal = 4.dp),
                contentAlignment = Alignment.Center) {
                Text(o, style = T.label.copy(color = if (on) C.onAccent else C.text), maxLines = 1, overflow = TextOverflow.Ellipsis,
                    textAlign = TextAlign.Center)
            }
        }
    }
}

/**
 * Signal-chain block: the category icon in a square. On = icon and frame in the category colour,
 * bypassed = dimmed (like an unlit stomp LED), selected = white frame. Name underneath.
 */
@Composable
fun BlockTile(
    name: String, category: String, bypassed: Boolean, selected: Boolean, size: Dp,
    onClick: () -> Unit, onLongClick: () -> Unit, modifier: Modifier = Modifier,
) {
    val color = C.category(category)
    val click by rememberUpdatedState(onClick)
    val long by rememberUpdatedState(onLongClick)
    Column(modifier.width(size + 16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(
            Modifier.size(size).clip(R6).background(C.bg)
                .border(if (selected) 2.dp else 1.5.dp, if (selected) C.text else color.copy(alpha = if (bypassed) 0.3f else 1f), R6)
                .pointerInput(Unit) { detectTapGestures(onTap = { click() }, onLongPress = { long() }) },
            contentAlignment = Alignment.Center,
        ) {
            if (category == "nam") AmpHeadFace(color.copy(alpha = if (bypassed) 0.3f else 1f), size * 0.82f)
            else Icon(C.icon(category), name, tint = color.copy(alpha = if (bypassed) 0.3f else 1f), modifier = Modifier.size(size * 0.46f))
        }
        Spacer(Modifier.height(6.dp))
        Text(name, style = T.small.copy(color = when { selected -> C.text; bypassed -> C.text3; else -> C.text2 }),
            maxLines = 1, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center)
    }
}

/**
 * A NAM capture's block drawn as a small amp head: a control strip with knobs over a speaker grille, so the
 * amp stands out on a long chain. Same colour rules as the other blocks (dim when off).
 */
@Composable
fun AmpHeadFace(color: Color, size: Dp, modifier: Modifier = Modifier) {
    androidx.compose.foundation.Canvas(modifier.size(size)) {
        val w = this.size.width; val h = this.size.height
        val pad = w * 0.16f
        val body = androidx.compose.ui.geometry.Size(w - 2 * pad, h * 0.56f)
        val top = (h - body.height) / 2
        val st = w * 0.035f
        val r = androidx.compose.ui.geometry.CornerRadius(w * 0.06f)
        drawRoundRect(color, androidx.compose.ui.geometry.Offset(pad, top), body, r, style = androidx.compose.ui.graphics.drawscope.Stroke(st))
        // Control strip: a line under it and four knobs.
        val strip = top + body.height * 0.34f
        drawLine(color, androidx.compose.ui.geometry.Offset(pad, strip), androidx.compose.ui.geometry.Offset(w - pad, strip), st)
        for (i in 0 until 4) {
            val cx = pad + body.width * (0.2f + 0.2f * i)
            drawCircle(color, radius = w * 0.032f, center = androidx.compose.ui.geometry.Offset(cx, top + body.height * 0.17f))
        }
        // Grille: a few short horizontal lines.
        val g0 = strip + body.height * 0.16f
        val gStep = body.height * 0.13f
        for (i in 0 until 4) {
            val y = g0 + gStep * i
            if (y > top + body.height - st * 2) break
            drawLine(color.copy(alpha = color.alpha * 0.6f), androidx.compose.ui.geometry.Offset(pad + body.width * 0.12f, y),
                androidx.compose.ui.geometry.Offset(w - pad - body.width * 0.12f, y), st * 0.8f)
        }
    }
}

enum class Kind { Primary, Secondary, Danger }

@Composable
fun Btn(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, kind: Kind = Kind.Secondary, enabled: Boolean = true) {
    val bg = when (kind) { Kind.Primary -> C.accent; else -> C.raised }
    val fg = when (kind) { Kind.Primary -> C.onAccent; Kind.Danger -> C.bad; else -> C.text }
    Box(modifier.press(enabled, 0.97f, onClick = onClick).height(48.dp).clip(R4).background(bg)
        .alpha(if (enabled) 1f else 0.4f).padding(horizontal = 18.dp), contentAlignment = Alignment.Center) {
        Text(text, style = T.button.copy(color = fg), maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
fun IconBtn(icon: ImageVector, label: String, onClick: () -> Unit, tint: Color = C.text2, enabled: Boolean = true, modifier: Modifier = Modifier) {
    Box(modifier.size(48.dp).clip(CircleShape).clickable(enabled = enabled, onClick = onClick), contentAlignment = Alignment.Center) {
        Icon(icon, label, tint = if (enabled) tint else C.text3.copy(alpha = 0.5f), modifier = Modifier.size(24.dp))
    }
}

/** Section title in lists and settings: plain sentence case, set off by space, not decoration. */
@Composable
fun SectionHeader(text: String, modifier: Modifier = Modifier) {
    Text(text, style = T.heading, modifier = modifier.padding(top = 28.dp, bottom = 8.dp))
}

@Composable
fun Hairline(modifier: Modifier = Modifier) = Box(modifier.fillMaxWidth().height(1.dp).background(C.line))

/** Settings/list row: title, optional detail, optional value or chevron. Whole row is the target. */
@Composable
fun ListRow(
    title: String, modifier: Modifier = Modifier, detail: String? = null, value: String? = null,
    valueColor: Color = C.text2, chevron: Boolean = false, titleColor: Color = C.text, onClick: (() -> Unit)? = null,
    trailing: (@Composable () -> Unit)? = null,
) {
    Row(modifier.fillMaxWidth().heightIn(min = 56.dp).let { if (onClick != null) it.clickable(onClick = onClick) else it }
        .padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, style = T.body.copy(color = titleColor), maxLines = 2, overflow = TextOverflow.Ellipsis)
            detail?.let { Text(it, style = T.body2, maxLines = 3, overflow = TextOverflow.Ellipsis) }
        }
        value?.let { Text(it, style = T.value.copy(color = valueColor), maxLines = 1, modifier = Modifier.padding(start = 12.dp)) }
        trailing?.invoke()
        if (chevron) Icon(Icons.AutoMirrored.Outlined.KeyboardArrowRight, null, tint = C.text3, modifier = Modifier.padding(start = 4.dp))
    }
}

/** A plain on/off switch drawn like a hardware toggle LED bar. */
@Composable
fun Toggle(on: Boolean, onChange: (Boolean) -> Unit, color: Color = C.accent) {
    // the switch is 52 x 30 to look like hardware; the finger gets a full 60 x 48 around it. The thumb slides across.
    val x by animateFloatAsState(if (on) 1f else 0f, spring(dampingRatio = 0.7f, stiffness = 700f), label = "toggle")
    Box(Modifier.size(width = 60.dp, height = 48.dp).press(depth = 0.92f) { onChange(!on) }, contentAlignment = Alignment.Center) {
        Box(Modifier.size(width = 52.dp, height = 30.dp).clip(R4).background(if (on) color else C.high).padding(3.dp)) {
            Box(Modifier.offset { androidx.compose.ui.unit.IntOffset((22.dp.toPx() * x).toInt(), 0) }.size(24.dp).clip(R4)
                .background(if (on) C.onAccent else C.text3))
        }
    }
}

/**
 * A scroll bar you can grab, for panels whose cells take vertical drags themselves (knob cells): drag the
 * bar, or tap it to jump there. Shown only when the content is taller than the panel.
 */
@Composable
fun GrabScrollbar(state: ScrollState, modifier: Modifier = Modifier) {
    // Its room is kept even when there is nothing to scroll: the length is only known after the first layout, and
    // a bar that appears a frame later rewraps the text beside it.
    if (state.maxValue <= 0 || state.maxValue == Int.MAX_VALUE) { Box(modifier.width(28.dp).fillMaxHeight()); return }
    val scope = rememberCoroutineScope()
    Box(modifier.width(28.dp).fillMaxHeight()
        .pointerInput(state) {
            detectVerticalDragGestures { ch, dy ->
                ch.consume()
                state.dispatchRawDelta(dy * (size.height + state.maxValue) / size.height)
            }
        }
        .pointerInput(state) {
            detectTapGestures { p ->
                val h = size.height.toFloat(); val len = h * h / (h + state.maxValue)
                scope.launch { state.animateScrollTo(((p.y - len / 2) / (h - len) * state.maxValue).toInt()) }
            }
        }
        .drawBehind {
            val h = size.height; val len = h * h / (h + state.maxValue)
            val top = (h - len) * state.value / state.maxValue
            val w = 4.dp.toPx(); val x = (size.width - w) / 2
            drawRect(C.line, Offset(x, 0f), Size(w, h))
            drawRect(C.text3, Offset(x, top), Size(w, len))
        })
}

/**
 * A tap that feels like pressing hardware: the control sinks a little under the finger and springs back when it lets
 * go (a spring, not a timed curve, so a quick tap and a long press both feel right). Used on every switch, tile and
 * button in place of a plain clickable.
 */
@OptIn(ExperimentalFoundationApi::class)
fun Modifier.press(enabled: Boolean = true, depth: Float = 0.95f, onLong: (() -> Unit)? = null, onClick: () -> Unit): Modifier = composed {
    val src = remember { MutableInteractionSource() }
    val down by src.collectIsPressedAsState()
    val s by animateFloatAsState(if (down && enabled) depth else 1f, spring(dampingRatio = 0.5f, stiffness = 900f), label = "press")
    this.graphicsLayer { scaleX = s; scaleY = s }
        .combinedClickable(interactionSource = src, indication = ripple(), enabled = enabled, onLongClick = onLong, onClick = onClick)
}
