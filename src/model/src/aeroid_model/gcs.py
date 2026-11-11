"""Small Google Cloud Storage and Secret Manager helpers.

Lets the training and evaluation scripts accept gs:// URIs wherever they accept a
local path. A gs:// input is copied to local disk first (training reads every image
many times, and local disk is far faster than a mounted bucket); outputs are written
locally and uploaded when done. Credentials come from the environment: Application
Default Credentials on a laptop, the job's service account on Vertex AI.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WORKERS = 32


def is_gcs(path) -> bool:
    return str(path).startswith("gs://")


def split_uri(uri: str) -> tuple[str, str]:
    """'gs://bucket/some/prefix/' -> ('bucket', 'some/prefix')."""
    if not is_gcs(uri):
        raise ValueError(f"not a gs:// URI: {uri}")
    bucket, _, prefix = uri[len("gs://"):].partition("/")
    return bucket, prefix.strip("/")


def _client():
    from google.cloud import storage
    return storage.Client()


def download_prefix(uri: str, dest: Path, skip_existing: bool = True) -> Path:
    """Copy every object under `uri` into `dest`, preserving the relative layout."""
    bucket_name, prefix = split_uri(uri)
    bucket = _client().bucket(bucket_name)
    blobs = [b for b in bucket.list_blobs(prefix=prefix + "/" if prefix else None)
             if not b.name.endswith("/")]
    if not blobs:
        raise FileNotFoundError(f"nothing found under {uri}")

    def fetch(blob):
        relative = blob.name[len(prefix):].lstrip("/") if prefix else blob.name
        target = dest / relative
        if skip_existing and target.is_file() and target.stat().st_size == blob.size:
            return 0
        target.parent.mkdir(parents=True, exist_ok=True)
        blob.download_to_filename(target)
        return 1

    with ThreadPoolExecutor(WORKERS) as pool:
        copied = sum(pool.map(fetch, blobs))
    print(f"gcs: {len(blobs)} objects under {uri}, {copied} downloaded to {dest}")
    return dest


def download_file(uri: str, dest: Path) -> Path:
    bucket_name, name = split_uri(uri)
    dest.parent.mkdir(parents=True, exist_ok=True)
    _client().bucket(bucket_name).blob(name).download_to_filename(dest)
    return dest


def upload_file(src: Path, uri: str) -> None:
    bucket_name, name = split_uri(uri)
    _client().bucket(bucket_name).blob(name).upload_from_filename(src)


def upload_dir(src: Path, uri: str) -> None:
    """Upload every file under `src` to `uri`, preserving the relative layout."""
    bucket_name, prefix = split_uri(uri)
    bucket = _client().bucket(bucket_name)
    files = [p for p in src.rglob("*") if p.is_file()]

    def push(path: Path):
        name = f"{prefix}/{path.relative_to(src).as_posix()}" if prefix else path.relative_to(src).as_posix()
        bucket.blob(name).upload_from_filename(path)

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(push, files))
    print(f"gcs: uploaded {len(files)} files from {src} to {uri}")


def resolve_secret(name: str) -> str:
    """Read the latest version of a Secret Manager secret.

    `name` is 'projects/<project>/secrets/<secret>' (a '/versions/...' suffix is
    accepted and used as is).
    """
    from google.cloud import secretmanager
    if "/versions/" not in name:
        name = f"{name}/versions/latest"
    client = secretmanager.SecretManagerServiceClient()
    return client.access_secret_version(name=name).payload.data.decode().strip()
