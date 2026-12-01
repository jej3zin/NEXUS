import {useEffect, useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {timelineStart, type TimelineEvent} from "./TimelinePanel";

export function useHomeTimeline(active: boolean) {
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!active) return;
    let alive = true;
    let pending = false;
    async function refresh() {
      if (pending || document.hidden) return;
      pending = true;
      try {
        const result = await invoke<{events: TimelineEvent[]}>("backend_home_timeline", {since: timelineStart()});
        if (alive) {
          setEvents(result.events);
          setError("");
        }
      } catch {
        if (alive) {
          setEvents([]);
          setError("Timeline local indisponível.");
        }
      } finally {
        pending = false;
      }
    }
    void refresh();
    const timer = window.setInterval(refresh, 30000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      alive = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [active]);

  return {events, error};
}
