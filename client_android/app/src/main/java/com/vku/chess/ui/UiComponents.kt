package com.vku.chess.ui

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.util.Base64
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.vku.chess.domain.ChessColors
import com.vku.chess.network.GameRecord
import com.vku.chess.network.UserProfile
import java.io.ByteArrayOutputStream
import kotlin.math.min

fun formatTerminationVi(term: String): String = when (term.trim().lowercase()) {
    "checkmate" -> "Chiếu bí"
    "resign" -> "Đầu hàng"
    "timeout" -> "Hết giờ"
    "opponent left" -> "Đối thủ rời phòng"
    "draw by agreement" -> "Thỏa thuận hòa"
    "stalemate" -> "Hết nước đi"
    "insufficient material" -> "Thiếu lực lượng"
    "seventyfive moves" -> "Luật 75 nước"
    "fivefold repetition" -> "Lặp thế cờ 5 lần"
    "fifty moves" -> "Luật 50 nước"
    "threefold repetition" -> "Lặp thế cờ 3 lần"
    "draw" -> "Hòa cờ"
    "finished" -> "Kết thúc"
    else -> term.ifBlank { "Kết thúc" }
}

fun formatModeVi(mode: String): String = when (mode.trim().lowercase()) {
    "online_match" -> "Đấu trực tuyến"
    "online_room" -> "Phòng riêng"
    "online" -> "Trực tuyến"
    "pve" -> "Đấu với máy"
    else -> mode.ifBlank { "Trực tuyến" }
}

fun encodeUriToAvatarBase64(context: Context, uri: Uri, targetSize: Int = 128): String {
    return try {
        val raw = context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it) }
            ?: return ""
        val side = min(raw.width, raw.height)
        val x = (raw.width - side) / 2
        val y = (raw.height - side) / 2
        val square = Bitmap.createBitmap(raw, x, y, side, side)
        val scaled = Bitmap.createScaledBitmap(square, targetSize, targetSize, true)
        val out = ByteArrayOutputStream()
        scaled.compress(Bitmap.CompressFormat.PNG, 95, out)
        Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
    } catch (_: Exception) {
        ""
    }
}

@Composable
fun UserAvatar(
    avatarB64: String = "",
    isBot: Boolean = false,
    size: Dp = 32.dp,
    modifier: Modifier = Modifier
) {
    val decodedBitmap = remember(avatarB64, isBot) {
        if (isBot || avatarB64.isBlank()) {
            null
        } else {
            try {
                val bytes = Base64.decode(avatarB64, Base64.DEFAULT)
                BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
            } catch (_: Exception) {
                null
            }
        }
    }

    Box(
        modifier = modifier
            .size(size)
            .clip(CircleShape),
        contentAlignment = Alignment.Center
    ) {
        if (decodedBitmap != null) {
            Image(
                bitmap = decodedBitmap,
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize()
            )
        } else if (isBot) {
            Canvas(modifier = Modifier.fillMaxSize()) {
                val s = this.size.minDimension
                drawCircle(color = Color(0xFF3C3A37), radius = s / 2f)

                drawLine(
                    color = Color(0xFFE6E6E6),
                    start = Offset(s * 0.50f, s * 0.18f),
                    end = Offset(s * 0.50f, s * 0.30f),
                    strokeWidth = (s * 0.06f).coerceAtLeast(1.5f),
                    cap = StrokeCap.Round
                )
                drawCircle(
                    color = Color(0xFF81B64C),
                    radius = s * 0.075f,
                    center = Offset(s * 0.50f, s * 0.17f)
                )
                drawRoundRect(
                    color = Color(0xFFE6E6E6),
                    topLeft = Offset(s * 0.22f, s * 0.30f),
                    size = Size(s * 0.56f, s * 0.44f),
                    cornerRadius = CornerRadius(s * 0.12f, s * 0.12f)
                )
                drawRoundRect(
                    color = Color(0xFFE6E6E6),
                    topLeft = Offset(s * 0.14f, s * 0.44f),
                    size = Size(s * 0.07f, s * 0.16f),
                    cornerRadius = CornerRadius(s * 0.03f, s * 0.03f)
                )
                drawRoundRect(
                    color = Color(0xFFE6E6E6),
                    topLeft = Offset(s * 0.79f, s * 0.44f),
                    size = Size(s * 0.07f, s * 0.16f),
                    cornerRadius = CornerRadius(s * 0.03f, s * 0.03f)
                )
                drawRoundRect(
                    color = Color(0xFF21201D),
                    topLeft = Offset(s * 0.28f, s * 0.38f),
                    size = Size(s * 0.44f, s * 0.20f),
                    cornerRadius = CornerRadius(s * 0.06f, s * 0.06f)
                )
                drawCircle(
                    color = Color(0xFF81B64C),
                    radius = s * 0.062f,
                    center = Offset(s * 0.38f, s * 0.48f)
                )
                drawCircle(
                    color = Color(0xFF81B64C),
                    radius = s * 0.062f,
                    center = Offset(s * 0.62f, s * 0.48f)
                )
                drawLine(
                    color = Color(0xFF21201D),
                    start = Offset(s * 0.38f, s * 0.65f),
                    end = Offset(s * 0.62f, s * 0.65f),
                    strokeWidth = (s * 0.055f).coerceAtLeast(1.4f),
                    cap = StrokeCap.Round
                )
            }
        } else {
            Canvas(modifier = Modifier.fillMaxSize()) {
                val s = this.size.minDimension
                drawCircle(color = Color(0xFF4E4C49), radius = s / 2f)
                drawCircle(
                    color = Color(0xFFCFCDC9),
                    radius = s * 0.19f,
                    center = Offset(s * 0.50f, s * 0.37f)
                )
                drawOval(
                    color = Color(0xFFCFCDC9),
                    topLeft = Offset(s * 0.16f, s * 0.62f),
                    size = Size(s * 0.68f, s * 0.54f)
                )
            }
        }
    }
}

@Composable
fun EyeVectorIcon(isOpen: Boolean, modifier: Modifier = Modifier) {
    Canvas(modifier = modifier.size(20.dp)) {
        val w = size.width
        val h = size.height
        val cy = h * 0.50f
        val stroke = Stroke(width = 3.2f, cap = StrokeCap.Round, join = StrokeJoin.Round)
        val path = Path().apply {
            moveTo(w * 0.10f, cy)
            quadraticTo(w * 0.50f, h * 0.12f, w * 0.90f, cy)
            quadraticTo(w * 0.50f, h * 0.88f, w * 0.10f, cy)
        }
        drawPath(path = path, color = Color(0xFFE6E6E6), style = stroke)
        drawCircle(
            color = Color(0xFFE6E6E6),
            radius = w * 0.15f,
            center = Offset(w * 0.50f, cy),
            style = stroke
        )
        if (!isOpen) {
            drawLine(
                color = Color(0xFFE6E6E6),
                start = Offset(w * 0.16f, h * 0.84f),
                end = Offset(w * 0.84f, h * 0.16f),
                strokeWidth = 3.4f,
                cap = StrokeCap.Round
            )
        }
    }
}

@Composable
fun ToastBannerOverlay(message: String?) {
    if (message.isNullOrBlank()) return
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 14.dp, vertical = 10.dp),
        contentAlignment = Alignment.TopCenter
    ) {
        Row(
            modifier = Modifier
                .background(ChessColors.BgSidebar, RoundedCornerShape(8.dp))
                .padding(horizontal = 14.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(
                modifier = Modifier
                    .width(4.dp)
                    .height(18.dp)
                    .background(ChessColors.AccentGreen, RoundedCornerShape(2.dp))
            )
            Spacer(modifier = Modifier.width(10.dp))
            Text(
                text = message,
                color = ChessColors.TextPrimary,
                fontSize = 12.sp,
                fontWeight = FontWeight.SemiBold
            )
        }
    }
}

@Composable
fun PlayerProfileModal(
    profile: UserProfile,
    games: List<GameRecord>,
    onDismiss: () -> Unit
) {
    val total = profile.wins + profile.draws + profile.losses
    val winRate = if (total > 0) "%.1f%%".format(profile.wins * 100.0 / total) else "0%"

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = ChessColors.BgPanel,
        title = null,
        text = {
            Column(
                modifier = Modifier.fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    UserAvatar(avatarB64 = profile.avatarB64, size = 60.dp)
                    Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(
                            text = profile.displayName.ifBlank { profile.username },
                            color = Color.White,
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Bold,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        Text(
                            text = "Tài khoản: ${profile.username}",
                            color = ChessColors.TextMuted,
                            fontSize = 11.sp
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Box(
                                modifier = Modifier
                                    .background(ChessColors.BgItem, RoundedCornerShape(4.dp))
                                    .padding(horizontal = 8.dp, vertical = 2.dp)
                            ) {
                                Text(
                                    text = "Elo ${profile.elo}",
                                    color = ChessColors.AccentGreen,
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.Bold
                                )
                            }
                            if (profile.isBanned) {
                                Box(
                                    modifier = Modifier
                                        .background(Color(0xFF59201C), RoundedCornerShape(4.dp))
                                        .padding(horizontal = 8.dp, vertical = 2.dp)
                                ) {
                                    Text(
                                        text = "Đã khóa",
                                        color = Color(0xFFF1948A),
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.Bold
                                    )
                                }
                            } else if (profile.role == "admin") {
                                Box(
                                    modifier = Modifier
                                        .background(Color(0xFF2D4A22), RoundedCornerShape(4.dp))
                                        .padding(horizontal = 8.dp, vertical = 2.dp)
                                ) {
                                    Text(
                                        text = "Quản trị",
                                        color = Color(0xFFA9DFBF),
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.Bold
                                    )
                                }
                            }
                        }
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    StatMiniTile("Thắng", profile.wins.toString(), ChessColors.AccentGreen, Modifier.weight(1f))
                    StatMiniTile("Hòa", profile.draws.toString(), ChessColors.TextMuted, Modifier.weight(1f))
                    StatMiniTile("Thua", profile.losses.toString(), Color(0xFFE74C3C), Modifier.weight(1f))
                    StatMiniTile("Tỷ lệ", winRate, Color.White, Modifier.weight(1f))
                }

                if (profile.bio.isNotBlank()) {
                    Text(
                        text = profile.bio,
                        color = ChessColors.TextPrimary,
                        fontSize = 12.sp,
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(ChessColors.BgItem, RoundedCornerShape(6.dp))
                            .padding(8.dp)
                    )
                }

                if (games.isNotEmpty()) {
                    Text(
                        text = "Các ván đấu gần đây",
                        color = Color.White,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold
                    )
                    LazyColumn(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(148.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        items(games.take(8)) { g ->
                            val resTxt = when (g.winner) {
                                "white" -> "Trắng thắng"
                                "black" -> "Đen thắng"
                                else -> "Hòa"
                            }
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .background(ChessColors.BgItem, RoundedCornerShape(5.dp))
                                    .padding(horizontal = 8.dp, vertical = 6.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(
                                        text = "${g.whitePlayer} đấu ${g.blackPlayer}",
                                        color = ChessColors.TextPrimary,
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                    Text(
                                        text = formatTerminationVi(g.termination),
                                        color = ChessColors.TextMuted,
                                        fontSize = 10.sp
                                    )
                                }
                                Text(
                                    text = resTxt,
                                    color = ChessColors.AccentGreen,
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.Bold
                                )
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = onDismiss,
                colors = ButtonDefaults.buttonColors(containerColor = ChessColors.ButtonNormal)
            ) {
                Text("Đóng", color = Color.White, fontWeight = FontWeight.Bold)
            }
        }
    )
}

@Composable
private fun StatMiniTile(label: String, value: String, valueColor: Color, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .background(ChessColors.BgItem, RoundedCornerShape(6.dp))
            .padding(vertical = 6.dp, horizontal = 4.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(value, color = valueColor, fontSize = 13.sp, fontWeight = FontWeight.Bold)
        Text(label, color = ChessColors.TextMuted, fontSize = 10.sp)
    }
}
