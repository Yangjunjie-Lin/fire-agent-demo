"""SQLite schema for the disposable metadata index."""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS assets (
  asset_id TEXT PRIMARY KEY,
  asset_type TEXT NOT NULL,
  resource_layer TEXT,
  title TEXT,
  review_status TEXT,
  source_path TEXT,
  source_id TEXT,
  parent_asset_id TEXT,
  language TEXT,
  jurisdiction TEXT,
  version TEXT,
  sha256 TEXT,
  content_fingerprint TEXT,
  formal_eligible INTEGER NOT NULL DEFAULT 0,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT,
  updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_assets_type ON assets(asset_type);
CREATE INDEX IF NOT EXISTS idx_assets_layer ON assets(resource_layer);
CREATE INDEX IF NOT EXISTS idx_assets_review ON assets(review_status);

CREATE TABLE IF NOT EXISTS relations (
  relation_id TEXT PRIMARY KEY,
  source_asset_id TEXT NOT NULL,
  relation_type TEXT NOT NULL,
  target_asset_id TEXT NOT NULL,
  confidence REAL,
  review_status TEXT,
  provenance_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT,
  FOREIGN KEY(source_asset_id) REFERENCES assets(asset_id) ON DELETE CASCADE,
  FOREIGN KEY(target_asset_id) REFERENCES assets(asset_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_relations_source ON relations(source_asset_id);
CREATE INDEX IF NOT EXISTS idx_relations_target ON relations(target_asset_id);
CREATE INDEX IF NOT EXISTS idx_relations_type ON relations(relation_type);

CREATE TABLE IF NOT EXISTS reviews (
  review_item_id TEXT PRIMARY KEY,
  candidate_id TEXT,
  source_id TEXT,
  status TEXT,
  reviewer TEXT,
  reviewed_at TEXT,
  review_notes TEXT,
  approved_for_ingestion INTEGER NOT NULL DEFAULT 0,
  stale_in_latest_run INTEGER NOT NULL DEFAULT 0,
  raw_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS bundles (
  bundle_id TEXT PRIMARY KEY,
  config_path TEXT,
  bundle_config_sha256 TEXT,
  resource_bundle_sha256 TEXT,
  actual_review_status TEXT,
  formal_resource_eligible INTEGER NOT NULL DEFAULT 0,
  allow_unreviewed_assets INTEGER NOT NULL DEFAULT 0,
  require_triples INTEGER NOT NULL DEFAULT 0,
  manifest_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS bundle_members (
  bundle_id TEXT NOT NULL,
  asset_id TEXT NOT NULL,
  member_type TEXT NOT NULL,
  PRIMARY KEY(bundle_id, asset_id, member_type),
  FOREIGN KEY(bundle_id) REFERENCES bundles(bundle_id) ON DELETE CASCADE,
  FOREIGN KEY(asset_id) REFERENCES assets(asset_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS quality_issues (
  issue_id TEXT PRIMARY KEY,
  issue_type TEXT NOT NULL,
  severity TEXT NOT NULL,
  asset_id TEXT,
  related_asset_id TEXT,
  message TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open',
  details_json TEXT NOT NULL DEFAULT '{}',
  detected_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_quality_severity ON quality_issues(severity);
CREATE INDEX IF NOT EXISTS idx_quality_asset ON quality_issues(asset_id);

CREATE TABLE IF NOT EXISTS experiments (
  run_id TEXT PRIMARY KEY,
  execution_class TEXT,
  status TEXT,
  bundle_id TEXT,
  resource_bundle_sha256 TEXT,
  runtime_config_sha256 TEXT,
  dataset_sha256 TEXT,
  method_id TEXT,
  output_path TEXT,
  manifest_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS index_builds (
  build_id TEXT PRIMARY KEY,
  schema_version TEXT NOT NULL,
  source_tree_sha TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT,
  status TEXT NOT NULL,
  asset_count INTEGER NOT NULL,
  relation_count INTEGER NOT NULL,
  quality_issue_count INTEGER NOT NULL,
  source_fingerprints_json TEXT NOT NULL DEFAULT '{}',
  warnings_json TEXT NOT NULL DEFAULT '[]'
  ,resource_admin_index_sha256 TEXT
  ,build_mode TEXT NOT NULL DEFAULT 'full_deterministic_rebuild'
  ,ephemeral_index INTEGER NOT NULL DEFAULT 0
  ,reusable_by_later_processes INTEGER NOT NULL DEFAULT 1
);
"""

DROP_SQL = """
DROP TABLE IF EXISTS bundle_members;
DROP TABLE IF EXISTS relations;
DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS bundles;
DROP TABLE IF EXISTS quality_issues;
DROP TABLE IF EXISTS experiments;
DROP TABLE IF EXISTS index_builds;
DROP TABLE IF EXISTS assets;
"""
