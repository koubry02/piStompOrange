package com.koubry.pistomporange.ui

import androidx.compose.foundation.background
import androidx.compose.animation.core.AnimationState
import androidx.compose.animation.core.DecayAnimationSpec
import androidx.compose.animation.core.animate
import androidx.compose.animation.core.animateDecay
import androidx.compose.animation.core.tween
import androidx.compose.animation.splineBasedDecay
import androidx.compose.foundation.gestures.calculateCentroid
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.layout.wrapContentSize
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.input.pointer.positionChange
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.Velocity
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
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
import androidx.compose.ui.text.TextStyle
import com.koubry.pistomporange.ChainGeo
import com.koubry.pistomporange.ChainMath
import com.koubry.pistomporange.ChainPlan
import com.koubry.pistomporange.planChain
import com.koubry.pistomporange.wrapped
import com.koubry.pistomporange.dropLane
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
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
import androidx.compose.material.icons.automirrored.outlined.ArrowForward
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.SubdirectoryArrowRight
import androidx.compose.material.icons.outlined.Bookmark
import androidx.compose.material.icons.automirrored.outlined.CallSplit
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.AddCircleOutline
import androidx.compose.material.icons.outlined.BookmarkAdd
import androidx.compose.material.icons.outlined.SwapHoriz
import androidx.compose.material.icons.outlined.PowerSettingsNew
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
import com.koubry.pistomporange.Jack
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
 * jacks for that lane. One finger pans the board both ways, two fingers zoom around the point between them,
 * a double-tap on the empty board goes to 100 % there or back to fit; "Fit" does the same.
 * Positions come from [planChain], which scripts/chain-test checks off the phone.
 */
@Composable
fun ChainView(vm: PedalViewModel, modifier: Modifier = Modifier, bottomPad: Dp = 0.dp) {
    val wide = LocalWide.current && !LocalShort.current
    val flat = planChain(vm.blocks.toList(), vm.ins.toList())
    val base = if (wide) 76f else 58f
    WatchLevels(vm)
    BoxWithConstraints(modifier.clipToBounds()) {
        val density = LocalDensity.current.density
        // On a phone a long lane wraps onto rows, as many blocks to a row as fit at 85 % size or more, so the
        // whole chain is on screen without scrolling sideways. Wrapped, the In and Out labels are narrower.
        val perRow = if (wide) 0 else (8 downTo 2).firstOrNull { n ->
            (maxWidth.value - 2 * IO_WRAPPED - 8f) / (n * (base + 46f) + 26f) >= 0.85f } ?: 2
        val plan = if (wide) flat else flat.wrapped(perRow)
        val io = if (plan.perRow > 0) IO_WRAPPED else 64f
        // Size of the chain at zoom z; the zoom that fits it on screen is the default.
        fun dims(z: Float) = ChainGeo(plan, base * z, (base + 20f) * z, 26f * z, (base + 44f) * z, io)
        val unit = dims(1f)
        val fit = minOf(maxWidth.value / (unit.width + 8f), (maxHeight.value - 24f) / unit.height).coerceIn(0.7f, 1f)
        val z = vm.chainZoom ?: fit
        val g = dims(z)
        val s = (base * z).dp
        val cw = ((base + 20f) * z).dp
        val byId = plan.blocks.associateBy { it.id }
        val label = T.small.copy(fontSize = T.small.fontSize * z.coerceAtLeast(0.8f))

        // The visible part of the chain (above the editor when it is open) and how far it can pan.
        val view = Viewport(constraints.maxWidth.toFloat(), constraints.maxHeight - bottomPad.value * density)
        val cam = remember { BoardCamera() }
        cam.limits = { zz -> dims(zz).let { d -> Offset((d.width + 8f) * density, (d.height + 24f + TOP + 16f) * density) } }
        cam.view = view
        cam.z = z
        cam.fit = fit
        cam.io = io
        cam.onZoom = { vm.chainZoom = it }
        SideEffect { cam.place(cam.x, cam.y) } // the chain shrank or the editor opened: stay inside it
        val scope = rememberCoroutineScope()

        var dragId by remember { mutableStateOf<String?>(null) }
        var dragDx by remember { mutableFloatStateOf(0f) }
        var dragDy by remember { mutableFloatStateOf(0f) }
        var menuFor by remember { mutableStateOf<Block?>(null) }
        var jackFor by remember { mutableStateOf<JackTarget?>(null) }
        var removeEmpty by remember { mutableStateOf<ChainPlan.EmptyLane?>(null) }
        val stepPx = (g.x(1) - g.x(0)) * density
        val rowPx = g.rowH * density
        val drag = byId[dragId]
        // Where a dragged block would land: along its row, or, on a wrapped lane, also up and down the rows.
        val wrap = plan.perRow
        fun index(c: Int, r: Int) = if (wrap > 0) r * wrap + c else c
        fun landing(b: Block, dx: Float, dy: Float): Int {
            val i = index(b.col, b.row) + (dx / stepPx).roundToInt() + if (wrap > 0) (dy / rowPx).roundToInt() * wrap else 0
            return i.coerceIn(0, if (wrap > 0) plan.blocks.size - 1 else maxOf(0, plan.cols - 1))
        }
        val target = drag?.let { landing(it, dragDx, dragDy) } ?: -1
        val line = C.text3
        val accent = C.accent

        // Bring a block into view: the one you selected (also when the editor slides up over it), and a
        // block that just went in, so you see where it landed.
        fun reveal(id: String?) {
            val b = id?.let { byId[it] } ?: return
            val x0 = g.x(b.col) * density; val y0 = (TOP + g.top(b.row)) * density
            cam.reveal(scope, x0, y0, x0 + cw.value * density, y0 + (s.value + 22f) * density, 24f * density)
        }
        LaunchedEffect(vm.selected, view.h, z) { reveal(vm.selected) }
        var known by remember { mutableStateOf<Set<String>>(emptySet()) }
        val ids = plan.blocks.map { it.id }.toSet()
        LaunchedEffect(ids) {
            val fresh = ids - known
            if (known.isNotEmpty() && fresh.size in 1..2) reveal(fresh.firstOrNull { byId[it]?.isSplit == false && byId[it]?.isMixer == false } ?: fresh.first())
            known = ids
        }

        Box(Modifier.fillMaxSize()
            // One finger pans both ways (and flings); two fingers zoom around the point between them and pan.
            // Taps, and holds that lift a block, still reach the blocks: panning starts past the touch slop.
            .pointerInput(Unit) { panAndZoom(cam, scope) }
            // Double-tap on the empty board: 100 % where you tapped, or back to fitting the screen.
            .pointerInput(Unit) { detectTapGestures(onDoubleTap = { p -> cam.toggleZoom(p) }) }
            .drawWithContent {
                drawContent()
                // Scroll bars whenever the chain is bigger than the screen, so you know there is more.
                val lim = cam.max()
                val bar = 3.dp.toPx(); val inset = 4.dp.toPx()
                val c = C.text3.copy(alpha = 0.7f)
                if (lim.x > 0f) {
                    val len = view.w * view.w / (view.w + lim.x)
                    val x = (view.w - len) * (cam.x / lim.x)
                    drawRect(c, Offset(x, view.h - bar - inset), Size(len, bar))
                }
                if (lim.y > 0f) {
                    val len = view.h * view.h / (view.h + lim.y)
                    val y = (view.h - len) * (cam.y / lim.y)
                    drawRect(c, Offset(view.w - bar - inset, y), Size(bar, len))
                }
            }) {
            Box(Modifier.wrapContentSize(Alignment.TopStart, unbounded = true)
                .offset { IntOffset(-cam.x.roundToInt(), -cam.y.roundToInt()) }
                .padding(top = TOP.dp)
                .width(g.width.dp).height(g.height.dp + 24.dp).drawBehind {
                val st = 1.5.dp.toPx()
                plan.wires.forEach { w ->
                    g.path(w).zipWithNext().forEach { (a, b) ->
                        drawLine(line, Offset(a.first * density, a.second * density), Offset(b.first * density, b.second * density), st)
                    }
                }
                if (drag != null && target != index(drag.col, drag.row)) {
                    val tc = if (wrap > 0) target % wrap else target
                    val after = target > index(drag.col, drag.row)
                    val bx = (if (after) g.right(tc) + 13f * z else g.left(tc) - 13f * z) * density
                    if (wrap > 0) {
                        val tr = target / wrap
                        drawLine(accent, Offset(bx, (g.top(tr) - 6f * z) * density), Offset(bx, (g.top(tr) + g.s + 6f * z) * density), 3.dp.toPx())
                    } else drawLine(accent, Offset(bx, 0f), Offset(bx, size.height), 3.dp.toPx())
                }
            }) {
                plan.starts.forEach { st ->
                    JackLabel(jackLabel(st.jacks, true), label, Modifier.offset(0.dp, g.top(st.row).dp).width(g.io.dp).height(s),
                        { jackMeter(vm, st.jacks, true) }) {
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
                                val moved = landing(b, dragDx, dragDy) - index(b.col, b.row)
                                val far = kotlin.math.abs(dragDx) > stepPx * 0.35f || kotlin.math.abs(dragDy) > stepPx * 0.35f
                                // Dropped on another lane of its Split: it goes to the end of that lane.
                                val toLane = if (wrap == 0) plan.dropLane(b.id, b.row + (dragDy / rowPx).roundToInt()) else null
                                dragId = null; dragDx = 0f; dragDy = 0f
                                when {
                                    !far -> menuFor = b
                                    toLane != null -> vm.toLane(b.id, toLane.first, toLane.second)
                                    moved != 0 -> vm.moveBy(b.id, moved)
                                }
                            },
                            onCancel = { dragId = null; dragDx = 0f; dragDy = 0f })
                        DropdownMenu(menuFor == b, { menuFor = null }, containerColor = C.raised) { BlockMenu(vm, vm.blocks.firstOrNull { it.id == b.id } ?: b) { menuFor = null } }
                    }
                }
                // Lane letters at the start of every lane of a Split, where the cable comes out of it.
                plan.blocks.filter { it.isSplit && it.lanes.size > 1 }.forEach { sp ->
                    sp.lanes.filter { !it.empty }.forEach { l ->
                        Text(l.letter, style = T.small.copy(color = C.accent), modifier = Modifier
                            .offset((g.right(sp.col) + 4f * z).dp, (g.cy(l.row) - 18f * z).dp))
                    }
                }
                plan.adds.forEach { a ->
                    // Holding the "+" of an empty lane offers to remove that lane.
                    val split = byId[a.after]?.takeIf { it.isSplit && a.lane != null && a.lane > 0 }
                    val onLong: (() -> Unit)? = when {
                        a.empty != null -> { { removeEmpty = a.empty } }
                        split != null -> { { vm.confirmLane = split to a.lane!! } }
                        else -> null
                    }
                    AddTile(a.label, s, cw, label, Modifier.offset(g.x(a.col).dp, g.top(a.row).dp), onLong = onLong) {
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
                    JackLabel(jackLabel(e.jacks, false), label, Modifier.offset(g.x(plan.cols + 1).dp, g.top(e.row).dp).width(g.io.dp).height(s),
                        { jackMeter(vm, e.jacks, false) }) {
                        jackFor = JackTarget(false, e.block)
                    }
                }
                AddTile("", s, cw, label, Modifier.offset(g.x(0).dp, g.top(plan.newLaneRow).dp + 24.dp), description = "New lane") { jackFor = JackTarget(true, null) }
            }
        }
        if (vm.chainZoom != null) {
            Text("Fit", style = T.button.copy(color = C.text2), modifier = Modifier.align(Alignment.BottomEnd).padding(end = 12.dp, bottom = 14.dp + bottomPad)
                .clip(R4).background(C.cell).clickable { cam.toFit() }.padding(horizontal = 16.dp, vertical = 14.dp))
        }
        if (vm.boardLoading) Text("Loading preset", style = T.small, modifier = Modifier.align(Alignment.TopStart).padding(start = 16.dp))
        jackFor?.let { t -> JackSheet(vm, t) { jackFor = null } }
        removeEmpty?.let { e ->
            Confirm("Remove this lane?", "${jackLabel(e.inputs, true)} stops playing to ${jackLabel(e.outputs, false)}.", "Remove",
                onConfirm = { vm.changeEmptyLane(e.inputs, e.outputs, emptyList(), emptyList()) }, onDismiss = { removeEmpty = null }, danger = true)
        }
    }
}

/** Width of the In and Out labels when a lane wraps onto rows. */
private const val IO_WRAPPED = 52f

/** Space above the first row of the chain. */
private const val TOP = 16f

/** Width and height in pixels of the part of the chain you can see. */
private data class Viewport(val w: Float, val h: Float)

/**
 * Where the Board looks: the pan offset in pixels, kept inside the chain. The zoom itself lives in the
 * ViewModel ([PedalViewModel.chainZoom], null = fit), so it survives leaving the Board.
 */
private class BoardCamera {
    var x by mutableFloatStateOf(0f)
        private set
    var y by mutableFloatStateOf(0f)
        private set
    var view = Viewport(1f, 1f)
    var z = 1f
    var fit = 1f
    /** Width of the In labels, which keep their size when zooming. */
    var io = 64f
    /** Pixel size of the whole chain at a zoom. */
    var limits: (Float) -> Offset = { Offset.Zero }
    var onZoom: (Float?) -> Unit = {}
    private var motion: Job? = null

    fun max(zz: Float = z): Offset = limits(zz).let { Offset((it.x - view.w).coerceAtLeast(0f), (it.y - view.h).coerceAtLeast(0f)) }

    fun place(nx: Float, ny: Float, zz: Float = z) {
        val m = max(zz)
        x = nx.coerceIn(0f, m.x); y = ny.coerceIn(0f, m.y)
    }

    fun stop() { motion?.cancel(); motion = null }

    fun panBy(d: Offset) = place(x - d.x, y - d.y)

    /** Zoom by [k] keeping the point under [focus] (screen pixels) under the fingers. */
    fun zoomBy(k: Float, focus: Offset, density: Float) {
        val nz = (z * k).coerceIn(0.5f, 1.6f)
        if (nz == z) return
        val r = nz / z
        // Columns and rows scale; the In labels (ChainGeo's io) and the space on top keep their size.
        val nx = ChainMath.zoomAround(x, focus.x, io * density, r)
        val ny = ChainMath.zoomAround(y, focus.y, TOP * density, r)
        z = nz
        onZoom(nz)
        place(nx, ny, nz)
    }

    fun fling(scope: CoroutineScope, v: Velocity, decay: DecayAnimationSpec<Float>) {
        stop()
        motion = scope.launch {
            launch { AnimationState(x, -v.x).animateDecay(decay) { place(value, y); if (value != x) cancelAnimation() } }
            launch { AnimationState(y, -v.y).animateDecay(decay) { place(x, value); if (value != y) cancelAnimation() } }
        }
    }

    /** Scroll just enough to show the box [x0, y0, x1, y1] (chain pixels) with [margin] around it. */
    fun reveal(scope: CoroutineScope, x0: Float, y0: Float, x1: Float, y1: Float, margin: Float) {
        val tx = ChainMath.reveal(x, x0, x1, view.w, margin); val ty = ChainMath.reveal(y, y0, y1, view.h, margin)
        if (tx == x && ty == y) return
        stop()
        val sx = x; val sy = y
        motion = scope.launch {
            animate(0f, 1f, animationSpec = tween(220)) { f, _ -> place(sx + (tx - sx) * f, sy + (ty - sy) * f) }
        }
    }

    fun toFit() { stop(); onZoom(null); place(0f, 0f, fit) }

    /** Double-tap: from fit to 100 % around [p], otherwise back to fit. */
    fun toggleZoom(p: Offset) {
        if (z < 0.99f) zoomBy(1f / z, p, density)
        else toFit()
    }

    var density = 1f
}

/** One finger pans (with a fling when you let go), two fingers pinch-zoom and pan together. */
private suspend fun androidx.compose.ui.input.pointer.PointerInputScope.panAndZoom(cam: BoardCamera, scope: CoroutineScope) {
    val decay = splineBasedDecay<Float>(this)
    cam.density = density
    awaitEachGesture {
        val down = awaitFirstDown(requireUnconsumed = false)
        cam.stop()
        val tracker = VelocityTracker().apply { addPosition(down.uptimeMillis, down.position) }
        var panning = false
        var pinched = false
        var travel = Offset.Zero
        while (true) {
            val e = awaitPointerEvent()
            val pressed = e.changes.filter { it.pressed }
            if (pressed.isEmpty()) break
            if (pressed.size >= 2) {
                pinched = true
                cam.zoomBy(e.calculateZoom(), e.calculateCentroid(useCurrent = true), density)
                cam.panBy(e.calculatePan())
                e.changes.forEach { it.consume() }
                continue
            }
            if (pinched) continue // one finger left after a pinch: don't jump
            val ch = pressed[0]
            if (ch.isConsumed) { if (panning) continue else break } // a block is being dragged
            val d = ch.positionChange()
            if (!panning) {
                travel += d
                if (travel.getDistance() > viewConfiguration.touchSlop) panning = true
            }
            if (panning) {
                cam.panBy(d)
                ch.consume()
                tracker.addPosition(ch.uptimeMillis, ch.position)
            }
        }
        if (panning && !pinched) cam.fling(scope, tracker.calculateVelocity(), decay)
    }
}

/** Which end of which lane the jack sheet edits: a lane's first or last [block], an [empty] lane, or neither = a new lane. */
data class JackTarget(val input: Boolean, val block: String?, val empty: ChainPlan.EmptyLane? = null)

@Composable
private fun JackLabel(text: String, style: TextStyle, modifier: Modifier, readMeter: (() -> Pair<Double, Boolean>?)? = null, onClick: () -> Unit) {
    val meter = readMeter?.invoke()  // read here, so only this socket redraws with the levels
    Box(modifier.clip(R4).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(text, style = style.copy(color = if (meter?.second == true) C.bad else C.text), textAlign = TextAlign.Center,
                modifier = Modifier.background(C.bg).padding(2.dp))
            if (meter != null) LevelBar(meter.first, Modifier.width(32.dp).padding(top = 2.dp), clip = meter.second, height = 3.dp)
        }
    }
}

/** Level of the jacks a socket stands for: the loudest of them, and whether any just clipped. */
private fun jackMeter(vm: PedalViewModel, ids: List<String>, input: Boolean): Pair<Double, Boolean>? {
    val all = if (input) vm.levels.inputs else vm.levels.outputs
    val names = ids.map { (if (input) "In " else "Out ") + jackNo(it) }
    val mine = all.filter { it.name in names }
    if (mine.isEmpty()) return null
    return mine.maxOf { it.db } to mine.any { vm.clipping(it.name) }
}

@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)
@Composable
private fun AddTile(label: String, s: Dp, cw: Dp, style: TextStyle, modifier: Modifier, description: String = label,
                    onLong: (() -> Unit)? = null, onClick: () -> Unit) {
    Column(modifier.width(cw).clip(R6).combinedClickable(onClick = onClick, onLongClick = onLong), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(s).clip(R6).background(C.bg).border(1.dp, C.line, R6),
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
    // The whole cell, name included, is the touch target: bigger than the square at small zooms.
    Column(Modifier.width(cw)
        .pointerInput(b.id) { detectTapGestures(onTap = { if (System.currentTimeMillis() - releasedAt > 400) vm.select(b.id) }) }
        .pointerInput(b.id) {
            detectDragGesturesAfterLongPress(
                onDragStart = { haptics.performHapticFeedback(HapticFeedbackType.LongPress); lift() },
                onDrag = { ch, d -> ch.consume(); drag(d.x, d.y) },
                onDragEnd = { releasedAt = System.currentTimeMillis(); drop() },
                onDragCancel = { releasedAt = System.currentTimeMillis(); cancel() },
            )
        }, horizontalAlignment = Alignment.CenterHorizontally) {
        Box(
            Modifier.size(size).clip(shape).background(if (dragging) C.raised else if (routing) C.cell else C.bg)
                .border(if (selected || dragging) 2.dp else 1.5.dp,
                    if (selected || dragging) C.text else color.copy(alpha = if (b.bypassed) 0.3f else if (routing) 0.45f else 1f), shape),
            contentAlignment = Alignment.Center,
        ) {
            if (b.category == "nam") AmpHeadFace(color.copy(alpha = if (b.bypassed) 0.3f else 1f), size * 0.82f)
            else Icon(C.icon(b.category), b.name, tint = color.copy(alpha = if (b.bypassed) 0.3f else 1f), modifier = Modifier.size(size * 0.46f))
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
            MenuItem("Add effect before the split") { close(); vm.startAdd(PedalViewModel.AddTarget.Before(b.id)) }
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
            MenuItem("Add effect after", icon = Icons.Outlined.AddCircleOutline) { close(); vm.startAdd(PedalViewModel.AddTarget.After(b.id)) }
            MenuItem("Remove lanes, keep lane A", C.bad) { close(); vm.confirmRemove = b }
        }
        else -> {
            MenuItem(if (b.bypassed) "Turn on" else "Turn off", icon = Icons.Outlined.PowerSettingsNew) { close(); vm.setBypass(b.id, !b.bypassed) }
            MenuItem("Replace", icon = Icons.Outlined.SwapHoriz) { close(); vm.startAdd(PedalViewModel.AddTarget.Replace(b.id)) }
            // this block's settings, kept for any preset with the same effect
            if (vm.detail?.id == b.id && b.category != "io") {
                MenuItem("Save these settings", icon = Icons.Outlined.BookmarkAdd) { close(); vm.savingSetting = true }
                vm.blockSettings(b.uri).take(6).forEach { s -> MenuItem("Use ${s.name}", icon = Icons.Outlined.Bookmark) { close(); vm.useBlockSetting(s) } }
            }
            MenuItem("Add effect before", icon = Icons.Outlined.AddCircleOutline) { close(); vm.startAdd(PedalViewModel.AddTarget.Before(b.id)) }
            MenuItem("Add effect after", icon = Icons.Outlined.AddCircleOutline) { close(); vm.startAdd(PedalViewModel.AddTarget.After(b.id)) }
            val sec = vm.sectionOf(b)
            if (sec == null) MenuItem("Split into lanes here", icon = Icons.AutoMirrored.Outlined.CallSplit) { close(); vm.splitAt(b.id) }
            else sec.first.lanes.filter { it.lane != sec.second }.forEach { l ->
                MenuItem("Move to lane ${l.letter}", icon = Icons.Outlined.SubdirectoryArrowRight) { close(); vm.toLane(b.id, sec.first.id, l.lane) }
            }
            MenuItem("Move left", icon = Icons.AutoMirrored.Outlined.ArrowBack) { close(); vm.moveBlock(b.id, -1) }
            MenuItem("Move right", icon = Icons.AutoMirrored.Outlined.ArrowForward) { close(); vm.moveBlock(b.id, 1) }
            MenuItem("Remove", C.bad, Icons.Outlined.DeleteOutline) { close(); vm.confirmRemove = b }
        }
    }
}

private fun dbText(v: Float) = when { v == 0f -> "0 dB"; v <= -60f -> "Off"; else -> "%+.1f".format(v) }

/** Snap near the middle, so 0 dB and centre are easy to land on with a thumb. */
private fun snap(v: Float, step: Float, zone: Float) = if (kotlin.math.abs(v) < zone) 0f else (v / step).roundToInt() * step

/**
 * The In/Out levels of the jacks on this end of a lane, with their meter: trim for each input, and level,
 * balance and mute for each output pair. These act on the jack, so they're the same for every lane on it.
 */
@Composable
internal fun JackLevels(vm: PedalViewModel, ids: List<String>, input: Boolean) {
    if (ids.isEmpty()) return
    if (input) {
        if (vm.jackLevels) LevelSlider("Master", vm.masterIn, -24f..24f, dbText(vm.masterIn)) { vm.setMaster(true, snap(it, 0.5f, 0.4f)) }
        vm.ins.filter { it.id in ids }.sortedBy { it.number }.forEach { j ->
            val m = vm.levels.inputs.firstOrNull { it.name == j.label }
            Row(Modifier.fillMaxWidth().padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(j.label, style = T.label, modifier = Modifier.width(72.dp))
                LevelBar(m?.db ?: -90.0, Modifier.weight(1f), clip = vm.clipping(j.label), height = 6.dp)
                Text(m?.let { if (it.db <= -89.0) "No signal" else "%.0f dB".format(it.db) } ?: "", style = T.body2,
                    modifier = Modifier.width(78.dp).padding(start = 10.dp), maxLines = 1)
            }
            LevelSlider(if (ids.size > 1) "Trim ${j.number}" else "Trim", j.gain, -24f..24f, dbText(j.gain)) { vm.setIo(j.id, "gain", snap(it, 0.5f, 0.4f)) }
        }
        vm.ins.filter { it.id in ids }.sortedBy { it.number }.forEach { j -> HumAndNoise(vm, j, if (ids.size > 1) " ${j.number}" else "") }
        vm.ins.filter { it.id in ids }.sortedBy { it.number }.forEach { j -> PickupOnInput(vm, j, if (ids.size > 1) " ${j.number}" else "") }
        Spacer(Modifier.height(8.dp))
    } else {
        if (vm.jackLevels) LevelSlider("Master", vm.masterOut, -60f..12f, dbText(vm.masterOut)) { vm.setMaster(false, snap(it, 0.5f, 0.4f)) }
        vm.outs.filter { it.id in ids }.distinctBy { it.pairLabel }.sortedBy { it.number }.forEach { j0 ->
            val pair = vm.outs.filter { it.pairLabel == j0.pairLabel }
            val alone = pair.filter { it.id in ids }.singleOrNull()?.takeIf { pair.size > 1 && vm.jackLevels }
            if (alone != null) {
                // A lane on one jack of the pair: that jack's own level, the other jack keeps its own.
                val m = vm.levels.outputs.firstOrNull { it.name == alone.label }
                Row(Modifier.fillMaxWidth().padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(alone.label, style = T.label, modifier = Modifier.width(72.dp))
                    LevelBar(m?.db ?: -90.0, Modifier.weight(1f), clip = vm.clipping(alone.label), height = 6.dp)
                    Text(m?.let { if (it.db <= -89.0) "No signal" else "%.0f dB".format(it.db) } ?: "", style = T.body2,
                        modifier = Modifier.width(78.dp).padding(start = 10.dp), maxLines = 1)
                }
                LevelSlider("Level", alone.own, -60f..12f, dbText(alone.own)) { vm.setIo(alone.id, "own", snap(it, 0.5f, 0.4f)) }
                return@forEach
            }
            val j = j0
            val m = vm.levels.outputs.filter { l -> pair.any { it.label == l.name } }
            Row(Modifier.fillMaxWidth().padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(if (pair.size > 1) j.pairLabel.removePrefix("Out ").replace(" and ", "+").let { "Out $it" } else j.label,
                    style = T.label, modifier = Modifier.width(72.dp))
                LevelBar(m.maxOfOrNull { it.db } ?: -90.0, Modifier.weight(1f), clip = pair.any { vm.clipping(it.label) }, height = 6.dp)
                Text(if (j.mute) "Muted" else m.maxOfOrNull { it.db }?.let { if (it <= -89.0) "No signal" else "%.0f dB".format(it) } ?: "",
                    style = T.body2, modifier = Modifier.width(78.dp).padding(start = 10.dp), maxLines = 1)
            }
            LevelSlider("Level", j.level, -60f..12f, dbText(j.level)) { vm.setIo(j.id, "level", snap(it, 0.5f, 0.4f)) }
            if (pair.size > 1) LevelSlider("Balance", j.pan, -100f..100f, panLabel(j.pan.roundToInt())) { vm.setIo(j.id, "pan", snap(it, 5f, 4f)) }
            Row(Modifier.fillMaxWidth().height(52.dp).clickable { vm.setIo(j.id, "mute", !j.mute) }, verticalAlignment = Alignment.CenterVertically) {
                Text("Mute", style = T.label, modifier = Modifier.weight(1f))
                Toggle(j.mute, { vm.setIo(j.id, "mute", it) })
            }
        }
    }
    Hairline(Modifier.padding(top = 4.dp, bottom = 4.dp))
}

private val PU_SOURCES = listOf("Auto", "Single coil", "Hot single coil", "P90", "Humbucker", "Hot humbucker", "Active")
private val PU_TARGETS = listOf("Single coil", "Hot single coil", "P90", "Humbucker", "Hot humbucker", "Active", "Acoustic",
    "50s single coil", "Tele bridge", "Tele neck", "Jazzmaster", "Noiseless single", "Mini humbucker", "PAF humbucker",
    "Firebird", "Gretsch style", "Vintage P90", "Acoustic, small body", "Acoustic, jumbo", "Piezo")
private val PU_FOUND = listOf("", "a single coil", "a hot single coil", "a P90", "a humbucker", "a hot humbucker")

/** The pickup built into the input: your guitar's pickup made to sound like another one, switched on and off here. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PickupOnInput(vm: PedalViewModel, j: Jack, n: String) {
    if (!j.pickupOk) {
        if (j.clean) Text("Pickup$n: restart audio to add", style = T.body2, modifier = Modifier.padding(top = 12.dp))
        return
    }
    Row(Modifier.fillMaxWidth().padding(top = 8.dp).height(52.dp).clickable { vm.setIo(j.id, "pickup", !j.pickup) },
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text("Pickup$n", style = T.label)
            Text(if (j.pickup) PU_TARGETS.getOrElse(j.puTarget) { "" } else "Your guitar as it is", style = T.body2)
        }
        Toggle(j.pickup, { vm.setIo(j.id, "pickup", it) })
    }
    if (!j.pickup) return
    val heard = when {
        j.puSource != 0 -> null
        j.puSure < 0.3f -> "Listening to your pickup: play a few notes"
        else -> "Your guitar sounds like ${PU_FOUND.getOrElse(j.puFoundType) { "a humbucker" }}, peak %.1f kHz".format(j.puFoundHz / 1000f)
    }
    heard?.let { Text(it, style = T.body2, modifier = Modifier.padding(bottom = 6.dp)) }
    Text("Sounds like", style = T.label, modifier = Modifier.padding(top = 8.dp, bottom = 8.dp))
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        PU_TARGETS.forEachIndexed { i, t -> Choice(t, j.puTarget == i) { vm.setIo(j.id, "pu_target", i) } }
    }
    Text("Your pickup", style = T.label, modifier = Modifier.padding(top = 12.dp, bottom = 8.dp))
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        PU_SOURCES.forEachIndexed { i, t -> Choice(t, j.puSource == i) { vm.setIo(j.id, "pu_source", i) } }
    }
    Text("Position", style = T.label, modifier = Modifier.padding(top = 12.dp, bottom = 8.dp))
    Segmented(listOf("As played", "Neck", "Bridge"), j.puPosition, { vm.setIo(j.id, "pu_position", it) })
    LevelSlider("Tone", j.puTone * 100f, 0f..100f, "%.0f".format(j.puTone * 100)) { vm.setIo(j.id, "pu_tone", (it / 100f).coerceIn(0f, 1f)) }
}

/** Hum and noise removal on an input (the In block on its jack). Auto learns both by itself. */
@Composable
private fun HumAndNoise(vm: PedalViewModel, j: Jack, n: String) {
    if (!j.clean) {
        Text("Hum and noise: restart audio to add", style = T.body2, modifier = Modifier.padding(top = 8.dp))
        Btn("Restart audio", { vm.command("apply"); vm.message = "Audio restarting, about 5 s of silence" }, Modifier.padding(top = 8.dp))
        return
    }
    Text("Hum$n", style = T.label, modifier = Modifier.padding(top = 12.dp, bottom = 8.dp))
    Segmented(listOf("Off", "Auto", "50 Hz", "60 Hz"), j.hum, { vm.setIo(j.id, "hum", it) })
    val found = j.humFound?.takeIf { it > 0 }
    when {
        j.hum == 1 && found == null -> "Listening, mute the strings"
        j.hum == 1 -> "$found Hz, ${j.humLines ?: 0} harmonics"
        else -> null
    }?.let { Text(it, style = T.body2, modifier = Modifier.padding(top = 6.dp)) }
    Text("Noise$n", style = T.label, modifier = Modifier.padding(top = 12.dp, bottom = 8.dp))
    Segmented(listOf("Off", "Auto", "Manual"), j.noise, { vm.setIo(j.id, "noise", it) })
    when (j.noise) {
        0 -> {}
        1 -> Text(j.noiseFloor?.let { "Hiss at %.0f dB".format(it) } ?: "Learning the hiss", style = T.body2, modifier = Modifier.padding(top = 6.dp))
        else -> {
            LevelSlider("Level", j.noiseThresh, -96f..-30f, "%.0f".format(j.noiseThresh)) { vm.setIo(j.id, "noise_thresh", it.roundToInt().toFloat()) }
            LevelSlider("Depth", j.noiseDepth, 0f..40f, "%.0f dB".format(j.noiseDepth)) { vm.setIo(j.id, "noise_depth", it.roundToInt().toFloat()) }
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
    Sheet(onDismiss) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).navigationBarsPadding().padding(bottom = 16.dp)) {
            Text(when { newLane -> "New lane"; input -> "Input for this lane"; else -> "Output for this lane" }, style = T.title)
            Spacer(Modifier.height(8.dp))
            if (!newLane) JackLevels(vm, if (input) curIn else curOut, input)
            if (newLane || input) {
                if (newLane || curIn.isNotEmpty()) Text("Input", style = T.label, modifier = Modifier.padding(top = 8.dp))
                inChoices.forEach { c ->
                    val on = if (newLane) c == pickIn else curIn == c.sorted()
                    ListRow(jackLabel(c, true), titleColor = if (on) C.accent else C.text,
                        onClick = { if (newLane) pickIn = c else { pickInput(c); onDismiss() } })
                    Hairline()
                }
            }
            if (newLane || !input) {
                if (newLane || curOut.isNotEmpty()) Text("Output", style = T.label, modifier = Modifier.padding(top = 16.dp))
                outChoices.forEach { c ->
                    val on = if (newLane) c == pickOut else curOut == c.sorted()
                    ListRow(jackLabel(c, false), value = if (c.size == 2) "Stereo" else "Mono", titleColor = if (on) C.accent else C.text,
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
