"""Lekki research-twin extension (R1 onwards). Reads the V1 catalogue read-only; never writes into it.

Modules: ingest (read + validate V1 STAC Items), timeutil (UTC/WAT), exposure (vector overlap and
denominators), records (run directory, manifest, metrics), forcing (rain arithmetic).
"""
SCHEMA_VERSION = "twin-1.0.0"
