import { invoke } from "@tauri-apps/api/core";
import { useCallback, useEffect, useRef, useState } from "react";
import { ProjectsPanel, type ProjectSummary } from "./ProjectsPanel";
import { WorkspaceNotesPanel } from "./WorkspaceNotesPanel";
import { WorkspaceTablesPanel } from "./WorkspaceTablesPanel";
import { WorkspaceVaultMonitor } from "./WorkspaceVaultMonitor";

export function WorkspacePanel({ visible }: { visible: boolean }) {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const request = useRef(0);
  const refreshProjects = useCallback(async () => {
    const id = ++request.current;
    const snapshot = await invoke<ProjectSummary[]>("backend_projects", {
      action: "list", project: "", key: "", payload: {},
    });
    if (!Array.isArray(snapshot) || !snapshot.every(item =>
      typeof item?.id === "string" && typeof item.objective === "string" && typeof item.state === "string"
    )) throw new Error("Invalid project list");
    if (request.current === id) setProjects(snapshot);
  }, []);

  useEffect(() => {
    void refreshProjects().catch(() => {});
    return () => { request.current++; };
  }, [refreshProjects]);

  return <>
    <ProjectsPanel projects={projects} refreshProjects={refreshProjects}/>
    <WorkspaceVaultMonitor visible={visible}/>
    <WorkspaceNotesPanel projects={projects}/>
    <WorkspaceTablesPanel/>
  </>;
}
