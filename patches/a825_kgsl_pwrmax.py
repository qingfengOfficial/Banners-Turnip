#!/usr/bin/env python3
"""
A825 iQOO Z10 Turbo Pro: request KGSL max GPU frequency for Turnip contexts.

Mesa main's Turnip creates KGSL draw contexts without
KGSL_CONTEXT_PWR_CONSTRAINT and never sets KGSL_PROP_PWR_CONSTRAINT.
On modern host-DCVS Adreno kernels the GPU governor then keeps Turnip at
its minimum clock for compositor/window workloads (PocketNT Edge window
dragging / list scrolling lag). Qualcomm's own driver sets the context
flag and the PWRLEVEL/MAX constraint on its context.

This patch:
 1. Adds KGSL_CONTEXT_PWR_CONSTRAINT (0x800) to kgsl_drawctxt_create.flags,
    retrying without it if the kernel rejects the flag.
 2. Calls IOCTL_KGSL_SETPROPERTY with KGSL_PROP_PWR_CONSTRAINT and
    struct kgsl_device_constraint -> kgsl_device_constraint_pwrlevel
    .level = KGSL_CONSTRAINT_PWR_MAX on the created context, logging
    failure and continuing if the kernel refuses.

Compile-time default (no environment needed). Idempotent. Experimental;
locks the GPU high while the Turnip context has work (more heat/power).
"""
import sys

PATH = "src/freedreno/vulkan/tu_knl_kgsl.cc"
GUARD = "/* A825 iQOO: KGSL max GPU clock constraint */"

with open(PATH, "r", encoding="utf-8") as f:
    s = f.read()

if GUARD in s:
    print("a825_kgsl_pwrmax: already applied, skipping")
    sys.exit(0)

# Includes needed for strerror/mesa_logi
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
              /* A825 iQOO: KGSL max GPU clock constraint */
              KGSL_CONTEXT_PWR_CONSTRAINT,
   };

   int ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
   if (ret && (req.flags & KGSL_CONTEXT_PWR_CONSTRAINT)) {
      /* Kernel refused the context power-constraint flag: retry without it. */
      req.flags &= ~KGSL_CONTEXT_PWR_CONSTRAINT;
      ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
   }
   if (ret)
      return ret;

   queue->msm_queue_id = req.drawctxt_id;

   /* A825 iQOO: KGSL max GPU clock constraint: lock max frequency while this
    * Turnip context has work (host-DCVS kernels need the context flag above). */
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
         mesa_logw("a825_kgsl_pwrmax: KGSL_PROP_PWR_CONSTRAINT failed: %s", strerror(errno));
      else
         mesa_logi("a825_kgsl_pwrmax: GPU max clock constraint set on context %u", req.drawctxt_id);
   }

   return 0;
"""

if old_flags not in s:
    print("ERROR: kgsl_submitqueue_new drawctxt block not found (Mesa anchor changed?)", file=sys.stderr)
    sys.exit(1)

s = s.replace(old_flags, new_flags, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(s)

print("a825_kgsl_pwrmax: KGSL_CONTEXT_PWR_CONSTRAINT + PWR_MAX constraint injected")
