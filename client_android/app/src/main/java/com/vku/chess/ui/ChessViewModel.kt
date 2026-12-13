package com.vku.chess.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import com.vku.chess.domain.AiLevel
import com.vku.chess.domain.ChessAi
import com.vku.chess.domain.GameMode
import com.vku.chess.domain.ServerConfig
import com.vku.chess.network.AuthApi
import com.vku.chess.network.GameRecord
import com.vku.chess.network.PureP2PManager
import com.vku.chess.network.UserProfile
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class MoveRow(
    val moveNumber: Int,
    val white: String,
    val black: String = ""
)

data class PlayerBarState(
    val name: String,
    val elo: Int? = null,
    val capturedSummary: String = "",
    val secondsLeft: Int? = null,
    val isActive: Boolean = false
)

data class ChessUiState(
    val fen: String = Board().fen,
    val mode: GameMode = GameMode.PVE,
    val flip: Boolean = false,
    val allowedSide: Side? = Side.WHITE,
    val lastMove: Move? = null,
    val turnText: String = "Lượt: Trắng",
    val statusText: String = "",
    val modeBadge: String = "Người vs Máy | Trung bình (Elo ~1200)",
    val moveRows: List<MoveRow> = emptyList(),
    val chatMessages: List<Pair<String, String>> = emptyList(),
    val p2pLogs: List<String> = emptyList(),
    val showLogDialog: Boolean = false,
    val gameOverMessage: String? = null,
    val isGameOver: Boolean = false,
    val isAiThinking: Boolean = false,
    val showMenu: Boolean = false,
    val showAuthDialog: Boolean = false,
    val showDrawConfirm: Boolean = false,
    val showRematchConfirm: Boolean = false,
    val currentTab: Int = 0, // 0 = Board, 1 = Profile
    val lastConfig: GameConfig = GameConfig(mode = GameMode.PVE),
    val userProfile: UserProfile? = null,
    val authError: String = "",
    val profileGames: List<GameRecord> = emptyList(),
    val topBar: PlayerBarState = PlayerBarState("Bot (Trung bình)"),
    val bottomBar: PlayerBarState = PlayerBarState("Bạn")
)

class ChessViewModel(application: Application) : AndroidViewModel(application) {

    private var board = Board()
    private val moveStack = mutableListOf<Move>()
    private val sanHistory = mutableListOf<String>()

    private var currentMode = GameMode.PVE
    private var aiLevel = AiLevel.MEDIUM
    private var humanSide = Side.WHITE

    private var onlineMySide: Side = Side.WHITE
    private var onlineOpponentName: String = "Đối thủ"
    private var onlineRoomCode: String = ""
    private var onlineP2PReady = false
    private var onlineGameActive = false

    private var timeLimitSec = 600
    private var whiteSec = 600
    private var blackSec = 600
    private var clockJob: Job? = null

    private val _uiState = MutableStateFlow(ChessUiState())
    val uiState: StateFlow<ChessUiState> = _uiState.asStateFlow()

    private fun isOnlineMode(mode: GameMode = currentMode): Boolean =
        mode == GameMode.ONLINE_MATCH || mode == GameMode.ONLINE_ROOM

    private val p2pManager: PureP2PManager = PureP2PManager(
        context = application.applicationContext,
        onRoomCreated = { code ->
            viewModelScope.launch(Dispatchers.Main) {
                onlineRoomCode = code
                _uiState.update {
                    it.copy(
                        modeBadge = "Phòng bạn bè: $code",
                        statusText = "Mã phòng: $code - Gửi mã này cho bạn bè để vào bàn."
                    )
                }
            }
        },
        onQueueWaiting = { msg ->
            viewModelScope.launch(Dispatchers.Main) {
                _uiState.update { it.copy(statusText = msg) }
            }
        },
        onMatchFound = { roomCode, colorStr, opponent ->
            viewModelScope.launch(Dispatchers.Main) {
                onlineRoomCode = roomCode
                onlineOpponentName = opponent
                onlineMySide = if (colorStr == "white") Side.WHITE else Side.BLACK
                onlineP2PReady = false
                onlineGameActive = true
                resetBoardInternal()
                val sideLabel = if (onlineMySide == Side.WHITE) "Trắng" else "Đen"
                _uiState.update {
                    it.copy(
                        fen = board.fen,
                        flip = (onlineMySide == Side.BLACK),
                        allowedSide = null,
                        lastMove = null,
                        moveRows = emptyList(),
                        chatMessages = emptyList(),
                        gameOverMessage = null,
                        isGameOver = false,
                        modeBadge = "Online P2P | Phòng $roomCode | Bạn: $sideLabel vs $opponent",
                        statusText = "Đã ghép trận. Đang thiết lập kênh WebRTC P2P..."
                    )
                }
                refreshBarsAndStatus()
            }
        },
        onP2PReady = {
            viewModelScope.launch(Dispatchers.Main) {
                onlineP2PReady = true
                _uiState.update {
                    it.copy(
                        allowedSide = onlineMySide,
                        statusText = "Kênh P2P thuần đã sẵn sàng (WebRTC DataChannel)"
                    )
                }
                startClockIfNeeded()
                refreshBarsAndStatus()
            }
        },
        onLatencyUpdated = { rttMs ->
            viewModelScope.launch(Dispatchers.Main) {
                _uiState.update {
                    it.copy(modeBadge = "Online P2P | Phòng $onlineRoomCode | RTT: $rttMs ms")
                }
            }
        },
        onOpponentMove = { uci, seq, expectedFen ->
            viewModelScope.launch(Dispatchers.Main) { applyRemoteMove(uci, seq, expectedFen) }
        },
        onChatReceived = { sender, text ->
            viewModelScope.launch(Dispatchers.Main) {
                _uiState.update { it.copy(chatMessages = it.chatMessages + (sender to text)) }
            }
        },
        onSyncRequested = {
            viewModelScope.launch(Dispatchers.Main) {
                val ucis = moveStack.map { it.toString() }
                p2pManager.sendSyncState(ucis, board.fen, ucis.size)
            }
        },
        onSyncStateReceived = { moves, fen, seq ->
            viewModelScope.launch(Dispatchers.Main) { applySyncState(moves, fen, seq) }
        },
        onReconnecting = { msg ->
            viewModelScope.launch(Dispatchers.Main) {
                _uiState.update { it.copy(statusText = msg) }
            }
        },
        onOpponentResigned = {
            viewModelScope.launch(Dispatchers.Main) {
                finishGame(
                    winner = if (onlineMySide == Side.WHITE) "white" else "black",
                    termination = "Resign",
                    dialogMsg = "Đối thủ ($onlineOpponentName) đã đầu hàng. Bạn thắng."
                )
            }
        },
        onDrawOffered = {
            viewModelScope.launch(Dispatchers.Main) {
                if (onlineGameActive && !_uiState.value.isGameOver) {
                    _uiState.update { it.copy(showDrawConfirm = true) }
                }
            }
        },
        onDrawAccepted = {
            viewModelScope.launch(Dispatchers.Main) {
                finishGame("draw", "Draw by agreement", "Hai bên đã đồng ý hòa cờ.")
            }
        },
        onDrawDeclined = {
            viewModelScope.launch(Dispatchers.Main) {
                _uiState.update { it.copy(statusText = "Đối thủ đã từ chối cầu hòa.") }
            }
        },
        onRematchOffered = {
            viewModelScope.launch(Dispatchers.Main) {
                _uiState.update { it.copy(showRematchConfirm = true) }
            }
        },
        onRematchAccepted = {
            viewModelScope.launch(Dispatchers.Main) { resetOnlineRematch() }
        },
        onOpponentLeft = { reason ->
            viewModelScope.launch(Dispatchers.Main) {
                onlineGameActive = false
                clockJob?.cancel()
                _uiState.update { it.copy(allowedSide = null, isGameOver = true, statusText = reason) }
            }
        },
        onError = { msg ->
            viewModelScope.launch(Dispatchers.Main) {
                _uiState.update { it.copy(statusText = msg) }
            }
        },
        onLog = { line ->
            viewModelScope.launch(Dispatchers.Main) {
                _uiState.update { st ->
                    val next = (st.p2pLogs + line).takeLast(300)
                    st.copy(p2pLogs = next)
                }
            }
        }
    )

    init {
        refreshBarsAndStatus()
    }

    fun selectTab(tab: Int) {
        _uiState.update { it.copy(currentTab = tab) }
        if (tab == 1) refreshProfile()
    }

    fun openMenu() = _uiState.update { it.copy(showMenu = true) }
    fun closeMenu() = _uiState.update { it.copy(showMenu = false) }
    fun openLogDialog() = _uiState.update { it.copy(showLogDialog = true) }
    fun closeLogDialog() = _uiState.update { it.copy(showLogDialog = false) }
    fun clearLogs() = _uiState.update { it.copy(p2pLogs = emptyList()) }
    fun openAuthDialog() = _uiState.update { it.copy(showAuthDialog = true, authError = "") }
    fun closeAuthDialog() = _uiState.update { it.copy(showAuthDialog = false, authError = "") }
    fun dismissGameOver() = _uiState.update { it.copy(gameOverMessage = null) }

    fun logout() {
        _uiState.update {
            it.copy(
                userProfile = null,
                lastConfig = it.lastConfig.copy(playerName = "AndroidPlayer"),
                profileGames = emptyList()
            )
        }
        refreshBarsAndStatus()
    }

    fun loginOrRegister(username: String, password: String, isRegister: Boolean) {
        viewModelScope.launch {
            val (user, err) = if (isRegister) {
                AuthApi.register(ServerConfig.DEFAULT_URL, username, password)
            } else {
                AuthApi.login(ServerConfig.DEFAULT_URL, username, password)
            }
            if (user == null) {
                _uiState.update { it.copy(authError = err) }
            } else {
                _uiState.update {
                    it.copy(
                        userProfile = user,
                        showAuthDialog = false,
                        authError = "",
                        lastConfig = it.lastConfig.copy(playerName = user.username)
                    )
                }
                refreshBarsAndStatus()
                refreshProfile()
            }
        }
    }

    fun refreshProfile() {
        val uname = _uiState.value.userProfile?.username ?: return
        viewModelScope.launch {
            val (u, games, _) = AuthApi.fetchProfile(ServerConfig.DEFAULT_URL, uname)
            _uiState.update { it.copy(userProfile = u ?: it.userProfile, profileGames = games) }
        }
    }

    fun flipBoard() {
        _uiState.update { it.copy(flip = !it.flip) }
        refreshBarsAndStatus()
    }

    private fun resetBoardInternal() {
        board = Board()
        moveStack.clear()
        sanHistory.clear()
        whiteSec = timeLimitSec
        blackSec = timeLimitSec
    }

    fun startFromConfig(config: GameConfig) {
        p2pManager.disconnect()
        clockJob?.cancel()
        onlineP2PReady = false
        onlineGameActive = false

        currentMode = config.mode
        aiLevel = config.aiLevel
        humanSide = config.humanSide
        timeLimitSec = config.timeSeconds
        resetBoardInternal()

        val activePlayerName = _uiState.value.userProfile?.username ?: config.playerName

        when (config.mode) {
            GameMode.PVE -> {
                val lvlName = AiLevel.LABELS.firstOrNull { it.first == aiLevel }?.second ?: ""
                _uiState.update {
                    it.copy(
                        showMenu = false,
                        currentTab = 0,
                        lastConfig = config,
                        mode = GameMode.PVE,
                        fen = board.fen,
                        flip = (humanSide == Side.BLACK),
                        allowedSide = humanSide,
                        lastMove = null,
                        moveRows = emptyList(),
                        chatMessages = emptyList(),
                        gameOverMessage = null,
                        isGameOver = false,
                        isAiThinking = false,
                        modeBadge = "Người vs Máy | $lvlName"
                    )
                }
                startClockIfNeeded()
                refreshBarsAndStatus()
                if (board.sideToMove != humanSide) triggerAiMove()
            }

            GameMode.ONLINE_MATCH, GameMode.ONLINE_ROOM -> {
                val action = if (config.mode == GameMode.ONLINE_MATCH) "quick" else config.roomAction
                val waitMsg = if (action == "quick") "Đang tìm đối thủ ngẫu nhiên..." else "Đang kết nối..."
                _uiState.update {
                    it.copy(
                        showMenu = false,
                        currentTab = 0,
                        lastConfig = config,
                        mode = config.mode,
                        fen = board.fen,
                        flip = false,
                        allowedSide = null,
                        lastMove = null,
                        moveRows = emptyList(),
                        chatMessages = emptyList(),
                        gameOverMessage = null,
                        isGameOver = false,
                        isAiThinking = false,
                        modeBadge = "Đang kết nối...",
                        statusText = waitMsg
                    )
                }
                refreshBarsAndStatus()
                p2pManager.connect(
                    serverUrl = ServerConfig.DEFAULT_URL,
                    action = action,
                    playerName = activePlayerName,
                    joinRoomCode = config.roomCode
                )
            }
        }
    }

    fun restartCurrentOrRematch() {
        if (isOnlineMode() && onlineP2PReady) {
            p2pManager.sendRematchOffer()
            _uiState.update {
                it.copy(gameOverMessage = null, statusText = "Đã gửi lời đề nghị tái đấu...")
            }
        } else {
            startFromConfig(_uiState.value.lastConfig)
        }
    }

    private fun resetOnlineRematch() {
        clockJob?.cancel()
        onlineMySide = if (onlineMySide == Side.WHITE) Side.BLACK else Side.WHITE
        onlineGameActive = true
        resetBoardInternal()
        val sideLabel = if (onlineMySide == Side.WHITE) "Trắng" else "Đen"
        _uiState.update {
            it.copy(
                fen = board.fen,
                flip = (onlineMySide == Side.BLACK),
                allowedSide = onlineMySide,
                lastMove = null,
                moveRows = emptyList(),
                gameOverMessage = null,
                isGameOver = false,
                showRematchConfirm = false,
                modeBadge = "Online P2P | Phòng $onlineRoomCode | Bạn: $sideLabel vs $onlineOpponentName",
                statusText = "Ván tái đấu đã bắt đầu."
            )
        }
        startClockIfNeeded()
        refreshBarsAndStatus()
    }

    fun respondRematch(accept: Boolean) {
        _uiState.update { it.copy(showRematchConfirm = false) }
        if (accept) {
            p2pManager.sendRematchAccept()
            resetOnlineRematch()
        }
    }

    private fun startClockIfNeeded() {
        clockJob?.cancel()
        if (timeLimitSec <= 0) return
        clockJob = viewModelScope.launch {
            while (!_uiState.value.isGameOver) {
                delay(1000L)
                if (_uiState.value.isGameOver) break
                if (isOnlineMode() && !onlineP2PReady) continue
                if (board.sideToMove == Side.WHITE) {
                    whiteSec = (whiteSec - 1).coerceAtLeast(0)
                    if (whiteSec == 0) {
                        finishGame("black", "Timeout", "Hết giờ! Đen thắng.")
                        break
                    }
                } else {
                    blackSec = (blackSec - 1).coerceAtLeast(0)
                    if (blackSec == 0) {
                        finishGame("white", "Timeout", "Hết giờ! Trắng thắng.")
                        break
                    }
                }
                refreshBarsAndStatus()
            }
        }
    }

    fun onUserMove(from: Square, to: Square, promoType: PieceType?) {
        if (_uiState.value.isGameOver || board.isMated || board.isDraw) return
        if (currentMode == GameMode.PVE && _uiState.value.isAiThinking) return
        if (isOnlineMode() && (!onlineP2PReady || !onlineGameActive || board.sideToMove != onlineMySide)) {
            return
        }

        val promoPiece = if (promoType != null) Piece.make(board.sideToMove, promoType) else Piece.NONE
        val matching = board.legalMoves().firstOrNull {
            it.from == from && it.to == to && (promoType == null || it.promotion == promoPiece)
        } ?: return

        pushMove(matching)

        if (currentMode == GameMode.PVE) {
            if (!checkBoardGameOver()) triggerAiMove()
        } else {
            p2pManager.sendMove(matching.toString(), moveStack.size, board.fen)
            checkBoardGameOver()
        }
    }

    fun sendP2PChat(text: String) {
        val clean = text.trim()
        if (clean.isEmpty() || !isOnlineMode() || !onlineP2PReady) return
        val myName = _uiState.value.userProfile?.username ?: "Bạn"
        p2pManager.sendChat(clean)
        _uiState.update { it.copy(chatMessages = it.chatMessages + (myName to clean)) }
    }

    fun triggerIceRestart() {
        if (isOnlineMode()) p2pManager.triggerIceRestart()
    }

    private fun fenKey(fen: String): String = fen.split(" ").take(4).joinToString(" ")

    private fun applyRemoteMove(uci: String, seq: Int, expectedFen: String) {
        if (!onlineGameActive || _uiState.value.isGameOver) return
        val expectedSeq = moveStack.size + 1
        if (seq > 0 && seq != expectedSeq) {
            _uiState.update { it.copy(statusText = "Phát hiện lệch gói tin (seq $seq != $expectedSeq) - Đang đồng bộ P2P...") }
            p2pManager.sendSyncRequest()
            return
        }
        val matching = board.legalMoves().firstOrNull {
            it.toString().equals(uci, ignoreCase = true)
        }
        if (matching == null) {
            _uiState.update { it.copy(statusText = "Phát hiện lệch bàn cờ (Desync) - Đang đồng bộ P2P...") }
            p2pManager.sendSyncRequest()
            return
        }
        pushMove(matching)
        if (expectedFen.isNotEmpty() && fenKey(board.fen) != fenKey(expectedFen)) {
            _uiState.update { it.copy(statusText = "Phát hiện lệch FEN Checksum - Đang đồng bộ P2P...") }
            p2pManager.sendSyncRequest()
            return
        }
        checkBoardGameOver()
    }

    private fun applySyncState(movesUci: List<String>, fen: String, seq: Int) {
        if (!isOnlineMode() || seq < moveStack.size) return
        if (seq == moveStack.size && fen.isNotEmpty() && fenKey(board.fen) == fenKey(fen)) return

        val rebuilt = Board()
        val newStack = mutableListOf<Move>()
        val newSans = mutableListOf<String>()
        var ok = true
        for (uci in movesUci) {
            val m = rebuilt.legalMoves().firstOrNull { it.toString().equals(uci, ignoreCase = true) }
            if (m != null) {
                rebuilt.doMove(m)
                newStack.add(m)
                newSans.add(m.toString())
            } else {
                ok = false
                break
            }
        }
        if (!ok && fen.isNotEmpty()) {
            rebuilt.loadFromFen(fen)
        }
        board = rebuilt
        moveStack.clear()
        moveStack.addAll(newStack)
        sanHistory.clear()
        sanHistory.addAll(newSans)
        _uiState.update {
            it.copy(
                fen = board.fen,
                lastMove = moveStack.lastOrNull(),
                moveRows = buildMoveRows(),
                statusText = "Đã tự động đồng bộ bàn cờ P2P (seq ${moveStack.size})"
            )
        }
        refreshBarsAndStatus()
    }

    private fun pushMove(move: Move) {
        val san = move.toString()
        board.doMove(move)
        moveStack.add(move)
        sanHistory.add(san)

        _uiState.update {
            it.copy(fen = board.fen, lastMove = move, moveRows = buildMoveRows())
        }
        refreshBarsAndStatus()
    }

    private fun triggerAiMove() {
        _uiState.update { it.copy(isAiThinking = true, statusText = "Máy đang suy nghĩ...") }
        val currentFen = board.fen
        val level = aiLevel
        viewModelScope.launch {
            val aiMove = withContext(Dispatchers.Default) { ChessAi.chooseMove(currentFen, level) }
            _uiState.update { it.copy(isAiThinking = false) }
            if (aiMove != null && !board.isMated && !board.isDraw && !_uiState.value.isGameOver) {
                pushMove(aiMove)
                checkBoardGameOver()
            }
        }
    }

    fun undoMove() {
        if (isOnlineMode() || _uiState.value.isAiThinking || _uiState.value.isGameOver) return
        if (moveStack.isEmpty()) return

        val steps = if (moveStack.size >= 2) 2 else 1
        repeat(steps) {
            if (moveStack.isNotEmpty()) {
                board.undoMove()
                moveStack.removeAt(moveStack.lastIndex)
                sanHistory.removeAt(sanHistory.lastIndex)
            }
        }
        _uiState.update {
            it.copy(
                fen = board.fen,
                lastMove = moveStack.lastOrNull(),
                moveRows = buildMoveRows(),
                gameOverMessage = null
            )
        }
        refreshBarsAndStatus()
    }

    fun offerDraw() {
        if (_uiState.value.isGameOver || !isOnlineMode() || !onlineP2PReady) return
        p2pManager.sendDrawOffer()
        _uiState.update { it.copy(statusText = "Đã gửi lời đề nghị hòa cờ tới đối thủ.") }
    }

    fun respondDraw(accept: Boolean) {
        _uiState.update { it.copy(showDrawConfirm = false) }
        p2pManager.sendDrawResponse(accept)
        if (accept) {
            finishGame("draw", "Draw by agreement", "Hai bên đã đồng ý hòa cờ.")
        }
    }

    fun resign() {
        if (_uiState.value.isGameOver) {
            restartCurrentOrRematch()
            return
        }
        if (isOnlineMode() && onlineGameActive) {
            p2pManager.sendResign()
            val winner = if (onlineMySide == Side.WHITE) "black" else "white"
            val winTxt = if (winner == "white") "Trắng" else "Đen"
            finishGame(winner, "Resign", "Bạn đã đầu hàng. $winTxt thắng.")
            return
        }
        val winner = if (humanSide == Side.WHITE) "black" else "white"
        val winTxt = if (winner == "white") "Trắng" else "Đen"
        finishGame(winner, "Resign", "Bạn đã đầu hàng. $winTxt (Máy) thắng.")
    }

    private fun checkBoardGameOver(): Boolean {
        if (!board.isMated && !board.isDraw && !board.isStaleMate && !board.isInsufficientMaterial) {
            return false
        }
        val (winner, term, msg) = when {
            board.isMated -> {
                val w = if (board.sideToMove == Side.BLACK) "white" else "black"
                val txt = if (w == "white") "Trắng" else "Đen"
                Triple(w, "Checkmate", "$txt thắng! (Chiếu bí)")
            }
            board.isStaleMate -> Triple("draw", "Stalemate", "Hòa cờ (Stalemate)")
            board.isInsufficientMaterial -> Triple("draw", "Insufficient Material", "Hòa cờ (Thiếu quân)")
            else -> Triple("draw", "Draw", "Hòa cờ")
        }
        finishGame(winner, term, msg)
        return true
    }

    private fun finishGame(winner: String, termination: String, dialogMsg: String) {
        clockJob?.cancel()
        onlineGameActive = false
        _uiState.update {
            it.copy(allowedSide = null, isGameOver = true, gameOverMessage = dialogMsg)
        }
        refreshBarsAndStatus()

        val names = getPlayerNames()
        val pgn = sanHistory.joinToString(" ")
        viewModelScope.launch {
            AuthApi.saveGame(
                ServerConfig.DEFAULT_URL,
                names[0], names[2], winner, termination, currentMode.name.lowercase(), pgn
            )
            refreshProfile()
        }
    }

    private fun getPlayerNames(): Array<String> {
        val myName = _uiState.value.userProfile?.username ?: _uiState.value.lastConfig.playerName
        return if (currentMode == GameMode.PVE) {
            val lvl = AiLevel.LABELS.firstOrNull { it.first == aiLevel }?.second ?: "Máy"
            if (humanSide == Side.WHITE) arrayOf(myName, "", "Bot ($lvl)", "")
            else arrayOf("Bot ($lvl)", "", myName, "")
        } else {
            if (onlineMySide == Side.WHITE) arrayOf(myName, "", onlineOpponentName, "")
            else arrayOf(onlineOpponentName, "", myName, "")
        }
    }

    private fun computeCapturedSummary(side: Side): String {
        val opp = if (side == Side.WHITE) Side.BLACK else Side.WHITE
        val starts = mapOf(
            PieceType.QUEEN to 1, PieceType.ROOK to 2,
            PieceType.BISHOP to 2, PieceType.KNIGHT to 2, PieceType.PAWN to 8
        )
        val vals = mapOf(
            PieceType.QUEEN to 9, PieceType.ROOK to 5,
            PieceType.BISHOP to 3, PieceType.KNIGHT to 3, PieceType.PAWN to 1
        )
        val syms = mapOf(
            PieceType.QUEEN to "Q", PieceType.ROOK to "R",
            PieceType.BISHOP to "B", PieceType.KNIGHT to "N", PieceType.PAWN to "P"
        )
        var myScore = 0
        var oppScore = 0
        val parts = mutableListOf<String>()
        for (pt in listOf(PieceType.QUEEN, PieceType.ROOK, PieceType.BISHOP, PieceType.KNIGHT, PieceType.PAWN)) {
            var myCnt = 0
            var oppCnt = 0
            for (sq in Square.values()) {
                if (sq == Square.NONE) continue
                val p = board.getPiece(sq)
                if (p != Piece.NONE && p.pieceType == pt) {
                    if (p.pieceSide == side) myCnt++ else if (p.pieceSide == opp) oppCnt++
                }
            }
            val v = vals[pt] ?: 0
            myScore += myCnt * v
            oppScore += oppCnt * v
            val lost = ((starts[pt] ?: 0) - oppCnt).coerceAtLeast(0)
            if (lost > 0) parts.add((syms[pt] ?: "").repeat(lost))
        }
        val diff = myScore - oppScore
        val diffStr = if (diff > 0) " (+$diff)" else ""
        return parts.joinToString(" ") + diffStr
    }

    private fun refreshBarsAndStatus() {
        val st = _uiState.value
        val myElo = st.userProfile?.elo
        val names = getPlayerNames()
        val wName = names[0]
        val bName = names[2]
        val isSelfBlack = (currentMode == GameMode.PVE && humanSide == Side.BLACK) ||
            (isOnlineMode() && onlineMySide == Side.BLACK)
        val wElo = if (isSelfBlack) null else myElo
        val bElo = if (isSelfBlack) myElo else null

        val wActive = !st.isGameOver && board.sideToMove == Side.WHITE
        val bActive = !st.isGameOver && board.sideToMove == Side.BLACK
        val wClk = if (timeLimitSec > 0) whiteSec else null
        val bClk = if (timeLimitSec > 0) blackSec else null

        val wBar = PlayerBarState(wName, wElo, computeCapturedSummary(Side.WHITE), wClk, wActive)
        val bBar = PlayerBarState(bName, bElo, computeCapturedSummary(Side.BLACK), bClk, bActive)

        val turnStr = if (board.sideToMove == Side.WHITE) "Lượt: Trắng" else "Lượt: Đen"
        val statusStr = when {
            board.isMated -> {
                val winner = if (board.sideToMove == Side.BLACK) "Trắng" else "Đen"
                "Chiếu bí! $winner thắng."
            }
            board.isStaleMate -> "Hòa cờ (Stalemate)"
            board.isInsufficientMaterial -> "Hòa cờ (Thiếu quân)"
            board.isDraw -> "Hòa cờ"
            board.isKingAttacked -> "Chiếu tướng!"
            isOnlineMode() && onlineP2PReady && !st.isGameOver -> {
                if (board.sideToMove == onlineMySide) "Lượt của bạn (P2P Direct)" else "Chờ đối thủ (P2P Direct)"
            }
            else -> st.statusText
        }

        _uiState.update {
            it.copy(
                turnText = turnStr,
                statusText = statusStr,
                topBar = if (!st.flip) bBar else wBar,
                bottomBar = if (!st.flip) wBar else bBar
            )
        }
    }

    private fun buildMoveRows(): List<MoveRow> {
        val out = mutableListOf<MoveRow>()
        var i = 0
        var num = 1
        while (i < sanHistory.size) {
            out.add(MoveRow(num, sanHistory[i], sanHistory.getOrNull(i + 1) ?: ""))
            i += 2
            num += 1
        }
        return out
    }

    override fun onCleared() {
        super.onCleared()
        clockJob?.cancel()
        p2pManager.disconnect()
    }
}
