# ADR 0232: Shared direct synthetic smoke process launcher

## Context

SEC06 (#232) owns thirteen Medium CodeQL findings in test smoke entry
points. They use a command interpreter to launch an existing Python
workspace guard and permit an environment-selected Chrome executable.
These are test-only synthetic processes, but the process launch should
not interpret path strings as shell commands.

## Decision

Consolidate the affected entry points into a shared test-only
direct-argv launcher. Use canonical local workspace Python, known
fixture names, uniquely scoped local outputs, the existing offline
guard, fixed installed Chrome, loopback targets and explicit
`shell: false` on both children. Reject unsupported executable
configuration rather than choosing a shell or unknown binary.
Retain existing smoke assertions and add portable planning regression
tests to required CI.

## Consequences

Local browser smoke remains Windows-oriented with the previous staged
workspace and standard Chrome requirements; arbitrary Chrome executable
overrides no longer select code. Actual Windows browser fixtures and
portable unit tests verify the candidate without model loading or
private inputs. No app/model behavior is changed. This is a process
launch boundary, not a complete OS sandbox; fresh CodeQL finding
state is required before claiming remediation.
