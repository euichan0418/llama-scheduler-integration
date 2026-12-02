#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Separate CHN entrypoints; same production one-terminal engine and safety gates."""
import sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import runtime
from intel_experiment import require
from chn.experiment import bindings
from cdh.cli import main as common_main

def main(argv=None):
    args=list(sys.argv[1:]if argv is None else argv)
    require(args and args[0].startswith(('chn-','cdh-')),'Use chn-* study entrypoint')
    if '--source-checkout'in args:
        i=args.index('--source-checkout');require(i+1<len(args),'Missing source checkout');runtime.SOURCE=Path(args[i+1]).resolve(strict=True);del args[i:i+2]
    if args[0]=='chn-plan-run':
        from chn.launch import main as operator_main
        return operator_main(args[1:])
    if args[0]=='chn-audit':
        from chn.audit import main as audit_main
        return audit_main(args[1:])
    if args[0]=='chn-test':
        from chn.tests import main as test_main
        return test_main(args[1:])
    # The internal fixed install/auth-check argv uses the same shared action names.
    args[0]='cdh-'+args[0][4:]
    with bindings():return common_main(args)
if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as e:print('CHN_FAILED_NO_AUTOMATIC_RETRY: '+type(e).__name__+': '+str(e),file=sys.stderr);traceback.print_exc();raise SystemExit(1)
