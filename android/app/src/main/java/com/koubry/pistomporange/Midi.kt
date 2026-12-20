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
                .put("label", a.label))
            null -> {}
            else -> put("arg", a)
        }
    }
}

/** The knob an expression pedal moves. */
data class KnobTarget(val id: String, val symbol: String, val min: Float, val max: Float, val label: String = "")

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
                            a.optDouble("max", 1.0).toFloat(), a.optString("label"))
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

/** The AIRSTEP Kat's switches, in the order the quick setup asks for them, with what each does unless you pick otherwise. */
data class KatStep(val name: String, val long: Boolean, val action: String, val arg: Any? = null)

val KAT_STEPS = listOf(
    KatStep("A", false, "prev"), KatStep("B", false, "next"), KatStep("C", false, "scene_next"),
    KatStep("D", false, "tap"), KatStep("E", false, "stomp", "drive"),
    KatStep("A", true, "stomp", "modulation"), KatStep("B", true, "stomp", "delay"), KatStep("C", true, "stomp", "reverb"),
    KatStep("D", true, "stomp", "dynamics"), KatStep("E", true, "scene", 0),
)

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
    else -> m.action
}
