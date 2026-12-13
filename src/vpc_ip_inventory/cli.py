import argparse
import csv
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError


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


def main():
    parser = argparse.ArgumentParser(
        description="Show used and free IPv4 addresses for AWS subnets."
    )
    parser.add_argument(
        "--region",
        help="Scan one AWS region. By default, scans enabled regions.",
    )
    parser.add_argument(
        "--csv",
        dest="csv_path",
        help="Write results to a CSV file instead of the console.",
    )
    args = parser.parse_args()

    columns = [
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

    try:
        session = boto3.Session()
        regions = get_regions(session, args.region)
        rows = []

        for region in regions:
            rows.extend(get_subnets(session, region))

        rows.sort(key=lambda row: (row["Region"], row["VpcId"], row["CIDR"]))

        if args.csv_path:
            with open(args.csv_path, "w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=columns)
                writer.writeheader()
                writer.writerows(rows)
            print(f"Wrote {len(rows)} subnet rows to {args.csv_path}")
        else:
            writer = csv.DictWriter(sys.stdout, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    except (BotoCoreError, ClientError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())