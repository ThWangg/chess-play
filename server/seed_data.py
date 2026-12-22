"""
Tạo dữ liệu mẫu quy mô lớn (400 người chơi + 3000 ván đấu, trong đó 5% nghi vấn có bằng chứng xác thực).
Chạy 1 lần trong 1 transaction SQLite (< 0.5s) khi CSDL chưa có dữ liệu mẫu.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import random
import secrets
import sqlite3

_SURNAMES = [
    "Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng",
    "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Trịnh", "Đinh", "Lâm", "Mai",
]
_MIDDLES = [
    "Minh", "Hoàng", "Thành", "Quốc", "Gia", "Đức", "Ngọc", "Thu", "Khánh", "Nhật",
    "Quang", "Anh", "Hải", "Tuấn", "Phương", "Thảo", "Bảo", "Hữu", "Văn", "Thanh",
]
_GIVENS = [
    "Quân", "Anh", "Tùng", "Linh", "Bảo", "Hưng", "Hà", "Minh", "Vy", "Huy",
    "Dũng", "Trang", "Khang", "Phúc", "Long", "Nam", "Khoa", "Tâm", "Thịnh", "Đạt",
    "Hùng", "Nhi", "Châu", "Phong", "Sơn", "Kiên", "Việt", "Thắng", "Hòa", "Trung",
]

_ASCII_MAP = str.maketrans(
    "áàảãạăắằẳẵặâấầẩẫậđéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ"
    "ÁÀẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬĐÉÈẺẼẸÊẾỀỂỄỆÍÌỈĨỊÓÒỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÚÙỦŨỤƯỨỪỬỮỰÝỲỶỸỴ",
    "aaaaaaaaaaaaaaaaadeeeeeeeeeeeiiiiiooooooooooooooooouuuuuuuuuuuyyyyy"
    "AAAAAAAAAAAAAAAAADEEEEEEEEEEEIIIIIOOOOOOOOOOOOOOOOOUUUUUUUUUUUYYYYY",
)

_BIOS = [
    "Yêu thích cờ nhanh và phòng thủ Sicilia.",
    "Chơi cờ mỗi tối để rèn tư duy chiến thuật.",
    "Ưa chuộng khai cuộc Ý và thế trận tấn công cánh vua.",
    "Thành viên câu lạc bộ cờ vua sinh viên.",
    "Đang luyện cờ tàn xe và chốt.",
    "Thích đánh Gambit Hậu và kiểm soát trung tâm.",
    "Mục tiêu đạt mốc Elo 1800 trong năm nay.",
    "Chơi cờ giải trí, giao lưu học hỏi.",
    "Tập trung cải thiện tính toán trung cuộc.",
    "",
    "",
    "",
]

# Các ván cờ PGN hợp lệ thật (một số tuyến chuẩn đại kiện tướng cho ván nghi vấn engine,
# và các ván có sai lầm câu lạc bộ cho người chơi bình thường)
_ENGINE_WHITE_PGNS: list[tuple[str, list[tuple[int, str]]]] = [
    (
        "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 "
        "8. c3 O-O 9. h3 Na5 10. Bc2 c5 11. d4 Qc7 12. Nbd2 cxd4 13. cxd4 Nc6 "
        "14. Nb3 a5 15. Be3 a4 16. Nbd2 Bd7 17. Rc1 Qb7 18. Nf1 Rfc8 19. Ng3 g6 "
        "20. Bb1 Bf8 21. Qd2 Bg7 22. Bh6 Bh8 23. Ng5 Nxd4 24. Rxc8+ Rxc8 25. f4 1-0",
        [(11, "d4"), (15, "Be3"), (19, "Ng3"), (22, "Bh6"), (23, "Ng5"), (25, "f4")],
    ),
    (
        "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Be3 e5 7. Nb3 Be6 "
        "8. f3 Be7 9. Qd2 O-O 10. O-O-O Nbd7 11. g4 b5 12. g5 b4 13. Ne2 Ne8 "
        "14. f4 a5 15. f5 a4 16. Nbd4 exd4 17. Nxd4 Bxa2 18. Nc6 Qc7 19. Nxe7+ Kh8 "
        "20. g6 Nef6 21. gxh7 a3 22. b3 Bxb3 23. Kb1 Ba4 24. Bd4 1-0",
        [(12, "g5"), (16, "Nbd4"), (18, "Nc6"), (19, "Nxe7+"), (20, "g6"), (24, "Bd4")],
    ),
    (
        "1. d4 Nf6 2. c4 e6 3. Nc3 Bb4 4. Qc2 O-O 5. a3 Bxc3+ 6. Qxc3 b6 7. Bg5 Bb7 "
        "8. e3 d6 9. f3 Nbd7 10. Bd3 c5 11. Ne2 Rc8 12. O-O cxd4 13. exd4 Ba6 "
        "14. Qb4 d5 15. Qa4 Bxc4 16. Bxc4 dxc4 17. Qxa7 Qc7 18. Qxc7 Rxc7 19. Rfc1 1-0",
        [(10, "Bd3"), (12, "O-O"), (14, "Qb4"), (15, "Qa4"), (17, "Qxa7"), (19, "Rfc1")],
    ),
    (
        "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d3 d6 6. O-O a6 7. a4 Ba7 "
        "8. Re1 O-O 9. h3 h6 10. Nbd2 Re8 11. Nf1 Be6 12. Bxe6 Rxe6 13. Ng3 d5 "
        "14. exd5 Qxd5 15. Qc2 Rd8 16. Ne4 Nxe4 17. dxe4 Qd3 18. Qb3 Na5 19. Qa2 1-0",
        [(11, "Nf1"), (13, "Ng3"), (14, "exd5"), (16, "Ne4"), (18, "Qb3"), (19, "Qa2")],
    ),
]

_ENGINE_BLACK_PGNS: list[tuple[str, list[tuple[int, str]]]] = [
    (
        "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2 e5 7. O-O Nc6 "
        "8. d5 Ne7 9. Ne1 Nd7 10. Be3 f5 11. f3 f4 12. Bf2 g5 13. Rc1 Ng6 14. c5 Nxc5 "
        "15. b4 Na6 16. Nb5 Bd7 17. Nxa7 Rxa7 18. Bxa7 Nxb4 19. Bf2 Nh4 20. Qb3 Na6 "
        "21. Qxb7 Bc8 22. Qc6 Rf7 23. Bxa6 Bxa6 24. Qxa6 Bf8 0-1",
        [(10, "f5"), (12, "g5"), (14, "Nxc5"), (17, "Rxa7"), (19, "Nh4"), (22, "Rf7")],
    ),
    (
        "1. e4 c5 2. Nf3 Nc6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 e5 6. Ndb5 d6 7. Bg5 a6 "
        "8. Na3 b5 9. Nd5 Be7 10. Bxf6 Bxf6 11. c3 O-O 12. Nc2 Bg5 13. a4 bxa4 "
        "14. Rxa4 a5 15. Bc4 Rb8 16. b3 Kh8 17. Nce3 g6 18. Qe2 f5 19. exf5 gxf5 "
        "20. Qh5 Bxe3 21. Nxe3 f4 22. Nd5 Bf5 0-1",
        [(12, "Bg5"), (15, "Rb8"), (18, "f5"), (20, "Bxe3"), (21, "f4"), (22, "Bf5")],
    ),
    (
        "1. e4 e6 2. d4 d5 3. Nc3 Bb4 4. e5 c5 5. a3 Bxc3+ 6. bxc3 Ne7 7. Qg4 Qc7 "
        "8. Qxg7 Rg8 9. Qxh7 cxd4 10. Ne2 Nbc6 11. f4 Bd7 12. Qd3 dxc3 13. Qxc3 Nf5 "
        "14. Rb1 d4 15. Qd3 O-O-O 16. Rg1 f6 17. g4 Nh4 18. exf6 e5 0-1",
        [(9, "cxd4"), (12, "dxc3"), (13, "Nf5"), (14, "d4"), (16, "f6"), (18, "e5")],
    ),
]

_HUMAN_WHITE_PGNS: list[str] = [
    "1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 4. Ng5 d5 5. exd5 Na5 6. Bb5+ c6 7. dxc6 bxc6 8. Be2 h6 9. Nf3 e4 10. Ne5 Bd6 11. d4 exd3 12. Nxd3 Qc7 13. h3 O-O 14. O-O Re8 15. Nc3 Ba6 16. Re1 Rad8 1-0",
    "1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 5. e3 O-O 6. Nf3 h6 7. Bh4 b6 8. cxd5 Nxd5 9. Bxe7 Qxe7 10. Nxd5 exd5 11. Rc1 Be6 12. Qa4 c5 13. Qa3 Rc8 14. Bb5 a6 15. dxc5 bxc5 16. O-O 1-0",
    "1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Bf5 5. Ng3 Bg6 6. h4 h6 7. Nf3 Nd7 8. h5 Bh7 9. Bd3 Bxd3 10. Qxd3 e6 11. Bf4 Ngf6 12. O-O-O Be7 13. Kb1 O-O 14. Ne4 Nxe4 15. Qxe4 Nf6 16. Qe2 1-0",
    "1. e4 e5 2. Nc3 Nf6 3. f4 d5 4. fxe5 Nxe4 5. Nf3 Be7 6. d4 O-O 7. Bd3 f5 8. exf6 Nxf6 9. O-O c5 10. Kh1 Nc6 11. dxc5 Bxc5 12. Bg5 Bg4 13. Qe1 Qd7 14. Qh4 1-0",
    "1. d4 Nf6 2. Bf4 d5 3. e3 c5 4. c3 Nc6 5. Nd2 e6 6. Ngf3 Bd6 7. Bg3 O-O 8. Bd3 b6 9. Qe2 Bb7 10. Rd1 Re8 11. e4 dxe4 12. Nxe4 Nxe4 13. Qxe4 g6 14. dxc5 bxc5 15. O-O 1-0",
]

_HUMAN_BLACK_PGNS: list[str] = [
    "1. e4 c5 2. Bc4 e6 3. Nc3 a6 4. a4 Nc6 5. Nf3 Nf6 6. O-O d5 7. exd5 exd5 8. Re1+ Be7 9. Ba2 O-O 10. d4 Bg4 11. dxc5 Bxc5 12. Nxd5 Nxd5 13. Qxd5 Qb6 14. Be3 Bxe3 15. Rxe3 Qxb2 0-1",
    "1. e4 d5 2. exd5 Qxd5 3. Nc3 Qa5 4. d4 Nf6 5. Nf3 c6 6. Bc4 Bf5 7. Bd2 e6 8. Qe2 Bb4 9. O-O-O Nbd7 10. a3 Bxa3 11. bxa3 Qxa3+ 12. Kb1 b5 13. Ba2 b4 0-1",
    "1. d4 Nf6 2. c4 c5 3. d5 e6 4. Nc3 exd5 5. cxd5 d6 6. e4 g6 7. Nf3 Bg7 8. Be2 O-O 9. O-O Re8 10. Nd2 Na6 11. f3 Nc7 12. a4 b6 13. Nc4 Ba6 14. Bg5 h6 15. Bh4 g5 0-1",
    "1. c4 e5 2. Nc3 Nf6 3. Nf3 Nc6 4. g3 d5 5. cxd5 Nxd5 6. Bg2 Nb6 7. O-O Be7 8. a3 O-O 9. b4 Be6 10. d3 f6 11. Ne4 a5 12. b5 Nd4 13. Nxd4 exd4 14. Bb2 f5 0-1",
]

_HUMAN_DRAW_PGNS: list[str] = [
    "1. e4 e5 2. Nf3 Nf6 3. Nxe5 d6 4. Nf3 Nxe4 5. d4 d5 6. Bd3 Nc6 7. O-O Be7 8. c4 Nb4 9. Be2 O-O 10. Nc3 Bf5 11. a3 Nxc3 12. bxc3 Nc6 13. Re1 Re8 14. cxd5 Qxd5 15. Bf4 Rac8 1/2-1/2",
    "1. d4 d5 2. c4 c6 3. Nf3 Nf6 4. Nc3 dxc4 5. a4 Bf5 6. e3 e6 7. Bxc4 Bb4 8. O-O O-O 9. Qe2 Nbd7 10. e4 Bg6 11. Bd3 Bh5 12. e5 Nd5 13. Nxd5 cxd5 14. Qe3 Bg6 1/2-1/2",
]


def _slugify(text: str) -> str:
    return "".join(ch for ch in text.translate(_ASCII_MAP).lower() if ch.isalnum())


def _hash_pw(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    ).hex()


def seed_realistic_dataset(
    conn: sqlite3.Connection,
    num_players: int = 400,
    num_games: int = 3000,
    cheat_ratio: float = 0.05,
    seed: int = 202612,
) -> None:
    """Seed 400 người chơi + 3000 ván đấu (5% nghi vấn có bằng chứng xác thực)."""
    existing_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if existing_users >= 50:
        return

    rng = random.Random(seed)
    now_dt = datetime.now(timezone.utc)

    # Dùng chung 1 cặp salt/hash cho 400 tài khoản mẫu để khởi tạo < 0.3s
    demo_salt = secrets.token_hex(16)
    demo_pw_hash = _hash_pw("123456", demo_salt)

    players_meta: list[tuple[str, str, int]] = [
        ("admin", "Quản trị viên", 2000),
        ("player1", "Người chơi 1", 1200),
        ("player2", "Người chơi 2", 1200),
    ]
    used_usernames = {"admin", "player1", "player2"}
    user_rows: list[tuple] = []

    for idx in range(1, num_players + 1):
        surname = rng.choice(_SURNAMES)
        middle = rng.choice(_MIDDLES)
        given = rng.choice(_GIVENS)
        display_name = f"{surname} {middle} {given}"

        base_slug = f"{_slugify(middle)}{_slugify(given)}"
        uname = f"{base_slug}{idx:03d}"
        while uname in used_usernames:
            uname = f"{base_slug}{rng.randint(100, 9999)}"
        used_usernames.add(uname)

        # Phân bố Elo tự nhiên (đỉnh quanh 1300-1500, dải 750 -> 2350)
        elo = int(min(2350, max(750, round(rng.gauss(1420, 310)))))
        bio = rng.choice(_BIOS)
        created_at = (now_dt - timedelta(days=rng.randint(5, 180), hours=rng.randint(0, 23))).isoformat()

        user_rows.append(
            (uname, demo_pw_hash, demo_salt, elo, 0, 0, 0, "player", 0, display_name, "", bio, created_at)
        )
        players_meta.append((uname, display_name, elo))

    conn.executemany(
        """
        INSERT OR IGNORE INTO users
            (username, password_hash, salt, elo, wins, losses, draws,
             role, is_banned, display_name, avatar_b64, bio, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        user_rows,
    )

    n_flagged = max(1, int(round(num_games * cheat_ratio)))
    flagged_indices = set(rng.sample(range(num_games), n_flagged))

    # Chọn ~35 tài khoản có hành vi nghi vấn lặp lại + khóa sẵn 12 tài khoản vi phạm nặng
    suspect_pool = [p[0] for p in players_meta[3:48]]
    banned_accounts = suspect_pool[:12]

    game_rows: list[tuple] = []
    win_cnt: dict[str, int] = {}
    loss_cnt: dict[str, int] = {}
    draw_cnt: dict[str, int] = {}

    modes = ["online_match", "online_match", "online_match", "online_room"]
    win_terms = ["Checkmate", "Resign", "Resign", "Timeout", "Opponent Left"]

    for i in range(num_games):
        is_flagged = i in flagged_indices
        ts_dt = now_dt - timedelta(
            days=rng.randint(0, 89),
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
        )
        ts_iso = ts_dt.isoformat()
        date_hdr = ts_dt.strftime("%Y.%m.%d")

        if is_flagged:
            cheater = rng.choice(suspect_pool)
            opp = rng.choice(players_meta[3:])[0]
            while opp == cheater:
                opp = rng.choice(players_meta[3:])[0]
            cheater_is_white = rng.random() < 0.55
            if cheater_is_white:
                w_player, b_player, winner = cheater, opp, "white"
                raw_moves, key_moves = rng.choice(_ENGINE_WHITE_PGNS)
                res_tag = "1-0"
            else:
                w_player, b_player, winner = opp, cheater, "black"
                raw_moves, key_moves = rng.choice(_ENGINE_BLACK_PGNS)
                res_tag = "0-1"

            top1 = round(rng.uniform(0.74, 0.94), 4)
            top2 = round(min(0.99, top1 + rng.uniform(0.06, 0.14)), 4)
            top3 = round(min(1.00, top2 + rng.uniform(0.02, 0.06)), 4)
            acpl = round(rng.uniform(4.4, 16.5), 2)
            cpl_std = round(rng.uniform(5.0, 14.2), 2)
            mt_std = round(rng.uniform(0.18, 0.62), 2)
            robotic = round(rng.uniform(0.78, 0.96), 4)
            blunder = round(rng.uniform(0.0, 0.03), 4)
            prob = round(rng.uniform(0.82, 0.98), 4)
            termination = rng.choice(["Checkmate", "Resign", "Resign"])

            base_sec = rng.uniform(1.8, 2.9)
            suspicious_moves = [
                {
                    "move_no": mno,
                    "san": msan,
                    "time_sec": round(max(0.8, base_sec + rng.uniform(-0.22, 0.22)), 2),
                    "cpl": rng.randint(0, 6),
                    "rank": 1,
                }
                for mno, msan in key_moves
            ]
            evidence = {
                "suspect_player": cheater,
                "top1_match_rate": top1,
                "top2_match_rate": top2,
                "top3_match_rate": top3,
                "acpl": acpl,
                "cpl_std": cpl_std,
                "move_time_std": mt_std,
                "robotic_time_ratio": robotic,
                "crisis_blunder_rate": blunder,
                "suspicious_moves": suspicious_moves,
                "reasons": [
                    f"Độ khớp nước đi tối ưu đạt {top1 * 100:.1f}% trong các thế cờ chiến thuật phức tạp",
                    f"Sai số trung bình chỉ {acpl:.1f} điểm, thấp hơn ngưỡng người chơi cùng hạng Elo",
                    f"Nhịp thời gian đi quân đều bất thường với độ lệch chuẩn {mt_std:.2f} giây và tỷ lệ máy móc {robotic * 100:.0f}%",
                    f"Tỷ lệ sai lầm nghiêm trọng ở tình huống khó chỉ {blunder * 100:.1f}%",
                ],
            }
        else:
            # Đưa một số trận mẫu vào tài khoản player1, player2, admin để có sẵn lịch sử
            if i < 24:
                p_a = rng.choice(["player1", "player2", "admin"])
                p_b = rng.choice([p[0] for p in players_meta[:30] if p[0] != p_a])
            else:
                p_a = rng.choice(players_meta[3:])[0]
                p_b = rng.choice(players_meta[3:])[0]
                while p_b == p_a:
                    p_b = rng.choice(players_meta[3:])[0]

            w_player, b_player = p_a, p_b
            roll = rng.random()
            if roll < 0.46:
                winner = "white"
                raw_moves = rng.choice(_HUMAN_WHITE_PGNS)
                res_tag = "1-0"
                termination = rng.choice(win_terms)
            elif roll < 0.89:
                winner = "black"
                raw_moves = rng.choice(_HUMAN_BLACK_PGNS)
                res_tag = "0-1"
                termination = rng.choice(win_terms)
            else:
                winner = "draw"
                raw_moves = rng.choice(_HUMAN_DRAW_PGNS)
                res_tag = "1/2-1/2"
                termination = rng.choice(["Draw by agreement", "Stalemate", "Threefold Repetition"])

            is_watchlist = (winner != "draw") and (rng.random() < 0.04)
            if is_watchlist:
                top1 = round(rng.uniform(0.54, 0.66), 4)
                acpl = round(rng.uniform(21.0, 34.0), 2)
                prob = round(rng.uniform(0.42, 0.66), 4)
                mt_std = round(rng.uniform(1.1, 2.2), 2)
                robotic = round(rng.uniform(0.44, 0.62), 4)
                blunder = round(rng.uniform(0.05, 0.12), 4)
                reasons = [
                    "Độ chính xác cao ở trung cuộc nhưng chưa vượt ngưỡng kết luận gian lận",
                    "Biên độ thời gian suy nghĩ vẫn mang đặc trưng người chơi thật",
                ]
            else:
                top1 = round(rng.uniform(0.22, 0.52), 4)
                acpl = round(rng.uniform(32.0, 108.0), 2)
                prob = round(rng.uniform(0.03, 0.36), 4)
                mt_std = round(rng.uniform(2.0, 6.5), 2)
                robotic = round(rng.uniform(0.10, 0.40), 4)
                blunder = round(rng.uniform(0.12, 0.38), 4)
                reasons = [
                    "Phân bố thời gian đi quân tự nhiên theo độ khó thế cờ",
                    "Sai số trung bình và tỷ lệ khớp nước tối ưu nằm trong ngưỡng người chơi bình thường",
                ]

            top2 = round(min(0.92, top1 + rng.uniform(0.10, 0.20)), 4)
            top3 = round(min(0.97, top2 + rng.uniform(0.05, 0.12)), 4)
            evidence = {
                "suspect_player": w_player if winner == "white" else (b_player if winner == "black" else ""),
                "top1_match_rate": top1,
                "top2_match_rate": top2,
                "top3_match_rate": top3,
                "acpl": acpl,
                "cpl_std": round(rng.uniform(22.0, 68.0), 2),
                "move_time_std": mt_std,
                "robotic_time_ratio": robotic,
                "crisis_blunder_rate": blunder,
                "suspicious_moves": [],
                "reasons": reasons,
            }

        pgn_text = (
            f'[Event "Trận đấu trực tuyến"]\n'
            f'[Date "{date_hdr}"]\n'
            f'[White "{w_player}"]\n'
            f'[Black "{b_player}"]\n'
            f'[Result "{res_tag}"]\n\n'
            f"{raw_moves}"
        )

        game_rows.append(
            (
                w_player,
                b_player,
                winner,
                termination,
                rng.choice(modes),
                pgn_text,
                1 if is_flagged else 0,
                prob,
                acpl,
                top1,
                json.dumps(evidence, ensure_ascii=False),
                ts_iso,
            )
        )

        if winner == "white":
            win_cnt[w_player] = win_cnt.get(w_player, 0) + 1
            loss_cnt[b_player] = loss_cnt.get(b_player, 0) + 1
        elif winner == "black":
            win_cnt[b_player] = win_cnt.get(b_player, 0) + 1
            loss_cnt[w_player] = loss_cnt.get(w_player, 0) + 1
        else:
            draw_cnt[w_player] = draw_cnt.get(w_player, 0) + 1
            draw_cnt[b_player] = draw_cnt.get(b_player, 0) + 1

    conn.executemany(
        """
        INSERT INTO games
            (white_player, black_player, winner, termination, mode, pgn,
             is_cheat_flagged, cheat_probability, acpl, engine_match_rate,
             cheat_evidence, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        game_rows,
    )

    all_usernames = set(win_cnt) | set(loss_cnt) | set(draw_cnt)
    stat_updates = [
        (win_cnt.get(u, 0), loss_cnt.get(u, 0), draw_cnt.get(u, 0), u)
        for u in all_usernames
    ]
    conn.executemany(
        "UPDATE users SET wins = ?, losses = ?, draws = ? WHERE username = ?",
        stat_updates,
    )

    conn.executemany(
        "UPDATE users SET is_banned = 1 WHERE username = ? AND role != 'admin'",
        [(u,) for u in banned_accounts],
    )
