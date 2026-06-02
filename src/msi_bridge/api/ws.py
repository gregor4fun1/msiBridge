from fastapi import APIRouter

router = APIRouter()


class WsBroadcaster:
    async def run_forever(self, controller):
        # Filled in Task 22
        import asyncio
        await asyncio.Event().wait()
