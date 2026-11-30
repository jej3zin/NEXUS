export const attachmentMaxBytes = 2 * 1024 * 1024;

export type Attachment = { file: File; kind: "png" | "jpeg" | "txt" | "pdf" };

export function attachmentKind(name: string): Attachment["kind"] | undefined {
  const suffix = name.split(".").pop()?.toLowerCase();
  switch (suffix) {
    case "png": return "png";
    case "jpg":
    case "jpeg": return "jpeg";
    case "txt":
    case "md": return "txt";
    case "pdf": return "pdf";
  }
}

export async function encodeAttachment({ file, kind }: Attachment) {
  if (file.size === 0 || file.size > attachmentMaxBytes) throw new Error("Tamanho de arquivo inválido.");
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
