#!/usr/bin/env python3
"""Disable Today View is wired into every DarkSword tweak list, hides the left widgets page, and supports undo."""
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
CY = ROOT / "Cyanide"
S = (CY / "SettingsViewController.m").read_text()
M = (CY / "tweaks/darksword_tweaks.m").read_text()
H = (CY / "tweaks/darksword_tweaks.h").read_text()
P = (CY / "installer/PackageCatalog.m").read_text()

assert S.count("kSettingsDSDisableTodayView") == S.count("kSettingsDSHidePageDots")
assert len(re.findall(r"\bdisableTodayView\b", S)) == len(re.findall(r"\bhidePageDots\b", S))
assert P.count("enabledKey:kSettingsDSDisableTodayView") == 1

ids = [x.strip() for x in re.search(r"typedef enum \{([^}]*)DSTweakCount", H).group(1).split(",")]
names = re.findall(r'@"(\w+)"', re.search(r"kDSTweakNames\[DSTweakCount\] = \{(.*?)\};", M, re.S).group(1))
assert ids.index("DSTweakTodayView") == names.index("todayview")

line = re.search(r'printf\("(\[DST\] apply [^"]*)",(.*?)\);', S, re.S)
assert line and line[1].count("%d") == line[2].count(",") + 1


def fn(sig):
    i = M.index("\n" + sig)
    return M[i:M.index("\n}\n", i) + 3]


undo = fn("bool darksword_tweak_undo_in_session(DSTweak tweak)")
assert "tweak == DSTweakTodayView && entries.count" in undo
assert "if (!ds_set_today_view_hidden(false)) return false;" in undo

if sys.platform != "darwin":
    print("today view wiring ok (native clang step skipped on non-macOS)")
    sys.exit(0)

STUB = r"""
#import <Foundation/Foundation.h>
#include <stdbool.h>
enum { DSTweakTodayView };
static int pageHidden, todayHidden, autoscroll = 1, relayouts, refreshes, hooks, marks;
static bool hasSetter = true, hookFail = false;
void darksword_journal_begin(int t) { assert(t == DSTweakTodayView); }
void ds_journal_record(NSString *t, uint64_t a, uint64_t b, uint64_t c, int d, uint64_t e, uint64_t f) { marks++; }
uint64_t r_class(const char *n) { return 1; }
bool r_is_objc_ptr(uint64_t p) { return p != 0; }
bool r_last_main_ok(void) { return true; }
bool r_responds_main(uint64_t o, const char *s) {
    if (!strcmp(s, "setLeadingCustomViewPageHidden:")) return hasSetter;
    return true;
}
uint64_t ds_try_msg0(uint64_t o, const char *s) { return o ? o + 1 : 0; }
bool ds_force_method_zero(const char *c, const char *s) {
    if (hookFail) return false;
    hooks++;
    return true;
}
void ds_refresh_root_folder_after_app_library_change(uint64_t r, uint64_t v) { refreshes++; }
uint64_t r_msg2_main(uint64_t o, const char *s, uint64_t a, uint64_t b, uint64_t c, uint64_t d) {
    if (!strcmp(s, "sharedInstance")) return 10;
    if (!strcmp(s, "iconManager")) return 11;
    if (!strcmp(s, "rootFolderController")) return 12;
    if (!strcmp(s, "rootFolderView")) return 13;
    if (!strcmp(s, "setLeadingCustomViewPageHidden:")) { pageHidden = (int)a; return 0; }
    if (!strcmp(s, "isLeadingCustomViewPageHidden")) return (uint64_t)pageHidden;
    if (!strcmp(s, "setTodayViewPageHidden:")) { todayHidden = (int)a; return 0; }
    if (!strcmp(s, "setAllowsAutoscrollToLeadingCustomView:")) { autoscroll = (int)a; return 0; }
    if (!strcmp(s, "layoutIconListsWithAnimationType:forceRelayout:")) { relayouts++; return 0; }
    return 0;
}
"""
MAIN = r"""
int main(void) {
    assert(darksword_tweak_disable_today_view_in_session());
    assert(pageHidden == 1 && todayHidden == 1 && autoscroll == 0 && hooks == 5 && marks == 1 && refreshes == 1 && relayouts == 1);
    assert(ds_set_today_view_hidden(false));
    assert(pageHidden == 0 && todayHidden == 0 && autoscroll == 1 && refreshes == 2 && relayouts == 2);
    hasSetter = false; hookFail = false; hooks = 0;
    assert(darksword_tweak_disable_today_view_in_session() && hooks == 5);
    hookFail = true;
    assert(!darksword_tweak_disable_today_view_in_session());
    puts("today view ok");
    return 0;
}
"""
code = fn("static bool ds_set_today_view_hidden(bool hidden)") + fn("bool darksword_tweak_disable_today_view_in_session(void)")
with tempfile.TemporaryDirectory() as tmp:
    pathlib.Path(tmp, "t.m").write_text("#include <assert.h>\n" + STUB + code + MAIN)
    subprocess.run(["clang", "-w", "-fobjc-arc", "-framework", "Foundation", f"{tmp}/t.m", "-o", f"{tmp}/t"], check=True)
    raise SystemExit(subprocess.run([f"{tmp}/t"]).returncode)
