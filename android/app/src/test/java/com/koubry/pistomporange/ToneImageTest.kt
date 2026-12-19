package com.koubry.pistomporange

import app.cash.paparazzi.Paparazzi
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

/**
 * The TONE3000 picture loader against the real picture server, with Android's own decoder (Paparazzi's
 * layoutlib). Skipped when this machine has no internet.
 */
class ToneImageTest {
    @get:Rule val paparazzi = Paparazzi()

    private fun online() = runCatching {
        (java.net.URL("https://assets.tone3000.com/").openConnection() as java.net.HttpURLConnection).apply { connectTimeout = 5000 }.responseCode
    }.isSuccess

    @Test fun picturesLoad() {
        assumeTrue("no internet here", System.getenv("T3K_IMAGE_TEST") != null && online())
        val vm = PedalViewModel(TestApp(paparazzi.context))
        vm.startDemo(poll = false)
        for (url in listOf("https://assets.tone3000.com/2b277965-10d6-490e-b116-e2b3732e51f6.jpg",
            "http://assets.tone3000.com/7qolhni4b48.jpg")) {
            val bmp = runBlocking { vm.toneImage(url, 900) }
            println("$url -> ${bmp?.let { "${it.width}x${it.height}" } ?: "failed: " + vm.toneImageError(url)}")
            assertTrue("$url did not load: ${vm.toneImageError(url)}", bmp != null && bmp.width > 0)
        }
    }
}
