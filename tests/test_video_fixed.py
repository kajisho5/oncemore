"""Settings that were fixed (DECISIONS §182): a title's fit (bars of a colour,
or filled and cropped), the Blu-ray's quality, the web version's size,
quality and sound, and a fade through black between clips.

The encode commands are checked as ffmpeg is given them (run_ffmpeg is
replaced); a project that sets none of the new keys gets the commands 1.6.4
gave, word for word (GOLDEN_1_6_4, written by 1.6.4 from the same
scenario). The fade is also run through ffmpeg on two short synthetic clips,
and the app's fields are used in a browser."""

import copy
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import bluray, clips, encode, pulldown, tools, web
from oncemore import build as B
from oncemore import project as P
from oncemore.errors import ProjectError
from oncemore.scaffold import sample_project

from .helpers import have
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = "/virtual/project.oncemore.json"
WIDE = {"duration": 24.0, "has_video": True, "has_audio": True, "width": 1280,
        "height": 720, "sar": 1, "fps": 29.97, "audio_streams": 1}
NARROW = dict(WIDE, width=640, height=480)                 # 4:3, a camcorder's
LACED = dict(WIDE, width=720, height=480, sar=32 / 27, fps=29.97, interlaced=True)
FULL_HD = dict(WIDE, width=1920, height=1080)
PROBES = {"/virtual/media/sample_a.mp4": dict(WIDE, duration=24.0),
          "/virtual/media/sample_b.mp4": dict(NARROW, duration=6.4, fps=25.0,
                                              audio_streams=0, has_audio=False),
          "/virtual/media/photo.jpg": dict(NARROW, width=400, height=300, duration=0.04,
                                           audio_streams=0, has_audio=False)}


def clip_data(data=None):
    """The sample project with its second title made of a video, a picture
    and a video."""
    data = copy.deepcopy(data or sample_project())
    t = data["titles"][1]
    del t["source"], t["chapters"]
    t["clips"] = [{"source": "media/sample_a.mp4", "in": "00:00:02", "out": 5},
                  {"source": "media/photo.jpg", "duration": 2},
                  {"source": "media/sample_b.mp4"}]
    return data


class Capture:
    """run_ffmpeg and tools.run replaced: the commands are kept, nothing runs;
    files are probed from PROBES."""

    def __enter__(self):
        self.calls = []
        self.patches = [
            mock.patch.object(encode, "run_ffmpeg",
                              lambda args, *a, **k: self.calls.append(list(args))),
            mock.patch.object(tools, "run",
                              lambda cmd, *a, **k: self.calls.append(["ffmpeg"] + list(cmd[1:]))),
            mock.patch.object(encode, "probe", lambda path: PROBES[path]),
            # (no file is written, so none has its flags set: DECISIONS §196)
            mock.patch.object(pulldown, "progressive_program_stream", lambda path: 0)]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()


def build(data):
    return P.build_project(data, ROOT, check_files=False)


def scenario(data=None):
    """Every encode command of the scenario GOLDEN_1_6_4 was written from:
    DVD titles (a 16:9 source, a 4:3 one, an interlaced one, the clips),
    Blu-ray titles and its menus' video options, web titles and a link
    transition, a thumbnail, and the clips' preview file."""
    data = data or sample_project()
    with Capture() as cap:
        p, q = build(data), build(clip_data(data))
        t1, ct = p.titles[0], q.title("t2")
        total = clips.apply(q, ct, PROBES.__getitem__)
        cinfo = dict(PROBES[ct.source], duration=total)
        for mode, info in (("progressive", WIDE), ("progressive", NARROW), ("interlaced", LACED)):
            t1.video_mode = mode
            encode.encode_title(t1, info, p.disc_for(t1), 6_000_000, "/w/t1.mpg", "/w",
                                probes={t1.source: info})
        t1.video_mode = "progressive"
        ct.video_mode = "progressive"
        encode.encode_title(ct, cinfo, q.disc_for(ct), 6_000_000, "/w/t2.mpg", "/w",
                            probes=PROBES)
        for info in (WIDE, NARROW):
            bluray.encode_title(t1, info, p.disc, 20_000_000, "/w/t1.m2ts", "/w",
                                probes={t1.source: info})
        bluray.encode_title(ct, cinfo, q.disc, 20_000_000, "/w/t2.m2ts", "/w", probes=PROBES)
        cap.calls.append(bluray.stream_video_args(p.disc.fps, 20_000_000, False, (), p.disc))
        for info in (WIDE, NARROW):
            web.encode_title(t1, info, p.disc, "/w/t1.mp4", "/w", probes={t1.source: info})
        web.encode_title(ct, cinfo, q.disc, "/w/t2.mp4", "/w", probes=PROBES)
        web.encode_clip("/virtual/media/tr.mp4", WIDE, p.disc, "/w/tr.mp4", "/w")
        encode.extract_thumbnail(t1.source, NARROW, p.disc_for(t1), 3.0, (160, 90),
                                 "/w/th.png", "/w/th.log")
        cap.calls.append([os.path.basename(clips.preview_path("/virtual", ct, q.disc_for(ct)))])
    return cap.calls


def arg(cmd, flag):
    """The value after `flag` in a command."""
    return cmd[cmd.index(flag) + 1]


GOLDEN_1_6_4 = [['-i', '/virtual/media/sample_a.mp4', '-map', '0:v:0', '-vf',
  'fps=30000/1001,scale=720:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,setdar=16/9',
  '-target', 'ntsc-dvd', '-aspect', '16:9', '-b:v', '6000000', '-maxrate', '9000000',
  '-bufsize', '1835008', '-g', '18', '-sc_threshold', '1000000000', '-force_key_frames',
  '7.607600,8.008000,15.615600,16.016000', '-color_primaries', 'smpte170m', '-color_trc',
  'smpte170m', '-colorspace', 'smpte170m', '-pass', '1', '-passlogfile', '/w/t1-pass', '-an',
  '-f', 'null', '/dev/null'],
 ['-i', '/virtual/media/sample_a.mp4', '-map', '0:v:0', '-vf',
  'fps=30000/1001,scale=720:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,setdar=16/9',
  '-target', 'ntsc-dvd', '-aspect', '16:9', '-b:v', '6000000', '-maxrate', '9000000',
  '-bufsize', '1835008', '-g', '18', '-sc_threshold', '1000000000', '-force_key_frames',
  '7.607600,8.008000,15.615600,16.016000', '-color_primaries', 'smpte170m', '-color_trc',
  'smpte170m', '-colorspace', 'smpte170m', '-pass', '2', '-passlogfile', '/w/t1-pass',
  '-filter_complex', '[0:a:0]aresample=48000,apad[a0]', '-map', '[a0]', '-c:a', 'ac3', '-b:a',
  '192000', '-ar', '48000', '-ac', '2', '-t', '24.000', '/w/t1.mpg'],
 ['-i', '/virtual/media/sample_a.mp4', '-map', '0:v:0', '-vf',
  'fps=30000/1001,scale=540:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,pad=720:480:90:0:color=black,setdar=16/9',
  '-target', 'ntsc-dvd', '-aspect', '16:9', '-b:v', '6000000', '-maxrate', '9000000',
  '-bufsize', '1835008', '-g', '18', '-sc_threshold', '1000000000', '-force_key_frames',
  '7.607600,8.008000,15.615600,16.016000', '-color_primaries', 'smpte170m', '-color_trc',
  'smpte170m', '-colorspace', 'smpte170m', '-pass', '1', '-passlogfile', '/w/t1-pass', '-an',
  '-f', 'null', '/dev/null'],
 ['-i', '/virtual/media/sample_a.mp4', '-map', '0:v:0', '-vf',
  'fps=30000/1001,scale=540:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,pad=720:480:90:0:color=black,setdar=16/9',
  '-target', 'ntsc-dvd', '-aspect', '16:9', '-b:v', '6000000', '-maxrate', '9000000',
  '-bufsize', '1835008', '-g', '18', '-sc_threshold', '1000000000', '-force_key_frames',
  '7.607600,8.008000,15.615600,16.016000', '-color_primaries', 'smpte170m', '-color_trc',
  'smpte170m', '-colorspace', 'smpte170m', '-pass', '2', '-passlogfile', '/w/t1-pass',
  '-filter_complex', '[0:a:0]aresample=48000,apad[a0]', '-map', '[a0]', '-c:a', 'ac3', '-b:a',
  '192000', '-ar', '48000', '-ac', '2', '-t', '24.000', '/w/t1.mpg'],
 ['-i', '/virtual/media/sample_a.mp4', '-map', '0:v:0', '-vf',
  'bwdif=mode=send_field,fps=60000/1001,scale=720:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,interlace=scan=tff:lowpass=off,setfield=tff,setdar=16/9',
  '-target', 'ntsc-dvd', '-aspect', '16:9', '-b:v', '6000000', '-maxrate', '9000000',
  '-bufsize', '1835008', '-g', '18', '-sc_threshold', '1000000000', '-flags', '+ilme+ildct',
  '-alternate_scan', '1', '-force_key_frames', '7.607600,8.008000,15.615600,16.016000',
  '-color_primaries', 'smpte170m', '-color_trc', 'smpte170m', '-colorspace', 'smpte170m',
  '-pass', '1', '-passlogfile', '/w/t1-pass', '-an', '-f', 'null', '/dev/null'],
 ['-i', '/virtual/media/sample_a.mp4', '-map', '0:v:0', '-vf',
  'bwdif=mode=send_field,fps=60000/1001,scale=720:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,interlace=scan=tff:lowpass=off,setfield=tff,setdar=16/9',
  '-target', 'ntsc-dvd', '-aspect', '16:9', '-b:v', '6000000', '-maxrate', '9000000',
  '-bufsize', '1835008', '-g', '18', '-sc_threshold', '1000000000', '-flags', '+ilme+ildct',
  '-alternate_scan', '1', '-force_key_frames', '7.607600,8.008000,15.615600,16.016000',
  '-color_primaries', 'smpte170m', '-color_trc', 'smpte170m', '-colorspace', 'smpte170m',
  '-pass', '2', '-passlogfile', '/w/t1-pass', '-filter_complex',
  '[0:a:0]aresample=48000,apad[a0]', '-map', '[a0]', '-c:a', 'ac3', '-b:a', '192000', '-ar',
  '48000', '-ac', '2', '-t', '24.000', '/w/t1.mpg'],
 ['-ss', '2.000000', '-t', '3.003000', '-i', '/virtual/media/sample_a.mp4', '-loop', '1',
  '-framerate', '30000/1001', '-t', '2.002000', '-i', '/virtual/media/photo.jpg', '-ss',
  '0.000000', '-t', '6.406400', '-i', '/virtual/media/sample_b.mp4', '-filter_complex',
  '[0:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=720:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=90,setpts=PTS-STARTPTS,format=yuv420p[v0];[1:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=540:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,pad=720:480:90:0:color=black,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=60,setpts=PTS-STARTPTS,format=yuv420p[v1];[2:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=540:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,pad=720:480:90:0:color=black,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=192,setpts=PTS-STARTPTS,format=yuv420p[v2];[v0][v1][v2]concat=n=3:v=1:a=0[v]',
  '-map', '[v]', '-target', 'ntsc-dvd', '-aspect', '16:9', '-b:v', '6000000', '-maxrate',
  '9000000', '-bufsize', '1835008', '-g', '18', '-sc_threshold', '1000000000',
  '-force_key_frames', '3.003000,4.604600,5.005000', '-color_primaries', 'smpte170m',
  '-color_trc', 'smpte170m', '-colorspace', 'smpte170m', '-pass', '1', '-passlogfile',
  '/w/t2-pass', '-f', 'null', '/dev/null'],
 ['-ss', '2.000000', '-t', '3.003000', '-i', '/virtual/media/sample_a.mp4', '-loop', '1',
  '-framerate', '30000/1001', '-t', '2.002000', '-i', '/virtual/media/photo.jpg', '-ss',
  '0.000000', '-t', '6.406400', '-i', '/virtual/media/sample_b.mp4', '-filter_complex',
  '[0:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=720:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=90,setpts=PTS-STARTPTS,format=yuv420p[v0];[0:a:0]aresample=48000,asetpts=PTS-STARTPTS,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,apad,atrim=end=3.003000,asetpts=PTS-STARTPTS[s0];[1:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=540:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,pad=720:480:90:0:color=black,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=60,setpts=PTS-STARTPTS,format=yuv420p[v1];anullsrc=channel_layout=stereo:sample_rate=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,atrim=end=2.002000,asetpts=PTS-STARTPTS[s1];[2:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=540:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,pad=720:480:90:0:color=black,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=192,setpts=PTS-STARTPTS,format=yuv420p[v2];anullsrc=channel_layout=stereo:sample_rate=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,atrim=end=6.406400,asetpts=PTS-STARTPTS[s2];[v0][s0][v1][s1][v2][s2]concat=n=3:v=1:a=1[v][cat];[cat]anull[a0]',
  '-map', '[v]', '-map', '[a0]', '-target', 'ntsc-dvd', '-aspect', '16:9', '-b:v', '6000000',
  '-maxrate', '9000000', '-bufsize', '1835008', '-g', '18', '-sc_threshold', '1000000000',
  '-force_key_frames', '3.003000,4.604600,5.005000', '-color_primaries', 'smpte170m',
  '-color_trc', 'smpte170m', '-colorspace', 'smpte170m', '-pass', '2', '-passlogfile',
  '/w/t2-pass', '-c:a', 'ac3', '-b:a', '192000', '-ar', '48000', '-ac', '2', '-t', '11.411',
  '/w/t2.mpg'],
 ['-i', '/virtual/media/sample_a.mp4', '-filter_complex',
  '[0:v:0]fps=30000/1001,scale=1920:1080:flags=bicubic:out_color_matrix=bt709:out_range=tv,setdar=16/9[v];[0:a:0]aresample=48000,apad[a0]',
  '-map', '[v]', '-map', '[a0]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '19',
  '-profile:v', 'high', '-level', '4.1', '-maxrate', '20000000', '-bufsize', '30000000',
  '-x264-params',
  'bluray-compat=1:slices=4:aud=1:nal-hrd=vbr:keyint=30:min-keyint=1:force-cfr=1:fake-interlaced=1:pic-struct=1',
  '-r', '30000/1001', '-pix_fmt', 'yuv420p', '-aspect', '16:9', '-color_primaries', 'bt709',
  '-color_trc', 'bt709', '-colorspace', 'bt709', '-forced-idr', '1', '-force_key_frames',
  '8.008000,16.016000', '-c:a:0', 'ac3', '-b:a:0', '192000', '-ar:a:0', '48000', '-ac:a:0', '2',
  '-streamid', '0:4113', '-streamid', '1:4352', '-t', '24.000', '-f', 'mpegts',
  '-mpegts_m2ts_mode', '1', '-muxrate', '48000000', '-mpegts_pmt_start_pid', '256', '/w/t1.m2ts'],
 ['-i', '/virtual/media/sample_a.mp4', '-filter_complex',
  '[0:v:0]fps=30000/1001,scale=1440:1080:flags=bicubic:out_color_matrix=bt709:out_range=tv,pad=1920:1080:240:0:color=black,setdar=16/9[v];[0:a:0]aresample=48000,apad[a0]',
  '-map', '[v]', '-map', '[a0]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '19',
  '-profile:v', 'high', '-level', '4.1', '-maxrate', '20000000', '-bufsize', '30000000',
  '-x264-params',
  'bluray-compat=1:slices=4:aud=1:nal-hrd=vbr:keyint=30:min-keyint=1:force-cfr=1:fake-interlaced=1:pic-struct=1',
  '-r', '30000/1001', '-pix_fmt', 'yuv420p', '-aspect', '16:9', '-color_primaries', 'bt709',
  '-color_trc', 'bt709', '-colorspace', 'bt709', '-forced-idr', '1', '-force_key_frames',
  '8.008000,16.016000', '-c:a:0', 'ac3', '-b:a:0', '192000', '-ar:a:0', '48000', '-ac:a:0', '2',
  '-streamid', '0:4113', '-streamid', '1:4352', '-t', '24.000', '-f', 'mpegts',
  '-mpegts_m2ts_mode', '1', '-muxrate', '48000000', '-mpegts_pmt_start_pid', '256', '/w/t1.m2ts'],
 ['-ss', '2.000000', '-t', '3.003000', '-i', '/virtual/media/sample_a.mp4', '-loop', '1',
  '-framerate', '30000/1001', '-t', '2.002000', '-i', '/virtual/media/photo.jpg', '-ss',
  '0.000000', '-t', '6.406400', '-i', '/virtual/media/sample_b.mp4', '-filter_complex',
  '[0:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=1920:1080:flags=bicubic:out_color_matrix=bt709:out_range=tv,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=90,setpts=PTS-STARTPTS,format=yuv420p[v0];[0:a:0]aresample=48000,asetpts=PTS-STARTPTS,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,apad,atrim=end=3.003000,asetpts=PTS-STARTPTS[s0];[1:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=1440:1080:flags=bicubic:out_color_matrix=bt709:out_range=tv,pad=1920:1080:240:0:color=black,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=60,setpts=PTS-STARTPTS,format=yuv420p[v1];anullsrc=channel_layout=stereo:sample_rate=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,atrim=end=2.002000,asetpts=PTS-STARTPTS[s1];[2:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=1440:1080:flags=bicubic:out_color_matrix=bt709:out_range=tv,pad=1920:1080:240:0:color=black,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=192,setpts=PTS-STARTPTS,format=yuv420p[v2];anullsrc=channel_layout=stereo:sample_rate=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,atrim=end=6.406400,asetpts=PTS-STARTPTS[s2];[v0][s0][v1][s1][v2][s2]concat=n=3:v=1:a=1[v][cat];[cat]anull[a0]',
  '-map', '[v]', '-map', '[a0]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '19',
  '-profile:v', 'high', '-level', '4.1', '-maxrate', '20000000', '-bufsize', '30000000',
  '-x264-params',
  'bluray-compat=1:slices=4:aud=1:nal-hrd=vbr:keyint=30:min-keyint=1:force-cfr=1:fake-interlaced=1:pic-struct=1',
  '-r', '30000/1001', '-pix_fmt', 'yuv420p', '-aspect', '16:9', '-color_primaries', 'bt709',
  '-color_trc', 'bt709', '-colorspace', 'bt709', '-forced-idr', '1', '-force_key_frames',
  '3.003000,5.005000', '-c:a:0', 'ac3', '-b:a:0', '192000', '-ar:a:0', '48000', '-ac:a:0', '2',
  '-streamid', '0:4113', '-streamid', '1:4352', '-t', '11.411', '-f', 'mpegts',
  '-mpegts_m2ts_mode', '1', '-muxrate', '48000000', '-mpegts_pmt_start_pid', '256', '/w/t2.m2ts'],
 ['-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-profile:v', 'high', '-level', '4.1',
  '-maxrate', '20000000', '-bufsize', '30000000', '-x264-params',
  'bluray-compat=1:slices=4:aud=1:nal-hrd=vbr:keyint=30:min-keyint=1:force-cfr=1:fake-interlaced=1:pic-struct=1',
  '-r', '30000/1001', '-pix_fmt', 'yuv420p', '-aspect', '16:9', '-color_primaries', 'bt709',
  '-color_trc', 'bt709', '-colorspace', 'bt709', '-forced-idr', '1'],
 ['-i', '/virtual/media/sample_a.mp4', '-filter_complex',
  '[0:v:0]fps=30000/1001,scale=1280:720:flags=bicubic:out_color_matrix=bt709:out_range=tv,setdar=16/9,setsar=1,format=yuv420p[v];[0:a:0]aresample=48000,apad[a0]',
  '-map', '[v]', '-map', '[a0]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '21',
  '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-c:a', 'aac', '-b:a',
  '160k', '-ac', '2', '-ar', '48000', '-t', '24.000', '/w/t1.mp4'],
 ['-i', '/virtual/media/sample_a.mp4', '-filter_complex',
  '[0:v:0]fps=30000/1001,scale=960:720:flags=bicubic:out_color_matrix=bt709:out_range=tv,pad=1280:720:160:0:color=black,setdar=16/9,setsar=1,format=yuv420p[v];[0:a:0]aresample=48000,apad[a0]',
  '-map', '[v]', '-map', '[a0]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '21',
  '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-c:a', 'aac', '-b:a',
  '160k', '-ac', '2', '-ar', '48000', '-t', '24.000', '/w/t1.mp4'],
 ['-ss', '2.000000', '-t', '3.003000', '-i', '/virtual/media/sample_a.mp4', '-loop', '1',
  '-framerate', '30000/1001', '-t', '2.002000', '-i', '/virtual/media/photo.jpg', '-ss',
  '0.000000', '-t', '6.406400', '-i', '/virtual/media/sample_b.mp4', '-filter_complex',
  '[0:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=1280:720:flags=bicubic:out_color_matrix=bt709:out_range=tv,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=90,setpts=PTS-STARTPTS,format=yuv420p[v0];[0:a:0]aresample=48000,asetpts=PTS-STARTPTS,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,apad,atrim=end=3.003000,asetpts=PTS-STARTPTS[s0];[1:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=960:720:flags=bicubic:out_color_matrix=bt709:out_range=tv,pad=1280:720:160:0:color=black,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=60,setpts=PTS-STARTPTS,format=yuv420p[v1];anullsrc=channel_layout=stereo:sample_rate=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,atrim=end=2.002000,asetpts=PTS-STARTPTS[s1];[2:v:0]setpts=PTS-STARTPTS,fps=30000/1001,scale=960:720:flags=bicubic:out_color_matrix=bt709:out_range=tv,pad=1280:720:160:0:color=black,setdar=16/9,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=192,setpts=PTS-STARTPTS,format=yuv420p[v2];anullsrc=channel_layout=stereo:sample_rate=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,atrim=end=6.406400,asetpts=PTS-STARTPTS[s2];[v0][s0][v1][s1][v2][s2]concat=n=3:v=1:a=1[v][cat];[cat]anull[a0]',
  '-map', '[v]', '-map', '[a0]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '21',
  '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-c:a', 'aac', '-b:a',
  '160k', '-ac', '2', '-ar', '48000', '-t', '11.411', '/w/t2.mp4'],
 ['-i', '/virtual/media/tr.mp4', '-filter_complex',
  '[0:v:0]fps=30000/1001,scale=1280:720:flags=bicubic:out_color_matrix=bt709:out_range=tv,setdar=16/9,setsar=1,format=yuv420p[v];[0:a:0]aresample=48000,apad[a]',
  '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '21',
  '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-c:a', 'aac', '-b:a',
  '160k', '-ac', '2', '-ar', '48000', '-t', '24.000', '/w/tr.mp4'],
 ['ffmpeg', '-hide_banner', '-nostdin', '-y', '-ss', '3.000', '-i',
  '/virtual/media/sample_a.mp4', '-frames:v', '1', '-vf',
  'scale=540:480:flags=bicubic:out_color_matrix=bt601:out_range=tv,pad=720:480:90:0:color=black,setdar=16/9,scale=iw*sar:ih,setsar=1,scale=160:90:force_original_aspect_ratio=decrease,pad=160:90:(ow-iw)/2:(oh-ih)/2,setsar=1',
  '/w/th.png'],
 ['332cfe45ab6513f2bd1bef37.mkv']]


def title_cmds(data, info, mode="progressive", fmt="dvd", fast=False):
    """The commands that encode the first title of `data` from `info`."""
    with Capture() as cap:
        p = build(data)
        t = p.titles[0]
        t.video_mode = mode
        if fmt == "dvd":
            encode.encode_title(t, info, p.disc_for(t), 6_000_000, "/w/t.mpg", "/w",
                                probes={t.source: info})
        elif fmt == "bluray":
            bluray.encode_title(t, info, p.disc, 20_000_000, "/w/t.m2ts", "/w", fast=fast,
                                probes={t.source: info})
        else:
            web.encode_title(t, info, p.disc, "/w/t.mp4", "/w", fast=fast,
                             probes={t.source: info})
    return cap.calls


def with_title(**keys):
    data = sample_project()
    data["titles"][0].update(keys)
    return data


def with_disc(**keys):
    data = sample_project()
    data["disc"].update(keys)
    return data


def clip_title(edit=None):
    """The clip title of clip_data (edit(data) first), measured."""
    data = clip_data()
    if edit:
        edit(data)
    p = build(data)
    t = p.title("t2")
    clips.apply(p, t, PROBES.__getitem__)
    t.video_mode = "progressive"
    return p, t


def errors(data):
    with self_raises() as cm:
        build(data)
    return " | ".join(f"{i['path']}: {i['message']}" for i in cm.exception.issues)


class self_raises:
    """assertRaises(ProjectError) outside a TestCase."""

    def __enter__(self):
        return self

    def __exit__(self, kind, exc, tb):
        if kind is None:
            raise AssertionError("the project was not refused")
        if not issubclass(kind, ProjectError):
            return False
        self.exception = exc
        return True


class TestDefaultsUnchanged(unittest.TestCase):
    def test_commands_as_in_1_6_4(self):
        # a project that sets none of the new keys: every command as 1.6.4
        # wrote it, word for word (and the clips' preview file the same).
        # One change since: a Blu-ray stream is muxed at -muxrate 48000000,
        # so that its arrival time stamps follow its clock (DECISIONS §195)
        self.assertEqual(scenario(), GOLDEN_1_6_4)

    def test_defaults(self):
        p = build(clip_data())
        d, t = p.disc, p.title("t2")
        self.assertEqual((d.bluray_quality, d.web_height, d.web_quality, d.web_audio_bitrate),
                         (19, 720, 21, 160_000))
        self.assertEqual((t.fit, t.background_color), ("fit", None))
        self.assertEqual([(c.fit, c.transition, c.transition_duration) for c in t.clips],
                         [(None, "cut", 0.5)] * 3)
        self.assertEqual(clips.picture_key(t), {})


class TestTitleFit(unittest.TestCase):
    def test_fill_crops_instead_of_bars(self):
        # a 4:3 camcorder recording on a 16:9 DVD: the top and bottom cut off
        vf = arg(title_cmds(with_title(fit="fill"), NARROW)[-1], "-vf")
        self.assertIn("crop=640:360,scale=720:480:", vf)
        self.assertNotIn("pad=", vf)
        # fit (the default): the whole picture with black bars at the sides
        vf = arg(title_cmds(with_title(fit="fit"), NARROW)[-1], "-vf")
        self.assertIn("scale=540:480:", vf)
        self.assertIn("pad=720:480:90:0:color=black", vf)
        self.assertNotIn("crop=", vf)
        # both passes of a two-pass encode
        first, second = title_cmds(with_title(fit="fill"), NARROW)
        self.assertEqual(arg(first, "-vf"), arg(second, "-vf"))

    def test_bar_colour(self):
        vf = arg(title_cmds(with_title(background_color="#203040"), NARROW)[-1], "-vf")
        self.assertIn("pad=720:480:90:0:color=0x203040", vf)

    def test_interlaced_cropped_after_the_fields_are_split(self):
        vf = arg(title_cmds(with_title(fit="fill"), dict(LACED, sar=8 / 9), "interlaced")[-1],
                 "-vf")
        self.assertTrue(vf.startswith("bwdif=mode=send_field,fps=60000/1001,crop="), vf)
        self.assertIn("interlace=scan=tff", vf)

    def test_bluray_and_web(self):
        graph = arg(title_cmds(with_title(fit="fill"), NARROW, fmt="bluray")[-1],
                    "-filter_complex")
        self.assertIn("crop=640:360,scale=1920:1080:", graph)
        self.assertNotIn("pad=", graph)
        graph = arg(title_cmds(with_title(background_color="#FFFFFF"), NARROW,
                               fmt="bluray")[-1], "-filter_complex")
        self.assertIn("pad=1920:1080:240:0:color=0xFFFFFF", graph)
        graph = arg(title_cmds(with_title(fit="fill"), NARROW, fmt="web")[-1], "-filter_complex")
        self.assertIn("crop=640:360,scale=1280:720:", graph)

    def test_clips_follow_the_title(self):
        def fill(data):
            data["titles"][1].update(fit="fill", background_color="#102030")
        p, t = clip_title(fill)
        chains = encode.clip_graph(t, PROBES, p.disc_for(t), "progressive")[1].split(";")
        video = [c for c in chains if c.startswith("[") and ":v:0]" in c]
        self.assertNotIn("crop=", video[0])       # 1280x720 is 16:9 already: nothing cut
        self.assertIn("crop=400:224,", video[1])  # a picture without a fit of its own
        self.assertIn("crop=640:360,", video[2])  # a 4:3 video
        # a picture with its own fit keeps it, with the title's bars
        p, t = clip_title(lambda d: (fill(d), d["titles"][1]["clips"][1].update(fit="fit")))
        chains = encode.clip_graph(t, PROBES, p.disc_for(t), "progressive")[1].split(";")
        self.assertNotIn("crop=", chains[2])
        self.assertIn("pad=720:480:", chains[2])
        self.assertIn("color=0x102030", chains[2])

    def test_thumbnail_follows(self):
        p = build(with_title(fit="fill"))
        t = p.titles[0]
        with Capture() as cap:
            encode.extract_thumbnail(t.source, NARROW, p.disc_for(t), 3.0, (160, 90),
                                     "/w/th.png", "/w/th.log", fit=encode.title_fit(t))
        self.assertIn("crop=640:360,", arg(cap.calls[0], "-vf"))

    def test_cache_keys(self):
        p, t = clip_title()
        a = clips.preview_path("/p", t, p.disc)
        key = B.title_cache_key(p, t, PROBES[t.source], 6_000_000, False)
        t.fit = "fill"
        self.assertNotEqual(a, clips.preview_path("/p", t, p.disc))
        self.assertNotEqual(key, B.title_cache_key(p, t, PROBES[t.source], 6_000_000, False))
        b = clips.preview_path("/p", t, p.disc)
        t.clips[1].fit = "fit"                     # (a picture that no longer follows)
        self.assertNotEqual(b, clips.preview_path("/p", t, p.disc))
        t.fit, t.clips[1].fit, t.background_color = "fit", None, "#FF0000"
        self.assertNotEqual(a, clips.preview_path("/p", t, p.disc))

    def test_refused(self):
        self.assertIn("titles[0].fit", errors(with_title(fit="stretch")))
        for bad in ("#12345", "#11223344", "red", "112233"):
            self.assertIn("titles[0].background_color", errors(with_title(background_color=bad)))
        data = sample_project()
        data["titles"][0] = {"id": "show", "slideshow": {"slides": [{"image": "media/a.png"}]},
                             "fit": "fill"}
        self.assertIn("a slideshow has its own fit", errors(data))


class TestBlurayQuality(unittest.TestCase):
    def test_quality(self):
        cmd = title_cmds(with_disc(bluray={"quality": 23}), WIDE, fmt="bluray")[-1]
        self.assertEqual(arg(cmd, "-crf"), "23")
        self.assertEqual(arg(cmd, "-maxrate"), "20000000")        # (the disc's cap stays)
        self.assertEqual(arg(title_cmds(sample_project(), WIDE, fmt="bluray")[-1], "-crf"), "19")
        fast = title_cmds(with_disc(bluray={"quality": 16}), WIDE, fmt="bluray", fast=True)
        self.assertEqual(arg(fast[-1], "-crf"), "24")
        # the menus keep theirs
        d = build(with_disc(bluray={"quality": 28})).disc
        self.assertEqual(arg(bluray.stream_video_args(d.fps, 1, False, (), d), "-crf"), "19")

    def test_range(self):
        for q in (1, 51):       # (x264's CRF without lossless 0: §315)
            self.assertEqual(build(with_disc(bluray={"quality": q})).disc.bluray_quality, q)
        for q in (0, 52, 19.5, "19"):
            self.assertIn("disc.bluray.quality", errors(with_disc(bluray={"quality": q})))


class TestWebSettings(unittest.TestCase):
    def test_height(self):
        def scale(data, info):
            return arg(title_cmds(data, info, fmt="web")[-1], "-filter_complex")
        self.assertIn("scale=1920:1080:", scale(with_disc(web={"height": 1080}), FULL_HD))
        # never made bigger than the source: 720 lines give 720
        self.assertIn("scale=1280:720:", scale(with_disc(web={"height": 1080}), WIDE))
        self.assertIn("scale=854:480:", scale(with_disc(web={"height": 480}), FULL_HD))
        self.assertEqual(web.frame_for(build(sample_project(aspect="4:3")).disc,
                                       height=480).width, 640)
        # a link transition too
        with Capture() as cap:
            web.encode_clip("/x/tr.mp4", FULL_HD, build(with_disc(web={"height": 1080})).disc,
                            "/w/tr.mp4", "/w")
        self.assertIn("scale=1920:1080:", arg(cap.calls[0], "-filter_complex"))

    def test_quality_and_sound(self):
        cmd = title_cmds(with_disc(web={"quality": 18, "audio_bitrate": "128k"}), WIDE,
                         fmt="web")[-1]
        self.assertEqual((arg(cmd, "-crf"), arg(cmd, "-b:a")), ("18", "128k"))
        cmd = title_cmds(sample_project(), WIDE, fmt="web")[-1]
        self.assertEqual((arg(cmd, "-crf"), arg(cmd, "-b:a")), ("21", "160k"))
        self.assertEqual(build(with_disc(web={"audio_bitrate": 192000})).disc.web_audio_bitrate,
                         192_000)

    def test_refused(self):
        for bad, where in (({"height": 600}, "disc.web.height"),
                           ({"height": "720"}, "disc.web.height"),
                           ({"quality": 52}, "disc.web.quality"),     # (1 to 51: §315)
                           ({"quality": 0}, "disc.web.quality"),
                           ({"audio_bitrate": "500k"}, "disc.web.audio_bitrate"),
                           ({"audio_bitrate": "32k"}, "disc.web.audio_bitrate"),
                           ({"size": 1}, "disc.web")):
            self.assertIn(where, errors(with_disc(web=bad)), bad)


class TestClipFades(unittest.TestCase):
    def fade(self, data, k=0, **keys):
        data["titles"][1]["clips"][k].update(transition="fade", **keys)

    def test_parsed(self):
        p, t = clip_title(lambda d: self.fade(d, transition_duration=1.2))
        self.assertEqual((t.clips[0].transition, t.clips[0].transition_duration), ("fade", 1.2))
        p, t = clip_title(self.fade)
        self.assertEqual(t.clips[0].transition_duration, 0.5)

    def test_graph(self):
        p, t = clip_title(lambda d: self.fade(d, transition_duration=1.0))
        d0 = t.clips[0].duration
        chains = encode.clip_graph(t, PROBES, p.disc, "progressive")[1].split(";")
        v0, s0, v1, s1, v2, s2 = chains[:6]
        # half out at the end of the first clip, half in at the start of the next
        self.assertIn(f"setpts=PTS-STARTPTS,fade=t=out:st={d0 - 0.5:.6f}:d=0.500000,"
                      "format=yuv420p[v0]", v0)
        self.assertIn(f"afade=t=out:st={d0 - 0.5:.6f}:d=0.500000[s0]", s0)
        self.assertIn("setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.500000,format=yuv420p[v1]", v1)
        self.assertIn("asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.500000[s1]", s1)
        self.assertNotIn("fade", v2 + s2)          # (the next join is a cut)
        # the audio-only and video-only graphs of a DVD encode carry them too
        self.assertIn("afade", encode.clip_graph(t, PROBES, p.disc, "progressive",
                                                 video=False)[1])
        self.assertIn("fade=t=in", encode.clip_graph(t, PROBES, p.disc, "progressive",
                                                     audio=False)[1])

    def test_lengths_and_chapters_unchanged(self):
        p, cut = clip_title()
        p, faded = clip_title(lambda d: (self.fade(d, 0), self.fade(d, 1, transition_duration=2)))
        self.assertEqual([c.duration for c in faded.clips], [c.duration for c in cut.clips])
        self.assertEqual(faded.chapters, cut.chapters)
        # the trims are the same: only fades are added
        g = encode.clip_graph(faded, PROBES, p.disc, "progressive")[1]
        self.assertEqual(g.count("trim=end_frame="), 3)
        self.assertEqual(g.count("concat=n=3"), 1)

    def test_last_clip_and_short_clips(self):
        p, t = clip_title(lambda d: self.fade(d, 2))
        self.assertNotIn("fade", encode.clip_graph(t, PROBES, p.disc, "progressive")[1])
        # a clip shorter than its fades gets what it has
        p, t = clip_title(lambda d: (self.fade(d, 0, transition_duration=2),
                                     self.fade(d, 1, transition_duration=2)))
        t.clips[1].duration = 1.0
        fades = encode.clip_fades(t)
        self.assertEqual(fades[1], (0.5, 0.5))
        self.assertEqual(fades[0], (0.0, 1.0))
        self.assertEqual(fades[2], (1.0, 0.0))

    def test_cache_key(self):
        p, t = clip_title()
        a = clips.preview_path("/p", t, p.disc)
        t.clips[0].transition = "fade"
        b = clips.preview_path("/p", t, p.disc)
        self.assertNotEqual(a, b)
        t.clips[0].transition_duration = 1.0
        self.assertNotEqual(b, clips.preview_path("/p", t, p.disc))

    def test_refused(self):
        # (a fade of 3 s is taken since §317: a clip too short shares what it has)
        for bad, where in (({"transition": "dissolve"}, "clips[0].transition"),
                           ({"transition_duration": 0.05}, "clips[0].transition_duration")):
            data = clip_data()
            data["titles"][1]["clips"][0].update(bad)
            self.assertIn(where, errors(data), bad)


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestClipFadeEncoded(unittest.TestCase):
    """Two synthetic clips (a bright pattern with a tone, white with a tone)
    joined through ffmpeg: through black and quiet at the join with a fade,
    straight from one to the other with a cut; the same length either way."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="oncemore-fade-")
        ff = tools.find("ffmpeg")
        for name, picture in (("a", "testsrc2=s=320x240:r=25:d=2"),
                              ("b", "color=c=white:s=320x240:r=25:d=2")):
            subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", picture, "-f", "lavfi",
                            "-i", "sine=f=440:d=2:sample_rate=48000", "-shortest",
                            "-c:v", "mpeg4", "-q:v", "3", "-c:a", "pcm_s16le",
                            os.path.join(cls.dir, f"{name}.mkv")], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, True)

    def join(self, transition):
        data = sample_project()
        data["titles"] = [{"id": "t1", "clips": [
            {"source": "a.mkv", "transition": transition, "transition_duration": 0.8},
            {"source": "b.mkv"}]}]
        data["menus"] = []
        data["disc"]["first_play"] = "title:t1"
        p = P.build_project(data, os.path.join(self.dir, "project.oncemore.json"))
        t = p.titles[0]
        clips.apply(p, t, encode.probe)
        out = os.path.join(self.dir, f"{transition}.mkv")
        clips.render_preview(t, p.disc_for(t), out, os.path.join(self.dir, f"{transition}.log"))
        return out, t.clips[0].duration, sum(c.duration for c in t.clips)

    def luma(self, path, at):
        raw = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-ss", f"{at:.3f}", "-i", path,
                              "-frames:v", "1", "-vf", "scale=16:16,format=gray", "-f", "rawvideo",
                              "-"], capture_output=True, check=True).stdout
        return sum(raw) / len(raw)

    def loudness(self, path, at, length=0.04):
        raw = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-ss", f"{at:.3f}", "-t",
                              f"{length:.3f}", "-i", path, "-vn", "-ac", "1", "-f", "s16le", "-"],
                             capture_output=True, check=True).stdout
        samples = [int.from_bytes(raw[i:i + 2], "little", signed=True)
                   for i in range(0, len(raw) - 1, 2)]
        return sum(abs(s) for s in samples) / max(1, len(samples))

    def test_fade_through_black(self):
        faded, d0, total = self.join("fade")
        cut, d0_cut, total_cut = self.join("cut")
        self.assertEqual((d0, total), (d0_cut, total_cut))
        for path in (faded, cut):
            self.assertAlmostEqual(encode.probe(path)["duration"], total, delta=0.1)
        # at the join: black with the fade, the white clip with the cut
        self.assertLess(self.luma(faded, d0 + 0.01), 30)
        self.assertGreater(self.luma(cut, d0 + 0.01), 150)
        self.assertGreater(self.luma(faded, d0 + 1.2), 150)           # (white once faded in)
        self.assertGreater(self.luma(faded, d0 - 1.0), 60)            # (the pattern before)
        # the sound dips at the join (no click), and is full away from it
        self.assertLess(self.loudness(faded, d0 - 0.02), self.loudness(cut, d0 - 0.02) / 4)
        self.assertGreater(self.loudness(faded, d0 + 1.0), self.loudness(cut, d0 + 1.0) * 0.8)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestVideoFixedApp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-fx-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def until(self, page, test, what):
        for _ in range(150):
            if test(self.project()):
                return
            page.wait_for_timeout(100)
        raise AssertionError(f"{what}: {json.dumps(self.project())[:2000]}")

    def test_fields(self):
        data = self.project()
        t = data["titles"][1]
        t["clips"] = [{"source": t.pop("source")}, {"source": "media/sample_a.mp4"}]
        t.pop("chapters", None)
        data["disc"]["format"] = "bluray"
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            # the title: fill, then fit again with bars of a colour
            page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
            page.locator("#ti-fit").wait_for()
            self.assertIn("形の違う映像", page.inner_text("#inspector"))
            page.select_option("#ti-fit", "fill")
            self.until(page, lambda d: d["titles"][0].get("fit") == "fill", "fill")
            self.assertTrue(page.is_disabled("#ti-bars"))
            page.select_option("#ti-fit", "__none__")
            self.until(page, lambda d: "fit" not in d["titles"][0], "fit again")
            page.fill("#ti-bars", "#203040")
            self.until(page, lambda d: d["titles"][0].get("background_color") == "#203040",
                       "bar colour")
            # the clips: a fade to the next clip, none for the last one
            page.click(".nav-item[data-view=title][data-id=t2]")
            page.locator("tr[data-clip='0'] [data-ctr]").wait_for(timeout=120000)
            self.assertEqual(page.locator("[data-ctr]").count(), 1)
            page.select_option("tr[data-clip='0'] [data-ctr]", "fade")
            self.until(page, lambda d: d["titles"][1]["clips"][0].get("transition") == "fade",
                       "fade")
            page.locator("tr[data-clip='0'] [data-ctd]").wait_for()
            page.fill("tr[data-clip='0'] [data-ctd]", "5")
            page.press("tr[data-clip='0'] [data-ctd]", "Enter")
            self.until(page, lambda d: d["titles"][1]["clips"][0].get("transition_duration") == 5,
                       "fade seconds kept (no 2 s ceiling since §317)")
            self.assertTrue(self.s.app.check(self.project())["valid"])
            # the disc: the Blu-ray's quality, brought into 1 to 51 (§315)
            page.click(".nav-item[data-view=disc]")
            sel = "#inspector [data-k='bluray.quality']"
            page.locator(sel).wait_for()
            page.fill(sel, "40")
            page.press(sel, "Tab")
            self.until(page, lambda d: d["disc"].get("bluray") == {"quality": 40}, "quality 40")
            page.fill(sel, "60")
            page.press(sel, "Tab")
            self.until(page, lambda d: d["disc"].get("bluray") == {"quality": 51}, "quality 51")
            page.fill(sel, "")
            page.press(sel, "Tab")
            self.until(page, lambda d: "bluray" not in d["disc"], "quality default")
            # Build, the web version: its picture, quality and sound
            page.locator("[data-lt=build]").click()
            page.select_option("#sidebar #bformat", "web")
            page.locator("#sidebar #webheight").wait_for()
            page.select_option("#sidebar #webheight", "1080")
            self.until(page, lambda d: d["disc"].get("web") == {"height": 1080}, "height")
            page.fill("#sidebar #webquality", "18")
            page.press("#sidebar #webquality", "Tab")
            self.until(page, lambda d: d["disc"].get("web", {}).get("quality") == 18, "quality")
            page.select_option("#sidebar #webaudio", "128k")
            self.until(page, lambda d: d["disc"].get("web") ==
                       {"height": 1080, "quality": 18, "audio_bitrate": "128k"}, "sound")
            self.assertTrue(self.s.app.check(self.project())["valid"])
            page.select_option("#sidebar #webheight", "720")
            page.fill("#sidebar #webquality", "")
            page.press("#sidebar #webquality", "Tab")
            page.select_option("#sidebar #webaudio", "160k")
            self.until(page, lambda d: "web" not in d["disc"], "web defaults leave no key")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
