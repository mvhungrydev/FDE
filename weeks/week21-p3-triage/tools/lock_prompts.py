"""After bumping a prompt's version: record its hash, then re-run the evals."""

from triage.prompts import write_lock

write_lock()
print("LOCK.json updated. Now run the evals and record the scores against the new ids.")
