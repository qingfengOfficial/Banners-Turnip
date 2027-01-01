#!/usr/bin/env python3
"""
A825 iQOO Z10 Turbo Pro performance option: allow concurrent binning.

Mesa's Turnip DRI option tu_allow_concurrent_binning defaults to false
("the CB is disabled by default because it regresses performance on
desktop games"). For browser/compositor-style desktop workloads on the
A825 (many small full-window redraws), let the hardware overlap the
binning pass with rendering by forcing instance->drirc.perf
.allow_concurrent_binning = true just after Turnip's own TU_DEBUG
overrides in tu_init_dri_options().

Idempotent. Applied only to the custom A825 iQOO build; not upstream.
"""
import re
import sys

PATH = "src/freedreno/vulkan/tu_device.cc"
GUARD = "/* A825 iQOO perf: concurrent binning */"

with open(PATH, "r", encoding="utf-8") as f:
    content = f.read()

if GUARD in content:
    print("a825_perf_cb: already applied, skipping")
    sys.exit(0)

pattern = re.compile(
    r"(?P<indent>[ \t]*)if \(TU_DEBUG\(FORCE_CONCURRENT_BINNING\)\)\n"
    r"[ \t]*instance->drirc\.perf\.allow_concurrent_binning = true;\n"
)
m = pattern.search(content)
if not m:
    print("ERROR: tu_init_dri_options FORCE_CONCURRENT_BINNING block not found", file=sys.stderr)
    sys.exit(1)

indent = m.group("indent")
injection = (
    f"{indent}{GUARD}\n"
    f"{indent}instance->drirc.perf.allow_concurrent_binning = true;\n"
)
content = content[: m.end()] + injection + content[m.end() :]

with open(PATH, "w", encoding="utf-8") as f:
    f.write(content)

print("a825_perf_cb: allow_concurrent_binning = true (A825 perf)")
