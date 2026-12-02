set dotenv-load

export VERSION := "1.0.1"

qt6_image := "ghcr.io/nicoverbruggen/kobuild:qt6-v0.5.3@sha256:b939301323e1bed0bf6b0bee43b8791db2efdf01231d4245c1f972d57433644a"

[group('helpers')]
default:
  @{{ just_executable() }} --list --justfile {{ justfile() }}

# Prepare the toolchain docker image
[group('build')]
build-tc:
  docker build .forgejo/nickeltc --build-arg UID=$(id --user) --build-arg GID=$(id --group) --tag strayrose/nickeltc

# Render modified svgs to png
[group('build')]
[working-directory('hook/res')]
build-res:
  #!/usr/bin/env sh
  for svg in *.svg; do
    png="${svg%.svg}.png"
    if [ ! -e "$png" -o "$svg" -nt "$png" ]; then
      echo "$png"
      resvg "$svg" "$png"
    fi
  done

# Build the nickel Qt 6 plugin inside the kobuild container
[group('build')]
build-hook:
  docker run --rm --network none --volume="$PWD:/src" --workdir=/src/hook --entrypoint sh {{ qt6_image }} -ec 'make -j2 all && make strip'

# Build the rust CLI
[group('build')]
[working-directory('cli')]
build-cli:
  cargo build --release --target=arm-unknown-linux-gnueabihf

nickeltc := "docker run --rm --volume=\"$PWD:$PWD\" --workdir=\"$PWD\" --volume=nickeltc-cargo-cache:/cargo/registry strayrose/nickeltc"

# Build resources and CLI in the NickelTC container, then the plugin in the kobuild container
[group('build')]
build:
  {{ nickeltc }} just build-res build-cli
  just build-hook

# Package files into installable KoboRoot.tgz
[group('package')]
package:
  #!/usr/bin/env sh
  mkdir KoboRoot
  cd KoboRoot
  mkdir -p usr/local/Kobo/imageformats/ mnt/onboard/.adds/NickelStorygraph
  cp ../hook/libstorygraph.so                                                usr/local/Kobo/imageformats/
  cp ../cli/target/arm-unknown-linux-gnueabihf/release/nickel-storygraph-cli mnt/onboard/.adds/NickelStorygraph/cli
  cp ../hook/res/config_example.ini                                          mnt/onboard/.adds/NickelStorygraph
  tar -vczf ../KoboRoot.tgz . | grep '[^/]$'
  cd ..
  rm -r KoboRoot

# Build everything and package it
[group('package')]
build-package: build
  {{ nickeltc }} just package

# Copy KoboRoot.tgz onto kobo device
[group('package')]
copy-package: build-package
  cp KoboRoot.tgz /media/$(whoami)/KOBOeReader/.kobo/
  sudo eject /media/$(whoami)/KOBOeReader/

# Format all source files
[group('helpers')]
format:
  cd cli && cargo fmt
  clang-format -i hook/src/**/*.cc hook/src/*.cc
  clang-format -i hook/src/**/*.h hook/src/*.h

[group('helpers')]
clean:
  cd hook && make clean
  cd cli && cargo clean
  rm -fv KoboRoot.tgz
  for f in hook/res/*.png; do git ls-files --error-unmatch $f > /dev/null 2>&1 || rm -v $f; done

# Run `logread` over ssh
[group('helpers')]
logs:
  #!/usr/bin/env expect
  spawn ssh $::env(KOBO_SERVER)
  expect "password: "
  send "$::env(KOBO_PASSWORD)\r"
  expect -ex {[root@kobo ~]#}
  send "logread -f\r"
  interact

# Check hook symbols against libnickel of a firmware image
[group('helpers')]
symcheck url="https://ereaderfiles.kobo.com/firmwares/kobo12/Oct2026/qt6-update-6.0.279225.zip" sha256="48b777179a79f68a5d1216e2a8ae20936f1bfacb6c5595351c9a6104b058f2ac" output="docs/2026-12-02-libnickel-6.0.279225-symbols.md" note="":
  docker build --quiet --tag nickelstorygraph/symcheck tools/symcheck
  docker run --rm --volume="$PWD:/src" --workdir=/src nickelstorygraph/symcheck python -m pytest -q -p no:cacheprovider tools/symcheck
  docker run --rm --volume="$PWD:/src" --workdir=/src nickelstorygraph/symcheck python tools/symcheck/symcheck.py "{{ url }}" "{{ sha256 }}" --output "{{ output }}" --note "{{ note }}"
