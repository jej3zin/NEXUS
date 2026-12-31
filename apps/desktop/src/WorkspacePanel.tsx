import { useCallback, useEffect, useRef, useState } from "react";
import { listWorkspaceProjects, ProjectsPanel, type ProjectSummary } from "./ProjectsPanel";
import { WorkspaceNotesPanel } from "./WorkspaceNotesPanel";
import { WorkspaceTablesPanel } from "./WorkspaceTablesPanel";
import { WorkspaceVaultMonitor } from "./WorkspaceVaultMonitor";

import { StrategicCompassPanel } from "./StrategicCompassPanel";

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
    <ProjectsPanel visible={visible} projects={projects} refreshProjects={refreshProjects}/>
    <details>
      <summary>Bússola estratégica</summary>
      <StrategicCompassPanel projects={projects}/>
    </details>
    <WorkspaceVaultMonitor visible={visible}/>
    <WorkspaceNotesPanel projects={projects}/>
    <WorkspaceTablesPanel/>
  </>;
}
