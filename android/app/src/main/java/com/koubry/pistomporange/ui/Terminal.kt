package com.koubry.pistomporange.ui

import android.annotation.SuppressLint
import android.util.Base64
import android.webkit.JavascriptInterface
import android.webkit.WebView
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import com.koubry.pistomporange.PedalViewModel

/**
 * Settings, Terminal: a root shell on the pedal for fixing things by hand. Off until turned on here;
 * turning it on gives the pedal this phone's SSH key.
 */
@Composable
fun TerminalPage(vm: PedalViewModel, onBack: () -> Unit) {
    LaunchedEffect(Unit) { vm.loadDev() }
    var confirmOff by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize()) {
        Header("Terminal", onBack = onBack) {
            if (vm.devOn == true && !vm.demo) Text("Turn off", style = T.button.copy(color = C.text2),
                modifier = Modifier.clickable { confirmOff = true }.padding(horizontal = 16.dp, vertical = 12.dp))
        }
        when {
            vm.demo -> Note("The demo pedal has no terminal. Connect to your pedal to use it.")
            vm.devOn == null -> Note("Asking the pedal")
            vm.devOn == false -> Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
                Text("A root shell on the pedal, for looking at logs and fixing things by hand. Commands run as root, " +
                    "so a wrong one can stop the pedal from starting until you flash it again.", style = T.body2)
                Text("Turning it on gives the pedal this phone's key. Only this phone can log in with it, and only " +
                    "while it's on the pedal's own hotspot to turn it on. Anyone holding this phone unlocked can use it.",
                    style = T.body2, modifier = Modifier.padding(top = 12.dp))
                Btn(if (vm.devBusy) "Turning on" else "Turn on", { vm.devEnable() }, Modifier.fillMaxWidth().padding(top = 20.dp),
                    kind = Kind.Primary, enabled = !vm.devBusy)
            }
            vm.termNewHostKey != null -> Column(Modifier.padding(horizontal = 16.dp)) {
                Text("The pedal's SSH key is not the one this phone saw before. That's expected after flashing a new image. " +
                    "If you didn't flash it, something else may be answering as the pedal.", style = T.body2)
                Text(vm.termNewHostKey ?: "", style = T.small, modifier = Modifier.padding(top = 8.dp))
                Btn("Trust the new key", { vm.trustNewHostKey() }, Modifier.fillMaxWidth().padding(top = 20.dp), kind = Kind.Primary)
            }
            else -> Shell(vm)
        }
    }
    if (confirmOff) Confirm("Turn the terminal off?", "The pedal forgets this phone's key. Turning it on again makes a new one.",
        "Turn off", { vm.devDisable() }, { confirmOff = false }, danger = true)
}

@Composable
private fun Note(text: String) = Text(text, style = T.body2, modifier = Modifier.padding(horizontal = 16.dp))

/** Keys a phone keyboard doesn't have. */
private val extraKeys = listOf("Tab" to "\t", "Ctrl C" to "\u0003", "Ctrl D" to "\u0004", "Esc" to "\u001b",
    "↑" to "\u001b[A", "↓" to "\u001b[B", "←" to "\u001b[D", "→" to "\u001b[C", "Ctrl Z" to "\u001a", "Ctrl L" to "\u000c")

/**
 * The shell. xterm.js in a WebView draws it; typing goes through a plain text field under it, because phone
 * keyboards compose words in xterm's hidden field and the letters never reach the pedal. Enter (or the send
 * key) sends the line; Tab, the arrows and Ctrl keys send what's typed so far first, so completion and history
 * work as in any shell.
 */
@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun Shell(vm: PedalViewModel) {
    var web by remember { mutableStateOf<WebView?>(null) }
    var line by remember { mutableStateOf("") }
    val ctx = LocalContext.current
    DisposableEffect(Unit) { onDispose { vm.stopTerminal() } }
    fun send(seq: String) {
        vm.terminalInput((line + seq).toByteArray())
        line = ""
    }
    Column(Modifier.fillMaxSize().imePadding()) {
        val st = vm.termState
        Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp, top = 4.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(when (st) { "", "connecting" -> "Logging in"; "open" -> "root on ${vm.status.name.ifBlank { "the pedal" }}"; "ended" -> "Logged out"; else -> st },
                style = T.body2, modifier = Modifier.weight(1f), maxLines = 2)
            if (st != "" && st != "connecting" && st != "open") Btn("Sign in again", { vm.stopTerminal(); web?.reload() })
            Text("Export .txt", style = T.button.copy(color = C.accent), modifier = Modifier.clickable {
                web?.evaluateJavascript("dump()") { json ->
                    val text = runCatching { org.json.JSONTokener(json).nextValue() as String }.getOrDefault("")
                    vm.exportTerminal(ctx, text)
                }
            }.padding(horizontal = 8.dp, vertical = 12.dp))
        }
        Box(Modifier.weight(1f).fillMaxWidth().background(Color.Black)) {
            AndroidView(factory = { c ->
                WebView(c).apply {
                    settings.javaScriptEnabled = true
                    settings.allowFileAccess = false
                    setBackgroundColor(android.graphics.Color.BLACK)
                    addJavascriptInterface(object {
                        @JavascriptInterface fun input(d: String) = vm.terminalInput(d.toByteArray())
                        @JavascriptInterface fun resize(c: Int, r: Int) = vm.terminalResize(c, r)
                        @JavascriptInterface fun ready(c: Int, r: Int) {
                            vm.startTerminal(c, r) { bytes ->
                                val b64 = Base64.encodeToString(bytes, Base64.NO_WRAP)
                                post { evaluateJavascript("w('$b64')", null) }
                            }
                        }
                    }, "Pso")
                    loadUrl("file:///android_asset/term/term.html")
                    web = this
                }
            }, modifier = Modifier.fillMaxSize())
        }
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).background(C.cell)) {
            extraKeys.forEach { (label, seq) ->
                Text(label, style = T.button, modifier = Modifier.heightIn(min = 44.dp).clickable { send(seq) }
                    .padding(horizontal = 14.dp, vertical = 12.dp))
            }
        }
        Row(Modifier.fillMaxWidth().background(C.cell).navigationBarsPadding().padding(start = 8.dp, end = 4.dp, bottom = 4.dp),
            verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(line, { line = it }, Modifier.weight(1f), singleLine = true,
                textStyle = T.body.copy(fontFamily = FontFamily.Monospace), shape = R4,
                placeholder = { Text("Command", style = T.body2) },
                keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, capitalization = KeyboardCapitalization.None,
                    keyboardType = KeyboardType.Ascii, imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = { send("\r") }),
                colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = C.line, focusedBorderColor = C.text2, cursorColor = C.accent))
            Text("Enter", style = T.button.copy(color = C.accent), modifier = Modifier.heightIn(min = 48.dp).clickable { send("\r") }
                .padding(horizontal = 14.dp, vertical = 14.dp))
        }
    }
}
