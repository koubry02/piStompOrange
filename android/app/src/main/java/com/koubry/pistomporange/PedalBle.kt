package com.koubry.pistomporange

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.os.Build
import android.os.ParcelUuid
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeout
import java.util.UUID
import org.json.JSONObject

/** Pedal as seen over Bluetooth LE. */
data class FoundPedal(val address: String, val name: String, val rssi: Int, val seen: Long)

/**
 * Bluetooth LE: finds pedals, reads their status, and sends preset / Wi-Fi commands.
 * GATT calls are serialized (Android allows one outstanding operation per connection).
 */
@SuppressLint("MissingPermission")
class PedalBle(private val context: Context) {
    private val manager = context.getSystemService(BluetoothManager::class.java)
    private val adapter get() = manager?.adapter
    private var scanCb: ScanCallback? = null

    private var gatt: BluetoothGatt? = null
    private val opLock = Mutex()
    private var pending: CompletableDeferred<ByteArray?>? = null
    private var connected: CompletableDeferred<Boolean>? = null
    var connectedAddress: String? = null
        private set
    var onStatus: ((String) -> Unit)? = null
    var onDisconnect: (() -> Unit)? = null

    val available: Boolean get() = adapter?.isEnabled == true

    fun startScan(onFound: (FoundPedal) -> Unit) {
        val scanner = adapter?.bluetoothLeScanner ?: return
        stopScan()
        val cb = object : ScanCallback() {
            override fun onScanResult(callbackType: Int, result: ScanResult) {
                val name = result.scanRecord?.deviceName ?: result.device.name ?: "piStomp"
                onFound(FoundPedal(result.device.address, name, result.rssi, System.currentTimeMillis()))
            }
        }
        scanCb = cb
        val filter = ScanFilter.Builder().setServiceUuid(ParcelUuid(SERVICE)).build()
        val settings = ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build()
        runCatching { scanner.startScan(listOf(filter), settings, cb) }
    }

    fun stopScan() {
        scanCb?.let { cb -> runCatching { adapter?.bluetoothLeScanner?.stopScan(cb) } }
        scanCb = null
    }

    private val callback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_CONNECTED) {
                g.requestMtu(517)
            } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                connected?.complete(false)
                pending?.complete(null)
                g.close()
                if (gatt == g) { gatt = null; connectedAddress = null; onDisconnect?.invoke() }
            }
        }

        override fun onMtuChanged(g: BluetoothGatt, mtu: Int, status: Int) {
            g.discoverServices()
        }

        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
            connected?.complete(status == BluetoothGatt.GATT_SUCCESS && g.getService(SERVICE) != null)
        }

        @Deprecated("API < 33")
        override fun onCharacteristicRead(g: BluetoothGatt, c: BluetoothGattCharacteristic, status: Int) {
            @Suppress("DEPRECATION")
            pending?.complete(if (status == BluetoothGatt.GATT_SUCCESS) c.value else null)
        }

        override fun onCharacteristicRead(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray, status: Int) {
            pending?.complete(if (status == BluetoothGatt.GATT_SUCCESS) value else null)
        }

        override fun onCharacteristicWrite(g: BluetoothGatt, c: BluetoothGattCharacteristic, status: Int) {
            pending?.complete(if (status == BluetoothGatt.GATT_SUCCESS) ByteArray(0) else null)
        }

        override fun onDescriptorWrite(g: BluetoothGatt, d: BluetoothGattDescriptor, status: Int) {
            pending?.complete(if (status == BluetoothGatt.GATT_SUCCESS) ByteArray(0) else null)
        }

        @Deprecated("API < 33")
        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic) {
            @Suppress("DEPRECATION")
            if (c.uuid == STATUS) c.value?.let { onStatus?.invoke(String(it)) }
        }

        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray) {
            if (c.uuid == STATUS) onStatus?.invoke(String(value))
        }
    }

    suspend fun connect(address: String): Boolean {
        if (connectedAddress == address && gatt != null) return true
        disconnect()
        val device: BluetoothDevice = adapter?.getRemoteDevice(address) ?: return false
        val done = CompletableDeferred<Boolean>()
        connected = done
        gatt = device.connectGatt(context, false, callback, BluetoothDevice.TRANSPORT_LE)
        val ok = runCatching { withTimeout(15_000) { done.await() } }.getOrDefault(false)
        if (!ok) { disconnect(); return false }
        connectedAddress = address
        subscribeStatus()
        return true
    }

    fun disconnect() {
        gatt?.let { runCatching { it.disconnect(); it.close() } }
        gatt = null
        connectedAddress = null
    }

    private fun char(uuid: UUID): BluetoothGattCharacteristic? = gatt?.getService(SERVICE)?.getCharacteristic(uuid)

    private suspend fun op(timeoutMs: Long = 8_000, start: (BluetoothGatt) -> Boolean): ByteArray? = opLock.withLock {
        val g = gatt ?: return null
        val d = CompletableDeferred<ByteArray?>()
        pending = d
        if (!start(g)) return null
        runCatching { withTimeout(timeoutMs) { d.await() } }.getOrNull()
    }

    suspend fun read(uuid: UUID, timeoutMs: Long = 8_000): String? {
        val c = char(uuid) ?: return null
        return op(timeoutMs) { it.readCharacteristic(c) }?.let { String(it) }
    }

    /** Whether this phone is paired with the pedal (commands and the Wi-Fi password need that). */
    fun bonded(address: String? = connectedAddress): Boolean =
        address != null && runCatching { adapter?.getRemoteDevice(address)?.bondState == BluetoothDevice.BOND_BONDED }.getOrDefault(false)

    /**
     * The hotspot name and password ({s, p, m}). The characteristic needs an encrypted link, so on a phone
     * that isn't paired yet Android asks to pair first (the pedal agrees only in its pairing window).
     */
    suspend fun readWifi(): JSONObject? = read(WIFI, 40_000)?.let { runCatching { JSONObject(it) }.getOrNull() }

    suspend fun command(cmd: String): Boolean = write(COMMAND, cmd.toByteArray())

    /** A home network for the pedal to join, {s, p}: paired phones only (an encrypted write). */
    suspend fun sendHomeWifi(ssid: String, psk: String): Boolean =
        write(WIFI, org.json.JSONObject().put("s", ssid).put("p", psk).toString().toByteArray(), 40_000)

    @Suppress("DEPRECATION")
    private suspend fun write(uuid: UUID, bytes: ByteArray, timeoutMs: Long? = null): Boolean {
        val c = char(uuid) ?: return false
        val run: (BluetoothGatt) -> Boolean = { g ->
            if (Build.VERSION.SDK_INT >= 33) {
                g.writeCharacteristic(c, bytes, BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT) == android.bluetooth.BluetoothStatusCodes.SUCCESS
            } else {
                c.writeType = BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
                c.value = bytes
                g.writeCharacteristic(c)
            }
        }
        return op(timeoutMs ?: 8_000, run) != null
    }

    @Suppress("DEPRECATION")
    private suspend fun subscribeStatus() {
        val c = char(STATUS) ?: return
        val g = gatt ?: return
        g.setCharacteristicNotification(c, true)
        val d = c.getDescriptor(CCCD) ?: return
        op { gg ->
            if (Build.VERSION.SDK_INT >= 33) {
                gg.writeDescriptor(d, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE) == android.bluetooth.BluetoothStatusCodes.SUCCESS
            } else {
                d.value = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                gg.writeDescriptor(d)
            }
        }
    }

    companion object {
        val SERVICE: UUID = UUID.fromString("7a3b0001-5d1e-4c8e-9b3a-2f0c1d5e7a10")
        val STATUS: UUID = UUID.fromString("7a3b0002-5d1e-4c8e-9b3a-2f0c1d5e7a10")
        val PRESETS: UUID = UUID.fromString("7a3b0003-5d1e-4c8e-9b3a-2f0c1d5e7a10")
        val COMMAND: UUID = UUID.fromString("7a3b0004-5d1e-4c8e-9b3a-2f0c1d5e7a10")
        val WIFI: UUID = UUID.fromString("7a3b0005-5d1e-4c8e-9b3a-2f0c1d5e7a10")
        val CCCD: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
    }
}
