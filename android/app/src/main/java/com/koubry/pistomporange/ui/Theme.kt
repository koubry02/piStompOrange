package com.koubry.pistomporange.ui

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CallMerge
import androidx.compose.material.icons.automirrored.outlined.CallSplit
import androidx.compose.material.icons.outlined.BlurOn
import androidx.compose.material.icons.outlined.Compress
import androidx.compose.material.icons.outlined.Equalizer
import androidx.compose.material.icons.outlined.GraphicEq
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
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.koubry.pistomporange.R

/**
 * Tokens from DESIGN.md. Stage-first: true black (OLED, high contrast under lights),
 * one orange accent, category colours only on effect blocks and their controls.
 */
object C {
    val bg = Color(0xFF000000)
    val cell = Color(0xFF111214)       // parameter cells, list rows
    val raised = Color(0xFF1B1C1F)     // buttons, selected rows
    val high = Color(0xFF26282C)       // pressed, knob body
    val line = Color(0xFF2B2D31)
    val text = Color(0xFFF2F2F0)
    val text2 = Color(0xFFA4A6AA)
    val text3 = Color(0xFF6B6E73)
    val accent = Color(0xFFFF7A1A)
    val onAccent = Color(0xFF120A03)
    val ok = Color(0xFF3FD07F)         // in tune, in range: used for state, never decoration
    val warn = Color(0xFFF0B429)
    val bad = Color(0xFFFF4D3D)

    fun category(cat: String): Color = when (cat) {
        "nam", "amp" -> Color(0xFFE8463C)
        "cab" -> Color(0xFFC79A6B)
        "drive" -> Color(0xFFFFB020)
        "dynamics" -> Color(0xFF8FD14F)
        "eq" -> Color(0xFFB7B9BD)
        "modulation" -> Color(0xFFB57CFF)
        "delay" -> Color(0xFF3E9BFF)
        "reverb" -> Color(0xFF2FD3C7)
        "pitch" -> Color(0xFFFF6FB5)
        "split", "mixer" -> Color(0xFFE6E6E3)
        else -> Color(0xFF9EA2A8)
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
        "utility" -> Icons.Outlined.Tune
        "split" -> Icons.AutoMirrored.Outlined.CallSplit
        "mixer" -> Icons.Outlined.CallMerge
        else -> Icons.Outlined.GraphicEq
    }

    fun categoryName(cat: String): String = when (cat) {
        "nam" -> "Amp capture"
        "amp" -> "Amp"
        "cab" -> "Cab / IR"
        "drive" -> "Drive"
        "dynamics" -> "Dynamics"
        "eq" -> "EQ"
        "modulation" -> "Modulation"
        "delay" -> "Delay"
        "reverb" -> "Reverb"
        "pitch" -> "Pitch"
        "split" -> "Split"
        "mixer" -> "Lane mixer"
        else -> "Utility"
    }

    val categories = listOf("nam", "amp", "cab", "drive", "dynamics", "eq", "modulation", "delay", "reverb", "pitch", "utility")
}

/** Barlow Semi Condensed: a road-sign grotesque, narrow enough for long amp names, tabular figures for values. */
val Barlow = FontFamily(
    Font(R.font.barlow_sc_400, FontWeight.Normal),
    Font(R.font.barlow_sc_500, FontWeight.Medium),
    Font(R.font.barlow_sc_600, FontWeight.SemiBold),
    Font(R.font.barlow_sc_600_italic, FontWeight.SemiBold, FontStyle.Italic),
    Font(R.font.barlow_sc_700, FontWeight.Bold),
)

object T {
    private const val TNUM = "tnum"
    private val base = TextStyle(fontFamily = Barlow, color = C.text)
    /** Preset name on the Board and Gig screens. */
    val hero = base.copy(fontSize = 40.sp, lineHeight = 42.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.5).sp)
    val title = base.copy(fontSize = 28.sp, lineHeight = 32.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.3).sp)
    val heading = base.copy(fontSize = 19.sp, lineHeight = 24.sp, fontWeight = FontWeight.SemiBold)
    val body = base.copy(fontSize = 16.sp, lineHeight = 22.sp, fontWeight = FontWeight.Medium)
    val body2 = base.copy(fontSize = 15.sp, lineHeight = 21.sp, fontWeight = FontWeight.Normal, color = C.text2)
    val label = base.copy(fontSize = 14.sp, lineHeight = 18.sp, fontWeight = FontWeight.SemiBold, color = C.text2)
    val value = base.copy(fontSize = 15.sp, lineHeight = 18.sp, fontWeight = FontWeight.SemiBold, fontFeatureSettings = TNUM)
    val small = base.copy(fontSize = 13.sp, lineHeight = 17.sp, fontWeight = FontWeight.Medium, color = C.text3, fontFeatureSettings = TNUM)
    val button = base.copy(fontSize = 16.sp, lineHeight = 20.sp, fontWeight = FontWeight.SemiBold)
}

private val scheme = darkColorScheme(
    primary = C.accent, onPrimary = C.onAccent, secondary = C.accent, onSecondary = C.onAccent,
    background = C.bg, onBackground = C.text, surface = C.cell, onSurface = C.text,
    surfaceVariant = C.raised, onSurfaceVariant = C.text2, outline = C.line, outlineVariant = C.line,
    surfaceContainer = C.cell, surfaceContainerHigh = C.raised, surfaceContainerHighest = C.high,
    surfaceContainerLow = C.cell, surfaceContainerLowest = C.bg, error = C.bad,
    secondaryContainer = C.raised, onSecondaryContainer = C.text,
)

private val typography = Typography().let { t ->
    Typography(
        bodyLarge = t.bodyLarge.copy(fontFamily = Barlow), bodyMedium = t.bodyMedium.copy(fontFamily = Barlow),
        bodySmall = t.bodySmall.copy(fontFamily = Barlow), labelLarge = t.labelLarge.copy(fontFamily = Barlow),
        labelMedium = t.labelMedium.copy(fontFamily = Barlow), labelSmall = t.labelSmall.copy(fontFamily = Barlow),
        titleLarge = t.titleLarge.copy(fontFamily = Barlow), titleMedium = t.titleMedium.copy(fontFamily = Barlow),
        titleSmall = t.titleSmall.copy(fontFamily = Barlow), headlineSmall = t.headlineSmall.copy(fontFamily = Barlow),
    )
}

@Composable
fun PsoTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = scheme, typography = typography, content = content)
}
