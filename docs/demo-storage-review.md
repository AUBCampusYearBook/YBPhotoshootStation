# Demo restart and photo storage review

Version 0.9.1, reviewed on 29 November 2026.

## Confirmed problems

- The sample-photo demo had no direct exit; returning required finding an event
  folder manually. The separate camera demo disabled its exit while connected.
- Camera demo persisted itself as the startup workspace. The older demo, camera
  test event, and camera demo also updated workspace preferences inconsistently.
- Switching folders checked camera/busy state but allowed an active manual
  student. It opened the next window and changed the startup preference before
  Close asked about the unfinished student; cancelling could leave two windows.
- The photo destination was buried in Manage. A tester could inspect their real
  event while their camera was saving correctly in the separate demo event.

## Changes

All public demo entry points now open one camera demo with five sample students.
Leave demo finishes the test student's transfer queue, disconnects, and returns
to the event. A transfer failure cancels the exit rather than switching silently.
Opening the app uses the real event preference; legacy saved demo preferences
are resolved without deleting or merging practice data. Old camera-test events
are still regular accessible events, since some contain real imported rosters.

The Photoshoot screen shows the exact destination, labelled Demo photos or
Photos. Event switching is blocked while a student is active. Long path labels
can shrink and wrap so Finish stays reachable on a small laptop screen.

## Storage findings and limits

The capture path is determined by the worker's event service and the explicit
session UUID on the transfer receipt. Photos save under
`<event>/originals/<AUBID>_<username>/<date>_session-<visit>/`.
Returning to a student reuses that student parent folder and creates a separate
visit inside it. Restart/reconnect continues the same visit when explicitly
resumed. Demo files and its counter stay separate from event files and numbering.

Regression checks cover closing/reopening demo with and without an unfinished
student, legacy startup settings, connected exit with a queued JPEG, failed
finishing, folder-button targets, demo-to-event capture ownership, student
switching, retakes, restart, checksums, numbering, and backup/restore. These camera
checks use a simulated Canon driver; they do not certify the company's hardware.

The testers' exact unexpected folder path was not supplied. The reviewed capture
workflow did not reproduce a wrong-student assignment. The visible destination
and unified event navigation address confirmed ambiguity; if their symptom
persists, compare the displayed path, selected student, and saved filename with
the actual folder before attempting any file migration.
