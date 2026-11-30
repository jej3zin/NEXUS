import { useRef, useState } from "react";
import { fitsVisionImage, pngDimensions } from "./pngMetadata";

export function ImageMetadataPanel({ onAttach }: { onAttach: (file: File) => void }) {
  const [info, setInfo] = useState<{ name: string; width: number; height: number; size: number; file: File }>();
  const [error, setError] = useState("");
  const pending = useRef(0);

  async function inspect(file?: File) {
    const request = ++pending.current;
    setInfo(undefined);
    setError("");
    if (!file) return;
    try {
      if (file.size > 10 * 1024 * 1024) throw new Error("O arquivo excede 10 MiB.");
      const dimensions = pngDimensions(new Uint8Array(await file.slice(0, 24).arrayBuffer()));
      if (request === pending.current) setInfo({ name: file.name, size: file.size, file, ...dimensions });
    } catch (failure) {
      if (request === pending.current) setError(failure instanceof Error ? failure.message : "Imagem indisponível.");
    }
  }

  return <section>
    <h2>Metadados de imagem</h2>
    <label>Selecionar PNG local <input type="file" accept=".png,image/png" onChange={event => void inspect(event.target.files?.[0])}/></label>
    {info && <p role="status">{info.name} · {info.width} × {info.height} px · {info.size.toLocaleString("pt-BR")} bytes</p>}
    {info && (fitsVisionImage(info.size, info.width, info.height)
      ? <button onClick={() => onAttach(info.file)}>Anexar PNG ao chat</button>
      : <p>Para usar no chat, escolha um PNG de até 2 MiB e 2048 × 2048 px.</p>)}
    {error && <p role="alert">{error}</p>}
  </section>;
}
