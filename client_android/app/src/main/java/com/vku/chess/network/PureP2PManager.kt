package com.vku.chess.network

import android.content.Context
import io.socket.client.IO
import io.socket.client.Socket
import org.json.JSONArray
import org.json.JSONObject
import org.webrtc.DataChannel
import org.webrtc.IceCandidate
import org.webrtc.MediaConstraints
import org.webrtc.MediaStream
import org.webrtc.PeerConnection
import org.webrtc.PeerConnectionFactory
import org.webrtc.RtpReceiver
import org.webrtc.SdpObserver
import org.webrtc.SessionDescription
import java.nio.ByteBuffer
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.Timer
import java.util.TimerTask

class PureP2PManager(
    private val context: Context,
    private val onRoomCreated: (String) -> Unit,
    private val onQueueWaiting: (String) -> Unit,
    private val onMatchFound: (roomCode: String, color: String, opponent: String) -> Unit,
    private val onP2PReady: () -> Unit,
    private val onLatencyUpdated: (Int) -> Unit,
    private val onOpponentMove: (uci: String, seq: Int, fen: String) -> Unit,
    private val onChatReceived: (sender: String, text: String) -> Unit,
    private val onSyncRequested: () -> Unit,
    private val onSyncStateReceived: (moves: List<String>, fen: String, seq: Int) -> Unit,
    private val onReconnecting: (String) -> Unit,
    private val onOpponentResigned: () -> Unit,
    private val onDrawOffered: () -> Unit,
    private val onDrawAccepted: () -> Unit,
    private val onDrawDeclined: () -> Unit,
    private val onRematchOffered: () -> Unit,
    private val onRematchAccepted: () -> Unit,
    private val onOpponentLeft: (String) -> Unit,
    private val onError: (String) -> Unit,
    private val onLog: (String) -> Unit = {}
) {
    private var socket: Socket? = null
    private var factory: PeerConnectionFactory? = null
    private var peerConnection: PeerConnection? = null
    private var dataChannel: DataChannel? = null
    private var roomCode: String = ""
    private var serverUrl: String = ""
    private var playerName: String = "AndroidPlayer"
    private var isP2POpen: Boolean = false
    private var relayFallback: Boolean = false
    private var hasConnectedOnce: Boolean = false
    private var isInitiator: Boolean = false
    private var hadMatch: Boolean = false
    private var restarting: Boolean = false
    private var restartAttempts: Int = 0
    private var pingTimer: Timer? = null
    private var restartTimer: Timer? = null

    private var sdpSentForCurrentPc: Boolean = false
    private var remoteDescSet: Boolean = false
    private val pendingOutgoingIce = mutableListOf<JSONObject>()
    private val pendingRemoteIce = mutableListOf<JSONObject>()
    private var iceDonePending: Boolean = false

    companion object {
        private val STUN_URLS = listOf(
            "stun:stun.l.google.com:19302",
            "stun:stun1.l.google.com:19302"
        )
        private val TURN_SERVERS = listOf(
            Triple("turn:openrelay.metered.ca:80", "openrelayproject", "openrelayproject"),
            Triple("turn:openrelay.metered.ca:443", "openrelayproject", "openrelayproject"),
            Triple("turn:openrelay.metered.ca:443?transport=tcp", "openrelayproject", "openrelayproject")
        )
        private const val DC_LABEL = "chess-moves"
        private var factoryInitialized = false
    }

    private val timeFmt = SimpleDateFormat("HH:mm:ss.SSS", Locale.US)

    private fun log(msg: String) {
        val ts = synchronized(timeFmt) { timeFmt.format(Date()) }
        onLog("[$ts] $msg")
    }

    private fun summarizeSdpCands(sdp: String): List<String> {
        val out = mutableListOf<String>()
        sdp.lines().forEach { line ->
            if (line.startsWith("a=candidate:")) {
                val p = line.split(" ")
                if (p.size >= 8) out.add("${p[7]} ${p[4]}:${p[5]} (${p[2]})")
            }
        }
        return out
    }

    private fun ensureFactory() {
        if (!factoryInitialized) {
            PeerConnectionFactory.initialize(
                PeerConnectionFactory.InitializationOptions.builder(context.applicationContext)
                    .createInitializationOptions()
            )
            factoryInitialized = true
        }
        if (factory == null) {
            factory = PeerConnectionFactory.builder().createPeerConnectionFactory()
        }
    }

    fun connect(
        serverUrl: String,
        action: String,
        playerName: String,
        joinRoomCode: String = ""
    ) {
        disconnect()
        ensureFactory()

        val cleanUrl = serverUrl.trim().trimEnd('/')
        val cleanName = playerName.trim().ifEmpty { "AndroidPlayer" }
        val cleanCode = joinRoomCode.trim().uppercase()
        this.serverUrl = cleanUrl
        this.playerName = cleanName
        this.hadMatch = false
        this.hasConnectedOnce = false
        this.relayFallback = false
        this.restarting = false
        this.restartAttempts = 0

        try {
            val opts = IO.Options.builder()
                .setReconnection(true)
                .setReconnectionAttempts(5)
                .setTransports(arrayOf("websocket", "polling"))
                .setExtraHeaders(mapOf("ngrok-skip-browser-warning" to listOf("true")))
                .build()
            val sio = IO.socket(cleanUrl, opts)
            socket = sio

            sio.on(Socket.EVENT_CONNECT) {
                log("[SIG] Connected to $cleanUrl")
                if (hadMatch && roomCode.isNotEmpty()) {
                    log("[SIG] Emit rejoin_room ($roomCode)")
                    sio.emit("rejoin_room", JSONObject().put("room_code", roomCode))
                    return@on
                }
                when (action) {
                    "create" -> {
                        log("[SIG] Emit create_room (player=$cleanName)")
                        sio.emit("create_room", JSONObject().put("player_name", cleanName))
                    }
                    "join" -> {
                        log("[SIG] Emit join_room (code=$cleanCode, player=$cleanName)")
                        sio.emit(
                            "join_room",
                            JSONObject().put("room_code", cleanCode).put("player_name", cleanName)
                        )
                    }
                    else -> {
                        log("[SIG] Emit quick_match (player=$cleanName)")
                        sio.emit("quick_match", JSONObject().put("player_name", cleanName))
                    }
                }
            }

            sio.on(Socket.EVENT_CONNECT_ERROR) { args ->
                val detail = args.firstOrNull()?.toString() ?: "Không thể kết nối server"
                log("[SIG] CONNECT_ERROR: $detail")
                if (!hadMatch) {
                    onError("Lỗi kết nối Signaling ($cleanUrl): $detail")
                }
            }

            sio.on("room_created") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                roomCode = data.optString("room_code", "")
                log("[SIG] room_created: $roomCode")
                onRoomCreated(roomCode)
            }

            sio.on("queue_waiting") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                log("[SIG] queue_waiting")
                onQueueWaiting(data.optString("message", "Đang tìm đối thủ..."))
            }

            sio.on("room_error") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                val err = data.optString("message", "Không thể vào phòng.")
                log("[SIG] room_error: $err")
                onError(err)
            }

            sio.on("match_found") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                roomCode = data.optString("room_code", "")
                val color = data.optString("color", "white")
                val opponent = data.optString("opponent", "Đối thủ")
                isInitiator = data.optBoolean("is_initiator", false)
                hadMatch = true
                hasConnectedOnce = false
                restartAttempts = 0
                log("[SIG] match_found: room=$roomCode, color=$color, opp=$opponent, initiator=$isInitiator")
                onMatchFound(roomCode, color, opponent)
                setupWebRTC(isInitiator, isRestart = false)
            }

            sio.on("webrtc_signal") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                handleWebRTCSignal(data)
            }

            sio.on("p2p_relay") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                val payload = data.optJSONObject("payload") ?: return@on
                if (!isP2POpen && !relayFallback) {
                    activateRelayFallback("Nhận gói tin qua Socket.io Relay")
                }
                dispatchDcJson(payload)
            }

            sio.on("opponent_left") { args ->
                val data = args.firstOrNull() as? JSONObject
                val reason = data?.optString("reason", "Đối thủ đã thoát khỏi phòng.") ?: "Đối thủ đã thoát khỏi phòng."
                log("[SIG] opponent_left: $reason")
                onOpponentLeft(reason)
            }

            sio.connect()
        } catch (e: Exception) {
            onError("Lỗi khởi tạo mạng: ${e.message}")
        }
    }

    private fun scheduleIceRestart(pc: PeerConnection) {
        restartTimer?.cancel()
        restartTimer = Timer(true).apply {
            schedule(object : TimerTask() {
                override fun run() {
                    if (peerConnection !== pc) return
                    val st = pc.iceConnectionState()
                    if (st != PeerConnection.IceConnectionState.CONNECTED &&
                        st != PeerConnection.IceConnectionState.COMPLETED
                    ) {
                        performIceRestart()
                    }
                }
            }, 1500L)
        }
    }

    fun triggerIceRestart() {
        performIceRestart()
    }

    private fun activateRelayFallback(reason: String) {
        if (relayFallback || isP2POpen) return
        relayFallback = true
        restarting = false
        log("[NET] Relay Fallback activated: $reason")
        onP2PReady()
    }

    private fun performIceRestart() {
        if (restarting || !hadMatch) return
        if (restartAttempts >= 3) {
            activateRelayFallback("ICE Restart thất bại sau 3 lần")
            return
        }
        restarting = true
        isP2POpen = false
        restartAttempts += 1
        onReconnecting("Mạng gián đoạn - Đang ICE Restart lần $restartAttempts/3...")

        val sio = socket
        if (sio != null && !sio.connected()) {
            sio.connect()
        }
        if (roomCode.isNotEmpty()) {
            sio?.emit("rejoin_room", JSONObject().put("room_code", roomCode))
        }

        if (isInitiator) {
            setupWebRTC(isInitiator = true, isRestart = true)
        } else {
            sio?.emit(
                "webrtc_signal",
                JSONObject()
                    .put("room_code", roomCode)
                    .put("type", "ice_restart_request")
                    .put("payload", JSONObject())
            )
        }
    }

    @Synchronized
    private fun emitSdpAndFlushIce(sigType: String, sdp: SessionDescription) {
        sdpSentForCurrentPc = true
        val payload = JSONObject()
            .put("sdp", sdp.description)
            .put("type", sdp.type.canonicalForm())
        socket?.emit(
            "webrtc_signal",
            JSONObject()
                .put("room_code", roomCode)
                .put("type", sigType)
                .put("payload", payload)
        )
        for (iceMsg in pendingOutgoingIce) {
            socket?.emit("webrtc_signal", iceMsg)
        }
        pendingOutgoingIce.clear()
        if (iceDonePending) {
            iceDonePending = false
            socket?.emit(
                "webrtc_signal",
                JSONObject()
                    .put("room_code", roomCode)
                    .put("type", "ice_done")
                    .put("payload", JSONObject())
            )
        }
    }

    @Synchronized
    private fun queueOrSendIce(iceMsg: JSONObject) {
        if (sdpSentForCurrentPc) {
            socket?.emit("webrtc_signal", iceMsg)
        } else {
            pendingOutgoingIce.add(iceMsg)
        }
    }

    @Synchronized
    private fun flushRemoteIce(pc: PeerConnection) {
        remoteDescSet = true
        for (payload in pendingRemoteIce) {
            addRemoteIceNow(pc, payload)
        }
        pendingRemoteIce.clear()
    }

    private fun addRemoteIceNow(pc: PeerConnection, payload: JSONObject) {
        val candStr = payload.optString("candidate")
        if (candStr.isNotEmpty()) {
            val cand = IceCandidate(
                payload.optString("sdpMid", "0"),
                payload.optInt("sdpMLineIndex", 0),
                candStr
            )
            pc.addIceCandidate(cand)
        }
    }

    private fun setupWebRTC(isInitiator: Boolean, isRestart: Boolean) {
        try {
            dataChannel?.close()
            peerConnection?.close()
        } catch (_: Exception) {
        }
        dataChannel = null
        peerConnection = null
        synchronized(this) {
            sdpSentForCurrentPc = false
            remoteDescSet = false
            pendingOutgoingIce.clear()
            pendingRemoteIce.clear()
            iceDonePending = false
        }

        val iceServers = STUN_URLS.map { PeerConnection.IceServer.builder(it).createIceServer() } +
            TURN_SERVERS.map { (url, user, cred) ->
                PeerConnection.IceServer.builder(url)
                    .setUsername(user)
                    .setPassword(cred)
                    .createIceServer()
            }
        val rtcConfig = PeerConnection.RTCConfiguration(iceServers)

        val pc = factory?.createPeerConnection(rtcConfig, object : PeerConnection.Observer {
            override fun onIceCandidate(candidate: IceCandidate) {
                val p = candidate.sdp.split(" ")
                val summary = if (p.size >= 8) "${p[7]} ${p[4]}:${p[5]} (${p[2]})" else candidate.sdp
                log("[ICE] Local candidate: $summary")
                val payload = JSONObject()
                    .put("candidate", candidate.sdp)
                    .put("sdpMid", candidate.sdpMid)
                    .put("sdpMLineIndex", candidate.sdpMLineIndex)
                val msg = JSONObject()
                    .put("room_code", roomCode)
                    .put("type", "ice")
                    .put("payload", payload)
                queueOrSendIce(msg)
            }

            override fun onDataChannel(dc: DataChannel) {
                log("[RTC] onDataChannel: label=${dc.label()}, state=${dc.state()}")
                attachDataChannel(dc, isRestart)
            }

            override fun onIceConnectionChange(state: PeerConnection.IceConnectionState) {
                log("[RTC] iceConnectionState -> $state")
                val curPc = peerConnection ?: return
                if (state == PeerConnection.IceConnectionState.FAILED) {
                    if (hasConnectedOnce) {
                        scheduleIceRestart(curPc)
                    } else {
                        log("[RTC] FAILED before first connect -> switching to Socket.io Relay")
                        activateRelayFallback("4G CGNAT / Symmetric NAT / UDP blocked")
                    }
                } else if (state == PeerConnection.IceConnectionState.DISCONNECTED && hasConnectedOnce) {
                    scheduleIceRestart(curPc)
                }
            }

            override fun onSignalingChange(state: PeerConnection.SignalingState?) {
                log("[RTC] signalingState -> $state")
            }
            override fun onIceConnectionReceivingChange(p0: Boolean) {}
            override fun onIceGatheringChange(state: PeerConnection.IceGatheringState?) {
                log("[RTC] iceGatheringState -> $state")
                if (state == PeerConnection.IceGatheringState.COMPLETE) {
                    synchronized(this@PureP2PManager) {
                        if (sdpSentForCurrentPc) {
                            log("[SIG] Sent ice_done")
                            socket?.emit(
                                "webrtc_signal",
                                JSONObject()
                                    .put("room_code", roomCode)
                                    .put("type", "ice_done")
                                    .put("payload", JSONObject())
                            )
                        } else {
                            iceDonePending = true
                        }
                    }
                }
            }

            override fun onIceCandidatesRemoved(p0: Array<out IceCandidate>?) {}
            override fun onAddStream(p0: MediaStream?) {}
            override fun onRemoveStream(p0: MediaStream?) {}
            override fun onRenegotiationNeeded() {}
            override fun onAddTrack(p0: RtpReceiver?, p1: Array<out MediaStream>?) {}
        })

        peerConnection = pc
        if (pc == null) {
            restarting = false
            onError("Không thể khởi tạo WebRTC PeerConnection.")
            return
        }

        if (isInitiator) {
            val dc = pc.createDataChannel(DC_LABEL, DataChannel.Init())
            attachDataChannel(dc, isRestart)
            val sigType = if (isRestart) "ice_restart_offer" else "offer"
            pc.createOffer(object : SimpleSdpObserver() {
                override fun onCreateSuccess(sdp: SessionDescription) {
                    pc.setLocalDescription(SimpleSdpObserver(), sdp)
                    emitSdpAndFlushIce(sigType, sdp)
                }
            }, MediaConstraints())
        }
    }

    private fun handleWebRTCSignal(data: JSONObject) {
        val sigType = data.optString("type")
        val payload = data.optJSONObject("payload") ?: JSONObject()
        log("[SIG] Recv webrtc_signal: $sigType")

        when (sigType) {
            "ice_restart_request" -> {
                if (isInitiator) {
                    restarting = false
                    performIceRestart()
                }
            }

            "offer", "ice_restart_offer" -> {
                val isRestart = sigType == "ice_restart_offer"
                if (peerConnection == null || isRestart) {
                    setupWebRTC(isInitiator = false, isRestart = isRestart)
                }
                val pc = peerConnection ?: return
                val sdpStr = payload.optString("sdp")
                val remCands = summarizeSdpCands(sdpStr)
                log("[RTC] Remote Offer candidates (${remCands.size}): $remCands")
                val remoteSdp = SessionDescription(SessionDescription.Type.OFFER, sdpStr)
                pc.setRemoteDescription(object : SimpleSdpObserver() {
                    override fun onSetSuccess() {
                        log("[RTC] setRemoteDescription(OFFER) OK")
                        flushRemoteIce(pc)
                        val ansType = if (isRestart) "ice_restart_answer" else "answer"
                        pc.createAnswer(object : SimpleSdpObserver() {
                            override fun onCreateSuccess(answer: SessionDescription) {
                                pc.setLocalDescription(SimpleSdpObserver(), answer)
                                log("[SIG] Sent $ansType")
                                emitSdpAndFlushIce(ansType, answer)
                            }
                            override fun onCreateFailure(err: String?) {
                                log("[ERR] createAnswer failed: $err")
                            }
                        }, MediaConstraints())
                    }
                    override fun onSetFailure(err: String?) {
                        log("[ERR] setRemoteDescription(OFFER) failed: $err")
                    }
                }, remoteSdp)
            }

            "answer", "ice_restart_answer" -> {
                val pc = peerConnection ?: return
                val sdpStr = payload.optString("sdp")
                val remCands = summarizeSdpCands(sdpStr)
                log("[RTC] Remote Answer candidates (${remCands.size}): $remCands")
                val remoteSdp = SessionDescription(SessionDescription.Type.ANSWER, sdpStr)
                pc.setRemoteDescription(object : SimpleSdpObserver() {
                    override fun onSetSuccess() {
                        log("[RTC] setRemoteDescription(ANSWER) OK")
                        flushRemoteIce(pc)
                    }
                    override fun onSetFailure(err: String?) {
                        log("[ERR] setRemoteDescription(ANSWER) failed: $err")
                    }
                }, remoteSdp)
            }

            "ice" -> {
                val pc = peerConnection ?: return
                synchronized(this) {
                    if (remoteDescSet) {
                        addRemoteIceNow(pc, payload)
                    } else {
                        pendingRemoteIce.add(payload)
                        log("[ICE] Queued early remote ICE (pending=${pendingRemoteIce.size})")
                    }
                }
            }
        }
    }

    private fun startPingLoop() {
        pingTimer?.cancel()
        pingTimer = Timer(true).apply {
            scheduleAtFixedRate(object : TimerTask() {
                override fun run() {
                    if (isP2POpen) {
                        sendRawJson(JSONObject().put("type", "ping").put("ts", System.currentTimeMillis()), quiet = true)
                    }
                }
            }, 2500L, 3000L)
        }
    }

    private fun attachDataChannel(dc: DataChannel, isRestart: Boolean) {
        dataChannel = dc
        dc.registerObserver(object : DataChannel.Observer {
            override fun onBufferedAmountChange(previousAmount: Long) {}

            override fun onStateChange() {
                log("[DC] DataChannel state -> ${dc.state()}")
                if (dc.state() == DataChannel.State.OPEN) {
                    if (!isP2POpen) {
                        isP2POpen = true
                        hasConnectedOnce = true
                        restarting = false
                        restartAttempts = 0
                        onP2PReady()
                        startPingLoop()
                        if (isRestart) sendSyncRequest()
                    }
                } else if (dc.state() == DataChannel.State.CLOSED) {
                    val wasOpen = isP2POpen
                    isP2POpen = false
                    pingTimer?.cancel()
                    if (wasOpen && !restarting) {
                        onOpponentLeft("Đối thủ đã thoát khỏi phòng.")
                    }
                }
            }

            override fun onMessage(buffer: DataChannel.Buffer) {
                val bytes = ByteArray(buffer.data.remaining())
                buffer.data.get(bytes)
                val text = String(bytes, Charsets.UTF_8)
                try {
                    dispatchDcJson(JSONObject(text))
                } catch (_: Exception) {
                }
            }
        })
        if (dc.state() == DataChannel.State.OPEN && !isP2POpen) {
            isP2POpen = true
            hasConnectedOnce = true
            restarting = false
            restartAttempts = 0
            onP2PReady()
            startPingLoop()
            if (isRestart) sendSyncRequest()
        }
    }

    private fun dispatchDcJson(msg: JSONObject) {
        when (msg.optString("type")) {
            "move" -> {
                val uci = msg.optString("uci")
                if (uci.isNotEmpty()) {
                    onOpponentMove(uci, msg.optInt("seq", 0), msg.optString("fen", ""))
                }
            }
            "chat" -> {
                val t = msg.optString("text")
                if (t.isNotEmpty()) {
                    onChatReceived(msg.optString("sender", "Đối thủ"), t)
                }
            }
            "sync_request" -> onSyncRequested()
            "sync_state" -> {
                val arr = msg.optJSONArray("moves")
                val moves = mutableListOf<String>()
                if (arr != null) {
                    for (i in 0 until arr.length()) moves.add(arr.optString(i))
                }
                onSyncStateReceived(moves, msg.optString("fen", ""), msg.optInt("seq", 0))
            }
            "resign" -> onOpponentResigned()
            "leave" -> {
                isP2POpen = false
                log("[DC] Recv leave from opponent")
                onOpponentLeft("Đối thủ đã thoát khỏi phòng.")
            }
            "draw_offer" -> onDrawOffered()
            "draw_accept" -> onDrawAccepted()
            "draw_decline" -> onDrawDeclined()
            "rematch_offer" -> onRematchOffered()
            "rematch_accept" -> onRematchAccepted()
            "ping" -> {
                val ts = msg.optLong("ts", 0L)
                sendRawJson(JSONObject().put("type", "pong").put("ts", ts), quiet = true)
            }
            "pong" -> {
                val ts = msg.optLong("ts", 0L)
                if (ts > 0L) {
                    val rtt = (System.currentTimeMillis() - ts).coerceAtLeast(1L).toInt()
                    onLatencyUpdated(rtt)
                }
            }
        }
    }

    private fun sendRawJson(json: JSONObject, quiet: Boolean = false) {
        val dc = dataChannel
        if (isP2POpen && dc != null && dc.state() == DataChannel.State.OPEN) {
            val buf = ByteBuffer.wrap(json.toString().toByteArray(Charsets.UTF_8))
            dc.send(DataChannel.Buffer(buf, false))
            return
        }
        val sio = socket
        if (relayFallback && sio != null && sio.connected() && roomCode.isNotEmpty()) {
            sio.emit("p2p_relay", JSONObject().put("room_code", roomCode).put("payload", json))
            return
        }
        if (!quiet) onError("Kênh P2P WebRTC chưa sẵn sàng hoặc đang nối lại (ICE Restart).")
    }

    fun sendMove(uci: String, seq: Int, fen: String) = sendRawJson(
        JSONObject().put("type", "move").put("uci", uci).put("seq", seq).put("fen", fen)
    )

    fun sendChat(text: String) {
        val clean = text.trim()
        if (clean.isNotEmpty()) {
            sendRawJson(JSONObject().put("type", "chat").put("sender", playerName).put("text", clean))
        }
    }

    fun sendSyncRequest() = sendRawJson(JSONObject().put("type", "sync_request"), quiet = true)

    fun sendSyncState(movesUci: List<String>, fen: String, seq: Int) {
        val arr = JSONArray()
        movesUci.forEach { arr.put(it) }
        sendRawJson(
            JSONObject().put("type", "sync_state").put("moves", arr).put("fen", fen).put("seq", seq),
            quiet = true
        )
    }

    fun sendResign() = sendRawJson(JSONObject().put("type", "resign"))
    fun sendDrawOffer() = sendRawJson(JSONObject().put("type", "draw_offer"))
    fun sendDrawResponse(accept: Boolean) =
        sendRawJson(JSONObject().put("type", if (accept) "draw_accept" else "draw_decline"))
    fun sendRematchOffer() = sendRawJson(JSONObject().put("type", "rematch_offer"))
    fun sendRematchAccept() = sendRawJson(JSONObject().put("type", "rematch_accept"))

    fun disconnect() {
        if (isP2POpen) {
            try {
                sendRawJson(JSONObject().put("type", "leave"), quiet = true)
            } catch (_: Exception) {
            }
        }
        isP2POpen = false
        hasConnectedOnce = false
        hadMatch = false
        restarting = false
        pingTimer?.cancel()
        pingTimer = null
        restartTimer?.cancel()
        restartTimer = null
        try {
            dataChannel?.close()
            peerConnection?.close()
            socket?.disconnect()
            socket?.off()
        } catch (_: Exception) {
        }
        dataChannel = null
        peerConnection = null
        socket = null
    }

    private open class SimpleSdpObserver : SdpObserver {
        override fun onCreateSuccess(sdp: SessionDescription) {}
        override fun onSetSuccess() {}
        override fun onCreateFailure(err: String?) {}
        override fun onSetFailure(err: String?) {}
    }
}
