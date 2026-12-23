"""Record one call as a video: the live screen, with the call's sound from this computer's microphone.

.venv/bin/python -m tools.record              start this while tools.live is running, then make the call
.venv/bin/python -m tools.record --no-sound   the picture only

Put the phone on speaker near the computer. Recording stops by itself when the call ends, or with Ctrl+C.
Files are saved in recordings/, which Git ignores. Needs ffmpeg, and `playwright install chromium` once.
"""
import argparse
import signal
import subprocess
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

SIZE = {"width": 1920, "height": 1080}
STATUS = "document.getElementById('status').textContent"
ENCODE = ["-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart"]


def length(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


def start_microphone(path):
    # Its own session, so Ctrl+C reaches only this script and the sound file is closed properly.
    mic = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "avfoundation", "-i", ":default", str(path)],
                           stdin=subprocess.PIPE, start_new_session=True)
    time.sleep(2)
    if mic.poll() is not None or not path.exists():
        mic.kill()
        raise SystemExit("The microphone didn't start. Allow your terminal app in System Settings > "
                         "Privacy & Security > Microphone, then try again.")
    return mic


def stop_microphone(mic):
    mic.send_signal(signal.SIGINT)
    mic.wait(timeout=10)
    return time.time()


def record(url, folder, sound=True, wait=600):
    folder.mkdir(parents=True, exist_ok=True)
    name = datetime.now().strftime("call-%Y%m%d-%H%M%S")
    wav, final = folder / f"{name}.wav", folder / f"{name}.mp4"
    mic = start_microphone(wav) if sound else None
    began = None
    with sync_playwright() as p:
        browser = p.chromium.launch(handle_sigint=False)
        context = browser.new_context(viewport=SIZE, record_video_dir=folder, record_video_size=SIZE)
        page = context.new_page()
        page.goto(url)
        print("Recording. Make the call now.", flush=True)
        try:
            page.wait_for_timeout(1000)  # let the screen finish replaying any earlier call
            page.wait_for_function(f"document.querySelector('.line') && {STATUS} !== 'Call ended'", timeout=wait * 1000)
            began = time.time()
            print("Call started.", flush=True)
            page.wait_for_function(f"{STATUS} === 'Call ended'", timeout=wait * 1000)
            print("Call ended.", flush=True)
            page.wait_for_timeout(3000)
        except KeyboardInterrupt:
            print("Stopping.", flush=True)
        finally:
            heard_until = stop_microphone(mic) if mic else None
            closed = time.time()
            context.close()
            raw = Path(page.video.path())
            browser.close()
    # Both files are lined up by when they ended, because neither reports exactly when it began.
    skip = max(0, (began or 0) - (closed - length(raw)) - 1)
    command = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{skip:.3f}", "-i", str(raw)]
    if mic:
        sound_skip = max(0, (began or 0) - (heard_until - length(wav)) - 1)
        command += ["-ss", f"{sound_skip:.3f}", "-i", str(wav), "-c:a", "aac", "-b:a", "192k", "-shortest"]
    subprocess.run([*command, *ENCODE, str(final)], check=True)
    print(f"Saved {final} ({length(final):.0f} seconds)")
    return final


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-sound", action="store_true")
    parser.add_argument("--url", default="http://localhost:8001")
    options = parser.parse_args()
    record(options.url, Path("recordings"), sound=not options.no_sound)
