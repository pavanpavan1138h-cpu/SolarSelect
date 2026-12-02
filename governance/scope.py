"""Reject historical inputs outside the actual frozen training coordinates."""
import hashlib
import json
from pathlib import Path
from app.backend.core.errors import APIError

SOURCE = 'data/processed/unisolar/peer_cohort/train.csv'


def enforce_geography(root, rows):
    try:
        cfg = json.loads((Path(root) / 'configs/governance_scope.json').read_text())
        if cfg['source'] != SOURCE or hashlib.sha256((Path(root) / SOURCE).read_bytes()).hexdigest() != cfg['source_sha256']:
            raise ValueError('scope lineage mismatch')
        for features in rows:
            if not (cfg['lat_min'] <= features['lat'] <= cfg['lat_max'] and cfg['lon_min'] <= features['Lon'] <= cfg['lon_max']):
                raise APIError(409, 'UNSUPPORTED_GEOGRAPHY', 'Historical inference is limited to the recorded training-campus coordinates. Geographic generalization requires separate evaluation.')
    except APIError:
        raise
    except Exception:
        raise APIError(503, 'GOVERNANCE_SCOPE_UNAVAILABLE', 'Verified historical geographic scope is unavailable.') from None
