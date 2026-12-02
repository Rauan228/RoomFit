import type { ProjectDocument, CatalogItem } from "@roomfit/core";
export interface User {
  id: string;
  name: string;
  email: string;
  role: string;
  preferences: Record<string, unknown>;
}
export interface Project {
  id: string;
  name: string;
  version: number;
  document: ProjectDocument;
  favorite: boolean;
  archived: boolean;
  deletedAt: string | null;
  updatedAt: string;
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
let csrf = "";
export async function uploadPhoto<T>(path: string, file: File): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method: "PUT",
    credentials: "same-origin",
    headers: { "Content-Type": file.type, "X-CSRF-Token": csrf },
    body: file,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new ApiError(
      response.status,
      data.detail || "Не удалось загрузить фото",
    );
  return data as T;
}
export async function request<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      ...(method !== "GET" ? { "X-CSRF-Token": csrf } : {}),
    },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new ApiError(
      response.status,
      typeof data.detail === "string"
        ? data.detail
        : "Проверь данные и попробуй ещё раз",
    );
  return data as T;
}
export async function bootstrap() {
  const result = await request<{
    user: User | null;
    csrf: string;
    passwordResetAvailable: boolean;
  }>("/auth/me");
  csrf = result.csrf;
  return result;
}
// the API returns rows in storage order: show rooms' main pieces first
const CATEGORY_ORDER = [
  "Диваны",
  "Кровати",
  "Кресла",
  "Столы",
  "Шкафы",
  "Кухня",
  "Ванная",
  "Техника",
  "Декор",
];
const rank = (category: string) => {
  const index = CATEGORY_ORDER.indexOf(category);
  return index < 0 ? CATEGORY_ORDER.length : index;
};
export const catalog = () =>
  request<CatalogItem[]>("/catalog").then((items) =>
    [...items].sort((a, b) => rank(a.category) - rank(b.category)),
  );
