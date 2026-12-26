import time
from concurrent.futures import ThreadPoolExecutor

from app.core.keyed_lock import KeyedLock

PAUSE_SECONDS = 0.05


def test_two_holders_of_the_same_key_never_overlap() -> None:
    locks = KeyedLock()
    inside = 0
    overlaps = 0

    def work(_: int) -> None:
        nonlocal inside, overlaps
        with locks.hold("job-1"):
            inside += 1
            overlaps += inside > 1
            time.sleep(PAUSE_SECONDS)
            inside -= 1

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(work, range(4)))

    assert overlaps == 0


def test_different_keys_do_not_wait_for_each_other() -> None:
    locks = KeyedLock()
    started = time.monotonic()

    def work(key: int) -> None:
        with locks.hold(key):
            time.sleep(PAUSE_SECONDS)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(work, range(4)))

    assert time.monotonic() - started < PAUSE_SECONDS * 3


def test_a_check_then_create_under_the_lock_creates_once() -> None:
    locks = KeyedLock()
    created: list[int] = []

    def mark(_: int) -> None:
        with locks.hold(7):
            if not created:
                time.sleep(PAUSE_SECONDS)
                created.append(7)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(mark, range(6)))

    assert created == [7]
