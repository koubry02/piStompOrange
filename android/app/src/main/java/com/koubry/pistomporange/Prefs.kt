package com.koubry.pistomporange

import android.content.Context

/** Small settings store. TONE3000 tokens live here too (app-private storage). */
class Prefs(context: Context) {
    private val sp = context.getSharedPreferences("pso", Context.MODE_PRIVATE)

    /** Hide the status bar for a bigger board. */
    var fullScreen: Boolean
        get() = sp.getBoolean("full_screen", false)
        set(v) = sp.edit().putBoolean("full_screen", v).apply()

    /** Keep the screen from locking while connected to a pedal (on by default: it's a stage tool). */
    var keepScreenOn: Boolean
        get() = sp.getBoolean("keep_screen_on", true)
        set(v) = sp.edit().putBoolean("keep_screen_on", v).apply()

    /** The tab the app opens on: the one used last (Board, Gig or Play). */
    private var lastTabNow: String? = null
    var lastTab: String
        get() = lastTabNow ?: (sp.getString("last_tab", "Board") ?: "Board")
        set(v) { lastTabNow = v; sp.edit().let { it.putString("last_tab", v); it.apply() } }

    /** Saved settings of single blocks, by plugin: {uri: [{name, values: {symbol: value}}]} as JSON. */
    private var blockSettingsNow: String? = null
    var blockSettings: String
        get() = blockSettingsNow ?: (sp.getString("block_settings", "{}") ?: "{}")
        set(v) { blockSettingsNow = v; sp.edit().let { it.putString("block_settings", v); it.apply() } }

    private var strobeNow: Boolean? = null
    var tunerStrobe: Boolean
        get() = strobeNow ?: sp.getBoolean("tuner_strobe", false)
        set(v) { strobeNow = v; sp.edit().let { it.putBoolean("tuner_strobe", v); it.apply() } }

    /** Silent while tuning, as hardware tuners are; on unless the player turns it off. */
    var tunerMute: Boolean
        get() = sp.getBoolean("tuner_mute", true)
        set(v) = sp.edit().let { it.putBoolean("tuner_mute", v); it.apply() }

    /** How much of the Board the block panel takes: height in portrait, width in landscape (0..1). */
    var panelTall: Float
        get() = sp.getFloat("panel_tall", 0.5f)
        set(v) = sp.edit().putFloat("panel_tall", v).apply()
    var panelWide: Float
        get() = sp.getFloat("panel_wide", 0.5f)
        set(v) = sp.edit().putFloat("panel_wide", v).apply()

    /** The pedal's SSH host key the terminal trusted the first time (fingerprint). */
    var sshHostKey: String
        get() = sp.getString("ssh_host_key", "") ?: ""
        set(v) = sp.edit().putString("ssh_host_key", v).apply()

    /** Each pedal's API key (by pedal name), needed to reach it on networks other than its own hotspot. */
    fun pedalKey(name: String): String =
        runCatching { org.json.JSONObject(sp.getString("pedal_keys", "{}") ?: "{}").optString(name) }.getOrDefault("")

    fun setPedalKey(name: String, key: String) {
        if (name.isBlank() || key.isBlank()) return
        val o = runCatching { org.json.JSONObject(sp.getString("pedal_keys", "{}") ?: "{}") }.getOrDefault(org.json.JSONObject())
        sp.edit().putString("pedal_keys", o.put(name, key).toString()).apply()
    }

    /** The newest app and pedal builds already pointed out (so "ready to install" shows once per build). */
    var updateSeen: String
        get() = sp.getString("update_seen", "") ?: ""
        set(v) = sp.edit().putString("update_seen", v).apply()

    /** The quick tour was shown (once, after the first pedal connects over Wi-Fi). */
    var toured: Boolean
        get() = sp.getBoolean("toured", false)
        set(v) = sp.edit().putBoolean("toured", v).apply()

    /** Starter amps got in the demo, kept on this phone until a pedal connects. */
    var starterHeld: Boolean
        get() = sp.getBoolean("starter_held", false)
        set(v) = sp.edit().putBoolean("starter_held", v).apply()

    /** The pedal got its Starter amps (popular A2 amp captures from TONE3000) from this phone. */
    var starterAmps: Boolean
        get() = sp.getBoolean("starter_amps", false)
        set(v) = sp.edit().putBoolean("starter_amps", v).apply()

    var hotspotPassword: String
        get() = sp.getString("hotspot_psk", DEFAULT_PSK) ?: DEFAULT_PSK
        set(v) = sp.edit().putString("hotspot_psk", v).apply()

    /** Address of a pedal on the user's own network (home Wi-Fi / phone hotspot / Ethernet). */
    /** The phone's own Wi-Fi before it joined a pedal: offered as the pedal's home network. */
    var lastPhoneWifi: String
        get() = sp.getString("last_phone_wifi", "") ?: ""
        set(v) = sp.edit().putString("last_phone_wifi", v).apply()

    /** The last home network handed to a pedal. */
    var homeWifiSent: String
        get() = sp.getString("home_wifi_sent", "") ?: ""
        set(v) = sp.edit().putString("home_wifi_sent", v).apply()

    var manualAddress: String
        get() = sp.getString("manual_addr", "") ?: ""
        set(v) = sp.edit().putString("manual_addr", v.trim()).apply()

    var t3kEnabled: Boolean
        get() = sp.getBoolean("t3k_enabled", true)
        set(v) = sp.edit().putBoolean("t3k_enabled", v).apply()

    var t3kKey: String
        get() = (sp.getString("t3k_key", "") ?: "").ifBlank { T3K_COMMUNITY_KEY }
        set(v) = sp.edit().putString("t3k_key", v.trim()).apply()

    val t3kKeyIsCustom: Boolean get() = !(sp.getString("t3k_key", "") ?: "").isBlank()

    var t3kAccess: String
        get() = sp.getString("t3k_access", "") ?: ""
        set(v) = sp.edit().putString("t3k_access", v).apply()

    var t3kRefresh: String
        get() = sp.getString("t3k_refresh", "") ?: ""
        set(v) = sp.edit().putString("t3k_refresh", v).apply()

    var t3kExpiry: Long
        get() = sp.getLong("t3k_expiry", 0L)
        set(v) = sp.edit().putLong("t3k_expiry", v).apply()

    fun clearT3k() = sp.edit().remove("t3k_access").remove("t3k_refresh").remove("t3k_expiry").apply()

    companion object {
        const val DEFAULT_PSK = "pistompwifi"
        /** TONE3000's public community key (an OAuth client id, not a secret). */
        const val T3K_COMMUNITY_KEY = "t3k_pub_Ej7NYu-huVjA5TwLPTb_7xTblnD4ghQG"
    }
}
