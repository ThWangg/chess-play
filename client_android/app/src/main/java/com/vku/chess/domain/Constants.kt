package com.vku.chess.domain

import androidx.compose.ui.graphics.Color

enum class GameMode {
    ONLINE_MATCH, // Nguoi vs Nguoi (Tim tran tu dong P2P)
    PVE,          // Nguoi vs May
    ONLINE_ROOM   // Tu tao ban dau (Phong rieng ban be P2P)
}

object AiLevel {
    const val BEGINNER = 1
    const val EASY = 2
    const val MEDIUM = 3
    const val HARD = 4
    const val EXPERT = 5

    val LABELS = listOf(
        BEGINNER to "Mới bắt đầu",
        EASY to "Dễ",
        MEDIUM to "Trung bình",
        HARD to "Khó",
        EXPERT to "Chuyên gia"
    )

    fun eloFor(level: Int): Int = when (level) {
        BEGINNER -> 400
        EASY -> 800
        MEDIUM -> 1200
        HARD -> 1600
        else -> 2000
    }

    fun depthFor(level: Int): Int = when (level) {
        BEGINNER -> 1
        EASY -> 2
        MEDIUM -> 3
        HARD -> 4
        else -> 4
    }
}

object TimeControl {
    val OPTIONS = listOf(
        0 to "Không giới hạn",
        600 to "10 phút",
        300 to "5 phút",
        180 to "3 phút"
    )
}

object ServerConfig {
    const val DEFAULT_URL = "https://chess-vku-signaling.onrender.com"
}

object ChessColors {
    val BgDark = Color(0xFF302E2B)
    val BgSidebar = Color(0xFF21201D)
    val BgPanel = Color(0xFF262421)
    val BgItem = Color(0xFF1E1D1A)
    val ButtonNormal = Color(0xFF3C3A37)
    val ButtonBorder = Color(0xFF4A4743)
    val AccentGreen = Color(0xFF81B64C)
    val AccentBlue = Color(0xFF2980B9)
    val TextPrimary = Color(0xFFE6E6E6)
    val TextMuted = Color(0xFFBABABA)
    val Danger = Color(0xFF922B21)

    // Board Tournament Green
    val SquareLight = Color(0xFFEEEED2)
    val SquareDark = Color(0xFF769656)
    val SelectHighlight = Color(0xB4F6F669)
    val LegalDot = Color(0x50000000)
    val CheckHighlight = Color(0xB4DC3232)
    val TraceFrom = Color(0x6EFFEB3B)
    val TraceTo = Color(0xA0CDDC39)
}
