# Candidate rules

Rule ideas found by the codebase audit. Ideas only, no private code. Filled in by Phase 3.

## Parked
- **Background job launches (`nohup`, `&`, detached `Popen`)**: duplicate jobs have happened when two
  backgrounding layers stack. Not enforced: a rule here must not restrict legitimate background work. Needs
  research into a launcher pattern (PID file + log path) before any check exists.
