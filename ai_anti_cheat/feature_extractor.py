"""
Feature Extractor cho hệ thống AI Anti-Cheat.
Trích xuất 4 nhóm đặc trưng cốt lõi từ PGN ván đấu:
  1. Engine Agreement Rate (Top-1, Top-2, Top-3 match rate)
  2. Centipawn Loss (ACPL & CPL Variance)
  3. Move Time Variance (độ lệch chuẩn & tính đều đặn kiểu robot)
  4. Blunder Rate in Tactical Crisis (tỷ lệ sai lầm trong thế cờ căng thẳng)
Hỗ trợ Stockfish UCI (depth 12-14) hoặc fallback sang bộ lượng giá nội bộ.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import io
import math
import shutil
from typing import Sequence

import chess
import chess.engine
import chess.pgn

from src.ai.evaluator import evaluate

FEATURE_NAMES: list[str] = [
    "top1_match_rate",
    "top2_match_rate",
    "top3_match_rate",
    "acpl",
    "cpl_std",
    "move_time_std",
    "robotic_time_ratio",
    "crisis_blunder_rate",
]


@dataclass
class CheatFeatures:
    top1_match_rate: float
    top2_match_rate: float
    top3_match_rate: float
    acpl: float
    cpl_std: float
    move_time_std: float
    robotic_time_ratio: float
    crisis_blunder_rate: float

    def to_vector(self) -> list[float]:
        return [
            self.top1_match_rate,
            self.top2_match_rate,
            self.top3_match_rate,
            self.acpl,
            self.cpl_std,
            self.move_time_std,
            self.robotic_time_ratio,
            self.crisis_blunder_rate,
        ]

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


def _eval_for_color(board: chess.Board, color: chess.Color) -> int:
    score = evaluate(board)
    return score if color == chess.WHITE else -score


def _rank_moves_internal(board: chess.Board, color: chess.Color) -> list[tuple[chess.Move, int]]:
    """Xếp hạng nước đi bằng tìm kiếm 2-ply nội bộ (dùng khi không có Stockfish binary)."""
    scored: list[tuple[chess.Move, int]] = []
    for move in board.legal_moves:
        board.push(move)
        if board.is_checkmate():
            val = 999_999
        elif board.is_game_over():
            val = 0
        else:
            # 1-ply opponent best reply
            opp_best = -1_000_000
            for opp_m in list(board.legal_moves)[:18]:
                board.push(opp_m)
                s = -_eval_for_color(board, color)
                board.pop()
                if s > opp_best:
                    opp_best = s
            val = -opp_best if opp_best > -1_000_000 else _eval_for_color(board, color)
        board.pop()
        scored.append((move, val))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored


def _find_stockfish(explicit_path: str | None = None) -> str | None:
    if explicit_path:
        return explicit_path
    return shutil.which("stockfish")


def extract_features_from_pgn(
    pgn_text: str,
    target_color: chess.Color = chess.WHITE,
    move_times: Sequence[float] | None = None,
    stockfish_path: str | None = None,
    depth: int = 12,
) -> CheatFeatures:
    """Trích xuất 4 nhóm đặc trưng Anti-Cheat từ chuỗi PGN cho một bên."""
    game = chess.pgn.read_game(io.StringIO(pgn_text or ""))
    if game is None:
        return CheatFeatures(0.0, 0.0, 0.0, 120.0, 80.0, 3.0, 0.0, 0.25)

    board = game.board()
    sf_bin = _find_stockfish(stockfish_path)
    engine = None
    if sf_bin:
        try:
            engine = chess.engine.SimpleEngine.popen_uci(sf_bin)
        except Exception:
            engine = None

    top1_hits = 0
    top2_hits = 0
    top3_hits = 0
    cpls: list[float] = []
    crisis_total = 0
    crisis_blunders = 0
    total_moves = 0

    try:
        for ply_idx, move in enumerate(game.mainline_moves()):
            if move not in board.legal_moves:
                break
            if board.turn == target_color and ply_idx >= 6:  # bỏ qua 3 nước khai cuộc đầu
                total_moves += 1
                if engine is not None:
                    infos = engine.analyse(
                        board,
                        chess.engine.Limit(depth=depth),
                        multipv=3,
                    )
                    top_moves = [inf["pv"][0] for inf in infos if inf.get("pv")]
                    best_cp = infos[0]["score"].pov(target_color).score(mate_score=10_000) or 0
                    second_cp = (
                        infos[1]["score"].pov(target_color).score(mate_score=10_000)
                        if len(infos) > 1
                        else best_cp - 100
                    ) or 0

                    board.push(move)
                    played_info = engine.analyse(board, chess.engine.Limit(depth=max(8, depth - 2)))
                    played_cp = played_info["score"].pov(target_color).score(mate_score=10_000) or 0
                    board.pop()
                else:
                    ranked = _rank_moves_internal(board, target_color)
                    top_moves = [m for m, _ in ranked[:3]]
                    best_cp = ranked[0][1] if ranked else 0
                    second_cp = ranked[1][1] if len(ranked) > 1 else best_cp - 100
                    played_cp = next((v for m, v in ranked if m == move), best_cp - 150)
                    board.push(move)
                    board.pop()

                # Nhóm 1: Engine Agreement Rate
                if top_moves and move == top_moves[0]:
                    top1_hits += 1
                if move in top_moves[:2]:
                    top2_hits += 1
                if move in top_moves[:3]:
                    top3_hits += 1

                # Nhóm 2: Centipawn Loss (giới hạn tối đa 1000 cp/nước)
                cpl = float(max(0, min(1000, best_cp - played_cp)))
                cpls.append(cpl)

                # Nhóm 4: Blunder trong thế cờ chiến thuật căng thẳng
                # Thế cờ căng thẳng: chênh lệch giữa nước tốt nhất và nước thứ 2 >= 80 cp
                if (best_cp - second_cp) >= 80:
                    crisis_total += 1
                    if cpl >= 200:
                        crisis_blunders += 1

            board.push(move)
    finally:
        if engine is not None:
            engine.quit()

    if total_moves == 0:
        return CheatFeatures(0.0, 0.0, 0.0, 80.0, 50.0, 2.5, 0.0, 0.0)

    acpl = sum(cpls) / len(cpls)
    mean_cpl = acpl
    cpl_std = math.sqrt(sum((x - mean_cpl) ** 2 for x in cpls) / len(cpls))

    # Nhóm 3: Move Time Variance
    if move_times and len(move_times) >= 2:
        t_mean = sum(move_times) / len(move_times)
        move_time_std = math.sqrt(sum((t - t_mean) ** 2 for t in move_times) / len(move_times))
        # Tỷ lệ nước đi có thời gian nằm sát quanh mức 2.0s - 4.5s (nhịp robot copy-paste)
        robotic_hits = sum(1 for t in move_times if abs(t - t_mean) <= 0.8)
        robotic_ratio = robotic_hits / len(move_times)
    else:
        # Nếu PGN không có clock, đặt giá trị trung tính
        move_time_std = 2.5
        robotic_ratio = 0.25

    crisis_blunder_rate = (crisis_blunders / crisis_total) if crisis_total > 0 else 0.0

    return CheatFeatures(
        top1_match_rate=round(top1_hits / total_moves, 4),
        top2_match_rate=round(top2_hits / total_moves, 4),
        top3_match_rate=round(top3_hits / total_moves, 4),
        acpl=round(acpl, 2),
        cpl_std=round(cpl_std, 2),
        move_time_std=round(move_time_std, 3),
        robotic_time_ratio=round(robotic_ratio, 4),
        crisis_blunder_rate=round(crisis_blunder_rate, 4),
    )
