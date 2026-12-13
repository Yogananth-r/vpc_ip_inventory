# VPC IP Inventory

A small Python CLI that reports **usable, used, and available IPv4 addresses for each AWS subnet**. It uses the AWS credentials configured in your environment, including AWS CloudShell.

## Requirements

- Python 3.9 or later
- AWS credentials configured through an AWS-supported method
- IAM permissions:
  - `ec2:DescribeRegions`
  - `ec2:DescribeSubnets`

The tool is read-only. It does not create, modify, or delete AWS resources.

## Install

Clone the repository, then install the package from its root directory:

```bash
git clone https://github.com/Yogananth-r/vpc_ip_inventory
cd vpc-ip-inventory
python -m pip install .
```

## Usage

Scan all enabled AWS regions:

```bash
vpc-ip-inventory
```

Scan a specific region:

```bash
vpc-ip-inventory --region us-west-2
```

Write the results to a CSV file:

```bash
vpc-ip-inventory --csv subnet-inventory.csv
```

The CSV option can also be combined with a region:

```bash
vpc-ip-inventory --region us-west-2 --csv subnet-inventory.csv
```

## Output

The report includes one row per subnet:

| Column | Description |
|---|---|
| `Region` | AWS Region |
| `VpcId` | VPC identifier |
| `SubnetId` | Subnet identifier |
| `Name` | Subnet `Name` tag, if present |
| `AvailabilityZone` | Subnet’s Availability Zone |
| `CIDR` | Subnet IPv4 CIDR block |
| `UsableIPv4` | Subnet IPv4 addresses available for use after AWS reservations |
| `UsedIPv4` | Usable addresses minus AWS-reported available addresses |
| `FreeIPv4` | AWS-reported `AvailableIpAddressCount` |

For example, a `/24` subnet has 256 total IPv4 addresses. AWS reserves five in each subnet, leaving 251 usable addresses. If AWS reports 200 available, the report shows 51 used and 200 free.

## How it works

The tool reads subnet details using the EC2 `DescribeSubnets` API. It calculates the usable address count from each subnet’s CIDR and uses AWS’s `AvailableIpAddressCount` for the free count:

```text
usable IPv4 = 2^(32 - CIDR prefix length) - 5
used IPv4   = usable IPv4 - available IPv4
free IPv4   = AWS AvailableIpAddressCount
```

## Notes

- This version reports IPv4 subnet capacity only; it does not report IPv6 usage.
- The `UsedIPv4` figure is calculated from subnet capacity and AWS’s available count. The tool does not identify which individual resources are using those addresses.
- If a region or subnet cannot be read because of permissions or configuration, the CLI reports an error.

## Development

Install the package in editable mode:

```bash
python -m pip install -e .
```

Run the CLI:

```bash
vpc-ip-inventory --help
```