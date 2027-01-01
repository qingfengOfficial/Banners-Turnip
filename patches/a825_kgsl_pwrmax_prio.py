#!/usr/bin/env python3
"""
A825 iQOO Z10 Turbo Pro: MAX performance KGSL context - full PWR_MAX clock
constraint + high-priority (8) Turnip draw context.

Combines the r3 KGSL max-frequency constraint (KGSL_CONSTRAINT_PWR_MAX)
with the r5 KGSL_CONTEXT_PRIORITY = 8 bits (KGSL_CONTEXT_PRIORITY_MASK /
SHIFT from msm_kgsl.h). Used together with a825_perf_cb.py (concurrent
binning) and the O3 + ThinLTO + -fno-plt perf build.

Fallback ladder keeps the driver usable across kernels:
 1. create with PWR flag + priority 8;
 2. if rejected, retry without PWR flag (keep priority);
 3. if still rejected, retry with PWR flag restored but default priority;
 4. if still rejected, retry with neither PWR flag nor priority.
After creation, set KGSL_PROP_PWR_CONSTRAINT with KGSL_CONSTRAINT_PWR_MAX
and log success/failure with the a825_kgsl_pwrmax_prio prefix. Experimental:
maximum GPU clock request = highest heat/power draw.
"""
import sys

PATH = "src/freedreno/vulkan/tu_knl_kgsl.cc"
GUARD = "/* A825 iQOO: KGSL MAX + priority 8 constraint */"

with open(PATH, "r", encoding="utf-8") as f:
    s = f.read()

if GUARD in s:
    print("a825_kgsl_pwrmax_prio: already applied, skipping")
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
new_flags = """   unsigned int pwr_flag = KGSL_CONTEXT_PWR_CONSTRAINT;
   unsigned int prio_bits = 8u << KGSL_CONTEXT_PRIORITY_SHIFT;
   struct kgsl_drawctxt_create req = {
      .flags = KGSL_CONTEXT_SAVE_GMEM |
              KGSL_CONTEXT_NO_GMEM_ALLOC |
              KGSL_CONTEXT_PREAMBLE |
              /* A825 iQOO: KGSL MAX + priority 8 constraint */
              KGSL_CONTEXT_PWR_CONSTRAINT |
              prio_bits,
   };

   int ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
   if (ret && (req.flags & pwr_flag)) {
      /* Kernel refused the context power-constraint flag: retry without it. */
      int saved_errno = errno;
      req.flags &= ~pwr_flag;
      mesa_logw("a825_kgsl_pwrmax_prio: KGSL_CONTEXT_PWR_CONSTRAINT rejected: %s; retrying without PWR flag",
                strerror(saved_errno));
      ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
   }
   if (ret && (req.flags & KGSL_CONTEXT_PRIORITY_MASK)) {
      /* Priority bits rejected: drop priority but restore the PWR flag. */
      int saved_errno = errno;
      req.flags &= ~KGSL_CONTEXT_PRIORITY_MASK;
      req.flags |= pwr_flag;
      mesa_logw("a825_kgsl_pwrmax_prio: priority 8 context flags rejected: %s; retrying default priority",
                strerror(saved_errno));
      ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
      if (ret && (req.flags & pwr_flag)) {
         int saved_errno2 = errno;
         req.flags &= ~pwr_flag;
         mesa_logw("a825_kgsl_pwrmax_prio: KGSL_CONTEXT_PWR_CONSTRAINT rejected too: %s; retrying bare context",
                   strerror(saved_errno2));
         ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
      }
   }
   if (ret)
      return ret;

   queue->msm_queue_id = req.drawctxt_id;

   if (req.flags & KGSL_CONTEXT_PRIORITY_MASK) {
      mesa_logi("a825_kgsl_pwrmax_prio: KGSL context %u created with priority %u",
                req.drawctxt_id,
                (req.flags & KGSL_CONTEXT_PRIORITY_MASK) >> KGSL_CONTEXT_PRIORITY_SHIFT);
   }

   /* A825 iQOO: KGSL max GPU clock constraint. msm_kgsl.h:
    * KGSL_CONSTRAINT_PWR_MAX requests the maximum GPU frequency. */
   {
      struct kgsl_device_constraint_pwrlevel level = {
         .level = KGSL_CONSTRAINT_PWR_MAX,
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
         mesa_logw("a825_kgsl_pwrmax_prio: KGSL_PROP_PWR_CONSTRAINT(MAX) failed: %s", strerror(errno));
      else
         mesa_logi("a825_kgsl_pwrmax_prio: GPU max clock constraint set on context %u", req.drawctxt_id);
   }

   return 0;
"""

if old_flags not in s:
    print("ERROR: kgsl_submitqueue_new drawctxt block not found (Mesa anchor changed?)", file=sys.stderr)
    sys.exit(1)

s = s.replace(old_flags, new_flags, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(s)

print("a825_kgsl_pwrmax_prio: KGSL_CONTEXT_PWR_CONSTRAINT + priority 8 + PWR_MAX constraint injected")
