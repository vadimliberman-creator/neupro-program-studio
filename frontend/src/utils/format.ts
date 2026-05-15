/** Compact count formatting: 1234567 -> "1.23M", 4500 -> "4.5K". */
export const formatCount = (n: number, digits = 2): string => {
  if (n === 0) return '0';
  const abs = Math.abs(n);
  if (abs >= 1e9) return `${(n / 1e9).toFixed(digits)}B`;
  if (abs >= 1e6) return `${(n / 1e6).toFixed(digits)}M`;
  if (abs >= 1e3) return `${(n / 1e3).toFixed(digits)}K`;
  return `${n}`;
};

/** Byte formatting: 14680064 -> "14.0 MB". */
export const formatBytes = (n: number, digits = 1): string => {
  if (n === 0) return '0 B';
  const abs = Math.abs(n);
  if (abs >= 1024 ** 3) return `${(n / 1024 ** 3).toFixed(digits)} GB`;
  if (abs >= 1024 ** 2) return `${(n / 1024 ** 2).toFixed(digits)} MB`;
  if (abs >= 1024) return `${(n / 1024).toFixed(digits)} KB`;
  return `${n} B`;
};

/** Microsecond formatting: 1234.5 -> "1.23 ms", 12.3 -> "12.3 µs". */
export const formatMicros = (us: number, digits = 2): string => {
  if (us >= 1000) return `${(us / 1000).toFixed(digits)} ms`;
  return `${us.toFixed(digits)} µs`;
};

/** Shape array -> "1x3x224x224". */
export const formatShape = (shape: number[]): string =>
  shape && shape.length ? shape.join('x') : '—';

/** Trim a long ONNX node path to its tail: "/features/.../Conv" -> "…/Conv". */
export const shortName = (name: string, maxLen = 32): string => {
  if (name.length <= maxLen) return name;
  return `…${name.slice(-(maxLen - 1))}`;
};
