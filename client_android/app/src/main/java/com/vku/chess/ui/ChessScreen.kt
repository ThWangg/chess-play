package com.vku.chess.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.vku.chess.domain.ChessColors
import com.vku.chess.domain.GameMode

@Composable
fun ChessScreen(vm: ChessViewModel = viewModel()) {
    val state by vm.uiState.collectAsState()

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(ChessColors.BgDark)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(ChessColors.BgSidebar)
                .padding(horizontal = 10.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "CỜ VUA",
                color = ChessColors.AccentGreen,
                fontSize = 15.sp,
                fontWeight = FontWeight.Bold
            )
            Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                NavTabBtn("Chơi cờ", state.currentTab == 0) { vm.selectTab(0) }
                NavTabBtn("Hồ sơ", state.currentTab == 1) { vm.selectTab(1) }
                NavTabBtn("Log", state.showLogDialog) { vm.openLogDialog() }
                NavTabBtn(
                    text = if (state.userProfile != null) state.userProfile!!.username else "Đăng nhập",
                    selected = false,
                    accent = true
                ) {
                    if (state.userProfile != null) vm.selectTab(1) else vm.openAuthDialog()
                }
            }
        }

        when (state.currentTab) {
            0 -> PlayTab(state, vm)
            else -> ProfileTab(state, vm)
        }
    }

    if (state.showMenu) {
        GameMenuDialog(
            initialConfig = state.lastConfig,
            onDismiss = vm::closeMenu,
            onStart = vm::startFromConfig
        )
    }

    if (state.showAuthDialog) {
        AuthDialog(
            errorText = state.authError,
            onDismiss = vm::closeAuthDialog,
            onSubmit = vm::loginOrRegister
        )
    }

    if (state.showLogDialog) {
        val clipboard = LocalClipboardManager.current
        val logText = if (state.p2pLogs.isEmpty()) "Chưa có log kết nối P2P." else state.p2pLogs.joinToString("\n")
        AlertDialog(
            onDismissRequest = vm::closeLogDialog,
            containerColor = ChessColors.BgPanel,
            title = { Text("Log kết nối P2P", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold) },
            text = {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(320.dp)
                        .background(ChessColors.BgItem, RoundedCornerShape(6.dp))
                        .padding(8.dp)
                ) {
                    if (state.p2pLogs.isEmpty()) {
                        item {
                            Text("Chưa có log kết nối P2P.", color = ChessColors.TextMuted, fontSize = 11.sp, fontFamily = FontFamily.Monospace)
                        }
                    } else {
                        items(state.p2pLogs) { line ->
                            Text(line, color = ChessColors.AccentGreen, fontSize = 10.sp, fontFamily = FontFamily.Monospace)
                        }
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = { clipboard.setText(AnnotatedString(logText)) },
                    colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
                ) { Text("Sao chép", color = ChessColors.TextPrimary) }
            },
            dismissButton = {
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    TextButton(onClick = vm::clearLogs) { Text("Xóa", color = ChessColors.TextMuted) }
                    TextButton(onClick = vm::closeLogDialog) { Text("Đóng", color = ChessColors.TextMuted) }
                }
            }
        )
    }

    if (state.showDrawConfirm) {
        AlertDialog(
            onDismissRequest = { vm.respondDraw(false) },
            containerColor = ChessColors.BgPanel,
            title = { Text("Lời đề nghị hòa cờ", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold) },
            text = { Text("Đối thủ xin cầu hòa. Bạn đồng ý không?", color = ChessColors.TextPrimary) },
            confirmButton = {
                Button(
                    onClick = { vm.respondDraw(true) },
                    colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
                ) { Text("Đồng ý", color = ChessColors.TextPrimary) }
            },
            dismissButton = {
                TextButton(onClick = { vm.respondDraw(false) }) {
                    Text("Từ chối", color = ChessColors.TextMuted)
                }
            }
        )
    }

    if (state.showRematchConfirm) {
        AlertDialog(
            onDismissRequest = { vm.respondRematch(false) },
            containerColor = ChessColors.BgPanel,
            title = { Text("Đề nghị tái đấu", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold) },
            text = { Text("Đối thủ muốn chơi ván mới. Đồng ý?", color = ChessColors.TextPrimary) },
            confirmButton = {
                Button(
                    onClick = { vm.respondRematch(true) },
                    colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
                ) { Text("Chơi tiếp", color = ChessColors.TextPrimary) }
            },
            dismissButton = {
                TextButton(onClick = { vm.respondRematch(false) }) {
                    Text("Từ chối", color = ChessColors.TextMuted)
                }
            }
        )
    }

    state.gameOverMessage?.let { msg ->
        val isOnline = state.mode != GameMode.PVE
        AlertDialog(
            onDismissRequest = vm::dismissGameOver,
            containerColor = ChessColors.BgPanel,
            title = { Text("Kết thúc ván đấu", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold) },
            text = { Text(msg, color = ChessColors.TextPrimary, fontSize = 14.sp) },
            confirmButton = {
                Button(
                    onClick = { vm.restartCurrentOrRematch() },
                    colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
                ) {
                    Text(
                        text = if (isOnline) "Tái đấu" else "Chơi lại",
                        color = ChessColors.TextPrimary,
                        fontWeight = FontWeight.Bold
                    )
                }
            },
            dismissButton = {
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    TextButton(onClick = {
                        vm.dismissGameOver()
                        vm.openMenu()
                    }) { Text("Chế độ khác", color = ChessColors.TextMuted) }
                    TextButton(onClick = vm::dismissGameOver) {
                        Text("Đóng", color = ChessColors.TextMuted)
                    }
                }
            }
        )
    }
}

@Composable
private fun PlayTab(state: ChessUiState, vm: ChessViewModel) {
    val historyListState = rememberLazyListState()
    LaunchedEffect(state.moveRows.size) {
        if (state.moveRows.isNotEmpty()) {
            historyListState.animateScrollToItem(state.moveRows.lastIndex)
        }
    }

    val isOnline = state.mode != GameMode.PVE

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 10.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(ChessColors.BgPanel, RoundedCornerShape(8.dp))
                .padding(horizontal = 12.dp, vertical = 6.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text(
                    text = state.modeBadge,
                    color = ChessColors.TextMuted,
                    fontSize = 12.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f)
                )
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = state.turnText,
                    color = ChessColors.AccentGreen,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Bold
                )
            }
            if (state.statusText.isNotEmpty()) {
                Text(
                    text = state.statusText,
                    color = if (state.statusText.contains("Chiếu") || state.statusText.contains("Lỗi")) {
                        Color(0xFFE74C3C)
                    } else {
                        ChessColors.TextPrimary
                    },
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold
                )
            }
        }

        PlayerBarRow(state.topBar)

        ChessBoardView(
            fen = state.fen,
            flip = state.flip,
            allowedSide = state.allowedSide,
            lastMove = state.lastMove,
            onMoveAttempt = vm::onUserMove
        )

        PlayerBarRow(state.bottomBar)

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(ChessColors.BgPanel, RoundedCornerShape(6.dp))
                .padding(horizontal = 10.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text("Nước đi: ", color = ChessColors.TextMuted, fontSize = 11.sp, fontWeight = FontWeight.Bold)
            if (state.moveRows.isEmpty()) {
                Text("Chưa có", color = ChessColors.TextMuted, fontSize = 11.sp)
            } else {
                LazyRow(state = historyListState, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(state.moveRows) { row ->
                        val txt = if (row.black.isNotEmpty()) "${row.moveNumber}. ${row.white} ${row.black}"
                        else "${row.moveNumber}. ${row.white}"
                        Text(txt, color = ChessColors.TextPrimary, fontSize = 11.sp, fontFamily = FontFamily.Monospace)
                    }
                }
            }
        }

        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            ActionBtn("Ván mới", ChessColors.AccentGreen, Modifier.weight(1f)) { vm.openMenu() }
            ActionBtn("Lật bàn", ChessColors.ButtonNormal, Modifier.weight(1f)) { vm.flipBoard() }
            ActionBtn(
                text = if (state.isGameOver) "Chơi lại" else "Đầu hàng",
                bg = if (state.isGameOver) ChessColors.AccentGreen else ChessColors.Danger,
                modifier = Modifier.weight(1f)
            ) { vm.resign() }
        }

        if (isOnline) {
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                ActionBtn("Cầu hòa", ChessColors.ButtonNormal, Modifier.weight(1f), !state.isGameOver) {
                    vm.offerDraw()
                }
                ActionBtn("Nối lại P2P", ChessColors.ButtonNormal, Modifier.weight(1f)) {
                    vm.triggerIceRestart()
                }
            }
        }

        if (isOnline) {
            P2PChatStrip(
                messages = state.chatMessages,
                onSend = vm::sendP2PChat
            )
        }
    }
}

@Composable
private fun P2PChatStrip(
    messages: List<Pair<String, String>>,
    onSend: (String) -> Unit
) {
    var draft by remember { mutableStateOf("") }
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(ChessColors.BgPanel, RoundedCornerShape(6.dp))
            .padding(horizontal = 8.dp, vertical = 6.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
        val latest = messages.takeLast(2)
        if (latest.isEmpty()) {
            Text("Chat P2P: Chưa có tin nhắn", color = ChessColors.TextMuted, fontSize = 11.sp)
        } else {
            latest.forEach { (sender, text) ->
                Text(
                    text = "$sender: $text",
                    color = ChessColors.TextPrimary,
                    fontSize = 11.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
        }
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            OutlinedTextField(
                value = draft,
                onValueChange = { draft = it },
                placeholder = { Text("Nhắn trực tiếp P2P...", fontSize = 11.sp, color = ChessColors.TextMuted) },
                singleLine = true,
                modifier = Modifier.weight(1f),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedTextColor = ChessColors.TextPrimary,
                    unfocusedTextColor = ChessColors.TextPrimary,
                    focusedBorderColor = ChessColors.AccentGreen,
                    unfocusedBorderColor = ChessColors.ButtonBorder,
                    focusedContainerColor = ChessColors.BgDark,
                    unfocusedContainerColor = ChessColors.BgDark
                )
            )
            ActionBtn("Gửi", ChessColors.AccentGreen, Modifier.width(64.dp)) {
                if (draft.isNotBlank()) {
                    onSend(draft)
                    draft = ""
                }
            }
        }
    }
}

@Composable
private fun PlayerBarRow(bar: PlayerBarState) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(ChessColors.BgPanel, RoundedCornerShape(6.dp))
            .padding(horizontal = 10.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            text = bar.name,
            color = ChessColors.TextPrimary,
            fontSize = 13.sp,
            fontWeight = FontWeight.Bold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f)
        )
        if (bar.capturedSummary.isNotEmpty()) {
            Text(
                text = bar.capturedSummary,
                color = ChessColors.TextMuted,
                fontSize = 11.sp,
                fontFamily = FontFamily.Monospace
            )
        }
        // Box rieng cho Elo (giong box timer)
        Box(
            modifier = Modifier
                .background(ChessColors.BgItem, RoundedCornerShape(4.dp))
                .padding(horizontal = 8.dp, vertical = 3.dp)
        ) {
            Text(
                text = if (bar.elo != null) "Elo ${bar.elo}" else "Elo --",
                color = ChessColors.AccentGreen,
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold,
                fontFamily = FontFamily.Monospace
            )
        }
        val clkTxt = if (bar.secondsLeft == null) "--:--" else {
            val m = bar.secondsLeft / 60
            val s = bar.secondsLeft % 60
            "%02d:%02d".format(m, s)
        }
        val clkBg = if (bar.isActive) {
            if (bar.secondsLeft != null && bar.secondsLeft <= 20) ChessColors.Danger else Color.White
        } else ChessColors.BgItem
        val clkFg = if (bar.isActive && !(bar.secondsLeft != null && bar.secondsLeft <= 20)) Color(0xFF1E1E1E) else ChessColors.TextMuted

        Box(
            modifier = Modifier
                .background(clkBg, RoundedCornerShape(4.dp))
                .padding(horizontal = 8.dp, vertical = 3.dp)
        ) {
            Text(clkTxt, color = clkFg, fontSize = 12.sp, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace)
        }
    }
}

@Composable
private fun ProfileTab(state: ChessUiState, vm: ChessViewModel) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        val u = state.userProfile
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(ChessColors.BgPanel, RoundedCornerShape(8.dp))
                .padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            if (u != null) {
                Text("Tài khoản: ${u.username}", color = ChessColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                Text(
                    "Elo: ${u.elo}  |  Thắng: ${u.wins}  |  Hòa: ${u.draws}  |  Thua: ${u.losses}",
                    color = ChessColors.AccentGreen,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    ActionBtn("Làm mới", ChessColors.ButtonNormal, Modifier.weight(1f)) { vm.refreshProfile() }
                    ActionBtn("Đăng xuất", ChessColors.Danger, Modifier.weight(1f)) { vm.logout() }
                }
            } else {
                Text("Chế độ Khách", color = ChessColors.TextPrimary, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                Text("Đăng nhập hoặc đăng ký để lưu điểm Elo và lịch sử đấu trực tuyến.", color = ChessColors.TextMuted, fontSize = 12.sp)
                ActionBtn("Đăng nhập / Đăng ký", ChessColors.AccentGreen, Modifier.fillMaxWidth()) { vm.openAuthDialog() }
            }
        }

        Text("Lịch sử ván đấu", color = ChessColors.TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Bold)
        LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            items(state.profileGames) { g ->
                val res = when (g.winner) {
                    "white" -> "1 - 0"
                    "black" -> "0 - 1"
                    else -> "1/2 - 1/2"
                }
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(ChessColors.BgPanel, RoundedCornerShape(6.dp))
                        .padding(10.dp),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("${g.whitePlayer} vs ${g.blackPlayer}", color = ChessColors.TextPrimary, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                        Text("${g.termination} (${g.mode})", color = ChessColors.TextMuted, fontSize = 11.sp)
                    }
                    Text(res, color = ChessColors.AccentGreen, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}

@Composable
private fun AuthDialog(
    errorText: String,
    onDismiss: () -> Unit,
    onSubmit: (username: String, password: String, isRegister: Boolean) -> Unit
) {
    var user by remember { mutableStateOf("") }
    var pass by remember { mutableStateOf("") }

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
        title = { Text("Tài khoản - Cờ vua", color = ChessColors.TextPrimary, fontWeight = FontWeight.Bold) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(value = user, onValueChange = { user = it }, label = { Text("Tên đăng nhập") }, singleLine = true, colors = inputColors)
                OutlinedTextField(
                    value = pass,
                    onValueChange = { pass = it },
                    label = { Text("Mật khẩu") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    colors = inputColors
                )
                if (errorText.isNotEmpty()) {
                    Text(errorText, color = Color(0xFFE74C3C), fontSize = 12.sp)
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { onSubmit(user, pass, false) },
                colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
            ) { Text("Đăng nhập", color = ChessColors.TextPrimary) }
        },
        dismissButton = {
            Row {
                TextButton(onClick = { onSubmit(user, pass, true) }) {
                    Text("Đăng ký", color = ChessColors.TextPrimary)
                }
                TextButton(onClick = onDismiss) {
                    Text("Đóng", color = ChessColors.TextMuted)
                }
            }
        }
    )
}

@Composable
private fun NavTabBtn(text: String, selected: Boolean, accent: Boolean = false, onClick: () -> Unit) {
    val bg = when {
        accent -> ChessColors.AccentGreen
        selected -> ChessColors.ButtonNormal
        else -> Color.Transparent
    }
    Button(
        onClick = onClick,
        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
        modifier = Modifier.height(30.dp),
        shape = RoundedCornerShape(5.dp),
        colors = ButtonDefaults.buttonColors(containerColor = bg)
    ) {
        Text(text, color = ChessColors.TextPrimary, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
private fun ActionBtn(
    text: String,
    bg: Color,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    onClick: () -> Unit
) {
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = modifier.height(38.dp),
        shape = RoundedCornerShape(6.dp),
        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
        colors = ButtonDefaults.buttonColors(
            containerColor = bg,
            disabledContainerColor = ChessColors.ButtonNormal.copy(alpha = 0.45f)
        )
    ) {
        Text(text, color = ChessColors.TextPrimary, fontSize = 12.sp, fontWeight = FontWeight.Bold)
    }
}
