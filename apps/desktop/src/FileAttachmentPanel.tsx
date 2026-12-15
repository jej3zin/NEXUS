import { useEffect, useRef, useState } from "react";
import { attachmentAccept, attachmentKind, inspectAttachment, type Attachment } from "./attachment";
import { optimizeImage, resizeInputMaxBytes } from "./imageResize";

export function FileAttachmentPanel({ onAttach }: { onAttach: (attachment: Attachment) => void }) {
  const [selection, setSelection] = useState<{ attachment: Attachment; dimensions?: string }>();
  const [source,setSource] = useState<File>();
  const [busy,setBusy] = useState(false);
  const [status,setStatus] = useState("");
  const [error, setError] = useState("");
  const pending = useRef(0);
  const running = useRef(false);
  useEffect(()=>()=>{pending.current++;},[]);
  const kind=source?attachmentKind(source.name):undefined;

  async function inspect(file?: File) {
    if(running.current)return;
    const request = ++pending.current;
    setSource(file);
    setSelection(undefined);
    setError("");
    setStatus("");
    if (!file) return;
    try {
      const result = await inspectAttachment(file);
      if (request === pending.current) setSelection(result);
    } catch (failure) {
      if (request === pending.current) setError(failure instanceof Error ? failure.message : "Arquivo indisponível.");
    }
  }

  async function optimize(){
    if(!source||running.current||(kind!=="png"&&kind!=="jpeg")||source.size<1||source.size>resizeInputMaxBytes)return;
    if(!window.confirm("Criar uma cópia local redimensionada, com até 2048 × 2048 e 8 MiB? O original não será alterado. A cópia pode perder detalhes e metadados, e não será anexada automaticamente."))return;
    const request=++pending.current;
    running.current=true;setBusy(true);setError("");setStatus("");
    try{
      const result=await optimizeImage(source,kind);
      const inspected=await inspectAttachment(result.file);
      if(request!==pending.current)return;
      setSelection(inspected);
      setStatus("Cópia preparada: "+result.original.width+" × "+result.original.height+" → "+result.optimized.width+" × "+result.optimized.height+" px; "+source.size.toLocaleString("pt-BR")+" → "+result.file.size.toLocaleString("pt-BR")+" bytes. Original preservado.");
    }catch(failure){
      if(request===pending.current)setError(failure instanceof Error?failure.message:"Otimização indisponível.");
    }finally{
      running.current=false;
      if(request===pending.current)setBusy(false);
    }
  }

  return <section>
    <h2>Anexar arquivo</h2>
    <label>Selecionar arquivo local <input type="file" accept={attachmentAccept} disabled={busy}
      onChange={event => void inspect(event.target.files?.[0])}/></label>
    <p>Imagens: até 8 MiB no total, resolução máxima de 2048 × 2048. Documentos, código, mídia e seleções mistas: até 2 MiB no total.</p>
    {source&&(kind==="png"||kind==="jpeg")&&<div>
      <p>Otimização opcional de PNG/JPEG de até 16 MiB e 16.777.216 pixels. A cópia mantém o formato e não sobrescreve o original. O tamanho final pode não ser menor.</p>
      <button disabled={busy||source.size<1||source.size>resizeInputMaxBytes} onClick={()=>void optimize()}>Preparar cópia otimizada</button>
      <button disabled={busy} onClick={()=>void inspect(source)}>Voltar ao original</button>
    </div>}
    {busy&&<p role="status">Preparando imagem localmente…</p>}
    {status&&<p role="status">{status}</p>}
    {selection && <>
      <p role="status">{selection.attachment.file.name}
        {selection.dimensions && " · "+selection.dimensions}
        {" · "+selection.attachment.file.size.toLocaleString("pt-BR")+" bytes"}
      </p>
      <button disabled={busy} onClick={() => onAttach(selection.attachment)}>Anexar ao chat</button>
    </>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
