export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
}

export type UserRole = "FARMER" | "BUYER" | "DRIVER" | "ADMIN";
export type UserAccountStatus = "ACTIVE" | "BLOCKED" | "SUSPENDED";
export type VerificationStatus = "PENDING" | "APPROVED" | "REJECTED";

export const USER_ACCOUNT_STATUS_LABELS: Record<UserAccountStatus, string> = {
  ACTIVE: "Faol",
  BLOCKED: "Bloklangan",
  SUSPENDED: "To'xtatilgan",
};

export const VERIFICATION_STATUS_LABELS: Record<VerificationStatus, string> = {
  PENDING: "Kutilmoqda",
  APPROVED: "Tasdiqlangan",
  REJECTED: "Rad etilgan",
};

export const ROLE_LABELS: Record<UserRole, string> = {
  FARMER: "Fermer",
  BUYER: "Xaridor",
  DRIVER: "Haydovchi",
  ADMIN: "Admin",
};
