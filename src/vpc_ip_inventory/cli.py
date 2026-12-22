import argparse
import os
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from . import export
from .subnet_ips import FREE_COLUMNS, SUMMARY_COLUMNS, USED_COLUMNS, analyze_subnet

INVENTORY_COLUMNS = [
    "Region",
    "VpcId",
    "SubnetId",
    "Name",
    "AvailabilityZone",
    "CIDR",
    "UsableIPv4",
    "UsedIPv4",
    "FreeIPv4",
]


def usable_ipv4_count(cidr):
    """AWS reserves five IPv4 addresses in each subnet."""
    prefix = int(cidr.rsplit("/", 1)[1])
    return (1 << (32 - prefix)) - 5


def get_regions(session, requested_region=None):
    if requested_region:
        return [requested_region]

    ec2 = session.client("ec2", region_name="us-east-1")
    response = ec2.describe_regions(AllRegions=False)
    return sorted(region["RegionName"] for region in response["Regions"])


def get_subnets(session, region):
    ec2 = session.client("ec2", region_name=region)
    paginator = ec2.get_paginator("describe_subnets")

    for page in paginator.paginate():
        for subnet in page["Subnets"]:
            cidr = subnet.get("CidrBlock")
            if not cidr:
                continue

            total = usable_ipv4_count(cidr)
            free = subnet["AvailableIpAddressCount"]

            yield {
                "Region": region,
                "VpcId": subnet["VpcId"],
                "SubnetId": subnet["SubnetId"],
                "Name": next(
                    (
                        tag["Value"]
                        for tag in subnet.get("Tags", [])
                        if tag["Key"] == "Name"
                    ),
                    "",
                ),
                "AvailabilityZone": subnet["AvailabilityZone"],
                "CIDR": cidr,
                "UsableIPv4": total,
                "UsedIPv4": total - free,
                "FreeIPv4": free,
            }


def run_inventory(session, region, output):
    rows = []
    for name in get_regions(session, region):
        rows.extend(get_subnets(session, name))
    rows.sort(key=lambda row: (row["Region"], row["VpcId"], row["CIDR"]))

    if not output:
        export.write_csv(sys.stdout, INVENTORY_COLUMNS, rows)
        return 0

    if export.extension(output) == ".xlsx":
        export.write_xlsx(output, [("Subnets", INVENTORY_COLUMNS, rows)])
    else:
        export.write_csv_file(output, INVENTORY_COLUMNS, rows)
    print(f"Wrote {len(rows)} subnet rows to {output}")
    return 0


def run_subnets(session, region, subnet_ids, output):
    region = region or session.region_name
    if not region:
        raise ValueError("No AWS region configured. Pass --region.")

    subnet_ids = list(dict.fromkeys(subnet_ids))
    if not output:
        prefix = subnet_ids[0] if len(subnet_ids) == 1 else "subnets"
        output = f"{prefix}-free-ips.csv"
    ext = export.extension(output)  # fail before scanning on a bad file name

    ec2 = session.client("ec2", region_name=region)
    summaries, free_rows, used_rows = [], [], []
    for subnet_id in subnet_ids:
        summary, free, used, warnings = analyze_subnet(ec2, region, subnet_id)
        summaries.append(summary)
        free_rows.extend(free)
        used_rows.extend(used)
        for warning in warnings:
            print(f"Warning: {warning}", file=sys.stderr)
        print(
            f"{subnet_id} {summary['CIDR']}: {summary['EniCount']} ENIs, "
            f"{summary['UsedByEni']} used, {summary['Free']} free "
            f"(count check: {summary['CountCheck']})"
        )

    if ext == ".xlsx":
        export.write_xlsx(
            output,
            [
                ("Summary", SUMMARY_COLUMNS, summaries),
                ("Free IPs", FREE_COLUMNS, free_rows),
                ("Used IPs", USED_COLUMNS, used_rows),
            ],
        )
        print(f"Wrote {output}")
    else:
        used_path = f"{os.path.splitext(output)[0]}-used.csv"
        export.write_csv_file(output, FREE_COLUMNS, free_rows)
        export.write_csv_file(used_path, USED_COLUMNS, used_rows)
        print(f"Wrote free IPs to {output}")
        print(f"Wrote used and reserved IPs to {used_path}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Show AWS subnet IPv4 usage, or list the free IPs in a subnet. "
        "Read-only."
    )
    parser.add_argument(
        "--region",
        help="AWS region. The subnet report defaults to all enabled regions; "
        "--subnet-id defaults to your configured region.",
    )
    parser.add_argument(
        "--subnet-id",
        nargs="+",
        action="extend",
        metavar="SUBNET_ID",
        help="List the actual free IPs in these subnets, based on their ENIs.",
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--output", help="Output file ending in .csv or .xlsx.")
    output.add_argument("--csv", dest="csv_path", help="Write a CSV file.")
    args = parser.parse_args(argv)
    path = args.output or args.csv_path

    try:
        session = boto3.Session()
        if args.subnet_id:
            return run_subnets(session, args.region, args.subnet_id, path)
        return run_inventory(session, args.region, path)
    except (BotoCoreError, ClientError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
