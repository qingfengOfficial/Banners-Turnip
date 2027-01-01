#!/usr/bin/env python3
"""
A825 iQOO Z10 Turbo Pro: request an 85% KGSL GPU frequency floor for Turnip contexts.

Same KGSL mechanism as a825_kgsl_pwrmax.py (context flag
KGSL_CONTEXT_PWR_CONSTRAINT + KGSL_PROP_PWR_CONSTRAINT), but instead of
KGSL_CONSTRAINT_PWR_MAX (100%) it requests an 85% PWR_PERC constraint.
msm_kgsl.h documents KGSL_CONSTRAINT_PWR_PERC values 2..100 as a percentage
of the maximum GPU frequency, matched to the closest available lower
frequency. This is intended to avoid the fast thermal/power throttling seen
with full PWR_MAX under sustained load while still keeping the clock above
the low default governor state.

Kernel refuses the context flag -> retry without flag; kernel refuses the
property -> log and continue. Experimental; higher power draw than stock.
"""
import sys

PATH = "src/freedreno/vulkan/tu_knl_kgsl.cc"
GUARD = "/* A825 iQOO: KGSL 85% GPU clock constraint */"

with open(PATH, "r", encoding="utf-8") as f:
    s = f.read()

if GUARD in s:
    print("a825_kgsl_pwr85: already applied, skipping")
    sys.exit(0)

if "#include <string.h>" not in s:
    s = s.replace("#include <stdint.h>\n", "#include <stdint.h>\n#include <string.h>\n", 1)
if '#include "util/log.h"' not in s:
    s = s.replace('#include "util/libsync.h"\n', '#include "util/libsync.h"\n#include "util/log.h"\n', 1)

old_flags = """   struct kgsl_drawctxt_create req = {
      .flags = KGSL_CONTEXT_SAVE_GMEM |
              KGSL_CONTEXT_NO_GMEM_ALLOC |
              KGSL_CONTEXT_PREAMBLE,
   };

   int ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
   if (ret)
      return ret;

   queue->msm_queue_id = req.drawctxt_id;

   return 0;
"""
new_flags = """   struct kgsl_drawctxt_create req = {
      .flags = KGSL_CONTEXT_SAVE_GMEM |
              KGSL_CONTEXT_NO_GMEM_ALLOC |
              KGSL_CONTEXT_PREAMBLE |
              /* A825 iQOO: KGSL 85% GPU clock constraint */
              KGSL_CONTEXT_PWR_CONSTRAINT,
   };

   int ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
   if (ret && (req.flags & KGSL_CONTEXT_PWR_CONSTRAINT)) {
      /* Kernel refused the context power-constraint flag: retry without it. */
      int saved_errno = errno;
      req.flags &= ~KGSL_CONTEXT_PWR_CONSTRAINT;
      mesa_logw("a825_kgsl_pwr85: KGSL_CONTEXT_PWR_CONSTRAINT rejected: %s; retrying without flag",
                strerror(saved_errno));
      ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
   }
   if (ret)
      return ret;

   queue->msm_queue_id = req.drawctxt_id;

   /* A825 iQOO: KGSL 85% GPU clock constraint. msm_kgsl.h: PWR_PERC level
    * range 2..100 selects a percentage of maximum frequency; 85 targets
    * sustained clocks without the fast throttling seen at full PWR_MAX. */
   {
      struct kgsl_device_constraint_pwrlevel level = {
         .level = 85,
      };
      struct kgsl_device_constraint pwr = {
         .type = KGSL_CONSTRAINT_PWRLEVEL,
         .context_id = req.drawctxt_id,
         .data = &level,
         .size = sizeof(level),
      };
      struct kgsl_device_getproperty prop = {
         .type = KGSL_PROP_PWR_CONSTRAINT,
         .value = &pwr,
         .sizebytes = sizeof(pwr),
      };
      int pr = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_SETPROPERTY, &prop);
      if (pr)
         mesa_logw("a825_kgsl_pwr85: KGSL_PROP_PWR_CONSTRAINT(85%%) failed: %s", strerror(errno));
      else
         mesa_logi("a825_kgsl_pwr85: 85%% GPU clock constraint set on context %u", req.drawctxt_id);
   }

   return 0;
"""

if old_flags not in s:
    print("ERROR: kgsl_submitqueue_new drawctxt block not found (Mesa anchor changed?)", file=sys.stderr)
    sys.exit(1)

s = s.replace(old_flags, new_flags, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(s)

print("a825_kgsl_pwr85: KGSL_CONTEXT_PWR_CONSTRAINT + 85% PWR_PERC constraint injected")
