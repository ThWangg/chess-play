package com.vku.chess.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.imageResource
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.File
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Rank
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import com.vku.chess.R
import com.vku.chess.domain.ChessColors
import kotlin.math.roundToInt

@Composable
fun ChessBoardView(
    fen: String,
    flip: Boolean,
    allowedSide: Side?,
    lastMove: Move?,
    onMoveAttempt: (from: Square, to: Square, promotion: PieceType?) -> Unit,
    modifier: Modifier = Modifier
) {
    val board = remember(fen) { Board().apply { loadFromFen(fen) } }
    val legalMoves = remember(fen) { board.legalMoves() }
    val textMeasurer = rememberTextMeasurer()

    val pieceBitmaps = mapOf(
        Piece.WHITE_KING to ImageBitmap.imageResource(R.drawable.piece_wk),
        Piece.WHITE_QUEEN to ImageBitmap.imageResource(R.drawable.piece_wq),
        Piece.WHITE_ROOK to ImageBitmap.imageResource(R.drawable.piece_wr),
        Piece.WHITE_BISHOP to ImageBitmap.imageResource(R.drawable.piece_wb),
        Piece.WHITE_KNIGHT to ImageBitmap.imageResource(R.drawable.piece_wn),
        Piece.WHITE_PAWN to ImageBitmap.imageResource(R.drawable.piece_wp),
        Piece.BLACK_KING to ImageBitmap.imageResource(R.drawable.piece_bk),
        Piece.BLACK_QUEEN to ImageBitmap.imageResource(R.drawable.piece_bq),
        Piece.BLACK_ROOK to ImageBitmap.imageResource(R.drawable.piece_br),
        Piece.BLACK_BISHOP to ImageBitmap.imageResource(R.drawable.piece_bb),
        Piece.BLACK_KNIGHT to ImageBitmap.imageResource(R.drawable.piece_bn),
        Piece.BLACK_PAWN to ImageBitmap.imageResource(R.drawable.piece_bp)
    )

    var selectedSq by remember(fen) { mutableStateOf<Square?>(null) }
    var dragFromSq by remember(fen) { mutableStateOf<Square?>(null) }
    var dragPos by remember(fen) { mutableStateOf<Offset?>(null) }
    var pendingPromotion by remember { mutableStateOf<Pair<Square, Square>?>(null) }

    val legalDsts: Set<Square> = remember(selectedSq, fen) {
        if (selectedSq == null) emptySet()
        else legalMoves.filter { it.from == selectedSq }.map { it.to }.toSet()
    }

    fun xyToSquare(x: Float, y: Float, sqSize: Float): Square? {
        val col = (x / sqSize).toInt()
        val row = (y / sqSize).toInt()
        if (col !in 0..7 || row !in 0..7) return null
        val fileIdx = if (!flip) col else 7 - col
        val rankIdx = if (!flip) 7 - row else row
        return Square.encode(Rank.allRanks[rankIdx], File.allFiles[fileIdx])
    }

    fun tryMoveOrPromote(from: Square, to: Square) {
        val piece = board.getPiece(from)
        if (piece == Piece.NONE) return
        val needsPromo = piece.pieceType == PieceType.PAWN &&
            ((piece.pieceSide == Side.WHITE && to.rank == Rank.RANK_8) ||
                (piece.pieceSide == Side.BLACK && to.rank == Rank.RANK_1))

        if (!legalMoves.any { it.from == from && it.to == to }) return

        if (needsPromo) {
            pendingPromotion = from to to
        } else {
            onMoveAttempt(from, to, null)
            selectedSq = null
        }
    }

    Box(
        modifier = modifier
            .fillMaxWidth()
            .aspectRatio(1f)
            .background(ChessColors.BgPanel, RoundedCornerShape(6.dp))
            .padding(2.dp)
    ) {
        Canvas(
            modifier = Modifier
                .fillMaxSize()
                .pointerInput(fen, flip, allowedSide) {
                    detectTapGestures { offset ->
                        val sqSize = size.width / 8f
                        val sq = xyToSquare(offset.x, offset.y, sqSize) ?: return@detectTapGestures
                        if (allowedSide != null && board.sideToMove != allowedSide) return@detectTapGestures

                        val curSel = selectedSq
                        if (curSel != null && sq in legalDsts) {
                            tryMoveOrPromote(curSel, sq)
                            return@detectTapGestures
                        }

                        val piece = board.getPiece(sq)
                        selectedSq = if (piece != Piece.NONE && piece.pieceSide == board.sideToMove) {
                            sq
                        } else {
                            null
                        }
                    }
                }
                .pointerInput(fen, flip, allowedSide) {
                    detectDragGestures(
                        onDragStart = { offset ->
                            if (allowedSide != null && board.sideToMove != allowedSide) return@detectDragGestures
                            val sqSize = size.width / 8f
                            val sq = xyToSquare(offset.x, offset.y, sqSize) ?: return@detectDragGestures
                            val piece = board.getPiece(sq)
                            if (piece != Piece.NONE && piece.pieceSide == board.sideToMove) {
                                dragFromSq = sq
                                selectedSq = sq
                                dragPos = offset
                            }
                        },
                        onDrag = { change, _ ->
                            if (dragFromSq != null) {
                                change.consume()
                                dragPos = change.position
                            }
                        },
                        onDragEnd = {
                            val from = dragFromSq
                            val pos = dragPos
                            val sqSize = size.width / 8f
                            if (from != null && pos != null) {
                                val to = xyToSquare(pos.x, pos.y, sqSize)
                                if (to != null && to != from && legalMoves.any { it.from == from && it.to == to }) {
                                    tryMoveOrPromote(from, to)
                                }
                            }
                            dragFromSq = null
                            dragPos = null
                        },
                        onDragCancel = {
                            dragFromSq = null
                            dragPos = null
                        }
                    )
                }
        ) {
            val sqSize = size.width / 8f
            val kingInCheckSq = if (board.isKingAttacked) {
                board.getKingSquare(board.sideToMove)
            } else null

            for (rankIdx in 0..7) {
                for (fileIdx in 0..7) {
                    val sq = Square.encode(Rank.allRanks[rankIdx], File.allFiles[fileIdx])
                    val col = if (!flip) fileIdx else 7 - fileIdx
                    val row = if (!flip) 7 - rankIdx else rankIdx
                    val topLeft = Offset(col * sqSize, row * sqSize)
                    val sqRect = Size(sqSize, sqSize)

                    val isLight = (fileIdx + rankIdx) % 2 == 1
                    drawRect(
                        color = if (isLight) ChessColors.SquareLight else ChessColors.SquareDark,
                        topLeft = topLeft,
                        size = sqRect
                    )

                    if (lastMove != null) {
                        if (sq == lastMove.from) {
                            drawRect(ChessColors.TraceFrom, topLeft, sqRect)
                        } else if (sq == lastMove.to) {
                            drawRect(ChessColors.TraceTo, topLeft, sqRect)
                        }
                    }

                    if (sq == selectedSq) {
                        drawRect(ChessColors.SelectHighlight, topLeft, sqRect)
                    }
                    if (sq == kingInCheckSq) {
                        drawRect(ChessColors.CheckHighlight, topLeft, sqRect)
                    }

                    if (sq != dragFromSq) {
                        val bmp = pieceBitmaps[board.getPiece(sq)]
                        if (bmp != null) {
                            drawPieceBitmap(bmp, topLeft, sqSize)
                        }
                    }

                    if (sq in legalDsts) {
                        val hasEnemy = board.getPiece(sq) != Piece.NONE
                        val center = Offset(topLeft.x + sqSize / 2f, topLeft.y + sqSize / 2f)
                        if (hasEnemy) {
                            drawCircle(
                                color = ChessColors.LegalDot,
                                radius = sqSize * 0.44f,
                                center = center,
                                style = Stroke(width = sqSize * 0.08f)
                            )
                        } else {
                            drawCircle(
                                color = ChessColors.LegalDot,
                                radius = sqSize * 0.16f,
                                center = center
                            )
                        }
                    }
                }
            }

            drawCoordinates(textMeasurer, sqSize, flip)

            val draggingSq = dragFromSq
            val curDrag = dragPos
            if (draggingSq != null && curDrag != null) {
                val bmp = pieceBitmaps[board.getPiece(draggingSq)]
                if (bmp != null) {
                    drawPieceBitmap(
                        bmp,
                        Offset(curDrag.x - sqSize / 2f, curDrag.y - sqSize / 2f),
                        sqSize
                    )
                }
            }
        }
    }

    pendingPromotion?.let { (from, to) ->
        AlertDialog(
            onDismissRequest = { pendingPromotion = null },
            containerColor = ChessColors.BgPanel,
            titleContentColor = ChessColors.TextPrimary,
            title = { Text("Phong cấp tốt", fontWeight = FontWeight.Bold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        listOf(PieceType.QUEEN to "Hậu", PieceType.ROOK to "Xe").forEach { (pt, label) ->
                            Button(
                                onClick = {
                                    onMoveAttempt(from, to, pt)
                                    pendingPromotion = null
                                    selectedSq = null
                                },
                                modifier = Modifier.weight(1f),
                                colors = ButtonDefaults.buttonColors(containerColor = ChessColors.ButtonNormal)
                            ) { Text(label, color = ChessColors.TextPrimary) }
                        }
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        listOf(PieceType.BISHOP to "Tượng", PieceType.KNIGHT to "Mã").forEach { (pt, label) ->
                            Button(
                                onClick = {
                                    onMoveAttempt(from, to, pt)
                                    pendingPromotion = null
                                    selectedSq = null
                                },
                                modifier = Modifier.weight(1f),
                                colors = ButtonDefaults.buttonColors(containerColor = ChessColors.ButtonNormal)
                            ) { Text(label, color = ChessColors.TextPrimary) }
                        }
                    }
                }
            },
            confirmButton = {}
        )
    }
}

private fun DrawScope.drawPieceBitmap(bmp: ImageBitmap, topLeft: Offset, sqSize: Float) {
    val pad = (sqSize * 0.05f).roundToInt()
    val drawSize = (sqSize - pad * 2).roundToInt().coerceAtLeast(1)
    drawImage(
        image = bmp,
        dstOffset = IntOffset(topLeft.x.roundToInt() + pad, topLeft.y.roundToInt() + pad),
        dstSize = IntSize(drawSize, drawSize)
    )
}

private fun DrawScope.drawCoordinates(
    textMeasurer: TextMeasurer,
    sqSize: Float,
    flip: Boolean
) {
    val files = "abcdefgh"
    val ranks = "12345678"
    val fontSizeSp = (sqSize * 0.165f / density).coerceIn(7f, 10f).sp

    for (i in 0..7) {
        val fileIdx = if (!flip) i else 7 - i
        val rankIdx = if (!flip) 7 - i else i
        val bottomRank = if (!flip) 0 else 7
        val leftFile = if (!flip) 0 else 7

        val isLightBottom = (fileIdx + bottomRank) % 2 == 1
        val fileColor = if (isLightBottom) ChessColors.SquareDark else ChessColors.SquareLight
        val fileText = textMeasurer.measure(
            text = files[fileIdx].toString(),
            style = TextStyle(color = fileColor, fontSize = fontSizeSp, fontWeight = FontWeight.Bold)
        )
        drawText(
            textLayoutResult = fileText,
            topLeft = Offset(
                (i + 1) * sqSize - fileText.size.width - sqSize * 0.06f,
                8 * sqSize - fileText.size.height - sqSize * 0.04f
            )
        )

        val isLightLeft = (leftFile + rankIdx) % 2 == 1
        val rankColor = if (isLightLeft) ChessColors.SquareDark else ChessColors.SquareLight
        val rankText = textMeasurer.measure(
            text = ranks[rankIdx].toString(),
            style = TextStyle(color = rankColor, fontSize = fontSizeSp, fontWeight = FontWeight.Bold)
        )
        drawText(
            textLayoutResult = rankText,
            topLeft = Offset(sqSize * 0.06f, i * sqSize + sqSize * 0.04f)
        )
    }
}
