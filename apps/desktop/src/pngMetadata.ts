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
