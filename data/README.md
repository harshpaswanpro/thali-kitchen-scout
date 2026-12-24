# Data

Cut from the [Overture Maps Foundation](https://overturemaps.org) release 2026-12-16.0, downloaded on 25 December 2026: a circle of 11 km around 28.445, 77.045.

| File | What it holds |
|---|---|
| `nodes.parquet` | 87,386 junctions and bends, in metres east and north of the centre |
| `edges.parquet` | 101,122 stretches of road: length, class, name and one-way rule |
| `blocks.parquet` | 5,605 squares of 250 metres: building floor plans in square metres, and counts of offices, food places, shops and property agencies |
| `buildings.parquet` | 35,777 larger buildings as turned rectangles, for the 3D model and to learn typical floor counts |

What was left out: motorways, because two-wheelers may not use them; footpaths and tracks; roads closed to motorcycles; places marked as closed or with low confidence. **No business name, phone number or address is kept, only counts.**

The places file used here ends at latitude 28.40, so offices and shops south of Badshahpur are missing. Buildings and roads are complete there.

## Credits and licence

- Roads and many buildings: © OpenStreetMap contributors, [ODbL 1.0](https://www.openstreetmap.org/copyright)
- Other buildings: Microsoft ML Buildings and Google Open Buildings, through Overture, ODbL 1.0
- Places: Overture Maps Foundation, CDLA Permissive 2.0 and Apache 2.0

These derived files are shared under the ODbL 1.0.

To rebuild, put `roads.parquet`, `buildings.parquet` and `places.parquet` for the area in one folder and run `thali extract FOLDER`.
