# Now-playing info + media controls, using the Windows media API (same one the volume flyout uses).
import asyncio, threading, datetime
from PySide6.QtCore import QObject, Signal


class AsyncThread:
    """Runs an asyncio loop in a background thread (WinRT calls live here)."""
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()

    def submit(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self.loop)


class Media(QObject):
    changed = Signal(object)  # dict with the current state

    def __init__(self, runner):
        super().__init__()
        self.runner = runner
        self.session = None
        self._thumb_key = None
        self._thumb = None
        runner.submit(self._poll())

    async def _poll(self):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Mgr
        mgr = None
        while True:
            try:
                if mgr is None:
                    mgr = await Mgr.request_async()
                self.changed.emit(await self._read(mgr.get_current_session()))
            except Exception:
                mgr = None
                self.changed.emit({"has": False})
            await asyncio.sleep(1)

    async def _read(self, s):
        self.session = s
        if not s:
            return {"has": False}
        p = await s.try_get_media_properties_async()
        pb = s.get_playback_info()
        tl = s.get_timeline_properties()
        playing = pb.playback_status == 4  # PLAYING
        pos = tl.position.total_seconds()
        dur = (tl.end_time - tl.start_time).total_seconds()
        if playing:  # position is only updated now and then; add the time since then
            try:
                pos += (datetime.datetime.now(datetime.timezone.utc) - tl.last_updated_time).total_seconds()
            except Exception:
                pass
        key = (p.title, p.artist)
        if key != self._thumb_key:
            self._thumb_key = key
            self._thumb = await self._read_thumb(p.thumbnail)
        app = s.source_app_user_model_id or ""
        app = app.split("!")[-1].split("\\")[-1].replace(".exe", "")
        app = {"SpotifyAB.SpotifyMusic_zpdnekdrzrea0": "Spotify"}.get(app, app)
        return {"has": True, "title": p.title or "Unknown", "artist": p.artist or "", "app": app,
                "playing": playing, "pos": max(0.0, min(pos, dur)) if dur > 0 else 0.0, "dur": dur,
                "thumb": self._thumb}

    @staticmethod
    async def _read_thumb(ref):
        if ref is None:
            return None
        try:
            from winrt.windows.storage.streams import Buffer, InputStreamOptions
            stream = await ref.open_read_async()
            buf = Buffer(stream.size)
            await stream.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
            return bytes(memoryview(buf))
        except Exception:
            return None

    # ---- controls (called from the UI thread) ----
    def _do(self, make):
        async def run():
            try:
                if self.session:
                    await make(self.session)
            except Exception:
                pass
        self.runner.submit(run())

    def play_pause(self): self._do(lambda s: s.try_toggle_play_pause_async())
    def next(self): self._do(lambda s: s.try_skip_next_async())
    def prev(self): self._do(lambda s: s.try_skip_previous_async())
    def stop(self): self._do(lambda s: s.try_stop_async())
    def seek(self, seconds): self._do(lambda s: s.try_change_playback_position_async(int(seconds * 10_000_000)))
