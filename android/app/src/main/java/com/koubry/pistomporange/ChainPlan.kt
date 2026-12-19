package com.koubry.pistomporange

/**
 * Where everything on the Board's chain goes, in grid terms: blocks, cables, "+" tiles and the In and Out
 * labels at the ends of every lane. Plain Kotlin with no Compose, so the same rules can be checked off the
 * phone (scripts/chain-test). The Board draws exactly this.
 *
 * Columns: -1 is the In label, 0 until [cols] are blocks and cols + 1 is the Out label. Each lane end gets
 * its own "+" right after its last block and its own Out label, so a second lane from In 2 shows where it
 * plays and grows like the first. An empty lane (input wired straight to outputs) is In, "+", Out.
 */
data class ChainPlan(
    val cols: Int,
    val rows: Int,
    val blocks: List<Block>,
    val wires: List<Wire>,
    val adds: List<AddSpot>,
    val starts: List<LaneEnd>,
    val ends: List<LaneEnd>,
    val empties: List<EmptyLane>,
    val newLaneRow: Int,
    /** Blocks per row when one long lane wraps onto several rows on a narrow screen; 0 = one row per lane. */
    val perRow: Int = 0,
) {
    /** A lane with no blocks yet: [inputs] play straight to [outputs] until the first effect goes in. */
    data class EmptyLane(val row: Int, val inputs: List<String>, val outputs: List<String>)
    /** A cable from the right edge of [fromCol] to the left edge of [toCol]; it turns near the start when it fans out. */
    data class Wire(val fromCol: Int, val fromRow: Int, val toCol: Int, val toRow: Int, val bendAtStart: Boolean, val wrap: Boolean = false)
    /** A "+" tile: adds after [after] (on [lane] of a Split when set), or the first block of [empty]. */
    data class AddSpot(val col: Int, val row: Int, val label: String, val after: String, val lane: Int?, val empty: EmptyLane? = null)
    /** The jacks at one end of a lane, and the block at that end. */
    data class LaneEnd(val row: Int, val jacks: List<String>, val block: String)

    /** Every occupied cell, for checks: two things never share one. */
    fun cells(): List<Triple<Int, Int, String>> =
        blocks.map { Triple(it.col, it.row, it.id) } + adds.map { Triple(it.col, it.row, "+" + it.label) }
}

private fun isCapture(id: String) = id.startsWith("/graph/capture_")
private fun isPlayback(id: String) = id.startsWith("/graph/playback_")

fun planChain(raw: List<Block>, ins: List<Jack>): ChainPlan {
    // Rows without anything on them close up.
    val used = (raw.map { it.row } + raw.filter { it.isSplit }.flatMap { s -> s.lanes.map { it.row } }).distinct().sorted()
    val rowMap = used.withIndex().associate { (i, r) -> r to i }
    fun r(x: Int) = rowMap[x] ?: 0
    val blocks = raw.map { b -> b.copy(row = r(b.row), lanes = b.lanes.map { it.copy(row = r(it.row)) }) }
    val byId = blocks.associateBy { it.id }
    val cols = (blocks.maxOfOrNull { it.col } ?: -1) + 1
    val wires = ArrayList<ChainPlan.Wire>()
    val adds = ArrayList<ChainPlan.AddSpot>()

    // Lane starts: whatever an interface input feeds, plus blocks nothing feeds (they show "No input").
    val fedBy = HashMap<String, MutableList<String>>()
    ins.forEach { j -> j.links.forEach { fedBy.getOrPut(it) { ArrayList() }.add(j.id) } }
    val targets = blocks.flatMap { it.next + it.lanes.flatMap { l -> l.next } }.toSet()
    val starts = blocks.filter { b -> b.id in fedBy || (b.id !in targets && !b.isMixer) }
        .groupBy { it.row }.map { (row, bs) ->
            val b = bs.minBy { it.col }
            ChainPlan.LaneEnd(row, bs.flatMap { fedBy[it.id] ?: emptyList() }.distinct().sorted(), b.id)
        }.sortedBy { it.row }
    starts.forEach { st -> byId[st.block]?.let { wires.add(ChainPlan.Wire(-1, st.row, it.col, it.row, false)) } }

    // Cables between blocks; a Split fans out to its lanes, an empty lane gets a "+" in its first spot.
    blocks.forEach { b ->
        if (b.isSplit) b.lanes.forEach { l ->
            val m = byId[b.mixer]
            if (l.empty && m != null) {
                adds.add(ChainPlan.AddSpot(b.col + 1, l.row, "Lane ${l.letter}", b.id, l.lane))
                wires.add(ChainPlan.Wire(b.col, b.row, b.col + 1, l.row, true))
                wires.add(ChainPlan.Wire(b.col + 1, l.row, m.col, m.row, false))
            } else l.next.mapNotNull { byId[it] }.forEach { t -> wires.add(ChainPlan.Wire(b.col, b.row, t.col, t.row, true)) }
        } else b.next.mapNotNull { byId[it] }.forEach { t -> wires.add(ChainPlan.Wire(b.col, b.row, t.col, t.row, false)) }
    }

    // Lane ends: blocks that play to the interface, and blocks that go nowhere ("No output").
    val ends = blocks.filter { b ->
        !b.isSplit && (b.next.any(::isPlayback) || b.next.none { it in byId || isPlayback(it) })
    }.groupBy { it.row }.map { (row, bs) ->
        val b = bs.maxBy { it.col }
        ChainPlan.LaneEnd(row, b.next.filter(::isPlayback).sorted(), b.id)
    }.sortedBy { it.row }
    ends.forEach { e ->
        val b = byId[e.block]!!
        wires.add(ChainPlan.Wire(b.col, b.row, b.col + 1, e.row, false))
        adds.add(ChainPlan.AddSpot(b.col + 1, e.row, "Add", b.id, null))
        if (e.jacks.isNotEmpty()) wires.add(ChainPlan.Wire(b.col + 1, e.row, cols + 1, e.row, false))
    }

    // Empty lanes under the rest: inputs with the same direct outputs share one lane.
    var row = used.size
    val empties = ins.filter { it.direct.isNotEmpty() }.groupBy { it.direct.sorted() }.map { (outs, js) ->
        ChainPlan.EmptyLane(row++, js.map { it.id }.sorted(), outs)
    }
    val lastCol = maxOf(cols, 1)
    empties.forEach { e ->
        adds.add(ChainPlan.AddSpot(0, e.row, "Add", "", null, e))
        wires.add(ChainPlan.Wire(-1, e.row, 0, e.row, false))
        wires.add(ChainPlan.Wire(0, e.row, lastCol + 1, e.row, false))
    }
    return ChainPlan(lastCol, row + 1, blocks, wires, adds, starts, ends, empties, row)
}

/**
 * One long lane on a narrow screen: blocks run left to right in rows of [n] and the cable turns down to the
 * next row, like reading a page. Only a plain chain (one lane on the first row, no Split, nothing else on
 * that row) wraps, and only when it is longer than [n]; otherwise the plan comes back as it was. The "+"
 * stays right after the last block and Out sits at the right of the row it is on.
 */
fun ChainPlan.wrapped(n: Int): ChainPlan {
    if (n < 2 || cols <= n || blocks.isEmpty() || blocks.any { it.row != 0 || it.isSplit || it.isMixer }) return this
    if (starts.size != 1 || ends.size != 1 || ends[0].row != 0) return this
    val extra = cols / n // rows added under the first one (the "+" sits at position cols)
    fun col(c: Int, row: Int) = when {
        row != 0 -> if (c > cols) n + 1 else c
        c < 0 -> -1
        c > cols -> n + 1
        else -> c % n
    }
    fun row(c: Int, row: Int) = when {
        row != 0 -> row + extra
        c < 0 -> 0
        c > cols -> extra
        else -> c / n
    }
    val ws = wires.map { w ->
        val fc = col(w.fromCol, w.fromRow); val fr = row(w.fromCol, w.fromRow)
        val tc = col(w.toCol, w.toRow); val tr = row(w.toCol, w.toRow)
        ChainPlan.Wire(fc, fr, tc, tr, w.bendAtStart, wrap = tr > fr && tc <= fc)
    }
    return ChainPlan(
        n, rows + extra,
        blocks.map { it.copy(col = col(it.col, it.row), row = row(it.col, it.row)) },
        ws,
        adds.map { it.copy(col = col(it.col, it.row), row = row(it.col, it.row),
            empty = it.empty?.let { e -> e.copy(row = e.row + extra) }) },
        starts,
        ends.map { it.copy(row = extra) },
        empties.map { it.copy(row = it.row + extra) },
        newLaneRow + extra,
        perRow = n,
    )
}

/**
 * Pixel positions for a plan: block size [s], cell width [cw], [gap] between cells, row height [rowH] and
 * the width [io] of the In and Out labels. Shared by the Board and the off-phone check.
 */
class ChainGeo(val plan: ChainPlan, val s: Float, val cw: Float, val gap: Float, val rowH: Float, val io: Float) {
    private val inset = (cw - s) / 2
    fun x(c: Int) = if (c < 0) 0f else io + gap + (cw + gap) * c
    fun left(c: Int) = if (c > plan.cols) x(c) else x(c) + inset
    fun right(c: Int) = if (c < 0) io else x(c) + inset + s
    fun top(r: Int) = rowH * r
    fun cy(r: Int) = rowH * r + s / 2
    val width get() = x(plan.cols + 1) + io
    val height get() = rowH * plan.rows

    /** The cable as a polyline: straight on one row, otherwise one vertical run in the gap. */
    fun path(w: ChainPlan.Wire): List<Pair<Float, Float>> {
        val x1 = right(w.fromCol); val y1 = cy(w.fromRow); val x2 = left(w.toCol); val y2 = cy(w.toRow)
        if (w.wrap) {
            // Down from the end of one row, back along the space above the next row, down into its first block.
            val ym = top(w.toRow) - gap / 3; val xr = x1 + gap / 2; val xl = x2 - gap / 2
            return listOf(x1 to y1, xr to y1, xr to ym, xl to ym, xl to y2, x2 to y2)
        }
        if (y1 == y2) return listOf(x1 to y1, x2 to y2)
        val xm = if (w.bendAtStart) x1 + gap / 2 else x2 - gap / 2
        return listOf(x1 to y1, xm to y1, xm to y2, x2 to y2)
    }
}

/**
 * How the Board pans and zooms, as plain arithmetic so the off-phone check can test it. Positions are pixels
 * from the chain's top left corner.
 */
object ChainMath {
    /**
     * Where chain position [c] moves when the zoom changes by [r]: the In labels on the left and the space above
     * the first row ([fixed]) keep their size, everything after them scales.
     */
    fun scale(c: Float, fixed: Float, r: Float) = if (c > fixed) fixed + (c - fixed) * r else c

    /** Zoom by [r] around [focus] (screen pixels): the new scroll offset that keeps that spot under the fingers. */
    fun zoomAround(offset: Float, focus: Float, fixed: Float, r: Float) = scale(offset + focus, fixed, r) - focus

    /**
     * The scroll offset, moving as little as possible from [cur], that shows [a] to [b] in a window [size] long
     * with [margin] around it (the start wins when it can't all fit).
     */
    fun reveal(cur: Float, a: Float, b: Float, size: Float, margin: Float) = when {
        b - a + 2 * margin > size -> a - margin
        a - margin < cur -> a - margin
        b + margin > cur + size -> b + margin - size
        else -> cur
    }
}

/**
 * What a drag and drop will look like, shown at once while the pedal rewires: [id] moved [steps] places
 * along its lane. Only for a plain lane (blocks one after another, no Split or Mixer on the way); null
 * otherwise, and the Board waits for the pedal.
 */
fun movedLocally(blocks: List<Block>, ins: List<Jack>, id: String, steps: Int): Pair<List<Block>, List<Jack>>? {
    val b = blocks.firstOrNull { it.id == id } ?: return null
    val row = blocks.filter { it.row == b.row }.sortedBy { it.col }
    if (row.any { it.isSplit || it.isMixer }) return null
    val ids = row.map { it.id }.toSet()
    // One block after another: each feeds the next one and nothing else in the row.
    for (i in 0 until row.size - 1) if (row[i].next != listOf(row[i + 1].id)) return null
    if (row.last().next.any { it in ids }) return null
    val from = row.indexOfFirst { it.id == id }
    val to = (from + steps).coerceIn(0, row.size - 1)
    if (to == from) return null
    val order = row.toMutableList().apply { add(to, removeAt(from)) }
    val moved = order.mapIndexed { i, x ->
        x.copy(col = row[i].col, next = if (i < order.size - 1) listOf(order[i + 1].id) else row.last().next)
    }.associateBy { it.id }
    val first = row.first().id
    val newIns = ins.map { j -> if (first in j.links) j.copy(links = j.links.map { if (it == first) order.first().id else it }) else j }
    return blocks.map { moved[it.id] ?: it } to newIns
}

/**
 * A block dragged up or down onto another lane of its Split: (Split id, lane) to move it to, or null when
 * [toRow] isn't another lane of the same parallel section.
 */
fun ChainPlan.dropLane(id: String, toRow: Int): Pair<String, Int>? {
    val b = blocks.firstOrNull { it.id == id } ?: return null
    if (b.isSplit || b.isMixer || toRow == b.row) return null
    return blocks.filter { it.isSplit }.firstNotNullOfOrNull { sp ->
        val mx = blocks.firstOrNull { it.id == sp.mixer } ?: return@firstNotNullOfOrNull null
        if (b.col <= sp.col || b.col >= mx.col || sp.lanes.none { it.row == b.row }) null
        else sp.lanes.firstOrNull { it.row == toRow }?.let { sp.id to it.lane }
    }
}
