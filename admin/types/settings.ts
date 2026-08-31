export type SettingValueType =
  | "STRING"
  | "INTEGER"
  | "DECIMAL"
  | "BOOLEAN"
  | "JSON";

export interface PlatformSettingRead {
  key: string;
  value: string;
  type: SettingValueType;
  description: string | null;
  updated_at: string;
}

export interface FeatureFlagRead {
  key: string;
  name: string;
  is_enabled: boolean;
  description: string | null;
  updated_at: string;
}
