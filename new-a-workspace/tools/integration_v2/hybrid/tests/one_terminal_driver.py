import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import sys
from one_terminal_support import supervise
result=supervise(sys.argv[1],sys.argv[2])
raise SystemExit(0 if result['status'] in ['H_ONE_TERMINAL_FUNCTIONAL_PASS','ONE_TERMINAL_PREPARATION_PASS_NO_LOAD'] else 1)
