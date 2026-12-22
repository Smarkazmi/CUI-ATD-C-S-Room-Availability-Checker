# C & S Room Checker

[![Live on Vercel](https://img.shields.io/badge/Live%20Demo-cs--room--checker.vercel.app-000000?style=flat&logo=vercel)](https://cs-room-checker.vercel.app)

A lightweight, zero-dependency classroom and lab availability checker — with teacher room reservations — built for **COMSATS University Islamabad, Abbottabad Campus** (Block **C** and Block **S**).

**Live App:** https://cs-room-checker.vercel.app

Runs locally with plain Python (`python hello.py`) using only the standard library, and deploys to Vercel as a Python Serverless Function (`api/index.py`).

---

## Features

- **Real BCS + BSE timetable data**:
  - **BCS**: 38 sections (`1A–1D`, `2A–2C`, `3A–3C`, `4A–4C`, `5A–5C`, `6A–6C`, `7A–7C`, `8A–8C`, `9A`, `10A–10C`, plus repeater sections `2R–10R`) — **394 sessions**.
  - **BSE**: 41 sections (`1A–1D`, `2A–2C`, `3A–3C`, `4A–4C`, `5A–5C`, `6A–6C`, `7A–7C`, `8A–8C`, `9A–9C`, `10A–10C`, `11A`, `12A`, plus repeater sections `2R–10R`) — **380 sessions**.
  - **38 rooms & labs** across Block **C** (`18`) and Block **S** (`20`), with **116 shared cross-section slots** automatically merged and **0 real room conflicts**.
  - Room numbering convention: `1xx` = Ground Floor, `2xx` = 1st Floor, `3xx` = 2nd Floor.
- **3-state color system**:
  - **Green** — **Free / Available**
  - **Orange** — **Reserved / Booked** for a teacher (makeup classes, quizzes, lab sessions, etc.)
  - **Red** — **In Use** by a regularly scheduled class or lab
- **Teacher Room Booking / Reservation**:
  - Book any free room slot for a specific **date**, with teacher autocomplete (114 instructors extracted from the timetable), optional **section**, and **purpose**.
  - Cancel reservations directly from the room card or room modal.
  - Prevents double-booking and blocks booking over scheduled classes (`409 Conflict`).
- **Views & Smart UX**:
  - **Slot View**: Card grid grouped by Block & Floor, with a quick **`Book →`** action on free rooms and a 3-color stacked availability meter.
  - **Full Day Grid View**: Spreadsheet-style room × time-slot matrix with live-slot highlighting and smart dimming when filtering by status or searching.
  - **Room Schedule Modal**: Click any room card or grid row to view its full `Mon–Sat` timeline, jump straight to any section's schedule, or book/cancel right inside the timeline.
  - **Right Now Mode**: Automatically detects live class slot (with minutes remaining), before `09:00`, after `18:00`, and Sundays with helpful one-click actions.
  - **Smart Empty States**: When a search returns nothing in the selected slot, the UI suggests exact other slots or weekdays where that section/course/teacher appears.
  - **Light / Dark Theme**, smooth card/modal/meter animations, and `prefers-reduced-motion` support.

---

## Project Structure

```text
.
├── hello.py          # Timetable data, reservation API, HTTP server, and embedded HTML/CSS/JS app
├── logo.png          # COMSATS emblem served at /logo.png (also used as favicon)
├── api/
│   └── index.py      # Vercel Python serverless entry point reusing PortalHandler
├── vercel.json       # Vercel rewrite rules & bundled file config
├── reservations.json # Auto-created locally when bookings are made (gitignored)
└── README.md
```

---

## Deep Dive: How the Code Works

Everything lives in a single Python module (`hello.py`) with **zero external packages** (only `json`, `os`, `tempfile`, `threading`, `uuid`, `datetime`, `http.server`, `pathlib`, `urllib.parse`).

### 1. Timetable Data Schema

Timetable entries are stored as flat, strongly-typed 8-tuples (`TimetableEntry`):

```python
(section, day, start_time, end_time, room_code, course, teacher, note)
```

For example:

```python
("BCS 1A", "Monday", "09:00", "10:30", "S206",
 "Applications of Information and Communication Technologies",
 "Dr. Ehzaz Mustafa", "01 Hr Class")
```

- Multi-slot blocks (e.g., 3-hour labs like `09:00–12:00` or merged Fehm-e-Quran lectures) are stored once with their real start/end span rather than duplicated per slot.
- `ROOM_CATALOG` maps each room code (`C103`–`C312`, `S101`–`S313`) to its type (`Classroom` or `Lab`), friendly label (e.g., `Computer LAB 09 (CISCO)`), and seat capacity.
- `describe_room(code)` derives the building block (`code[0]`) and floor (`code[1]` → `1xx` Ground, `2xx` First, `3xx` Second) dynamically, so any future room code added to a timetable is automatically categorized.
- `BSE 10A`'s `Digital Image Processing` sessions in EE Block Z (`Z209` / Z-block Lab 5) are intentionally excluded so Block C & S room stats remain accurate.

### 2. Interval-Overlap & Combined-Section Merging

Both Python (`is_room_scheduled`) and JavaScript (`sessionsForRoomSlot`) convert `HH:MM` timestamps to integer minutes since midnight and test half-open interval overlap:

```text
entry overlaps slot  <==>  toMin(entry.start) < toMin(slot.end)  AND  toMin(entry.end) > toMin(slot.start)
```

That correctly handles:
- Standard 90-minute classes (`09:00–10:30`)
- Merged 3-hour labs (`09:00–12:00` automatically occupies both `09:00–10:30` and `10:30–12:00`)
- Adjacent back-to-back sessions (`10:30` end does **not** overlap `10:30` start)

When multiple sections share the exact same room, course, teacher, time range, and note (e.g. `BCS 1A` and `BCS 1B` in `C105`), `sessionsForRoomSlot()` groups them by key:

```js
`${m.course}||${m.teacher}||${m.start}||${m.end}||${m.note}`
```

so the UI displays a single combined card (`BCS 1A, BCS 1B`) instead of duplicate entries.

### 3. Room Payload Construction & Embedding

`build_payload()` assembles a single JSON dictionary containing:

| Key | Description |
| --- | --- |
| `slots` | The 8 time blocks (`09:00–10:30` through `19:30–21:00`) |
| `days` | `Monday` through `Saturday` |
| `floors` | Floor label mapping (`1`, `2`, `3`) |
| `programs` | Per-program counts (`BCS`, `BSE`) including empty sections (`BSE 9B`, `BSE 9C`) |
| `rooms` | Sorted list of all room/lab descriptor objects |
| `teachers` | Sorted unique instructor names (powers the booking `<datalist>` autocomplete) |
| `entries` | Flattened list of all 774 scheduled timetable entries |
| `reservations` | Currently saved room reservations |
| `reservationsPersistent` | `true` on local disk storage, `false` on ephemeral serverless `/tmp` |

`render_page()` embeds that JSON straight into `<script id="timetable-data" type="application/json">` (escaping `</` as `<\/` to avoid prematurely closing the script tag). That means:
- The page renders **instantaneously on the first HTTP request** with zero loading spinners.
- All filtering, searching, weekday switching, and grid rendering happen purely in memory on the client.

### 4. Reservation Backend & Hybrid Persistence

Reservations are stored as JSON records:

```json
{
  "id": "res_a1b2c3d4e5",
  "date": "2026-12-23",
  "room": "S202",
  "start": "10:30",
  "end": "12:00",
  "teacher": "Faiza Hameed",
  "section": "BCS 5A",
  "purpose": "Makeup class",
  "createdAt": "2026-12-22T23:05:00"
}
```

A `threading.Lock` (`RESERVATIONS_LOCK`) serializes file reads/writes because the local server uses `ThreadingHTTPServer` (concurrent requests run on worker threads).

**Server validation (`create_reservation`) checks:**
1. Date parses strictly as `YYYY-MM-DD`.
2. Room code exists in `known_room_codes()`.
3. `(start, end)` is an exact entry in `TIME_SLOTS`.
4. `teacher` is non-empty and fields are within length bounds (`teacher ≤ 80`, `section ≤ 40`, `purpose ≤ 120`).
5. No regular class overlaps that `(room, weekday, start, end)` → otherwise `409 Conflict`.
6. No existing reservation occupies that `(date, room, start, end)` → otherwise `409 Conflict`.

**Persistence across environments:**
- **Local (`python hello.py`)**: Writes directly to `reservations.json` beside `hello.py` (`persistent: true`).
- **Vercel Serverless**: App directories are read-only, so the server writes to the OS temp path (`/tmp/cs_room_checker_reservations.json`, `persistent: false`) while the browser also mirrors bookings in `localStorage`. On reload, the client merges server + `localStorage` bookings so reservations survive serverless cold starts in the same browser.

> To share live reservations across *different* devices on Vercel permanently, wire `load_reservations()` / `save_reservations()` to a hosted database such as Upstash Redis, Neon Postgres, or Supabase.

### 5. HTTP API Endpoints

`PortalHandler` (subclass of `BaseHTTPRequestHandler`) exposes:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Serves the full single-page app with embedded timetable + reservation JSON |
| `GET` | `/logo.png` (or `/favicon.ico`) | Serves the COMSATS logo PNG |
| `GET` | `/api/timetable` | Returns the full timetable, rooms, teachers, and reservations JSON |
| `GET` | `/api/reservations` | Returns `{ "reservations": [...], "persistent": bool }` |
| `POST` | `/api/reservations` | Validates and creates a reservation (`201 Created`, `400`, or `409`) |
| `DELETE` | `/api/reservations/<id>` | Cancels a reservation (`200 OK` or `404`) |

All responses send `Cache-Control: no-store` so bookings and timetable edits always appear immediately on refresh.

### 6. Frontend Architecture & State Flow

The frontend uses vanilla JavaScript with a single central `state` object and a unidirectional `render()` pipeline:

```text
User action (day / slot / filter / search / booking)
        │
        ▼
   Mutate state  ──►  (if booking: fetch POST/DELETE /api/reservations)
        │
        ▼
    render()
     ├── renderDayStrip()       # Syncs Mon–Sat buttons with <input type="date">
     ├── renderSlotStrip()      # Syncs 09:00–18:00 (+ optional 18:00–21:00) tabs
     ├── syncFilterControls()   # Highlights Block / Floor / Type / Show pills
     ├── renderBanner()         # Sunday, before 09:00, live countdown, after 18:00
     └── renderSlotView()  OR  renderGridView()
           ├── Evaluates each room: "busy" (red) > "reserved" (orange) > "free" (green)
           ├── Updates 3-segment animated summary meter (green + orange + red)
           └── Falls back to renderSmartEmptyState() with jump chips if 0 results
```

- **CSS Custom Properties**: All theme tokens (`--free-*`, `--res-*`, `--busy-*`, `--surface*`, `--text`, `--muted`) are defined on `:root` and overridden on `html[data-theme="dark"]`, so toggling Dark Mode updates every card, grid cell, modal, form, and toast seamlessly.
- **Animations**:
  - Staggered card pop-in using CSS variable `--i` (`animation-delay: calc(var(--i) * 18ms)`).
  - Live pulsing campus status dot (`@keyframes pulseDot`) when current time is inside regular campus hours.
  - Smooth stacked meter width transitions scheduled via `requestAnimationFrame`.
  - Modal pop-in (`@keyframes modalPop`) with backdrop blur.
  - Slide-up toast notifications for booking creation and cancellation.
  - Respects `@media (prefers-reduced-motion: reduce)`.
- **Security**: Every dynamic string rendered into the DOM uses `textContent` (never `innerHTML`), eliminating XSS risk from user-entered reservation fields.

---

## Run Locally

Requires **Python 3.10+** (no `pip install` needed).

```bash
python hello.py
```

Open **http://127.0.0.1:8000** in your browser.

---

## Deploying to Vercel

**Live production URL:** https://cs-room-checker.vercel.app

This repo includes `vercel.json` and `api/index.py`:

- `api/index.py` re-exports `PortalHandler` as `handler`, which Vercel's Python runtime invokes directly for every incoming HTTP request.
- `vercel.json` rewrites `/`, `/api/*`, `/logo.png`, and `/favicon.ico` to `/api/index` and bundles `hello.py` + `logo.png` via `includeFiles`.

Deploy via CLI:

```bash
npm i -g vercel
vercel --prod
```

Or connect the GitHub repository directly in the Vercel dashboard — pushes to the default branch auto-deploy.
