import { pngDimensions } from "./pngMetadata";
import { jpegDimensions, jpegHeaderLimit } from "./jpegMetadata";

import {attachmentLimit} from "./chatAttachmentLimits";
export {attachmentMaxBytes,imageAttachmentMaxBytes} from "./chatAttachmentLimits";

export type Attachment = { file: File; kind: "png" | "jpeg" | "txt" | "pdf" | "docx" | "wav" | "mp3" | "ogg" | "flac" | "mp4" | "webm" };

export function attachmentKind(name: string): Attachment["kind"] | undefined {
  const suffix = name.split(".").pop()?.toLowerCase();
  switch (suffix) {
    case "png": return "png";
    case "jpg":
    case "jpeg": return "jpeg";
    case "txt":
    case "md":
    case "py": case "rs": case "ts": case "tsx": case "js": case "jsx":
    case "json": case "toml": case "yaml": case "yml": case "css": case "html":
    case "csv": case "sql": case "sh": case "c": case "cpp": case "h": case "java":
      return "txt";
    case "docx": case "wav": case "mp3": case "ogg": case "flac": case "mp4": case "webm":
      return suffix;
    case "pdf": return "pdf";
  }
}

export const attachmentAccept = ".png,.jpg,.jpeg,.txt,.md,.pdf,.docx,.py,.rs,.ts,.tsx,.js,.jsx,.json,.toml,.yaml,.yml,.css,.html,.csv,.sql,.sh,.c,.cpp,.h,.java,.wav,.mp3,.ogg,.flac,.mp4,.webm";
export async function inspectAttachment(file: File) {
  const kind = attachmentKind(file.name);
  if (!kind) throw new Error("Formato não suportado. Selecione imagem, documento, código, áudio ou vídeo da lista.");
  if (!Number.isSafeInteger(file.size) || file.size < 1 || file.size > attachmentLimit(kind)) throw new Error("O arquivo deve ter entre 1 byte e "+attachmentLimit(kind)/(1024*1024)+" MiB.");
  let dimensions: string | undefined;
  if (kind === "png") {
    const { width, height } = pngDimensions(new Uint8Array(await file.slice(0, 24).arrayBuffer()));
    if (width > 2048 || height > 2048) throw new Error("A imagem excede 2048 × 2048 px.");
    dimensions = `${width} × ${height} px`;
  } else if (kind === "jpeg") {
    const {width,height} = jpegDimensions(new Uint8Array(await file.slice(0,jpegHeaderLimit).arrayBuffer()));
    const end = new Uint8Array(await file.slice(-2).arrayBuffer());
    if (end.length !== 2 || end[0] !== 255 || end[1] !== 217) throw new Error("JPEG incompleto ou inválido.");
    dimensions = `${width} × ${height} px`;
  }
  return { attachment: { file, kind }, dimensions };
}

export async function encodeAttachment({ file, kind }: Attachment) {
  if (!Number.isSafeInteger(file.size) || file.size < 1 || file.size > attachmentLimit(kind)) throw new Error("Tamanho de arquivo inválido.");
  const data = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Não foi possível ler o arquivo."));
    reader.onload = () => {
      const value = reader.result;
      if (typeof value !== "string" || !value.includes(";base64,")) {
        reject(new Error("Não foi possível preparar o arquivo."));
        return;
      }
      resolve(value.split(";base64,", 2)[1]);
    };
    reader.readAsDataURL(file);
  });
  return { kind, data };
}
