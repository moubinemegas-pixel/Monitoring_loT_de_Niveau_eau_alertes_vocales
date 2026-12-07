import asyncio
import logging

import flet_audio as fa


log = logging.getLogger(f"app.{__name__}")


class ThresholdAlarm:
    """Play an asset when the level crosses a threshold in the chosen direction."""

    def __init__(
        self,
        *,
        threshold: int,
        asset: str,
        repetitions: int,
        when_below: bool,
        play_lock: asyncio.Lock,
        interval_seconds: float = 0,
    ):
        self.threshold = threshold
        self.asset = asset
        self.repetitions = repetitions
        self.interval_seconds = interval_seconds
        self.when_below = when_below
        self.play_lock = play_lock
        self.player = fa.Audio(src=asset)
        self.player.on_state_change = self._on_state_change
        self._completed = asyncio.Event()
        self._armed = True
        self._pending_sequences = 0
        self._sequence_task = None

    def _on_state_change(self, event):
        if event.state == fa.AudioState.COMPLETED:
            self._completed.set()

    def observe_level(self, level: int):
        if self.when_below:
            if level > self.threshold:
                self._armed = True
                return
            crossed = level <= self.threshold
        else:
            if level < self.threshold:
                self._armed = True
                return
            crossed = level >= self.threshold

        if not crossed or not self._armed:
            return

        self._armed = False
        self._pending_sequences += 1
        if self._sequence_task is None or self._sequence_task.done():
            self._sequence_task = asyncio.create_task(self._play_pending_sequences())

    async def _play_pending_sequences(self):
        while self._pending_sequences:
            self._pending_sequences -= 1
            try:
                async with self.play_lock:
                    for repetition in range(self.repetitions):
                        self._completed.clear()
                        await self.player.play()
                        await asyncio.wait_for(self._completed.wait(), timeout=60)
                        if repetition < self.repetitions - 1 and self.interval_seconds > 0:
                            await asyncio.sleep(self.interval_seconds)
                log.info("Alarme %s jouée %d fois.", self.asset, self.repetitions)
            except Exception:
                log.exception("La lecture de l'alarme %s a échoué.", self.asset)
                self._pending_sequences = 0
                return
