#!/usr/bin/env python3
"""A825 diagnostic log mirror (r7, additive on top of r6 MAXALL):
make Mesa's Android logger append every log line (including the a825_kgsl_* KGSL
constraint lines) to /data/user/0/com.pocketnt.app/files/a825_driver.log and
stderr, so the Win32 A825GpuSelfTest can read it through PocketNT's Z:\\ volume.
No change to GPU behaviour, clock constraints or context creation.
"""
from pathlib import Path

GUARD = "a825_diag_mesa_log_v1"
src = Path("src/util/log.c").read_text(encoding="utf-8")

if GUARD in src:
    print("a825_diag_mesa_log: already applied")
    raise SystemExit(0)

if "HAVE_ANDROID_PLATFORM" not in src or "__android_log_write(level_to_android(level), tag, msg);" not in src:
    raise SystemExit("a825_diag_mesa_log: expected Android logger anchor not found in src/util/log.c")

helper_anchor = "static void\nlogger_android(enum mesa_log_level level,\n"
helper = '''/* A825 iQOO diagnostic log (''' + GUARD + '''): mirror Mesa messages to a file
 * that the PocketNT Win32 guest can read through Z:\\ (app private files dir),
 * and to stderr so they also land in PocketNT's pocketnt.log. */
static void
a825_diag_emit(const char *tag, const char *msg)
{
   static int started = 0;
   const char *paths[] = {
      "/data/user/0/com.pocketnt.app/files/a825_driver.log",
      "/data/data/com.pocketnt.app/files/a825_driver.log",
      "a825_driver.log",
   };
   for (unsigned i = 0; i < sizeof(paths) / sizeof(paths[0]); i++) {
      FILE *f = fopen(paths[i], started ? "a" : "w");
      if (!f)
         continue;
      fprintf(f, "[Mesa/%s] %s\\n", tag ? tag : "?", msg ? msg : "");
      fclose(f);
      started = 1;
      break;
   }
   fprintf(stderr, "[Mesa/%s] %s\\n", tag ? tag : "?", msg ? msg : "");
   fflush(stderr);
}

'''
if helper_anchor not in src:
    raise SystemExit("a825_diag_mesa_log: logger_android helper anchor not found")
src = src.replace(helper_anchor, helper + helper_anchor, 1)

call_anchor = "   __android_log_write(level_to_android(level), tag, msg);\n"
call = call_anchor + "   a825_diag_emit(tag, msg); /* " + GUARD + " */\n"
src = src.replace(call_anchor, call, 1)

Path("src/util/log.c").write_text(src, encoding="utf-8")
print("a825_diag_mesa_log: injected file+stderr mirror into src/util/log.c")
