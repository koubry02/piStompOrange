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
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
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

private fun isOut(id: String) = id.startsWith("/graph/playback_")
private fun jackNo(id: String) = Regex("_(\\d+)$").find(id)?.groupValues?.get(1)?.toInt() ?: 0

/** "Out 1/2" for a stereo pair, "In 1 + 2" for two inputs mixed into one lane. */
fun jackLabel(ids: List<String>, input: Boolean): String {
    val n = ids.map(::jackNo).sorted()
    if (n.isEmpty()) return if (input) "No input" else "No output"
    return if (input) "In " + n.joinToString(" + ") else "Out " + n.joinToString("/")
}

/**
 * The board as lanes, like the rows on a Quad Cortex. Every interface input in use starts a lane at the
 * left; a Split sends up to four lanes down the screen and its Mixer brings them back together; lanes end
 * at the interface outputs on the right. The cables are the real connections.
 * Tap a block to edit it; hold and drag to move it; hold and let go for its menu. Tap In or Out to pick
 * the jacks for that lane; "+" adds an effect at the end of a lane or on an empty lane.
 */
@Composable
fun ChainView(vm: PedalViewModel) {
    val wide = LocalWide.current && !LocalShort.current
    val s = if (wide) 76.dp else 58.dp
    val cw = s + 20.dp
    val gap = 26.dp
    val rowH = s + 44.dp
    val io = 56.dp
    val blocks = vm.blocks.toList()
    val byId = blocks.associateBy { it.id }
    val nCols = (blocks.maxOfOrNull { it.col } ?: -1) + 1
    val placeholders = blocks.filter { it.isSplit }.flatMap { sp -> sp.lanes.filter { it.empty }.map { sp to it } }
    val rowCount = maxOf(blocks.maxOfOrNull { it.row } ?: 0, placeholders.maxOfOrNull { it.second.row } ?: 0) + 1
    fun x(c: Int) = io + gap + (cw + gap) * c
    val endX = x(nCols)
    val outX = endX + cw + gap
    val width = outX + io
    val height = rowH * rowCount
    val outRows = vm.outs.filter { it.row != null && it.links.isNotEmpty() }.groupBy { it.row!! }
    val inRows = vm.ins.filter { it.row != null && it.links.isNotEmpty() }.groupBy { it.row!! }

    var dragId by remember { mutableStateOf<String?>(null) }
    var dragDx by remember { mutableFloatStateOf(0f) }
    var dragDy by remember { mutableFloatStateOf(0f) }
    var menuFor by remember { mutableStateOf<Block?>(null) }
    var jackFor by remember { mutableStateOf<Pair<Boolean, Int>?>(null) }   // (input?, row); row -1 = new lane
    val stepPx = with(LocalDensity.current) { (cw + gap).toPx() }
    val drag = byId[dragId]
    val target = drag?.let { (it.col + (dragDx / stepPx).roundToInt()).coerceIn(0, maxOf(0, nCols - 1)) } ?: -1
    val line = C.text3
    val accent = C.accent

    Column {
        Box(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState(), enabled = dragId == null).padding(top = 16.dp, bottom = 4.dp)) {
            Box(Modifier.width(width).height(height).drawBehind {
                val st = 1.5.dp.toPx()
                val inset = (cw - s).toPx() / 2
                val g = gap.toPx()
                fun cy(r: Int) = rowH.toPx() * r + s.toPx() / 2
                fun left(c: Int) = x(c).toPx() + inset
                fun right(c: Int) = x(c).toPx() + inset + s.toPx()
                fun wire(x1: Float, y1: Float, x2: Float, y2: Float, fanOut: Boolean) {
                    if (y1 == y2) { drawLine(line, Offset(x1, y1), Offset(x2, y2), st); return }
                    val xm = if (fanOut) x1 + g / 2 else x2 - g / 2
                    drawLine(line, Offset(x1, y1), Offset(xm, y1), st)
                    drawLine(line, Offset(xm, y1), Offset(xm, y2), st)
                    drawLine(line, Offset(xm, y2), Offset(x2, y2), st)
                }
                vm.ins.forEach { j -> j.links.mapNotNull { byId[it] }.forEach { b -> wire(io.toPx(), cy(j.row ?: b.row), left(b.col), cy(b.row), true) } }
                blocks.forEach { b ->
                    if (b.isSplit) b.lanes.forEach { l ->
                        if (l.empty) {
                            val m = byId[b.mixer] ?: return@forEach
                            wire(right(b.col), cy(b.row), left(b.col + 1), cy(l.row), true)
                            wire(right(b.col + 1), cy(l.row), left(m.col), cy(m.row), false)
                        } else l.next.mapNotNull { byId[it] }.forEach { t -> wire(right(b.col), cy(b.row), left(t.col), cy(t.row), true) }
                    } else b.next.forEach { n ->
                        val t = byId[n]
                        if (t != null) wire(right(b.col), cy(b.row), left(t.col), cy(t.row), false)
                        else if (isOut(n)) wire(right(b.col), cy(b.row), endX.toPx() + inset, cy(b.row), false)
                    }
                }
                outRows.keys.forEach { r -> drawLine(line, Offset(endX.toPx() + inset + s.toPx(), cy(r)), Offset(outX.toPx(), cy(r)), st) }
                if (drag != null && target != drag.col) {
                    val bx = if (target > drag.col) right(target) + g / 2 else left(target) - g / 2
                    drawLine(accent, Offset(bx, 0f), Offset(bx, size.height - 30.dp.toPx()), 3.dp.toPx())
                }
            }) {
                inRows.forEach { (r, jacks) ->
                    JackLabel(jackLabel(jacks.map { it.id }, true), Modifier.offset(0.dp, rowH * r).width(io).height(s)) { jackFor = true to r }
                }
                blocks.forEach { b ->
                    val dragging = dragId == b.id
                    Box(Modifier.offset(x(b.col), rowH * b.row).zIndex(if (dragging) 1f else 0f)
                        .graphicsLayer { if (dragging) { translationX = dragDx; translationY = dragDy; scaleX = 1.08f; scaleY = 1.08f } }) {
                        DraggableBlock(vm, b, s, dragging,
                            onLift = { dragId = b.id; dragDx = 0f; dragDy = 0f },
                            onDrag = { dx, dy -> dragDx += dx; dragDy += dy },
                            onDrop = {
                                val moved = (dragDx / stepPx).roundToInt()
                                val far = kotlin.math.abs(dragDx) > stepPx * 0.35f || kotlin.math.abs(dragDy) > stepPx * 0.35f
                                dragId = null; dragDx = 0f; dragDy = 0f
                                if (!far) menuFor = b else if (moved != 0) vm.moveBy(b.id, moved)
                            },
                            onCancel = { dragId = null; dragDx = 0f; dragDy = 0f })
                        DropdownMenu(menuFor == b, { menuFor = null }, containerColor = C.raised) { BlockMenu(vm, b) { menuFor = null } }
                    }
                }
                placeholders.forEach { (sp, lane) ->
                    AddTile("Lane ${lane.letter}", s, cw, Modifier.offset(x(sp.col + 1), rowH * lane.row)) {
                        vm.startAdd(PedalViewModel.AddTarget.After(sp.id, lane.lane))
                    }
                }
                outRows.forEach { (r, jacks) ->
                    val last = jacks.flatMap { it.links }.firstOrNull { byId[it]?.row == r } ?: jacks.first().links.first()
                    AddTile("Add", s, cw, Modifier.offset(endX, rowH * r)) { vm.startAdd(PedalViewModel.AddTarget.After(last)) }
                    JackLabel(jackLabel(jacks.map { it.id }, false), Modifier.offset(outX, rowH * r).width(io).height(s)) { jackFor = false to r }
                }
            }
        }
        if (vm.boardLoading) Text("Loading preset", style = T.small, modifier = Modifier.padding(start = 16.dp))
        Text("New lane from another input", style = T.button.copy(color = C.text2),
            modifier = Modifier.padding(start = 8.dp).clip(R4).clickable { jackFor = true to -1 }.padding(8.dp))
    }
    jackFor?.let { (input, row) -> JackSheet(vm, input, row) { jackFor = null } }
}

@Composable
private fun JackLabel(text: String, modifier: Modifier, onClick: () -> Unit) {
    Box(modifier.clip(R4).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Text(text, style = T.small.copy(color = C.text), textAlign = TextAlign.Center, modifier = Modifier.background(C.bg).padding(2.dp))
    }
}

@Composable
private fun AddTile(label: String, s: Dp, cw: Dp, modifier: Modifier, onClick: () -> Unit) {
    Column(modifier.width(cw), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(s).clip(R6).background(C.bg).border(1.dp, C.line, R6).clickable(onClick = onClick),
            contentAlignment = Alignment.Center) { Icon(Icons.Outlined.Add, label, tint = C.text2) }
        Spacer(Modifier.height(6.dp))
        Text(label, style = T.small)
    }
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
    var releasedAt by remember { mutableLongStateOf(0L) }
    val routing = b.isSplit || b.isMixer
    val shape = if (routing) R4 else R6
    Column(Modifier.width(size + 20.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(
            Modifier.size(size).clip(shape).background(if (dragging) C.raised else if (routing) C.cell else C.bg)
                .border(if (selected || dragging) 2.dp else 1.5.dp,
                    if (selected || dragging) C.text else color.copy(alpha = if (b.bypassed) 0.3f else if (routing) 0.45f else 1f), shape)
                .pointerInput(b.id) { detectTapGestures(onTap = { if (System.currentTimeMillis() - releasedAt > 400) vm.select(b.id) }) }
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

/** The Split whose section a block sits in, and the lane it is on. */
fun PedalViewModel.sectionOf(b: Block): Pair<Block, Int>? {
    if (b.isSplit || b.isMixer) return null
    return blocks.filter { it.isSplit }.firstNotNullOfOrNull { sp ->
        val mx = blocks.firstOrNull { it.id == sp.mixer } ?: return@firstNotNullOfOrNull null
        if (b.col <= sp.col || b.col >= mx.col) null else sp.lanes.firstOrNull { it.row == b.row }?.let { sp to it.lane }
    }
}

/** Same menu from a long press on the block and from the editor's ⋮. */
@Composable
fun BlockMenu(vm: PedalViewModel, b: Block, close: () -> Unit) {
    when {
        b.isSplit -> {
            b.lanes.forEach { l -> MenuItem("Add effect on lane ${l.letter}") { close(); vm.startAdd(PedalViewModel.AddTarget.After(b.id, l.lane)) } }
            if (b.lanes.size < 4) MenuItem("Add a lane") { close(); vm.addLane(b.id) }
            b.lanes.filter { it.lane > 0 }.forEach { l -> MenuItem("Remove lane ${l.letter}", C.bad) { close(); vm.confirmLane = b to l.lane } }
            MenuItem("Move split left") { close(); vm.moveBlock(b.id, -1) }
            MenuItem("Move split right") { close(); vm.moveBlock(b.id, 1) }
            MenuItem("Remove lanes, keep lane A", C.bad) { close(); vm.confirmRemove = b }
        }
        b.isMixer -> {
            MenuItem("Move mixer left") { close(); vm.moveBlock(b.id, -1) }
            MenuItem("Move mixer right") { close(); vm.moveBlock(b.id, 1) }
            MenuItem("Add effect after") { close(); vm.startAdd(PedalViewModel.AddTarget.After(b.id)) }
            MenuItem("Remove lanes, keep lane A", C.bad) { close(); vm.confirmRemove = b }
        }
        else -> {
            MenuItem(if (b.bypassed) "Turn on" else "Turn off") { close(); vm.setBypass(b.id, !b.bypassed) }
            MenuItem("Add effect after") { close(); vm.startAdd(PedalViewModel.AddTarget.After(b.id)) }
            val sec = vm.sectionOf(b)
            if (sec == null) MenuItem("Split into lanes here") { close(); vm.splitAt(b.id) }
            else sec.first.lanes.filter { it.lane != sec.second }.forEach { l ->
                MenuItem("Move to lane ${l.letter}") { close(); vm.toLane(b.id, sec.first.id, l.lane) }
            }
            MenuItem("Move left") { close(); vm.moveBlock(b.id, -1) }
            MenuItem("Move right") { close(); vm.moveBlock(b.id, 1) }
            MenuItem("Remove", C.bad) { close(); vm.confirmRemove = b }
        }
    }
}

/**
 * Interface jacks for a lane: which input(s) feed it, or which output(s) it plays to. With row -1 it
 * starts a new lane: pick an input and an output, then the first effect.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun JackSheet(vm: PedalViewModel, input: Boolean, row: Int, onDismiss: () -> Unit) {
    val newLane = row < 0
    val first = vm.ins.filter { it.row == row }.flatMap { it.links }.firstOrNull()
    val last = vm.outs.filter { it.row == row }.flatMap { it.links }.firstOrNull { id -> vm.blocks.any { it.id == id && it.row == row } }
        ?: vm.outs.filter { it.row == row }.flatMap { it.links }.firstOrNull()
    val ins = vm.hwIns.sortedBy(::jackNo)
    val outs = vm.hwOuts.sortedBy(::jackNo)
    val inChoices = ins.map { listOf(it) } + ins.chunked(2).filter { it.size == 2 }
    val outChoices = outs.chunked(2).filter { it.size == 2 } + outs.map { listOf(it) }
    var pickIn by remember { mutableStateOf(listOfNotNull(ins.getOrNull(1) ?: ins.firstOrNull())) }
    var pickOut by remember { mutableStateOf(outs.take(2)) }
    val curIn = vm.ins.filter { first != null && first in it.links }.map { it.id }.sorted()
    val curOut = vm.outs.filter { last != null && last in it.links }.map { it.id }.sorted()
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = C.cell, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).navigationBarsPadding().padding(bottom = 16.dp)) {
            Text(when { newLane -> "New lane"; input -> "Input for this lane"; else -> "Output for this lane" }, style = T.title)
            Text(when {
                newLane -> "A lane of its own from another input, for a second instrument or a mic, to the outputs you pick."
                input -> "Which interface input feeds this lane. Picking two mixes them together."
                else -> "Which interface outputs this lane plays to. A pair plays in stereo."
            }, style = T.body2, modifier = Modifier.padding(top = 4.dp, bottom = 8.dp))
            if (newLane || input) {
                if (newLane) Text("Input", style = T.label, modifier = Modifier.padding(top = 8.dp))
                inChoices.forEach { c ->
                    val on = if (newLane) c == pickIn else curIn == c.sorted()
                    ListRow(jackLabel(c, true), titleColor = if (on) C.accent else C.text,
                        onClick = { if (newLane) pickIn = c else { first?.let { vm.setInput(it, c) }; onDismiss() } })
                    Hairline()
                }
            }
            if (newLane || !input) {
                if (newLane) Text("Output", style = T.label, modifier = Modifier.padding(top = 16.dp))
                outChoices.forEach { c ->
                    val on = if (newLane) c == pickOut else curOut == c.sorted()
                    ListRow(jackLabel(c, false), detail = if (c.size == 2) "Stereo" else "Mono", titleColor = if (on) C.accent else C.text,
                        onClick = { if (newLane) pickOut = c else { last?.let { vm.setOutput(it, c) }; onDismiss() } })
                    Hairline()
                }
            }
            if (newLane) Btn("Choose the first effect", { onDismiss(); vm.startAdd(PedalViewModel.AddTarget.NewLane(pickIn, pickOut)) },
                Modifier.fillMaxWidth().padding(top = 16.dp), kind = Kind.Primary, enabled = pickIn.isNotEmpty() && pickOut.isNotEmpty())
        }
    }
}
