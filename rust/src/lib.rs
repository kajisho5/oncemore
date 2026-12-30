//! oncemore's engine: what the Mac app runs since 2.0 (DECISIONS §491).
//! What 1.6 did is proved equal to the Python package by
//! tests/test_rust_parity.py; what 2.0 added is here alone.

pub mod author;
pub mod autolink;
pub mod build;
pub mod chapterfile;
pub mod codec_tables;
pub mod codecs;
pub mod encodepresets;
pub mod errors;
pub mod graph;
pub mod fontcheck;
pub mod fontfaces;
pub mod json;
pub mod labels;
pub mod layerbreak;
pub mod lpcmfix;
pub mod model;
pub mod namelist;
pub mod navigation;
pub mod navscript;
pub mod png4;
pub mod presets;
pub mod project;
pub mod psd;
pub mod pulldown;
pub mod py;
pub mod pyfmt;
pub mod pypath;
pub mod pyjson;
pub mod pyrandom;
pub mod regex;
pub mod request;
pub mod schemalite;
pub mod sha256;
pub mod simulate;
pub mod space;
pub mod splitdisc;
pub mod subtitles;
pub mod templates;
pub mod textfx;
pub mod typeset;
pub mod unicode;
pub mod uops;
pub mod zip;
pub mod work;
pub mod xml;
pub mod zlib;
pub mod avchd;
pub mod iso;
pub mod pyos;
pub mod report;
pub mod scenes;
pub mod soundlevels;
pub mod videots;
pub mod clips;
pub mod titlebuttons;
pub mod linkfx;
pub mod bdmenu;
pub mod convertmenu;
pub mod psdmenu;
pub mod sha512;
pub mod slideshow;
pub mod printables;
// step 7a (DECISIONS §413)
pub mod captions;
pub mod contract;
pub mod edl;
pub mod encode;
pub mod later;
pub mod lights;
pub mod lines;
pub mod settings;
pub mod silencechapters;
pub mod tools;
// step 7b (DECISIONS §414)
pub mod usertemplates;
pub mod userstyles;
pub mod discimage;
pub mod discread;
pub mod batch;
pub mod update;
// -- step 7d: the GUI server's frame (DECISIONS §416) --
pub mod gui;
// step 7e: the command line (DECISIONS §417)
pub mod argparse;
pub mod cli;
pub mod clirun;
pub mod textwrap;
// step 8a: the menu renderer (DECISIONS §419)
pub mod menu;
pub mod symbols;
// step 8b: bluray and burn (DECISIONS §420)
mod bdstart;
pub mod bluray;
pub mod h264disc;
pub mod burn;
// step 8c (DECISIONS §421)
pub mod buildqueue;
pub mod clipboard;
pub mod projecttemplates;
pub mod scaffold;
pub mod testdisc;
pub mod web;
// step 8d: the MCP server (DECISIONS §422)
pub mod mcp;
// step 8f: the build (DECISIONS §423)
pub mod buildflow;
pub mod prodenv;
// what 2.0 added (DECISIONS §491)
// picture
pub mod look;
pub mod titleoverlay;
// sound
pub mod soundmix;
// menus
pub mod designs;
pub mod fades;
pub mod looks;
pub mod stills;
// look
// check
pub mod tried;
// reopen
pub mod reopen;
// encode
pub mod bdfit;
pub mod children;
pub mod pipe;
// avchd
// uhd
pub mod bdkind;
pub mod uhd;
// speed
pub mod kept;
// (both engines: a project file or an output written; DECISIONS §517)
pub mod writes;
