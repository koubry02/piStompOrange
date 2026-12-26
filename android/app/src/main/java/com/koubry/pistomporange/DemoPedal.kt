package com.koubry.pistomporange

import org.json.JSONArray
import org.json.JSONObject

/**
 * A pretend pedal that answers the same API as the real agent, so every screen works
 * without hardware: demo mode, screenshots, and trying the app before flashing.
 */
/** [clock] drives the moving parts (the tuner); tests pass a fixed one so snapshots stay the same. */
class DemoPedal(private val clock: () -> Long = System::currentTimeMillis) {
    private data class P(val sym: String, val name: String, val min: Double, val max: Double, val def: Double,
                         var value: Double, val unit: String = "", val toggle: Boolean = false, val integer: Boolean = false,
                         val options: List<Pair<String, Double>> = emptyList(), val log: Boolean = false)

    private data class B(val id: String, val uri: String, var name: String, val plugin: String, val brand: String,
                         val category: String, var bypassed: Boolean, val params: List<P>, var file: Pair<String, String>? = null,
                         val role: String? = null)

    // the factory presets (scripts/presets/make_presets.py), as the pedal has them, then one of the player's own:
    // Gig Rig, the four-lane board the demo plays
    private val presets = mutableListOf("Clean Sparkle", "Edge of Breakup", "Orange Crunch", "Plexi Crunch", "Blues Lead",
        "Rock Rhythm", "Modern Metal", "Lead Delay", "Ambient Wet and Dry", "Funk Wah",
        "Country Slapback", "Jazz Warm", "Fuzz Rock", "Doom Fuzz", "Phaser Crunch", "Surf Tremolo",
        "Octave Lead", "NAM Amp and IR", "Two Amps Stereo", "Bass DI", "Gig Rig")
    private val tags = mutableMapOf(0 to listOf("Clean"), 1 to listOf("Crunch", "Clean"),
        2 to listOf("Crunch", "Rock"), 3 to listOf("Crunch", "Rock"), 4 to listOf("Lead", "Blues"),
        5 to listOf("Rock", "High gain"), 6 to listOf("High gain", "Metal"), 7 to listOf("Lead", "Rock"),
        8 to listOf("Ambient", "Lanes"), 9 to listOf("Clean", "Funk"), 10 to listOf("Clean", "Country"),
        11 to listOf("Clean", "Jazz"), 12 to listOf("Fuzz", "Rock"), 13 to listOf("Fuzz", "High gain"),
        14 to listOf("Modulation", "Crunch"), 15 to listOf("Clean", "Modulation"), 16 to listOf("Fuzz", "Lead"),
        17 to listOf("NAM", "Crunch"), 18 to listOf("Lanes", "Crunch"), 19 to listOf("Bass"), 20 to listOf("Live", "NAM"))
    // the looper: track states, lengths (s), when each loop began going round (clock ms), layers
    private class DemoTrack(var state: String = "empty", var length: Double = 0.0, var start: Long = 0L, var layers: Int = 0,
                            var redo: Int = 0, var reverse: Boolean = false, var half: Boolean = false, var level: Double = 1.0)
    private val loopTracks = listOf(DemoTrack("playing", 8.0, 0L, 3), DemoTrack("playing", 16.0, 0L, 1), DemoTrack())
    private val loopCfg = JSONObject().put("autorec", true).put("sync", true).put("set_tempo", true).put("decay", 1.0).put("threshold", -34.0)
    private val savedLoops = mutableListOf("Funk groove" to 3_100_000L)
    private fun looperJson(): JSONObject {
        val now = clock()
        val t = JSONArray()
        loopTracks.forEach { d ->
            val pos = if ((d.state == "playing" || d.state == "overdubbing") && d.length > 0) ((now - d.start) / 1000.0 * (if (d.half) 0.5 else 1.0)) % d.length
                else if (d.state == "recording") 0.0 else 0.0
            val len = if (d.state == "recording") (now - d.start) / 1000.0 else d.length
            t.put(JSONObject().put("state", d.state).put("length", len).put("position", pos).put("layers", d.layers)
                .put("undo", if (d.layers > 1) 1 else 0).put("redo", if (d.redo > 0) 1 else 0).put("reverse", if (d.reverse) 1 else 0)
                .put("half", if (d.half) 1 else 0).put("level", d.level))
        }
        val used = loopTracks.sumOf { it.length * it.layers } / 240.0
        return JSONObject(loopCfg.toString()).put("running", true).put("tracks", t).put("memory", used.coerceAtMost(1.0)).put("seconds", 240)
            .put("found_tempo", 0.0).put("dry_now", loopCfg.optBoolean("dry") && loopTracks.all { it.state == "empty" }).put("loops", JSONArray().apply { savedLoops.forEach { (n, sz) -> put(JSONObject().put("name", n).put("size", sz).put("mtime", 1_766_000_000L)) } })
    }
    // the band: a style, a state and when it began (clock ms); the demo plays G D Em C, four bars each chord round
    private val jamStyles = listOf("Rock" to 112, "Hard Rock" to 132, "Pop" to 104, "Funk" to 100, "Disco" to 120, "Hip Hop" to 90,
        "R&B" to 76, "Motown" to 116, "Blues Shuffle" to 96, "Texas Shuffle" to 124, "Slow Blues" to 60, "Country" to 118,
        "Reggae" to 76, "Punk" to 172, "Metal" to 140, "Grunge" to 104, "Indie" to 124, "Ballad" to 72, "Jazz Swing" to 140,
        "Bossa Nova" to 130, "Waltz" to 96, "80s Pop" to 118)
    private val jamKitOf = listOf(0, 0, 0, 0, 0, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 4, 0, 6)
    private val jamBassOf = listOf(0, 1, 0, 2, 1, 4, 4, 0, 0, 1, 0, 1, 0, 1, 1, 1, 1, 0, 3, 3, 0, 4)
    private val jamCfg = JSONObject().put("style", 3).put("kit", -1).put("bass", -1).put("drums", 0.65).put("bass_level", 0.6)
        .put("follow_tempo", true).put("follow_chords", true).put("follow_dynamics", true).put("stop_with_me", true).put("count_in", true).put("drummer", true).put("has_drummer", true).put("ending", 0)
    private var jamState = "playing"
    private var jamPart = "verse"
    private var jamSince = 0L
    private fun jamJson(): JSONObject {
        val st = jamCfg.optInt("style")
        val beats = if (jamStyles[st].first == "Waltz") 3 else 4
        val beat = ((clock() - jamSince) / 1000.0 * bpm / 60.0).toLong()
        val bar = beat / beats
        val playing = jamState == "playing"
        return JSONObject(jamCfg.toString()).put("running", true).put("available", true).put("state", jamState).put("part", jamPart)
            .put("bar", bar).put("beat", (beat % beats + 1).toInt()).put("bpm", bpm)
            .put("chord", if (playing) listOf("G", "D", "Em", "C")[(bar % 4).toInt()] else "").put("key", if (playing) "G major" else "")
            .put("intensity", 0.5).put("soloing", false).put("cycle", if (playing) 4 else 0).put("heard", playing)
            .put("playing_kit", jamCfg.optInt("kit").takeIf { it >= 0 } ?: jamKitOf[st]).put("playing_bass", jamCfg.optInt("bass").takeIf { it >= 0 } ?: jamBassOf[st])
            .put("styles", JSONArray().apply { jamStyles.forEachIndexed { i, (n, b) ->
                put(JSONObject().put("name", n).put("bpm", b).put("kit", jamKitOf[i]).put("bass", jamBassOf[i]).put("beats", if (n == "Waltz") 3 else 4)) } })
            .put("kits", JSONArray(listOf("Live Room", "Studio Rock", "Sixties Rock", "Sixties Basic", "Jazz", "808", "Drumulator")))
            .put("basses", JSONArray(listOf("Fingered", "Picked", "Slap", "Upright", "Synth")))
    }
    private fun jamDo(cmd: String) {
        val c = if (cmd == "startstop") (if (jamState == "stopped") (if (jamCfg.optBoolean("follow_tempo")) "arm" else "start") else "stop") else cmd
        when (c) {
            "start", "arm" -> { jamState = "playing"; jamPart = "verse"; jamSince = clock() }
            "stop", "stopnow" -> jamState = "stopped"
            "toggle" -> jamPart = if (jamPart == "chorus") "verse" else "chorus"
            "verse", "chorus" -> jamPart = c
            "half" -> if (jamState == "playing" && bpm / 2 >= 40) bpm /= 2
            "double" -> if (jamState == "playing" && bpm * 2 <= 240) bpm *= 2
        }
    }
    // tone match: a finished listen to a Pink Floyd song, two guitars found and built
    private var tmTried = ""
    private var tmTrying: Int? = null
    private var tmAmount = 100
    private var tmTuned = false
    private fun toneMatchJson(): JSONObject {
        fun part(name: String, where: String, sounds: String, share: Double, built: String, match: Int, presets: List<Pair<String, Int>>) =
            JSONObject().put("name", name).put("where", where).put("sounds", sounds).put("share", share)
                .put("built", JSONObject().put("sounds", built).put("match", match).put("distance", 3.1).put("level", -2.0).put("seconds", 24))
                .put("presets", JSONArray().apply { presets.forEach { (n, m) -> put(JSONObject().put("name", n).put("match", m).put("sounds", "")) } })
        val result = JSONObject().put("stem", true).put("played", true)
            .put("track", JSONObject().put("artist", "Pink Floyd").put("title", "Comfortably Numb"))
            .put("rig", JSONObject().put("name", "David Gilmour").put("gain", "clean amp, fuzz or Muff for leads")
                .put("tone3000", JSONArray(listOf("Hiwatt DR103", "Big Muff Ram's Head", "Fender Twin"))))
            .put("parts", JSONArray()
                .put(part("main: middle guitar", "middle", "fuzz or very high gain, echo about 450 ms, lots of room or sustain", 0.8,
                    "Open Big Muff, GxPlexi, 1960 4x12 SM57 cab, Bollie Delay, Dragonfly Plate Reverb", 91, listOf("Lead Delay" to 74, "Doom Fuzz" to 66)))
                .put(part("rhythm (both sides)", "both sides", "clean, bright", 0.6,
                    "GxSupersonic, piStompOrange 2x12 cab, GxChorus-Stereo, Dragonfly Room Reverb", 86, listOf("Clean Sparkle" to 81))))
        return JSONObject().put("state", "ready").put("step", "").put("progress", 1.0).put("error", "").put("separation", true).put("map", true)
            .put("elapsed", 0).put("result", result).put("part", 0).put("tried", tmTried).put("again", true).put("listen", "20261224-211500")
            .put("trying", tmTrying ?: JSONObject.NULL)
            .put("history", JSONArray().put(JSONObject().put("id", "20261224-211500").put("at", 1798146900).put("artist", "Pink Floyd")
                .put("title", "Comfortably Numb").put("guitars", 2).put("current", true))
                .put(JSONObject().put("id", "20261224-203000").put("at", 1798144200).put("artist", "Dire Straits")
                    .put("title", "Sultans of Swing").put("guitars", 1).put("current", false)))
            .apply { if (tmTuned) put("tune", JSONObject().put("gain", "more").put("echo", "same").put("amount", tmAmount)) }
    }

    private fun looperDo(cmd: String, k: Int) {
        val d = loopTracks[k.coerceIn(0, 2)]
        val now = clock()
        val master = loopTracks.firstOrNull { it !== d && it.length > 0 }?.length ?: 0.0
        when (cmd) {
            "button" -> when (d.state) {
                "empty" -> { d.state = if (loopCfg.optBoolean("autorec")) "armed" else "recording"; d.start = now }
                "armed" -> { d.state = "recording"; d.start = now }
                "recording" -> {
                    val n = (now - d.start) / 1000.0
                    d.length = if (master > 0) maxOf(1.0, Math.round(n / master).toDouble()) * master else n.coerceAtLeast(0.5)
                    d.state = "playing"; d.layers = 1; d.start = now
                }
                "playing" -> { d.state = "overdubbing"; d.layers++; d.redo = 0 }
                "overdubbing" -> d.state = "playing"
                "stopped" -> { d.state = "playing"; d.start = now }
            }
            "play" -> if (d.state == "stopped") { d.state = "playing"; d.start = now }
            "stop" -> if (d.state == "playing" || d.state == "overdubbing") d.state = "stopped"
            "fade" -> if (d.state == "playing") d.state = "stopped"
            "undo" -> if (d.state == "overdubbing") { d.layers--; d.state = "playing" } else if (d.layers > 1) { d.layers--; d.redo++ }
            "redo" -> if (d.redo > 0) { d.redo--; d.layers++ }
            "clear" -> { d.state = "empty"; d.length = 0.0; d.layers = 0; d.redo = 0; d.reverse = false; d.half = false }
            "multiply" -> if (d.length > 0) d.length *= 2
            "reverse" -> d.reverse = !d.reverse
            "half" -> d.half = !d.half
            "playall" -> loopTracks.forEach { if (it.length > 0) { it.state = "playing"; it.start = now } }
            "stopall" -> loopTracks.forEach { if (it.state == "playing" || it.state == "overdubbing") it.state = "stopped" }
            "clearall" -> loopTracks.forEach { it.state = "empty"; it.length = 0.0; it.layers = 0; it.redo = 0 }
        }
    }
    private val setlists = mutableListOf("Friday gig" to listOf("20", "1", "2", "7"))
    private var activeSetlist = ""
    private val plays = mutableMapOf(20 to 41, 2 to 27, 1 to 19, 7 to 12, 0 to 9, 9 to 4)
    private val order = mutableListOf<String>()
    private val homeNets = mutableListOf("Home", "Rehearsal room")
    // amp captures and cabinet files on the demo pedal: path, size in bytes, presets that use it
    private data class DemoFile(val path: String, val size: Long, val presets: List<String> = emptyList())
    private val files = mutableListOf(
        DemoFile("NAM Models/Tone3000/Plexi 1959 - Crunch.nam", 283_000, listOf("Plexi", "Rhythm", "Blues")),
        DemoFile("NAM Models/Tone3000/JCM800 - Lead.nam", 291_000, listOf("Lead")),
        DemoFile("NAM Models/Tone3000/Twin Reverb - Clean.nam", 279_000, listOf("Clean")),
        DemoFile("NAM Models/Tone3000/Rectifier - Modern.nam", 288_000),
        DemoFile("NAM Models/Old tries/AC30 - Top Boost.nam", 1_210_000),
        DemoFile("Speaker Cabinets IRs/Tone3000/V30 4x12 - SM57.wav", 96_000, listOf("Plexi", "Lead")),
        DemoFile("Speaker Cabinets IRs/Tone3000/Blue 2x12 - Ribbon.wav", 96_000),
    )
    private var defaultAmp = "NAM Models/Tone3000/Plexi 1959 - Crunch.nam"
    private fun userFiles(): JSONObject = JSONObject().put("files", JSONArray(files.map { f ->
        val top = if (f.path.startsWith("NAM")) "NAM Models" else "Speaker Cabinets IRs"
        val inTop = f.path.removePrefix("$top/")
        JSONObject().put("path", f.path).put("name", inTop.substringAfterLast('/').substringBeforeLast('.'))
            .put("kind", if (top == "NAM Models") "amp" else "cab").put("top", top).put("folder", inTop.substringBeforeLast('/', ""))
            .put("size", f.size).put("mtime", 1_766_000_000L).put("presets", JSONArray(f.presets)).put("current", f.path == defaultAmp)
    }))
    // foot controllers: an AIRSTEP Kat over Bluetooth that sends Katana messages
    private val midiMaps = mutableListOf(
        JSONObject().put("key", "roland:00000033:60000030").put("label", "Katana setting 60 00 00 30").put("action", "stomp").put("arg", "drive").put("name", "A"),
        JSONObject().put("key", "pc:0:1").put("label", "Program 1, channel 1").put("action", "next").put("name", "B"))
    private var midiKat = true
    private var midiLearnAt = 0L
    private var midiLearnN = 0
    private var midiFound = false
    private fun midiState(): JSONObject {
        val now = System.currentTimeMillis()
        val learning = midiLearnAt > 0 && now - midiLearnAt < 1500
        val learned = if (midiLearnAt > 0 && !learning) {
            val addr = listOf("60000030", "60000040", "60000050", "60000060", "60000070")[midiLearnN % 5]
            JSONObject().put("key", "roland:00000033:$addr").put("label", "Katana setting " + addr.chunked(2).joinToString(" "))
                .put("heard", "Katana setting " + addr.chunked(2).joinToString(" ") + " = 1").put("from", "AIRSTEP Kat").put("every", false)
        } else null
        return JSONObject()
            .put("inputs", JSONArray().apply { if (midiKat) put(JSONObject().put("name", "AIRSTEP Kat").put("kind", "bluetooth").put("port", "128:0")) })
            .put("bluetooth", JSONArray().put(JSONObject().put("address", "F4:12:FA:00:00:01").put("name", "AIRSTEP Kat").put("connected", midiKat)))
            .put("found", JSONArray().apply { if (midiFound) put(JSONObject().put("address", "F4:12:FA:00:00:02").put("name", "FS-1-WL").put("rssi", -58)) })
            .put("scanning", false).put("mappings", JSONArray(midiMaps))
            .put("last", JSONArray().put(JSONObject().put("label", "Katana setting 60 00 00 30 = 1").put("from", "AIRSTEP Kat").put("ago", 4.0))
                .put(JSONObject().put("label", "Program 1, channel 1").put("from", "AIRSTEP Kat").put("ago", 9.5)))
            .put("learning", learning).put("learned", learned ?: JSONObject.NULL)
    }
    private fun keyOf(bundle: String) = bundle.trimEnd('/').substringAfterLast('/')
    private var current = 20
    /** On the Empty preset (listed last, after [presets]): In 1 straight to Out 1 and 2, to build from scratch. */
    private var onEmpty = false
    private val title get() = if (onEmpty) "Empty" else presets[current]
    private val scenes = mutableListOf("Rhythm", "Crunch", "Lead", "Ambient")
    private var scene = "Crunch"
    private var version = 1
    private var edited = false
    private var devOn = false
    private var bpm = 120.0
    private var bt = JSONObject().put("enabled", true).put("mode", "balanced").put("volume", 72).put("pan", 0)
        .put("device", "Galaxy Tab S6 Lite").put("codec", "SBC-XQ").put("playing", true).put("pairing", false)
        .put("devices", JSONArray().put(JSONObject().put("address", "A4:30:7A:11:22:33").put("name", "Galaxy Tab S6 Lite").put("connected", true))
            .put(JSONObject().put("address", "F0:5C:77:44:55:66").put("name", "Galaxy S25 Ultra").put("connected", false)))

    private val initial = listOf(
        B("/graph/gate", "demo:gate", "Gate", "Noise Gate", "x42", "dynamics", false, listOf(
            P("thresh", "Threshold", -80.0, 0.0, -50.0, -58.0, "dB"), P("release", "Release", 1.0, 500.0, 80.0, 120.0, "ms", log = true))),
        B("/graph/drive", "demo:ts", "Tube Drive", "TS-9 Screamer", "Guitarix", "drive", false, listOf(
            P("drive", "Drive", 0.0, 10.0, 5.0, 3.5), P("tone", "Tone", 0.0, 10.0, 5.0, 6.2), P("level", "Level", 0.0, 10.0, 5.0, 7.0))),
        B("/graph/nam", "demo:nam", "Friedman DSM", "Neural Amp Modeler", "NAM", "nam", false, listOf(
            P("input_level", "Input", -20.0, 20.0, 0.0, 0.0, "dB"), P("output_level", "Output", -20.0, 20.0, 0.0, -3.0, "dB"),
            P("quality_scale", "Quality", 0.0, 1.0, 0.25, 0.25)),
            "Model" to "/home/pistomp/data/user-files/NAM Models/Tone3000/Friedman DSM EL84 MV10.nam"),
        B("/graph/cab", "demo:ir", "V30 4x12", "IR Loader", "MOD", "cab", false, listOf(
            P("gain", "Gain", -24.0, 12.0, 0.0, 0.0, "dB"), P("lowcut", "Low cut", 20.0, 400.0, 80.0, 90.0, "Hz", log = true),
            P("highcut", "High cut", 2000.0, 16000.0, 8000.0, 7200.0, "Hz", log = true)),
            "IR" to "/home/pistomp/data/user-files/Speaker Cabinets IRs/V30 4x12 SM57.wav"),
        B("/graph/eq", "demo:eq", "Para EQ", "Parametric EQ", "Calf", "eq", true, listOf(
            P("low", "Low", -12.0, 12.0, 0.0, 1.5, "dB"), P("mid", "Mid", -12.0, 12.0, 0.0, -2.0, "dB"),
            P("high", "High", -12.0, 12.0, 0.0, 1.0, "dB"), P("freq", "Mid freq", 200.0, 4000.0, 800.0, 650.0, "Hz", log = true))),
        B("/graph/delay", "demo:delay", "Tape Delay", "Tape Delay", "TAP", "delay", false, listOf(
            P("time", "Time", 20.0, 2000.0, 400.0, 375.0, "ms", log = true), P("fb", "Feedback", 0.0, 100.0, 30.0, 28.0, "%"),
            P("mix", "Mix", 0.0, 100.0, 25.0, 22.0, "%"), P("sync", "Tempo sync", 0.0, 1.0, 0.0, 1.0, toggle = true),
            P("div", "Division", 0.0, 3.0, 1.0, 2.0, integer = true, options = listOf("1/4" to 0.0, "1/8" to 1.0, "Dotted 1/8" to 2.0, "1/16" to 3.0)))),
        B("/graph/reverb", "demo:verb", "Hall", "Dragonfly Hall", "Dragonfly", "reverb", false, listOf(
            P("size", "Size", 10.0, 60.0, 30.0, 38.0, "m"), P("decay", "Decay", 0.1, 10.0, 2.0, 2.6, "s", log = true),
            P("predelay", "Pre-delay", 0.0, 100.0, 10.0, 14.0, "ms"), P("mix", "Mix", 0.0, 100.0, 20.0, 18.0, "%"))),
    )

    /** Every block by id (its controls), and the graph that wires them: In 1 → gate → drive → amp → cab → Split → delay on
     * lane A, reverb on lane B → Mixer → Out 1/2. In 2 is free for a second instrument. */
    private val blocks = LinkedHashMap<String, B>().apply { initial.forEach { put(it.id, it) } }
    private val chain get() = blocks.values.toList()
    private val g = DemoGraph().apply {
        val io = mapOf("/graph/gate" to (1 to 1), "/graph/drive" to (1 to 1), "/graph/nam" to (1 to 1), "/graph/cab" to (1 to 2),
            "/graph/eq" to (2 to 2), "/graph/delay" to (2 to 2), "/graph/reverb" to (2 to 2))
        io.forEach { (id, p) -> add(id, "block", p.first, p.second, if (id == "/graph/reverb") 200.0 else 0.0) }
        fun c(a: String, b: String) = connect(a, b)
        c("/graph/capture_1", "/graph/gate/in"); c("/graph/gate/out", "/graph/drive/in"); c("/graph/drive/out", "/graph/nam/in")
        c("/graph/nam/out", "/graph/cab/in"); c("/graph/cab/out_1", "/graph/eq/in_1"); c("/graph/cab/out_2", "/graph/eq/in_2")
        c("/graph/eq/out_1", "/graph/delay/in_1"); c("/graph/eq/out_2", "/graph/delay/in_2")
        c("/graph/delay/out_1", "/graph/playback_1"); c("/graph/delay/out_2", "/graph/playback_2")
    }
    private var metro = JSONObject().put("on", false).put("volume", 50).put("beats", 4).put("accent", true).put("sound", "click")

    init {
        // Delay and reverb on two lanes, mixed with the reverb a little lower and wider.
        newSplit("/graph/delay")
        g.toLane("/graph/reverb", "/graph/split", 1)
    }

    private fun loadEmpty() {
        onEmpty = true
        g.nodes.keys.toList().forEach { g.removeNode(it) }
        blocks.clear()
        g.emptyLane(listOf("/graph/capture_1"), listOf("/graph/playback_1", "/graph/playback_2"))
    }

    private fun newSplit(around: String): String {
        val n = generateSequence(1) { it + 1 }.first { "/graph/split${if (it == 1) "" else "_$it"}" !in blocks }
        val sp = "/graph/split${if (n == 1) "" else "_$n"}"; val mx = "/graph/mixer${if (n == 1) "" else "_$n"}"
        blocks[sp] = B(sp, "pso:split", "Split", "Split", "piStompOrange", "split", false, listOf(
            P("type", "Type", 0.0, 2.0, 0.0, 0.0, integer = true, options = listOf("Y (all lanes)" to 0.0, "A/B" to 1.0, "Crossover" to 2.0)),
            P("route", "Route A/B", -100.0, 100.0, 0.0, 0.0, "%"), P("freq", "Crossover", 80.0, 8000.0, 800.0, 800.0, "Hz", log = true)))
        blocks[mx] = B(mx, "pso:mixer", "Mixer", "Mixer", "piStompOrange", "mixer", false, "abcd".flatMap { l ->
            val L = l.uppercaseChar()
            listOf(P("${l}_level", "$L level", -60.0, 12.0, 0.0, if (l == 'b') -4.0 else 0.0, "dB"),
                P("${l}_pan", "$L pan", -100.0, 100.0, 0.0, 0.0, "%"), P("${l}_polarity", "$L polarity", 0.0, 1.0, 0.0, 0.0, toggle = true))
        } + P("level", "Output level", -60.0, 12.0, 0.0, 0.0, "dB"))
        g.split(around, sp, mx, 2)
        return sp
    }

    private fun status() = JSONObject().put("name", "piStomp-4F2A").put("version", "v0.2.demo").put("variant", "rt")
        .put("kernel", "6.18.68-current-sunxi64").put("wifi", "hotspot").put("ssid", "piStomp-4F2A").put("band", "5 GHz").put("ip", "10.42.0.1")
        .put("period", 128).put("nperiods", 2).put("latency_ms", 10.5).put("auto", true).put("pending", JSONObject.NULL)
        .put("pending_latency_ms", JSONObject.NULL).put("xruns", 0).put("xruns_15m", 0).put("cpu", 41.0).put("dsp", 38.0)
        .put("temp", 54.0).put("board", title).put("presets", presets.size).put("interface", "Scarlett Solo 4th Gen")
        .put("interface_ok", true).put("ble", true)

    // Levels: a guitar on In 1 that swells and fades, the processed sound on Out 1/2.
    private val hold = DoubleArray(4) { -90.0 }
    private fun levels(): JSONObject {
        val t = clock() / 1000.0
        val dbs = listOf(-15.0 + 5.0 * kotlin.math.sin(t * 2.1), -90.0, -11.0 + 4.0 * kotlin.math.sin(t * 2.1 + 0.4), -11.5 + 4.0 * kotlin.math.sin(t * 2.1 + 0.5))
        dbs.forEachIndexed { i, d -> hold[i] = maxOf(hold[i], d) }
        fun l(i: Int, name: String) = JSONObject().put("name", name).put("db", dbs[i]).put("hold", hold[i]).put("clip", hold[i] >= -0.1)
        return JSONObject().put("active", true).put("in", JSONArray().put(l(0, "In 1")).put(l(1, "In 2")))
            .put("out", JSONArray().put(l(2, "Out 1")).put(l(3, "Out 2")))
    }

    // A full system update as the pedal runs it: slot A, an older system in slot B; installing goes through
    // its phases on each read.
    var sysState = "idle"
    var sysStep = 0
    var sysNote = ""

    private fun systemJson(): JSONObject {
        if (sysState == "writing") {
            sysStep++
            if (sysStep > 6) { sysState = "ready"; sysNote = "Restart to finish" }
        }
        val pct = if (sysState == "writing") (sysStep * 15).coerceAtMost(95) else if (sysState == "ready") 100 else 0
        val prog = JSONObject().put("state", sysState).put("percent", pct).put("version", "v0.2.72")
            .put("note", when (sysState) { "writing" -> "Downloading and writing the new system"; else -> sysNote })
            .put("downloaded", 9_000_000L * sysStep).put("download_total", 61_000_000L)
        return JSONObject().put("ab", true).put("variant", "rt").put("version", "v0.2.demo").put("system", "v0.2.66").put("slot", "A")
            .put("other", JSONObject().put("version", "v0.2.60")).put("can_go_back", true)
            .put("running", sysState == "writing").put("progress", prog)
            .put("last", JSONObject().put("result", "kept").put("version", "v0.2.demo").put("previous", "v0.2.60").put("at", System.currentTimeMillis() / 1000))
    }

    private var mapGot = false

    fun get(path: String): String {
        val p = path.substringBefore('?')
        val q = query(path)
        return when (p) {
            "/api/system" -> systemJson().toString()
            "/api/tonemap" -> JSONObject().put("using", if (mapGot) "newer" else "built-in").put("points", if (mapGot) 23306 else 560)
                .put("newer", !mapGot).put("busy", false).put("note", if (mapGot) "Tone map updated, 23306 points" else "").toString()
            "/api/status" -> status().toString()
            "/api/levels" -> levels().toString()
            "/api/dev" -> JSONObject().put("on", devOn).put("ssh", true).toString()
            "/api/token" -> JSONObject().put("token", "demo").toString()
            "/api/boot" -> JSONObject()
                .put("steps", JSONArray(listOf("Linux started" to 3.4, "Audio engine" to 9.8, "Sound (preset playing)" to 21.6,
                    "Wi-Fi" to 17.2, "Bluetooth" to 24.9, "Editor started" to 12.1, "Everything started" to 31.5)
                    .map { (n, s) -> JSONObject().put("name", n).put("s", s) }))
                .put("slowest", JSONArray(listOf("mod-ui.service" to 8.4, "armbian-ramlog.service" to 3.9, "aw859a-wifi.service" to 3.1,
                    "NetworkManager.service" to 1.6, "jack.service" to 1.2).map { (n, s) -> JSONObject().put("name", n).put("s", s) }))
                .put("before_linux", "U-Boot, about 2 s, not measured")
                .put("history", JSONArray(listOf(1797800000L to 23.0, 1797900000L to 21.6).map { (at, s) ->
                    JSONObject().put("at", at).put("version", "v0.2.demo").put("sound", s).put("wifi", 17.0).put("bluetooth", 25.0).put("finished", 31.0) }))
                .toString()
            "/api/presets" -> JSONObject().put("current", if (onEmpty) "/demo/empty" else "/demo/$current").put("presets", JSONArray().apply {
                presets.forEachIndexed { i, t -> put(JSONObject().put("i", i).put("title", t).put("bundle", "/demo/$i")
                    .put("tags", JSONArray(tags[i] ?: emptyList<String>())).put("mtime", 1797800000L + 3600L * ((i * 7) % 12))
                    .put("plays", plays[i] ?: 0)) }
                put(JSONObject().put("i", presets.size).put("title", "Empty").put("bundle", "/demo/empty").put("empty", true))
            }).put("setlists", JSONArray().apply { setlists.forEach { (n, b) -> put(JSONObject().put("name", n).put("bundles", JSONArray(b))) } })
                .put("active", activeSetlist).put("order", JSONArray(order)).toString()
            "/api/scenes" -> JSONObject().put("current", scene).put("scenes", JSONArray().apply {
                scenes.forEachIndexed { i, s -> put(JSONObject().put("i", i).put("name", s)) }
            }).toString()
            "/api/board" -> {
                val (placed, lanes, rowOf) = g.layout()
                val succ = g.succ()
                val (ins, outs) = g.jacks(rowOf)
                JSONObject().put("version", version).put("loading", false).put("connected", true)
                    .put("title", title).put("edited", edited).put("bpm", bpm).put("ins", ins).put("outs", outs)
                    .put("master", JSONObject().put("in", g.masterIn).put("out", g.masterOut)).put("levels", true)
                    .put("blocks", JSONArray().apply {
                        g.nodes.keys.sortedWith(compareBy({ placed[it]!!.col }, { placed[it]!!.row })).forEach { id ->
                            val b = blocks[id] ?: return@forEach
                            val pl = placed[id]!!
                            put(JSONObject().put("id", b.id).put("uri", b.uri).put("name", b.name).put("plugin", b.plugin).apply { b.role?.let { put("role", it) } }
                                .apply { if (b.file != null) put("files", JSONArray(listOf(if (b.category == "nam") "nammodel" else "cabsim"))) }
                                .put("brand", b.brand).put("category", b.category).put("bypassed", b.bypassed)
                                .put("col", pl.col).put("row", pl.row).put("detached", pl.detached).put("next", JSONArray(succ[id] ?: emptyList<String>()))
                                .apply { if (b.category == "split") { put("lanes", JSONArray(lanes[id] ?: emptyList<JSONObject>())); put("mixer", g.mixerOf(id)) } })
                        }
                    }).toString()
            }
            "/api/metronome" -> JSONObject(metro.toString()).put("bpm", bpm).toString()
            "/api/looper" -> looperJson().toString()
            "/api/jam" -> jamJson().toString()
            "/api/tonematch" -> toneMatchJson().toString()
            "/api/block" -> block(q["id"] ?: "").toString()
            "/api/plugins" -> JSONArray().apply {
                PLUGINS.forEach { (n, b, c) -> put(JSONObject().put("uri", "demo:" + n).put("name", n).put("brand", b).put("category", c).put("best", true)) }
                MORE.forEach { (n, b, c) -> put(JSONObject().put("uri", "demo:" + n).put("name", n).put("brand", b).put("category", c).put("best", false)) }
            }.toString()
            "/api/files" -> JSONObject().put("ok", true).put("files", JSONArray().apply {
                listOf("Tone3000/Friedman DSM EL84 MV10.nam", "Tone3000/Mesa Mark IIC+ Lead.nam", "Tone3000/Plexi 1959 Jumped.nam",
                    "free/Fender Twin Clean feather.nam", "free/JCM800 Crunch lite.nam").forEach { f ->
                    put(JSONObject().put("fullname", "/home/pistomp/data/user-files/NAM Models/$f")
                        .put("basename", f.substringAfter('/')).put("dirname", f.substringBefore('/')))
                }
            }).toString()
            "/api/config" -> JSONObject().put("PSO_WIFI_MODE", "auto").put("PSO_AP_SSID", "").put("PSO_AP_PSK", "").put("PSO_AP_PSK_DEFAULT", "")
                .put("PSO_AP_BAND", "a").put("PSO_AP_CHANNEL", "36").put("PSO_COUNTRY", "NL").put("PSO_CLIENT_SSID", "").put("PSO_CLIENT_PSK", "")
                .put("PSO_BUFFER", "auto").put("PSO_AUDIO_DEVICE", "auto").toString()
            "/api/btaudio" -> bt.toString()
            "/api/userfiles" -> userFiles().toString()
            "/api/midi" -> midiState().toString()
            "/api/wifi/home" -> JSONObject().put("networks", JSONArray(homeNets)).put("join", if (homeNets.isEmpty()) "" else "Joined ${homeNets[0]}").toString()
            "/api/wifi/scan" -> JSONObject().put("networks", JSONArray().apply {
                listOf(Triple("Home", 82, "5 GHz"), Triple("Home 2.4", 74, "2.4 GHz"), Triple("Galaxy S25 Ultra", 61, "5 GHz"), Triple("Neighbours", 30, "2.4 GHz"))
                    .forEach { (n, s, b) -> put(JSONObject().put("ssid", n).put("signal", s).put("secure", true).put("band", b)) }
            }).toString()
            "/api/tuner" -> {
                val t = clock() / 1000.0
                val cents = 8.0 * kotlin.math.sin(t * 0.9)
                JSONObject().put("active", true).put("hz", 110.0 * Math.pow(2.0, cents / 1200)).put("note", "A").put("octave", 2)
                    .put("cents", Math.round(cents * 10) / 10.0).put("db", -18.0).toString()
            }
            else -> "{}"
        }
    }

    /** A small zip, so Export goes all the way to the share sheet in demo mode. */
    fun bytes(path: String): ByteArray {
        if (path.startsWith("/api/logs")) return "piStompOrange log report\nversion demo\n\n==== health\ndropouts this boot 0\n".toByteArray()
        val out = java.io.ByteArrayOutputStream()
        java.util.zip.ZipOutputStream(out).use { z ->
            z.putNextEntry(java.util.zip.ZipEntry("Demo.pedalboard/manifest.ttl")); z.write("# demo preset\n".toByteArray()); z.closeEntry()
        }
        return out.toByteArray()
    }

    fun post(path: String, body: String): JSONObject {
        val p = path.substringBefore('?')
        val q = query(path)
        val o = runCatching { JSONObject(body) }.getOrDefault(JSONObject())
        fun arg(k: String) = if (o.has(k)) o.get(k).toString() else q[k]
        when (p) {
            "/api/system/check" -> return JSONObject().put("version", "v0.2.72").put("newer", true).put("size", 412_000_000L)
            "/api/system/install" -> { sysStep = 1; sysState = "writing" }
            "/api/system/cancel" -> { sysState = "stopped"; sysStep = 0 }
            "/api/tonemap/get" -> { mapGot = true; return JSONObject().put("ok", true).put("busy", false) }
            "/api/system/go-back" -> { sysState = "ready"; sysNote = "Restart to go back" }
            "/api/system/restart" -> { sysState = "idle"; sysStep = 0 }
            "/api/command" -> {
                val cmd = if (body.isNotBlank() && !body.startsWith("{")) body else q["cmd"] ?: ""
                when {
                    cmd.startsWith("load:") || cmd == "next" || cmd == "prev" -> edited = false
                }
                when {
                    cmd.startsWith("load:") && cmd.substring(5).toIntOrNull() == presets.size -> loadEmpty()
                    cmd.startsWith("load:") -> { onEmpty = false; current = cmd.substring(5).toIntOrNull()?.coerceIn(0, presets.size - 1) ?: current }
                    cmd == "next" || cmd == "prev" -> {
                        onEmpty = false
                        val d = if (cmd == "next") 1 else -1
                        val order = setlists.firstOrNull { it.first == activeSetlist }?.second?.mapNotNull { it.toIntOrNull() }
                            ?.filter { it in presets.indices }?.ifEmpty { null } ?: presets.indices.toList()
                        val pos = order.indexOf(current).let { if (it < 0) (if (d > 0) -1 else 0) else it }
                        current = order[((pos + d) % order.size + order.size) % order.size]
                    }
                }
                version++
            }
            "/api/board/tempo" -> bpm = arg("bpm")?.toDoubleOrNull() ?: bpm
            "/api/levels/reset" -> { hold.fill(-90.0); return levels() }
            "/api/preset/save" -> {
                edited = false
                // Like the pedal: Empty stays empty, what was built on it is a new preset.
                if (onEmpty || arg("asNew") in listOf("1", "true")) {
                    presets.add((arg("title") ?: "").ifBlank { "New preset" }.let { if (it.equals("Empty", true)) "New preset" else it })
                    current = presets.size - 1; onEmpty = false
                }
                version++
            }
            "/api/preset/volume" -> { edited = false; version++ }
            "/api/preset/delete" -> {
                val i = keyOf(arg("bundle") ?: "").toIntOrNull() ?: throw Exception("that preset isn't on the pedal any more")
                if (i == current) throw Exception("it's playing now: pick another preset first")
                // as the pedal does: the preset goes, and with it its tags; the ones after it move up
                presets.removeAt(i)
                val moved = tags.toMap(); tags.clear()
                moved.forEach { (k, v) -> if (k < i) tags[k] = v else if (k > i) tags[k - 1] = v }
                if (current > i) current--
                version++
            }
            "/api/preset/tags" -> keyOf(arg("bundle") ?: "").toIntOrNull()?.let { i ->
                val t = o.optJSONArray("tags"); tags[i] = (0 until (t?.length() ?: 0)).map { t!!.optString(it) }
            }
            "/api/setlist/save" -> {
                val name = arg("name") ?: "Setlist"
                val b = o.optJSONArray("bundles")
                val old = arg("old") ?: name
                setlists.removeAll { it.first == old || it.first == name }
                setlists.add(name to (0 until (b?.length() ?: 0)).map { keyOf(b!!.optString(it)) })
                if (activeSetlist == old) activeSetlist = name
            }
            "/api/setlist/remove" -> { setlists.removeAll { it.first == arg("name") }; if (activeSetlist == arg("name")) activeSetlist = "" }
            "/api/setlist/use" -> activeSetlist = arg("name")?.takeIf { n -> setlists.any { it.first == n } } ?: ""
            "/api/preset/import" -> {
                if (q["preview"] != null) return JSONObject()
                    .put("presets", JSONArray().put(JSONObject().put("name", "Lead Delay.pedalboard").put("title", "Lead Delay").put("clash", true))
                        .put(JSONObject().put("name", "Night Drive.pedalboard").put("title", "Night Drive").put("clash", false)))
                    .put("files", JSONArray().put(JSONObject().put("path", "NAM Models/Tone3000/Plexi 1959.nam").put("state", "different"))
                        .put(JSONObject().put("path", "NAM Models/Tone3000/Night Drive.nam").put("state", "new"))
                        .put(JSONObject().put("path", "Speaker Cabinets IRs/4x12 V30.wav").put("state", "same")))
                val mode = q["mode"] ?: "keep"
                presets.add("Night Drive")
                if (mode == "keep") presets.add("Lead Delay (2)")
                return JSONObject().put("ok", true).put("added", if (mode == "keep") 2 else 1)
                    .put("replaced", if (mode == "replace") 1 else 0).put("skipped", if (mode == "skip") 1 else 0)
            }
            "/api/midi/learn" -> { midiLearnN += if (midiLearnAt > 0) 1 else 0; midiLearnAt = System.currentTimeMillis(); return midiState() }
            "/api/midi/learn/stop" -> { midiLearnAt = 0; return midiState() }
            "/api/midi/scan" -> { midiFound = true; return midiState() }
            "/api/midi/connect" -> { midiKat = true; return midiState() }
            "/api/midi/forget" -> { midiKat = false; return midiState() }
            "/api/midi/mappings" -> {
                val a = o.optJSONArray("mappings") ?: JSONArray()
                val new = (0 until a.length()).map { a.getJSONObject(it) }
                if (o.optBoolean("merge")) midiMaps.removeAll { m -> new.any { it.optString("key") == m.optString("key") } } else midiMaps.clear()
                midiMaps.addAll(new.map { it.put("label", it.optString("label").ifBlank { it.optString("key") }) })
                return midiState()
            }
            "/api/wifi/home" -> {
                val ssid = arg("ssid") ?: ""
                homeNets.remove(ssid)
                if (arg("op") != "remove") homeNets.add(0, ssid)
                while (homeNets.size > 3) homeNets.removeAt(3)
                return JSONObject().put("ok", true).put("networks", JSONArray(homeNets))
            }
            "/api/preset/order" -> {
                val b = o.optJSONArray("bundles")
                order.clear(); order.addAll((0 until (b?.length() ?: 0)).map { keyOf(b!!.optString(it)) })
            }
            "/api/board/param" -> chain.firstOrNull { it.id == arg("id") }?.params?.firstOrNull { it.sym == arg("symbol") }
                ?.let { it.value = arg("value")?.toDoubleOrNull() ?: it.value; edited = true }
            "/api/board/bypass" -> chain.firstOrNull { it.id == arg("id") }?.let { it.bypassed = arg("on") in listOf("1", "true"); version++ }
            "/api/board/remove" -> {
                val id = arg("id") ?: ""
                val before = g.nodes.keys.toSet()
                g.remove(id)
                (before - g.nodes.keys).forEach { blocks.remove(it) }
                version++; edited = true
            }
            "/api/board/move" -> { if (!g.move(arg("id") ?: "", arg("dir")?.toIntOrNull() ?: 1)) throw RuntimeException("Nothing to move past there"); version++; edited = true }
            "/api/board/moveby" -> {
                val n = arg("steps")?.toIntOrNull() ?: 0
                var moved = 0
                repeat(kotlin.math.abs(n)) { if (g.move(arg("id") ?: "", if (n > 0) 1 else -1)) moved++ }
                version++; edited = true
                return JSONObject().put("ok", true).put("moved", moved)
            }
            "/api/board/add", "/api/board/newlane", "/api/board/replace" -> {
                val uri = arg("uri") ?: "demo:Gain"
                val name = uri.removePrefix("demo:")
                // Like the pedal: a block added for a TONE3000 capture is named for its role (NAM_amp_cab -> "NAM amp+cab").
                val role = arg("role")?.takeIf { it in ROLES }
                val id = if (role != null) "/graph/" + role + "_" + version else "/graph/" + name.lowercase().replace(Regex("[^a-z0-9]"), "_") + "_" + version
                val cat = (PLUGINS + MORE).firstOrNull { it.first == name }?.third ?: "utility"
                blocks[id] = if (name == "Pickup") B(id, uri, name, name, "piStompOrange", cat, false, PICKUP)
                else B(id, uri, ROLES[role]?.second ?: name, name, "Demo", cat, false, listOf(P("level", "Level", -24.0, 12.0, 0.0, 0.0, "dB")),
                    when (cat) { "nam" -> "Model" to ""; "cab" -> "IR" to ""; else -> null }, ROLES[role]?.first)
                val stereo = cat in setOf("delay", "reverb", "modulation")
                if (p == "/api/board/replace") { val old = arg("id") ?: ""; g.replace(old, id, if (stereo) 2 else 1, if (stereo) 2 else 1); blocks.remove(old) }
                else if (p == "/api/board/newlane") g.newLane(id, 1, if (stereo) 2 else 1, list(o, "inputs"), list(o, "outputs"))
                else if (!arg("before").isNullOrBlank()) g.addBefore(id, if (stereo) 2 else 1, if (stereo) 2 else 1, arg("before")!!)
                else g.addAfter(id, if (stereo) 2 else 1, if (stereo) 2 else 1, arg("after"), arg("lane")?.toIntOrNull())
                version++; edited = true
                return JSONObject().put("ok", true).put("id", id)
            }
            "/api/board/split" -> { val sp = newSplit(arg("id") ?: ""); version++; edited = true; return JSONObject().put("ok", true).put("id", sp) }
            "/api/board/addlane" -> { g.addLane(arg("id") ?: ""); version++; edited = true }
            "/api/board/removelane" -> {
                val before = g.nodes.keys.toSet(); g.removeLane(arg("id") ?: "", arg("lane")?.toIntOrNull() ?: 1)
                (before - g.nodes.keys).forEach { blocks.remove(it) }; version++; edited = true
            }
            "/api/board/tolane" -> { g.toLane(arg("id") ?: "", arg("split") ?: "", arg("lane")?.toIntOrNull() ?: 0); version++; edited = true }
            "/api/board/emptylane" -> { g.emptyLane(list(o, "inputs"), list(o, "outputs"), o.optBoolean("remove")); version++; edited = true }
            "/api/board/input" -> { g.setInput(arg("id") ?: "", list(o, "inputs")); version++; edited = true }
            "/api/board/output" -> { g.setOutput(arg("id") ?: "", list(o, "outputs")); version++; edited = true }
            "/api/dev/key" -> { devOn = true; return JSONObject().put("on", true).put("ssh", true) }
            "/api/dev/off" -> { devOn = false; return JSONObject().put("on", false).put("ssh", true) }
            "/api/web/allow" -> return JSONObject().put("ok", true)
            "/api/token/new" -> return JSONObject().put("token", "demo")
            "/api/master" -> {
                if (o.has("in")) g.masterIn = o.getDouble("in").coerceIn(-24.0, 24.0)
                if (o.has("out")) g.masterOut = o.getDouble("out").coerceIn(-60.0, 12.0)
                version++
                return JSONObject().put("ok", true).put("in", g.masterIn).put("out", g.masterOut)
            }
            "/api/board/io" -> { val v = g.setIo(arg("jack") ?: "", o); version++; edited = true; return v.put("ok", true) }
            "/api/metronome" -> {
                listOf("on", "volume", "beats", "accent", "sound").forEach { k -> if (o.has(k)) metro.put(k, o.get(k)) }
                return JSONObject(metro.toString()).put("bpm", bpm)
            }
            "/api/tonematch" -> {
                when (o.optString("action")) {
                    "try_built" -> { tmTrying = o.optInt("part"); tmTried = "Pink Floyd - Comfortably Numb (trying)" }
                    "use" -> { tmTrying = null; tmTried = if (o.optInt("part") == 0) "Pink Floyd - Comfortably Numb main" else "Pink Floyd - Comfortably Numb 2"
                        return toneMatchJson().put("saved", tmTried) }
                    "try" -> tmTried = o.optString("preset")
                    "tune" -> tmTuned = true
                    "amount" -> tmAmount = o.optInt("value", 100)
                    "remove_eq" -> tmTuned = false
                    "save" -> return toneMatchJson().put("saved", "$tmTried match")
                    "reset" -> { tmTried = ""; tmTuned = false }
                }
                return toneMatchJson()
            }
            "/api/jam" -> {
                if (o.has("action")) jamDo(o.getString("action"))
                listOf("kit", "bass", "drums", "bass_level", "follow_tempo", "follow_chords", "follow_dynamics", "stop_with_me", "count_in", "drummer", "ending")
                    .forEach { k -> if (o.has(k)) jamCfg.put(k, o.get(k)) }
                if (o.has("style")) {
                    val st = o.optInt("style").coerceIn(0, jamStyles.size - 1)
                    jamCfg.put("style", st)
                    if (!o.has("kit")) jamCfg.put("kit", -1)
                    if (!o.has("bass")) jamCfg.put("bass", -1)
                    if (!jamCfg.optBoolean("follow_tempo")) bpm = jamStyles[st].second.toDouble()
                }
                return jamJson()
            }
            "/api/looper" -> {
                if (o.has("action")) looperDo(o.getString("action"), o.optInt("track"))
                listOf("autorec", "sync", "set_tempo", "countin", "decay", "threshold", "dry").forEach { k -> if (o.has(k)) loopCfg.put(k, o.get(k)) }
                if (o.has("level")) loopTracks[o.optInt("track").coerceIn(0, 2)].level = o.getDouble("level")
                return looperJson()
            }
            "/api/looper/save" -> { savedLoops.add(0, (o.optString("name").ifBlank { "Loop" }) to 2_000_000L); return JSONObject().put("ok", true) }
            "/api/looper/delete" -> { savedLoops.removeAll { it.first == o.optString("name") }; return JSONObject().put("ok", true) }
            "/api/looper/load" -> {
                val k = o.optInt("track").coerceIn(0, 2)
                if (loopTracks[k].state != "empty") throw Exception("that track already has a loop, or the file can't be read")
                loopTracks[k].apply { state = "stopped"; length = 8.0; layers = 1 }
                return looperJson()
            }
            "/api/userfiles/remove" -> {
                val want = o.optJSONArray("paths")?.let { a -> (0 until a.length()).map { a.optString(it) } }.orEmpty()
                val kept = want.filter { it == defaultAmp }
                files.removeAll { it.path in want && it.path != defaultAmp }
                return userFiles().put("ok", true).put("removed", JSONArray(want - kept.toSet()))
                    .put("kept", JSONArray(kept.map { JSONObject().put("path", it).put("why", "it's the default amp; make another one the default first") }))
            }
            "/api/models/default" -> q["path"]?.let { defaultAmp = "NAM Models/$it" }
            "/api/userfiles/rename" -> {
                val f = files.firstOrNull { it.path == arg("path") } ?: throw Exception("not one of the pedal's amp or cabinet files")
                val ext = "." + f.path.substringAfterLast('.')
                val base = (arg("name") ?: "").trim().removeSuffix(ext).ifBlank { throw Exception("the new name is empty") }
                val np = f.path.substringBeforeLast('/') + "/" + base + ext
                if (files.any { it.path == np }) throw Exception("there's already a file called $base$ext there")
                files[files.indexOf(f)] = f.copy(path = np)
                if (defaultAmp == f.path) defaultAmp = np
                return userFiles().put("ok", true).put("path", np).put("presets", JSONArray(f.presets)).put("missed", JSONArray())
            }
            "/api/btaudio/forget" -> {
                val a = bt.optJSONArray("devices") ?: JSONArray()
                bt.put("devices", JSONArray((0 until a.length()).map { a.getJSONObject(it) }.filter { it.optString("address") != arg("address") }))
                if (bt.optJSONArray("devices")?.length() == 0) bt.put("device", "").put("codec", "")
                return bt
            }
            "/api/board/file" -> chain.firstOrNull { it.id == arg("id") }?.let { b -> b.file?.let { b.file = it.first to (arg("path") ?: it.second); version++; edited = true } }
            "/api/models" -> {
                val name = q["name"] ?: "model.nam"
                val folder = if (name.endsWith(".wav", true)) "Speaker Cabinets IRs" else "NAM Models"
                files.removeAll { it.path == "$folder/Tone3000/$name" }
                files.add(DemoFile("$folder/Tone3000/$name", body.length.toLong()))
                return JSONObject().put("ok", true).put("path", "/home/pistomp/data/user-files/$folder/Tone3000/$name")
            }
            "/api/scene/load" -> scenes.getOrNull(arg("i")?.toIntOrNull() ?: -1)?.let { scene = it }
            "/api/scene/saveas" -> { scenes.add(arg("title") ?: "Scene"); scene = scenes.last() }
            "/api/scene/rename" -> (arg("i")?.toIntOrNull())?.takeIf { it in scenes.indices }?.let { i ->
                if (scene == scenes[i]) scene = arg("title") ?: scene
                scenes[i] = arg("title") ?: scenes[i]
            }
            "/api/scene/remove" -> (arg("i")?.toIntOrNull())?.takeIf { it in scenes.indices }?.let { i ->
                if (scene == scenes[i]) scene = ""
                scenes.removeAt(i)
            }
            "/api/btaudio" -> { listOf("enabled", "mode", "volume", "pan").forEach { k -> if (o.has(k)) bt.put(k, o.get(k)) } ; return bt }
            "/api/btaudio/pair" -> bt.put("pairing", true)
            "/api/btaudio/restart" -> { bt.put("problem", ""); return bt }
        }
        return JSONObject().put("ok", true)
    }

    private fun block(id: String): JSONObject {
        val b = chain.firstOrNull { it.id == id } ?: chain.first()
        return JSONObject().put("id", b.id).put("uri", b.uri).put("name", b.name).put("plugin", b.plugin).put("brand", b.brand)
            .put("category", b.category).put("bypassed", b.bypassed)
            .put("controls", JSONArray().apply {
                b.params.forEach { p ->
                    put(JSONObject().put("symbol", p.sym).put("name", p.name).put("min", p.min).put("max", p.max)
                        .put("default", p.def).put("value", p.value).put("toggle", p.toggle).put("integer", p.integer)
                        .put("log", p.log).put("unit", p.unit).put("options", JSONArray().apply {
                            p.options.forEach { (l, v) -> put(JSONObject().put("label", l).put("value", v)) }
                        }))
                }
            })
            .put("files", JSONArray().apply {
                b.file?.let { (n, v) -> put(JSONObject().put("uri", "demo#file").put("name", n).put("types", JSONArray()).put("value", v)) }
            })
            .apply {
                // the Pickup block on Auto has heard a humbucker
                if (b.plugin == "Pickup") put("readings", JSONObject().put("found_hz", 2950.0).put("found_type", 4).put("sure", 0.8))
            }
    }

    private companion object {
        val ROLES = mapOf("NAM_amp" to ("amp" to "NAM amp"), "NAM_amp_cab" to ("amp-cab" to "NAM amp+cab"),
            "NAM_pedal" to ("pedal" to "NAM pedal"), "NAM_outboard" to ("outboard" to "NAM outboard"))
        val PLUGINS = listOf(
            Triple("Neural Amp Modeler", "NAM", "nam"), Triple("Cabinet IR Loader", "MOD", "cab"),
            Triple("Tube Amp", "Guitarix", "amp"),
            Triple("TS-9 Screamer", "Guitarix", "drive"), Triple("Big Muff", "Guitarix", "drive"),
            Triple("Compressor", "Calf", "dynamics"), Triple("Noise Gate", "x42", "dynamics"),
            Triple("Pickup", "piStompOrange", "eq"), Triple("Parametric EQ", "Calf", "eq"), Triple("Auto Wah", "Guitarix", "eq"),
            Triple("Chorus", "Calf", "modulation"), Triple("Phaser", "MDA", "modulation"),
            Triple("Tape Delay", "TAP", "delay"), Triple("Ping Pong Delay", "Calf", "delay"),
            Triple("Dragonfly Hall", "Dragonfly", "reverb"), Triple("Plate Reverb", "MOD", "reverb"),
            Triple("Octaver", "Guitarix", "pitch"), Triple("Gain", "MOD", "utility"),
        )
        /** The Pickup block's controls (pso-routing.ttl). */
        val PICKUP get() = listOf(
            P("source", "Your pickup", 0.0, 6.0, 0.0, 0.0, integer = true, options = listOf("Auto", "Single coil", "Hot single coil",
                "P90", "Humbucker", "Hot humbucker", "Active").mapIndexed { i, l -> l to i.toDouble() }),
            P("target", "Sounds like", 0.0, 19.0, 0.0, 0.0, integer = true, options = listOf("Single coil", "Hot single coil", "P90",
                "Humbucker", "Hot humbucker", "Active", "Acoustic", "50s single coil", "Tele bridge", "Tele neck", "Jazzmaster",
                "Noiseless single", "Mini humbucker", "PAF humbucker", "Firebird", "Gretsch style", "Vintage P90",
                "Acoustic, small body", "Acoustic, jumbo", "Piezo").mapIndexed { i, l -> l to i.toDouble() }),
            P("position", "Position", 0.0, 2.0, 0.0, 0.0, integer = true, options = listOf("As played" to 0.0, "Neck" to 1.0, "Bridge" to 2.0)),
            P("tone", "Tone", 0.0, 1.0, 1.0, 1.0), P("mix", "Mix", 0.0, 1.0, 1.0, 1.0), P("level", "Level", -12.0, 12.0, 0.0, 0.0, "dB"))
        /** Installed but not among the picks: listed with "Show all effects". */
        val MORE = listOf(
            Triple("Glame Bandpass Filter", "Steve Harris", "eq"), Triple("Comb Delay Line", "Steve Harris", "delay"),
            Triple("Decimator", "Steve Harris", "drive"), Triple("Ringmod with LFO", "Steve Harris", "modulation"),
        )
    }

    private fun list(o: JSONObject, k: String) = o.optJSONArray(k)?.let { a -> (0 until a.length()).map { a.optString(it) } } ?: emptyList()

    private fun query(path: String): Map<String, String> = path.substringAfter('?', "").split('&').filter { '=' in it }
        .associate { it.substringBefore('=') to java.net.URLDecoder.decode(it.substringAfter('='), "UTF-8") }
}
