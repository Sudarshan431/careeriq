import { client } from "./client";

export type AccountProfile = Record<string, string | number | boolean | null> & {
  id: string;
  email: string;
  role: "CANDIDATE" | "RECRUITER" | "ADMIN";
  full_name: string | null;
};

export const accountApi = {
  get: () => client.get<AccountProfile>("/api/v1/account/profile").then((r) => r.data),
  update: (changes: Record<string, string | number | null>) => client.patch<AccountProfile>("/api/v1/account/profile", changes).then((r) => r.data),
  exportData: () => client.get("/api/v1/account/export").then((r) => r.data),
  deleteAccount: (password: string, confirm: string) => client.post("/api/v1/account/delete", { password, confirm }),
};
