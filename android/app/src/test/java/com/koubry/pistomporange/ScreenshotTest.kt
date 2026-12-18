package com.koubry.pistomporange

import android.app.Application
import android.graphics.Bitmap
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.test.core.app.ApplicationProvider
import com.koubry.pistomporange.ui.App
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/**
 * Renders the real app screens (demo pedal data) to PNG for the design PDF and for review.
 * Output: app/build/screenshots/<device>-<screen>.png
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34])
class ScreenshotTest {
    @get:Rule val rule = createComposeRule()

    private val phone = "w412dp-h915dp-port-xxhdpi"
    private val phoneLand = "w915dp-h412dp-land-xxhdpi"
    private val tablet = "w1333dp-h800dp-land-hdpi"
    private val tabletPort = "w800dp-h1333dp-port-hdpi"

    private fun s(name: String, a: PedalViewModel.() -> Unit): Pair<String, PedalViewModel.() -> Unit> = name to a

    private fun shoot(device: String, qualifiers: String, setup: PedalViewModel.() -> Unit, vararg shots: Pair<String, PedalViewModel.() -> Unit>) {
        RuntimeEnvironment.setQualifiers(qualifiers)
        val vm = PedalViewModel(ApplicationProvider.getApplicationContext<Application>())
        vm.setup()
        rule.setContent { App(vm) {} }
        rule.waitUntil(15_000) { vm.linkState != Link.Connecting && (vm.linkState == Link.None || vm.blocks.isNotEmpty()) }
        for ((name, action) in shots) {
            vm.action()
            rule.waitForIdle()
            rule.waitUntil(15_000) { vm.busy == null && (vm.selected == null || vm.detail != null) }
            rule.waitForIdle()
            val bmp = rule.onRoot().captureToImage().asAndroidBitmap()
            val dir = File("build/screenshots").apply { mkdirs() }
            File(dir, "$device-$name.png").outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
    }

    @Test fun phonePortrait() = shoot("phone", phone, { startDemo(poll = false) },
        s("1-board") { screen = Screen.Board; select(null) },
        s("2-board-amp") { select("/graph/nam") },
        s("3-board-delay") { select("/graph/delay") },
        s("4-gig") { select(null); screen = Screen.Gig },
        s("5-presets") { screen = Screen.Presets },
        s("6-amps") { screen = Screen.Amps },
        s("7-settings") { loadConfig(); screen = Screen.Settings },
    )

    @Test fun phoneConnect() = shoot("phone", phone, {}, s("0-connect") { })

    @Test fun phoneLandscape() = shoot("phone-landscape", phoneLand, { startDemo(poll = false) },
        s("1-board-amp") { screen = Screen.Board; select("/graph/nam") },
        s("2-gig") { select(null); screen = Screen.Gig },
    )

    @Test fun tabletLandscape() = shoot("tablet", tablet, { startDemo(poll = false) },
        s("1-board") { screen = Screen.Board; select("/graph/reverb") },
        s("2-board-amp") { select("/graph/nam") },
        s("3-gig") { select(null); screen = Screen.Gig },
        s("4-presets") { screen = Screen.Presets },
        s("5-settings") { loadConfig(); screen = Screen.Settings },
    )

    @Test fun tabletPortrait() = shoot("tablet-portrait", tabletPort, { startDemo(poll = false) },
        s("1-board-cab") { screen = Screen.Board; select("/graph/cab") },
        s("2-gig") { select(null); screen = Screen.Gig },
    )
}
