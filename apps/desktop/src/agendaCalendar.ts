type CalendarEvent = {
  id: string;
  title: string;
  date: string;
  repeat?: { frequency: "daily" | "weekly"; count: number };
};

function escapeText(value: string) {
  return value.replace(/\\/g, "\\\\").replace(/\r\n|\r|\n/g, "\\n").replace(/[,;]/g, "\\$&");
}

export function agendaCalendar(events: readonly CalendarEvent[], exportedAt: Date) {
  const stamp = exportedAt.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}Z$/, "Z");
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//NEXUS//Agenda Foundation//PT", "CALSCALE:GREGORIAN"];
  for (const event of events) {
    lines.push(
      "BEGIN:VEVENT",
      `UID:${escapeText(event.id)}@agenda.nexus.local`,
      `DTSTAMP:${stamp}`,
      `DTSTART;VALUE=DATE:${event.date.replace(/-/g, "")}`,
      `SUMMARY:${escapeText(event.title)}`,
    );
    if (event.repeat) {
      lines.push(`RRULE:FREQ=${event.repeat.frequency.toUpperCase()};COUNT=${event.repeat.count}`);
    }
    lines.push("END:VEVENT");
  }
  lines.push("END:VCALENDAR");
  const encoder = new TextEncoder();
  return lines.map(line => {
    let folded = "";
    let bytes = 0;
    for (const character of line) {
      const width = encoder.encode(character).length;
      if (bytes + width > 75) {
        folded += "\r\n ";
        bytes = 1;
      }
      folded += character;
      bytes += width;
    }
    return folded;
  }).join("\r\n") + "\r\n";
}
