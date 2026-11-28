export type Role = "CANDIDATE" | "RECRUITER" | "ADMIN";

export interface RegisterRequest {
  email: string;
  password: string;
  role: "CANDIDATE" | "RECRUITER";
  full_name: string;
  phone?: string;
  // candidate
  location?: string;
  headline?: string;
  desired_role?: string;
  total_years_experience?: number;
  linkedin_url?: string;
  github_url?: string;
  // recruiter
  company_name?: string;
  designation?: string;
  company_website?: string;
  industry?: string;
  company_size?: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  refresh_token?: string | null;
}

export interface UserResponse {
  id: string;
  email: string;
  role: Role;
  is_active: boolean;
  full_name?: string | null;
  email_verified?: boolean;
}
