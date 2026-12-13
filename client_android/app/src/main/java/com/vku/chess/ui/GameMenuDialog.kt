package com.vku.chess.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.RadioButton
import androidx.compose.material3.RadioButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.github.bhlangonijr.chesslib.Side
import com.vku.chess.domain.AiLevel
import com.vku.chess.domain.ChessColors
import com.vku.chess.domain.GameMode
import com.vku.chess.domain.TimeControl

data class GameConfig(
    val mode: GameMode = GameMode.ONLINE_MATCH,
    val aiLevel: Int = AiLevel.MEDIUM,
    val humanSide: Side = Side.WHITE,
    val timeSeconds: Int = 600,
    val playerName: String = "AndroidPlayer",
    val roomAction: String = "create", // "create" | "join"
    val roomCode: String = ""
)

@Composable
fun GameMenuDialog(
    initialConfig: GameConfig,
    onDismiss: () -> Unit,
    onStart: (GameConfig) -> Unit
) {
    var mode by remember { mutableStateOf(initialConfig.mode) }
    var aiLevel by remember { mutableIntStateOf(initialConfig.aiLevel) }
    var humanSide by remember { mutableStateOf(initialConfig.humanSide) }
    var timeSeconds by remember { mutableIntStateOf(initialConfig.timeSeconds) }
    var roomAction by remember { mutableStateOf(initialConfig.roomAction) }
    var roomCode by remember { mutableStateOf(initialConfig.roomCode) }

    val inputColors = OutlinedTextFieldDefaults.colors(
        focusedTextColor = ChessColors.TextPrimary,
        unfocusedTextColor = ChessColors.TextPrimary,
        focusedBorderColor = ChessColors.AccentGreen,
        unfocusedBorderColor = ChessColors.ButtonBorder,
        focusedContainerColor = ChessColors.BgDark,
        unfocusedContainerColor = ChessColors.BgDark
    )

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = ChessColors.BgPanel,
        titleContentColor = ChessColors.TextPrimary,
        title = {
            Text(
                text = "Chọn Chế Độ Chơi",
                fontSize = 18.sp,
                fontWeight = FontWeight.Bold
            )
        },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Text("Chế độ:", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold, fontSize = 13.sp)

                ModeRadioItem("Người vs Người (Tìm trận tự động)", mode == GameMode.ONLINE_MATCH, Modifier.fillMaxWidth()) {
                    mode = GameMode.ONLINE_MATCH
                }
                ModeRadioItem("Người vs Máy", mode == GameMode.PVE, Modifier.fillMaxWidth()) {
                    mode = GameMode.PVE
                }
                ModeRadioItem("Tự tạo bàn đấu (Chơi với bạn bè)", mode == GameMode.ONLINE_ROOM, Modifier.fillMaxWidth()) {
                    mode = GameMode.ONLINE_ROOM
                }

                HorizontalDivider(color = ChessColors.ButtonNormal)
                Text("Thời gian mỗi bên:", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                TimeControl.OPTIONS.chunked(2).forEach { pair ->
                    Row(modifier = Modifier.fillMaxWidth()) {
                        pair.forEach { (sec, label) ->
                            ModeRadioItem(label, timeSeconds == sec, Modifier.weight(1f)) {
                                timeSeconds = sec
                            }
                        }
                    }
                }

                HorizontalDivider(color = ChessColors.ButtonNormal)

                when (mode) {
                    GameMode.ONLINE_MATCH -> {
                        Text(
                            text = "Hệ thống tự tìm đối thủ ngẫu nhiên và ghép nối trực tiếp P2P.",
                            color = ChessColors.TextMuted,
                            fontSize = 13.sp
                        )
                    }

                    GameMode.PVE -> {
                        Text("Cấp độ AI:", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                        AiLevel.LABELS.forEach { (lvl, label) ->
                            ModeRadioItem(label, aiLevel == lvl, Modifier.fillMaxWidth()) {
                                aiLevel = lvl
                            }
                        }
                        Spacer(modifier = Modifier.height(2.dp))
                        Text("Cầm quân:", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                        Row(modifier = Modifier.fillMaxWidth()) {
                            ModeRadioItem("Trắng (đi trước)", humanSide == Side.WHITE, Modifier.weight(1f)) {
                                humanSide = Side.WHITE
                            }
                            ModeRadioItem("Đen", humanSide == Side.BLACK, Modifier.weight(1f)) {
                                humanSide = Side.BLACK
                            }
                        }
                    }

                    GameMode.ONLINE_ROOM -> {
                        Text("Tùy chọn bàn đấu:", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold, fontSize = 12.sp)
                        ModeRadioItem("Tạo phòng mới (lấy mã 6 ký tự)", roomAction == "create", Modifier.fillMaxWidth()) {
                            roomAction = "create"
                        }
                        ModeRadioItem("Nhập mã phòng của bạn bè", roomAction == "join", Modifier.fillMaxWidth()) {
                            roomAction = "join"
                        }
                        if (roomAction == "join") {
                            OutlinedTextField(
                                value = roomCode,
                                onValueChange = { roomCode = it.uppercase().take(8) },
                                placeholder = { Text("Nhập mã phòng (VD: A1B2C3)", color = ChessColors.TextMuted) },
                                singleLine = true,
                                colors = inputColors,
                                modifier = Modifier.fillMaxWidth()
                            )
                        }
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    onStart(
                        GameConfig(
                            mode = mode,
                            aiLevel = aiLevel,
                            humanSide = humanSide,
                            timeSeconds = timeSeconds,
                            playerName = initialConfig.playerName,
                            roomAction = roomAction,
                            roomCode = roomCode
                        )
                    )
                },
                shape = RoundedCornerShape(6.dp),
                colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
            ) {
                Text("Bắt đầu", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Hủy", color = ChessColors.TextMuted)
            }
        }
    )
}

@Composable
private fun ModeRadioItem(
    label: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    Row(
        modifier = modifier
            .clickable(onClick = onClick)
            .padding(vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        RadioButton(
            selected = selected,
            onClick = onClick,
            colors = RadioButtonDefaults.colors(
                selectedColor = ChessColors.AccentGreen,
                unselectedColor = ChessColors.TextMuted
            )
        )
        Text(
            text = label,
            color = ChessColors.TextPrimary,
            fontSize = 13.sp
        )
    }
}
