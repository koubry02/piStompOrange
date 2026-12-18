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
) {
    /** A lane with no blocks yet: [inputs] play straight to [outputs] until the first effect goes in. */
    data class EmptyLane(val row: Int, val inputs: List<String>, val outputs: List<String>)
    /** A cable from the right edge of [fromCol] to the left edge of [toCol]; it turns near the start when it fans out. */
    data class Wire(val fromCol: Int, val fromRow: Int, val toCol: Int, val toRow: Int, val bendAtStart: Boolean)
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
