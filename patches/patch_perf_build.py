#!/usr/bin/env python3
"""Prepare Banners-Turnip's build_turnip.sh for an O3 + ThinLTO perf build.

Usage: patch_perf_build.py path/to/build_turnip.sh

- Adds -O3 -fno-plt -flto=thin to CFLAGS/CXXFLAGS and -flto=thin to LDFLAGS.
- Makes the shader_id.py step non-fatal: ThinLTO object files may be LLVM
  bitcode rather than ELF, in which case shader_id.py exits non-zero. Falls
  back to a deterministic 40-hex build id from GITHUB_SHA and a perf tag.
Idempotent.
"""
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "build_turnip.sh"
s = open(path, "r", encoding="utf-8").read()

if "A825_PERF_PATCHED" not in s:
    old_ld = 'export LDFLAGS="-fuse-ld=lld"'
    new_ld = 'export LDFLAGS="-fuse-ld=lld -flto=thin"  # A825_PERF_PATCHED'
    if old_ld in s:
        s = s.replace(old_ld, new_ld, 1)

    for var in ("CFLAGS", "CXXFLAGS"):
        old = f'export {var}="-D__ANDROID__ '
        new = f'export {var}="-D__ANDROID__ -O3 -fno-plt -flto=thin '
        if old in s:
            s = s.replace(old, new, 1)

old_sid = '\t_shader_id=$(python3 ../../.github/scripts/shader_id.py build-android-aarch64 . "$ndk/llvm-objcopy" "$workdir/shader-id.txt")\n'
new_sid = (
    '\t_shader_id=$(python3 ../../.github/scripts/shader_id.py build-android-aarch64 . "$ndk/llvm-objcopy" "$workdir/shader-id.txt" || true)\n'
    '\tif ! [[ "$_shader_id" =~ ^[0-9a-f]{40}$ ]]; then\n'
    '\t\techo "shader_id.py produced no id (ThinLTO object format); using build hash fallback"\n'
    '\t\t_shader_id=$(printf \'%s\' "${GITHUB_SHA:-local}-a825-perf-thinlto" | sha1sum | cut -d" " -f1)\n'
    '\tfi\n'
)
if old_sid in s:
    s = s.replace(old_sid, new_sid, 1)

if "A825_PERF_PATCHED" not in s or "a825-perf-thinlto" not in s:
    print("ERROR: build_turnip.sh did not match expected perf patch anchors", file=sys.stderr)
    sys.exit(1)

open(path, "w", encoding="utf-8").write(s)
print("patch_perf_build: build_turnip.sh prepared for O3 + ThinLTO + -fno-plt")
