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

function calendarDate(value: string) {
  const match = /^(\d{4})(\d{2})(\d{2})$/.exec(value);
  if (!match) throw new Error("Use datas de dia inteiro válidas.");
  const iso = `${match[1]}-${match[2]}-${match[3]}`;
  const date = new Date(iso);
  if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== iso) {
    throw new Error("Use datas de dia inteiro válidas.");
  }
  return date;
}

function readRepeat(value: string): NonNullable<CalendarEvent["repeat"]> {
  const parts = value.toUpperCase().split(";");
  const frequency = parts.find(part => /^FREQ=(DAILY|WEEKLY)$/.test(part));
  const countPart = parts.find(part => /^COUNT=\d{1,2}$/.test(part));
  const count = Number(countPart?.slice(6));
  if (parts.length !== 2 || !frequency || !Number.isInteger(count) || count < 2 || count > 52) {
    throw new Error("Use séries diárias ou semanais com 2 a 52 ocorrências.");
  }
  return { frequency: frequency === "FREQ=DAILY" ? "daily" : "weekly", count };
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
      const start = fields.get("DTSTART;VALUE=DATE");
      if (!calendarUid || calendarUid.length > 255 || /[\x00-\x1f\x7f]/.test(calendarUid) || !title || !start) {
        throw new Error("Cada evento precisa de UID, título e data de dia inteiro.");
      }
      const startDate = calendarDate(start);
      const date = startDate.toISOString().slice(0, 10);
      if (date < "2000-01-01" || date > "2099-12-31") throw new Error("Data fora dos limites da Agenda.");
      if (fields.has("DTEND;VALUE=DATE")) {
        const endDate = calendarDate(fields.get("DTEND;VALUE=DATE") ?? "");
        if (endDate.getTime() - startDate.getTime() !== 86_400_000) {
          throw new Error("A Agenda aceita somente eventos de um dia.");
        }
      }
      const item: ImportedEvent = { calendarUid, title, date };
      if (fields.has("RRULE")) {
        item.repeat = readRepeat(fields.get("RRULE") ?? "");
        const last = new Date(startDate);
        last.setUTCDate(last.getUTCDate() + (item.repeat.count - 1) * (item.repeat.frequency === "weekly" ? 7 : 1));
        if (last.toISOString().slice(0, 10) > "2099-12-31") throw new Error("Série fora dos limites da Agenda.");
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
        if (!["UID", "SUMMARY", "DTSTART;VALUE=DATE", "DTEND;VALUE=DATE", "RRULE", "DTSTAMP", "CREATED", "LAST-MODIFIED", "SEQUENCE", "DESCRIPTION", "LOCATION"].includes(key)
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
