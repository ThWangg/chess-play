package com.vku.chess.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.vku.chess.domain.ChessColors
import com.vku.chess.domain.GameMode

@Composable
fun ChessScreen(vm: ChessViewModel = viewModel()) {
    val state by vm.uiState.collectAsState()

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(ChessColors.BgDark)
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(ChessColors.BgSidebar)
                    .padding(horizontal = 8.dp, vertical = 7.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "CỜ VUA",
                    color = ChessColors.AccentGreen,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.Bold
                )
                Row(
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    NavTabBtn("Chơi cờ", state.currentTab == 0) { vm.selectTab(0) }
                    NavTabBtn("Người chơi", state.currentTab == 1) { vm.selectTab(1) }
                    if (state.userProfile != null) {
                        NavTabBtn("Hồ sơ", state.currentTab == 2) { vm.selectTab(2) }
                    }
                    NavTabBtn("Nhật ký", state.showLogDialog) { vm.openLogDialog() }
                    if (state.userProfile != null) {
                        UserAvatar(
                            avatarB64 = state.userProfile!!.avatarB64,
                            size = 28.dp,
                            modifier = Modifier.clickable { vm.selectTab(2) }
                        )
                    } else {
                        NavTabBtn("Đăng nhập", selected = false, accent = true) {
                            vm.openAuthDialog(initialTab = 0)
                        }
                    }
                }
            }

            when (state.currentTab) {
                0 -> PlayTab(state, vm)
                1 -> PlayersTab(state, vm)
                else -> if (state.userProfile != null) ProfileTab(state, vm) else PlayTab(state, vm)
            }
        }

        ToastBannerOverlay(state.toastMessage)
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
            initialTab = state.authInitialTab,
            errorText = state.authError,
            onDismiss = vm::closeAuthDialog,
            onSubmit = { u, p, isReg, disp -> vm.loginOrRegister(u, p, isReg, disp) }
        )
    }

    if (state.showLogoutConfirm) {
        AlertDialog(
            onDismissRequest = vm::cancelLogout,
            containerColor = ChessColors.BgPanel,
            title = { Text("Đăng xuất", color = Color.White, fontWeight = FontWeight.Bold) },
            text = { Text("Bạn muốn đăng xuất khỏi tài khoản hiện tại?", color = ChessColors.TextPrimary) },
            confirmButton = {
                Button(
                    onClick = vm::confirmLogout,
                    colors = ButtonDefaults.buttonColors(containerColor = ChessColors.Danger)
                ) { Text("Đăng xuất", color = Color.White, fontWeight = FontWeight.Bold) }
            },
            dismissButton = {
                TextButton(onClick = vm::cancelLogout) {
                    Text("Hủy", color = ChessColors.TextMuted)
                }
            }
        )
    }

    state.inspectedProfile?.let { (prof, games) ->
        PlayerProfileModal(
            profile = prof,
            games = games,
            onDismiss = vm::dismissInspectedProfile
        )
    }

    if (state.showLogDialog) {
        val clipboard = LocalClipboardManager.current
        val logText = if (state.p2pLogs.isEmpty()) "Chưa có nhật ký kết nối." else state.p2pLogs.joinToString("\n")
        AlertDialog(
            onDismissRequest = vm::closeLogDialog,
            containerColor = ChessColors.BgPanel,
            title = { Text("Nhật ký kết nối", color = Color.White, fontWeight = FontWeight.Bold) },
            text = {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(300.dp)
                        .background(ChessColors.BgItem, RoundedCornerShape(6.dp))
                        .padding(8.dp)
                ) {
                    if (state.p2pLogs.isEmpty()) {
                        item {
                            Text(
                                "Chưa có nhật ký kết nối.",
                                color = ChessColors.TextMuted,
                                fontSize = 11.sp,
                                fontFamily = FontFamily.Monospace
                            )
                        }
                    } else {
                        items(state.p2pLogs) { line ->
                            Text(
                                line,
                                color = ChessColors.AccentGreen,
                                fontSize = 10.sp,
                                fontFamily = FontFamily.Monospace
                            )
                        }
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        clipboard.setText(AnnotatedString(logText))
                        vm.showToast("Đã sao chép nhật ký")
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
                ) { Text("Sao chép", color = Color.White) }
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
            title = { Text("Lời đề nghị hòa cờ", color = Color.White, fontWeight = FontWeight.Bold) },
            text = { Text("Đối thủ xin cầu hòa. Bạn đồng ý không?", color = ChessColors.TextPrimary) },
            confirmButton = {
                Button(
                    onClick = { vm.respondDraw(true) },
                    colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
                ) { Text("Đồng ý", color = Color.White) }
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
            title = { Text("Đề nghị tái đấu", color = Color.White, fontWeight = FontWeight.Bold) },
            text = { Text("Đối thủ muốn chơi ván mới. Bạn đồng ý không?", color = ChessColors.TextPrimary) },
            confirmButton = {
                Button(
                    onClick = { vm.respondRematch(true) },
                    colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
                ) { Text("Chơi tiếp", color = Color.White) }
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
            title = { Text("Kết thúc ván đấu", color = Color.White, fontWeight = FontWeight.Bold) },
            text = { Text(msg, color = ChessColors.TextPrimary, fontSize = 14.sp) },
            confirmButton = {
                Button(
                    onClick = { vm.restartCurrentOrRematch() },
                    colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
                ) {
                    Text(
                        text = if (isOnline) "Tái đấu" else "Chơi lại",
                        color = Color.White,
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

        PlayerBarRow(
            bar = state.topBar,
            onProfileClick = {
                if (state.topBar.clickable) vm.inspectPlayer(state.topBar.username)
            }
        )

        ChessBoardView(
            fen = state.fen,
            flip = state.flip,
            allowedSide = state.allowedSide,
            lastMove = state.lastMove,
            onMoveAttempt = vm::onUserMove
        )

        PlayerBarRow(
            bar = state.bottomBar,
            onProfileClick = {
                if (state.bottomBar.clickable) vm.inspectPlayer(state.bottomBar.username)
            }
        )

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
                ActionBtn("Kết nối lại", ChessColors.ButtonNormal, Modifier.weight(1f)) {
                    vm.triggerIceRestart()
                }
            }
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
            Text("Trò chuyện: Chưa có tin nhắn", color = ChessColors.TextMuted, fontSize = 11.sp)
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
                placeholder = { Text("Nhập tin nhắn", fontSize = 11.sp, color = ChessColors.TextMuted) },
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
private fun PlayerBarRow(bar: PlayerBarState, onProfileClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(ChessColors.BgPanel, RoundedCornerShape(6.dp))
            .clickable(enabled = bar.clickable, onClick = onProfileClick)
            .padding(horizontal = 10.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        UserAvatar(avatarB64 = bar.avatarB64, isBot = bar.isBot, size = 30.dp)
        Text(
            text = bar.name,
            color = if (bar.clickable) Color.White else ChessColors.TextPrimary,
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
private fun PlayersTab(state: ChessUiState, vm: ChessViewModel) {
    var searchDraft by remember(state.playersSearch) { mutableStateOf(state.playersSearch) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "Danh sách người chơi",
                color = Color.White,
                fontSize = 16.sp,
                fontWeight = FontWeight.Bold
            )
            ActionBtn(
                text = if (state.isLoadingPlayers) "Đang tải..." else "Làm mới",
                bg = ChessColors.ButtonNormal,
                enabled = !state.isLoadingPlayers
            ) { vm.loadPlayers() }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            OutlinedTextField(
                value = searchDraft,
                onValueChange = { searchDraft = it },
                placeholder = { Text("Tìm theo tên hiển thị hoặc tài khoản", fontSize = 12.sp, color = ChessColors.TextMuted) },
                singleLine = true,
                modifier = Modifier.weight(1f),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedTextColor = Color.White,
                    unfocusedTextColor = Color.White,
                    focusedBorderColor = ChessColors.AccentGreen,
                    unfocusedBorderColor = ChessColors.ButtonBorder,
                    focusedContainerColor = ChessColors.BgPanel,
                    unfocusedContainerColor = ChessColors.BgPanel
                )
            )
            ActionBtn("Tìm", ChessColors.AccentGreen, Modifier.width(64.dp)) {
                vm.setPlayersSearch(searchDraft)
            }
        }

        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf(
                "elo" to "Elo cao nhất",
                "wins" to "Nhiều thắng nhất",
                "games" to "Tổng ván"
            ).forEach { (key, label) ->
                val active = state.playersSort == key
                ActionBtn(
                    text = label,
                    bg = if (active) ChessColors.AccentGreen else ChessColors.BgPanel,
                    modifier = Modifier.weight(1f)
                ) { vm.setPlayersSort(key) }
            }
        }

        if (state.playersError.isNotBlank()) {
            Text(
                text = state.playersError,
                color = Color(0xFFF1948A),
                fontSize = 12.sp,
                modifier = Modifier
                    .fillMaxWidth()
                    .background(Color(0xFF3D1E1C), RoundedCornerShape(6.dp))
                    .padding(10.dp)
            )
        }

        val startRank = (state.playersPage - 1) * 50 + 1
        LazyColumn(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            itemsIndexed(state.playersList, key = { _, p -> p.username }) { idx, p ->
                val tot = p.wins + p.draws + p.losses
                val wr = if (tot > 0) "%.0f%%".format(p.wins * 100.0 / tot) else "0%"
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(ChessColors.BgPanel, RoundedCornerShape(8.dp))
                        .clickable { vm.inspectPlayer(p.username) }
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Text(
                        text = "${startRank + idx}",
                        color = ChessColors.TextMuted,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.width(28.dp)
                    )
                    UserAvatar(avatarB64 = p.avatarB64, size = 34.dp)
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = p.displayName.ifBlank { p.username },
                            color = Color.White,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Bold,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        Text(
                            text = "${p.username} - ${p.wins} thắng ${p.draws} hòa ${p.losses} thua - $wr",
                            color = ChessColors.TextMuted,
                            fontSize = 11.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Box(
                        modifier = Modifier
                            .background(ChessColors.BgItem, RoundedCornerShape(5.dp))
                            .padding(horizontal = 8.dp, vertical = 4.dp)
                    ) {
                        Text(
                            text = "Elo ${p.elo}",
                            color = ChessColors.AccentGreen,
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold,
                            fontFamily = FontFamily.Monospace
                        )
                    }
                }
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            ActionBtn("Trang trước", ChessColors.ButtonNormal, enabled = state.playersPage > 1) {
                vm.prevPlayersPage()
            }
            Text(
                text = "Trang ${state.playersPage} / ${state.playersTotalPages} - ${state.playersTotal} người",
                color = ChessColors.TextMuted,
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold
            )
            ActionBtn("Trang sau", ChessColors.ButtonNormal, enabled = state.playersPage < state.playersTotalPages) {
                vm.nextPlayersPage()
            }
        }
    }
}

@Composable
private fun ProfileTab(state: ChessUiState, vm: ChessViewModel) {
    val u = state.userProfile ?: return
    val context = LocalContext.current

    var displayName by remember(u.username, u.displayName) { mutableStateOf(u.displayName) }
    var bio by remember(u.username, u.bio) { mutableStateOf(u.bio) }
    var pendingAvatar by remember(u.username, u.avatarB64) { mutableStateOf<String?>(null) }

    val imagePicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            val encoded = encodeUriToAvatarBase64(context, uri, targetSize = 128)
            if (encoded.isNotEmpty()) {
                pendingAvatar = encoded
            } else {
                vm.showToast("Không thể đọc tệp ảnh đã chọn")
            }
        }
    }

    val inputColors = OutlinedTextFieldDefaults.colors(
        focusedTextColor = Color.White,
        unfocusedTextColor = Color.White,
        focusedBorderColor = ChessColors.AccentGreen,
        unfocusedBorderColor = ChessColors.ButtonBorder,
        focusedContainerColor = ChessColors.BgDark,
        unfocusedContainerColor = ChessColors.BgDark
    )

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(ChessColors.BgPanel, RoundedCornerShape(8.dp))
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    UserAvatar(avatarB64 = pendingAvatar ?: u.avatarB64, size = 62.dp)
                    Button(
                        onClick = { imagePicker.launch("image/*") },
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
                        modifier = Modifier.height(28.dp),
                        shape = RoundedCornerShape(5.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = ChessColors.ButtonNormal)
                    ) {
                        Text("Đổi ảnh", color = Color.White, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    }
                }
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(
                        text = "Tài khoản: ${u.username}",
                        color = ChessColors.TextMuted,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold
                    )
                    OutlinedTextField(
                        value = displayName,
                        onValueChange = { displayName = it },
                        placeholder = { Text("Tên hiển thị", fontSize = 12.sp, color = ChessColors.TextMuted) },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                        colors = inputColors
                    )
                    OutlinedTextField(
                        value = bio,
                        onValueChange = { bio = it },
                        placeholder = { Text("Giới thiệu ngắn", fontSize = 12.sp, color = ChessColors.TextMuted) },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                        colors = inputColors
                    )
                }
            }

            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                ProfileStatBox("Elo", u.elo.toString(), ChessColors.AccentGreen, Modifier.weight(1f))
                ProfileStatBox("Thắng", u.wins.toString(), Color.White, Modifier.weight(1f))
                ProfileStatBox("Hòa", u.draws.toString(), ChessColors.TextMuted, Modifier.weight(1f))
                ProfileStatBox("Thua", u.losses.toString(), Color(0xFFE74C3C), Modifier.weight(1f))
            }

            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                ActionBtn("Lưu hồ sơ", ChessColors.AccentGreen, Modifier.weight(1f)) {
                    vm.updateMyProfile(displayName, bio, pendingAvatar)
                    pendingAvatar = null
                }
                ActionBtn(
                    text = if (state.isLoadingProfile) "Đang tải..." else "Làm mới",
                    bg = ChessColors.ButtonNormal,
                    modifier = Modifier.weight(1f),
                    enabled = !state.isLoadingProfile
                ) { vm.refreshProfile() }
                ActionBtn("Đăng xuất", ChessColors.Danger, Modifier.weight(1f)) {
                    vm.requestLogout()
                }
            }
        }

        Text("Lịch sử ván đấu", color = Color.White, fontSize = 14.sp, fontWeight = FontWeight.Bold)
        LazyColumn(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            items(state.profileGames) { g ->
                val res = when (g.winner) {
                    "white" -> "Trắng thắng"
                    "black" -> "Đen thắng"
                    else -> "Hòa"
                }
                val opp = if (g.whitePlayer == u.username) g.blackPlayer else g.whitePlayer
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(ChessColors.BgPanel, RoundedCornerShape(6.dp))
                        .clickable { if (opp.isNotBlank()) vm.inspectPlayer(opp) }
                        .padding(10.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            "${g.whitePlayer} đấu ${g.blackPlayer}",
                            color = Color.White,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        Text(
                            "${formatTerminationVi(g.termination)} - ${formatModeVi(g.mode)}",
                            color = ChessColors.TextMuted,
                            fontSize = 11.sp
                        )
                    }
                    Text(res, color = ChessColors.AccentGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}

@Composable
private fun ProfileStatBox(label: String, value: String, color: Color, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .background(ChessColors.BgItem, RoundedCornerShape(6.dp))
            .padding(vertical = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(value, color = color, fontSize = 14.sp, fontWeight = FontWeight.Bold)
        Text(label, color = ChessColors.TextMuted, fontSize = 10.sp)
    }
}

@Composable
private fun AuthDialog(
    initialTab: Int,
    errorText: String,
    onDismiss: () -> Unit,
    onSubmit: (username: String, password: String, isRegister: Boolean, displayName: String) -> Unit
) {
    var tab by remember(initialTab) { mutableIntStateOf(initialTab) }
    var username by remember { mutableStateOf("") }
    var displayName by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var confirmPass by remember { mutableStateOf("") }
    var showPass by remember { mutableStateOf(false) }
    var showPass2 by remember { mutableStateOf(false) }
    var localErr by remember { mutableStateOf("") }

    val inputColors = OutlinedTextFieldDefaults.colors(
        focusedTextColor = Color.White,
        unfocusedTextColor = Color.White,
        focusedBorderColor = ChessColors.AccentGreen,
        unfocusedBorderColor = ChessColors.ButtonBorder,
        focusedContainerColor = ChessColors.BgDark,
        unfocusedContainerColor = ChessColors.BgDark
    )

    val displayedErr = localErr.ifBlank { errorText }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = ChessColors.BgPanel,
        title = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    "Tài khoản Cờ vua",
                    color = Color.White,
                    fontSize = 16.sp,
                    fontWeight = FontWeight.Bold
                )
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(ChessColors.BgItem, RoundedCornerShape(6.dp))
                        .padding(3.dp),
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Button(
                        onClick = { tab = 0; localErr = "" },
                        modifier = Modifier.weight(1f).height(34.dp),
                        shape = RoundedCornerShape(5.dp),
                        contentPadding = PaddingValues(0.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = if (tab == 0) ChessColors.AccentGreen else Color.Transparent
                        )
                    ) { Text("Đăng nhập", color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Bold) }

                    Button(
                        onClick = { tab = 1; localErr = "" },
                        modifier = Modifier.weight(1f).height(34.dp),
                        shape = RoundedCornerShape(5.dp),
                        contentPadding = PaddingValues(0.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = if (tab == 1) ChessColors.AccentGreen else Color.Transparent
                        )
                    ) { Text("Đăng ký", color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Bold) }
                }
            }
        },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedTextField(
                    value = username,
                    onValueChange = { username = it; localErr = "" },
                    label = { Text("Tên đăng nhập") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    colors = inputColors
                )
                if (tab == 1) {
                    OutlinedTextField(
                        value = displayName,
                        onValueChange = { displayName = it },
                        label = { Text("Tên hiển thị") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                        colors = inputColors
                    )
                }
                OutlinedTextField(
                    value = password,
                    onValueChange = { password = it; localErr = "" },
                    label = { Text("Mật khẩu") },
                    singleLine = true,
                    visualTransformation = if (showPass) VisualTransformation.None else PasswordVisualTransformation(),
                    trailingIcon = {
                        IconButton(onClick = { showPass = !showPass }) {
                            EyeVectorIcon(isOpen = showPass)
                        }
                    },
                    modifier = Modifier.fillMaxWidth(),
                    colors = inputColors
                )
                if (tab == 1) {
                    OutlinedTextField(
                        value = confirmPass,
                        onValueChange = { confirmPass = it; localErr = "" },
                        label = { Text("Xác nhận mật khẩu") },
                        singleLine = true,
                        visualTransformation = if (showPass2) VisualTransformation.None else PasswordVisualTransformation(),
                        trailingIcon = {
                            IconButton(onClick = { showPass2 = !showPass2 }) {
                                EyeVectorIcon(isOpen = showPass2)
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                        colors = inputColors
                    )
                }
                if (displayedErr.isNotBlank()) {
                    Text(
                        text = displayedErr,
                        color = Color(0xFFF1948A),
                        fontSize = 12.sp,
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(Color(0xFF3D1E1C), RoundedCornerShape(6.dp))
                            .padding(8.dp)
                    )
                }
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    val u = username.trim()
                    if (tab == 0) {
                        if (u.isEmpty() || password.isEmpty()) {
                            localErr = "Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu."
                        } else {
                            onSubmit(u, password, false, "")
                        }
                    } else {
                        when {
                            u.length < 3 -> localErr = "Tên đăng nhập cần ít nhất 3 ký tự."
                            password.length < 4 -> localErr = "Mật khẩu cần ít nhất 4 ký tự."
                            password != confirmPass -> localErr = "Mật khẩu xác nhận không trùng khớp."
                            else -> onSubmit(u, password, true, displayName.trim())
                        }
                    }
                },
                colors = ButtonDefaults.buttonColors(containerColor = ChessColors.AccentGreen)
            ) {
                Text(
                    text = if (tab == 0) "Đăng nhập" else "Tạo tài khoản",
                    color = Color.White,
                    fontWeight = FontWeight.Bold
                )
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Đóng", color = ChessColors.TextMuted)
            }
        }
    )
}

@Composable
private fun NavTabBtn(text: String, selected: Boolean, accent: Boolean = false, onClick: () -> Unit) {
    val bg = when {
        accent -> ChessColors.AccentGreen
        selected -> ChessColors.BgDark
        else -> Color.Transparent
    }
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Button(
            onClick = onClick,
            contentPadding = PaddingValues(horizontal = 7.dp, vertical = 2.dp),
            modifier = Modifier.height(28.dp),
            shape = RoundedCornerShape(5.dp),
            colors = ButtonDefaults.buttonColors(containerColor = bg)
        ) {
            Text(
                text = text,
                color = if (selected || accent) Color.White else ChessColors.TextMuted,
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold
            )
        }
        if (selected && !accent) {
            Box(
                modifier = Modifier
                    .width(24.dp)
                    .height(2.dp)
                    .background(ChessColors.AccentGreen, RoundedCornerShape(1.dp))
            )
        }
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
        modifier = modifier.height(36.dp),
        shape = RoundedCornerShape(6.dp),
        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
        colors = ButtonDefaults.buttonColors(
            containerColor = bg,
            disabledContainerColor = ChessColors.ButtonNormal.copy(alpha = 0.45f)
        )
    ) {
        Text(text, color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Bold, maxLines = 1)
    }
}
