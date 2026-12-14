type Measurement={
 median_wall_ms:number;
 min_wall_ms:number;
 max_wall_ms:number;
 reported_tokens_per_second:number|null;
};

function object(value:unknown):value is Record<string,unknown>{
 return value!==null && typeof value==="object" && !Array.isArray(value);
}

function number(value:unknown):value is number{
 return typeof value==="number" && Number.isFinite(value) && value>=0;
}

function parseMeasurement(value:unknown):Measurement|null{
 if(!object(value))return null;

 const median=value.median_wall_ms;
 const min=value.min_wall_ms;
 const max=value.max_wall_ms;
 const rate=value.reported_tokens_per_second;

 if(!number(median)||!number(min)||!number(max))return null;
 if(min>median||median>max)return null;
 if(rate!==null&&!number(rate))return null;

 return {
  median_wall_ms:median,
  min_wall_ms:min,
  max_wall_ms:max,
  reported_tokens_per_second:rate
 };
}

export function parseMeasurements(value:unknown){
 if(!object(value)||value.version!==1)return null;
 const baseline=parseMeasurement(value.baseline);
 const candidate=parseMeasurement(value.candidate);
 return baseline&&candidate?{baseline,candidate}:null;
}

const format=(value:number|null)=>
 value===null?"Indisponível":value.toLocaleString("pt-BR",{
  maximumFractionDigits:3
 });

export function BenchmarkMeasurements({value}:{value:unknown}){
 const data=parseMeasurements(value);

 if(!data)return null;

 const {baseline,candidate}=data;

 const rows=[
  ["Latência mínima (ms)",baseline.min_wall_ms,candidate.min_wall_ms],
  ["Latência mediana (ms)",baseline.median_wall_ms,candidate.median_wall_ms],
  ["Latência máxima (ms)",baseline.max_wall_ms,candidate.max_wall_ms],
  ["Tokens/s reportados",baseline.reported_tokens_per_second,candidate.reported_tokens_per_second]
 ] as const;

 return <section aria-label="Métricas de desempenho">
  <h4>Desempenho dos modelos</h4>
  <table>
   <thead><tr><th>Métrica</th><th>Referência</th><th>Candidato</th></tr></thead>
   <tbody>{rows.map(([name,a,b])=>
    <tr key={name}><th scope="row">{name}</th><td>{format(a)}</td><td>{format(b)}</td></tr>
   )}</tbody>
  </table>
  <p>Latência medida localmente. Velocidade informada pelo provedor, quando disponível.</p>
 </section>;
}
