"""
eti_core/loader.py — Load STIX2 threat-actor bundles into Neo4j.

ETI-Core data (threat actors, techniques) is NOT tenant-scoped — it is
shared reference data for all tenants.  Uses the async driver directly
(not TenantSession).

Handles two STIX2 shapes:
  1. The project's own simplified sample format (type: "threat-actor",
     flat technique_id/tactic fields) — used by financial.json and
     state_affiliated.json.
  2. Real-world STIX2 2.1 data as published by MITRE ATT&CK
     (github.com/mitre-attack/attack-stix-data): groups are
     type "intrusion-set", and attack-pattern objects carry their real
     MITRE technique ID (e.g. "T1566.001") nested inside
     external_references (source_name == "mitre-attack"), and their
     tactic nested inside kill_chain_phases, not as flat fields.
"""
import asyncio
import json
import os
from graph.connection import get_driver

ACTORS_DIR = os.path.join(os.path.dirname(__file__), "actors")

GROUP_TYPES = {"threat-actor", "intrusion-set"}


def _mitre_external_id(obj: dict) -> str | None:
    """Pull the real MITRE ID (e.g. 'T1566.001' or 'G0007') out of external_references,
    if present. Real MITRE STIX2 data nests this; the project's own sample files don't
    have external_references at all, so this returns None for them."""
    for ref in obj.get("external_references", []) or []:
        if ref.get("source_name") == "mitre-attack" and ref.get("external_id"):
            return ref["external_id"]
    return None


def _tactic_from_kill_chain(obj: dict) -> str:
    """Real STIX2 attack-pattern objects carry their tactic(s) in kill_chain_phases,
    e.g. [{"kill_chain_name": "mitre-attack", "phase_name": "initial-access"}].
    The project's own sample files instead use a flat `tactic` field."""
    if obj.get("tactic"):
        return obj["tactic"]
    phases = obj.get("kill_chain_phases") or []
    for phase in phases:
        if phase.get("kill_chain_name") == "mitre-attack" and phase.get("phase_name"):
            return phase["phase_name"]
    return "unknown"


def _actor_id(obj: dict) -> str:
    """Prefer the real MITRE group ID (e.g. 'G0007') when present, so re-loading the
    same real-world group from a different file merges onto the same node instead of
    duplicating it under its raw STIX uuid. Falls back to the sample files' own id."""
    return _mitre_external_id(obj) or obj["id"]


def _technique_id(obj: dict) -> str:
    """Prefer the real MITRE technique ID (e.g. 'T1566.001'). Falls back to the
    sample files' own flat technique_id field, then the raw STIX uuid as a last resort
    (so nothing is silently dropped even if a future bundle has neither)."""
    return _mitre_external_id(obj) or obj.get("technique_id") or obj["id"]


async def load_bundle(session, bundle: dict):
    """Load a single STIX2 bundle into Neo4j via the given async session."""
    objects = bundle.get("objects", [])
    by_id = {obj["id"]: obj for obj in objects}

    loaded_actors = 0
    loaded_techniques = 0
    loaded_rels = 0
    skipped_revoked = 0

    for obj in objects:
        t = obj.get("type")

        # Real MITRE data marks superseded/renamed groups and techniques as
        # revoked or deprecated — skip those so we don't load dead entries.
        if obj.get("revoked") or obj.get("x_mitre_deprecated"):
            skipped_revoked += 1
            continue

        if t in GROUP_TYPES:
            actor_id = _actor_id(obj)
            await session.run("""
                MERGE (a:ThreatActor {actor_id: $id})
                SET a.name = $name,
                    a.description = $description,
                    a.sophistication = $sophistication,
                    a.motivation = $motivation,
                    a.resource_level = $resource_level
            """, {
                "id": actor_id,
                "name": obj.get("name", actor_id),
                "description": obj.get("description", ""),
                "sophistication": obj.get("sophistication", "unknown"),
                "motivation": obj.get("primary_motivation", "unknown"),
                "resource_level": obj.get("resource_level", "unknown"),
            })
            loaded_actors += 1

            for sector in obj.get("sectors", []):
                await session.run("""
                    MERGE (s:Sector {name: $sector})
                    WITH s
                    MATCH (a:ThreatActor {actor_id: $actor_id})
                    MERGE (a)-[:TARGETS]->(s)
                """, {"sector": sector, "actor_id": actor_id})

        elif t == "attack-pattern":
            tid = _technique_id(obj)
            await session.run("""
                MERGE (t:Technique {technique_id: $tid})
                SET t.name = $name,
                    t.tactic = $tactic,
                    t.description = $description
            """, {
                "tid": tid,
                "name": obj.get("name", tid),
                "tactic": _tactic_from_kill_chain(obj),
                "description": obj.get("description", ""),
            })
            loaded_techniques += 1

        elif t == "relationship" and obj.get("relationship_type") == "uses":
            src = by_id.get(obj.get("source_ref"), {})
            tgt = by_id.get(obj.get("target_ref"), {})
            if src.get("type") in GROUP_TYPES and tgt.get("type") == "attack-pattern":
                await session.run("""
                    MATCH (a:ThreatActor {actor_id: $actor_id})
                    MATCH (t:Technique {technique_id: $tid})
                    MERGE (a)-[:USES]->(t)
                """, {
                    "actor_id": _actor_id(src),
                    "tid": _technique_id(tgt),
                })
                loaded_rels += 1

    return {
        "actors": loaded_actors,
        "techniques": loaded_techniques,
        "relationships": loaded_rels,
        "skipped_revoked": skipped_revoked,
    }


async def load_all():
    """Load all STIX2 bundles from the actors directory into Neo4j."""
    driver = get_driver()
    totals = {"actors": 0, "techniques": 0, "relationships": 0, "skipped_revoked": 0}
    async with driver.session() as session:
        for fname in os.listdir(ACTORS_DIR):
            if not fname.endswith(".json"):
                continue
            fpath = os.path.join(ACTORS_DIR, fname)
            with open(fpath) as f:
                bundle = json.load(f)
            print(f"Loading {fname}...")
            stats = await load_bundle(session, bundle)
            print(f"  Done. actors={stats['actors']} techniques={stats['techniques']} "
                  f"relationships={stats['relationships']} skipped_revoked={stats['skipped_revoked']}")
            for k in totals:
                totals[k] += stats[k]
    print(f"\nETI-Core loaded. Totals: actors={totals['actors']} techniques={totals['techniques']} "
          f"relationships={totals['relationships']} skipped_revoked={totals['skipped_revoked']}")


if __name__ == "__main__":
    asyncio.run(load_all())
