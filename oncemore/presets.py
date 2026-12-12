"""Built-in project presets (File > New project, `oncemore new --preset`; DECISIONS §218).

A preset is a project template that comes with oncemore: the disc settings,
a top menu and the titles as empty slots (project templates, §184), for a
kind of disc people often make. It holds settings only, no files: the menus
are text on a theme colour, so a preset needs nothing beside the project.
A preset is never in the template library, so it cannot be renamed or
deleted; the person's own templates (projecttemplates) are listed beside it.
"""

import copy
import json
import os

from .errors import OncemoreError
from .project import PROJECT_FILENAME


def _top(heading, buttons, size=44):
    """A top menu: a heading and a column of text buttons [(id, label, action)]."""
    return {"id": "top", "texts": [{"text": heading, "x": 100, "y": 80, "size": size}],
            "buttons": [{"id": bid, "label": label, "x": 100, "y": 200 + 56 * i, "action": action}
                        for i, (bid, label, action) in enumerate(buttons)]}


PRESETS = [
    {"id": "recital-dvd",
     "name": {"en": "Recital / stage show (DVD)", "ja": "発表会・舞台（DVD）"},
     "description": {
         "en": "One show on a DVD: a top menu with Play and Scenes, a chapter menu of "
               "8 thumbnails a page, Dolby Digital sound at 256 kbit/s.",
         "ja": "公演 1 本の DVD。再生とシーンのトップメニュー、1 ページ 8 枚のチャプターメニュー、"
               "ドルビーデジタル 256 kbit/s の音声。"},
     "project": {
         "version": 1,
         "disc": {"label": "RECITAL", "standard": "NTSC", "aspect": "16:9", "target": "DVD5",
                  "first_play": "menu:top", "thumbnail_offset": 5,
                  "theme": {"background_color": "#1B1430", "text_color": "#F4EFE6",
                            "highlight_color": "#E8B04B", "select_color": "#FFFFFF"}},
         "titles": [
             {"id": "show", "name": "Show", "audio": {"codec": "ac3", "bitrate": "256k"},
              "end_action": "menu:top", "remote_menu": "top",
              "auto_chapter_menu": {"id": "scenes", "title": "Scenes", "back": "menu:top",
                                    "chapters_per_page": 8, "label_format": "Scene {n}"}}],
         "menus": [_top("Recital", [("play", "PLAY", "title:show"),
                                    ("scenes", "SCENES", "menu:scenes")])]}},
    {"id": "wedding-bluray",
     "name": {"en": "Wedding / event (Blu-ray)", "ja": "結婚式・イベント（Blu-ray）"},
     "description": {
         "en": "Two parts on a Blu-ray (the ceremony and the reception) with Play all, "
               "rounded chapter thumbnails and a finer picture (quality 18).",
         "ja": "2 部構成（挙式と披露宴）の Blu-ray。すべて再生、角の丸いチャプターのサムネイル、"
               "高めの画質（品質 18）。"},
     "project": {
         "version": 1,
         "disc": {"label": "WEDDING", "standard": "NTSC", "aspect": "16:9", "target": "DVD5",
                  "format": "bluray", "first_play": "menu:top", "thumbnail_offset": 5,
                  "bluray": {"target": "BD25", "video": "1080", "quality": 18},
                  "theme": {"background_color": "#F6F1E7", "text_color": "#4A3B2A",
                            "highlight_color": "#B8893B", "select_color": "#7A5A2B"}},
         "titles": [
             {"id": "ceremony", "name": "Ceremony", "audio": {"codec": "ac3", "bitrate": "256k"},
              "end_action": "title:reception", "remote_menu": "top"},
             {"id": "reception", "name": "Reception", "audio": {"codec": "ac3", "bitrate": "256k"},
              "end_action": "menu:top", "remote_menu": "top",
              "auto_chapter_menu": {"id": "scenes", "title": "Scenes", "back": "menu:top",
                                    "chapters_per_page": 6, "thumbnail_mask": "rounded",
                                    "heading_align": "center", "label_align": "center"}}],
         "menus": [_top("Our Wedding", [("all", "PLAY ALL", "playall"),
                                        ("ceremony", "CEREMONY", "title:ceremony"),
                                        ("reception", "RECEPTION", "title:reception"),
                                        ("scenes", "SCENES", "menu:scenes")])]}},
    {"id": "concert-hifi-bluray",
     # (24-bit disc LPCM, DECISIONS §216 and §218)
     "name": {"en": "Concert – high-fidelity audio (Blu-ray, LPCM 24-bit 48 kHz)",
              "ja": "コンサート・高音質（Blu-ray、LPCM 24 ビット 48 kHz）"},
     "description": {
         "en": "Music first: the sound as uncompressed 24-bit LPCM stereo at 48 kHz, a chapter menu "
               "of songs, and a fine picture (quality 18).",
         "ja": "音楽を優先。音声は非圧縮の 24 ビット LPCM ステレオ 48 kHz、曲ごとのチャプターメニュー、"
               "高めの画質（品質 18）。"},
     "project": {
         "version": 1,
         "disc": {"label": "CONCERT", "standard": "NTSC", "aspect": "16:9", "target": "DVD5",
                  "format": "bluray", "first_play": "menu:top", "thumbnail_offset": 10,
                  "bluray": {"target": "BD25", "video": "1080", "quality": 18},
                  "theme": {"background_color": "#0E0E10", "text_color": "#E6E6E6",
                            "highlight_color": "#5FB3D9", "select_color": "#FFFFFF"}},
         "titles": [
             {"id": "concert", "name": "Concert", "audio": {"codec": "lpcm", "channels": 2, "lpcm_bits": 24},
              "end_action": "menu:top", "remote_menu": "top",
              "auto_chapter_menu": {"id": "songs", "title": "Songs", "back": "menu:top",
                                    "chapters_per_page": 8, "label_format": "Song {n}"}}],
         "menus": [_top("Concert", [("play", "PLAY", "title:concert"),
                                    ("songs", "SONGS", "menu:songs")])]}},
    {"id": "concert-hifi-dvd",
     # (24-bit DVD LPCM, DECISIONS §222)
     "name": {"en": "Concert – high-fidelity audio (DVD, LPCM 24-bit 48 kHz)",
              "ja": "コンサート・高音質（DVD、LPCM 24 ビット 48 kHz）"},
     "description": {
         "en": "Music first on a DVD: the sound as uncompressed 24-bit LPCM stereo at 48 kHz "
               "(2.3 Mbit/s, so the picture gets a little less), a chapter menu of songs.",
         "ja": "音楽を優先した DVD。音声は非圧縮の 24 ビット LPCM ステレオ 48 kHz（2.3 Mbit/s 使うため、"
               "映像の割り当ては少し減ります）、曲ごとのチャプターメニュー。"},
     "project": {
         "version": 1,
         "disc": {"label": "CONCERT", "standard": "NTSC", "aspect": "16:9", "target": "DVD5",
                  "first_play": "menu:top", "thumbnail_offset": 10,
                  "theme": {"background_color": "#0E0E10", "text_color": "#E6E6E6",
                            "highlight_color": "#5FB3D9", "select_color": "#FFFFFF"}},
         "titles": [
             {"id": "concert", "name": "Concert", "audio": {"codec": "lpcm", "channels": 2, "lpcm_bits": 24},
              "end_action": "menu:top", "remote_menu": "top",
              "auto_chapter_menu": {"id": "songs", "title": "Songs", "back": "menu:top",
                                    "chapters_per_page": 8, "label_format": "Song {n}"}}],
         "menus": [_top("Concert", [("play", "PLAY", "title:concert"),
                                    ("songs", "SONGS", "menu:songs")])]}},
    {"id": "home-movies",
     "name": {"en": "Home movies / slideshow (DVD)", "ja": "ホームビデオ・スライドショー（DVD）"},
     "description": {
         "en": "Clips from phones and cameras, or pictures: fitted into the frame, the sound "
               "brought to one level (-23 LUFS), a chapter menu of 6 thumbnails a page.",
         "ja": "スマートフォンやカメラの動画、または写真から。画面に収め、音量を揃え（-23 LUFS）、"
               "1 ページ 6 枚のチャプターメニュー。"},
     "project": {
         "version": 1,
         "disc": {"label": "HOME_MOVIES", "standard": "NTSC", "aspect": "16:9",
                  "target": "DVD5", "first_play": "menu:top", "thumbnail_offset": 2,
                  "theme": {"background_color": "#1F3A2E", "text_color": "#FFF8E7",
                            "highlight_color": "#F2C14E", "select_color": "#FFFFFF"}},
         "titles": [
             {"id": "movies", "name": "Home movies", "fit": "fit",
              "audio": {"codec": "ac3", "bitrate": "192k", "loudness": -23},
              "end_action": "menu:top", "remote_menu": "top",
              "auto_chapter_menu": {"id": "scenes", "title": "Scenes", "back": "menu:top",
                                    "chapters_per_page": 6, "thumbnail_mask": "rounded"}}],
         "menus": [_top("Home Movies", [("play", "PLAY", "title:movies"),
                                        ("scenes", "SCENES", "menu:scenes")])]}},
]

_BY_ID = {p["id"]: p for p in PRESETS}


def list_presets(lang=None):
    """[{id, name, description, format, titles, builtin}]: name and description
    as {en, ja}, or as text in `lang` when it is given."""
    out = []
    for p in PRESETS:
        data = p["project"]
        pick = (lambda d: d.get(lang) or d["en"]) if lang else (lambda d: dict(d))   # noqa: E731
        out.append({"id": p["id"], "name": pick(p["name"]),
                    "description": pick(p["description"]),
                    "format": data["disc"].get("format", "dvd"),
                    "titles": [{"id": t["id"], "name": t.get("name") or t["id"]}
                               for t in data["titles"]],
                    "builtin": True})
    return out


def project(pid):
    """The project JSON of preset `pid` (a new dict)."""
    if pid not in _BY_ID:
        raise OncemoreError(f"no preset {pid!r}",
                            hint="Built-in presets: " + ", ".join(_BY_ID) + ".")
    return copy.deepcopy(_BY_ID[pid]["project"])


def new(pid, folder, label=None, standard=None, aspect=None, force=False):
    """A new project in `folder` (created if missing) from preset `pid`, its
    titles empty slots; the label, standard and aspect given replace the
    preset's. Returns {project, slots, files}, as projecttemplates.new."""
    from .projecttemplates import slots
    data = project(pid)
    if standard is not None:
        if standard not in ("NTSC", "PAL"):
            raise OncemoreError(f"bad standard {standard!r}")
        data["disc"]["standard"] = standard
    if aspect is not None:
        if aspect not in ("16:9", "4:3"):
            raise OncemoreError(f"bad aspect {aspect!r}")
        data["disc"]["aspect"] = aspect
    if isinstance(label, str) and label.strip():
        data["disc"]["label"] = label.strip()
    path = os.path.join(folder, PROJECT_FILENAME)
    if os.path.exists(path) and not force:
        raise OncemoreError(f"{folder} already has a project",
                            hint="Choose an empty folder for the new project.")
    os.makedirs(os.path.join(folder, "media"), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(path + ".tmp", path)
    return {"project": path, "slots": slots(data), "files": []}
