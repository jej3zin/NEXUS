import {useState, type ReactNode} from "react";
import {Activity, Fingerprint, GitPullRequest, Globe2, Orbit, Shield, Sparkles} from "lucide-react";
import "./spectralViews.css";

const symbols = {
  orbit: Orbit, shield: Shield, evolution: Sparkles,
  forge: GitPullRequest, portal: Globe2, pulse: Activity, seal: Fingerprint,
};

export function SpectralFigure({kind, state, publicId}: {kind: keyof typeof symbols; state?: string; publicId?: string}) {
  const Icon = symbols[kind];
  const signal = kind === "seal" ? publicId?.replace(/[^a-f0-9]/gi, "") : undefined;
  return <div className="spectral-figure" data-kind={kind} data-state={state} aria-hidden="true">
    {[0, 1, 2].map(index => {
      const byte = signal && signal.length >= (index + 1) * 2
        ? Number.parseInt(signal.slice(index * 2, index * 2 + 2), 16) : undefined;
      return <span key={index} className="spectral-ring"
        style={byte !== undefined ? {transform: `rotate(${byte % 80 - 40}deg) scaleX(${0.85 + byte % 20 / 100})`} : undefined}/>;
    })}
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
    <div className="foundation-panels" key={selected}>{groups.find(group => group.id === selected)?.content}</div>
  </>;
}
