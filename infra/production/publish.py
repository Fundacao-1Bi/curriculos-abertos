"""Package a committed release, preserve its inputs in S3, and deploy through SSM."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def run(*args, **kwargs):
    return subprocess.check_output(args, cwd=ROOT, text=True, **kwargs).strip()


def aws(*args, **kwargs):
    return run("aws", "--no-cli-pager", "--output", "json", *args, **kwargs)


def digest(path):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def upload(bucket, key, path):
    checksum = digest(path)
    encoded = base64.b64encode(bytes.fromhex(checksum)).decode()
    try:
        aws("s3api", "put-object", "--bucket", bucket, "--key", key, "--body", str(path),
            "--if-none-match", "*", "--checksum-sha256", encoded,
            "--metadata", "sha256=" + checksum, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as error:
        if "PreconditionFailed" not in error.stderr:
            raise RuntimeError(error.stderr.strip()) from error
    saved = json.loads(aws("s3api", "head-object", "--bucket", bucket, "--key", key,
                           "--checksum-mode", "ENABLED"))
    if saved.get("ChecksumSHA256") != encoded or saved["ContentLength"] != path.stat().st_size:
        raise ValueError(f"Release key already contains different bytes: {key}")
    return checksum


def remote_command(sha, bucket, domain, code_digest, catalog_digest):
    # AWS-RunShellScript invokes /bin/sh. The release preparation uses bash.
    return f"""bash -se <<'CURRICULOS_PUBLISH'
set -euo pipefail
umask 022
cloud-init status --wait
systemctl is-active --quiet docker
sha={shlex.quote(sha)}
bucket={shlex.quote(bucket)}
domain={shlex.quote(domain)}
code_sha={shlex.quote(code_digest)}
catalog_sha={shlex.quote(catalog_digest)}
base=/opt/curriculos/releases
release="$base/$sha"
install -d -m 755 "$base"
exec 8>"$base/.publish.lock"
flock -w 600 8
stamp=$(printf '%s %s' "$code_sha" "$catalog_sha")
if [[ -d "$release" ]]; then
  [[ "$(cat "$release/.package-sha256")" == "$stamp" ]]
else
  stage=$(mktemp -d "$base/.stage-$sha-XXXXXXXX")
  trap 'rm -rf -- "$stage"' EXIT
  for name in code catalog; do
    aws s3api get-object --bucket "$bucket" --key "releases/$sha/$name.tar.gz" "$stage/$name.tar.gz" >/dev/null
    checksum="$catalog_sha"
    if [[ "$name" == code ]]; then checksum="$code_sha"; fi
    printf '%s  %s\n' "$checksum" "$stage/$name.tar.gz" | sha256sum --check --status
    install -d -m 755 "$stage/$name"
    tar --extract --gzip --no-same-owner --file "$stage/$name.tar.gz" --directory "$stage/$name"
    rm -- "$stage/$name.tar.gz"
  done
  test -f "$stage/code/infra/production/host-deploy.sh"
  test -f "$stage/catalog/data/bundles/latest.json"
  printf '%s\n' "$stamp" > "$stage/.package-sha256"
  chmod 755 "$stage"
  mv -T "$stage" "$release"
  trap - EXIT
fi
bash "$release/code/infra/production/host-deploy.sh" "$release/code" "$release/catalog" "$sha" "$domain" "$bucket"
CURRICULOS_PUBLISH"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("sha", "bucket", "domain", "instance-id"):
        parser.add_argument("--" + flag, required=True)
    for flag in ("runtime", "inputs"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch("[a-f0-9]{40}", args.sha) or run("git", "rev-parse", args.sha + "^{commit}") != args.sha:
        parser.error("--sha must identify a committed revision by its full hash")
    if not re.fullmatch(r"(?:i-[a-f0-9]{8,17}|mi-[a-f0-9]{17})", args.instance_id):
        parser.error("Invalid instance ID")
    if not all(re.fullmatch(r"[a-z0-9][a-z0-9.-]+[a-z0-9]", s) for s in (args.bucket, args.domain)):
        parser.error("Invalid bucket or domain")
    # Resolve paths relative to the operator's cwd before running subprocesses from ROOT.
    runtime, inputs = args.runtime.resolve(strict=True), args.inputs.resolve(strict=True)
    pointer_path = "data/bundles/latest.json"
    expected = json.loads(run("git", "show", f"{args.sha}:{pointer_path}"))
    with tarfile.open(runtime, "r:gz") as archive:
        if json.load(archive.extractfile(pointer_path)) != expected:
            parser.error("The runtime package differs from the publication pinned in Git")
    for name in ("host-deploy.sh", "host-backup.sh", "compose.host.yaml", "Caddyfile"):
        run("git", "cat-file", "-e", f"{args.sha}:infra/production/{name}")
    prefix = f"releases/{args.sha}/"
    with tempfile.TemporaryDirectory(prefix="curriculos-release-") as tmp:
        code = Path(tmp) / "code.tar.gz"
        run("git", "archive", "--format=tar.gz", "-o", str(code), args.sha, ".",
            ":(exclude)docs/evidence", ":(exclude)data/bundles")
        files = {name: upload(args.bucket, prefix + name, path) for name, path in (
            ("code.tar.gz", code), ("catalog.tar.gz", runtime), ("inputs.tar.gz", inputs))}
        receipt = Path(tmp) / "release.json"
        receipt.write_text(json.dumps({"git_sha": args.sha, "publication": expected["id"],
                                       "manifest_sha256": expected["sha256"], "files": files},
                                      indent=2, sort_keys=True) + "\n")
        upload(args.bucket, prefix + receipt.name, receipt)
    command = remote_command(args.sha, args.bucket, args.domain, files["code.tar.gz"], files["catalog.tar.gz"])
    result = json.loads(aws("ssm", "send-command", "--instance-ids", args.instance_id,
                            "--document-name", "AWS-RunShellScript", "--timeout-seconds", "3600",
                            "--parameters", json.dumps({"commands": [command], "executionTimeout": ["7200"]}),
                            "--comment", f"Curriculos Abertos release {args.sha}"))
    print(json.dumps({"command_id": result["Command"]["CommandId"], "instance_id": args.instance_id,
                      "publication": expected["id"], "git_sha": args.sha,
                      "s3_prefix": f"s3://{args.bucket}/{prefix}", "files": files}))


if __name__ == "__main__":
    main()
