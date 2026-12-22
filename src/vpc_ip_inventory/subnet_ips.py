"""Work out exactly which IPv4 addresses in a subnet are free.

Only EC2 Describe*/Get* calls are made here. Nothing in AWS is changed.
"""

import ipaddress

from botocore.exceptions import ClientError

SUMMARY_COLUMNS = [
    "Region",
    "VpcId",
    "SubnetId",
    "Name",
    "CIDR",
    "TotalIPv4",
    "AwsReserved",
    "EniCount",
    "UsedByEni",
    "PrefixReserved",
    "Free",
    "AwsAvailableCount",
    "CountCheck",
]
FREE_COLUMNS = ["Region", "VpcId", "SubnetId", "CIDR", "IPAddress", "Note"]
USED_COLUMNS = [
    "Region",
    "VpcId",
    "SubnetId",
    "IPAddress",
    "Type",
    "NetworkInterfaceId",
    "InterfaceType",
    "Status",
    "AttachedTo",
    "OwnerId",
    "Description",
]


def get_subnet(ec2, subnet_id):
    subnet = ec2.describe_subnets(SubnetIds=[subnet_id])["Subnets"][0]
    if not subnet.get("CidrBlock"):
        raise ValueError(f"{subnet_id} has no IPv4 CIDR block (IPv6-only subnet).")
    return subnet


def get_enis(ec2, subnet_id):
    paginator = ec2.get_paginator("describe_network_interfaces")
    filters = [{"Name": "subnet-id", "Values": [subnet_id]}]
    for page in paginator.paginate(Filters=filters):
        yield from page["NetworkInterfaces"]


def used_ips_from_enis(enis):
    """Return {IPv4Address: details} for every address held by the ENIs.

    Covers primary and secondary private IPs, plus every address inside a
    delegated IPv4 prefix (for example EKS prefix delegation).
    """
    used = {}
    for eni in enis:
        attachment = eni.get("Attachment", {})
        details = {
            "NetworkInterfaceId": eni["NetworkInterfaceId"],
            "InterfaceType": eni.get("InterfaceType", ""),
            "Status": eni.get("Status", ""),
            "AttachedTo": attachment.get("InstanceId")
            or attachment.get("InstanceOwnerId", ""),
            "OwnerId": eni.get("OwnerId", ""),
            "Description": eni.get("Description", ""),
        }

        for item in eni.get("Ipv4Prefixes", []):
            for ip in ipaddress.ip_network(item["Ipv4Prefix"]):
                used[ip] = {"Type": f"prefix {item['Ipv4Prefix']}", **details}

        for item in eni.get("PrivateIpAddresses", []):
            ip = ipaddress.ip_address(item["PrivateIpAddress"])
            kind = "primary" if item.get("Primary") else "secondary"
            used[ip] = {"Type": kind, **details}
    return used


def get_reservations(ec2, subnet_id):
    """Return (prefix_networks, explicit_networks) reserved in the subnet."""
    found = {"prefix": [], "explicit": []}
    request = {"SubnetId": subnet_id}
    while True:
        response = ec2.get_subnet_cidr_reservations(**request)
        for item in response.get("SubnetIpv4CidrReservations", []):
            found[item["ReservationType"]].append(ipaddress.ip_network(item["Cidr"]))
        if not response.get("NextToken"):
            return found["prefix"], found["explicit"]
        request["NextToken"] = response["NextToken"]


def analyze_subnet(ec2, region, subnet_id):
    """Return (summary_row, free_rows, used_rows, warnings) for one subnet."""
    subnet = get_subnet(ec2, subnet_id)
    network = ipaddress.ip_network(subnet["CidrBlock"])
    enis = list(get_enis(ec2, subnet_id))
    used = used_ips_from_enis(enis)
    warnings = []

    try:
        prefix_reserved, explicit_reserved = get_reservations(ec2, subnet_id)
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "UnauthorizedOperation":
            raise
        prefix_reserved, explicit_reserved = [], []
        warnings.append(
            f"{subnet_id}: no permission for ec2:GetSubnetCidrReservations. "
            "Addresses in a prefix reservation may be listed as free."
        )

    # AWS keeps the first four addresses and the last one in every subnet.
    aws_reserved = {network[0], network[1], network[2], network[3], network[-1]}

    base = {"Region": region, "VpcId": subnet["VpcId"], "SubnetId": subnet_id}
    blank = {column: "" for column in USED_COLUMNS}
    free_rows, used_rows = [], []
    used_count = prefix_count = 0

    # Every address in the CIDR lands in exactly one of the two lists.
    for ip in network:
        row = {**blank, **base, "IPAddress": str(ip)}
        if ip in aws_reserved:
            used_rows.append({**row, "Type": "aws-reserved"})
        elif ip in used:
            used_count += 1
            used_rows.append({**row, **used[ip]})
        elif any(ip in block for block in prefix_reserved):
            prefix_count += 1
            used_rows.append({**row, "Type": "prefix-reservation"})
        else:
            explicit = any(ip in block for block in explicit_reserved)
            free_rows.append(
                {
                    **base,
                    "CIDR": str(network),
                    "IPAddress": str(ip),
                    "Note": "explicit reservation: manual assignment only"
                    if explicit
                    else "",
                }
            )

    available = subnet["AvailableIpAddressCount"]
    matches = len(free_rows) == available
    if not matches:
        warnings.append(
            f"{subnet_id}: found {len(free_rows)} free IPs but AWS reports "
            f"{available}. Verify before using the list. Resources may have "
            "changed during the scan, or some interfaces are not visible to "
            "this account (for example a subnet shared with you by another "
            "account)."
        )

    summary = {
        **base,
        "Name": next(
            (t["Value"] for t in subnet.get("Tags", []) if t["Key"] == "Name"), ""
        ),
        "CIDR": str(network),
        "TotalIPv4": network.num_addresses,
        "AwsReserved": len(aws_reserved),
        "EniCount": len(enis),
        "UsedByEni": used_count,
        "PrefixReserved": prefix_count,
        "Free": len(free_rows),
        "AwsAvailableCount": available,
        "CountCheck": "OK" if matches else "MISMATCH",
    }
    return summary, free_rows, used_rows, warnings
