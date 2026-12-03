"""Official CPS controller adapter: preserve requests; route owned C STOP correctly."""
import argparse
import contextlib
from pathlib import Path
import runtime
from intel_experiment import read,save,sha,require
from caller_state import product,cli
from . import admin,prepare


class Session(product.DiagnosticSession):
    continuation_root=None
    def cleanup(self):
        # Only ComparisonSession.cleanup uses extension to locate the C Guard
        # stop broker. The sealed on-disk extension still identifies original
        # policy assets; requests, inventory and measurement code are unchanged.
        original=self.comparison
        if self.policy=='C':
            require(self.continuation_root is not None,'Missing owned continuation broker')
            self.comparison=dict(original,extension=str(self.continuation_root))
        try:return super().cleanup()
        finally:self.comparison=original


@contextlib.contextmanager
def bindings(root):
    previous=product.DiagnosticSession
    class BoundSession(Session):continuation_root=root
    product.DiagnosticSession=BoundSession
    try:yield
    finally:product.DiagnosticSession=previous


def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--checkpoint',type=Path,required=True);a=p.parse_args(argv)
    b=read(a.checkpoint/'comparison.json');config=Path(b['caller_configuration'])
    require(sha(config)==b['caller_configuration_sha256'],'Prepared caller configuration changed')
    c=read(config);g=c['continuation'];m,_=prepare.verify(Path(g['stage']));root=Path(g['root'])
    require(m['install_root']==str(root) and sha(Path(g['stage'])/'manifest.json')==g['stage_sha256'],'Controller grant binding changed')
    admin.receipt(root,'manifest.json',g['stage_sha256'])
    save(a.checkpoint/'continuation-controller.json',dict(policy=c['comparison_policy'],stop_broker=str(root/'broker'),measurement_code='UNCHANGED_CALLER_STATE_DIAGNOSTIC_SESSION',grant_sha256=g['stage_sha256']))
    with bindings(root):return cli.main(['cps-session-run','--checkpoint',str(a.checkpoint)])


if __name__=='__main__':raise SystemExit(main())
