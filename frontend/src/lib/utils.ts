export function getNumberAtPath(payload: unknown, path: string): number {
  const value = path
    .split(".")
    .reduce<unknown>((current, key) => (current as Record<string, unknown> | undefined)?.[key], payload);
  return typeof value === "number" ? value : Number.NaN;
}

export function getValueAtPath<T = unknown>(payload: unknown, path: string): T | undefined {
  return path
    .split(".")
    .reduce<unknown>((current, key) => (current as Record<string, unknown> | undefined)?.[key], payload) as
    | T
    | undefined;
}

export function formatMetric(value?: number | null, digits = 4): string {
  return typeof value === "number" && Number.isFinite(value) ? value.toFixed(digits) : "n/a";
}

export function formatInteger(value?: number | null): string {
  return typeof value === "number" && Number.isFinite(value) ? String(Math.round(value)) : "n/a";
}

export function formatDate(iso?: string | null): string {
  if (!iso) {
    return "n/a";
  }
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}

export function flattenObjectValues<T>(payload: Record<string, T[]> | null | undefined): T[] {
  if (!payload) {
    return [];
  }
  return Object.values(payload).flat();
}

export function titleCase(value: string): string {
  return value
    .replace(/[-_]/g, " ")
    .replace(/\b\w/g, (match) => match.toUpperCase());
}
