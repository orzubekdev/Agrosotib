export type NotificationType =
  | "ORDER_CREATED"
  | "ORDER_CONFIRMED"
  | "ORDER_CANCELLED"
  | "ORDER_READY"
  | "ORDER_COMPLETED"
  | "NEW_ORDER"
  | "FARMER_ACCEPTED"
  | "DRIVER_SEARCHING"
  | "DRIVER_ASSIGNED"
  | "DRIVER_ARRIVED"
  | "ORDER_PICKED_UP"
  | "ORDER_IN_TRANSIT"
  | "ORDER_DELIVERED"
  | "PAYMENT_COMPLETED"
  | "PAYMENT_SUCCESS"
  | "PAYMENT_FAILED"
  | "NEW_DRIVER_JOB"
  | "JOB_CANCELLED"
  | "JOB_UPDATED"
  | "DELIVERY_REMINDER"
  | "DELIVERY_DELAY_WARNING"
  | "PRODUCT_BACK_IN_STOCK"
  | "NEW_CHAT_MESSAGE"
  | "NO_DRIVER_AVAILABLE"
  | "SECURITY_ALERT"
  | "SYSTEM_ANNOUNCEMENT"
  | "SUPPORT_REPLY";

export interface NotificationRead {
  id: string;
  type: NotificationType;
  title: string;
  body: string;
  data: Record<string, unknown> | null;
  is_read: boolean;
  created_at: string;
  read_at: string | null;
}

export interface NotificationPreferenceRead {
  in_app: boolean;
  push: boolean;
  sms: boolean;
  email: boolean;
  telegram: boolean;
}

export interface NotificationPreferenceUpdate {
  in_app?: boolean;
  push?: boolean;
  sms?: boolean;
  email?: boolean;
  telegram?: boolean;
}

export interface NotificationTypePreferenceRead {
  notification_type: NotificationType;
  in_app_enabled: boolean | null;
  push_enabled: boolean | null;
  email_enabled: boolean | null;
  sms_enabled: boolean | null;
}

export interface NotificationTypePreferenceUpdate {
  in_app_enabled?: boolean | null;
  push_enabled?: boolean | null;
  email_enabled?: boolean | null;
  sms_enabled?: boolean | null;
}

// A user cannot fully silence these (spec §31) — the preferences UI should
// disable the toggle rather than let the request 400.
export const CRITICAL_NOTIFICATION_TYPES: NotificationType[] = [
  "PAYMENT_SUCCESS",
  "PAYMENT_FAILED",
  "SECURITY_ALERT",
];

export const NOTIFICATION_TYPE_LABELS: Partial<
  Record<NotificationType, string>
> = {
  ORDER_CREATED: "Buyurtma yaratildi",
  ORDER_CONFIRMED: "Buyurtma tasdiqlandi",
  ORDER_CANCELLED: "Buyurtma bekor qilindi",
  ORDER_READY: "Buyurtma tayyor",
  ORDER_COMPLETED: "Buyurtma yakunlandi",
  NEW_ORDER: "Yangi buyurtma",
  FARMER_ACCEPTED: "Sotuvchi qabul qildi",
  DRIVER_SEARCHING: "Haydovchi qidirilmoqda",
  DRIVER_ASSIGNED: "Haydovchi tayinlandi",
  DRIVER_ARRIVED: "Haydovchi yetib keldi",
  ORDER_PICKED_UP: "Yuk olindi",
  ORDER_IN_TRANSIT: "Yo'lda",
  ORDER_DELIVERED: "Yetkazildi",
  PAYMENT_SUCCESS: "To'lov qabul qilindi",
  PAYMENT_FAILED: "To'lov amalga oshmadi",
  NEW_DRIVER_JOB: "Yangi buyurtma taklifi",
  DELIVERY_REMINDER: "Eslatma",
  PRODUCT_BACK_IN_STOCK: "Mahsulot qayta sotuvda",
  NEW_CHAT_MESSAGE: "Yangi xabar",
  NO_DRIVER_AVAILABLE: "Haydovchi topilmadi",
  SECURITY_ALERT: "Xavfsizlik ogohlantirishi",
  SYSTEM_ANNOUNCEMENT: "E'lon",
  SUPPORT_REPLY: "Qo'llab-quvvatlash javobi",
};

// Subset shown on /settings/notifications — the full ~35-value enum would
// overwhelm the page; these are the ones a buyer/farmer/driver actually
// cares to individually toggle.
export const PREFERENCE_TOGGLEABLE_TYPES: NotificationType[] = [
  "NEW_CHAT_MESSAGE",
  "NEW_ORDER",
  "DRIVER_ASSIGNED",
  "ORDER_DELIVERED",
  "PAYMENT_SUCCESS",
  "PAYMENT_FAILED",
  "SUPPORT_REPLY",
  "SYSTEM_ANNOUNCEMENT",
  "SECURITY_ALERT",
  "PRODUCT_BACK_IN_STOCK",
];
