#!/usr/bin/env python3
"""A825 (SM8735 / Adreno 825, iQOO Z10 Turbo Pro) device-specific adaptation.

Runs LAST in EXTRA_SCRIPT (after a825_entry.py / a8xx_shared_mem.py / gen8 patch).

1. Device table: add the exact KGSL chip id (0x44030000) next to Mesa's
   0xffff44030000 entry, so A825 is matched exactly on KGSL without relying on
   the fuse-id wildcard. Both ids stay in the same entry.
2. Compute shared memory: keep A825 at 32 KiB instead of the blanket A8xx
   64 KiB bump from a8xx_shared_mem.py. Mesa MR 46716 (Adreno 825 entry)
   recorded 32 KiB reported compute shared memory from the blob on SM8735;
   the 64 KiB bump is known to fail conformance tests above 32 KiB on A830
   (Banners-Turnip release notes) and A825 has less headroom, so the blob
   value is the safe limit for this device.
3. tu_pipeline.cc: the gen8 patch checks only the raw KGSL id 0x44030000 for
   the A825 MSAA/FDM tuning. Accept the device-table id 0xffff44030000 too so
   the tuning cannot silently drop out if Mesa changes which id is carried.

Idempotent: safe to run twice.
"""
import re
import sys

DEVICES = "src/freedreno/common/freedreno_devices.py"
PIPELINE = "src/freedreno/vulkan/tu_pipeline.cc"
A825_LINE = 'GPUId(chip_id=0xffff44030000, name="Adreno (TM) 825")'


def patch_devices():
    text = open(DEVICES).read()
    if A825_LINE not in text:
        sys.exit(f"a825_iqoo: A825 device entry anchor not found in {DEVICES}")

    idx = text.find(A825_LINE)
    start = text.rfind("add_gpus([", 0, idx)
    end = text.find("\nadd_gpus([", idx)
    if start < 0 or end < 0:
        sys.exit("a825_iqoo: could not delimit the A825 add_gpus() block")
    block = text[start:end]
    changes = []

    # 1) exact KGSL id alias inside the same add_gpus block
    if not re.search(r"chip_id=0x44030000\b", block):
        line_start = block.find(A825_LINE)
        line_end = block.find("\n", line_start)
        assert line_end > 0
        alias = '\n        GPUId(chip_id=0x44030000, name="Adreno (TM) 825"), # KGSL'
        block = block[:line_end] + alias + block[line_end:]
        changes.append("added exact KGSL chip_id 0x44030000 for A825")

    # 2) A825 compute shared memory back to the blob-reported 32 KiB
    if "cs_shared_mem_size = 64 * 1024" in block:
        block = block.replace("cs_shared_mem_size = 64 * 1024",
                              "cs_shared_mem_size = 32 * 1024")
        changes.append("A825 cs_shared_mem_size 64 -> 32 KiB (MR 46716 blob value)")
    elif "cs_shared_mem_size = 32 * 1024" not in block:
        sys.exit("a825_iqoo: A825 block has no cs_shared_mem_size = 32/64 * 1024 line")
    if block.count("cs_shared_mem_size = 32 * 1024") != 1:
        sys.exit("a825_iqoo: expected exactly one 32 KiB cs_shared_mem_size in A825 block")

    new_text = text[:start] + block + text[end:]
    try:
        compile(new_text, DEVICES, "exec")
    except SyntaxError as e:
        sys.exit(f"a825_iqoo: freedreno_devices.py would not compile: {e}")
    open(DEVICES, "w").write(new_text)
    return changes


def patch_pipeline():
    text = open(PIPELINE).read()
    old = "const bool is_a825 = chip_id == 0x44030000ull;"
    new = ("const bool is_a825 = chip_id == 0x44030000ull ||\n"
           "                        chip_id == 0xffff44030000ull; /* A825: KGSL raw id + device-table id */")
    if new in text:
        return []
    if text.count(old) != 1:
        sys.exit(f"a825_iqoo: expected one A825 chip-id check in {PIPELINE}, found {text.count(old)}")
    open(PIPELINE, "w").write(text.replace(old, new, 1))
    return ["tu_pipeline.cc: A825 tuning gate accepts 0x44030000 and 0xffff44030000"]


def main():
    changes = patch_devices() + patch_pipeline()
    if changes:
        for c in changes:
            print("a825_iqoo:", c)
    else:
        print("a825_iqoo: already applied - nothing to do")


main()
