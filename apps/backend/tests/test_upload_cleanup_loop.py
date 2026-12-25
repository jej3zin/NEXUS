"""The shared periodic cleanup must survive transient I/O failures and shutdown."""
import asyncio
import sqlite3
from threading import Event, get_ident

from nexus.chat_upload_handoff import cleanup_loop


def test_cleanup_retries_transient_sqlite_failure(caplog):
    class Uploads:
        calls = 0

        def cleanup(self):
            self.calls += 1
            if self.calls == 1:
                raise sqlite3.OperationalError("private database detail")

    async def run():
        uploads = Uploads()
        task = asyncio.create_task(cleanup_loop(uploads, interval=0.001))
        try:
            async with asyncio.timeout(2):
                while uploads.calls < 2:
                    if task.done():
                        task.result()
                    await asyncio.sleep(0.002)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
    assert "OperationalError" in caplog.text
    assert "private database detail" not in caplog.text


def test_cleanup_worker_is_joined_on_shutdown():
    entered, release, finished = Event(), Event(), Event()
    threads = []

    class Uploads:
        def cleanup(self):
            threads.append(get_ident())
            entered.set()
            try:
                assert release.wait(2), "cleanup worker was not released"
            finally:
                finished.set()

    async def run():
        loop_thread = get_ident()
        task = asyncio.create_task(cleanup_loop(Uploads(), interval=0.001))
        try:
            async with asyncio.timeout(3):
                while not entered.is_set():
                    await asyncio.sleep(0.002)
                assert threads == [threads[0]]
                assert threads[0] != loop_thread
                task.cancel()
                await asyncio.sleep(0.01)
                assert not task.done()
                assert not finished.is_set()
                release.set()
                result = await asyncio.gather(task, return_exceptions=True)
                assert isinstance(result[0], asyncio.CancelledError)
                assert finished.is_set()
                assert len(threads) == 1
        finally:
            release.set()
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
