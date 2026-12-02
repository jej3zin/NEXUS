import {useState, type ReactNode} from "react";
import {Activity, Fingerprint, GitPullRequest, Globe2, Orbit, Shield, Sparkles} from "lucide-react";
import "./spectralViews.css";

const symbols = {
  orbit: Orbit, shield: Shield, evolution: Sparkles,
  forge: GitPullRequest, portal: Globe2, pulse: Activity, seal: Fingerprint,
};

export function SpectralFigure({kind, state}: {kind: keyof typeof symbols; state?: string}) {
  const Icon = symbols[kind];
  return <div className="spectral-figure" data-kind={kind} data-state={state} aria-hidden="true">
    <span className="spectral-ring"/><span className="spectral-ring"/><span className="spectral-ring"/>
    <span className="spectral-figure-core"><Icon size={26}/></span>
  </div>;
}

export function SpectralOverview({kind, title, children}: {kind: keyof typeof symbols; title: string; children: ReactNode}) {
  return <section className="spectral-overview">
    <SpectralFigure kind={kind}/>
    <div><h2>{title}</h2>{children}</div>
  </section>;
}

export function ControlAtlas({groups}: {groups: {id: string; label: string; content: ReactNode}[]}) {
  const [selected, setSelected] = useState(groups[0].id);
  return <>
    <section className="spectral-atlas">
      <div className="atlas-map" aria-label="Categorias de configuração">
        <SpectralFigure kind="orbit"/>
        {groups.map((group, index) => {
          const angle = index * 2 * Math.PI / groups.length - Math.PI / 2;
          return <button key={group.id} type="button" aria-pressed={selected === group.id}
            style={{left: `${50 + 37 * Math.cos(angle)}%`, top: `${50 + 34 * Math.sin(angle)}%`}}
            onClick={() => setSelected(group.id)}>{group.label}</button>;
        })}
      </div>
    </section>
    {groups.map(group => <div className="foundation-panels" hidden={selected !== group.id} key={group.id}>{group.content}</div>)}
  </>;
}
