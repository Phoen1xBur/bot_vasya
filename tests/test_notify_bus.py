"""Перезапуск потребителя notify-bus после обрыва брокера."""

from __future__ import annotations

import asyncio
import logging

import pytest

from src.messaging.notify_bus import supervise_notify_loop


@pytest.mark.asyncio
async def test_supervise_restarts_after_crash(caplog):
    calls = {"n": 0}
    sleeps: list[float] = []

    async def run_fn() -> None:
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("broker down")
        if calls["n"] == 2:
            raise RuntimeError("callback crashed")
        raise asyncio.CancelledError()

    async def sleep_fn(delay: float) -> None:
        sleeps.append(delay)

    caplog.set_level(logging.WARNING, logger="notify_bus")
    with pytest.raises(asyncio.CancelledError):
        await supervise_notify_loop(
            run_fn,
            initial_backoff=5,
            max_backoff=40,
            sleep_fn=sleep_fn,
        )
    assert calls["n"] == 3
    assert sleeps == [5, 10]
    assert any("consumer stopped (ConnectionError" in r.message for r in caplog.records)
    assert any("consumer crashed" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_supervise_restarts_if_run_returns(caplog):
    calls = {"n": 0}
    sleeps: list[float] = []

    async def run_fn() -> None:
        calls["n"] += 1
        if calls["n"] >= 2:
            raise asyncio.CancelledError()

    async def sleep_fn(delay: float) -> None:
        sleeps.append(delay)

    caplog.set_level(logging.WARNING, logger="notify_bus")
    with pytest.raises(asyncio.CancelledError):
        await supervise_notify_loop(
            run_fn,
            initial_backoff=3,
            max_backoff=30,
            sleep_fn=sleep_fn,
        )
    assert calls["n"] == 2
    assert sleeps == [3]
    assert any("run() returned" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_supervise_propagates_cancel_without_restart():
    calls = {"n": 0}

    async def run_fn() -> None:
        calls["n"] += 1
        raise asyncio.CancelledError()

    async def sleep_fn(delay: float) -> None:
        raise AssertionError("should not sleep after cancel")

    with pytest.raises(asyncio.CancelledError):
        await supervise_notify_loop(run_fn, sleep_fn=sleep_fn)
    assert calls["n"] == 1
