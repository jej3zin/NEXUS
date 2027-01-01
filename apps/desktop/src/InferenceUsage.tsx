type Usage = {
  calls:number; wall_us:number;
  input_samples:number; input_tokens:number|null;
  output_samples:number; output_tokens:number|null; output_us:number|null;
};

function integer(value:unknown, minimum:number, maximum:number):value is number {
  return typeof value==="number" && Number.isSafeInteger(value) && value>=minimum && value<=maximum;
}

function valid(value:unknown):value is Usage {
  if (!value || typeof value!=="object" || Array.isArray(value)) return false;
  const u=value as Usage;
  return integer(u.calls,1,2000) && integer(u.wall_us,u.calls,u.calls*86400000000)
    && integer(u.input_samples,0,u.calls) && integer(u.output_samples,0,u.calls)
    && (u.input_samples===0 ? u.input_tokens===null : integer(u.input_tokens,0,u.input_samples*1048576))
    && (u.output_samples===0 ? u.output_tokens===null && u.output_us===null
      : integer(u.output_tokens,0,u.output_samples*512)
        && integer(u.output_us,u.output_samples,u.wall_us-(u.calls-u.output_samples))
        && (u.output_samples!==u.calls || u.output_us===u.wall_us));
}

export function sumUsage(values:unknown[]) {
  let calls=0, wall=0, input=0, output=0, inputSamples=0, outputSamples=0, outputTime=0;
  for (const value of values) {
    if (value==null) continue;
    if (!valid(value)) return null;
    calls+=value.calls;
    if (calls>2000) return null;
    wall+=value.wall_us;
    inputSamples+=value.input_samples;
    input+=value.input_tokens??0;
    outputSamples+=value.output_samples;
    output+=value.output_tokens??0;
    outputTime+=value.output_us??0;
  }
  if (!calls) return null;
  return {calls,wall,inputSamples,outputSamples,input:inputSamples?input:null,output:outputSamples?output:null,
    rate:outputTime?output*1000000/outputTime:null};
}

const format=(n:number)=>n.toLocaleString("pt-BR",{maximumFractionDigits:3});

export function InferenceUsage({values}:{values:unknown[]}) {
  const data=sumUsage(values);
  if (!data) return <p>Sem medições de inferência disponíveis.</p>;
  const tokens=(n:number|null,samples:number)=>n===null?"indisponível":
    format(n)+(samples<data.calls?" ("+samples+"/"+data.calls+" chamadas)":"");
  return <div>
    <p>Chamadas medidas · {data.calls} · Tempo total das chamadas · {format(data.wall/1000)} ms</p>
    <p>Tokens informados · Entrada {tokens(data.input,data.inputSamples)} · Saída {tokens(data.output,data.outputSamples)}</p>
    {data.rate!==null && <p>Taxa de saída · {format(data.rate)} tokens/s nas chamadas com contagem de saída.</p>}
  </div>;
}
