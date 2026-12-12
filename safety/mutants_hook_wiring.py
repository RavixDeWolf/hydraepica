MUTANTS = [
 ("judge never started", 'if turn_judge.enabled(D) and turn_judge.spool_turn(D, d, spawn=SPAWN):', 'if False:'),
 ("judge failure hidden", 'append({"event": "judge_error", "error": str(e)[:200]})', 'pass'),
 ("recheck switch ignored", '            if recheck.enabled(D):', '            if True:'),
 ("a hold is not sent", '                    append({"event": "StopHeld", "reason": why[:120]})\n                    out.write(', '                    append({"event": "StopHeld", "reason": why[:120]})\n                    str('),
]
