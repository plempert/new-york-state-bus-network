// Town pages: "Departures on [date]".
//
// The page already lists every departure of the week (build_site.py writes
// them). Each <li> carries its trip's schedule as data-* attributes:
//   data-days="1111110"  service days, Monday first (here: every day but Sunday)
//   data-from, data-to   first and last service date, as "20270106"
//   data-min="545"       departure, in minutes since the trip's service day
//                        began. 1440 or more means after midnight: the bus
//                        leaves the day AFTER the trip's service day.
//
// This script shows only the departures on the chosen date, in time order.
// Everything runs in the browser, so it works offline.

const section = document.getElementById("day-departures");
if (section) {
  const input = document.getElementById("day");
  const note = document.getElementById("day-note");
  const list = document.getElementById("day-list");

  // "20270106" for a date, from its local year, month and day.
  // (Careful with date formats: in some, "YYYY" is a week-based year that is
  // wrong for a few days around New Year. Building the string by hand avoids that.)
  function ymd(date) {
    const m = String(date.getMonth() + 1).padStart(2, "0");
    const d = String(date.getDate()).padStart(2, "0");
    return `${date.getFullYear()}${m}${d}`;
  }

  // A calendar day as a Date, at noon so that a daylight saving change
  // can't push it into the day before or after.
  function noon(year, month, day) {
    return new Date(year, month - 1, day, 12);
  }

  // "20270106" -> Date.
  function fromYmd(s) {
    return noon(Number(s.slice(0, 4)), Number(s.slice(4, 6)), Number(s.slice(6)));
  }

  // The <input type="date"> value "2027-01-06" -> Date.
  function parseInputValue(value) {
    const [y, m, d] = value.split("-").map(Number);
    return noon(y, m, d);
  }

  function toInputValue(date) {
    const s = ymd(date);
    return `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6)}`;
  }

  function addDays(date, n) {
    const copy = new Date(date);
    copy.setDate(copy.getDate() + n);
    return copy;
  }

  // Does this trip run on this date? It must be inside its service dates,
  // and on one of its service days. getDay() counts from Sunday = 0; the
  // flags start with Monday, so shift by one.
  function runsOn(item, date) {
    const day = ymd(date);
    const weekday = (date.getDay() + 6) % 7;
    return day >= item.dataset.from && day <= item.dataset.to &&
           item.dataset.days[weekday] === "1";
  }

  function show(date) {
    const yesterday = addDays(date, -1);
    const now = new Date();
    const isToday = ymd(date) === ymd(now);
    const nowMinutes = now.getHours() * 60 + now.getMinutes();

    const shown = [];
    for (const item of list.children) {
      const minutes = Number(item.dataset.min);
      // A time past midnight belongs to the trip that started the day before.
      const leavesOnThisDate = minutes < 1440 ? runsOn(item, date) : runsOn(item, yesterday);
      const clock = minutes % 1440;   // minutes after midnight of the chosen date
      item.hidden = !leavesOnThisDate;
      item.classList.toggle("gone", isToday && clock < nowMinutes);
      if (leavesOnThisDate) shown.push({ item, clock });
    }

    // Put them in time order. appendChild moves an element that's already in
    // the list to the end, so appending in sorted order sorts the list.
    shown.sort((a, b) => a.clock - b.clock);
    for (const { item } of shown) list.appendChild(item);

    const inRange = ymd(date) >= section.dataset.from && ymd(date) <= section.dataset.to;
    if (!inRange) {
      setNote(`No timetable for this date. These times cover ${section.dataset.range}.`);
    } else if (shown.length === 0) {
      setNote("No buses leave from here on this day.");
    } else {
      setNote("");
    }
  }

  function setNote(text) {
    note.textContent = text;
    note.hidden = text === "";
  }

  // Start on today, unless today is outside the timetable: then on the
  // nearest day it covers, and say so.
  const first = fromYmd(section.dataset.from);
  const last = fromYmd(section.dataset.to);
  const today = new Date();
  let start = noon(today.getFullYear(), today.getMonth() + 1, today.getDate());
  let clamped = false;
  if (start < first) { start = first; clamped = true; }
  if (start > last) { start = last; clamped = true; }

  input.min = toInputValue(first);
  input.max = toInputValue(last);
  input.value = toInputValue(start);
  section.hidden = false;
  show(start);
  if (clamped) {
    setNote(`Today isn't covered by this timetable (${section.dataset.range}), so this shows the nearest day it covers.`);
  }

  input.addEventListener("change", () => {
    if (input.value) show(parseInputValue(input.value));
  });
}
