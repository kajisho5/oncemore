"""The disc the film's numbers are measured on: a recital of MINUTES with 40 named
chapters, a chapter menu with thumbnails, a subtitle each 5 s, LPCM sound, two more titles.

    python make_project.py FOLDER [MINUTES]
"""
import json
import os
import subprocess
import sys

folder, minutes = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 30
os.makedirs(os.path.join(folder, "media"), exist_ok=True)
long = minutes * 60


def ts(x):
    h, m, s = int(x // 3600), int(x // 60 % 60), x % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def video(name, seconds, size="640x360"):
    out = os.path.join(folder, "media", name)
    if not os.path.exists(out):
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"testsrc2=size={size}:rate=30000/1001:duration={seconds}", "-f", "lavfi", "-i",
                        f"sine=frequency=440:sample_rate=48000:duration={seconds}", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", out], check=True)


video("recital.mp4", long)
video("making.mp4", 60)
video("bonus.mp4", 30)
with open(os.path.join(folder, "media", "recital.srt"), "w") as f:
    for k in range(long // 5):
        a, b = ts(k * 5 + .5).replace(".", ","), ts(k * 5 + 4.5).replace(".", ",")
        f.write(f"{k + 1}\n{a} --> {b}\nLine {k + 1} of the recital\n\n")

step = long / 40
project = {
    "version": 1,
    "disc": {"label": "RECITAL_2026", "standard": "NTSC", "aspect": "16:9", "target": "DVD5",
             "first_play": "menu:main", "title_key": "menu:main"},
    "titles": [
        {"id": "show", "name": "The recital", "source": "media/recital.mp4",
         "chapters": [{"time": ts(k * step), "name": f"{k + 1}. Player {k + 1}"} for k in range(40)],
         "audio": {"codec": "lpcm"},
         "subtitles": [{"file": "media/recital.srt", "lang": "en"}],
         "end_action": "menu:main", "auto_chapter_menu": {"id": "chapters", "back": "menu:main"}},
        {"id": "making", "name": "The making", "source": "media/making.mp4",
         "chapters": [0, 20, 40], "audio": {"codec": "ac3", "bitrate": "192k"}, "end_action": "menu:main"},
        {"id": "bonus", "name": "Bonus", "source": "media/bonus.mp4", "chapters": [0],
         "audio": {"codec": "ac3", "bitrate": "192k"}, "end_action": "menu:main"}],
    "menus": [
        {"id": "main", "background_color": "#101014",
         "texts": [{"text": "RECITAL 2026", "x": 100, "y": 70, "size": 52}],
         "buttons": [
             {"id": "all", "label": "PLAY ALL", "x": 100, "y": 180, "action": "playall"},
             {"id": "ch", "label": "CHAPTERS", "x": 100, "y": 230, "action": "menu:chapters"},
             {"id": "making", "label": "THE MAKING", "x": 100, "y": 280, "action": "title:making"},
             {"id": "bonus", "label": "BONUS", "x": 100, "y": 330, "action": "title:bonus"},
             {"id": "setup", "label": "SET UP", "x": 100, "y": 380, "action": "menu:setup"}]},
        {"id": "setup", "background_color": "#101014",
         "texts": [{"text": "SET UP", "x": 100, "y": 70, "size": 44}],
         "buttons": [
             {"id": "on", "label": "SUBTITLES ON", "x": 100, "y": 200, "action": "subtitle:1"},
             {"id": "off", "label": "SUBTITLES OFF", "x": 100, "y": 250, "action": "subtitle:off"},
             {"id": "back", "label": "BACK", "x": 100, "y": 330, "action": "menu:main"}]}]}
with open(os.path.join(folder, "project.oncemore.json"), "w") as f:
    json.dump(project, f, indent=1)
print("made", folder, minutes, "min")
