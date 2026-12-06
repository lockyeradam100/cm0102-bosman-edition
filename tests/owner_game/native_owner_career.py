#!/usr/bin/env python3
"""Native career acceptance: original Go on Holiday, real funded transactions,
competitive result readback, owner+football save/reload, and failed-save safety.

This deliberately uses the existing native holiday UI script, never queues
delegate_match or delegate_week, and never simulates football itself.
"""
from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests" / "smoke"), str(ROOT / "tests" / "fixtures"),
                str(ROOT / "tools" / "save")]
import smoke_run
import fixtures
from savfile import Sav

def snapshot(p):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {}

def run(program, game, user, steps, days, commands=(), fail_save=False):
    user.mkdir(parents=True, exist_ok=True)
    fixtures.write_settings(str(user), "classic", [
        ("faster_days", "off"), ("changing_rules", "off")])
    home = user.parent / "home"
    home.mkdir(exist_ok=True)
    state_path = user / "owner-game-state.json"
    result_path = user / "owner-game-result.json"
    command_path = user / "owner-game-command.txt"
    log_path = user.parent / "native.log"
    env = dict(os.environ, HOME=str(home), SDL_VIDEODRIVER="dummy",
               SDL_AUDIODRIVER="dummy", RECOMP_NO_BOX="1",
               RECOMP_USER_DIR=str(user), RECOMP_FIXED_CLOCK="1",
               RECOMP_START_SEASON="2001", RECOMP_SAVE_AFTER_DAYS=str(days),
               RECOMP_OWNER_NATIVE_HOLIDAY_PROOF="1",
               RECOMP_SCRIPT="; ".join(smoke_run.scaled_steps("classic", str(user), steps)))
    if fail_save:
        env["RECOMP_TEST_OWNER_SAVE_FAILURE"] = "1"
    else:
        env.pop("RECOMP_TEST_OWNER_SAVE_FAILURE", None)
    count = 0
    pending = None
    with log_path.open("wb") as log:
        proc = subprocess.Popen([program, "--game", game, "-seed", "1"],
                                env=env, stdout=subprocess.DEVNULL, stderr=log)
        try:
            end = time.monotonic() + 1200
            while proc.poll() is None and time.monotonic() < end:
                state = snapshot(state_path)
                result = snapshot(result_path)
                if state.get("ready") and state.get("club_name") == "Arsenal":
                    if pending is not None and not command_path.exists():
                        action, amount, wanted, message, revision = pending
                        if (result.get("message") == message and
                                result.get("status") == wanted and
                                result.get("amount") == amount and
                                state.get("owner_revision") == revision):
                            delta = result["after"] - result["before"]
                            expected = (amount if action in ("owner_equity", "owner_loan")
                                        else -amount if action == "owner_repay" else 0)
                            assert delta == (expected if wanted == "applied" else 0), result
                            pending = None
                            count += 1
                    if pending is None and count < len(commands) and not command_path.exists():
                        pending = commands[count]
                        action, amount, _, _, _ = pending
                        tmp = command_path.with_suffix(".tmp")
                        tmp.write_text(f"{action} {state['session']} {state['club_id']} {amount}\n")
                        tmp.replace(command_path)
                time.sleep(.05)
            if proc.poll() is None:
                log.flush()
                raise AssertionError(f"native owner career timed out (fail_save={fail_save})\n{log_path.read_text(errors='replace')[-8000:]}")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    log = log_path.read_text(errors="replace")
    assert proc.returncode == 0, log[-5000:]
    assert count == len(commands), f"completed {count}/{len(commands)} commands\n{log[-5000:]}"
    assert "recomp: fatal" not in log.lower(), log[-5000:]
    state = snapshot(state_path)
    assert state.get("ready"), log[-5000:]
    return state, log

def owner_part(save):
    data = Sav(str(save)).read_member("owner_game.dat")
    assert data[:4] == b"OGF1" and len(data) == 64
    return data

def main(program, game, root):
    first = root / "first" / "user"
    steps = [s for s in smoke_run.STEPS if " dump " not in s and " quit" not in s]
    commands = [
        ("start_owner", 10000000, "applied", "owner profile established", 0),
        ("owner_equity", 5000000, "applied", "funded owner equity", 1),
        ("owner_loan", 5000000, "applied", "funded shareholder loan", 2),
        ("owner_loan", 1, "rejected", "owner authority, funds or loan balance insufficient", 2),
        ("owner_repay", 1000000, "applied", "shareholder loan repayment", 3),
    ]
    first_state, first_log = run(program, game, first, steps, 40, commands)
    assert first_state["manager_on_holiday"] is True, first_state
    assert first_state["owner_cash"] == 1000000, first_state
    assert first_state["owner_equity"] == 5000000 and first_state["owner_loans"] == 4000000
    assert first_state["owner_revision"] == 3
    assert first_state["date"] >= "2001-08-23", first_state
    matches = re.findall(r"original holiday fixture resolved club=(\d+) year=(\d+) day=(\d+) result=(-?\d+)", first_log)
    # From the native schedule, first league fixture is 18 August or later.
    # Require genuine result byte readback during the competitive period.
    assert any(int(club) == first_state["club_id"] and int(year) == 2001 and int(day) >= 229
               and int(result) != -1 for club, year, day, result in matches), (
                   f"No native competitive-period fixture readback: {matches}\n{first_log[-5000:]}")
    saved = first / smoke_run.SAVE_NAME
    assert saved.is_file()
    before = owner_part(saved)
    print("PASS original native holiday through competitive period and funded owner decisions", flush=True)

    second = root / "second" / "user"
    second.mkdir(parents=True)
    shutil.copy2(saved, second / smoke_run.SAVE_NAME)
    load = smoke_run.without_intro_click(fixtures.LOAD_STEPS)
    load = [s for s in load if s != "wait first-news"]
    second_state, second_log = run(program, game, second, load, 14)
    assert second_state["date"] > first_state["date"], second_state
    assert second_state["manager_on_holiday"] is True, second_state
    # The reloaded career must play new real fixtures, not simply advance
    # its date or repeat the pre-save fixture evidence.
    second_matches = re.findall(r"original holiday fixture resolved club=(\d+) year=(\d+) day=(\d+) result=(-?\d+)", second_log)
    checkpoint = date.fromisoformat(first_state["date"])
    assert any(int(club) == second_state["club_id"]
               and date(int(year), 1, 1) + timedelta(days=int(day)) >= checkpoint
               and int(result) != -1 for club, year, day, result in second_matches), (
                   f"No new native fixture after career reload: {second_matches}\n{second_log[-5000:]}")
    for key in ("owner_career_id", "owner_cash", "owner_equity", "owner_loans", "owner_revision", "club_id"):
        assert second_state[key] == first_state[key], (key, first_state, second_state)
    assert second_state["session"] != first_state["session"]
    restored = second / smoke_run.SAVE_NAME
    assert owner_part(restored) == before
    print("PASS career-owned ledger and continuous native football resume after reload", flush=True)

    # Fail after constructing the new native archive but before publishing it.
    # The existing complete save must be byte-for-byte unchanged.
    old_hash = hashlib.sha256(restored.read_bytes()).digest()
    third = root / "third" / "user"
    third.mkdir(parents=True)
    shutil.copy2(restored, third / smoke_run.SAVE_NAME)
    _, fail_log = run(program, game, third, load, 1, fail_save=True)
    assert "injected failure after verified owner archive, before replacement" in fail_log, fail_log[-5000:]
    assert "Owner career was not saved" in fail_log, fail_log[-5000:]
    assert re.search(r"saved .* after \d+ game days \(result 0\)", fail_log), fail_log[-5000:]
    assert hashlib.sha256((third / smoke_run.SAVE_NAME).read_bytes()).digest() == old_hash
    assert not list(third.glob("*.og-*.sav")), "abandoned owner staging archive"
    fourth = root / "recovery" / "user"
    fourth.mkdir(parents=True)
    shutil.copy2(third / smoke_run.SAVE_NAME, fourth / smoke_run.SAVE_NAME)
    recovered, _ = run(program, game, fourth, load, 1)
    for key in ("owner_career_id", "owner_cash", "owner_equity", "owner_loans", "owner_revision", "club_id"):
        assert recovered[key] == second_state[key], (key, recovered, second_state)
    assert owner_part(fourth / smoke_run.SAVE_NAME) == before
    print("PASS failed owner checkpoint preserves previous complete native save and reload", flush=True)

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="owner-native-career-") as work:
        main(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), Path(work))
