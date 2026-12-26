package com.koubry.pistomporange

import android.app.Application
import android.content.Context
import androidx.activity.OnBackPressedDispatcher
import androidx.activity.OnBackPressedDispatcherOwner
import androidx.activity.compose.LocalOnBackPressedDispatcherOwner
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.dp
import androidx.compose.runtime.CompositionLocalProvider
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.LifecycleRegistry
import app.cash.paparazzi.DeviceConfig
import app.cash.paparazzi.Paparazzi
import com.android.resources.Density
import com.android.resources.ScreenOrientation
import com.koubry.pistomporange.ui.App
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/**
 * Every screen of the real app against the demo pedal, on the devices that matter: a phone in portrait
 * and landscape (Galaxy S25 Ultra at its default 1080 x 2340) and the Galaxy Tab S6 Lite both ways.
 * Record: ./gradlew :app:recordPaparazziDebug (PNGs in app/src/test/snapshots/images).
 */
@RunWith(Parameterized::class)
class ScreensTest(private val device: String) {
    companion object {
        private val phone = DeviceConfig(screenWidth = 1080, screenHeight = 2340, xdpi = 420, ydpi = 420,
            density = Density.create(420), orientation = ScreenOrientation.PORTRAIT, softButtons = false)
        private val tab = DeviceConfig(screenWidth = 1200, screenHeight = 2000, xdpi = 240, ydpi = 240,
            density = Density.HIGH, orientation = ScreenOrientation.PORTRAIT, softButtons = false)
        val devices = mapOf(
            "phone" to phone,
            "phoneLand" to phone.copy(screenWidth = 2340, screenHeight = 1080, orientation = ScreenOrientation.LANDSCAPE),
            "tablet" to tab,
            "tabletLand" to tab.copy(screenWidth = 2000, screenHeight = 1200, orientation = ScreenOrientation.LANDSCAPE),
        )

        @JvmStatic @Parameterized.Parameters(name = "{0}")
        fun params() = devices.keys.toList()
    }

    @get:Rule
    val paparazzi = Paparazzi(deviceConfig = devices.getValue(device), theme = "android:Theme.Material.NoActionBar",
        maxPercentDifference = 0.5)

    private lateinit var vm: PedalViewModel

    @OptIn(ExperimentalCoroutinesApi::class)
    @Before
    fun setUp() {
        Dispatchers.setMain(Dispatchers.Unconfined)
        vm = PedalViewModel(TestApp(paparazzi.context))
        vm.loadImages = false
        vm.uiClock = { 1_500L }
        vm.startDemo(poll = false, pedal = DemoPedal(clock = { 1_500L }))
        waitFor("demo pedal") { vm.linkState == Link.Wifi && vm.blocks.isNotEmpty() }
        vm.watchLevels(true)  // levels in before the first frame, so the meters always look the same
        waitFor("levels") { vm.levels.inputs.isNotEmpty() }
    }

    @OptIn(ExperimentalCoroutinesApi::class)
    @After
    fun tearDown() {
        // the view model's own loops and delayed jobs stop here: one waking up while the next test sets the Main
        // dispatcher made that test fail at random
        if (::vm.isInitialized) {
            vm.tunerOpen = false
            vm.watchLevels(false)
            vm.viewModelScope.cancel()
        }
        Dispatchers.resetMain()
    }

    private fun waitFor(what: String, cond: () -> Boolean) {
        val end = System.currentTimeMillis() + 5000
        while (!cond()) {
            check(System.currentTimeMillis() < end) { "timed out waiting for $what" }
            Thread.sleep(10)
        }
    }

    private fun shot(name: String, setup: PedalViewModel.() -> Unit = {}) {
        vm.setup()
        paparazzi.snapshot(name) { Host { App(vm, openUrl = {}) } }
    }

    private fun select(id: String) {
        vm.select(id); waitFor("block $id") { vm.detail != null }
    }

    @Test fun board() = shot("board")
    @Test fun boardAmp() { select("/graph/nam"); shot("board-amp") }
    @Test fun boardDelay() { select("/graph/delay"); shot("board-delay") }
    @Test fun boardMixer() { select("/graph/mixer"); shot("board-mixer") }
    @Test fun boardPickup() {
        vm.addBlock("demo:Pickup", "/graph/drive")
        waitFor("pickup block") { vm.blocks.any { it.id.startsWith("/graph/pickup") } }
        select(vm.blocks.first { it.id.startsWith("/graph/pickup") }.id)
        shot("board-pickup")
    }
    @Test fun boardZoomed() = shot("board-zoomed") { chainZoom = 1.3f }
    @Test fun mixerFourLanes() {
        vm.addLane("/graph/split"); waitFor("lane C") { vm.blocks.first { it.isSplit }.lanes.size == 3 }
        vm.addLane("/graph/split"); waitFor("lane D") { vm.blocks.first { it.isSplit }.lanes.size == 4 }
        select("/graph/mixer"); shot("board-mixer-4-lanes")
    }
    @Test fun gig() = shot("gig") { go(Screen.Gig) }
    @Test fun play() = shot("play") { go(Screen.Play) }
    /** Just after a preset change: Back to the one before, under the name. */
    @Test fun gigBack() { vm.go(Screen.Gig); vm.loadPreset(vm.presets.toList().first { !it.empty && it.i != vm.currentIndex }, force = true); shot("gig-back") }
    /** The QoL pass: undo and redo (a knob and an effect on or off), back to the last preset, a block's saved settings,
     *  the last tab remembered. */
    @Test fun qol() {
        select("/graph/delay")
        val b = vm.blocks.first { it.id == "/graph/delay" }
        val c = vm.detail!!.controls.first { !it.toggle && it.options.isEmpty() }
        val was = c.value
        vm.setParam(b.id, c.symbol, c.max)
        vm.setBypass(b.id, !b.bypassed)
        vm.undoLast()
        check(vm.blocks.first { it.id == b.id }.bypassed == b.bypassed) { "undo puts the effect back on or off" }
        vm.undoLast()
        check(vm.detail!!.controls.first { it.symbol == c.symbol }.value == was) { "undo puts the knob back" }
        vm.redoLast()
        check(vm.detail!!.controls.first { it.symbol == c.symbol }.value == c.max) { "redo moves it again" }
        vm.saveBlockSetting("Long echo")
        val saved = vm.blockSettings(b.uri)
        check(saved.firstOrNull()?.name == "Long echo") { "the block's settings are kept, got $saved" }
        vm.setParam(b.id, c.symbol, was)
        vm.useBlockSetting(saved.first())
        check(vm.detail!!.controls.first { it.symbol == c.symbol }.value == c.max) { "a saved setting comes back on the block" }
        vm.forgetBlockSetting(b.uri, "Long echo")
        val first = vm.presets.toList().first { !it.empty && it.i != vm.currentIndex }
        val from = vm.presets.toList().first { it.i == vm.currentIndex }
        vm.loadPreset(first, force = true)
        check(vm.backTo?.i == from.i) { "after a preset change: back to ${from.title} offered, got ${vm.backTo}" }
        vm.go(Screen.Gig)
        check(vm.prefs.lastTab == "Gig") { "the last tab is remembered" }
        vm.go(Screen.Board)
    }

    /** Back from a page opened from another page goes to that page, then to the tab it all started from. */
    @Test fun pageBack() {
        vm.go(Screen.Play); vm.openPage("tonematch"); vm.openPage("playalong")
        check(vm.back() && vm.settingsPage == "tonematch") { "back to Tone match, got ${vm.settingsPage}" }
        check(vm.back() && vm.screen == Screen.Play) { "back to Play, got ${vm.screen}" }
        vm.openPage("jam"); vm.go(Screen.Settings)
        check(vm.settingsPage == null) { "Settings from the bar opens its list" }
        vm.go(Screen.Amps)
        check(vm.back() && vm.screen == Screen.Presets) { "Back from Tones goes to Presets, got ${vm.screen}" }
    }
    @Test fun systemSheet() = shot("sheet-system") { systemOpen = true }
    @Test fun tempoSheet() = shot("sheet-tempo") { tempoOpen = true }
    @Test fun addSheet() { vm.loadPlugins(); waitFor("plugins") { vm.plugins.isNotEmpty() }; shot("sheet-add") { adding = true } }
    /** Replace opens on the block's kind: the picks, then "Show all effects". */
    @Test fun replaceSheet() {
        vm.loadPlugins(); waitFor("plugins") { vm.plugins.isNotEmpty() }
        shot("sheet-replace") { addTarget = PedalViewModel.AddTarget.Replace("/graph/drive"); adding = true }
    }
    @Test fun tour() = shot("tour") { tourOpen = true }
    @Test fun presets() = shot("presets") { go(Screen.Presets) }
    @Test fun presetsSetlist() = shot("presets-setlist") { go(Screen.Presets); useSetlist("Friday gig") }
    @Test fun tones() = shot("tones") { go(Screen.Amps) }
    @Test fun toneDetail() = shot("tone-detail") {
        t3kSignedIn = true; go(Screen.Amps)
        openTone = Tone(1, "Friedman BE-100 Deluxe", gear = "amp", description = "Captured through a reactive load at noon on " +
            "every knob, then a few gain stages from edge of breakup to full saturation.", images = listOf("https://example.com/a.jpg",
            "https://example.com/b.jpg"), creator = "jpisoutoftune", creatorVerified = true, makes = listOf("Friedman"),
            tags = listOf("High gain", "Rock", "Metal"), sizes = listOf("standard", "lite"), license = "t3k", models = 6, a1 = 2, a2 = 4,
            downloads = 107883, favorites = 2140, favorite = true, published = "2025-03-14", url = "https://www.tone3000.com/tones/1")
        toneModels.addAll(listOf(T3kModel(1, "BE-100 Clean", "standard", "2", "u"), T3kModel(2, "BE-100 Gain 7", "lite", "2", "u"),
            T3kModel(3, "BE-100 Gain 7 A1", "standard", "1", "u")))
    }
    /** A full rig capture on a preset with a NAM amp and a cab: the ways it can play. */
    @Test fun tonePick() {
        vm.loadPlugins(); waitFor("plugins") { vm.plugins.isNotEmpty() && vm.blocks.isNotEmpty() }
        val plan = planTone(ToneKind.Rig, vm.blocks.toList(), vm.plugins.toList())!!
        check(plan.ways.size == 3) { "full rig on the demo preset: ${plan.ways.map { it.label }}" }
        shot("sheet-tone-pick") {
            t3kSignedIn = true; go(Screen.Amps)
            openTone = Tone(2, "Mesa Boogie Mark V into a 4x12", gear = "amp-cab", creator = "toneking", models = 3, a2 = 3)
            toneModels.add(T3kModel(9, "Mark V Lead", "standard", "2", "u"))
            tonePick = PedalViewModel.TonePick(T3kModel(9, "Mark V Lead", "standard", "2", "u"), plan, "x.nam")
        }
    }
    /** Play it now, Stop and Keep on the demo pedal: the amp block takes the capture, Stop puts the old one back. */
    @Test fun tryCapture() {
        val amp = "/graph/nam"
        fun model() = kotlinx.coroutines.runBlocking { BlockDetail.from(org.json.JSONObject(DemoPedalProbe.get(vm, "/api/block?id=$amp"))).files.first().value }
        val old = model()
        val m = T3kModel(7, "Leviathan Tight", "standard", "2", "u")
        val path = "/home/pistomp/data/user-files/NAM Models/Tone3000/Leviathan - Tight.nam"
        kotlinx.coroutines.runBlocking { vm.playFile(m, path, false) }
        check(model() == path) { "the amp block did not take the capture: ${model()}" }
        check(vm.trial?.before == old) { "Stop would not go back to $old" }
        val m2 = T3kModel(8, "Leviathan Clean", "standard", "2", "u")
        kotlinx.coroutines.runBlocking { vm.playFile(m2, path.replace("Tight", "Clean"), false) }
        check(vm.trial?.before == old) { "after a second capture Stop should still go back to $old" }
        shot("tone-trying") {
            t3kSignedIn = true; go(Screen.Amps)
            openTone = Tone(125035, "Redseven Leviathan", gear = "amp", creator = "ultimatemetalguitartones", models = 2, a2 = 2)
            toneModels.addAll(listOf(m, m2))
        }
        val v = vm.boardVersion
        vm.stopTrial(); waitFor("old amp back") { model() == old && vm.boardVersion != v && vm.busy == null }
        Thread.sleep(100) // let the board refresh that Stop started finish before the next test swaps Dispatchers.Main
        check(vm.trial == null)
        kotlinx.coroutines.runBlocking { vm.playFile(m, path, false) }
        vm.keepTrial()
        check(vm.trial == null && model() == path) { "Keep should leave the capture in" }
    }
    @Test fun settings() = shot("settings") { go(Screen.Settings) }
    @Test fun playAlong() = shot("settings-playalong") { screen = Screen.Play; openPage("playalong") }
    @Test fun looper() { vm.screen = Screen.Play; vm.openPage("looper"); vm.loadLooper(); waitFor("looper") { vm.looper.running }; shot("looper") }
    @Test fun jam() { vm.screen = Screen.Play; vm.openPage("jam"); vm.loadJam(); waitFor("jam") { vm.jam.styles.isNotEmpty() }; shot("jam") }
    @Test fun tonematch() { vm.screen = Screen.Play; vm.openPage("tonematch"); vm.loadToneMatch(); waitFor("tone match") { vm.toneMatch.parts.isNotEmpty() }; shot("tonematch") }
    /** The player's rig found on TONE3000 by itself: one capture fetched, Build again with it. */
    @Test fun tonematchRig() {
        vm.screen = Screen.Play; vm.openPage("tonematch"); vm.loadToneMatch(); waitFor("tone match") { vm.toneMatch.parts.isNotEmpty() }
        vm.rigTones.addAll(listOf(Tone(11, "Hiwatt DR103 Custom 100", gear = "amp", creator = "tonehunter"),
            Tone(12, "Hiwatt DR103 into Fane 4x12", gear = "amp-cab", creator = "rigcaptures"),
            Tone(13, "Big Muff Ram's Head 1973", gear = "amp", creator = "fuzzlab")))
        vm.rigGot.add(11)
        shot("tonematch-rig")
    }
    @Test fun latency() = shot("settings-latency") { screen = Screen.Settings; openPage("latency") }
    @Test fun phonePage() = shot("settings-phone") { screen = Screen.Settings; openPage("phone") }
    @Test fun wifi() = shot("settings-wifi") { screen = Screen.Settings; openPage("wifi") }
    @Test fun wifiScan() { vm.screen = Screen.Settings; vm.openPage("wifi"); vm.loadConfig(); vm.scanWifi(); waitFor("networks") { vm.wifiNets != null && vm.config.isNotEmpty() }; shot("settings-wifi-scan") }
    @Test fun controllers() { vm.screen = Screen.Settings; vm.openPage("controllers"); vm.midiScan(); waitFor("foot controllers") { vm.midi?.found?.isNotEmpty() == true }; shot("settings-controllers") }
    @Test fun pedalFiles() { vm.screen = Screen.Settings; vm.openPage("files"); vm.loadPedalFiles(); waitFor("pedal files") { vm.pedalFiles != null }; shot("settings-files") }
    @Test fun updatesSystemRunning() {
        vm.screen = Screen.Settings; vm.openPage("updates")
        (vm.link.demo as DemoPedal).apply { sysState = "writing"; sysStep = 3 }
        vm.checkUpdates(); waitFor("system update") { vm.system?.busy == true }; shot("settings-updates-running")
    }
    @Test fun updatesSystemReady() {
        vm.screen = Screen.Settings; vm.openPage("updates")
        (vm.link.demo as DemoPedal).apply { sysState = "ready"; sysNote = "Restart to finish" }
        vm.checkUpdates(); waitFor("system ready") { vm.system?.state == "ready" }; shot("settings-updates-ready")
    }
    @Test fun updates() { vm.screen = Screen.Settings; vm.openPage("updates"); vm.checkUpdates(); waitFor("updates") { vm.available != null && vm.system != null }; shot("settings-updates") }
    @Test fun inputLevel() = shot("settings-level") { screen = Screen.Settings; openPage("level") }
    @Test fun startup() { vm.screen = Screen.Settings; vm.openPage("boot"); vm.loadBoot(); waitFor("startup time") { vm.boot != null }; shot("settings-boot") }
    /** The top of the socket sheet (In/Out levels); the sheet itself is a popup Paparazzi doesn't draw. */
    @Test fun jackLevels() {
        vm.setIo("/graph/capture_1", "gain", 3.5f); vm.setIo("/graph/playback_1", "pan", -20f)
        // What the pedal reports once Auto has listened for a while
        val i = vm.ins.indexOfFirst { it.id == "/graph/capture_1" }
        vm.ins[i] = vm.ins[i].copy(hum = 1, noise = 1, humFound = 50, humLines = 5, noiseFloor = -72f, clean = true,
            pickupOk = true, pickup = true, puTarget = 7, puFoundHz = 2990, puFoundType = 4, puSure = 0.9f)
        paparazzi.snapshot("jack-levels") { Host {
            androidx.compose.foundation.layout.Column(androidx.compose.ui.Modifier.background(com.koubry.pistomporange.ui.C.cell).padding(16.dp)) {
                com.koubry.pistomporange.ui.JackLevels(vm, listOf("/graph/capture_1"), true)
                com.koubry.pistomporange.ui.JackLevels(vm, listOf("/graph/playback_1", "/graph/playback_2"), false)
            }
        } }
    }
    @Test fun tunerStrobe() { vm.showStrobe(true); vm.go(Screen.Gig); vm.openTuner(true); waitFor("tuner") { vm.tuner.hz > 0 }; shot("tuner-strobe"); vm.showStrobe(false) }
    @Test fun tuner() { vm.go(Screen.Gig); vm.openTuner(true); waitFor("tuner") { vm.tuner.hz > 0 }; shot("tuner") }
    @Test fun connect() = shot("connect") { disconnect() }
}

/** An Application on top of Paparazzi's context, for the AndroidViewModel. No Bluetooth or Wi-Fi here. */
/** Reads the demo pedal the way the app does. */
internal object DemoPedalProbe {
    suspend fun get(vm: PedalViewModel, path: String): String = vm.link.getJson(path).toString()
}

internal class TestApp(base: Context) : Application() {
    init { attachBaseContext(base) }
    override fun getSystemService(name: String): Any? = try { super.getSystemService(name) } catch (_: Throwable) { null }
}

/** What an Activity gives the app: a lifecycle, a Back dispatcher and a place for file pickers. */
@Composable
private fun Host(content: @Composable () -> Unit) {
    val owner = object : OnBackPressedDispatcherOwner {
        private val registry = LifecycleRegistry.createUnsafe(this).apply { currentState = Lifecycle.State.RESUMED }
        override val lifecycle: Lifecycle get() = registry
        override val onBackPressedDispatcher = OnBackPressedDispatcher()
    }
    val results = object : androidx.activity.result.ActivityResultRegistryOwner {
        override val activityResultRegistry = object : androidx.activity.result.ActivityResultRegistry() {
            override fun <I, O> onLaunch(requestCode: Int, contract: androidx.activity.result.contract.ActivityResultContract<I, O>,
                                         input: I, options: androidx.core.app.ActivityOptionsCompat?) {}
        }
    }
    CompositionLocalProvider(LocalOnBackPressedDispatcherOwner provides owner, com.koubry.pistomporange.ui.LocalInlineSheets provides true,
        androidx.activity.compose.LocalActivityResultRegistryOwner provides results) { content() }
}
