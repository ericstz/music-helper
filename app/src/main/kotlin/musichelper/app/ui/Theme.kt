package musichelper.app.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val Teal = Color(0xFF3FB6A8)
private val Amber = Color(0xFFF2A541)
private val Blue = Color(0xFF5B8DEF)

private val Dark = darkColorScheme(
    primary = Teal, onPrimary = Color(0xFF00201C),
    secondary = Amber, onSecondary = Color(0xFF2A1800),
    tertiary = Blue,
    background = Color(0xFF12151C), onBackground = Color(0xFFE3E6EC),
    surface = Color(0xFF181C25), onSurface = Color(0xFFE3E6EC),
    surfaceVariant = Color(0xFF232937), onSurfaceVariant = Color(0xFFB4BBC8),
    surfaceContainer = Color(0xFF1C212C),
    outline = Color(0xFF3A4252),
)

private val Light = lightColorScheme(
    primary = Color(0xFF0E7C70), onPrimary = Color.White,
    secondary = Color(0xFFB86E00), onSecondary = Color.White,
    tertiary = Color(0xFF2F5FC4),
    background = Color(0xFFF6F7F9), surface = Color.White,
    surfaceVariant = Color(0xFFE7EAF0), surfaceContainer = Color(0xFFEFF1F5),
    outline = Color(0xFFC3C8D2),
)

@Composable
fun MusicHelperTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (isSystemInDarkTheme()) Dark else Light, content = content)
}

/** Stable color per chord root, used to tint grid cells (like a highlighter, not a rainbow). */
fun chordTint(root: Int?): Color {
    if (root == null) return Color.Transparent
    val palette = listOf(
        0xFF3FB6A8, 0xFF5B8DEF, 0xFFF2A541, 0xFFE0607E, 0xFF8E7CF0, 0xFF66BB6A,
        0xFF4FC3F7, 0xFFFF8A65, 0xFFBA68C8, 0xFFD4C04A, 0xFF4DB6AC, 0xFF9CCC65,
    )
    // fifths order so neighbouring chords in a key get distinct colors
    return Color(palette[(root * 7) % 12])
}
