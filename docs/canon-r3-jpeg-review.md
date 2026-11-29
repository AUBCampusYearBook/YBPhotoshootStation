# Canon R3 JPGs incorrectly sent to review

Fixed in 0.9.2, 29 November 2026.

Four original tester JPGs and their transfer receipts reproduced the same error
in 0.9.1. Every file matched its receipt's SHA-256 and decoded successfully at
6000 × 4000. All had a valid DateTimeOriginal in the primary image's EXIF IFD.
The problem was a format-name check before timestamp reading: Pillow called
these JPEG-based MPF files MPO, while the connector accepted only the name JPEG.
The resulting ValueError was incorrectly reported as missing capture metadata.

The connector now accepts JPEG and MPO through the same .jpg/.jpeg entry point,
reads the primary image timestamp, and retains the original complete bytes.
Missing timestamps, stale captures, session overlaps, and receipts that fail
checksum checks retain the existing review behaviour. No photo is assigned by
the currently displayed student or by the file's modification time.

Public regression tests generate synthetic MPF JPGs, exercise all supported
extension spellings, verify complete original preservation and primary-image
thumbnails, and retain late-transfer/missing-time protections. Testers' actual
photographs and metadata remain private and are not release fixtures.

The four private originals were also replayed through a simulated SDK driver
across two synthetic students. All timestamps read, every complete saved file
matched its original receipt checksum, primary thumbnails decoded, picture
numbers advanced 1–4, and backup/restore verified. Explicit manual recovery of
an older unassigned review receipt also passed. The automated suite passed 193
tests. This replay is not a new physical USB test of the company's R3.

Existing review files stay in review after an update because the old receipts
do not identify a proven student. For recovery, keep the correct student active,
disconnect the camera, and use Recover photos to select only that student's
files from the transfer review folder. If starting another visit, confirm the
student identity before Add photos. Manual import preserves the original bytes
and resolves the corresponding transfer receipt. Test new physical captures
after installing the update before relying on automatic capture at the event.

Pillow's [MPO documentation](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html#mpo)
and [MPO plugin source](https://github.com/python-pillow/Pillow/blob/13.0.0/src/PIL/MpoImagePlugin.py)
describe the multi-picture JPEG container.
