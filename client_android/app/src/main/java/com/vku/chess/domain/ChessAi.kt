package com.vku.chess.domain

import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import kotlin.math.max
import kotlin.math.min
import kotlin.random.Random

object ChessAi {
    private const val INF = 1_000_000
    private const val CHECKMATE = 999_999

    private fun pieceValue(type: PieceType): Int = when (type) {
        PieceType.PAWN -> 100
        PieceType.KNIGHT -> 320
        PieceType.BISHOP -> 330
        PieceType.ROOK -> 500
        PieceType.QUEEN -> 900
        PieceType.KING -> 20_000
        else -> 0
    }

    private val pawnPst = intArrayOf(
        0, 0, 0, 0, 0, 0, 0, 0,
        50, 50, 50, 50, 50, 50, 50, 50,
        10, 10, 20, 30, 30, 20, 10, 10,
        5, 5, 10, 25, 25, 10, 5, 5,
        0, 0, 0, 20, 20, 0, 0, 0,
        5, -5, -10, 0, 0, -10, -5, 5,
        5, 10, 10, -20, -20, 10, 10, 5,
        0, 0, 0, 0, 0, 0, 0, 0
    )

    private val knightPst = intArrayOf(
        -50, -40, -30, -30, -30, -30, -40, -50,
        -40, -20, 0, 0, 0, 0, -20, -40,
        -30, 0, 10, 15, 15, 10, 0, -30,
        -30, 5, 15, 20, 20, 15, 5, -30,
        -30, 0, 15, 20, 20, 15, 0, -30,
        -30, 5, 10, 15, 15, 10, 5, -30,
        -40, -20, 0, 5, 5, 0, -20, -40,
        -50, -40, -30, -30, -30, -30, -40, -50
    )

    private val bishopPst = intArrayOf(
        -20, -10, -10, -10, -10, -10, -10, -20,
        -10, 0, 0, 0, 0, 0, 0, -10,
        -10, 0, 5, 10, 10, 5, 0, -10,
        -10, 5, 5, 10, 10, 5, 5, -10,
        -10, 0, 10, 10, 10, 10, 0, -10,
        -10, 10, 10, 10, 10, 10, 10, -10,
        -10, 5, 0, 0, 0, 0, 5, -10,
        -20, -10, -10, -10, -10, -10, -10, -20
    )

    private val kingPst = intArrayOf(
        -30, -40, -40, -50, -50, -40, -40, -30,
        -30, -40, -40, -50, -50, -40, -40, -30,
        -30, -40, -40, -50, -50, -40, -40, -30,
        -30, -40, -40, -50, -50, -40, -40, -30,
        -20, -30, -30, -40, -40, -30, -30, -20,
        -10, -20, -20, -20, -20, -20, -20, -10,
        20, 20, 0, 0, 0, 0, 20, 20,
        20, 30, 10, 0, 0, 10, 30, 20
    )

    private fun pstBonus(type: PieceType, side: Side, sq: Square): Int {
        val file = sq.file.ordinal
        val rank = sq.rank.ordinal
        val idx = if (side == Side.WHITE) (7 - rank) * 8 + file else rank * 8 + file
        return when (type) {
            PieceType.PAWN -> pawnPst[idx]
            PieceType.KNIGHT -> knightPst[idx]
            PieceType.BISHOP -> bishopPst[idx]
            PieceType.KING -> kingPst[idx]
            else -> 0
        }
    }

    private fun evaluate(board: Board): Int {
        if (board.isMated) {
            return if (board.sideToMove == Side.WHITE) -CHECKMATE else CHECKMATE
        }
        if (board.isDraw || board.isStaleMate || board.isInsufficientMaterial) {
            return 0
        }
        var score = 0
        for (sq in Square.values()) {
            if (sq == Square.NONE) continue
            val piece = board.getPiece(sq)
            if (piece == Piece.NONE) continue
            val type = piece.pieceType ?: continue
            val side = piece.pieceSide ?: continue
            val valPiece = pieceValue(type) + pstBonus(type, side, sq)
            score += if (side == Side.WHITE) valPiece else -valPiece
        }
        return score
    }

    private fun orderMoves(board: Board, moves: List<Move>): List<Move> {
        return moves.sortedByDescending { move ->
            var s = 0
            val captured = board.getPiece(move.to)
            if (captured != Piece.NONE) {
                val attacker = board.getPiece(move.from)
                s += 10 * pieceValue(captured.pieceType) - pieceValue(attacker.pieceType)
            }
            if (move.promotion != Piece.NONE) {
                s += pieceValue(move.promotion.pieceType)
            }
            s
        }
    }

    private fun alphabeta(
        board: Board,
        depth: Int,
        alphaInit: Int,
        betaInit: Int,
        maximizing: Boolean
    ): Int {
        if (board.isMated) {
            return if (maximizing) -CHECKMATE - depth else CHECKMATE + depth
        }
        if (board.isDraw || board.isStaleMate || board.isInsufficientMaterial) {
            return 0
        }
        if (depth <= 0) {
            return evaluate(board)
        }

        val moves = orderMoves(board, board.legalMoves())
        var alpha = alphaInit
        var beta = betaInit

        if (maximizing) {
            var best = -INF
            for (move in moves) {
                board.doMove(move)
                val v = alphabeta(board, depth - 1, alpha, beta, false)
                board.undoMove()
                best = max(best, v)
                alpha = max(alpha, v)
                if (beta <= alpha) break
            }
            return best
        } else {
            var best = INF
            for (move in moves) {
                board.doMove(move)
                val v = alphabeta(board, depth - 1, alpha, beta, true)
                board.undoMove()
                best = min(best, v)
                beta = min(beta, v)
                if (beta <= alpha) break
            }
            return best
        }
    }

    fun chooseMove(fen: String, level: Int): Move? {
        val board = Board()
        board.loadFromFen(fen)
        val moves = orderMoves(board, board.legalMoves())
        if (moves.isEmpty()) return null

        if (level == AiLevel.BEGINNER && Random.nextFloat() < 0.45f) {
            return moves.random()
        }

        val depth = AiLevel.depthFor(level)
        val maximizing = board.sideToMove == Side.WHITE
        var bestMove = moves.first()
        var bestScore = if (maximizing) -INF else INF

        for (move in moves) {
            board.doMove(move)
            val score = alphabeta(board, depth - 1, -INF, INF, !maximizing)
            board.undoMove()
            if (maximizing && score > bestScore) {
                bestScore = score
                bestMove = move
            } else if (!maximizing && score < bestScore) {
                bestScore = score
                bestMove = move
            }
        }
        return bestMove
    }
}
