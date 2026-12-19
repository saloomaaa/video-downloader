import os
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.label import Label
from kivy.uix.progressbar import ProgressBar
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton
from kivy.utils import platform

import yt_dlp
from yt_dlp.utils import DownloadCancelled


def out_dir(app):
    if platform == "android":
        try:
            from android.storage import primary_external_storage_path
            d = os.path.join(primary_external_storage_path(), "Download", "VideoDownloader")
            os.makedirs(d, exist_ok=True)
            return d
        except Exception:
            return app.user_data_dir
    d = os.path.join(os.path.expanduser("~"), "Downloads", "VideoDownloader")
    os.makedirs(d, exist_ok=True)
    return d


class Root(BoxLayout):
    def __init__(self, app, **kw):
        super().__init__(orientation="vertical", padding=dp(12), spacing=dp(8), **kw)
        self.app = app
        self.info = None
        self.is_playlist = False
        self.count = 0
        self.cancel = False

        self.add_widget(Label(text="Video Downloader", font_size="22sp", size_hint_y=None, height=dp(40)))

        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        self.url = TextInput(hint_text="Paste video or playlist link", multiline=False)
        paste = Button(text="Paste", size_hint_x=None, width=dp(70), on_release=self.paste)
        row.add_widget(self.url)
        row.add_widget(paste)
        self.add_widget(row)

        pl = BoxLayout(size_hint_y=None, height=dp(36))
        self.pl_check = CheckBox(size_hint_x=None, width=dp(40))
        pl.add_widget(self.pl_check)
        pl.add_widget(Label(text="Download the whole playlist", halign="left"))
        self.add_widget(pl)

        self.fetch_btn = Button(text="Analyze link", size_hint_y=None, height=dp(46), on_release=self.fetch)
        self.add_widget(self.fetch_btn)

        self.title_lbl = Label(text="", size_hint_y=None, height=dp(48), halign="center")
        self.title_lbl.bind(size=lambda w, s: setattr(w, "text_size", (s[0], None)))
        self.add_widget(self.title_lbl)
        self.tip_lbl = Label(text="", color=(0.2, 0.8, 0.5, 1), size_hint_y=None, height=dp(60), halign="center")
        self.tip_lbl.bind(size=lambda w, s: setattr(w, "text_size", (s[0], None)))
        self.add_widget(self.tip_lbl)

        modes = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        self.t_video = ToggleButton(text="Video", group="mode", state="down", on_release=self.refresh)
        self.t_audio = ToggleButton(text="Audio only", group="mode", on_release=self.refresh)
        modes.add_widget(self.t_video)
        modes.add_widget(self.t_audio)
        self.add_widget(modes)

        opts = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        self.quality = Spinner(text="Quality", values=[])
        self.fmt = Spinner(text="Format", values=[])
        opts.add_widget(self.quality)
        opts.add_widget(self.fmt)
        self.add_widget(opts)

        btns = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(6))
        self.dl_btn = Button(text="Download", disabled=True, on_release=self.download)
        self.stop_btn = Button(text="Stop", disabled=True, on_release=self.stop)
        btns.add_widget(self.dl_btn)
        btns.add_widget(self.stop_btn)
        self.add_widget(btns)

        self.bar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(14))
        self.add_widget(self.bar)
        self.status = Label(text="Ready", size_hint_y=None, height=dp(60), halign="center")
        self.status.bind(size=lambda w, s: setattr(w, "text_size", (s[0], None)))
        self.add_widget(self.status)
        self.add_widget(Label())  # spacer
        self.refresh()

    # ---------- helpers ----------
    def ui(self, fn):
        Clock.schedule_once(lambda dt: fn(), 0)

    def set_status(self, text):
        self.ui(lambda: setattr(self.status, "text", text))

    def paste(self, *a):
        try:
            self.url.text = Clipboard.paste() or ""
        except Exception:
            pass

    def heights(self):
        if self.is_playlist:
            return [720, 480, 360]
        if not self.info:
            return []
        hs = {f["height"] for f in self.info.get("formats", [])
              if f.get("height") and f.get("vcodec") not in (None, "none")
              and f.get("acodec") not in (None, "none")}
        return sorted(hs, reverse=True)

    def audio_mode(self):
        return self.t_audio.state == "down"

    def refresh(self, *a):
        if not self.audio_mode():
            hs = self.heights()
            vals = [("Up to %dp" % h if self.is_playlist else "%dp" % h) for h in hs] or ["Best"]
            self.quality.values = vals
            self.quality.text = vals[0]
            self.fmt.values = ["mp4"]
            self.fmt.text = "mp4"
        else:
            self.quality.values = ["Best"]
            self.quality.text = "Best"
            self.fmt.values = ["m4a", "webm"]
            self.fmt.text = "m4a"

    # ---------- fetch ----------
    def fetch(self, *a):
        url = self.url.text.strip()
        if not url:
            return
        if "/playlist" in url:
            self.pl_check.active = True
        self.fetch_btn.disabled = True
        self.set_status("Analyzing link...")
        threading.Thread(target=self._fetch, args=(url, self.pl_check.active), daemon=True).start()

    def _fetch(self, url, want_pl):
        opts = {"quiet": True, "noplaylist": not want_pl, "cachedir": False}
        if want_pl:
            opts["extract_flat"] = "in_playlist"
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            self.info = info
            self.is_playlist = info.get("_type") == "playlist"
            self.count = len(list(info.get("entries") or [])) if self.is_playlist else 1
            self.ui(self._fetched)
        except Exception as e:
            self.set_status("Error: %s" % str(e)[:200])
        finally:
            self.ui(lambda: setattr(self.fetch_btn, "disabled", False))

    def _fetched(self):
        info = self.info
        if self.is_playlist:
            self.title_lbl.text = "Playlist: %s (%d videos)" % (info.get("title", ""), self.count)
            tip = ("Tip: big playlist -> Audio only (m4a) saves time and space"
                   if self.count > 30 else "Tip: 720p mp4, or Audio only for music/lectures")
        else:
            dur = int(info.get("duration") or 0)
            self.title_lbl.text = "%s (%d:%02d)" % (info.get("title", ""), dur // 60, dur % 60)
            if not self.heights():
                self.t_audio.state = "down"
                self.t_video.state = "normal"
                tip = "Tip: audio content -> Audio only"
            elif dur > 3600:
                tip = "Tip: long video -> 360p/720p mp4 to save space"
            else:
                tip = "Tip: 720p mp4 (best quality with sound), or Audio only m4a"
        self.tip_lbl.text = tip
        self.refresh()
        self.dl_btn.disabled = False
        self.set_status("Choose quality and format, then tap Download")

    # ---------- download ----------
    def stop(self, *a):
        self.cancel = True
        self.set_status("Stopping...")

    def hook(self, d):
        if self.cancel:
            raise DownloadCancelled()
        inf = d.get("info_dict", {})
        idx, n = inf.get("playlist_index"), inf.get("n_entries")
        prefix = "(%s/%s) " % (idx, n) if idx and n else ""
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                pct = d["downloaded_bytes"] * 100 / total
                self.ui(lambda: setattr(self.bar, "value", pct))
            self.set_status("%sDownloading %s %s\n%s" % (
                prefix, d.get("_percent_str", "").strip(), d.get("_speed_str", "").strip(),
                (inf.get("title") or "")[:60]))
        elif d["status"] == "finished":
            self.set_status(prefix + "Finishing...")

    def download(self, *a):
        self.cancel = False
        self.dl_btn.disabled = True
        self.stop_btn.disabled = False
        self.bar.value = 0
        threading.Thread(target=self._download, daemon=True).start()

    def _download(self):
        url = self.url.text.strip()
        base = out_dir(self.app)
        if self.is_playlist:
            out = os.path.join(base, "%(playlist_title)s", "%(playlist_index)03d - %(title)s.%(ext)s")
        else:
            out = os.path.join(base, "%(title)s.%(ext)s")
        opts = {
            "outtmpl": out,
            "noplaylist": not self.is_playlist,
            "progress_hooks": [self.hook],
            "quiet": True,
            "cachedir": False,
            "ignoreerrors": self.is_playlist,
            "windowsfilenames": True,
        }
        if not self.audio_mode():
            q = self.quality.text.replace("Up to", "").strip()
            if q.endswith("p") and q[:-1].isdigit():
                h = q[:-1]
                opts["format"] = "best[height<=%s][ext=mp4]/best[height<=%s]/best" % (h, h)
            else:
                opts["format"] = "best[ext=mp4]/best"
        else:
            ext = self.fmt.text
            opts["format"] = "bestaudio[ext=%s]/bestaudio" % ext
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            self.ui(lambda: setattr(self.bar, "value", 100))
            self.set_status("Done! Saved in:\n" + base)
        except DownloadCancelled:
            self.set_status("Stopped")
        except Exception as e:
            self.set_status("Error: %s" % str(e)[:200])
        finally:
            self.ui(lambda: (setattr(self.dl_btn, "disabled", False), setattr(self.stop_btn, "disabled", True)))


class DownloaderApp(App):
    title = "Video Downloader"

    def build(self):
        if platform == "android":
            try:
                from android.permissions import request_permissions, Permission
                request_permissions([Permission.WRITE_EXTERNAL_STORAGE, Permission.READ_EXTERNAL_STORAGE])
            except Exception:
                pass
        return Root(self)


if __name__ == "__main__":
    DownloaderApp().run()
