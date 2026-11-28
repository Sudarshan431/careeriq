import { client } from "./client";
import type { LoginRequest, RegisterRequest, TokenResponse, UserResponse } from "../types/auth";

export const authApi = {
  register: (payload: RegisterRequest) => client.post<UserResponse>("/api/v1/auth/register", payload).then((r) => r.data),
  login: (payload: LoginRequest) => client.post<TokenResponse>("/api/v1/auth/login", payload).then((r) => r.data),
  me: () => client.get<UserResponse>("/api/v1/auth/me").then((r) => r.data),
  logout: (refreshToken: string) => client.post("/api/v1/auth/logout", { refresh_token: refreshToken }),
  forgotPassword: (email: string) => client.post<{ message: string }>("/api/v1/auth/password/forgot", { email }).then((r) => r.data),
  resetPassword: (token: string, new_password: string) =>
    client.post<{ message: string }>("/api/v1/auth/password/reset", { token, new_password }).then((r) => r.data),
  changePassword: (current_password: string, new_password: string) =>
    client.post<{ message: string }>("/api/v1/auth/password/change", { current_password, new_password }).then((r) => r.data),
  verifyEmail: (token: string) => client.post<{ message: string }>("/api/v1/auth/email/verify", { token }).then((r) => r.data),
  resendVerification: (email: string) => client.post<{ message: string }>("/api/v1/auth/email/resend-public", { email }).then((r) => r.data),
};
