import { clock, correctionTimes, minutesText } from "./attendance";

describe("attendance helpers", () => {
  it("shows clock times in India time whatever the browser's zone", () => {
    expect(clock("2025-01-06T03:30:00Z")).toBe("09:00");
    expect(clock("2025-01-06T11:35:00Z")).toBe("17:05");
    expect(clock(null)).toBe("–");
  });

  it("writes minutes as hours and minutes, and keeps zero quiet", () => {
    expect(minutesText(490)).toBe("8h 10m");
    expect(minutesText(480)).toBe("8h");
    expect(minutesText(25)).toBe("25m");
    expect(minutesText(0)).toBe("–");
  });

  it("builds the two timestamps for a correction, moving the out time past midnight when it must", () => {
    expect(correctionTimes("2025-01-06", "09:00", "17:00")).toEqual({
      requested_in: "2025-01-06T09:00:00+05:30",
      requested_out: "2025-01-06T17:00:00+05:30",
    });
    expect(correctionTimes("2025-01-31", "22:00", "06:00")).toEqual({
      requested_in: "2025-01-31T22:00:00+05:30",
      requested_out: "2025-02-01T06:00:00+05:30",
    });
  });
});

import { dateClock } from "./attendance";

it("writes a date and time for a device's last contact", () => {
  expect(dateClock("2025-01-06T03:30:00Z")).toBe("06 Jan, 09:00");
  expect(dateClock(null)).toBe("–");
});
