# Rebuilding the Mac app's engine

From 2.0 the Mac app runs one Rust program, `oncemore-core`, inside
`Oncemore.app/Contents/MacOS/`. oncemore's own code (GPL-3.0-or-later) and
four libraries are linked into it: vtskit and bdmvkit (LGPL-3.0-or-later),
udfkit and dvdcc (Apache-2.0). Each release carries
`oncemore-<version>-source.tar.gz`: the source all of it was built from. You
may change any part, a library included, and run the app with your build.

You need the [Rust toolchain](https://rustup.rs/) and Xcode's command line
tools. Nothing is downloaded by the build: the libraries are in the archive
and there are no other dependencies.

1. Unpack the archive and change what you want. The libraries are in
   `rust/vendor/<library>/rust`; to use another version of one, replace that
   folder.
2. Build it on the Mac that will run it:

   ```
   cargo build --release --locked --manifest-path rust/Cargo.toml --bin oncemore-core
   ```

   Leave out `--locked` if you changed a library's version.
3. Quit oncemore, then put the program into the app and sign the app again
   for your own Mac (macOS does not start an app whose signature no longer
   matches):

   ```
   cp rust/target/release/oncemore-core /Applications/Oncemore.app/Contents/MacOS/
   codesign --force --sign - /Applications/Oncemore.app/Contents/MacOS/oncemore-core
   codesign --force --sign - /Applications/Oncemore.app
   ```

`macos/build_app.sh` with `ONCEMORE_ENGINE=rust` builds the whole app
instead, ffmpeg included (that part does download ffmpeg's source, which each
release also carries).
