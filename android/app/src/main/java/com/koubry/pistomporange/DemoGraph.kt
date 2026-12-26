package com.koubry.pistomporange

import org.json.JSONArray
import org.json.JSONObject

/**
 * The demo pedal's signal graph: the same port-level model and the same edit rules as the
 * agent's board.py, so lanes, splits, mixers and interface jacks behave in the demo exactly
 * as they do on the pedal.
 */
class DemoGraph {
    data class Node(val id: String, val kind: String, val ins: List<String>, val outs: List<String>, var y: Double)

    val nodes = LinkedHashMap<String, Node>()
    val conns = LinkedHashSet<Pair<String, String>>()
    val hwIn = listOf("/graph/capture_1", "/graph/capture_2")
    val hwOut = listOf("/graph/playback_1", "/graph/playback_2")

    /** In/Out on the jacks (board.py's In and Out blocks): trim per input, level/balance/mute per output pair. */
    private val inGain = HashMap<String, Double>()
    private val outPair = HashMap<Int, JSONObject>()
    private val outOwn = HashMap<String, Double>()
    /** The pedal's master input and output (dB), on every jack; not part of a preset. */
    var masterIn = 0.0
    var masterOut = 0.0
    private fun pairOf(p: String) = jackNo(p).let { if (it % 2 == 1) it else it - 1 }

    /** The demo's In blocks have hum and noise removal; Auto "finds" 50 Hz hum on five harmonics and hiss at -72 dB. */
    private val inClean = HashMap<String, JSONObject>()

    fun ioValues(jack: String): JSONObject =
        if (jack.startsWith("/graph/capture_")) (inClean[jack] ?: JSONObject()).let { c ->
            JSONObject().put("gain", inGain[jack] ?: 0.0).put("hum", c.optInt("hum")).put("noise", c.optInt("noise"))
                .put("noise_thresh", c.optDouble("noise_thresh", -70.0)).put("noise_depth", c.optDouble("noise_depth", 15.0))
                .put("clean", true).apply {
                    when (c.optInt("hum")) { 1 -> put("hum_found", 50).put("hum_lines", 5); 2 -> put("hum_found", 50).put("hum_lines", 20); 3 -> put("hum_found", 60).put("hum_lines", 20) }
                    if (c.optInt("noise") > 0) put("noise_floor", -72.0)
                    // the pickup built into the input: Auto "finds" a humbucker peaking at 3 kHz
                    put("pickup_ok", true).put("pickup", c.optBoolean("pickup")).put("pu_source", c.optInt("pu_source"))
                        .put("pu_target", c.optInt("pu_target")).put("pu_position", c.optInt("pu_position"))
                        .put("pu_tone", c.optDouble("pu_tone", 1.0)).put("pu_found_hz", 2990).put("pu_found_type", 4).put("pu_sure", 0.9)
                }
        }
        else (outPair[pairOf(jack)] ?: JSONObject()).let {
            JSONObject().put("level", it.optDouble("level", 0.0)).put("pan", it.optDouble("pan", 0.0)).put("mute", it.optBoolean("mute"))
                .put("own", outOwn[jack] ?: 0.0)
        }

    fun setIo(jack: String, o: JSONObject): JSONObject {
        if (jack.startsWith("/graph/capture_")) {
            if (o.has("gain")) inGain[jack] = o.getDouble("gain").coerceIn(-24.0, 24.0)
            val c = inClean.getOrPut(jack) { JSONObject() }
            if (o.has("hum")) c.put("hum", o.getInt("hum").coerceIn(0, 3))
            if (o.has("noise")) c.put("noise", o.getInt("noise").coerceIn(0, 2))
            if (o.has("noise_thresh")) c.put("noise_thresh", o.getDouble("noise_thresh").coerceIn(-96.0, -30.0))
            if (o.has("noise_depth")) c.put("noise_depth", o.getDouble("noise_depth").coerceIn(0.0, 40.0))
            if (o.has("pickup")) c.put("pickup", o.optBoolean("pickup") || o.optDouble("pickup", 0.0) > 0.5)
            if (o.has("pu_source")) c.put("pu_source", o.optInt("pu_source").coerceIn(0, 6))
            if (o.has("pu_target")) c.put("pu_target", o.optInt("pu_target").coerceIn(0, 19))
            if (o.has("pu_position")) c.put("pu_position", o.optInt("pu_position").coerceIn(0, 2))
            if (o.has("pu_tone")) c.put("pu_tone", o.optDouble("pu_tone", 1.0).coerceIn(0.0, 1.0))
        } else if (jack.startsWith("/graph/playback_")) {
            val v = outPair.getOrPut(pairOf(jack)) { JSONObject() }
            if (o.has("level")) v.put("level", o.getDouble("level").coerceIn(-60.0, 12.0))
            if (o.has("pan")) v.put("pan", o.getDouble("pan").coerceIn(-100.0, 100.0))
            if (o.has("mute")) v.put("mute", o.optBoolean("mute"))
            if (o.has("own")) outOwn[jack] = o.getDouble("own").coerceIn(-60.0, 12.0)
        }
        return ioValues(jack)
    }

    fun add(id: String, kind: String, ins: Int, outs: Int, y: Double = 0.0): String {
        fun names(n: Int, pre: String) = if (n == 1) listOf("$id/${pre}") else (0 until n).map { "$id/${pre}_${it + 1}" }
        val i = if (kind == "split") listOf("$id/in_l", "$id/in_r") else if (kind == "mixer") "abcd".flatMap { listOf("$id/${it}_l", "$id/${it}_r") } else names(ins, "in")
        val o = if (kind == "split") "abcd".flatMap { listOf("$id/${it}_l", "$id/${it}_r") } else if (kind == "mixer") listOf("$id/out_l", "$id/out_r") else names(outs, "out")
        nodes[id] = Node(id, kind, i, o, y)
        return id
    }

    fun connect(a: String, b: String) { conns.add(a to b) }
    private fun disconnect(a: String, b: String) { conns.remove(a to b) }

    private fun isHw(n: String) = n.startsWith("/graph/capture_") || n.startsWith("/graph/playback_")
    fun node(port: String): String = if (isHw(port)) port else port.split("/").take(3).joinToString("/")
    fun kind(n: String) = nodes[n]?.kind ?: "block"
    private fun jackNo(p: String) = Regex("_(\\d+)$").find(p)?.groupValues?.get(1)?.toInt() ?: 0
    private fun insOf(n: String) = nodes[n]?.ins ?: listOf(n)
    private fun outsOf(n: String) = nodes[n]?.outs ?: listOf(n)

    fun succ(): Map<String, List<String>> = conns.groupBy({ node(it.first) }, { node(it.second) })
        .mapValues { (k, v) -> v.distinct().filter { it != k }.sortedBy { nodes[it]?.y ?: 0.0 } }

    fun lanePorts(n: String, lane: Int): List<String> {
        val ports = if (kind(n) == "split") outsOf(n) else insOf(n)
        return ports.drop(2 * lane).take(2)
    }

    fun laneTargets(split: String, lane: Int): List<String> {
        val ports = lanePorts(split, lane).toSet()
        return conns.filter { it.first in ports }.map { node(it.second) }.distinct().sortedBy { nodes[it]?.y ?: 0.0 }
    }

    fun mixerOf(split: String): String? {
        val s = succ(); val seen = HashSet<String>(); val todo = ArrayDeque(s[split] ?: emptyList())
        while (todo.isNotEmpty()) {
            val n = todo.removeFirst()
            if (!seen.add(n)) continue
            if (kind(n) == "mixer") return n
            todo.addAll(s[n] ?: emptyList())
        }
        return null
    }

    fun laneMembers(split: String, lane: Int): List<String> {
        val mixer = mixerOf(split); val s = succ(); val out = ArrayList<String>()
        var cur = laneTargets(split, lane).filter { it != mixer }
        while (cur.isNotEmpty()) {
            val n = cur[0]
            if (n in out || n == mixer || n !in nodes) break
            out.add(n)
            cur = (s[n] ?: emptyList()).filter { it != mixer && !isHw(it) }
        }
        return out
    }

    // ------------------------------------------------------------ layout (same rules as board.py)
    data class Placed(val col: Int, val row: Int, val detached: Boolean)

    fun layout(): Triple<Map<String, Placed>, Map<String, List<JSONObject>>, Map<String, Int>> {
        val s = succ()
        val depth = HashMap<String, Int>(); hwIn.forEach { depth[it] = 0 }
        var changed = true; var guard = 0
        while (changed && guard++ < 96) {
            changed = false
            for ((a, bs) in s) { val d = depth[a] ?: continue
                for (b in bs) if (b in nodes && (depth[b] ?: -1) < d + 1) { depth[b] = d + 1; changed = true } }
        }
        val rowOf = HashMap<String, Int>(); val lanes = HashMap<String, MutableList<JSONObject>>()
        var rows = 0
        val pending = ArrayDeque<Pair<String, Int>>()
        fun walk(start: String, startRow: Int) {
            var cur: String? = start; var row = startRow
            while (true) {
                if (cur == null || cur !in nodes || cur in rowOf) { val p = pending.removeFirstOrNull() ?: break; cur = p.first; row = p.second; continue }
                rowOf[cur] = row
                var nxt: String? = null
                if (kind(cur) == "split") {
                    val mixer = mixerOf(cur)
                    for (lane in 0 until 4) {
                        val tg = laneTargets(cur, lane); if (tg.isEmpty()) continue
                        val r = if (lane == 0) row else rows++
                        lanes.getOrPut(cur) { ArrayList() }.add(JSONObject().put("lane", lane).put("row", r).put("next", JSONArray(tg)).put("empty", tg == listOf(mixer)))
                        val first = tg.filter { it != mixer }
                        if (lane == 0) nxt = first.firstOrNull() ?: mixer else first.firstOrNull()?.let { pending.add(it to r) }
                    }
                } else {
                    val nx = (s[cur] ?: emptyList()).filter { it in nodes }
                    nxt = nx.firstOrNull()
                    nx.drop(1).forEach { e -> if (e !in rowOf && kind(e) != "mixer") pending.add(e to rows++) }
                }
                cur = nxt
            }
        }
        for (cap in hwIn) for (n in s[cap] ?: emptyList()) if (n in nodes && n !in rowOf) walk(n, rows++)
        for (n in nodes.keys) if (n !in rowOf) walk(n, rows++)
        val keys = nodes.keys.map { depth[it] ?: 999 }.distinct().sorted()
        val placed = nodes.keys.associateWith { Placed(keys.indexOf(depth[it] ?: 999), rowOf[it] ?: 0, it !in depth) }
        return Triple(placed, lanes, rowOf)
    }

    fun jacks(rowOf: Map<String, Int>): Pair<JSONArray, JSONArray> {
        val s = succ()
        val ins = JSONArray(); val outs = JSONArray()
        hwIn.forEach { c ->
            val next = (s[c] ?: emptyList()).filter { it in nodes }
            val direct = (s[c] ?: emptyList()).filter { it.startsWith("/graph/playback_") }.sortedBy { jackNo(it) }
            ins.put(JSONObject().put("id", c).put("label", "In ${jackNo(c)}").put("next", JSONArray(next)).put("direct", JSONArray(direct))
                .put("row", next.minOfOrNull { rowOf[it] ?: 0 } ?: JSONObject.NULL).also { o ->
                    ioValues(c).let { v -> v.keys().forEach { k -> o.put(k, v.get(k)) } }
                })
        }
        hwOut.forEach { p ->
            val prev = conns.filter { it.second == p && node(it.first) in nodes }.map { node(it.first) }.distinct().sorted()
            val v = ioValues(p)
            outs.put(JSONObject().put("id", p).put("label", "Out ${jackNo(p)}").put("prev", JSONArray(prev))
                .put("row", prev.minOfOrNull { rowOf[it] ?: 0 } ?: JSONObject.NULL)
                .put("level", v.getDouble("level")).put("pan", v.getDouble("pan")).put("mute", v.getBoolean("mute")).put("own", v.getDouble("own")))
        }
        return ins to outs
    }

    // ------------------------------------------------------------ edits (same rules as board.py)
    private fun wire(outs: List<String>, ins: List<String>, dual: Boolean = false) {
        if (outs.isEmpty() || ins.isEmpty()) return
        val pairs = when {
            outs.size == ins.size -> outs.zip(ins)
            outs.size == 1 -> ins.map { outs[0] to it }
            ins.size == 1 -> if (dual) listOf(outs[0] to ins[0]) else outs.map { it to ins[0] }
            else -> ins.mapIndexed { i, d -> outs[minOf(i, outs.size - 1)] to d }
        }
        pairs.forEach { connect(it.first, it.second) }
    }

    private fun group(ports: Collection<String>) = ports.groupBy {
        when { it.startsWith("/graph/capture_") -> "hw-in"; it.startsWith("/graph/playback_") -> "hw-out"; else -> node(it) }
    }.mapValues { (_, v) -> v.sortedWith(compareBy({ jackNo(it) }, { it })) }

    fun detach(n: String) {
        val ins = insOf(n); val outs = outsOf(n)
        val feeds = conns.filter { node(it.second) == n }; val goes = conns.filter { node(it.first) == n }
        (feeds + goes).forEach { disconnect(it.first, it.second) }
        val byIn = feeds.groupBy({ ins.indexOf(it.second).coerceAtLeast(0) }, { it.first })
        goes.forEach { (a, t) ->
            val k = outs.indexOf(a).coerceAtLeast(0)
            (byIn[minOf(k, ins.size - 1)] ?: emptyList()).forEach { connect(it, t) }
        }
    }

    fun insertAt(n: String, src: List<String>, onlyNode: String? = null) {
        val old = conns.filter { it.first in src && (onlyNode == null || node(it.second) == onlyNode) }
        old.forEach { disconnect(it.first, it.second) }
        wire(src, insOf(n), src.any { kind(node(it)) == "split" })
        group(old.map { it.second }.toSet()).values.forEach { wire(outsOf(n), it) }
    }

    private fun srcPorts(after: String?, lane: Int?): List<String> = when {
        after == null || after == "input" -> listOf(hwIn[0])
        isHw(after) -> listOf(after)
        lane != null && kind(after) == "split" -> lanePorts(after, lane)
        else -> outsOf(after)
    }

    fun addAfter(id: String, ins: Int, outs: Int, after: String?, lane: Int?) {
        add(id, "block", ins, outs, nodes[after]?.y ?: 0.0)
        val src = srcPorts(after, lane)
        if (conns.any { it.first in src }) insertAt(id, src, if (lane != null && after != null && kind(after) == "split") mixerOf(after) else null)
        else { wire(src, insOf(id)); wire(outsOf(id), hwOut) }
    }

    /** A block right before [before]: it takes what fed [before], channel by channel, and feeds it (board.py add_before). */
    fun addBefore(id: String, ins: Int, outs: Int, before: String) {
        val insB = insOf(before)
        add(id, "block", ins, outs, nodes[before]?.y ?: 0.0)
        val feeds = conns.filter { it.second in insB }.sortedWith(compareBy({ insB.indexOf(it.second) }, { it.first }))
        feeds.forEach { disconnect(it.first, it.second) }
        val src = feeds.map { it.first }.distinct()
        wire(src, insOf(id), src.any { kind(node(it)) == "split" })
        wire(outsOf(id), insB)
    }

    /** [old] swapped for a new block [id] in the same place (board.py replace). */
    fun replace(old: String, id: String, ins: Int, outs: Int) {
        require(kind(old) == "block") { "only an effect can be replaced" }
        val insO = insOf(old); val outsO = outsOf(old)
        val feeds = conns.filter { it.second in insO }.sortedWith(compareBy({ insO.indexOf(it.second) }, { it.first }))
        val goes = conns.filter { it.first in outsO }
        add(id, "block", ins, outs, nodes[old]?.y ?: 0.0)
        (feeds + goes).forEach { disconnect(it.first, it.second) }
        val src = feeds.map { it.first }.distinct()
        wire(src, insOf(id), src.any { kind(node(it)) == "split" })
        group(goes.map { it.second }.toSet()).values.forEach { wire(outsOf(id), it) }
        removeNode(old)
    }

    /** A lane with no blocks yet: input(s) wired straight to output(s); remove takes it away. */
    fun emptyLane(inputs: List<String>, outputs: List<String>, remove: Boolean = false) {
        val i = inputs.sortedBy { jackNo(it) }; val o = outputs.sortedBy { jackNo(it) }
        if (remove) conns.removeAll { it.first in i && it.second in o } else wire(i, o)
    }

    fun newLane(id: String, ins: Int, outs: Int, inputs: List<String>, outputs: List<String>) {
        emptyLane(inputs, outputs, remove = true)
        add(id, "block", ins, outs, 1000.0)
        wire(inputs.sortedBy { jackNo(it) }, insOf(id)); wire(outsOf(id), outputs.sortedBy { jackNo(it) })
    }

    fun setInput(n: String, inputs: List<String>) {
        conns.filter { it.second in insOf(n) && it.first.startsWith("/graph/capture_") }.forEach { disconnect(it.first, it.second) }
        wire(inputs.sortedBy { jackNo(it) }, insOf(n))
    }

    fun setOutput(n: String, outputs: List<String>) {
        conns.filter { it.first in outsOf(n) && it.second.startsWith("/graph/playback_") }.forEach { disconnect(it.first, it.second) }
        wire(outsOf(n), outputs.sortedBy { jackNo(it) })
    }

    fun split(n: String, sp: String, mx: String, lanes: Int) {
        add(sp, "split", 2, 8, nodes[n]?.y ?: 0.0); add(mx, "mixer", 8, 2, nodes[n]?.y ?: 0.0)
        val feeds = conns.filter { node(it.second) == n }; val goes = conns.filter { node(it.first) == n }
        (feeds + goes).forEach { disconnect(it.first, it.second) }
        group(feeds.map { it.first }.toSet()).values.forEach { wire(it, insOf(sp)) }
        wire(lanePorts(sp, 0), insOf(n), dual = true)
        wire(outsOf(n), lanePorts(mx, 0))
        for (l in 1 until lanes.coerceIn(2, 4)) wire(lanePorts(sp, l), lanePorts(mx, l))
        group(goes.map { it.second }.toSet()).values.forEach { wire(outsOf(mx), it) }
    }

    fun addLane(sp: String): Int {
        val mx = mixerOf(sp) ?: error("no mixer")
        for (l in 0 until 4) if (laneTargets(sp, l).isEmpty()) { wire(lanePorts(sp, l), lanePorts(mx, l)); return l }
        error("a Split has four lanes at most")
    }

    fun removeNode(n: String) { nodes.remove(n); conns.removeAll { node(it.first) == n || node(it.second) == n } }

    fun removeLane(sp: String, lane: Int) {
        require(lane > 0) { "lane A is the main lane; remove the split instead" }
        val mx = mixerOf(sp)
        laneMembers(sp, lane).forEach { removeNode(it) }
        val ports = lanePorts(sp, lane).toSet() + (mx?.let { lanePorts(it, lane) } ?: emptyList())
        conns.removeAll { it.first in ports || it.second in ports }
        // The lanes after it move up a letter (A, B, D becomes A, B, C), as on the pedal.
        for (j in lane + 1 until 4) {
            val sS = lanePorts(sp, j); val sD = lanePorts(sp, j - 1)
            val mS = mx?.let { lanePorts(it, j) } ?: emptyList(); val mD = mx?.let { lanePorts(it, j - 1) } ?: emptyList()
            val moves = conns.filter { it.first in sS || it.second in mS }
            if (moves.isEmpty()) continue
            conns.removeAll(moves.toSet())
            moves.forEach { (a, b) ->
                connect(if (a in sS) sD[sS.indexOf(a)] else a, if (b in mS) mD[mS.indexOf(b)] else b)
            }
        }
    }

    fun toLane(n: String, sp: String, lane: Int) {
        val mx = mixerOf(sp) ?: return
        detach(n)
        val mports = lanePorts(mx, lane).toSet()
        var src = conns.filter { it.second in mports }.map { it.first }.distinct().sorted()
        if (src.isEmpty()) { src = lanePorts(sp, lane); wire(src, mports.sorted()) }
        insertAt(n, src, mx)
    }

    fun unsplit(sp: String) {
        val mx = mixerOf(sp)
        for (l in 1 until 4) if (laneTargets(sp, l).isNotEmpty()) removeLane(sp, l)
        listOfNotNull(sp, mx).forEach { detach(it); removeNode(it) }
    }

    fun remove(n: String) {
        when (kind(n)) {
            "split" -> unsplit(n)
            "mixer" -> nodes.keys.firstOrNull { kind(it) == "split" && mixerOf(it) == n }?.let { unsplit(it) }
            else -> { detach(n); removeNode(n) }
        }
    }

    private fun single(list: List<String>): String? = list.filter { it in nodes }.singleOrNull()

    fun move(n: String, dir: Int): Boolean {
        val s = succ(); val k = kind(n)
        val prev = conns.filter { node(it.second) == n }.map { node(it.first) }.distinct().filter { it != n }
        if (k == "mixer" && dir < 0) {
            val mp = lanePorts(n, 0).toSet()
            val last = single(conns.filter { it.second in mp }.map { node(it.first) }.distinct().filter { kind(it) == "block" }) ?: return false
            detach(last); insertAt(last, outsOf(n)); return true
        }
        if (k == "split" && dir > 0) {
            val first = single(laneTargets(n, 0).filter { kind(it) == "block" }) ?: return false
            detach(first); insertAt(first, conns.filter { node(it.second) == n }.map { it.first }.distinct().sorted(), n); return true
        }
        if (dir > 0) {
            val nxt = single((s[n] ?: emptyList()).filter { !isHw(it) }) ?: return false
            if (k == "block" && kind(nxt) == "split") { detach(n); insertAt(n, lanePorts(nxt, 0)); return true }
            if (k == "block" && kind(nxt) == "mixer") return false
            if (k == "mixer") {
                val mp = lanePorts(n, 0).toSet(); detach(nxt)
                insertAt(nxt, conns.filter { it.second in mp }.map { it.first }.distinct().sorted(), n); return true
            }
            detach(n); insertAt(n, outsOf(nxt)); return true
        }
        val p = single(prev.filter { !isHw(it) }) ?: return false
        if (k == "split") { detach(p); insertAt(p, lanePorts(n, 0)); return true }
        if (kind(p) == "split") return false
        if (kind(p) == "mixer") {
            val mp = lanePorts(p, 0).toSet(); detach(n)
            insertAt(n, conns.filter { it.second in mp }.map { it.first }.distinct().sorted(), p); return true
        }
        detach(n); insertAt(n, conns.filter { node(it.second) == p }.map { it.first }.distinct().sorted(), p); return true
    }
}
