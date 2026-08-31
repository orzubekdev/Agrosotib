export interface DailySalesPoint {
  date: string;
  orders: number;
  completed_orders: number;
  cancelled_orders: number;
  gmv: number;
}

export interface SalesAnalytics {
  points: DailySalesPoint[];
  total_orders: number;
  total_completed_orders: number;
  total_cancelled_orders: number;
  gmv: number;
  average_order_value: number;
  revenue: number;
}

export interface UserAnalytics {
  new_users: number;
  new_farmers: number;
  new_buyers: number;
  new_drivers: number;
  active_users: number;
  returning_buyers: number;
}

export interface DriverAnalytics {
  online_drivers: number;
  busy_drivers: number;
  offline_drivers: number;
  completed_deliveries: number;
  acceptance_rate: number | null;
  cancellation_rate: number | null;
  average_delivery_seconds: number | null;
  average_distance_km: number | null;
  average_earnings: number;
  driver_utilization_percent: number | null;
}

export interface TopFarmerItem {
  id: string;
  business_name: string;
  revenue: number;
}

export interface FarmerAnalytics {
  orders: number | null;
  revenue: number | null;
  average_order_value: number | null;
  average_rating: number | null;
  top_farmers: TopFarmerItem[];
}

export interface TopProductItem {
  id: string;
  name: string;
  quantity_sold: number;
  revenue: number;
}

export interface TopCategoryItem {
  category_id: string;
  revenue: number;
}

export interface ProductAnalytics {
  top_products_by_revenue: TopProductItem[];
  top_products_by_quantity: TopProductItem[];
  top_categories: TopCategoryItem[];
}

export interface LogisticsAnalytics {
  average_assignment_seconds: number | null;
  average_pickup_seconds: number | null;
  average_delivery_seconds: number | null;
  average_distance_km: number | null;
  driver_utilization_percent: number | null;
  delivery_success_rate: number | null;
  cancellation_rate: number | null;
}

export interface FunnelAnalytics {
  registered: number;
  became_buyer: number;
  order_created: number;
  payment_successful: number;
  order_completed: number;
  repeat_order: number;
  became_buyer_rate: number;
  order_created_rate: number;
  payment_successful_rate: number;
  order_completed_rate: number;
  repeat_order_rate: number;
}

export interface RetentionCohort {
  cohort_date: string;
  cohort_size: number;
  d1_retained: number;
  d7_retained: number;
  d30_retained: number;
  d1_rate: number | null;
  d7_rate: number | null;
  d30_rate: number | null;
}

// -- Phase 15: Analytics, BI & Business Intelligence ---------------------

export interface PeriodComparison {
  current: number;
  previous: number;
  change_percent: number | null;
}

export interface OverviewAnalytics {
  gmv: PeriodComparison;
  revenue: PeriodComparison;
  orders: PeriodComparison;
  completed_orders: PeriodComparison;
  cancelled_orders: PeriodComparison;
  active_drivers: number;
  active_farmers: number;
  active_buyers: number;
}

export interface DriverLeaderboardItem {
  driver_id: string;
  full_name: string;
  completed_deliveries: number;
  earnings: number;
  rating: number;
  acceptance_rate: number | null;
}

export interface RegionAnalyticsItem {
  region_id: string;
  name: string;
  orders: number;
  gmv: number;
  revenue: number;
  deliveries_count: number;
  drivers_count: number;
  farmers_count: number;
}

export interface DemandSupplyItem {
  region_id: string;
  name: string;
  demand: number;
  supply: number;
  gap: number;
}

export interface DispatchAnalytics {
  average_search_seconds: number | null;
  average_offer_count: number | null;
  average_acceptance_seconds: number | null;
  average_assignment_seconds: number | null;
  no_driver_rate: number | null;
}

export interface PriceDistribution {
  minimum: number | null;
  average: number | null;
  median: number | null;
  maximum: number | null;
}

export interface BucketItem {
  label: string;
  count: number;
}

export interface PeakHourItem {
  hour: number;
  orders: number;
  deliveries: number;
  drivers_online: number;
}

export interface PeakDayItem {
  day_of_week: number;
  orders: number;
}

export interface MonthlyCohort {
  cohort_month: string;
  cohort_size: number;
  retention_by_month: number[];
}

export interface ProductConversionItem {
  product_id: string;
  name: string;
  views: number;
  orders: number;
  conversion_rate: number | null;
}

export interface ProductRanking {
  top_selling: TopProductItem[];
  most_viewed: ProductConversionItem[];
  low_conversion: ProductConversionItem[];
  high_revenue: TopProductItem[];
}

export interface HeatmapCell {
  latitude: number;
  longitude: number;
  count: number;
}

export interface DriverSupplyPoint {
  driver_id: string;
  latitude: number;
  longitude: number;
}

export interface MetricDefinition {
  id: string;
  metric_name: string;
  description: string;
  formula: string;
  source: string;
  owner: string;
}

export const DAY_OF_WEEK_LABELS: Record<number, string> = {
  1: "Dush",
  2: "Sesh",
  3: "Chor",
  4: "Pay",
  5: "Jum",
  6: "Shan",
  7: "Yak",
};
