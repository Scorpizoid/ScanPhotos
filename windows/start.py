# SPDX-License-Identifier: GPL-3.0-or-later
"""Entry point of the Windows .exe (scan-photos.spec): starts photoscan.

A windowed .exe can't print, and an error it doesn't catch opens a dialog
that waits for a click: on a build machine that waits forever. So with
--selftest SCAN OUTDIR (build.bat's test) every error goes to
OUTDIR\\selftest.txt instead, and a test still running after 10 minutes
writes where it is stuck to OUTDIR\\selftest-trace.txt and quits.
"""
import os
import sys


def selftest_guarded(outdir):
    import faulthandler
    import traceback
    os.makedirs(outdir, exist_ok=True)
    trace = open(os.path.join(outdir, 'selftest-trace.txt'), 'w', encoding='utf-8')
    sys.stdout = sys.stderr = trace              # in a windowed .exe both are None
    faulthandler.enable(trace)
    faulthandler.dump_traceback_later(600, exit=True, file=trace)
    try:
        import photoscan
        code = photoscan.main()
    except BaseException:                        # noqa: BLE001
        traceback.print_exc()
        with open(os.path.join(outdir, 'selftest.txt'), 'a', encoding='utf-8') as f:
            f.write('FAILED to start:\n%s\nNOT OK\n' % traceback.format_exc())
        code = 1
    trace.flush()
    os._exit(code or 0)


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == '--selftest':
        selftest_guarded(sys.argv[3])
    import photoscan
    sys.exit(photoscan.main())


main()
