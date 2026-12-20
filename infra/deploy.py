"""Create or update the backend: DynamoDB table, IAM role, Lambda and its Function URL.

Idempotent: safe to re-run. Reads credentials and Region from your AWS CLI configuration.

Usage:  py infra/deploy.py [--table blanket-run] [--region ap-south-1]
Writes .deploy/outputs.json (gitignored) with the Function URL.
"""
import argparse
import io
import json
import sys
import time
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from infra.schema import table_spec  # noqa: E402

ROLE_NAME = "blanket-run-lambda"
FUNCTION = "blanket-run-api"
BASIC_EXECUTION = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
TRUST = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"},
                                                  "Action": "sts:AssumeRole"}]}


def say(message):
    sys.stdout.write(message + "\n")


def ensure_table(ddb, name):
    try:
        ddb.create_table(**table_spec(name))
        say(f"table {name}: creating")
    except ClientError as err:
        if err.response["Error"]["Code"] != "ResourceInUseException":
            raise
        say(f"table {name}: exists")
    ddb.get_waiter("table_exists").wait(TableName=name)
    try:
        ddb.update_time_to_live(TableName=name, TimeToLiveSpecification={"Enabled": True, "AttributeName": "ttl"})
    except ClientError as err:
        say(f"table {name}: TTL not changed ({err.response['Error']['Code']})")
    return ddb.describe_table(TableName=name)["Table"]["TableArn"]


def ensure_role(iam, table_arn):
    try:
        role = iam.create_role(RoleName=ROLE_NAME, AssumeRolePolicyDocument=json.dumps(TRUST),
                               Description="Blanket Run Lambda execution role")["Role"]
        say(f"role {ROLE_NAME}: created")
        fresh = True
    except ClientError as err:
        if err.response["Error"]["Code"] != "EntityAlreadyExists":
            raise
        role, fresh = iam.get_role(RoleName=ROLE_NAME)["Role"], False
        say(f"role {ROLE_NAME}: exists")
    iam.attach_role_policy(RoleName=ROLE_NAME, PolicyArn=BASIC_EXECUTION)
    policy = {"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow",
        "Action": ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:ConditionCheckItem",
                   "dynamodb:Query", "dynamodb:Scan"],
        "Resource": [table_arn, f"{table_arn}/index/*"],
    }]}
    iam.put_role_policy(RoleName=ROLE_NAME, PolicyName="blanket-run-table", PolicyDocument=json.dumps(policy))
    if fresh:
        time.sleep(10)  # new roles take a few seconds to become assumable
    return role["Arn"]


def package():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((ROOT / "backend").glob("*.py")):
            archive.write(path, f"backend/{path.name}")
    return buffer.getvalue()


def ensure_function(lam, role_arn, table, code):
    env = {"Variables": {"TABLE_NAME": table}}
    for attempt in range(6):
        try:
            lam.create_function(FunctionName=FUNCTION, Runtime="python3.12", Role=role_arn, Handler="backend.app.handler",
                                Code={"ZipFile": code}, Timeout=30, MemorySize=256, Environment=env,
                                Description="Blanket Run JSON action API")
            say(f"lambda {FUNCTION}: created")
            break
        except ClientError as err:
            kind = err.response["Error"]["Code"]
            if kind == "ResourceConflictException":
                lam.update_function_code(FunctionName=FUNCTION, ZipFile=code)
                lam.get_waiter("function_updated").wait(FunctionName=FUNCTION)
                lam.update_function_configuration(FunctionName=FUNCTION, Role=role_arn, Timeout=30, MemorySize=256,
                                                  Environment=env, Handler="backend.app.handler", Runtime="python3.12")
                say(f"lambda {FUNCTION}: updated")
                break
            if kind == "InvalidParameterValueException" and attempt < 5:
                time.sleep(5)  # the role is not assumable yet
                continue
            raise
    lam.get_waiter("function_active_v2").wait(FunctionName=FUNCTION)


def ensure_url(lam, origins):
    cors = {"AllowOrigins": origins, "AllowMethods": ["POST"], "AllowHeaders": ["content-type"], "MaxAge": 600}
    try:
        url = lam.create_function_url_config(FunctionName=FUNCTION, AuthType="NONE", Cors=cors)["FunctionUrl"]
    except ClientError as err:
        if err.response["Error"]["Code"] != "ResourceConflictException":
            raise
        url = lam.update_function_url_config(FunctionName=FUNCTION, AuthType="NONE", Cors=cors)["FunctionUrl"]
    for sid, action, extra in (
        ("FunctionURLAllowPublicAccess", "lambda:InvokeFunctionUrl", {"FunctionUrlAuthType": "NONE"}),
        ("FunctionURLInvokeAllowPublicAccess", "lambda:InvokeFunction", {"InvokedViaFunctionUrl": True}),
    ):
        try:
            lam.add_permission(FunctionName=FUNCTION, StatementId=sid, Action=action, Principal="*", **extra)
        except ClientError as err:
            if err.response["Error"]["Code"] not in ("ResourceConflictException", "ParamValidationError"):
                raise
        except TypeError:
            pass
    return url


def deploy(region, table, origins=("*",)):
    session = boto3.session.Session(region_name=region)
    sts = session.client("sts")
    account = sts.get_caller_identity()["Account"]
    say(f"account {account}, region {session.region_name}")
    table_arn = ensure_table(session.client("dynamodb"), table)
    role_arn = ensure_role(session.client("iam"), table_arn)
    lam = session.client("lambda")
    ensure_function(lam, role_arn, table, package())
    url = ensure_url(lam, list(origins))
    try:  # informational (unverified item V-5): how many parallel invocations this account may run
        limits = lam.get_account_settings().get("AccountLimit", {})
    except ClientError as err:
        say(f"account limits unavailable ({err.response['Error']['Code']})")
        limits = {}
    out = {"region": session.region_name, "account": account, "table": table, "functionUrl": url,
           "concurrentExecutions": limits.get("ConcurrentExecutions")}
    say(f"concurrent executions allowed: {out['concurrentExecutions']}")
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--table", default="blanket-run")
    parser.add_argument("--region", default=None)
    args = parser.parse_args()
    out = deploy(args.region, args.table)
    folder = ROOT / ".deploy"
    folder.mkdir(exist_ok=True)
    existing = json.loads((folder / "outputs.json").read_text()) if (folder / "outputs.json").exists() else {}
    (folder / "outputs.json").write_text(json.dumps({**existing, **out}, indent=2))
    say(f"\nFunction URL: {out['functionUrl']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
