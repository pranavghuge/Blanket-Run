"""Publish web/ on AWS Amplify Hosting by manual deployment (no GitHub OAuth needed).

Run after infra/deploy.py. Writes web/config.js into the uploaded bundle only (the file in git is untouched),
then narrows the Function URL CORS to the Amplify origin.

Usage:  py infra/deploy_web.py
"""
import io
import json
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from infra.deploy import FUNCTION, say  # noqa: E402

APP_NAME = "blanket-run"
BRANCH = "main"


def bundle(function_url):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((ROOT / "web").iterdir()):
            if path.is_file() and path.name != "config.js":
                archive.write(path, path.name)
        archive.writestr("config.js", f"window.BLANKET_API = {json.dumps(function_url)};\n")
    return buffer.getvalue()


def ensure_app(amplify):
    for app in amplify.list_apps().get("apps", []):
        if app["name"] == APP_NAME:
            return app
    return amplify.create_app(name=APP_NAME, description="Blanket Run static frontend")["app"]


def publish(region, function_url):
    session = boto3.session.Session(region_name=region)
    amplify = session.client("amplify")
    app = ensure_app(amplify)
    app_id = app["appId"]
    try:
        amplify.create_branch(appId=app_id, branchName=BRANCH)
    except amplify.exceptions.BadRequestException:
        pass  # branch exists
    deployment = amplify.create_deployment(appId=app_id, branchName=BRANCH)
    request = urllib.request.Request(deployment["zipUploadUrl"], data=bundle(function_url), method="PUT",
                                     headers={"Content-Type": "application/zip"})
    with urllib.request.urlopen(request, timeout=60) as resp:  # noqa: S310 (URL issued by Amplify)
        if resp.status >= 300:
            raise RuntimeError(f"upload failed: {resp.status}")
    job = amplify.start_deployment(appId=app_id, branchName=BRANCH, jobId=deployment["jobId"])["jobSummary"]["jobId"]
    for _ in range(60):
        status = amplify.get_job(appId=app_id, branchName=BRANCH, jobId=job)["job"]["summary"]["status"]
        if status in ("SUCCEED", "FAILED", "CANCELLED"):
            break
        time.sleep(3)
    if status != "SUCCEED":
        raise RuntimeError(f"Amplify deployment ended as {status}")
    return f"https://{BRANCH}.{app['defaultDomain']}"


def main():
    outputs_path = ROOT / ".deploy" / "outputs.json"
    outputs = json.loads(outputs_path.read_text())
    site = publish(outputs["region"], outputs["functionUrl"])
    lam = boto3.session.Session(region_name=outputs["region"]).client("lambda")
    lam.update_function_url_config(
        FunctionName=FUNCTION, AuthType="NONE",
        Cors={"AllowOrigins": [site], "AllowMethods": ["POST"], "AllowHeaders": ["content-type"], "MaxAge": 600})
    outputs["siteUrl"] = site
    outputs_path.write_text(json.dumps(outputs, indent=2))
    say(f"Site: {site}\nCORS now allows only that origin.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
