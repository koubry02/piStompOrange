package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material3.DropdownMenu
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.zIndex
import com.koubry.pistomporange.Block
import com.koubry.pistomporange.PedalViewModel
import kotlin.math.roundToInt

/**
 * The signal chain, left to right, with parallel paths stacked underneath (like Helix and Quad Cortex).
 * Cables are drawn between stages: where a stage has several blocks the cable splits, and it joins again
 * at the next stage. Tap a block to edit it. Hold it, then drag sideways to move it (an orange line marks
 * where it lands); hold and let go without moving for its menu.
 */
@Composable
fun ChainView(vm: PedalViewModel) {
    val wide = LocalWide.current && !LocalShort.current
    val s = if (wide) 80.dp else 60.dp          // block frame
    val cw = s + 20.dp                           // block column incl. name
    val gap = 22.dp
    val rowH = s + 40.dp
    val io = 40.dp
    val cols = vm.blocks.groupBy { it.col }.toSortedMap().values.map { col -> col.sortedBy { it.row } }
    val rows = (cols.maxOfOrNull { it.size } ?: 1).coerceAtLeast(1)
    val n = cols.size
    fun x(c: Int) = io + gap + (cw + gap) * c          // left of column c
    val addX = x(n)
    val outX = addX + cw + gap
    val width = outX + io
    val height = rowH * rows

    var dragId by remember { mutableStateOf<String?>(null) }
    var dragDx by remember { mutableFloatStateOf(0f) }
    var dragDy by remember { mutableFloatStateOf(0f) }
    var menuFor by remember { mutableStateOf<Block?>(null) }
    val density = LocalDensity.current
    val stepPx = with(density) { (cw + gap).toPx() }
    val dragCol = cols.indexOfFirst { c -> c.any { it.id == dragId } }
    val target = if (dragCol >= 0) (dragCol + (dragDx / stepPx).roundToInt()).coerceIn(0, n - 1) else -1
    val line = C.text3
    val accent = C.accent

    Box(Modifier.horizontalScroll(rememberScrollState(), enabled = dragId == null).padding(top = 18.dp, bottom = 8.dp)) {
        Box(Modifier.width(width).height(height).drawBehind {
            val st = 1.5.dp.toPx()
            val half = s.toPx() / 2
            val frameInset = (cw - s).toPx() / 2
            fun cy(r: Int) = rowH.toPx() * r + half
            fun left(c: Int) = x(c).toPx() + frameInset
            fun right(c: Int) = x(c).toPx() + frameInset + s.toPx()
            // stages: input, columns, then the Add slot; each joins the next through a bus between them
            val stages = listOf(listOf(0) to io.toPx()) + cols.mapIndexed { c, col -> col.indices.toList() to right(c) }
            val lefts = (0 until n).map { left(it) } + (addX.toPx() + frameInset)
            for (i in 0..n) {
                val (fromRows, fromX) = stages[i]
                val toRows = if (i < n) cols[i].indices.toList() else listOf(0)
                val toX = lefts[i]
                val bus = (fromX + toX) / 2
                fromRows.forEach { r -> drawLine(line, Offset(fromX, cy(r)), Offset(bus, cy(r)), st) }
                val ys = (fromRows + toRows).map { cy(it) }
                if (ys.max() > ys.min()) drawLine(line, Offset(bus, ys.min()), Offset(bus, ys.max()), st)
                toRows.forEach { r -> drawLine(line, Offset(bus, cy(r)), Offset(toX, cy(r)), st) }
            }
            drawLine(line, Offset(addX.toPx() + frameInset + s.toPx(), cy(0)), Offset(outX.toPx(), cy(0)), st)
            if (target >= 0 && target != dragCol) {
                val bx = if (target > dragCol) right(target) + gap.toPx() / 2 else left(target) - gap.toPx() / 2
                drawLine(accent, Offset(bx, 0f), Offset(bx, size.height - 30.dp.toPx()), 3.dp.toPx())
            }
        }) {
            Label("In", Modifier.offset(0.dp, 0.dp).width(io).height(s))
            cols.forEachIndexed { c, col ->
                col.forEachIndexed { r, b ->
                    val dragging = dragId == b.id
                    Box(Modifier.offset(x(c), rowH * r).zIndex(if (dragging) 1f else 0f)
                        .graphicsLayer { if (dragging) { translationX = dragDx; translationY = dragDy; scaleX = 1.08f; scaleY = 1.08f } }) {
                        DraggableBlock(vm, b, s, dragging,
                            onLift = { dragId = b.id; dragDx = 0f; dragDy = 0f },
                            onDrag = { dx, dy -> dragDx += dx; dragDy += dy },
                            onDrop = {
                                val moved = (dragDx / stepPx).roundToInt()
                                val far = kotlin.math.abs(dragDx) > stepPx * 0.35f || kotlin.math.abs(dragDy) > stepPx * 0.35f
                                dragId = null; dragDx = 0f; dragDy = 0f
                                if (!far) menuFor = b
                                else if (moved != 0) vm.moveBy(b.id, (c + moved).coerceIn(0, n - 1) - c)
                            },
                            onCancel = { dragId = null; dragDx = 0f; dragDy = 0f })
                        DropdownMenu(menuFor == b, { menuFor = null }, containerColor = C.raised) {
                            BlockMenu(vm, b) { menuFor = null }
                        }
                    }
                }
            }
            Column(Modifier.offset(addX, 0.dp).width(cw), horizontalAlignment = Alignment.CenterHorizontally) {
                Box(Modifier.size(s).clip(R6).background(C.bg).border(1.dp, C.line, R6)
                    .clickable { vm.startAdd(vm.blocks.lastOrNull { it.row == 0 }?.id, parallel = false) },
                    contentAlignment = Alignment.Center) { Icon(Icons.Outlined.Add, "Add an effect at the end", tint = C.text2) }
                Spacer(Modifier.height(6.dp))
                Text("Add", style = T.small)
            }
            Label("Out", Modifier.offset(outX, 0.dp).width(io).height(s))
        }
    }
    if (vm.boardLoading) Text("Loading preset", style = T.small, modifier = Modifier.padding(start = 16.dp))
}

@Composable
private fun Label(text: String, modifier: Modifier) {
    Box(modifier, contentAlignment = Alignment.Center) { Text(text, style = T.small.copy(color = C.text2)) }
}

@Composable
private fun DraggableBlock(
    vm: PedalViewModel, b: Block, size: Dp, dragging: Boolean,
    onLift: () -> Unit, onDrag: (Float, Float) -> Unit, onDrop: () -> Unit, onCancel: () -> Unit,
) {
    val haptics = LocalHapticFeedback.current
    val color = C.category(b.category)
    val selected = vm.selected == b.id
    val lift by rememberUpdatedState(onLift)
    val drag by rememberUpdatedState(onDrag)
    val drop by rememberUpdatedState(onDrop)
    val cancel by rememberUpdatedState(onCancel)
    var releasedAt by remember { mutableStateOf(0L) }
    Column(Modifier.width(size + 20.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(
            Modifier.size(size).clip(R6).background(if (dragging) C.raised else C.bg)
                .border(if (selected || dragging) 2.dp else 1.5.dp,
                    if (selected || dragging) C.text else color.copy(alpha = if (b.bypassed) 0.3f else 1f), R6)
                .pointerInput(b.id) {
                    detectTapGestures(onTap = { if (System.currentTimeMillis() - releasedAt > 400) vm.select(b.id) })
                }
                .pointerInput(b.id) {
                    detectDragGesturesAfterLongPress(
                        onDragStart = { haptics.performHapticFeedback(HapticFeedbackType.LongPress); lift() },
                        onDrag = { ch, d -> ch.consume(); drag(d.x, d.y) },
                        onDragEnd = { releasedAt = System.currentTimeMillis(); drop() },
                        onDragCancel = { releasedAt = System.currentTimeMillis(); cancel() },
                    )
                },
            contentAlignment = Alignment.Center,
        ) {
            Icon(C.icon(b.category), b.name, tint = color.copy(alpha = if (b.bypassed) 0.3f else 1f), modifier = Modifier.size(size * 0.46f))
        }
        Spacer(Modifier.height(6.dp))
        Text(b.name, style = T.small.copy(color = when { selected -> C.text; b.bypassed -> C.text3; else -> C.text2 }),
            maxLines = 1, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center)
    }
}

/** Same menu from a long press on the block and from the editor's ⋮. */
@Composable
fun BlockMenu(vm: PedalViewModel, b: Block, close: () -> Unit) {
    MenuItem(if (b.bypassed) "Turn on" else "Turn off") { close(); vm.setBypass(b.id, !b.bypassed) }
    MenuItem("Add effect after") { close(); vm.startAdd(b.id, parallel = false) }
    MenuItem("Add effect in parallel") { close(); vm.startAdd(b.id, parallel = true) }
    MenuItem("Move left") { close(); vm.moveBlock(b.id, -1) }
    MenuItem("Move right") { close(); vm.moveBlock(b.id, 1) }
    MenuItem("Remove", C.bad) { close(); vm.confirmRemove = b }
}
