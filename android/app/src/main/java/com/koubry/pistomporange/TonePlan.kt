package com.koubry.pistomporange

/**
 * Where a TONE3000 capture plays on the current preset, worked out from the board: an amp capture goes in the
 * NAM amp, a full rig (amp + cab) in a NAM block with the cab turned off, a pedal capture in a NAM block before
 * the amp, an outboard capture after the amp and cab, a cab IR in the cab block. When the right block is there
 * it just plays; otherwise the player picks one of a few ways (add a NAM block, swap an amp sim for one, turn
 * a cab off). Plain Kotlin with no Compose, so the screen tests can check it against the demo board.
 */
enum class ToneKind(val role: String?, val blockName: String) {
    Amp("NAM_amp", "NAM amp"), Rig("NAM_amp_cab", "NAM amp+cab"), Pedal("NAM_pedal", "NAM pedal"),
    Outboard("NAM_outboard", "NAM outboard"), Cab(null, "cab");

    companion object {
        /** From a TONE3000 tone's format ("ir" for cab IRs) and gear. */
        fun of(format: String, gear: String) = when {
            format == "ir" -> Cab
            gear == "amp-cab" || gear == "full-rig" -> Rig
            gear == "pedal" -> Pedal
            gear == "outboard" -> Outboard
            else -> Amp
        }
    }

    /** The role a block added for this kind reports ("amp", "amp-cab", ...), or null for the cab. */
    val blockRole get() = role?.removePrefix("NAM_")?.replace('_', '-')
}

/** A block to add for the capture: right [after] or [before] a block ("input" for the start). */
data class ToneAdd(val uri: String, val role: String?, val after: String? = null, val before: String? = null)

/**
 * One way to play a capture. Board changes first ([on], [off], then [add] or [replace]), then the file goes into
 * [into], or into the block that was added or swapped in.
 */
data class ToneWay(
    val label: String, val detail: String,
    val into: String? = null, val add: ToneAdd? = null, val replace: String? = null,
    val off: List<String> = emptyList(), val on: List<String> = emptyList(),
) {
    val changesBoard get() = add != null || replace != null || off.isNotEmpty() || on.isNotEmpty()
}

/** The ways to play a capture, best first, and something worth knowing about this preset ([note], may be blank). */
data class TonePlan(val kind: ToneKind, val ways: List<ToneWay>, val note: String = "") {
    /** One way that changes nothing on the board: it plays straight away, nothing to ask. */
    val direct get() = ways.size == 1 && !ways[0].changesBoard
}

private val AFTER_AMP = setOf("modulation", "delay", "reverb", "split", "mixer")

/** The NAM plugin on this pedal (it also plays AIDA-X models), or null. */
fun namPlugin(plugins: List<PluginEntry>) =
    plugins.firstOrNull { it.category == "nam" && ("neural-amp-modeler" in it.uri || it.name.contains("Neural Amp", true)) }
        ?: plugins.firstOrNull { it.category == "nam" }

private val IR_NAME = Regex("""\bIR\b|loader|convol""", RegexOption.IGNORE_CASE)
/** IR loaders on the pedal, best first: MOD's cabsim loader (what TONE3000 IRs are made for), then the others. */
private val IR_LOADERS = listOf("cabsim-IR-loader", "ConvolutionLoader", "zeroconvolv")

/** A block that loads an IR file. An older pedal doesn't say which files a block takes: then its name tells. */
fun Block.takesIr() = "cabsim" in files || "ir" in files || (files.isEmpty() && category == "cab" && IR_NAME.containsMatchIn("$plugin $name"))

/** The IR loader to add for an IR: the one this preset already uses, else the best one the pedal has. Never a
 *  plugin that only looks like a cab by name (Acceleration2 once came out as one). */
fun cabPlugin(plugins: List<PluginEntry>, blocks: List<Block>) =
    blocks.firstOrNull { it.takesIr() }?.uri
        ?: IR_LOADERS.firstNotNullOfOrNull { k -> plugins.firstOrNull { k in it.uri }?.uri }
        ?: plugins.firstOrNull { it.category == "cab" && IR_NAME.containsMatchIn(it.name) }?.uri

fun planTone(kind: ToneKind, blocks: List<Block>, plugins: List<PluginEntry>): TonePlan? {
    val chain = blocks.filter { !it.detached }.sortedWith(compareBy({ it.row }, { it.col }))
    val fx = chain.filter { !it.isSplit && !it.isMixer }
    // A NAM block someone added by hand, or a factory one, is the amp.
    fun roleOf(b: Block) = if (b.category == "nam") b.role ?: "amp" else null
    val cabsOn = fx.filter { it.category == "cab" && !it.bypassed }.map { it.id }
    fun name(id: String) = blocks.firstOrNull { it.id == id }?.name ?: "it"
    fun names(ids: List<String>) = ids.joinToString(" and ") { name(it) }
    fun goOff(ids: List<String>) = names(ids) + if (ids.size > 1) " go off" else " goes off"
    // Where a new block goes: before the first block of [cats] in the chain, else at the end of the first lane.
    fun place(uri: String, role: String?, beforeCats: Set<String>, afterOf: List<Block> = emptyList()): Pair<ToneAdd, String> {
        afterOf.lastOrNull()?.let { return ToneAdd(uri, role, after = it.id) to "after ${it.name}" }
        chain.firstOrNull { it.category in beforeCats }?.let { return ToneAdd(uri, role, before = it.id) to "before ${it.name}" }
        val last = chain.lastOrNull { it.row == (chain.firstOrNull()?.row ?: 0) }
        return ToneAdd(uri, role, after = last?.id ?: "input") to (if (last == null) "as the first block" else "after ${last.name}")
    }
    fun load(b: Block, off: List<String> = emptyList(), label: String = "Play it in ${b.name}", detail: String = "") =
        ToneWay(label, detail.ifBlank { if (b.bypassed) "${b.name} is off. It gets turned on." else "" }, into = b.id,
            on = if (b.bypassed) listOf(b.id) else emptyList(), off = off)

    if (kind == ToneKind.Cab) {
        val loaders = fx.filter { it.takesIr() }
        val cab = loaders.firstOrNull { !it.bypassed } ?: loaders.firstOrNull()
        val rigOn = fx.firstOrNull { roleOf(it) == "amp-cab" && !it.bypassed }
        val note = if (rigOn != null) "${rigOn.name} has a cab in it already: with this IR on too you hear two cabs." else ""
        // Cabs with their own speakers built in (no IR file): the IR takes over from them.
        val fixed = fx.filter { it.category == "cab" && !it.takesIr() }
        val fixedOn = fixed.filter { !it.bypassed }.map { it.id }
        if (cab != null) return TonePlan(kind, listOf(load(cab, fixedOn,
            detail = if (fixedOn.isEmpty()) "" else "${goOff(fixedOn)}: one cab at a time.")), note)
        val uri = cabPlugin(plugins, blocks) ?: return null
        if (fixed.isNotEmpty()) {
            val f = fixed.firstOrNull { !it.bypassed } ?: fixed.first()
            return TonePlan(kind, listOf(
                ToneWay("Swap ${f.name} for an IR loader", "${f.name} has its own speakers and takes no IR file. The IR loader takes its place.",
                    add = ToneAdd(uri, null), replace = f.id, off = fixedOn - f.id),
                ToneWay("Add an IR loader, turn ${names(fixedOn.ifEmpty { listOf(f.id) })} off", "${f.name} stays where it is, switched off.",
                    add = ToneAdd(uri, null, before = f.id), off = fixedOn),
            ), note)
        }
        val (add, where) = place(uri, null, AFTER_AMP, fx.filter { roleOf(it) == "amp" || it.category == "amp" })
        return TonePlan(kind, listOf(ToneWay("Add an IR loader $where", "This preset has no cab block yet.", add = add)), note)
    }

    val nam = namPlugin(plugins)?.uri ?: return null
    val role = kind.role!!
    val own = fx.firstOrNull { roleOf(it) == kind.blockRole }
    return when (kind) {
        ToneKind.Amp -> {
            val noCab = if (cabsOn.isEmpty() && fx.none { roleOf(it) == "amp-cab" && !it.bypassed })
                "No cab is on in this preset: an amp capture on its own sounds harsh. Add a cab IR, or try an Amp + cab capture." else ""
            if (own != null) return TonePlan(kind, listOf(load(own)), noCab)
            val sim = fx.firstOrNull { it.category == "amp" }
            if (sim != null) TonePlan(kind, listOf(
                ToneWay("Swap ${sim.name} for a NAM amp", "The NAM amp takes its place in the chain.", add = ToneAdd(nam, role), replace = sim.id),
                ToneWay("Add a NAM amp, turn ${sim.name} off", "${sim.name} stays where it is, switched off.",
                    add = ToneAdd(nam, role, before = sim.id), off = listOf(sim.id)),
            ), noCab) else {
                val (add, where) = place(nam, role, setOf("cab") + AFTER_AMP)
                TonePlan(kind, listOf(ToneWay("Add a NAM amp $where", "This preset has no amp block yet.", add = add)), noCab)
            }
        }
        ToneKind.Rig -> {
            val amp = fx.firstOrNull { roleOf(it) == "amp" }
            val sim = fx.firstOrNull { it.category == "amp" }
            val cabNote = if (cabsOn.isEmpty()) "" else ", turn ${names(cabsOn)} off"
            val cabWhy = if (cabsOn.isEmpty()) "" else " The capture has its cab in it, so ${goOff(cabsOn)}."
            if (own != null) {
                // Its own block: whatever amp and cab came back on go off again.
                val off = cabsOn + listOfNotNull(amp, sim).filter { !it.bypassed }.map { it.id }
                return TonePlan(kind, listOf(load(own, off, detail = if (off.isEmpty()) "" else "${goOff(off)}: the capture has its amp and cab in it.")))
            }
            // The NAM amp with no cab on: it just plays there, like an amp capture.
            if (amp != null && cabsOn.isEmpty()) return TonePlan(kind, listOf(load(amp)))
            val ways = mutableListOf<ToneWay>()
            if (amp != null) {
                ways += load(amp, cabsOn, label = "Play it in ${amp.name}$cabNote", detail = cabWhy.trim())
                if (cabsOn.isNotEmpty()) ways += load(amp, label = "Play it in ${amp.name}, keep ${names(cabsOn)} on",
                    detail = "Two cabs: the one in the capture and yours.")
                ways += ToneWay("Add a NAM amp+cab block", "Right after ${amp.name}; ${goOff(listOf(amp.id) + cabsOn)}. Your amp stays for other captures.",
                    add = ToneAdd(nam, role, after = amp.id), off = listOf(amp.id) + cabsOn)
            } else if (sim != null) {
                ways += ToneWay("Swap ${sim.name} for a NAM amp+cab$cabNote", "The NAM block takes its place in the chain.$cabWhy",
                    add = ToneAdd(nam, role), replace = sim.id, off = cabsOn)
                ways += ToneWay("Add a NAM amp+cab, turn ${names(listOf(sim.id) + cabsOn)} off", "${sim.name} stays where it is, switched off.",
                    add = ToneAdd(nam, role, before = sim.id), off = listOf(sim.id) + cabsOn)
            } else {
                val (add, where) = place(nam, role, setOf("cab") + AFTER_AMP)
                ways += ToneWay("Add a NAM amp+cab $where$cabNote", "This preset has no amp block yet.$cabWhy", add = add, off = cabsOn)
            }
            TonePlan(kind, ways)
        }
        ToneKind.Pedal -> {
            if (own != null) return TonePlan(kind, listOf(load(own)))
            val amps = setOf("nam", "amp", "cab") + AFTER_AMP
            val (add, where) = place(nam, role, amps)
            val ways = mutableListOf(ToneWay("Add a NAM pedal $where", "Your other pedals stay as they are.", add = add))
            fx.firstOrNull { it.category == "drive" }?.let { d ->
                ways += ToneWay("Swap ${d.name} for a NAM pedal", "The NAM pedal takes its place in the chain.", add = ToneAdd(nam, role), replace = d.id)
            }
            TonePlan(kind, ways)
        }
        ToneKind.Outboard -> {
            if (own != null) return TonePlan(kind, listOf(load(own)))
            val (add, where) = place(nam, role, AFTER_AMP, fx.filter { roleOf(it) in setOf("amp", "amp-cab") || it.category in setOf("amp", "cab") })
            TonePlan(kind, listOf(ToneWay("Add a NAM outboard block $where", "Outboard gear (preamps, compressors, EQs) goes after the amp.", add = add)))
        }
        ToneKind.Cab -> error("handled above")
    }
}
