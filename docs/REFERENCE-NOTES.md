# Notes from the owner's reference screenshots

The owner's screenshots are of a college HRMS that OrbitHR should match in look and flow (India, factories; campus modules left out).
The original pictures are in the owner's chat uploads; this file keeps what each one taught us so it is not lost between sessions.

Look: white page, dark pill for the active sidebar item, grouped sidebar (Overview, People, Time, Pay), breadcrumbs on top,
pastel stat cards with a big green number and a small caption, pill tabs with counts, search box plus Filters button,
Excel and PDF export buttons on reports, right-hand drawers (not pages) for add and settings forms, empty states with an icon and a button.

Screens to match and their status:
- Expenses: stat cards (total claims, awaiting approval, approved, reimbursed), status tabs with counts (All, Draft, Submitted, Approved, Rejected, Paid), search, receipt column, View button. Built.
- Attendance reports: date range, cards (range, present, absent, staff), per-person table with Present, Absent, Leave, Half, Late min, Excel and PDF. Excel is CSV; PDF is Save as PDF (print dialog). The date-range report with cards is built (Reports tab).
- Check-in methods drawer: allowed methods (biometric, RFID card, staff badge QR, geofence, self mark without GPS, require geofence for self mark), plant geofence with latitude, longitude, radius. Built: biometric, RFID and QR switches plus per-plant phone check-in in a drawer. Not built: a separate self-mark-without-GPS method.
- Devices: registry table with name, module, kind, status, health, location, notes; Add device in a right drawer. Built, including the side drawer with kind, location and notes. Module column not needed (HR only).
- ID cards: reissue requests (lost card) and a print queue, with stat cards. Built: card print, staff requests for new or replacement cards, and an ID cards tab in the document queue with a to-print count and Mark printed.
- Document requests: staff ask for a letter or certificate, HR fulfils. Built (the letter itself is still made from the Letters page; HR replies where to collect it).
- Biometric vault: enrolment of fingerprints and cards per person. Built as the Enrolment tab (ids per person, not enrolled list). Fingerprint templates stay on the devices; we never store them.
- Dashboard: numbered pastel cards with a status chip, charts below. Built: cards with chips, today's attendance bar, joined and left by month, people by department.
