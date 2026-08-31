export type UserRole = "FARMER" | "BUYER" | "DRIVER" | "ADMIN";

export interface UserSummary {
  id: string;
  phone: string;
  role: UserRole | null;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserSummary;
  is_new_user?: boolean | null;
}

export interface MeResponse {
  id: string;
  phone: string;
  full_name: string | null;
  role: UserRole | null;
  is_verified: boolean;
  is_active: boolean;
  created_at: string;
}
