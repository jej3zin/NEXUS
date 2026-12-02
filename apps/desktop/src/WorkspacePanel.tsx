import { useCallback, useEffect, useRef, useState } from "react";
import { listWorkspaceProjects, ProjectsPanel, type ProjectSummary } from "./ProjectsPanel";
import { WorkspaceNotesPanel } from "./WorkspaceNotesPanel";
import { WorkspaceTablesPanel } from "./WorkspaceTablesPanel";
import { StrategicCompassPanel } from "./StrategicCompassPanel";
import { WorkspaceVaultMonitor } from "./WorkspaceVaultMonitor";

export function WorkspacePanel({ visible }: { visible: boolean }) {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const request = useRef(0);
  const refreshProjects = useCallback(async () => {
    const id = ++request.current;
    const snapshot = await listWorkspaceProjects();
    if (request.current === id) setProjects(snapshot);
  }, []);

  useEffect(() => {
    void refreshProjects().catch(() => {});
    return () => { request.current++; };
  }, [refreshProjects]);

  return <>
    <ProjectsPanel projects={projects} refreshProjects={refreshProjects}/>
    <StrategicCompassPanel projects={projects}/>
    <WorkspaceVaultMonitor visible={visible}/>
    <WorkspaceNotesPanel projects={projects}/>
    <WorkspaceTablesPanel/>
  </>;
}
