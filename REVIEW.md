# Code review: `quiz.py` vs `SPEC.md`

Scope: main implementation file `quiz.py` (544 lines), dependencies in `requirements.txt`, data files as referenced by the spec.

---

## Acceptance criteria (`SPEC.md` lines 97–106)

1. **[PASS]** **Running the app with an empty question bank prints a friendly error and exits** — After `load_questions()` returns an empty list, `main()` prints a clear message and calls `sys.exit(1)` (`quiz.py` lines 512–517).

2. **[PASS]** **Once created, usernames and passwords are stored securely and can be used in future login attempts** — New users are inserted with random salt and PBKDF2-HMAC-SHA256 (`hash_password` / `verify_password`, lines 87–102); `login()` looks up by normalized username and verifies with `secrets.compare_digest` (lines 123–137). SQLite `UNIQUE` on username and `IntegrityError` on duplicate signup (lines 105–118) match the spec’s signup error handling.

3. **[PASS]** **App allows user to enter a number of questions they want to be asked** — `ask_positive_int("How many questions would you like? ")` in `main()` (lines 259–270, 528) accepts any whole number ≥ 0.

4. **[PASS]** **After last question, app prompts user to say how many more questions they want** — The `while True` loop in `main()` runs a round when `n > 0`, then always calls `ask_more_questions_count()` (lines 529–534), whose prompt matches the intent (“How many more questions would you like?”, lines 273–285).

5. **[PASS]** **If the user wants 0 questions, the app prints the user's statistics** — When `ask_more_questions_count()` returns `0`, `print_user_statistics(score_data, user)` runs before exit (lines 535–537). This also applies if the user never takes a round (e.g. initial count `0`, then `0` for “more”): the loop still reaches this branch.

6. **[PASS]** **After printing statistics, the app stops running** — After statistics and “Goodbye!”, the loop `break`s and `main()` returns (lines 536–538); no further prompts.

7. **[WARN]** **The passwords and statistics aren't humanly readable (they are encrypted)** — **Statistics:** `scores.dat` is written as a Fernet ciphertext (`save_scores_blob`, lines 158–165); not human-readable without the key. **Passwords:** Stored as salt + PBKDF2 hash in `users.db` (lines 72–78, 111–114), which is not human-readable and is the right primitive (hashing, not reversible encryption). The acceptance text says “encrypted” for both; passwords are **hashed**, not encrypted. Functionally the security goal is met; wording vs implementation is slightly imprecise.

8. **[PASS]** **The app greets the user after login** — On successful `login()`, the app prints `Hello, {user.username}! Welcome back.` (lines 444–446).

---

## Additional findings

9. **[WARN]** **Missing vs empty question bank** — Acceptance criteria refer to an “empty” bank; `load_questions()` treats a missing `questions.json` separately with “Question bank not found” (`quiz.py` lines 212–214) before any empty-list check. Behavior is reasonable but not identical to the “empty bank” message (`lines 514–516`).

10. **[WARN]** **Missing error handling for crypto key file** — `_load_or_create_fernet()` (lines 34–51) assumes an existing `.quiz_crypto.key` is valid Fernet material. A truncated or corrupted key causes `Fernet(key)` to raise (e.g. `ValueError`), which is uncaught in `main()` and would crash the session.

11. **[WARN]** **Missing error handling on some file I/O** — `QUESTIONS_PATH` / `SCORES_PATH` reads and writes (e.g. lines 143, 161, 216) can raise `OSError` (permissions, disk full). Only `json.JSONDecodeError` is handled for questions; other failures propagate as tracebacks.

12. **[PASS]** **Spec error handling (invalid answer)** — Multiple choice and true/false re-prompt when input is not a valid option (`ask_multiple_choice` lines 350–360; `ask_true_false` lines 366–371).

13. **[PASS]** **Spec error handling (duplicate username on signup)** — `signup()` returns `False` on `sqlite3.IntegrityError`; `auth_flow()` prints the required guidance (lines 437–438).

14. **[PASS]** **Spec error handling (no questions match profile)** — `select_questions()` returns `None` when all weights are zero; `run_quiz_round()` prints the profile message and returns `(0, 0)` (lines 460–467), consistent with `SPEC.md` line 86.

15. **[PASS]** **Spec error handling (“insensible” count after last question)** — `ask_more_questions_count()` rejects negatives and non-integers with a clear message (lines 275–284).

16. **[WARN]** **Lifeline edge case** — `run_lifeline()` (lines 331–339) can return only `[correct]` if there are no wrong options (e.g. duplicate options in bad data). Validation does not forbid duplicate options; MC only requires `answer in opts` (lines 237–238). Rare but could yield a one-option “choice.”

17. **[WARN]** **Security: database and key file permissions** — `scores.dat` and `.quiz_crypto.key` get `chmod 0o600` when possible (lines 40–49, 162–165). `users.db` is not restricted the same way; on a shared machine, others could read usernames and password hashes (still hard to recover passwords, but weaker defense-in-depth).

18. **[WARN]** **Security: single-machine encryption model** — Anyone with read access to both `.quiz_crypto.key` and `scores.dat` can decrypt statistics. That is expected for local symmetric encryption but worth noting for threat modeling.

19. **[WARN]** **Code quality: feedback persistence** — `set_feedback()` saves the full blob after every feedback entry (`run_quiz_round` loop, lines 504–506), which is correct but chatty I/O for long sessions; acceptable for a CLI homework scale.

20. **[WARN]** **Code quality: question identity** — `_question_id()` uses a 24-hex-character prefix of SHA-256 (`lines 54–60`). Collision risk is negligible for typical banks; a longer id would be belt-and-suspenders.

21. **[PASS]** **Required features beyond acceptance (brief)** — Human-readable `questions.json` (lines 211–225); lifeline offered per multiple-choice question with correct + one random wrong when used (lines 479–494, 331–339); feedback affects selection via weights (`weight_for_question` / `select_questions`, lines 288–328); passwords collected with `getpass` (lines 431–432, 442).

---

## Summary

All eight acceptance criteria are met in behavior; the main caveats are terminology (**hashing** vs “encryption” for passwords), **missing file** messaging vs **empty bank**, and **unhandled** failures for **invalid crypto key** and some **I/O** errors. Overall structure matches the spec’s flows, error cases, and security intentions for a local CLI app.
