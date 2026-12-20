// Off-phone check of the Board's lanes: drives the demo pedal (same edit rules as the agent's board.py)
// through lane edits, lays each result out with planChain, checks it and draws it to a PNG.
// Run: scripts/chain-test/run.sh (PNGs in android/chaintest/build/chain).
import com.koubry.pistomporange.*
import org.json.JSONArray
import org.json.JSONObject
import java.awt.BasicStroke
import java.awt.Color
import java.awt.Font
import java.awt.RenderingHints
import java.awt.image.BufferedImage
import java.io.File
import javax.imageio.ImageIO
import org.junit.Assert.assertEquals
import org.junit.Test

class ChainTest {

    val demo = DemoPedal()
    var failures = 0
    var shot = 0

    fun board(): Pair<List<Block>, List<Jack>> {
        val o = JSONObject(demo.get("/api/board"))
        val b = o.getJSONArray("blocks").let { a -> (0 until a.length()).map { Block.from(a.getJSONObject(it)) } }
        val i = o.getJSONArray("ins").let { a -> (0 until a.length()).map { Jack.from(a.getJSONObject(it), "next") } }
        return b to i
    }

    fun post(path: String, vararg kv: Pair<String, Any?>): JSONObject {
        val o = JSONObject(); kv.forEach { (k, v) -> o.put(k, if (v is List<*>) JSONArray(v) else v) }
        return demo.post(path, o.toString())
    }

    fun idOf(name: String) = board().first.first { it.name == name }.id

    fun check(step: String, p: ChainPlan) {
        val errs = ArrayList<String>()
        p.cells().groupBy { it.first to it.second }.filter { it.value.size > 1 }.forEach { (c, v) -> errs += "cell $c holds ${v.map { it.third }}" }
        val ids = p.blocks.map { it.id }.toSet()
        // Every lane reaches an end: walk forward from each start until an end block.
        val endIds = p.ends.map { it.block }.toSet()
        p.blocks.filter { !it.isMixer }.forEach { b ->
            val seen = HashSet<String>(); var cur = listOf(b.id); var ok = false
            while (cur.isNotEmpty()) {
                if (cur.any { it in endIds }) { ok = true; break }
                cur = cur.flatMap { id -> p.blocks.first { it.id == id }.let { x -> x.next + x.lanes.flatMap { it.next } } }.filter { it in ids && seen.add(it) }
            }
            if (!ok) errs += "${b.name} never reaches an output"
        }
        p.ends.forEach { if (it.jacks.isEmpty()) errs += "lane on row ${it.row} has no output" }
        p.blocks.filter { !it.isMixer && !it.isSplit }.forEach { b ->
            if (p.wires.none { it.toCol == b.col && it.toRow == b.row }) errs += "${b.name} has no cable in"
        }
        if (p.adds.count { it.label == "Add" && it.empty == null } != p.ends.size) errs += "not every lane end has a +"
        p.ends.forEach { e -> val b = p.blocks.first { it.id == e.block }
            val n = p.perRow
            val (ac, ar) = if (n > 0) ((b.row * n + b.col + 1) % n) to ((b.row * n + b.col + 1) / n) else (b.col + 1) to e.row
            if (p.adds.none { it.row == ar && it.col == ac }) errs += "the + of row ${e.row} is not next to ${b.name}" }
        if (p.perRow > 0) {
            // Wrapped: the blocks read left to right, row after row, with no gaps, and each row's cable turns down.
            val order = p.blocks.sortedWith(compareBy({ it.row }, { it.col }))
            order.forEachIndexed { i, b -> if (b.row * p.perRow + b.col != i) errs += "${b.name} is not in reading order" }
            order.zipWithNext().forEach { (a, b) ->
                if (p.wires.none { it.fromCol == a.col && it.fromRow == a.row && it.toCol == b.col && it.toRow == b.row }) errs += "no cable from ${a.name} to ${b.name}"
            }
            p.blocks.forEach { b -> if (b.col !in 0 until p.perRow) errs += "${b.name} sticks out of its row" }
        }
        p.empties.forEach { e -> if (p.adds.none { it.empty == e }) errs += "empty lane on row ${e.row} has no +" }
        println("== $step: ${p.cols} cols, ${p.rows} rows, starts ${p.starts.map { it.row to it.jacks }}, ends ${p.ends.map { it.row to it.jacks }}")
        p.blocks.sortedWith(compareBy({ it.row }, { it.col })).forEach { println("   r${it.row} c${it.col} ${it.name} -> ${it.next.map { n -> n.substringAfterLast('/') }}") }
        errs += cameraCheck(p)
        errs.forEach { println("   FAIL $it") }
        failures += errs.size
    }

    // The Board's camera (ChainMath): every block can be scrolled into a phone-sized window from either end,
    // and a pinch keeps the block under the fingers where it was.
    fun cameraCheck(p: ChainPlan): List<String> {
        val errs = ArrayList<String>()
        val d = 2.625f; val top = 16f; val vw = 411f * d; val vh = 300f * d
        for (z in listOf(0.7f, 1f, 1.6f)) {
            val g = ChainGeo(p, 58f * z, 78f * z, 26f * z, 102f * z, 64f)
            val maxX = maxOf(0f, (g.width + 8f) * d - vw); val maxY = maxOf(0f, (g.height + 24f + top + 16f) * d - vh)
            p.blocks.forEach { b ->
                val x0 = g.x(b.col) * d; val x1 = x0 + 78f * z * d
                val y0 = (top + g.top(b.row)) * d; val y1 = y0 + (58f * z + 22f) * d
                for (from in listOf(0f to 0f, maxX to maxY)) {
                    val ox = ChainMath.reveal(from.first, x0, x1, vw, 24f * d).coerceIn(0f, maxX)
                    val oy = ChainMath.reveal(from.second, y0, y1, vh, 24f * d).coerceIn(0f, maxY)
                    if (x0 < ox - 0.5f || x1 > ox + vw + 0.5f || y0 < oy - 0.5f || y1 > oy + vh + 0.5f)
                        errs += "${b.name} stays out of view at zoom $z"
                }
            }
        }
        val g1 = ChainGeo(p, 58f * 0.7f, 78f * 0.7f, 26f * 0.7f, 102f * 0.7f, 64f)
        val g2 = ChainGeo(p, 58f * 1.3f, 78f * 1.3f, 26f * 1.3f, 102f * 1.3f, 64f)
        val fx = 200f * d; val fy = 150f * d
        p.blocks.forEach { b ->
            val cx1 = (g1.x(b.col) + 39f * 0.7f) * d; val cy1 = (top + g1.cy(b.row)) * d
            val ox = ChainMath.zoomAround(cx1 - fx, fx, 64f * d, 1.3f / 0.7f)
            val oy = ChainMath.zoomAround(cy1 - fy, fy, top * d, 1.3f / 0.7f)
            val cx2 = (g2.x(b.col) + 39f * 1.3f) * d; val cy2 = (top + g2.cy(b.row)) * d
            if (kotlin.math.abs(cx2 - ox - fx) > 1f || kotlin.math.abs(cy2 - oy - fy) > 1f) errs += "pinch on ${b.name} slides it away"
        }
        return errs
    }

    fun draw(step: String, p: ChainPlan, dir: File) {
        val g = ChainGeo(p, 58f, 78f, 26f, 102f, 56f)
        val img = BufferedImage(g.width.toInt() + 20, g.height.toInt() + 84, BufferedImage.TYPE_INT_RGB)
        val c = img.createGraphics()
        c.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
        c.translate(10, 40); c.font = Font("SansSerif", Font.PLAIN, 11)
        c.color = Color.WHITE; c.drawString(step, 0, -20)
        c.color = Color(0x6B6E73); c.stroke = BasicStroke(1.5f)
        p.wires.forEach { w -> g.path(w).zipWithNext().forEach { (a, b) -> c.drawLine(a.first.toInt(), a.second.toInt(), b.first.toInt(), b.second.toInt()) } }
        p.blocks.forEach { b ->
            val x = g.left(b.col).toInt(); val y = g.top(b.row).toInt()
            c.color = Color.BLACK; c.fillRect(x, y, 58, 58)
            c.color = when { b.isSplit || b.isMixer -> Color(0xE6E6E3); else -> Color(0xFF7A1A) }; c.drawRect(x, y, 58, 58)
            c.color = Color.LIGHT_GRAY; c.drawString(b.name.take(11), x - 8, y + 74)
        }
        p.adds.forEach { a ->
            val x = g.left(a.col).toInt(); val y = g.top(a.row).toInt()
            c.color = Color.BLACK; c.fillRect(x, y, 58, 58); c.color = Color(0x2B2D31); c.drawRect(x, y, 58, 58)
            c.color = Color.GRAY; c.drawString("+", x + 26, y + 33); c.drawString(a.label, x + 8, y + 74)
        }
        p.empties.forEach {
            c.color = Color.WHITE
            c.drawString("In " + it.inputs.joinToString("+") { j -> j.substringAfterLast('_') }, 4, g.cy(it.row).toInt() + 4)
            c.drawString("Out " + it.outputs.joinToString("/") { j -> j.substringAfterLast('_') }, g.x(p.cols + 1).toInt() + 4, g.cy(it.row).toInt() + 4)
        }
        p.starts.forEach { c.color = Color.WHITE; c.drawString(if (it.jacks.isEmpty()) "No in" else "In " + it.jacks.joinToString("+") { j -> j.substringAfterLast('_') }, 4, g.cy(it.row).toInt() + 4) }
        p.ends.forEach { c.color = Color.WHITE; c.drawString(if (it.jacks.isEmpty()) "No out" else "Out " + it.jacks.joinToString("/") { j -> j.substringAfterLast('_') }, g.x(p.cols + 1).toInt() + 4, g.cy(it.row).toInt() + 4) }
        val y = g.top(p.newLaneRow).toInt() + 24; c.color = Color(0x2B2D31); c.drawRect(g.left(0).toInt(), y, 58, 58); c.color = Color.GRAY; c.drawString("+", g.left(0).toInt() + 26, y + 33)
        ImageIO.write(img, "png", File(dir, "%02d.png".format(++shot)))
    }

    fun step(name: String, dir: File, action: () -> Unit) {
        try { action() } catch (e: Exception) { println("   FAIL $name threw ${e.message}"); failures++ }
        val (b, i) = board(); val p = planChain(b, i); check(name, p); draw(name, p, dir)
        // The same board on a phone held upright: a long plain lane wraps onto rows of 3.
        val w = p.wrapped(3)
        if (w !== p) { check("$name (phone, rows of 3)", w); draw("$name (phone, rows of 3)", w, dir) }
    }

    @Test
    fun laneEdits() {
        val dir = File(System.getProperty("chain.out") ?: "build/chain").apply { mkdirs() }
        val ins = listOf("/graph/capture_2"); val outs = listOf("/graph/playback_1", "/graph/playback_2")
        step("demo preset", dir) {}
        step("In 1 trim +6, Out 2 level -3 (the chain stays as it is)", dir) {
            post("/api/board/io", "jack" to "/graph/capture_1", "gain" to 6.0)
            post("/api/board/io", "jack" to "/graph/playback_2", "level" to -3.0, "pan" to 20.0, "mute" to false)
            val o = JSONObject(demo.get("/api/board"))
            val in1 = o.getJSONArray("ins").getJSONObject(0); val outs = o.getJSONArray("outs")
            if (in1.optDouble("gain") != 6.0) { println("   FAIL In 1 trim is ${in1.optDouble("gain")}"); failures++ }
            if ((0..1).any { outs.getJSONObject(it).optDouble("level") != -3.0 }) { println("   FAIL Out 1 and 2 don't share the level"); failures++ }
        }
        step("empty lane In 2 -> Out 1/2", dir) { post("/api/board/emptylane", "inputs" to ins, "outputs" to outs) }
        step("empty lane moved to Out 2", dir) {
            post("/api/board/emptylane", "inputs" to ins, "outputs" to outs, "remove" to true)
            post("/api/board/emptylane", "inputs" to ins, "outputs" to listOf("/graph/playback_2"))
        }
        step("empty lane removed", dir) { post("/api/board/emptylane", "inputs" to ins, "outputs" to listOf("/graph/playback_2"), "remove" to true) }
        step("empty lane again, then its + adds a Compressor (no dry path left), removed again", dir) {
            post("/api/board/emptylane", "inputs" to ins, "outputs" to outs)
            post("/api/board/newlane", "uri" to "demo:Compressor", "inputs" to ins, "outputs" to outs)
            if (board().second.any { it.direct.isNotEmpty() }) throw RuntimeException("dry connection left behind")
            post("/api/board/remove", "id" to idOf("Compressor"))
        }
        step("new lane In 2 -> Out 1/2 with TS-9", dir) { post("/api/board/newlane", "uri" to "demo:TS-9 Screamer", "inputs" to ins, "outputs" to outs) }
        step("+ at the end of the new lane: Compressor", dir) { post("/api/board/add", "uri" to "demo:Compressor", "after" to idOf("TS-9 Screamer")) }
        step("+ again: Big Muff", dir) { post("/api/board/add", "uri" to "demo:Big Muff", "after" to idOf("Compressor")) }
        step("split the new lane at the Compressor", dir) { post("/api/board/split", "id" to idOf("Compressor")) }
        step("lane B of that split: Chorus", dir) {
            val sp = board().first.filter { it.isSplit }.maxBy { it.row }.id
            post("/api/board/add", "uri" to "demo:Chorus", "after" to sp, "lane" to 1)
        }
        step("before Chorus on lane B: Phaser (the lane starts with it now)", dir) {
            post("/api/board/add", "uri" to "demo:Phaser", "before" to idOf("Chorus"))
            val bs = board().first
            val ph = bs.first { it.name == "Phaser" }
            val sp = bs.filter { it.isSplit }.maxBy { it.row }
            if (idOf("Chorus") !in ph.next || sp.lanes.first { it.lane == 1 }.next != listOf(ph.id) || ph.row != sp.lanes.first { it.lane == 1 }.row) {
                println("   FAIL Phaser is not between the split and Chorus on lane B"); failures++
            }
        }
        step("before the first block of lane 1: Noise Gate (fed by In 1 now)", dir) {
            val first = board().first.filter { it.row == 0 && !it.isSplit }.minBy { it.col }
            post("/api/board/add", "uri" to "demo:Noise Gate", "before" to first.id)
            val bs = board().first
            val g = bs.first { it.name == "Noise Gate" && it.id != "/graph/gate" }
            if (first.id !in g.next || g.col != 0 || board().second.none { it.id == "/graph/capture_1" && g.id in it.links }) {
                println("   FAIL Noise Gate is not first on lane 1"); failures++
            }
        }
        step("replace Phaser with Ping Pong Delay (same place on lane B)", dir) {
            val sp = board().first.filter { it.isSplit }.maxBy { it.row }
            val lane = sp.lanes.first { it.lane == 1 }
            post("/api/board/replace", "id" to idOf("Phaser"), "uri" to "demo:Ping Pong Delay")
            val bs = board().first
            val td = bs.first { it.name == "Ping Pong Delay" }
            val laneNow = bs.first { it.id == sp.id }.lanes.first { it.lane == 1 }
            if (bs.any { it.name == "Phaser" } || laneNow.next != listOf(td.id) || idOf("Chorus") !in td.next || td.row != lane.row) {
                println("   FAIL Ping Pong Delay did not take Phaser's place"); failures++
            }
        }
        step("add lane C to the first split", dir) { post("/api/board/addlane", "id" to "/graph/split") }
        step("lane C: Octaver", dir) { post("/api/board/add", "uri" to "demo:Octaver", "after" to "/graph/split", "lane" to 2) }
        step("+ after the reverb on lane B", dir) { post("/api/board/add", "uri" to "demo:Plate Reverb", "after" to "/graph/reverb") }
        step("move the first split left", dir) { post("/api/board/move", "id" to "/graph/split", "dir" to -1) }
        step("drag Octaver up onto lane A (the drop finds that lane)", dir) {
            val p = planChain(board().first, board().second)
            val sp = p.blocks.first { it.id == "/graph/split" }
            val laneA = sp.lanes.first { it.lane == 0 }.row
            val hit = p.dropLane(idOf("Octaver"), laneA)
            if (hit != ("/graph/split" to 0)) { println("   FAIL drop on lane A gave $hit"); failures++ }
            if (p.dropLane(idOf("Octaver"), p.rows + 3) != null) { println("   FAIL drop below every lane moved it"); failures++ }
        }
        step("move Octaver to lane A", dir) { post("/api/board/tolane", "id" to idOf("Octaver"), "split" to "/graph/split", "lane" to 0) }
        step("new lane output: Out 1 only", dir) { post("/api/board/output", "id" to idOf("Big Muff"), "outputs" to listOf("/graph/playback_1")) }
        step("new lane output: back to Out 1/2", dir) {
            post("/api/board/output", "id" to idOf("Big Muff"), "outputs" to outs)
            val end = planChain(board().first, board().second).ends.firstOrNull { it.block == idOf("Big Muff") }
            if (end?.jacks != outs) { println("   FAIL back to Out 1/2 shows ${end?.jacks}"); failures++ }
        }
        step("new lane output: Out 2 only", dir) { post("/api/board/output", "id" to idOf("Big Muff"), "outputs" to listOf("/graph/playback_2")) }
        step("remove lane B of the first split (lane C becomes B)", dir) {
            post("/api/board/removelane", "id" to "/graph/split", "lane" to 1)
            val lanes = board().first.first { it.id == "/graph/split" }.lanes.map { it.lane }.sorted()
            if (lanes != lanes.indices.toList()) { println("   FAIL lanes left with gaps: $lanes"); failures++ }
        }
        step("remove the second split (keep lane A)", dir) { post("/api/board/remove", "id" to board().first.filter { it.isSplit }.maxBy { it.row }.id) }
        step("+ at the very end of lane 1 (after the mixer)", dir) { post("/api/board/add", "uri" to "demo:Gain", "after" to "/graph/mixer") }
        step("second new lane from In 1 + 2 mono out 1", dir) { post("/api/board/newlane", "uri" to "demo:Auto Wah", "inputs" to listOf("/graph/capture_1", "/graph/capture_2"), "outputs" to listOf("/graph/playback_1")) }
        step("remove TS-9 (first block of lane 2)", dir) { post("/api/board/remove", "id" to idOf("TS-9 Screamer")) }
        // Back to one plain lane, which wraps onto rows on a phone held upright (checked in step()).
        step("remove the first split (keep lane A)", dir) { post("/api/board/remove", "id" to "/graph/split") }
        step("remove the other lanes", dir) {
            listOf("Auto Wah", "Compressor", "Big Muff").forEach { n -> board().first.firstOrNull { it.name == n }?.let { post("/api/board/remove", "id" to it.id) } }
        }
        step("drag the first block two places right: shown at once, same as the pedal does it", dir) {
            val (b, i) = board()
            val first = b.filter { it.row == 0 }.minBy { it.col }
            val local = movedLocally(b, i, first.id, 2)
            post("/api/board/moveby", "id" to first.id, "steps" to 2)
            val order = { bs: List<Block> -> bs.filter { it.row == 0 }.sortedBy { it.col }.map { it.id } }
            if (local == null || order(local.first) != order(board().first)) {
                println("   FAIL drag preview ${local?.let { order(it.first) }} vs pedal ${order(board().first)}"); failures++
            }
        }
        if (shot == 0 || failures > 0 || board().first.any { it.row != 0 }) println("   (the plain lane check did not run)")
        println(if (failures == 0) "ALL GOOD" else "$failures FAILURES")
        assertEquals("lane checks failed (run with -Pverbose to see them)", 0, failures)
    }

    /** TONE3000 captures on the demo preset (gate, drive, NAM amp, cab, ...): where each kind goes, and the
     * NAM amp+cab block made the way the app makes it. */
    @Test
    fun toneCaptures() {
        val errs = ArrayList<String>()
        fun expect(ok: Boolean, what: String) { println((if (ok) "ok   " else "FAIL ") + what); if (!ok) errs += what }
        val plugins = JSONArray(demo.get("/api/plugins")).let { a -> (0 until a.length()).map { PluginEntry.from(a.getJSONObject(it)) } }
        fun plan(k: ToneKind) = planTone(k, board().first, plugins)!!
        fun run(w: ToneWay): String {
            w.on.forEach { post("/api/board/bypass", "id" to it, "on" to 0) }
            w.off.forEach { post("/api/board/bypass", "id" to it, "on" to 1) }
            return when {
                w.replace != null -> post("/api/board/replace", "id" to w.replace, "uri" to w.add!!.uri, "role" to w.add.role).getString("id")
                w.add != null -> post("/api/board/add", "uri" to w.add.uri, "role" to w.add.role,
                    *(if (w.add.before != null) arrayOf("before" to w.add.before) else arrayOf("after" to (w.add.after ?: "input")))).getString("id")
                else -> w.into!!
            }
        }
        fun block(id: String) = board().first.first { it.id == id }

        expect(ToneKind.of("ir", "") == ToneKind.Cab && ToneKind.of("nam", "full-rig") == ToneKind.Rig &&
            ToneKind.of("aida-x", "pedal") == ToneKind.Pedal && ToneKind.of("nam", "amp") == ToneKind.Amp, "tone kinds from format and gear")
        val amp = plan(ToneKind.Amp)
        expect(amp.direct && amp.ways[0].into == "/graph/nam", "amp capture: plays straight in the NAM amp")
        val cab = plan(ToneKind.Cab)
        expect(cab.direct && cab.ways[0].into == "/graph/cab", "cab IR: plays straight in the cab")
        val rig = plan(ToneKind.Rig)
        expect(!rig.direct && rig.ways[0].into == "/graph/nam" && rig.ways[0].off == listOf("/graph/cab")
            && rig.ways.any { it.into == "/graph/nam" && it.off.isEmpty() }, "full rig: NAM amp with the cab off first, or keep the cab")
        val pedal = plan(ToneKind.Pedal)
        expect(pedal.ways[0].add?.before == "/graph/nam" && pedal.ways.any { it.replace == "/graph/drive" }, "pedal: new NAM pedal before the amp, or swap the drive")
        val out = plan(ToneKind.Outboard)
        expect(out.ways[0].add?.after == "/graph/cab", "outboard: after the amp and cab")

        val addRig = rig.ways.first { it.add != null }
        val rigId = run(addRig)
        val r = block(rigId)
        expect(r.name == "NAM amp+cab" && r.role == "amp-cab" && rigId in block("/graph/nam").next, "NAM amp+cab block: named, marked, right after the amp")
        expect(block("/graph/nam").bypassed && block("/graph/cab").bypassed, "the amp and cab are off")
        expect(plan(ToneKind.Rig).let { it.direct && it.ways[0].into == rigId }, "next full rig: straight into the NAM amp+cab")
        val cab2 = plan(ToneKind.Cab)
        expect(!cab2.direct && cab2.ways[0].on == listOf("/graph/cab") && cab2.note.isNotBlank(), "cab IR now: turns the cab on, warns about two cabs")
        val amp2 = plan(ToneKind.Amp)
        expect(amp2.ways[0].into == "/graph/nam" && amp2.ways[0].on == listOf("/graph/nam"), "amp capture now: turns the NAM amp back on")

        // A preset with an amp sim and no NAM block: swap it, or add a NAM amp and turn it off.
        post("/api/board/remove", "id" to rigId); post("/api/board/remove", "id" to "/graph/nam")
        val sim = post("/api/board/add", "uri" to "demo:Tube Amp", "after" to "/graph/drive").getString("id")
        val swap = plan(ToneKind.Amp)
        expect(swap.ways.size == 2 && swap.ways[0].replace == sim && swap.ways[1].add?.before == sim && swap.ways[1].off == listOf(sim),
            "amp capture with an amp sim: swap it for a NAM amp, or add one and turn the sim off")
        val namId = run(swap.ways[0])
        expect(block(namId).name == "NAM amp" && board().first.none { it.id == sim } && namId in block("/graph/drive").next, "the NAM amp took the sim's place")
        post("/api/board/remove", "id" to "/graph/cab")
        val noCab = plan(ToneKind.Amp)
        expect(noCab.direct && noCab.note.contains("cab"), "no cab on: the amp capture plays, with a word about the cab")
        val addCab = plan(ToneKind.Cab)
        expect(addCab.ways[0].add?.after == namId, "cab IR with no cab: a cab goes right after the amp")
        println(if (errs.isEmpty()) "ALL GOOD" else "${errs.size} FAILURES")
        assertEquals("tone placement checks failed", 0, errs.size)
    }

    /** The Empty preset on the demo pedal: In 1 straight to Out 1/2, a block goes in from its "+", Save makes a new preset. */
    @Test
    fun emptyPreset() {
        val dir = File(System.getProperty("chain.out") ?: "build/chain").apply { mkdirs() }
        val presets = { JSONObject(demo.get("/api/presets")).getJSONArray("presets").let { a -> (0 until a.length()).map { a.getJSONObject(it) } } }
        val empty = presets().last()
        check(empty.optBoolean("empty") && empty.getString("title") == "Empty") { "Empty is listed last and marked" }
        val before = presets().size
        step("load Empty: In 1 plays straight to Out 1/2", dir) { demo.post("/api/command", "load:${empty.getInt("i")}") }
        val (b, i) = board()
        check(b.isEmpty() && planChain(b, i).empties.size == 1) { "Empty has no blocks and one empty lane: $b" }
        step("Empty: its + adds a TS-9", dir) { post("/api/board/add", "uri" to "demo:TS-9 Screamer", "after" to "/graph/capture_1") }
        post("/api/preset/save", "title" to "Empty", "asNew" to 0)
        val now = presets()
        check(now.size == before + 1 && now.last().optBoolean("empty") && now.any { it.getString("title") == "New preset" } &&
            JSONObject(demo.get("/api/presets")).getString("current") != "/demo/empty") { "Save from Empty makes a new preset" }
        println(if (failures == 0) "ALL GOOD" else "$failures FAILURES")
        assertEquals("Empty preset checks failed", 0, failures)
    }

    @Test
    fun cabIrPlans() {
        fun blk(id: String, plugin: String, cat: String, files: List<String> = emptyList(), off: Boolean = false, col: Int = 0) =
            Block("/graph/$id", "u:$id", plugin, plugin, "", cat, off, col, 0, false, files = files)
        val plugins = listOf(PluginEntry("https://hannesbraun.net/ns/lv2/airwindows/acceleration2", "Acceleration2", "Hannes Braun", "cab"),
            PluginEntry("http://moddevices.com/plugins/mod-devel/cabsim-IR-loader", "IR loader cabsim", "MOD", "cab"))
        check(cabPlugin(plugins, emptyList()) == "http://moddevices.com/plugins/mod-devel/cabsim-IR-loader") { "the IR loader, never Acceleration2" }
        val veja = listOf(blk("amp", "Amp", "amp", col = 0), blk("veja", "British 1960A", "cab", col = 1))
        val p1 = planTone(ToneKind.Cab, veja, plugins)!!
        check(p1.ways.size == 2 && p1.ways[0].replace == "/graph/veja" && p1.ways[0].add?.uri?.contains("cabsim-IR-loader") == true &&
            p1.ways[1].off == listOf("/graph/veja")) { "a cab with no IR slot: swap it for an IR loader, or add one and turn it off: ${p1.ways}" }
        val both = veja + blk("ir", "IR loader cabsim", "cab", files = listOf("cabsim"), off = true, col = 2)
        val p2 = planTone(ToneKind.Cab, both, plugins)!!
        check(p2.ways.size == 1 && p2.ways[0].into == "/graph/ir" && p2.ways[0].on == listOf("/graph/ir") && p2.ways[0].off == listOf("/graph/veja")) {
            "an IR loader in the preset takes it, the other cab goes off: ${p2.ways}" }
        println(if (failures == 0) "ALL GOOD" else "$failures FAILURES")
        assertEquals("Cab IR plan checks failed", 0, failures)
    }

    @Test
    fun jackLevels() {
        val g = DemoGraph()
        g.setIo("/graph/playback_2", JSONObject().put("own", -6.0))
        g.setIo("/graph/playback_1", JSONObject().put("level", -3.0))
        check(g.ioValues("/graph/playback_2").getDouble("own") == -6.0 && g.ioValues("/graph/playback_1").getDouble("own") == 0.0) {
            "Out 2 alone has its own level, Out 1 keeps its own" }
        check(g.ioValues("/graph/playback_2").getDouble("level") == -3.0) { "the pair level is still shared" }
        g.setIo("/graph/playback_1", JSONObject().put("own", 40.0))
        check(g.ioValues("/graph/playback_1").getDouble("own") == 12.0) { "a jack's own level stops at +12 dB" }
        println("ALL GOOD")
    }

    @Test
    fun effectPicks() {
        val a = org.json.JSONArray(demo.get("/api/plugins"))
        val list = (0 until a.length()).map { PluginEntry.from(a.getJSONObject(it)) }
        check(list.any { it.best } && list.any { !it.best }) { "the demo lists picks and other effects" }
        check(list.filter { it.best }.map { it.category }.toSet().containsAll(listOf("nam", "cab", "drive", "reverb"))) { "picks cover the main kinds" }
        check(PluginEntry.from(JSONObject().put("uri", "x").put("name", "Old")).best) { "an older pedal marks none: every effect counts" }
        // A non-pick added from "Show all effects" is a normal block with its kind.
        post("/api/board/add", "uri" to "demo:Decimator", "after" to "/graph/capture_1")
        check(board().first.any { it.name == "Decimator" && it.category == "drive" }) { "a non-pick adds like any effect" }
        println(if (failures == 0) "ALL GOOD" else "$failures FAILURES")
        assertEquals("Effect pick checks failed", 0, failures)
    }
}
