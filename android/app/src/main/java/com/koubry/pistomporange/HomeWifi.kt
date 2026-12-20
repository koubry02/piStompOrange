package com.koubry.pistomporange

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.wifi.WifiInfo
import android.net.wifi.WifiManager
import android.os.Build

/** The Wi-Fi code routers and phones show ("WIFI:T:WPA;S:name;P:password;;"): name and password. */
object WifiCode {
    fun parse(text: String): Pair<String, String>? {
        if (!text.startsWith("WIFI:", ignoreCase = true)) return null
        val fields = mutableMapOf<String, String>()
        var key = StringBuilder()
        var value = StringBuilder()
        var inValue = false
        var i = 5
        while (i < text.length) {
            val c = text[i]
            when {
                c == '\\' && i + 1 < text.length -> { (if (inValue) value else key).append(text[i + 1]); i++ }
                !inValue && c == ':' -> inValue = true
                inValue && c == ';' -> {
                    fields[key.toString().uppercase()] = value.toString()
                    key = StringBuilder(); value = StringBuilder(); inValue = false
                }
                else -> (if (inValue) value else key).append(c)
            }
            i++
        }
        if (inValue) fields[key.toString().uppercase()] = value.toString()
        val ssid = fields["S"]?.takeIf { it.isNotEmpty() } ?: return null
        return ssid to (fields["P"] ?: "")
    }
}

/** The name of the Wi-Fi this phone is on (Android needs the location permission to tell it), or null. */
@Suppress("DEPRECATION")
fun phoneWifiName(ctx: Context): String? {
    val cm = ctx.getSystemService(ConnectivityManager::class.java)
    val fromCaps = if (Build.VERSION.SDK_INT >= 31) cm?.allNetworks?.firstNotNullOfOrNull { n ->
        (cm.getNetworkCapabilities(n)?.takeIf { it.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) }?.transportInfo as? WifiInfo)?.ssid
    } else null
    val raw = fromCaps ?: ctx.applicationContext.getSystemService(WifiManager::class.java)?.connectionInfo?.ssid
    return raw?.removeSurrounding("\"")?.takeIf { it.isNotBlank() && it != WifiManager.UNKNOWN_SSID && it != "<unknown ssid>" }
}

/** Pedals on the network the phone is on: each one announces itself as _pso._tcp (avahi on the pedal). */
class PedalFinder(ctx: Context, private val onChange: (List<Pair<String, String>>) -> Unit) {
    private val nsd = ctx.getSystemService(NsdManager::class.java)
    private val seen = linkedMapOf<String, String>()
    private var listener: NsdManager.DiscoveryListener? = null

    fun start() {
        if (listener != null || nsd == null) return
        val l = object : NsdManager.DiscoveryListener {
            override fun onDiscoveryStarted(serviceType: String) {}
            override fun onDiscoveryStopped(serviceType: String) {}
            override fun onStartDiscoveryFailed(serviceType: String, errorCode: Int) { listener = null }
            override fun onStopDiscoveryFailed(serviceType: String, errorCode: Int) {}
            override fun onServiceFound(info: NsdServiceInfo) { resolve(info) }
            override fun onServiceLost(info: NsdServiceInfo) {
                synchronized(seen) { seen.remove(info.serviceName) }
                onChange(list())
            }
        }
        listener = l
        runCatching { nsd.discoverServices("_pso._tcp.", NsdManager.PROTOCOL_DNS_SD, l) }.onFailure { listener = null }
    }

    fun stop() {
        listener?.let { runCatching { nsd?.stopServiceDiscovery(it) } }
        listener = null
    }

    @Suppress("DEPRECATION")
    private fun resolve(info: NsdServiceInfo) {
        runCatching {
            nsd?.resolveService(info, object : NsdManager.ResolveListener {
                override fun onResolveFailed(i: NsdServiceInfo, errorCode: Int) {}
                override fun onServiceResolved(i: NsdServiceInfo) {
                    val host = i.host?.hostAddress?.takeIf { '.' in it } ?: return
                    synchronized(seen) { seen[i.serviceName] = host }
                    onChange(list())
                }
            })
        }
    }

    private fun list() = synchronized(seen) { seen.map { (n, h) -> n to h } }
}
