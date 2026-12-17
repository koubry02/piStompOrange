package com.koubry.pistomporange.ui

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.BlurOn
import androidx.compose.material.icons.outlined.Compress
import androidx.compose.material.icons.outlined.Equalizer
import androidx.compose.material.icons.outlined.LocalFireDepartment
import androidx.compose.material.icons.outlined.MusicNote
import androidx.compose.material.icons.outlined.Repeat
import androidx.compose.material.icons.outlined.Speaker
import androidx.compose.material.icons.outlined.SpeakerGroup
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material.icons.outlined.Waves
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** Tokens from DESIGN.md. */
object C {
    val bg = Color(0xFF0B0C0E)
    val surface1 = Color(0xFF131518)
    val surface2 = Color(0xFF1A1D21)
    val surface3 = Color(0xFF22262B)
    val line = Color(0xFF2A2F36)
    val text = Color(0xFFECEEF1)
    val text2 = Color(0xFFA2A9B2)
    val text3 = Color(0xFF6C737D)
    val accent = Color(0xFFFF7A1A)
    val onAccent = Color(0xFF16110C)
    val ok = Color(0xFF46C28E)
    val warn = Color(0xFFE8B04A)
    val bad = Color(0xFFE5544B)

    fun category(cat: String): Color = when (cat) {
        "nam", "amp" -> Color(0xFFE8A33D)
        "cab" -> Color(0xFFB98B6A)
        "drive" -> Color(0xFFE2654F)
        "dynamics" -> Color(0xFF57B79A)
        "eq" -> Color(0xFF8FA0F0)
        "modulation" -> Color(0xFFA98BE8)
        "delay" -> Color(0xFF5AA2E8)
        "reverb" -> Color(0xFF46BCC4)
        "pitch" -> Color(0xFFE07BB0)
        else -> Color(0xFF8A919B)
    }

    fun icon(cat: String): ImageVector = when (cat) {
        "nam", "amp" -> Icons.Outlined.Speaker
        "cab" -> Icons.Outlined.SpeakerGroup
        "drive" -> Icons.Outlined.LocalFireDepartment
        "dynamics" -> Icons.Outlined.Compress
        "eq" -> Icons.Outlined.Equalizer
        "modulation" -> Icons.Outlined.Waves
        "delay" -> Icons.Outlined.Repeat
        "reverb" -> Icons.Outlined.BlurOn
        "pitch" -> Icons.Outlined.MusicNote
        else -> Icons.Outlined.Tune
    }

    fun categoryName(cat: String): String = when (cat) {
        "nam" -> "NAM"
        "amp" -> "Amp"
        "cab" -> "Cab / IR"
        "drive" -> "Drive"
        "dynamics" -> "Dynamics"
        "eq" -> "EQ / Filter"
        "modulation" -> "Modulation"
        "delay" -> "Delay"
        "reverb" -> "Reverb"
        "pitch" -> "Pitch / Synth"
        else -> "Utility"
    }

    val categories = listOf("nam", "amp", "cab", "drive", "dynamics", "eq", "modulation", "delay", "reverb", "pitch", "utility")
}

object T {
    private const val TNUM = "tnum"
    val display = TextStyle(fontSize = 44.sp, fontWeight = FontWeight.SemiBold, lineHeight = 48.sp, color = C.text)
    val title = TextStyle(fontSize = 22.sp, fontWeight = FontWeight.SemiBold, lineHeight = 28.sp, color = C.text)
    val heading = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold, lineHeight = 22.sp, color = C.text)
    val body = TextStyle(fontSize = 14.sp, lineHeight = 20.sp, color = C.text)
    val body2 = TextStyle(fontSize = 14.sp, lineHeight = 20.sp, color = C.text2)
    val label = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.Medium, letterSpacing = 0.4.sp, color = C.text2)
    val value = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.Medium, fontFeatureSettings = TNUM, color = C.text)
    val micro = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium, fontFeatureSettings = TNUM, color = C.text3)
    val stat = TextStyle(fontSize = 15.sp, fontWeight = FontWeight.SemiBold, fontFeatureSettings = TNUM, color = C.text)
}

private val scheme = darkColorScheme(
    primary = C.accent, onPrimary = C.onAccent, secondary = C.accent, onSecondary = C.onAccent,
    background = C.bg, onBackground = C.text, surface = C.surface1, onSurface = C.text,
    surfaceVariant = C.surface2, onSurfaceVariant = C.text2, outline = C.line, outlineVariant = C.line,
    surfaceContainer = C.surface1, surfaceContainerHigh = C.surface2, surfaceContainerHighest = C.surface3,
    surfaceContainerLow = C.surface1, surfaceContainerLowest = C.bg, error = C.bad,
    secondaryContainer = C.surface3, onSecondaryContainer = C.text,
)

@Composable
fun PsoTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = scheme, typography = Typography(), content = content)
}
