#!/usr/bin/env python3
"""A825 sysmem fallback variant: force TU_DEBUG=sysmem for Adreno 825 only.

PocketNT release builds do not expose a TU_DEBUG env setting (Kernel.java reads
files/environment only in debuggable builds), so this variant bakes the
upstream-recommended A8xx compatibility switch into the driver for A825.
Rendering goes through system memory instead of GMEM tiling: slower, but a
useful fallback when a game glitches on the default tiled path.

Runs after a825_iqoo_z10turbopro.py (needs the gen8 patch line it anchors on).
Idempotent.
"""
import sys

PATH = "src/freedreno/vulkan/tu_device.cc"
GUARD = "/* A825 iQOO Z10 Turbo Pro: default to sysmem */"
ANCHOR = "   tu_env.debug |= TU_DEBUG_NO_CONCURRENT_BINNING;"
BLOCK = """
   /* A825 iQOO Z10 Turbo Pro: default to sysmem */
   if (physical_device->dev_id.chip_id == 0x44030000ull ||
       physical_device->dev_id.chip_id == 0xffff44030000ull)
      tu_env.debug |= TU_DEBUG_SYSMEM;
"""

content = open(PATH).read()
if GUARD in content:
    print("a825_sysmem_default: already applied - nothing to do")
    sys.exit(0)
if content.count(ANCHOR) != 1:
    sys.exit(f"a825_sysmem_default: anchor not found once in {PATH}")
content = content.replace(ANCHOR, ANCHOR + BLOCK, 1)
open(PATH, "w").write(content)
print("a825_sysmem_default: A825 now defaults to TU_DEBUG=sysmem")
