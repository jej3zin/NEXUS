import { useRef, useState } from "react";
import { attachmentKind, attachmentMaxBytes, type Attachment } from "./attachment";
import { pngDimensions } from "./pngMetadata";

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
      const kind = attachmentKind(file.name);
      if (!kind) throw new Error("Selecione PNG, JPG, JPEG, TXT, MD ou PDF.");
      if (file.size === 0 || file.size > attachmentMaxBytes) throw new Error("O arquivo deve ter entre 1 byte e 2 MiB.");
      let dimensions;
      if (kind === "png") {
        const { width, height } = pngDimensions(new Uint8Array(await file.slice(0, 24).arrayBuffer()));
        if (width > 2048 || height > 2048) throw new Error("A imagem excede 2048 × 2048 px.");
        dimensions = `${width} × ${height} px`;
      }
      if (request === pending.current) setSelection({ attachment: { file, kind }, dimensions });
    } catch (failure) {
      if (request === pending.current) setError(failure instanceof Error ? failure.message : "Arquivo indisponível.");
    }
  }

  return <section>
    <h2>Anexar arquivo</h2>
    <label>Selecionar arquivo local <input type="file" accept=".png,.jpg,.jpeg,.txt,.md,.pdf"
      onChange={event => void inspect(event.target.files?.[0])}/></label>
    <p>PNG, JPEG, TXT, Markdown e PDF com texto · até 2 MiB.</p>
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
