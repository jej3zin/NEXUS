const signature = [137, 80, 78, 71, 13, 10, 26, 10];

export function pngDimensions(bytes: Uint8Array) {
  if (bytes.length < 24 || !signature.every((value, index) => bytes[index] === value)) {
    throw new Error("Cabeçalho PNG inválido.");
  }
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (view.getUint32(8) !== 13 || view.getUint32(12) !== 0x49484452) throw new Error("Cabeçalho PNG inválido.");
  const width = view.getUint32(16);
  const height = view.getUint32(20);
  if (!width || !height || width > 8192 || height > 8192 || width * height > 16_777_216) {
    throw new Error("A resolução excede o limite ou está inválida.");
  }
  return { width, height };
}

export const visionImageMaxBytes = 2 * 1024 * 1024;
export const visionImageMaxDimension = 2048;

export function fitsVisionImage(size: number, width: number, height: number) {
  return size <= visionImageMaxBytes && width <= visionImageMaxDimension && height <= visionImageMaxDimension;
}

export function encodePngAttachment(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    if (file.size > visionImageMaxBytes) {
      reject(new Error("O PNG excede 2 MiB."));
      return;
    }
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Não foi possível ler a imagem."));
    reader.onload = () => {
      const value = reader.result;
      if (typeof value !== "string" || !value.includes(";base64,")) {
        reject(new Error("Não foi possível preparar a imagem."));
        return;
      }
      resolve(value.split(";base64,", 2)[1]);
    };
    reader.readAsDataURL(file);
  });
}
