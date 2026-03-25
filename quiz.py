#!/usr/bin/env python3
"""
Command-line quiz application — see SPEC.md for behavior.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import os
import random
import secrets
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

# Paths (same directory as this script)
APP_DIR = Path(__file__).resolve().parent
QUESTIONS_PATH = APP_DIR / "questions.json"
USERS_DB_PATH = APP_DIR / "users.db"
SCORES_PATH = APP_DIR / "scores.dat"
KEY_PATH = APP_DIR / ".quiz_crypto.key"

PBKDF2_ITERATIONS = 480_000
SALT_LEN = 16


def _load_or_create_fernet() -> Fernet:
    if KEY_PATH.exists():
        try:
            key = KEY_PATH.read_bytes().strip()
        except OSError as e:
            print(
                f"Could not read crypto key file ({e}). Generating a new key.",
                file=sys.stderr,
            )
            key = b""
        if not key:
            key = Fernet.generate_key()
            try:
                KEY_PATH.write_bytes(key)
            except OSError as e:
                print(f"Could not write crypto key file: {e}", file=sys.stderr)
                sys.exit(1)
            try:
                os.chmod(KEY_PATH, 0o600)
            except OSError:
                pass
    else:
        key = Fernet.generate_key()
        try:
            KEY_PATH.write_bytes(key)
        except OSError as e:
            print(f"Could not write crypto key file: {e}", file=sys.stderr)
            sys.exit(1)
        try:
            os.chmod(KEY_PATH, 0o600)
        except OSError:
            pass
    try:
        return Fernet(key)
    except (ValueError, TypeError):
        print(
            "Crypto key file was invalid or corrupted; generating a new key. "
            "Existing encrypted statistics cannot be read with the old key.",
            file=sys.stderr,
        )
        key = Fernet.generate_key()
        try:
            KEY_PATH.write_bytes(key)
        except OSError as e:
            print(f"Could not write crypto key file: {e}", file=sys.stderr)
            sys.exit(1)
        try:
            os.chmod(KEY_PATH, 0o600)
        except OSError:
            pass
        return Fernet(key)


def _question_id(q: dict[str, Any]) -> str:
    payload = json.dumps(
        {"q": q["question"], "t": q["type"]},
        sort_keys=True,
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:24]


@dataclass
class User:
    id: int
    username: str


def init_db() -> None:
    conn = sqlite3.connect(USERS_DB_PATH)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                salt BLOB NOT NULL,
                password_hash BLOB NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def hash_password(password: str, salt: bytes | None = None) -> tuple[bytes, bytes]:
    if salt is None:
        salt = secrets.token_bytes(SALT_LEN)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
        dklen=32,
    )
    return salt, dk


def verify_password(password: str, salt: bytes, stored_hash: bytes) -> bool:
    _, h = hash_password(password, salt)
    return secrets.compare_digest(h, stored_hash)


def signup(username: str, password: str) -> bool:
    """Returns True if account created."""
    salt, pw_hash = hash_password(password)
    conn = sqlite3.connect(USERS_DB_PATH)
    try:
        try:
            conn.execute(
                "INSERT INTO users (username, salt, password_hash) VALUES (?, ?, ?)",
                (username.lower(), salt, pw_hash),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
    finally:
        conn.close()


def login(username: str, password: str) -> User | None:
    conn = sqlite3.connect(USERS_DB_PATH)
    try:
        row = conn.execute(
            "SELECT id, username, salt, password_hash FROM users WHERE username = ?",
            (username.lower(),),
        ).fetchone()
        if row is None:
            return None
        uid, uname, salt, pw_hash = row
        if verify_password(password, salt, pw_hash):
            return User(id=uid, username=uname)
        return None
    finally:
        conn.close()


def load_scores_blob(fernet: Fernet) -> dict[str, Any]:
    if not SCORES_PATH.exists():
        return {}
    try:
        raw = SCORES_PATH.read_bytes()
    except OSError as e:
        print(
            f"Could not read scores file ({e}). Starting with empty statistics.",
            file=sys.stderr,
        )
        return {}
    if not raw:
        return {}
    try:
        decrypted = fernet.decrypt(raw)
        return json.loads(decrypted.decode("utf-8"))
    except (InvalidToken, json.JSONDecodeError, UnicodeDecodeError):
        print(
            "Could not read performance data (file may be corrupt). "
            "Starting with empty statistics.",
            file=sys.stderr,
        )
        return {}


def save_scores_blob(fernet: Fernet, data: dict[str, Any]) -> None:
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    token = fernet.encrypt(payload)
    try:
        SCORES_PATH.write_bytes(token)
    except OSError as e:
        print(f"Could not save scores file: {e}", file=sys.stderr)
        sys.exit(1)
    try:
        os.chmod(SCORES_PATH, 0o600)
    except OSError:
        pass


def get_user_stats(data: dict[str, Any], user_id: int) -> dict[str, Any]:
    key = str(user_id)
    if key not in data:
        data[key] = {
            "sessions": [],
            "feedback": {},
            "totals": {"correct": 0, "answered": 0},
        }
    return data[key]


def record_session(
    fernet: Fernet,
    data: dict[str, Any],
    user_id: int,
    correct: int,
    total: int,
) -> None:
    u = get_user_stats(data, user_id)
    u["sessions"].append(
        {
            "correct": correct,
            "total": total,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
    )
    u["totals"]["correct"] += correct
    u["totals"]["answered"] += total
    save_scores_blob(fernet, data)


def set_feedback(
    fernet: Fernet,
    data: dict[str, Any],
    user_id: int,
    qid: str,
    liked: bool,
) -> None:
    u = get_user_stats(data, user_id)
    u["feedback"][qid] = "like" if liked else "dislike"
    save_scores_blob(fernet, data)


def load_questions() -> list[dict[str, Any]]:
    if not QUESTIONS_PATH.exists():
        return []
    try:
        with open(QUESTIONS_PATH, encoding="utf-8") as f:
            doc = json.load(f)
    except OSError as e:
        print(f"Could not read question bank: {e}", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Invalid questions JSON: {e}", file=sys.stderr)
        sys.exit(1)
    questions = doc.get("questions", [])
    if not isinstance(questions, list):
        print("Question bank must contain a 'questions' array.", file=sys.stderr)
        sys.exit(1)
    return questions


def validate_question(q: dict[str, Any], index: int) -> str | None:
    for field in ("question", "type", "answer", "category"):
        if field not in q:
            return f"Question {index + 1} missing '{field}'"
    t = q["type"]
    if t == "multiple_choice":
        opts = q.get("options")
        if not isinstance(opts, list) or len(opts) < 2:
            return f"Question {index + 1}: multiple_choice needs at least 2 options"
        if q["answer"] not in opts:
            return f"Question {index + 1}: answer must be one of the options"
        if not any(o != q["answer"] for o in opts):
            return (
                f"Question {index + 1}: multiple_choice needs at least one wrong option "
                "(not identical to the correct answer) for lifelines to work"
            )
    elif t == "true_false":
        a = str(q["answer"]).lower()
        if a not in ("true", "false"):
            return f"Question {index + 1}: true_false answer must be true or false"
    elif t == "short_answer":
        pass
    else:
        return f"Question {index + 1}: unknown type '{t}'"
    return None


def normalize_tf(s: str) -> str | None:
    s = s.strip().lower()
    if s in ("true", "t", "yes", "y", "1"):
        return "true"
    if s in ("false", "f", "no", "n", "0"):
        return "false"
    return None


def ask_positive_int(prompt: str) -> int:
    while True:
        raw = input(prompt).strip()
        try:
            n = int(raw)
        except ValueError:
            print("That number isn't possible. Please enter a whole number (0 or higher).")
            continue
        if n < 0:
            print("That number isn't possible. Please enter a whole number (0 or higher).")
            continue
        return n


def ask_more_questions_count() -> int:
    """After a round: must be whole number; negative invalid per spec."""
    while True:
        raw = input("How many more questions would you like? ").strip()
        try:
            n = int(raw)
        except ValueError:
            print("That number isn't possible. Please enter a whole number.")
            continue
        if n < 0:
            print("That number isn't possible. Please enter a whole number.")
            continue
        return n


def weight_for_question(feedback: dict[str, str], qid: str) -> float:
    v = feedback.get(qid)
    if v == "dislike":
        return 0.0
    if v == "like":
        return 3.0
    return 1.0


def select_questions(
    pool: list[dict[str, Any]],
    n: int,
    feedback: dict[str, str],
) -> list[dict[str, Any]] | None:
    """Returns None if no questions match profile (all disliked / zero weight)."""
    weighted: list[tuple[dict[str, Any], float]] = []
    for q in pool:
        w = weight_for_question(feedback, _question_id(q))
        if w > 0:
            weighted.append((q, w))
    if not weighted:
        return None
    if n > len(weighted):
        n = len(weighted)
    chosen: list[dict[str, Any]] = []
    bag = weighted.copy()
    for _ in range(n):
        if not bag:
            break
        total = sum(w for _, w in bag)
        r = random.uniform(0, total)
        acc = 0.0
        pick_idx = 0
        for i, (_, w) in enumerate(bag):
            acc += w
            if r <= acc:
                pick_idx = i
                break
        q, _ = bag.pop(pick_idx)
        chosen.append(q)
    return chosen


def run_lifeline(q: dict[str, Any]) -> list[str]:
    correct = q["answer"]
    options = list(q["options"])
    wrong = [o for o in options if o != correct]
    random.shuffle(wrong)
    keep_wrong = wrong[0] if wrong else None
    if keep_wrong is None:
        return [correct]
    return sorted([correct, keep_wrong], key=lambda x: options.index(x))


def ask_multiple_choice(
    q: dict[str, Any],
    options_shown: list[str],
) -> bool:
    print(q["question"])
    for i, opt in enumerate(options_shown, start=1):
        print(f"  {i}) {opt}")
    correct = q["answer"]
    while True:
        raw = input("Your answer (number or exact text): ").strip()
        if raw.isdigit():
            idx = int(raw)
            if 1 <= idx <= len(options_shown):
                return options_shown[idx - 1] == correct
            print("That answer isn't an option. Try again.")
            continue
        if raw in options_shown:
            return raw == correct
        print("That answer isn't an option. Try again.")


def ask_true_false(q: dict[str, Any]) -> bool:
    print(q["question"])
    expected = str(q["answer"]).lower()
    while True:
        raw = input("Answer (true/false): ").strip()
        got = normalize_tf(raw)
        if got is None:
            print("That answer isn't an option. Please enter true or false.")
            continue
        return got == expected


def ask_short_answer(q: dict[str, Any]) -> bool:
    print(q["question"])
    expected = str(q["answer"]).strip().lower()
    raw = input("Your answer: ").strip()
    return raw.strip().lower() == expected


def prompt_feedback() -> bool | None:
    while True:
        r = input("Did you like this question? (y/n/skip): ").strip().lower()
        if r in ("y", "yes"):
            return True
        if r in ("n", "no"):
            return False
        if r in ("s", "skip", ""):
            return None
        print("Please enter y, n, or skip.")


def print_round_stats(correct: int, total: int) -> None:
    pct = (100.0 * correct / total) if total else 0.0
    print()
    print(f"This round: {correct}/{total} correct ({pct:.1f}%).")
    print()


def print_user_statistics(data: dict[str, Any], user: User) -> None:
    key = str(user.id)
    u = data.get(key)
    if u is None:
        totals = {"correct": 0, "answered": 0}
        sessions_n = 0
    else:
        totals = u["totals"]
        sessions_n = len(u["sessions"])
    t = totals
    print()
    print(f"--- Statistics for {user.username} ---")
    print(f"All-time: {t['correct']}/{t['answered']} correct answers.")
    if t["answered"]:
        print(f"Overall accuracy: {100.0 * t['correct'] / t['answered']:.1f}%")
    print(f"Quiz sessions recorded: {sessions_n}")
    print("---")
    print()


def auth_flow() -> User:
    init_db()
    while True:
        print("Welcome! Type 'login' to sign in or 'signup' to create an account.")
        choice = input("> ").strip().lower()
        if choice == "signup":
            uname = input("Choose a username: ").strip()
            if not uname:
                print("Username cannot be empty.")
                continue
            pw = getpass.getpass("Choose a password: ")
            if not pw:
                print("Password cannot be empty.")
                continue
            if signup(uname, pw):
                print("Account created. You can log in now.")
            else:
                print("That username is already taken. A different username is required.")
            continue
        if choice == "login":
            uname = input("Username: ").strip()
            pw = getpass.getpass("Password: ")
            user = login(uname, pw)
            if user:
                print(f"Hello, {user.username}! Welcome back.")
                return user
            print("Incorrect username or password. Please try again.")
            continue
        print("Please type 'login' or 'signup'.")


def run_quiz_round(
    user: User,
    questions: list[dict[str, Any]],
    fernet: Fernet,
    score_data: dict[str, Any],
    num: int,
) -> tuple[int, int]:
    fb = get_user_stats(score_data, user.id)["feedback"]
    selected = select_questions(questions, num, fb)
    if selected is None:
        print(
            "There are currently no questions that match your profile "
            "(based on your feedback). You may need to adjust your preferences or "
            "add more questions to the bank."
        )
        return 0, 0
    if len(selected) < num:
        print(
            f"Note: only {len(selected)} question(s) match your profile; "
            f"asking those instead of {num}."
        )
    correct = 0
    total = len(selected)
    for q in selected:
        qid = _question_id(q)
        qtype = q["type"]
        ok = False
        if qtype == "multiple_choice":
            use_life = False
            while True:
                ans = input(
                    "This is a multiple-choice question. Use lifeline "
                    "(remove two wrong answers, leave two options)? (y/n): "
                ).strip().lower()
                if ans in ("y", "yes"):
                    use_life = True
                    break
                if ans in ("n", "no"):
                    use_life = False
                    break
                print("Please enter y or n.")
            opts = run_lifeline(q) if use_life else list(q["options"])
            ok = ask_multiple_choice(q, opts)
        elif qtype == "true_false":
            ok = ask_true_false(q)
        else:
            ok = ask_short_answer(q)
        if ok:
            correct += 1
            print("Correct!")
        else:
            print(f"Incorrect. The correct answer was: {q['answer']!r}")
        fb_result = prompt_feedback()
        if fb_result is not None:
            set_feedback(fernet, score_data, user.id, qid, fb_result)
    record_session(fernet, score_data, user.id, correct, total)
    return correct, total


def main() -> None:
    questions = load_questions()
    if not questions:
        print(
            "The question bank is empty or missing. Add questions to questions.json "
            "and try again."
        )
        sys.exit(1)
    for i, q in enumerate(questions):
        err = validate_question(q, i)
        if err:
            print(err, file=sys.stderr)
            sys.exit(1)

    user = auth_flow()
    fernet = _load_or_create_fernet()
    score_data = load_scores_blob(fernet)

    n = ask_positive_int("How many questions would you like? ")
    while True:
        if n > 0:
            c, t = run_quiz_round(user, questions, fernet, score_data, n)
            if t > 0:
                print_round_stats(c, t)
        more = ask_more_questions_count()
        if more == 0:
            print_user_statistics(score_data, user)
            print("Goodbye!")
            break
        n = more


if __name__ == "__main__":
    main()
