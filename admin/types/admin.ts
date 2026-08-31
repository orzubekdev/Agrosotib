import type { UserAccountStatus, UserRole, VerificationStatus } from "./common";

export type AdminRoleName =
  | "SUPER_ADMIN"
  | "ADMIN"
  | "MODERATOR"
  | "FINANCE_MANAGER"
  | "LOGISTICS_MANAGER"
  | "SUPPORT_MANAGER";

export const ADMIN_ROLE_LABELS: Record<AdminRoleName, string> = {
  SUPER_ADMIN: "Super Admin",
  ADMIN: "Admin",
  MODERATOR: "Moderator",
  FINANCE_MANAGER: "Moliya menejeri",
  LOGISTICS_MANAGER: "Logistika menejeri",
  SUPPORT_MANAGER: "Qo'llab-quvvatlash menejeri",
};

export interface AdminUserSummary {
  id: string;
  email: string;
  full_name: string | null;
  role: AdminRoleName;
  permissions: string[] | null;
}

export interface AdminTokenResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  admin_user: AdminUserSummary;
}

export interface AdminMeResponse {
  id: string | null;
  email: string | null;
  full_name: string | null;
  role: AdminRoleName | null;
  permissions: string[] | null;
  is_legacy: boolean;
}

export interface AdminDashboard {
  total_users: number;
  total_farmers: number;
  total_buyers: number;
  total_drivers: number;
  today_orders: number;
  today_deliveries: number;
  today_gmv: number;
  today_revenue: number;
  active_drivers: number;
  active_deliveries: number;
  pending_orders: number;
  pending_payments: number;
  pending_refunds: number;
  pending_payouts: number;
}

export interface AdminUserRead {
  id: string;
  phone: string;
  full_name: string | null;
  role: UserRole | null;
  is_active: boolean;
  is_verified: boolean;
  status: UserAccountStatus;
  status_reason: string | null;
  created_at: string;
}

export interface AdminUserDetail extends AdminUserRead {
  orders_count: number;
  payments_count: number;
  ratings_count: number;
  average_rating: number | null;
}

export interface SearchResult {
  users: {
    id: string;
    full_name: string | null;
    phone: string;
    role: UserRole | null;
  }[];
  orders: { id: string; order_number: string; status: string }[];
  products: { id: string; name: string; slug: string }[];
  farmers: { id: string; business_name: string }[];
  drivers: { id: string; full_name: string | null; phone: string }[];
  payments: {
    id: string;
    provider_transaction_id: string | null;
    amount: number;
    status: string;
  }[];
}

export interface AuditLogRead {
  id: string;
  admin_id: string | null;
  performed_by_user_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  old_value: Record<string, unknown> | null;
  new_value: Record<string, unknown> | null;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
}

export type { VerificationStatus };
