package com.vku.chess

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import com.vku.chess.domain.ChessColors
import com.vku.chess.ui.ChessScreen

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(
                colorScheme = darkColorScheme(
                    background = ChessColors.BgDark,
                    surface = ChessColors.BgPanel,
                    primary = ChessColors.AccentGreen
                )
            ) {
                ChessScreen()
            }
        }
    }
}
