import asyncio
import logging
import signal

from fdx.application.jobs import Worker
from fdx.bootstrap import compose

LOG = logging.getLogger("fdx.worker")


async def serve():
    services = compose()
    worker = Worker(services.store, services.rules, services.investigator, identity=services.fpt_investigator,
                    assess=services.assessor)
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    while not stop.is_set():
        work = asyncio.create_task(worker.step())
        shutdown = asyncio.create_task(stop.wait())
        await asyncio.wait((work, shutdown), return_when=asyncio.FIRST_COMPLETED)
        if stop.is_set():
            work.cancel()
            await asyncio.gather(work, return_exceptions=True)
            break
        shutdown.cancel()
        try:
            if not work.result():
                await asyncio.sleep(0.25)
        except Exception:
            LOG.exception("Worker failed while processing a job")
            await asyncio.sleep(0.5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(serve())
