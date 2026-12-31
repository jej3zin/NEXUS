import {recoveryAdvice,type Snapshot} from "./recoveryAdvice";

const labels = {
  intervention:"Intervenção humana", review:"Revisão", retry:"Avaliar nova tentativa", resume:"Avaliar retomada"
};

export function RecoveryAdvicePanel({project,stale,refresh}:{
  project:Snapshot; stale:boolean; refresh:()=>void
}) {
  const items=stale?[]:recoveryAdvice(project);
  if (!items.length && !stale) return null;
  return <section aria-label="Recuperação operacional">
    <h4>Recuperação operacional</h4>
    {stale ? <p>Consulta desatualizada ou indisponível. Atualize o projeto para rever as recomendações.</p> : <>
      <p>Orientações da última leitura. Cada ação exige confirmação e nova verificação pelo Guardian.</p>
      <ul>{items.map(item=><li key={item.task??"project"}>
        <strong>{labels[item.category]}</strong>{item.task && <> · <code>{item.task}</code></>}
        <p>{item.message}</p>
      </li>)}</ul>
    </>}
    <button type="button" onClick={refresh}>Atualizar recomendações</button>
  </section>;
}
