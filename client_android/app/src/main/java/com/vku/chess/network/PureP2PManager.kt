package com.vku.chess.network

import android.content.Context
import io.socket.client.IO
import io.socket.client.Socket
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
import java.util.Timer
import java.util.TimerTask

class PureP2PManager(
    private val context: Context,
    private val onRoomCreated: (String) -> Unit,
    private val onQueueWaiting: (String) -> Unit,
    private val onMatchFound: (roomCode: String, color: String, opponent: String) -> Unit,
    private val onP2PReady: () -> Unit,
    private val onLatencyUpdated: (Int) -> Unit,
    private val onOpponentMove: (String) -> Unit,
    private val onOpponentResigned: () -> Unit,
    private val onDrawOffered: () -> Unit,
    private val onDrawAccepted: () -> Unit,
    private val onDrawDeclined: () -> Unit,
    private val onRematchOffered: () -> Unit,
    private val onRematchAccepted: () -> Unit,
    private val onOpponentLeft: (String) -> Unit,
    private val onError: (String) -> Unit
) {
    private var socket: Socket? = null
    private var factory: PeerConnectionFactory? = null
    private var peerConnection: PeerConnection? = null
    private var dataChannel: DataChannel? = null
    private var roomCode: String = ""
    private var isP2POpen: Boolean = false
    private var pingTimer: Timer? = null

    companion object {
        private const val STUN_URL = "stun:stun.l.google.com:19302"
        private const val DC_LABEL = "chess-moves"
        private var factoryInitialized = false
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

        try {
            val opts = IO.Options.builder()
                .setReconnection(false)
                .setTransports(arrayOf("websocket", "polling"))
                .setExtraHeaders(mapOf("ngrok-skip-browser-warning" to listOf("true")))
                .build()
            val sio = IO.socket(cleanUrl, opts)
            socket = sio

            sio.on(Socket.EVENT_CONNECT) {
                when (action) {
                    "create" -> sio.emit("create_room", JSONObject().put("player_name", cleanName))
                    "join" -> sio.emit(
                        "join_room",
                        JSONObject().put("room_code", cleanCode).put("player_name", cleanName)
                    )
                    else -> sio.emit("quick_match", JSONObject().put("player_name", cleanName))
                }
            }

            sio.on(Socket.EVENT_CONNECT_ERROR) { args ->
                val detail = args.firstOrNull()?.toString() ?: "Không thể kết nối server"
                onError("Lỗi kết nối Signaling ($cleanUrl): $detail")
            }

            sio.on("room_created") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                roomCode = data.optString("room_code", "")
                onRoomCreated(roomCode)
            }

            sio.on("queue_waiting") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                onQueueWaiting(data.optString("message", "Đang tìm đối thủ..."))
            }

            sio.on("room_error") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                onError(data.optString("message", "Không thể vào phòng."))
            }

            sio.on("match_found") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                roomCode = data.optString("room_code", "")
                val color = data.optString("color", "white")
                val opponent = data.optString("opponent", "Đối thủ")
                val isInitiator = data.optBoolean("is_initiator", false)
                onMatchFound(roomCode, color, opponent)
                setupWebRTC(isInitiator)
            }

            sio.on("webrtc_signal") { args ->
                val data = args.firstOrNull() as? JSONObject ?: return@on
                handleWebRTCSignal(data)
            }

            sio.on("opponent_left") { args ->
                if (!isP2POpen) {
                    val data = args.firstOrNull() as? JSONObject
                    onOpponentLeft(data?.optString("reason", "Đối thủ đã thoát.") ?: "Đối thủ đã thoát.")
                }
            }

            sio.connect()
        } catch (e: Exception) {
            onError("Lỗi khởi tạo mạng: ${e.message}")
        }
    }

    private fun setupWebRTC(isInitiator: Boolean) {
        val iceServers = listOf(PeerConnection.IceServer.builder(STUN_URL).createIceServer())
        val rtcConfig = PeerConnection.RTCConfiguration(iceServers)

        val pc = factory?.createPeerConnection(rtcConfig, object : PeerConnection.Observer {
            override fun onIceCandidate(candidate: IceCandidate) {
                val payload = JSONObject()
                    .put("candidate", candidate.sdp)
                    .put("sdpMid", candidate.sdpMid)
                    .put("sdpMLineIndex", candidate.sdpMLineIndex)
                socket?.emit(
                    "webrtc_signal",
                    JSONObject()
                        .put("room_code", roomCode)
                        .put("type", "ice")
                        .put("payload", payload)
                )
            }

            override fun onDataChannel(dc: DataChannel) {
                attachDataChannel(dc)
            }

            override fun onIceConnectionChange(state: PeerConnection.IceConnectionState) {
                if (state == PeerConnection.IceConnectionState.FAILED) {
                    onError("Kết nối P2P thất bại (do NAT đối xứng / Firewall chặn UDP).")
                } else if (state == PeerConnection.IceConnectionState.DISCONNECTED && isP2POpen) {
                    onOpponentLeft("Kết nối P2P với đối thủ bị gián đoạn.")
                }
            }

            override fun onSignalingChange(p0: PeerConnection.SignalingState?) {}
            override fun onIceConnectionReceivingChange(p0: Boolean) {}
            override fun onIceGatheringChange(p0: PeerConnection.IceGatheringState?) {}
            override fun onIceCandidatesRemoved(p0: Array<out IceCandidate>?) {}
            override fun onAddStream(p0: MediaStream?) {}
            override fun onRemoveStream(p0: MediaStream?) {}
            override fun onRenegotiationNeeded() {}
            override fun onAddTrack(p0: RtpReceiver?, p1: Array<out MediaStream>?) {}
        })

        peerConnection = pc
        if (pc == null) {
            onError("Không thể khởi tạo WebRTC PeerConnection.")
            return
        }

        if (isInitiator) {
            val dc = pc.createDataChannel(DC_LABEL, DataChannel.Init())
            attachDataChannel(dc)
            pc.createOffer(object : SimpleSdpObserver() {
                override fun onCreateSuccess(sdp: SessionDescription) {
                    pc.setLocalDescription(SimpleSdpObserver(), sdp)
                    val payload = JSONObject()
                        .put("sdp", sdp.description)
                        .put("type", sdp.type.canonicalForm())
                    socket?.emit(
                        "webrtc_signal",
                        JSONObject()
                            .put("room_code", roomCode)
                            .put("type", "offer")
                            .put("payload", payload)
                    )
                }
            }, MediaConstraints())
        }
    }

    private fun handleWebRTCSignal(data: JSONObject) {
        val sigType = data.optString("type")
        val payload = data.optJSONObject("payload") ?: return

        when (sigType) {
            "offer" -> {
                if (peerConnection == null) setupWebRTC(isInitiator = false)
                val pc = peerConnection ?: return
                val remoteSdp = SessionDescription(
                    SessionDescription.Type.OFFER,
                    payload.optString("sdp")
                )
                pc.setRemoteDescription(object : SimpleSdpObserver() {
                    override fun onSetSuccess() {
                        pc.createAnswer(object : SimpleSdpObserver() {
                            override fun onCreateSuccess(answer: SessionDescription) {
                                pc.setLocalDescription(SimpleSdpObserver(), answer)
                                val ansPayload = JSONObject()
                                    .put("sdp", answer.description)
                                    .put("type", answer.type.canonicalForm())
                                socket?.emit(
                                    "webrtc_signal",
                                    JSONObject()
                                        .put("room_code", roomCode)
                                        .put("type", "answer")
                                        .put("payload", ansPayload)
                                )
                            }
                        }, MediaConstraints())
                    }
                }, remoteSdp)
            }

            "answer" -> {
                val pc = peerConnection ?: return
                val remoteSdp = SessionDescription(
                    SessionDescription.Type.ANSWER,
                    payload.optString("sdp")
                )
                pc.setRemoteDescription(SimpleSdpObserver(), remoteSdp)
            }

            "ice" -> {
                val pc = peerConnection ?: return
                val candStr = payload.optString("candidate")
                if (candStr.isNotEmpty()) {
                    val cand = IceCandidate(
                        payload.optString("sdpMid"),
                        payload.optInt("sdpMLineIndex"),
                        candStr
                    )
                    pc.addIceCandidate(cand)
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

    private fun attachDataChannel(dc: DataChannel) {
        dataChannel = dc
        dc.registerObserver(object : DataChannel.Observer {
            override fun onBufferedAmountChange(previousAmount: Long) {}

            override fun onStateChange() {
                if (dc.state() == DataChannel.State.OPEN) {
                    isP2POpen = true
                    onP2PReady()
                    startPingLoop()
                } else if (dc.state() == DataChannel.State.CLOSED) {
                    isP2POpen = false
                    pingTimer?.cancel()
                }
            }

            override fun onMessage(buffer: DataChannel.Buffer) {
                val bytes = ByteArray(buffer.data.remaining())
                buffer.data.get(bytes)
                val text = String(bytes, Charsets.UTF_8)
                try {
                    val msg = JSONObject(text)
                    when (msg.optString("type")) {
                        "move" -> {
                            val uci = msg.optString("uci")
                            if (uci.isNotEmpty()) onOpponentMove(uci)
                        }
                        "resign" -> onOpponentResigned()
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
                } catch (_: Exception) {
                }
            }
        })
    }

    private fun sendRawJson(json: JSONObject, quiet: Boolean = false) {
        val dc = dataChannel
        if (!isP2POpen || dc == null || dc.state() != DataChannel.State.OPEN) {
            if (!quiet) onError("Kênh P2P WebRTC chưa sẵn sàng hoặc bị chặn NAT.")
            return
        }
        val buf = ByteBuffer.wrap(json.toString().toByteArray(Charsets.UTF_8))
        dc.send(DataChannel.Buffer(buf, false))
    }

    fun sendMove(uci: String) = sendRawJson(JSONObject().put("type", "move").put("uci", uci))
    fun sendResign() = sendRawJson(JSONObject().put("type", "resign"))
    fun sendDrawOffer() = sendRawJson(JSONObject().put("type", "draw_offer"))
    fun sendDrawResponse(accept: Boolean) =
        sendRawJson(JSONObject().put("type", if (accept) "draw_accept" else "draw_decline"))
    fun sendRematchOffer() = sendRawJson(JSONObject().put("type", "rematch_offer"))
    fun sendRematchAccept() = sendRawJson(JSONObject().put("type", "rematch_accept"))

    fun disconnect() {
        isP2POpen = false
        pingTimer?.cancel()
        pingTimer = null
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
