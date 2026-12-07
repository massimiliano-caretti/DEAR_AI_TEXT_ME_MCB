# ==============================================================================
# || NAME     : examples/05_async_pipeline.py
# || FUNCTION : Native asyncio usage: concurrent sends, a non-blocking question
# ||            while work continues, and draining the unread inbox.
# ==============================================================================
"""Example 05: the asynchronous API.

``AsyncMessenger`` is the core; ``Messenger`` is a thin synchronous wrapper.
Inside an event loop (FastAPI, agents, notebooks) use the async API directly.

    DEAR_AI_CHANNEL=memory DEAR_AI_MEMORY_ECHO=true python examples/05_async_pipeline.py
"""

from __future__ import annotations

import asyncio

from dear_ai_text_me import AsyncMessenger


# ******************************************************************************
# * SIMULATED WORK
# ******************************************************************************
async def train_shard(shard: int) -> float:
    await asyncio.sleep(0.2 * shard)
    return round(0.9 - 0.05 * shard, 3)


# ******************************************************************************
# * MAIN
# ******************************************************************************
async def main() -> None:
    async with AsyncMessenger.from_settings() as bot:
        # 1. Run work and notifications concurrently.
        scores = await asyncio.gather(*(train_shard(i) for i in range(1, 4)))
        await asyncio.gather(
            *(bot.send_text(f"Shard {i}: accuracy {s}") for i, s in enumerate(scores, 1))
        )

        # 2. Ask without blocking the rest of the program.
        question = asyncio.create_task(bot.ask_message("Publish these results?", timeout=60))
        await bot.send_text("Meanwhile: writing the report...")
        reply = await question
        print("Reply:", reply.text if reply else "none (timeout)")

        # 3. Anything not consumed by ask/listen stays in the unread inbox.
        for message in await bot.receive(timeout=1):
            print(f"Unread #{message.message_id} from {message.sender}: {message.text}")

        print("Status:", await bot.status())


if __name__ == "__main__":
    asyncio.run(main())
