package com.koubry.pistomporange

import org.json.JSONArray
import org.json.JSONObject

/** A MIDI controller plugged into the pedal or connected to it: [kind] usb, bluetooth or other. */
data class MidiInput(val name: String, val kind: String)

/** A Bluetooth MIDI controller the pedal remembers, or found in a search. */
data class MidiBt(val address: String, val name: String, val connected: Boolean, val connecting: Boolean = false, val rssi: Int? = null)

/** What one message does. [key] is the pedal's name for the message (cc:0:64, roland:00000033:60000030...). */
data class MidiMap(
    val key: String, val label: String, val action: String, val arg: Any? = null, val every: Boolean = false, val name: String = "",
) {
    fun json(): JSONObject = JSONObject().put("key", key).put("label", label).put("action", action).put("every", every).put("name", name).apply {
        when (val a = arg) {
            is KnobTarget -> put("arg", JSONObject().put("id", a.id).put("symbol", a.symbol).put("min", a.min.toDouble()).put("max", a.max.toDouble())
                .put("label", a.label).put("curve", a.curve))
            null -> {}
            else -> put("arg", a)
        }
    }
}

/** The knob an expression pedal moves. */
data class KnobTarget(val id: String, val symbol: String, val min: Float, val max: Float, val label: String = "", val curve: String = "even")

data class MidiMessage(val label: String, val from: String, val ago: Double)

/** What learn heard: the message, and whether the switch sends one message per press ([every]). */
data class MidiLearned(val key: String, val label: String, val heard: String, val from: String, val every: Boolean)

data class MidiState(
    val inputs: List<MidiInput> = emptyList(), val bluetooth: List<MidiBt> = emptyList(), val found: List<MidiBt> = emptyList(),
    val scanning: Boolean = false, val mappings: List<MidiMap> = emptyList(), val last: List<MidiMessage> = emptyList(),
    val learning: Boolean = false, val learned: MidiLearned? = null,
) {
    companion object {
        private fun JSONArray?.objects() = (0 until (this?.length() ?: 0)).mapNotNull { this?.optJSONObject(it) }
        private fun bt(o: JSONObject) = MidiBt(o.optString("address"), o.optString("name"), o.optBoolean("connected"),
            o.optBoolean("connecting"), if (o.isNull("rssi") || !o.has("rssi")) null else o.optInt("rssi"))

        fun from(o: JSONObject) = MidiState(
            o.optJSONArray("inputs").objects().map { MidiInput(it.optString("name"), it.optString("kind")) },
            o.optJSONArray("bluetooth").objects().map { bt(it) },
            o.optJSONArray("found").objects().map { bt(it) },
            o.optBoolean("scanning"),
            o.optJSONArray("mappings").objects().map { m ->
                val a = m.opt("arg")
                MidiMap(m.optString("key"), m.optString("label"), m.optString("action"),
                    when (a) {
                        is JSONObject -> KnobTarget(a.optString("id"), a.optString("symbol"), a.optDouble("min", 0.0).toFloat(),
                            a.optDouble("max", 1.0).toFloat(), a.optString("label"), a.optString("curve", "even"))
                        JSONObject.NULL, null -> null
                        else -> a
                    }, m.optBoolean("every"), m.optString("name"))
            },
            o.optJSONArray("last").objects().map { MidiMessage(it.optString("label"), it.optString("from"), it.optDouble("ago")) },
            o.optBoolean("learning"),
            o.optJSONObject("learned")?.let {
                MidiLearned(it.optString("key"), it.optString("label"), it.optString("heard"), it.optString("from"), it.optBoolean("every"))
            },
        )
    }
}

/** The effect kinds a switch can turn on and off in whatever preset is playing (the pedal's block categories). */
val STOMP_KINDS = listOf("drive" to "Drive", "modulation" to "Modulation", "delay" to "Delay", "reverb" to "Reverb",
    "dynamics" to "Compressor or gate", "eq" to "EQ or filter", "pitch" to "Pitch", "nam" to "Amp (NAM)", "amp" to "Amp", "cab" to "Cabinet")

/** What the quick setup starts each switch on, in the order they are pressed; you can pick otherwise for each. */
val SETUP_DEFAULTS: List<Pair<String, Any?>> = listOf(
    "prev" to null, "next" to null, "scene_next" to null, "tap" to null, "stomp" to "drive",
    "stomp" to "modulation", "stomp" to "delay", "stomp" to "reverb", "stomp" to "dynamics", "scene" to 0,
)

/** What a looper switch can do, in loop pedal words. */
val LOOPER_CMDS = listOf("button" to "Record, play, overdub", "stop" to "Stop", "undo" to "Undo", "redo" to "Redo", "clear" to "Clear",
    "playall" to "Play all", "stopall" to "Stop all", "multiply" to "Double length", "reverse" to "Reverse", "half" to "Half speed", "fade" to "Fade out")

/** What a band switch can do. */
val JAM_CMDS = listOf("startstop" to "Start or stop", "fill" to "A fill", "toggle" to "Verse or chorus", "arm" to "Start when I play")

/** What a mapping does, in words. */
fun actionWords(m: MidiMap, presets: List<Preset>, scenes: List<Scene>): String = when (m.action) {
    "next" -> "Next preset"
    "prev" -> "Previous preset"
    "preset" -> (m.arg as? Number)?.toInt()?.let { i -> presets.firstOrNull { it.i == i }?.title?.let { "Preset $it" } ?: "Preset ${i + 1}" } ?: "A preset"
    "program" -> "The preset with that number"
    "scene" -> (m.arg as? Number)?.toInt()?.let { i -> scenes.firstOrNull { it.i == i }?.name?.let { "Scene $it" } ?: "Scene ${i + 1}" } ?: "A scene"
    "scene_next" -> "Next scene"
    "stomp" -> (m.arg as? String)?.let { a -> STOMP_KINDS.firstOrNull { it.first == a }?.second?.let { "$it on or off" } ?: "Effect on or off" } ?: "Effect on or off"
    "tap" -> "Tap tempo"
    "knob" -> (m.arg as? KnobTarget)?.label?.ifBlank { null }?.let { "Moves $it" } ?: "Moves a knob"
    "looper" -> (m.arg as? String)?.split(":")?.let { p ->
        val w = LOOPER_CMDS.firstOrNull { it.first == p[0] }?.second ?: "Looper"
        val t = p.getOrNull(1)?.toIntOrNull() ?: 0
        if (p[0] in listOf("playall", "stopall")) "Looper: $w" else "Looper track ${t + 1}: $w"
    } ?: "Looper"
    "jam" -> "Band: " + (JAM_CMDS.firstOrNull { it.first == m.arg }?.second?.lowercase() ?: "start or stop")
    else -> m.action
}
