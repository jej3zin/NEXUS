import { describe, expect, it } from "vitest";
import { agendaCalendar, readAgendaCalendar } from "./agendaCalendar";

function calendar(...properties: string[]) {
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "BEGIN:VEVENT", "UID:example@nexus.local",
    "SUMMARY:Evento", "DTSTART;VALUE=DATE:20280229", ...properties, "END:VEVENT", "END:VCALENDAR", ""].join("\r\n");
}

describe("agenda iCalendar", () => {
  it("round trips escaped UTF-8 text, folding and recurrence", () => {
    const title = "Reunião, revisão; " + "ç".repeat(40) + " \\ notas";
    const exported = agendaCalendar([{ id: "a", title, date: "2028-02-29",
      repeat: { frequency: "weekly", count: 3 } }], new Date("2028-01-01T00:00:00Z"));
    for (const line of exported.split("\r\n")) {
      expect(new TextEncoder().encode(line).length).toBeLessThanOrEqual(75);
    }
    expect(readAgendaCalendar(exported)).toEqual([{ calendarUid: "a@agenda.nexus.local", title,
      date: "2028-02-29", repeat: { frequency: "weekly", count: 3 } }]);
  });

  it("accepts the exclusive next-day end and unordered recurrence parts", () => {
    expect(readAgendaCalendar(calendar("DTEND;VALUE=DATE:20280301", "RRULE:COUNT=3;FREQ=DAILY"))[0])
      .toMatchObject({ date: "2028-02-29", repeat: { frequency: "daily", count: 3 } });
  });

  it.each(["20280229", "20280302", "20280230"])("rejects unsupported end %s", end => {
    expect(() => readAgendaCalendar(calendar("DTEND;VALUE=DATE:" + end))).toThrow();
  });

  it.each(["20270229", "20280431", "19991231", "21000101"])("rejects invalid or unsupported start %s", start => {
    expect(() => readAgendaCalendar(calendar().replace("20280229", start))).toThrow();
  });

  it.each(["FREQ=DAILY;COUNT=0", "FREQ=DAILY;COUNT=1", "FREQ=DAILY;COUNT=53",
    "FREQ=DAILY;COUNT=2;BYDAY=MO", "FREQ=DAILY;FREQ=WEEKLY", "FREQ=MONTHLY;COUNT=2"])("rejects unsupported rule %s", rule => {
    expect(() => readAgendaCalendar(calendar("RRULE:" + rule))).toThrow();
  });

  it("rejects a series extending beyond the supported date range", () => {
    expect(() => readAgendaCalendar(calendar("RRULE:FREQ=WEEKLY;COUNT=2").replace("20280229", "20991231"))).toThrow();
  });

  it("rejects timed events and alarm components rather than importing them silently", () => {
    expect(() => readAgendaCalendar(calendar().replace("DTSTART;VALUE=DATE:20280229", "DTSTART:20280229T100000Z"))).toThrow();
    expect(() => readAgendaCalendar(calendar("BEGIN:VALARM", "ACTION:DISPLAY", "END:VALARM"))).toThrow();
  });
});
