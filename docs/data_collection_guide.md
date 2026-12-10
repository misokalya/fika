# FIKA Data Collection Guide

## Manual mapping

The repository now includes a separate collector page at `/acquisition.html`. An authenticated field researcher can choose Stop, Route or Transfer, click the map or start GPS recording, see a survey summary (samples, distance, duration and best reported accuracy), save a draft, and submit that saved draft for review. GPS submissions retain timestamped samples and the summary in the candidate payload. The page does not write directly to passenger route/stop tables.

1. Start a named collection session and record the collector, date and area.
2. Add each stop as a candidate with its display name, stop type, longitude, latitude and source note.
3. Record route paths only from an observed trace or a clearly cited source; do not draw a visually plausible line to fill a gap.
4. Assign stops to routes in travel order and record destination-board text where observed.
5. Add transfers only when the two route/stop relationships are known. Record walking distance as measured or explicitly estimated.
6. Submit candidates for review; do not set verified status during collection.

## Smartphone GPS capture

The collector must show permission state, fix accuracy, timestamp and whether the fix is usable. Samples should be retained with the session and device metadata. A route trace should be simplified only after the raw capture is preserved. Offline capture requires an explicit queued/sync state.

## Quality checks

- coordinates are valid WGS84 longitude/latitude;
- stop names are distinguishable and duplicates are reviewed;
- route-stop sequence is monotonic and direction is explicit;
- route paths do not claim precision beyond the source;
- transfer endpoints belong to the stated routes;
- all candidate records remain unverified until review.
