package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.text.TextStyle
import com.koubry.pistomporange.ChainGeo
import com.koubry.pistomporange.ChainPlan
import com.koubry.pistomporange.planChain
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
 * The board as lanes, like the rows on a Quad Cortex. Every lane starts at the interface input on its left
 * and ends at the outputs on its right, with its own "+" to grow it; a Split sends up to four lanes down the
 * screen and its Mixer brings them back. The "+" under everything starts a new lane from any input.
 * Tap a block to edit it; hold and drag to move it; hold and let go for its menu. Tap In or Out to pick the
 * jacks for that lane. Pinch to zoom; "Fit" goes back to fitting the chain on screen.
 * Positions come from [planChain], which scripts/chain-test checks off the phone.
 */
@Composable
fun ChainView(vm: PedalViewModel, modifier: Modifier = Modifier, bottomPad: Dp = 0.dp) {
    val wide = LocalWide.current && !LocalShort.current
    val plan = planChain(vm.blocks.toList(), vm.ins.toList())
    val base = if (wide) 76f else 58f
    // Unscaled size of the chain, to work out the zoom that fits it.
    fun dims(z: Float) = ChainGeo(plan, base * z, (base + 20f) * z, 26f * z, (base + 44f) * z, 64f)
    val unit = dims(1f)
    BoxWithConstraints(modifier.clipToBounds()) {
        val fit = minOf(maxWidth.value / (unit.width + 8f), (maxHeight.value - 24f) / unit.height).coerceIn(0.7f, 1f)
        val z = vm.chainZoom ?: fit
        val g = dims(z)
        val s = (base * z).dp
        val cw = ((base + 20f) * z).dp
        val byId = plan.blocks.associateBy { it.id }

        var dragId by remember { mutableStateOf<String?>(null) }
        var dragDx by remember { mutableFloatStateOf(0f) }
        var dragDy by remember { mutableFloatStateOf(0f) }
        var menuFor by remember { mutableStateOf<Block?>(null) }
        var jackFor by remember { mutableStateOf<JackTarget?>(null) }
        val density = LocalDensity.current.density
        val stepPx = (g.x(1) - g.x(0)) * density
        val drag = byId[dragId]
        val target = drag?.let { (it.col + (dragDx / stepPx).roundToInt()).coerceIn(0, maxOf(0, plan.cols - 1)) } ?: -1
        val line = C.text3
        val accent = C.accent
        val fitNow by rememberUpdatedState(fit)
        val label = T.small.copy(fontSize = T.small.fontSize * z.coerceAtLeast(0.8f))

        Box(Modifier.fillMaxSize()
            .pointerInput(Unit) {
                // Two fingers zoom; one finger still scrolls and drags blocks.
                awaitEachGesture {
                    awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                    do {
                        val e = awaitPointerEvent(PointerEventPass.Initial)
                        if (e.changes.count { it.pressed } >= 2) {
                            val k = e.calculateZoom()
                            if (k != 1f) vm.chainZoom = ((vm.chainZoom ?: fitNow) * k).coerceIn(0.5f, 1.6f)
                            e.changes.forEach { it.consume() }
                        }
                    } while (e.changes.any { it.pressed })
                }
            }
            .verticalScroll(rememberScrollState(), enabled = dragId == null)
            .horizontalScroll(rememberScrollState(), enabled = dragId == null)
            .padding(top = 16.dp, bottom = 8.dp + bottomPad)) {
            Box(Modifier.width(g.width.dp).height(g.height.dp + 24.dp).drawBehind {
                val st = 1.5.dp.toPx()
                plan.wires.forEach { w ->
                    g.path(w).zipWithNext().forEach { (a, b) ->
                        drawLine(line, Offset(a.first * density, a.second * density), Offset(b.first * density, b.second * density), st)
                    }
                }
                if (drag != null && target != drag.col) {
                    val bx = (if (target > drag.col) g.right(target) + 13f * z else g.left(target) - 13f * z) * density
                    drawLine(accent, Offset(bx, 0f), Offset(bx, size.height), 3.dp.toPx())
                }
            }) {
                plan.starts.forEach { st ->
                    JackLabel(jackLabel(st.jacks, true), label, Modifier.offset(0.dp, g.top(st.row).dp).width(g.io.dp).height(s)) {
                        jackFor = JackTarget(true, st.block)
                    }
                }
                plan.blocks.forEach { b ->
                    val dragging = dragId == b.id
                    Box(Modifier.offset(g.x(b.col).dp, g.top(b.row).dp).zIndex(if (dragging) 1f else 0f)
                        .graphicsLayer { if (dragging) { translationX = dragDx; translationY = dragDy; scaleX = 1.08f; scaleY = 1.08f } }) {
                        DraggableBlock(vm, b, s, cw, label, dragging,
                            onLift = { dragId = b.id; dragDx = 0f; dragDy = 0f },
                            onDrag = { dx, dy -> dragDx += dx; dragDy += dy },
                            onDrop = {
                                val moved = (dragDx / stepPx).roundToInt()
                                val far = kotlin.math.abs(dragDx) > stepPx * 0.35f || kotlin.math.abs(dragDy) > stepPx * 0.35f
                                dragId = null; dragDx = 0f; dragDy = 0f
                                if (!far) menuFor = b else if (moved != 0) vm.moveBy(b.id, moved)
                            },
                            onCancel = { dragId = null; dragDx = 0f; dragDy = 0f })
                        DropdownMenu(menuFor == b, { menuFor = null }, containerColor = C.raised) { BlockMenu(vm, vm.blocks.firstOrNull { it.id == b.id } ?: b) { menuFor = null } }
                    }
                }
                plan.adds.forEach { a ->
                    AddTile(a.label, s, cw, label, Modifier.offset(g.x(a.col).dp, g.top(a.row).dp)) {
                        val e = a.empty
                        vm.startAdd(if (e != null) PedalViewModel.AddTarget.NewLane(e.inputs, e.outputs) else PedalViewModel.AddTarget.After(a.after, a.lane))
                    }
                }
                plan.empties.forEach { e ->
                    JackLabel(jackLabel(e.inputs, true), label, Modifier.offset(0.dp, g.top(e.row).dp).width(g.io.dp).height(s)) {
                        jackFor = JackTarget(true, null, e)
                    }
                    JackLabel(jackLabel(e.outputs, false), label, Modifier.offset(g.x(plan.cols + 1).dp, g.top(e.row).dp).width(g.io.dp).height(s)) {
                        jackFor = JackTarget(false, null, e)
                    }
                }
                plan.ends.forEach { e ->
                    JackLabel(jackLabel(e.jacks, false), label, Modifier.offset(g.x(plan.cols + 1).dp, g.top(e.row).dp).width(g.io.dp).height(s)) {
                        jackFor = JackTarget(false, e.block)
                    }
                }
                AddTile("", s, cw, label, Modifier.offset(g.x(0).dp, g.top(plan.newLaneRow).dp + 24.dp), description = "New lane") { jackFor = JackTarget(true, null) }
            }
        }
        if (vm.chainZoom != null) {
            Text("Fit", style = T.button.copy(color = C.text2), modifier = Modifier.align(Alignment.BottomEnd).padding(end = 12.dp, bottom = 12.dp + bottomPad)
                .clip(R4).background(C.cell).clickable { vm.chainZoom = null }.padding(horizontal = 12.dp, vertical = 6.dp))
        }
        if (vm.boardLoading) Text("Loading preset", style = T.small, modifier = Modifier.align(Alignment.TopStart).padding(start = 16.dp))
        jackFor?.let { t -> JackSheet(vm, t) { jackFor = null } }
    }
}

/** Which end of which lane the jack sheet edits: a lane's first or last [block], an [empty] lane, or neither = a new lane. */
data class JackTarget(val input: Boolean, val block: String?, val empty: ChainPlan.EmptyLane? = null)

@Composable
private fun JackLabel(text: String, style: TextStyle, modifier: Modifier, onClick: () -> Unit) {
    Box(modifier.clip(R4).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Text(text, style = style.copy(color = C.text), textAlign = TextAlign.Center, modifier = Modifier.background(C.bg).padding(2.dp))
    }
}

@Composable
private fun AddTile(label: String, s: Dp, cw: Dp, style: TextStyle, modifier: Modifier, description: String = label, onClick: () -> Unit) {
    Column(modifier.width(cw), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(s).clip(R6).background(C.bg).border(1.dp, C.line, R6).clickable(onClick = onClick),
            contentAlignment = Alignment.Center) { Icon(Icons.Outlined.Add, description, tint = C.text2, modifier = Modifier.size(s * 0.4f)) }
        if (label.isNotEmpty()) {
            Spacer(Modifier.height(6.dp))
            Text(label, style = style, maxLines = 1)
        }
    }
}

@Composable
private fun DraggableBlock(
    vm: PedalViewModel, b: Block, size: Dp, cw: Dp, style: TextStyle, dragging: Boolean,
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
    Column(Modifier.width(cw), horizontalAlignment = Alignment.CenterHorizontally) {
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
        Text(b.name, style = style.copy(color = when { selected -> C.text; b.bypassed -> C.text3; else -> C.text2 }),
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
 * Interface jacks for a lane: which input(s) feed it, or which output(s) it plays to. With no block it
 * starts a new lane: pick an input and outputs, then the first effect.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun JackSheet(vm: PedalViewModel, t: JackTarget, onDismiss: () -> Unit) {
    val empty = t.empty
    val newLane = t.block == null && empty == null
    val input = t.input
    val ins = vm.hwIns.sortedBy(::jackNo)
    val outs = vm.hwOuts.sortedBy(::jackNo)
    val inChoices = ins.map { listOf(it) } + ins.chunked(2).filter { it.size == 2 }
    val outChoices = outs.chunked(2).filter { it.size == 2 } + outs.map { listOf(it) }
    val usedIns = vm.ins.filter { it.links.isNotEmpty() }.map { it.id }.toSet()
    var pickIn by remember { mutableStateOf(listOfNotNull(ins.firstOrNull { it !in usedIns } ?: ins.firstOrNull())) }
    var pickOut by remember { mutableStateOf(outs.take(2)) }
    val curIn = empty?.inputs ?: vm.ins.filter { t.block != null && t.block in it.links }.map { it.id }.sorted()
    val curOut = empty?.outputs ?: vm.blocks.firstOrNull { it.id == t.block }?.next?.filter(::isOut)?.sorted() ?: emptyList()
    fun pickInput(c: List<String>) {
        when {
            empty != null -> vm.changeEmptyLane(empty.inputs, empty.outputs, c, empty.outputs)
            t.block != null -> vm.setInput(t.block, c)
        }
    }
    fun pickOutput(c: List<String>) {
        when {
            empty != null -> vm.changeEmptyLane(empty.inputs, empty.outputs, empty.inputs, c)
            t.block != null -> vm.setOutput(t.block, c)
        }
    }
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = C.cell, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).navigationBarsPadding().padding(bottom = 16.dp)) {
            Text(when { newLane -> "New lane"; input -> "Input for this lane"; else -> "Output for this lane" }, style = T.title)
            Text(when {
                newLane -> "A lane of its own, for a second instrument or a mic. Until you add an effect it plays the input as it is."
                input -> "Which interface input feeds this lane. Picking two mixes them together."
                else -> "Which interface outputs this lane plays to. A pair plays in stereo."
            }, style = T.body2, modifier = Modifier.padding(top = 4.dp, bottom = 8.dp))
            if (newLane || input) {
                if (newLane) Text("Input", style = T.label, modifier = Modifier.padding(top = 8.dp))
                inChoices.forEach { c ->
                    val on = if (newLane) c == pickIn else curIn == c.sorted()
                    ListRow(jackLabel(c, true), titleColor = if (on) C.accent else C.text,
                        onClick = { if (newLane) pickIn = c else { pickInput(c); onDismiss() } })
                    Hairline()
                }
            }
            if (newLane || !input) {
                if (newLane) Text("Output", style = T.label, modifier = Modifier.padding(top = 16.dp))
                outChoices.forEach { c ->
                    val on = if (newLane) c == pickOut else curOut == c.sorted()
                    ListRow(jackLabel(c, false), detail = if (c.size == 2) "Stereo" else "Mono", titleColor = if (on) C.accent else C.text,
                        onClick = { if (newLane) pickOut = c else { pickOutput(c); onDismiss() } })
                    Hairline()
                }
            }
            if (newLane) Btn("Add lane", { onDismiss(); vm.changeEmptyLane(emptyList(), emptyList(), pickIn, pickOut) },
                Modifier.fillMaxWidth().padding(top = 16.dp), kind = Kind.Primary, enabled = pickIn.isNotEmpty() && pickOut.isNotEmpty())
            if (empty != null) Btn("Remove this lane", { onDismiss(); vm.changeEmptyLane(empty.inputs, empty.outputs, emptyList(), emptyList()) },
                Modifier.fillMaxWidth().padding(top = 16.dp), kind = Kind.Danger)
        }
    }
}
