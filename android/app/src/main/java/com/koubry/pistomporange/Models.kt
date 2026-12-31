package com.koubry.pistomporange

import org.json.JSONObject

private fun JSONObject.strings(k: String) = optJSONArray(k)?.let { a -> (0 until a.length()).map { a.optString(it) } } ?: emptyList()

/** One lane out of a Split: its row on screen, what it feeds, and whether it is still empty. */
data class Lane(val lane: Int, val row: Int, val next: List<String>, val empty: Boolean) {
    val letter get() = ('A' + lane).toString()
}

data class Block(
    val id: String, val uri: String, val name: String, val plugin: String, val brand: String,
    val category: String, val bypassed: Boolean, val col: Int, val row: Int, val detached: Boolean,
    val next: List<String> = emptyList(), val lanes: List<Lane> = emptyList(), val mixer: String? = null,
    /** What a NAM block was added for ("amp", "amp-cab", "pedal", "outboard"); null for any other block. */
    val role: String? = null,
    /** The kinds of file it loads ("cabsim" = an IR, "nammodel"...); empty for none, or an older pedal. */
    val files: List<String> = emptyList(),
) {
    val isSplit get() = category == "split"
    val isMixer get() = category == "mixer"

    companion object {
        fun from(o: JSONObject) = Block(
            o.optString("id"), o.optString("uri"), o.optString("name"), o.optString("plugin"), o.optString("brand"),
            o.optString("category", "utility"), o.optBoolean("bypassed"), o.optInt("col"), o.optInt("row"), o.optBoolean("detached"),
            o.strings("next"),
            o.optJSONArray("lanes")?.let { a -> (0 until a.length()).mapNotNull { i -> a.optJSONObject(i)?.let {
                Lane(it.optInt("lane"), it.optInt("row"), it.strings("next"), it.optBoolean("empty")) } } } ?: emptyList(),
            o.optString("mixer").ifBlank { null },
            o.optString("role").ifBlank { null },
            o.optJSONArray("files")?.let { a -> (0 until a.length()).map { a.optString(it) } } ?: emptyList(),
        )
    }
}

/** An interface jack: "In 1", "Out 2". [row] is the lane it starts or ends; [links] the blocks on it;
 *  [direct] = outputs an input is wired to with no blocks between (an empty lane).
 *  [gain] is an input's trim; [level], [pan] and [mute] belong to an output's pair (Out 1+2, Out 3+4).
 *  An input's hum (0 off, 1 auto, 2 50 Hz, 3 60 Hz) and noise (0 off, 1 auto, 2 manual, with [noiseThresh] and
 *  [noiseDepth] in dB) removal, what Auto found ([humFound] Hz on [humLines] harmonics, [noiseFloor] dB), and
 *  [clean]: the pedal's In block has them (after an update: from the next audio start). */
data class Jack(
    val id: String, val label: String, val row: Int?, val links: List<String>, val direct: List<String> = emptyList(),
    val gain: Float = 0f, val level: Float = 0f, val pan: Float = 0f, val mute: Boolean = false,
    val hum: Int = 0, val noise: Int = 0, val noiseThresh: Float = -70f, val noiseDepth: Float = 15f,
    val humFound: Int? = null, val humLines: Int? = null, val noiseFloor: Float? = null, val clean: Boolean = false,
    /** An output's own level (dB), on top of its pair's level. */
    val own: Float = 0f,
    /** The pickup built into an input (the In block): on, your pickup (0 Auto), sounds like (0..19), position (0 as
     *  played, 1 neck, 2 bridge), tone; what Auto found ([puFoundHz], [puFoundType] 1..5) and how [puSure] it is;
     *  [pickupOk]: the pedal's In block has it (after an update: from the next audio start). */
    val pickup: Boolean = false, val puSource: Int = 0, val puTarget: Int = 0, val puPosition: Int = 0, val puTone: Float = 1f,
    val puFoundHz: Int = 0, val puFoundType: Int = 0, val puSure: Float = 0f, val pickupOk: Boolean = false,
) {
    val isInput get() = id.startsWith("/graph/capture_")
    val number get() = id.substringAfterLast('_').toIntOrNull() ?: 0
    /** "Out 1 and 2": the pair an output's level and balance apply to. */
    val pairLabel get() = (if (number % 2 == 1) number else number - 1).let { "Out $it and ${it + 1}" }

    companion object {
        fun from(o: JSONObject, links: String) = Jack(o.optString("id"), o.optString("label"),
            if (o.isNull("row") || !o.has("row")) null else o.optInt("row"), o.strings(links), o.strings("direct"),
            o.optDouble("gain", 0.0).toFloat(), o.optDouble("level", 0.0).toFloat(), o.optDouble("pan", 0.0).toFloat(),
            o.optBoolean("mute"), o.optInt("hum"), o.optInt("noise"), o.optDouble("noise_thresh", -70.0).toFloat(),
            o.optDouble("noise_depth", 15.0).toFloat(), o.takeIf { it.has("hum_found") }?.optInt("hum_found"),
            o.takeIf { it.has("hum_lines") }?.optInt("hum_lines"),
            o.takeIf { it.has("noise_floor") }?.optDouble("noise_floor")?.toFloat(), o.optBoolean("clean"),
            o.optDouble("own", 0.0).toFloat(), o.optBoolean("pickup"), o.optInt("pu_source"), o.optInt("pu_target"),
            o.optInt("pu_position"), o.optDouble("pu_tone", 1.0).toFloat(), o.optInt("pu_found_hz"), o.optInt("pu_found_type"),
            o.optDouble("pu_sure", 0.0).toFloat(), o.optBoolean("pickup_ok"))
    }
}

data class Option(val label: String, val value: Float)

data class Control(
    val symbol: String, val name: String, val min: Float, val max: Float, val default: Float, val value: Float,
    val toggle: Boolean, val integer: Boolean, val log: Boolean, val options: List<Option>, val unit: String,
) {
    fun toNorm(v: Float): Float {
        if (max <= min) return 0f
        if (log && min > 0f) return (Math.log((v / min).toDouble()) / Math.log((max / min).toDouble())).toFloat().coerceIn(0f, 1f)
        return ((v - min) / (max - min)).coerceIn(0f, 1f)
    }

    fun fromNorm(n: Float): Float {
        var v = if (log && min > 0f) (min * Math.pow((max / min).toDouble(), n.toDouble())).toFloat() else min + (max - min) * n
        if (integer) v = Math.round(v).toFloat()
        return v.coerceIn(min, max)
    }

    fun display(v: Float = value): String {
        options.firstOrNull { it.value == v }?.let { return it.label }
        if ((symbol == "pan" || symbol.endsWith("_pan")) && min < 0f) {
            val p = Math.round(v)
            return if (p == 0) "Centre" else if (p < 0) "L ${-p}" else "R $p"
        }
        val num = when {
            integer -> "%d".format(Math.round(v))
            kotlin.math.abs(v) >= 100 -> "%.0f".format(v)
            kotlin.math.abs(v) >= 10 || max - min >= 20f -> "%.1f".format(v)
            else -> "%.2f".format(v)
        }
        return if (unit.isBlank()) num else "$num $unit"
    }

    companion object {
        fun from(o: JSONObject): Control {
            val opts = o.optJSONArray("options")
            return Control(
                o.optString("symbol"), o.optString("name"), o.optDouble("min", 0.0).toFloat(), o.optDouble("max", 1.0).toFloat(),
                o.optDouble("default", 0.0).toFloat(), o.optDouble("value", 0.0).toFloat(), o.optBoolean("toggle"),
                o.optBoolean("integer"), o.optBoolean("log"),
                (0 until (opts?.length() ?: 0)).mapNotNull { i -> opts?.optJSONObject(i)?.let { Option(it.optString("label"), it.optDouble("value").toFloat()) } },
                o.optString("unit"),
            )
        }
    }
}

data class FileParam(val uri: String, val name: String, val types: List<String>, val value: String)

data class BlockDetail(
    val id: String, val name: String, val plugin: String, val brand: String, val category: String,
    val bypassed: Boolean, val controls: List<Control>, val files: List<FileParam>,
    /** what the plugin reports back (the Pickup block: found_hz, found_type, sure) */
    val readings: Map<String, Float> = emptyMap(), val uri: String = "",
) {
    val isPickup get() = uri.endsWith("#pickup") || (plugin == "Pickup" && brand == "piStompOrange")

    companion object {
        fun from(o: JSONObject): BlockDetail {
            val c = o.optJSONArray("controls")
            val f = o.optJSONArray("files")
            return BlockDetail(
                o.optString("id"), o.optString("name"), o.optString("plugin"), o.optString("brand"),
                o.optString("category", "utility"), o.optBoolean("bypassed"),
                (0 until (c?.length() ?: 0)).mapNotNull { i -> c?.optJSONObject(i)?.let(Control::from) },
                (0 until (f?.length() ?: 0)).mapNotNull { i ->
                    f?.optJSONObject(i)?.let { p ->
                        val t = p.optJSONArray("types")
                        FileParam(p.optString("uri"), p.optString("name"),
                            (0 until (t?.length() ?: 0)).map { t!!.optString(it) }, p.optString("value"))
                    }
                },
                o.optJSONObject("readings")?.let { r -> r.keys().asSequence().associateWith { r.optDouble(it, 0.0).toFloat() } } ?: emptyMap(),
                o.optString("uri"),
            )
        }
    }
}

/** One effect the pedal has. [best]: one of the picks the add sheet shows first (an older pedal marks none: all count). */
data class PluginEntry(val uri: String, val name: String, val brand: String, val category: String, val best: Boolean = true) {
    companion object {
        fun from(o: JSONObject) = PluginEntry(o.optString("uri"), o.optString("name"), o.optString("brand"),
            o.optString("category", "utility"), o.optBoolean("best", true))
    }
}

data class Scene(val i: Int, val name: String)
data class UserFile(val path: String, val name: String, val folder: String)

data class BtDevice(val address: String, val name: String, val connected: Boolean)

data class BtAudio(
    val enabled: Boolean, val mode: String, val volume: Int, val pan: Int, val device: String, val codec: String,
    val pairing: Boolean, val devices: List<BtDevice> = emptyList(),
    /** Why no music is heard, in words; blank when nothing looks wrong. */
    val problem: String = "", val playing: Boolean? = null,
) {
    companion object {
        fun from(o: JSONObject): BtAudio {
            val d = o.optJSONArray("devices")
            return BtAudio(o.optBoolean("enabled", true), o.optString("mode", "balanced"), o.optInt("volume", 70),
                o.optInt("pan"), o.optString("device"), o.optString("codec"), o.optBoolean("pairing"),
                (0 until (d?.length() ?: 0)).mapNotNull { i -> d?.optJSONObject(i)?.let {
                    BtDevice(it.optString("address"), it.optString("name"), it.optBoolean("connected")) } },
                o.optString("problem"), if (o.has("playing")) o.optBoolean("playing") else null)
        }
    }
}

/** Click track on the pedal's outputs; follows the preset tempo. */
data class Metronome(val on: Boolean = false, val volume: Int = 50, val beats: Int = 4, val accent: Boolean = true, val sound: String = "click") {
    companion object {
        fun from(o: JSONObject) = Metronome(o.optBoolean("on"), o.optInt("volume", 50), o.optInt("beats", 4),
            o.optBoolean("accent", true), o.optString("sound", "click"))
    }
}

/** Peak level of one interface jack in dBFS: [db] since the last read, [hold] and [clip] since the last reset. */
data class Level(val name: String, val db: Double, val hold: Double, val clip: Boolean)
data class Levels(val inputs: List<Level> = emptyList(), val outputs: List<Level> = emptyList()) {
    companion object {
        private fun list(a: org.json.JSONArray?) = (0 until (a?.length() ?: 0)).map { i ->
            val o = a!!.getJSONObject(i)
            Level(o.optString("name"), o.optDouble("db", -90.0), o.optDouble("hold", -90.0), o.optBoolean("clip"))
        }
        fun from(o: JSONObject) = Levels(list(o.optJSONArray("in")), list(o.optJSONArray("out")))
    }
}

/** When each part of the pedal was ready after power-on (seconds after Linux started), from /api/boot. */
data class BootStep(val name: String, val s: Double?)
data class BootRun(val at: Long, val version: String, val sound: Double?, val wifi: Double?, val bluetooth: Double?, val finished: Double?)
data class BootInfo(val steps: List<BootStep> = emptyList(), val slowest: List<BootStep> = emptyList(),
                    val beforeLinux: String = "", val history: List<BootRun> = emptyList(), val audioStarts: Int = 0,
                    val restart: List<BootStep> = emptyList()) {
    val sound: Double? get() = steps.firstOrNull { it.name.startsWith("Sound") }?.s

    companion object {
        private fun num(o: JSONObject, k: String) = if (o.isNull(k) || !o.has(k)) null else o.optDouble(k)
        private fun steps(a: org.json.JSONArray?) = (0 until (a?.length() ?: 0)).map { i ->
            val s = a!!.getJSONObject(i); BootStep(s.optString("name"), num(s, "s")) }
        fun from(o: JSONObject): BootInfo {
            val h = o.optJSONArray("history")
            return BootInfo(steps(o.optJSONArray("steps")), steps(o.optJSONArray("slowest")), o.optString("before_linux"),
                (0 until (h?.length() ?: 0)).map { i -> val r = h!!.getJSONObject(i)
                    BootRun(r.optLong("at"), r.optString("version"), num(r, "sound"), num(r, "wifi"), num(r, "bluetooth"), num(r, "finished")) }
                    .reversed(), o.optInt("audio_starts"),
                o.optJSONObject("audio_restart")?.let { r -> listOf("Stopping" to "stop", "Audio engine" to "jack", "Effects host" to "mod_host",
                    "Editor" to "mod_ui", "Total" to "total").map { (n, k) -> BootStep(n, num(r, k)) } } ?: emptyList())
        }
    }
}

data class TunerReading(val active: Boolean = false, val hz: Double = 0.0, val note: String = "", val octave: Int = 0,
                        val cents: Double = 0.0, val db: Double = -120.0) {
    companion object {
        fun from(o: JSONObject) = TunerReading(o.optBoolean("active"), o.optDouble("hz", 0.0), o.optString("note"),
            o.optInt("octave"), o.optDouble("cents", 0.0), o.optDouble("db", -120.0))
    }
}

/** An amp capture or cabinet file on the pedal ([path] inside user-files; [kind] amp, cab or reverb). */
data class PedalFile(
    val path: String, val name: String, val kind: String, val top: String, val folder: String, val size: Long, val mtime: Long,
    val presets: List<String>, val current: Boolean,
) {
    companion object {
        fun list(o: JSONObject): List<PedalFile> {
            val a = o.optJSONArray("files") ?: return emptyList()
            return (0 until a.length()).mapNotNull { a.optJSONObject(it) }.map { f ->
                val ps = f.optJSONArray("presets")
                PedalFile(f.optString("path"), f.optString("name"), f.optString("kind"), f.optString("top"), f.optString("folder"),
                    f.optLong("size"), f.optLong("mtime"), (0 until (ps?.length() ?: 0)).map { ps!!.optString(it) }, f.optBoolean("current"))
            }
        }
    }
}

/** One looper track: [state] empty, armed (waits for the first note), recording, playing, overdubbing or stopped;
 *  [length] and [position] in seconds; [layers] the recording and its overdubs still in use. */
data class LoopTrack(val state: String = "empty", val length: Double = 0.0, val position: Double = 0.0, val layers: Int = 0,
                     val undo: Boolean = false, val redo: Boolean = false, val reverse: Boolean = false, val half: Boolean = false,
                     val level: Float = 1f) {
    companion object {
        fun from(o: JSONObject) = LoopTrack(o.optString("state", "empty"), o.optDouble("length", 0.0), o.optDouble("position", 0.0),
            o.optInt("layers"), o.optInt("undo") != 0, o.optInt("redo") != 0, o.optInt("reverse") != 0, o.optInt("half") != 0,
            o.optDouble("level", 1.0).toFloat())
    }
}

data class SavedLoop(val name: String, val size: Long, val mtime: Long)

/** The pedal's looper: three tracks in step, its settings, how full its memory is, and the loops saved on the pedal. */
data class LooperState(val running: Boolean = false, val tracks: List<LoopTrack> = List(3) { LoopTrack() },
                       val autorec: Boolean = false, val sync: Boolean = true, val setTempo: Boolean = true, val decay: Float = 1f,
                       val threshold: Float = -34f, val memory: Float = 0f, val seconds: Int = 120, val foundTempo: Double = 0.0,
                       val loops: List<SavedLoop> = emptyList(), val countIn: Boolean = false,
                       /** How many outputs of the preset the looper hears (0: nothing reaches it; -1: not known yet). */
                       val sources: Int = -1,
                       /** Record before the effects (the loops play into the preset, re-amped live); [dryNow]: how the
                        *  looper is wired now (the setting takes effect once every track is empty). */
                       val dry: Boolean = false, val dryNow: Boolean = false,
                       /** How long the first loop is, in bars (0: as many as were played). */
                       val bars: Int = 0) {
    val anyLoop get() = tracks.any { it.state != "empty" && it.state != "armed" && it.state != "counting" }
    companion object {
        fun from(o: JSONObject): LooperState {
            val t = o.optJSONArray("tracks")
            val l = o.optJSONArray("loops")
            return LooperState(o.optBoolean("running"), (0 until (t?.length() ?: 0)).map { LoopTrack.from(t!!.getJSONObject(it)) }.ifEmpty { List(3) { LoopTrack() } },
                o.optBoolean("autorec"), o.optBoolean("sync", true), o.optBoolean("set_tempo", true), o.optDouble("decay", 1.0).toFloat(),
                o.optDouble("threshold", -34.0).toFloat(), o.optDouble("memory", 0.0).toFloat(), o.optInt("seconds", 120),
                o.optDouble("found_tempo", 0.0),
                (0 until (l?.length() ?: 0)).map { val x = l!!.getJSONObject(it); SavedLoop(x.optString("name"), x.optLong("size"), x.optLong("mtime")) },
                o.optBoolean("countin"), o.optInt("sources", -1), o.optBoolean("dry"), o.optBoolean("dry_now", o.optBoolean("dry")), o.optInt("bars"))
        }
    }
}

/** A Jam style: its name, usual tempo, the kit and bass it brings, beats in a bar. */
data class JamStyle(val name: String, val bpm: Int, val kit: Int, val bass: Int, val beats: Int)

/** The band: drums and bass that follow the player. [state] stopped, waiting (for the player's first notes), intro,
 *  playing or ending; [part] verse or chorus; [chord] and [key] what it hears; [soloing] single notes over the changes. */
data class JamState(val available: Boolean = true, val state: String = "stopped", val part: String = "verse", val bar: Int = 0,
                    val beat: Int = 1, val bpm: Double = 100.0, val chord: String = "", val key: String = "", val intensity: Float = 0f,
                    val soloing: Boolean = false, val cycle: Int = 0, val heard: Boolean = false,
                    val style: Int = 0, val kit: Int = -1, val bass: Int = -1, val playingKit: Int = -1, val playingBass: Int = -1,
                    val drums: Float = 0.65f, val bassLevel: Float = 0.6f,
                    val followTempo: Boolean = false, val followChords: Boolean = true, val followDynamics: Boolean = true,
                    val stopWithMe: Boolean = true, val countIn: Boolean = true,
                    /** The trained drummer plays the grooves (on by default when the pedal has it). */
                    val drummer: Boolean = true, val hasDrummer: Boolean = false,
                    /** How the band ends: 0 a fill and the style's ending, 1 one hit, 2 fade out. */
                    val ending: Int = 0,
                    val styles: List<JamStyle> = emptyList(), val kits: List<String> = emptyList(), val basses: List<String> = emptyList()) {
    val playing get() = state == "playing" || state == "intro" || state == "ending"
    val styleName get() = styles.getOrNull(style)?.name ?: ""
    companion object {
        private fun strings(a: org.json.JSONArray?) = (0 until (a?.length() ?: 0)).map { a!!.optString(it) }
        fun from(o: JSONObject): JamState {
            val st = o.optJSONArray("styles")
            return JamState(o.optBoolean("available", true), o.optString("state", "stopped"), o.optString("part", "verse"), o.optInt("bar"),
                o.optInt("beat", 1), o.optDouble("bpm", 100.0), o.optString("chord"), o.optString("key"), o.optDouble("intensity", 0.0).toFloat(),
                o.optBoolean("soloing"), o.optInt("cycle"), o.optBoolean("heard"),
                o.optInt("style"), o.optInt("kit", -1), o.optInt("bass", -1), o.optInt("playing_kit", -1), o.optInt("playing_bass", -1),
                o.optDouble("drums", 0.65).toFloat(), o.optDouble("bass_level", 0.6).toFloat(),
                o.optBoolean("follow_tempo"), o.optBoolean("follow_chords", true), o.optBoolean("follow_dynamics", true),
                o.optBoolean("stop_with_me", true), o.optBoolean("count_in", true),
                o.optBoolean("drummer", true), o.optBoolean("has_drummer"), o.optInt("ending", 0).coerceIn(0, 2),
                (0 until (st?.length() ?: 0)).map { val x = st!!.getJSONObject(it); JamStyle(x.optString("name"), x.optInt("bpm", 100), x.optInt("kit"), x.optInt("bass"), x.optInt("beats", 4)) },
                strings(o.optJSONArray("kits")), strings(o.optJSONArray("basses")))
        }
    }
}

/** A chain tone match built for one guitar: in words, how close (0..100), its level. */
data class TmBuilt(val sounds: String, val match: Int, val distance: Double)

/** One of the pedal's own presets that comes close to a guitar. */
data class TmPreset(val name: String, val match: Int, val sounds: String)

/** One guitar in the song: where it sits, what it sounds like, the chain built for it, presets that come close. */
/** One of the last listens kept on the pedal. */
data class TmListen(val id: String, val at: Long, val artist: String, val title: String, val guitars: Int, val current: Boolean) {
    val name get() = listOf(artist, title).filter { it.isNotBlank() }.joinToString(" - ").ifBlank { "A song" }
}

data class TmPart(val name: String, val where: String, val sounds: String, val share: Float, val built: TmBuilt?, val presets: List<TmPreset>)

/** Tone match on the pedal: its state, the step it is on, the song and player, the guitars found. */
data class ToneMatchState(val state: String = "idle", val step: String = "", val progress: Float = 0f, val error: String = "",
                          val separation: Boolean = false, val elapsed: Double = 0.0, val artist: String = "", val title: String = "",
                          val player: String = "", val playerSound: String = "", val tone3000: List<String> = emptyList(),
                          val played: Boolean = true, val parts: List<TmPart> = emptyList(), val part: Int = 0, val tried: String = "",
                          val tuneGain: String = "", val tuneEcho: String = "", val amount: Int = 100, val tuned: Boolean = false,
                          /** The last recording is still there: it can build again without listening (a capture was added). */
                          val again: Boolean = false,
                          /** The guitar whose built tone is playing without being saved (Try it), or null. */
                          val trying: Int? = null, val history: List<TmListen> = emptyList(),
                          /** The listen on show (its id): what Use this remembers per guitar. */
                          val listen: String = "") {
    val busy get() = state in listOf("listening", "separating", "building", "tuning")
    companion object {
        fun from(o: JSONObject): ToneMatchState {
            val r = o.optJSONObject("result")
            val tr = r?.optJSONObject("track")
            val rig = r?.optJSONObject("rig")
            val parts = r?.optJSONArray("parts")
            val tune = o.optJSONObject("tune")
            return ToneMatchState(o.optString("state", "idle"), o.optString("step"), o.optDouble("progress", 0.0).toFloat(), o.optString("error"),
                o.optBoolean("separation"), o.optDouble("elapsed", 0.0), tr?.optString("artist") ?: "", tr?.optString("title") ?: "",
                rig?.optString("name") ?: "", rig?.optString("gain") ?: "",
                rig?.optJSONArray("tone3000")?.let { a -> (0 until a.length()).map { a.optString(it) } } ?: emptyList(),
                r?.optBoolean("played", true) ?: true,
                (0 until (parts?.length() ?: 0)).map { i ->
                    val p = parts!!.getJSONObject(i)
                    val b = p.optJSONObject("built")
                    val ps = p.optJSONArray("presets")
                    TmPart(p.optString("name"), p.optString("where"), p.optString("sounds"), p.optDouble("share", 0.0).toFloat(),
                        b?.let { TmBuilt(it.optString("sounds"), it.optInt("match"), it.optDouble("distance", 0.0)) },
                        (0 until (ps?.length() ?: 0)).map { k -> val q = ps!!.getJSONObject(k); TmPreset(q.optString("name"), q.optInt("match"), q.optString("sounds")) })
                },
                o.optInt("part"), o.optString("tried"), tune?.optString("gain") ?: "", tune?.optString("echo") ?: "",
                tune?.optInt("amount", 100) ?: 100, tune != null, o.optBoolean("again"),
                if (o.isNull("trying") || !o.has("trying")) null else o.optInt("trying"),
                o.optJSONArray("history")?.let { a -> (0 until a.length()).map { i -> val h = a.getJSONObject(i)
                    TmListen(h.optString("id"), h.optLong("at"), h.optString("artist"), h.optString("title"), h.optInt("guitars"), h.optBoolean("current")) } }
                    ?: emptyList(), o.optString("listen"))
        }
    }
}
