"""Link transitions made here (DECISIONS §246).

A button's `transition_effect` (a slideshow transition's name: dissolve,
wipes, slides, circles ...) is a link transition oncemore makes itself:
its menu's picture going into the picture of the menu it links to (or into
black, for a link to a title, chapter, playlist or play all) over
`transition_duration` seconds. It is rendered once, before anything is
encoded (build.inspect), to a video in the project's cache; the button's
`transition` is then that video, and from there it is a link transition
like one made in a video editor (§P45): a menu program of its own on a
DVD, a title of its own on a Blu-ray, a clip in the web version.

The pictures are the menus at rest (MenuBuilder.render_base: the first
picture of a motion menu, no highlight), drawn at the size of the disc
being made (the HD frame for a Blu-ray and the web version).
"""

import os
import shutil

from . import encode
from .errors import OncemoreError
from .menu import MenuBuilder
from .project import parse_action
from .slideshow import TRANSITIONS


def target_menu(project, button):
    """The menu a button's link goes to (None: a title, chapter, playlist
    or play all, which the transition goes into black for)."""
    kind, mid, _ = parse_action(button.action)
    return project.menu(mid) if kind == "menu" else None


def render(project, menu, button, out, font, log_dir=None):
    """Render `button`'s transition_effect from `menu` to `out` (FFV1 in
    Matroska, no sound: the disc's encoders add silence)."""
    effect = TRANSITIONS.get(button.transition_effect)
    if effect is None:
        raise OncemoreError(f"menu {menu.id!r} button {button.id!r}: no transition "
                            f"{button.transition_effect!r}")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    work = f"{out}.{os.getpid()}.work"
    try:
        mb = MenuBuilder(project, work, font=font)
        pictures = []
        for k, m in enumerate((menu, target_menu(project, button))):
            if m is None:
                continue
            path = os.path.join(work, f"picture{k}.png")
            shutil.copyfile(mb.render_base(m), path)
            pictures.append(path)
        num, den = project.disc.fps
        dur = button.transition_duration
        H, W = project.disc.height, mb.dw
        inputs = []
        for p in pictures:
            inputs += ["-loop", "1", "-framerate", f"{num}/{den}", "-t", f"{dur:.3f}", "-i", p]
        if len(pictures) == 1:
            inputs += ["-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r={num}/{den}:d={dur:.3f}"]
        fit = f"scale={W}:{H},setsar=1,fps={num}/{den},format=yuv420p"
        graph = (f"[0:v]{fit}[a];[1:v]{fit}[b];"
                 f"[a][b]xfade=transition={effect}:duration={dur:.3f}:offset=0[v]")
        tmp = f"{out}.{os.getpid()}.part"
        encode.run_ffmpeg(inputs + ["-filter_complex", graph, "-map", "[v]", "-c:v", "ffv1",
                                    "-level", "3", "-t", f"{dur:.3f}", "-f", "matroska", tmp],
                          dur, os.path.join(log_dir or work, f"linkfx-{os.path.basename(out)}.log"),
                          None, what=f"ffmpeg (transition {button.transition_effect})")
        os.replace(tmp, out)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out
