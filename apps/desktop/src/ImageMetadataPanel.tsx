import { useRef, useState } from "react";
import { pngDimensions } from "./pngMetadata";

export function ImageMetadataPanel() {
  const [info, setInfo] = useState<{ name: string; width: number; height: number; size: number }>();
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
      if (request === pending.current) setInfo({ name: file.name, size: file.size, ...dimensions });
    } catch (failure) {
      if (request === pending.current) setError(failure instanceof Error ? failure.message : "Imagem indisponível.");
    }
  }

  return <section>
    <h2>Metadados de imagem</h2>
    <label>Selecionar PNG local <input type="file" accept=".png,image/png" onChange={event => void inspect(event.target.files?.[0])}/></label>
    {info && <p role="status">{info.name} · {info.width} × {info.height} px · {info.size.toLocaleString("pt-BR")} bytes</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
