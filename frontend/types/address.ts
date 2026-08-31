export interface Address {
  id: string;
  user_id: string | null;
  title: string | null;
  address_line: string;
  city: string | null;
  district: string | null;
  latitude: number;
  longitude: number;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}
