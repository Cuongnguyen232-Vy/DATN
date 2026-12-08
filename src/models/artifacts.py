"""Model/scaler provenance checks shared by training and inference."""
import hashlib

FEATURE_SPEC_VERSION = 'vquant_stationary_24_v1'


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()
