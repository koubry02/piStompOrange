package com.koubry.pistomporange

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.LaunchedEffect
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import com.koubry.pistomporange.ui.App

class MainActivity : ComponentActivity() {
    private val vm: PedalViewModel by viewModels()

    private val permissions = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        vm.startScan()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Screenshots / quick look: adb shell am start ... --ez demo true --es screen Board --es select /graph/nam
        val demoLaunch = intent?.getBooleanExtra("demo", false) == true
        if (demoLaunch) {
            vm.startDemo(poll = false)
            vm.openAfterDemo(intent.getStringExtra("screen"), intent.getStringExtra("select"), intent.getBooleanExtra("tuner", false),
                intent.getStringExtra("page"), intent.getBooleanExtra("tempo", false))
        }
        val needed = if (Build.VERSION.SDK_INT >= 31)
            arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
        else arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)
        if (!demoLaunch) permissions.launch(needed)
        setContent {
            val full = vm.fullScreen
            LaunchedEffect(full) {
                WindowCompat.getInsetsController(window, window.decorView).run {
                    systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                    if (full) hide(WindowInsetsCompat.Type.statusBars()) else show(WindowInsetsCompat.Type.statusBars())
                }
            }
            val awake = vm.keepScreenOn  // whole time the app is open: the flag only acts while it's on screen
            LaunchedEffect(awake) {
                if (awake) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
            App(vm, openUrl = { url -> runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) } })
        }
    }

    override fun onResume() {
        super.onResume()
        vm.startScan()
    }

    override fun onPause() {
        vm.stopScan()
        super.onPause()
    }
}
