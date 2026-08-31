-- postgis/postgis image allaqachon PostGIS'ni yoqadi; bu yerda qo'shimcha
-- extensionlar (full-text/fuzzy search uchun) ro'yxatdan o'tkaziladi.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
