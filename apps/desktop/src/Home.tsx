import { Brain, Database, Workflow, Search, Code2, Shield } from "lucide-react";

const agents = [
  { name:"Core", role:"Orquestração", className:"agent-core", icon:Brain },
  { name:"Archivist", role:"Memória", className:"agent-archivist", icon:Database },
  { name:"Planner", role:"Planejamento", className:"agent-planner", icon:Workflow },
  { name:"Researcher", role:"Pesquisa", className:"agent-researcher", icon:Search },
  { name:"Developer", role:"Desenvolvimento", className:"agent-developer", icon:Code2 },
  { name:"Guardian", role:"Segurança", className:"agent-guardian", icon:Shield },
];
export function Home({api}:{api:boolean|null}) {
  return <section className="home-view" aria-label="Início">
    <div className="core-stage" aria-label="Núcleo NEXUS e agentes">
      <div className="ambient ambient-one"/><div className="ambient ambient-two"/><div className="core-orbit orbit-one"/><div className="core-orbit orbit-two"/>
      <svg className="agent-connections" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <g className="connection-lines"><line x1="50" y1="50" x2="50" y2="16"/><line x1="50" y1="50" x2="15" y2="33"/><line x1="50" y1="50" x2="85" y2="33"/><line x1="50" y1="50" x2="15" y2="74"/><line x1="50" y1="50" x2="85" y2="78"/><line x1="50" y1="50" x2="50" y2="93"/></g>
        <ellipse className="orbit-track" cx="50" cy="50" rx="31" ry="27"/><g className="orbiting-particle"><circle cx="81" cy="50" r="1.15"/></g>
      </svg>
      <div className="core-halo"/><div className="core-sphere"><span>NEXUS</span></div>
      {agents.map(({name,role,className,icon:Icon})=><div className={"agent-node "+className} key={name} title={role}><Icon size={16}/><span>{name}</span></div>)}
    </div>
    <p className="home-status"><span className={"status-dot "+(api===true?"online":api===false?"offline":"checking")}/> Backend local {api===true?"operacional":api===false?"indisponível":"a verificar"}</p>
  </section>;
}

