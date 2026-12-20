"""Delete everything this project created. Run by a human AFTER judging, never automatically.

Usage:  py infra/teardown.py --yes [--table blanket-run] [--region ap-south-1]
"""
import argparse
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from infra.deploy import BASIC_EXECUTION, FUNCTION, ROLE_NAME, say  # noqa: E402


def attempt(label, call):
    try:
        call()
        say(f"deleted {label}")
    except ClientError as err:
        say(f"skipped {label}: {err.response['Error']['Code']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--yes", action="store_true", help="required: confirms you want to delete")
    parser.add_argument("--table", default="blanket-run")
    parser.add_argument("--region", default=None)
    args = parser.parse_args()
    if not args.yes:
        sys.exit("Refusing to delete without --yes")
    session = boto3.session.Session(region_name=args.region)
    amplify, lam = session.client("amplify"), session.client("lambda")
    for app in amplify.list_apps().get("apps", []):
        if app["name"] == "blanket-run":
            attempt("amplify app", lambda a=app: amplify.delete_app(appId=a["appId"]))
    attempt("function url", lambda: lam.delete_function_url_config(FunctionName=FUNCTION))
    attempt("lambda", lambda: lam.delete_function(FunctionName=FUNCTION))
    iam = session.client("iam")
    attempt("role policy", lambda: iam.delete_role_policy(RoleName=ROLE_NAME, PolicyName="blanket-run-table"))
    attempt("role attachment", lambda: iam.detach_role_policy(RoleName=ROLE_NAME, PolicyArn=BASIC_EXECUTION))
    attempt("role", lambda: iam.delete_role(RoleName=ROLE_NAME))
    attempt("table", lambda: session.client("dynamodb").delete_table(TableName=args.table))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
