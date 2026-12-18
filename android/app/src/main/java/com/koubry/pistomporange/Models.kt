package com.koubry.pistomporange

import org.json.JSONObject

data class Block(
    val id: String, val uri: String, val name: String, val plugin: String, val brand: String,
    val category: String, val bypassed: Boolean, val col: Int, val row: Int, val detached: Boolean,
) {
    companion object {
        fun from(o: JSONObject) = Block(
            o.optString("id"), o.optString("uri"), o.optString("name"), o.optString("plugin"), o.optString("brand"),
            o.optString("category", "utility"), o.optBoolean("bypassed"), o.optInt("col"), o.optInt("row"), o.optBoolean("detached"),
        )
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
        val num = when {
            integer -> "%d".format(Math.round(v))
            kotlin.math.abs(v) >= 1000 -> "%.0f".format(v)
            kotlin.math.abs(v) >= 100 -> "%.0f".format(v)
            kotlin.math.abs(v) >= 10 -> "%.1f".format(v)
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
) {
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
            )
        }
    }
}

data class PluginEntry(val uri: String, val name: String, val brand: String, val category: String) {
    companion object {
        fun from(o: JSONObject) = PluginEntry(o.optString("uri"), o.optString("name"), o.optString("brand"), o.optString("category", "utility"))
    }
}

data class Scene(val i: Int, val name: String)
data class UserFile(val path: String, val name: String, val folder: String)

data class BtAudio(val enabled: Boolean, val mode: String, val volume: Int, val pan: Int, val device: String, val codec: String, val pairing: Boolean) {
    companion object {
        fun from(o: JSONObject) = BtAudio(o.optBoolean("enabled", true), o.optString("mode", "balanced"), o.optInt("volume", 70),
            o.optInt("pan"), o.optString("device"), o.optString("codec"), o.optBoolean("pairing"))
    }
}

data class TunerReading(val active: Boolean = false, val hz: Double = 0.0, val note: String = "", val octave: Int = 0,
                        val cents: Double = 0.0, val db: Double = -120.0) {
    companion object {
        fun from(o: JSONObject) = TunerReading(o.optBoolean("active"), o.optDouble("hz", 0.0), o.optString("note"),
            o.optInt("octave"), o.optDouble("cents", 0.0), o.optDouble("db", -120.0))
    }
}
