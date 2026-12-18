package com.koubry.pistomporange

import org.json.JSONArray
import org.json.JSONObject

/**
 * A pretend pedal that answers the same API as the real agent, so every screen works
 * without hardware: demo mode, screenshots, and trying the app before flashing.
 */
class DemoPedal {
    private data class P(val sym: String, val name: String, val min: Double, val max: Double, val def: Double,
                         var value: Double, val unit: String = "", val toggle: Boolean = false, val integer: Boolean = false,
                         val options: List<Pair<String, Double>> = emptyList(), val log: Boolean = false)

    private data class B(val id: String, val uri: String, var name: String, val plugin: String, val brand: String,
                         val category: String, var bypassed: Boolean, val params: List<P>, val file: Pair<String, String>? = null)

    private val presets = listOf("Friedman Crunch", "Clean Machine", "Plexi Lead", "Ambient Swells", "Modern Metal",
        "Blues Breaker", "Funk Comp", "Shoegaze Wall", "Acoustic Sim", "Edge Delay", "Djent Tight", "Jazz Box")
    private var current = 0
    private val scenes = mutableListOf("Rhythm", "Crunch", "Lead", "Ambient")
    private var scene = "Crunch"
    private var version = 1
    private var edited = false
    private var bpm = 120.0
    private var bt = JSONObject().put("enabled", true).put("mode", "balanced").put("volume", 72).put("pan", 0)
        .put("device", "Galaxy Tab S6 Lite").put("codec", "SBC-XQ").put("pairing", false)

    private val chain = mutableListOf(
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

    private fun status() = JSONObject().put("name", "piStomp-4F2A").put("version", "v0.2.demo").put("variant", "rt")
        .put("kernel", "6.18.68-current-sunxi64").put("wifi", "hotspot").put("ssid", "piStomp-4F2A").put("ip", "10.42.0.1")
        .put("period", 128).put("nperiods", 2).put("latency_ms", 10.5).put("auto", true).put("pending", JSONObject.NULL)
        .put("pending_latency_ms", JSONObject.NULL).put("xruns", 0).put("xruns_15m", 0).put("cpu", 41.0).put("dsp", 38.0)
        .put("temp", 54.0).put("board", presets[current]).put("presets", presets.size).put("interface", "Scarlett Solo 4th Gen")
        .put("interface_ok", true).put("ble", true)

    fun get(path: String): String {
        val p = path.substringBefore('?')
        val q = query(path)
        return when (p) {
            "/api/status" -> status().toString()
            "/api/presets" -> JSONObject().put("current", "/demo/$current").put("presets", JSONArray().apply {
                presets.forEachIndexed { i, t -> put(JSONObject().put("i", i).put("title", t).put("bundle", "/demo/$i")) }
            }).toString()
            "/api/scenes" -> JSONObject().put("current", scene).put("scenes", JSONArray().apply {
                scenes.forEachIndexed { i, s -> put(JSONObject().put("i", i).put("name", s)) }
            }).toString()
            "/api/board" -> JSONObject().put("version", version).put("loading", false).put("connected", true)
                .put("title", presets[current]).put("edited", edited).put("bpm", bpm).put("blocks", JSONArray().apply {
                    chain.forEachIndexed { i, b ->
                        put(JSONObject().put("id", b.id).put("uri", b.uri).put("name", b.name).put("plugin", b.plugin)
                            .put("brand", b.brand).put("category", b.category).put("bypassed", b.bypassed)
                            .put("col", i).put("row", 0).put("detached", false))
                    }
                }).toString()
            "/api/block" -> block(q["id"] ?: "").toString()
            "/api/plugins" -> JSONArray().apply {
                listOf(
                    Triple("Neural Amp Modeler", "NAM", "nam"), Triple("Cabinet IR Loader", "MOD", "cab"),
                    Triple("TS-9 Screamer", "Guitarix", "drive"), Triple("Big Muff", "Guitarix", "drive"),
                    Triple("Compressor", "Calf", "dynamics"), Triple("Noise Gate", "x42", "dynamics"),
                    Triple("Parametric EQ", "Calf", "eq"), Triple("Auto Wah", "Guitarix", "eq"),
                    Triple("Chorus", "Calf", "modulation"), Triple("Phaser", "MDA", "modulation"),
                    Triple("Tape Delay", "TAP", "delay"), Triple("Ping Pong Delay", "Calf", "delay"),
                    Triple("Dragonfly Hall", "Dragonfly", "reverb"), Triple("Plate Reverb", "MOD", "reverb"),
                    Triple("Octaver", "Guitarix", "pitch"), Triple("Gain", "MOD", "utility"),
                ).forEach { (n, b, c) -> put(JSONObject().put("uri", "demo:" + n).put("name", n).put("brand", b).put("category", c)) }
            }.toString()
            "/api/files" -> JSONObject().put("ok", true).put("files", JSONArray().apply {
                listOf("Tone3000/Friedman DSM EL84 MV10.nam", "Tone3000/Mesa Mark IIC+ Lead.nam", "Tone3000/Plexi 1959 Jumped.nam",
                    "free/Fender Twin Clean feather.nam", "free/JCM800 Crunch lite.nam").forEach { f ->
                    put(JSONObject().put("fullname", "/home/pistomp/data/user-files/NAM Models/$f")
                        .put("basename", f.substringAfter('/')).put("dirname", f.substringBefore('/')))
                }
            }).toString()
            "/api/config" -> JSONObject().put("PSO_WIFI_MODE", "auto").put("PSO_AP_SSID", "").put("PSO_AP_PSK", "pistompwifi")
                .put("PSO_AP_BAND", "bg").put("PSO_AP_CHANNEL", "6").put("PSO_CLIENT_SSID", "").put("PSO_CLIENT_PSK", "")
                .put("PSO_BUFFER", "auto").put("PSO_AUDIO_DEVICE", "auto").toString()
            "/api/btaudio" -> bt.toString()
            "/api/tuner" -> {
                val t = System.currentTimeMillis() / 1000.0
                val cents = 8.0 * kotlin.math.sin(t * 0.9)
                JSONObject().put("active", true).put("hz", 110.0 * Math.pow(2.0, cents / 1200)).put("note", "A").put("octave", 2)
                    .put("cents", Math.round(cents * 10) / 10.0).put("db", -18.0).toString()
            }
            else -> "{}"
        }
    }

    fun post(path: String, body: String): JSONObject {
        val p = path.substringBefore('?')
        val q = query(path)
        val o = runCatching { JSONObject(body) }.getOrDefault(JSONObject())
        fun arg(k: String) = if (o.has(k)) o.get(k).toString() else q[k]
        when (p) {
            "/api/command" -> {
                val cmd = if (body.isNotBlank() && !body.startsWith("{")) body else q["cmd"] ?: ""
                when {
                    cmd.startsWith("load:") || cmd == "next" || cmd == "prev" -> edited = false
                }
                when {
                    cmd.startsWith("load:") -> current = cmd.substring(5).toIntOrNull()?.coerceIn(0, presets.size - 1) ?: current
                    cmd == "next" -> current = (current + 1) % presets.size
                    cmd == "prev" -> current = (current - 1 + presets.size) % presets.size
                }
                version++
            }
            "/api/board/tempo" -> bpm = arg("bpm")?.toDoubleOrNull() ?: bpm
            "/api/preset/save" -> edited = false
            "/api/board/param" -> chain.firstOrNull { it.id == arg("id") }?.params?.firstOrNull { it.sym == arg("symbol") }
                ?.let { it.value = arg("value")?.toDoubleOrNull() ?: it.value; edited = true }
            "/api/board/bypass" -> chain.firstOrNull { it.id == arg("id") }?.let { it.bypassed = arg("on") in listOf("1", "true"); version++ }
            "/api/board/remove" -> { chain.removeAll { it.id == arg("id") }; version++ }
            "/api/board/move" -> {
                val i = chain.indexOfFirst { it.id == arg("id") }
                val j = i + (arg("dir")?.toIntOrNull() ?: 1)
                if (i >= 0 && j in chain.indices) { val t = chain[i]; chain[i] = chain[j]; chain[j] = t; version++ }
            }
            "/api/board/add" -> {
                val uri = arg("uri") ?: "demo:Gain"
                val name = uri.removePrefix("demo:")
                val id = "/graph/" + name.lowercase().replace(Regex("[^a-z0-9]"), "_") + "_" + version
                val after = chain.indexOfFirst { it.id == arg("after") }
                chain.add(after + 1, B(id, uri, name, name, "Demo", "utility", false,
                    listOf(P("level", "Level", -24.0, 12.0, 0.0, 0.0, "dB"))))
                version++
                return JSONObject().put("ok", true).put("id", id)
            }
            "/api/board/file" -> Unit
            "/api/scene/load" -> scenes.getOrNull(arg("i")?.toIntOrNull() ?: -1)?.let { scene = it }
            "/api/scene/saveas" -> { scenes.add(arg("title") ?: "Scene"); scene = scenes.last() }
            "/api/btaudio" -> { listOf("enabled", "mode", "volume", "pan").forEach { k -> if (o.has(k)) bt.put(k, o.get(k)) } ; return bt }
            "/api/btaudio/pair" -> bt.put("pairing", true)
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
    }

    private fun query(path: String): Map<String, String> = path.substringAfter('?', "").split('&').filter { '=' in it }
        .associate { it.substringBefore('=') to java.net.URLDecoder.decode(it.substringAfter('='), "UTF-8") }
}
