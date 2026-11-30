type CalendarEvent = {
  id: string;
  title: string;
  date: string;
  calendarUid?: string;
  repeat?: { frequency: "daily" | "weekly"; count: number };
};

export function eventCalendarUid(event: CalendarEvent) {
  return event.calendarUid ?? `${event.id}@agenda.nexus.local`;
}

function escapeText(value: string) {
  return value.replace(/\\/g, "\\\\").replace(/\r\n|\r|\n/g, "\\n").replace(/[,;]/g, "\\$&");
}

export function agendaCalendar(events: readonly CalendarEvent[], exportedAt: Date) {
  const stamp = exportedAt.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}Z$/, "Z");
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//NEXUS//Agenda Foundation//PT", "CALSCALE:GREGORIAN"];
  for (const event of events) {
    lines.push(
      "BEGIN:VEVENT",
      `UID:${escapeText(eventCalendarUid(event))}`,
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

type ImportedEvent = Pick<CalendarEvent, "title" | "date" | "repeat"> & { calendarUid: string };

function decodeText(value: string) {
  return value.replace(/\\([\s\S]|$)/g, (_, character: string) => {
    if (!character || !/[\\nN,;]/.test(character)) throw new Error("Texto iCalendar inválido.");
    return character.toLowerCase() === "n" ? "\n" : character;
  });
}

export function readAgendaCalendar(source: string): ImportedEvent[] {
  const lines = source.replace(/\r\n?/g, "\n").replace(/\n[ \t]/g, "").trimEnd().split("\n");
  if (lines.shift()?.toUpperCase() !== "BEGIN:VCALENDAR" || lines.pop()?.toUpperCase() !== "END:VCALENDAR") {
    throw new Error("O arquivo precisa conter um calendário iCalendar.");
  }
  const events: ImportedEvent[] = [];
  let fields: Map<string, string> | undefined;
  let version = "";
  for (const line of lines) {
    if (line.toUpperCase() === "BEGIN:VEVENT" && !fields) {
      fields = new Map();
    } else if (line.toUpperCase() === "END:VEVENT" && fields) {
      const calendarUid = decodeText(fields.get("UID") ?? "").trim();
      const title = decodeText(fields.get("SUMMARY") ?? "").replace(/\s+/g, " ").trim();
      const start = /^(\d{4})(\d{2})(\d{2})$/.exec(fields.get("DTSTART;VALUE=DATE") ?? "");
      if (!calendarUid || calendarUid.length > 255 || /[\x00-\x1f\x7f]/.test(calendarUid) || !title || !start) {
        throw new Error("Cada evento precisa de UID, título e data de dia inteiro.");
      }
      const item: ImportedEvent = { calendarUid, title, date: `${start[1]}-${start[2]}-${start[3]}` };
      if (fields.has("RRULE")) {
        const rule = /^FREQ=(DAILY|WEEKLY);COUNT=(\d{1,2})$/i.exec(fields.get("RRULE") ?? "");
        if (!rule) throw new Error("Use séries diárias ou semanais com número de ocorrências definido.");
        item.repeat = { frequency: rule[1].toUpperCase() === "DAILY" ? "daily" : "weekly", count: Number(rule[2]) };
      }
      events.push(item);
      if (events.length > 100) throw new Error("Importe até 100 eventos por arquivo.");
      fields = undefined;
    } else {
      const separator = line.indexOf(":");
      if (separator < 1) throw new Error("Linha iCalendar inválida.");
      const key = line.slice(0, separator).toUpperCase();
      const value = line.slice(separator + 1);
      if (!fields) {
        if (key === "VERSION" && !version) version = value;
        else if (!["PRODID", "CALSCALE", "X-WR-CALNAME"].includes(key)) throw new Error("Calendário iCalendar incompatível.");
      } else {
        if (!["UID", "SUMMARY", "DTSTART;VALUE=DATE", "RRULE", "DTSTAMP", "CREATED", "LAST-MODIFIED", "SEQUENCE", "DESCRIPTION", "LOCATION"].includes(key)
            || fields.has(key)) {
          throw new Error("O arquivo contém um horário, componente ou regra de evento incompatível.");
        }
        fields.set(key, value);
      }
    }
  }
  if (fields || version !== "2.0" || !events.length) throw new Error("Nenhum evento iCalendar 2.0 completo encontrado.");
  return events;
}
