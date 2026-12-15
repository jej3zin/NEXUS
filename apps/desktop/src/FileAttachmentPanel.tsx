import { useRef, useState } from "react";
import { attachmentAccept, inspectAttachment, type Attachment } from "./attachment";

export function FileAttachmentPanel({ onAttach }: { onAttach: (attachment: Attachment) => void }) {
  const [selection, setSelection] = useState<{ attachment: Attachment; dimensions?: string }>();
  const [error, setError] = useState("");
  const pending = useRef(0);

  async function inspect(file?: File) {
    const request = ++pending.current;
    setSelection(undefined);
    setError("");
    if (!file) return;
    try {
      const result = await inspectAttachment(file);
      if (request === pending.current) setSelection(result);
    } catch (failure) {
      if (request === pending.current) setError(failure instanceof Error ? failure.message : "Arquivo indisponível.");
    }
  }

  return <section>
    <h2>Anexar arquivo</h2>
    <label>Selecionar arquivo local <input type="file" accept={attachmentAccept}
      onChange={event => void inspect(event.target.files?.[0])}/></label>
    <p>Imagens: até 8 MiB no total, resolução máxima de 2048 × 2048. Documentos, código, mídia e seleções mistas: até 2 MiB no total.</p>
    {selection && <>
      <p role="status">{selection.attachment.file.name}
        {selection.dimensions && ` · ${selection.dimensions}`}
        {` · ${selection.attachment.file.size.toLocaleString("pt-BR")} bytes`}
      </p>
      <button onClick={() => onAttach(selection.attachment)}>Anexar ao chat</button>
    </>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
