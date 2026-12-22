# VPC IP Inventory

A small **read-only** Python CLI for AWS subnet IPv4 addresses. It runs in AWS CloudShell or anywhere with AWS credentials.

It has two modes:

| Mode | Command | Result |
|---|---|---|
| Subnet report | `vpc-ip-inventory` | Usable, used and free **counts** for every subnet |
| Free IP list | `vpc-ip-inventory --subnet-id subnet-xxxx` | The **actual free IP addresses** in a subnet, and what holds each used one |

## Quick start in AWS CloudShell

Open CloudShell in the Region of your subnet. Upload the project zip (**Actions > Upload file**), then:

```bash
unzip vpc-ip-inventory.zip
cd vpc-ip-inventory
python3 -m pip install --user .

python3 -m vpc_ip_inventory --subnet-id subnet-0123456789abcdef0 --output ips.xlsx
```

Or 

``` bash
git clone https://github.com/yogananth-r/vpc_ip_inventory
cd vpc-ip-inventory
python3 -m pip install --user .

python3 -m vpc_ip_inventory --subnet-id subnet-0123456789abcdef0 --output ips.xlsx
```

Download the result with **Actions > Download file**, entering the full path (for example `/home/cloudshell-user/vpc-ip-inventory/ips.xlsx`).

`python3 -m vpc_ip_inventory` and `vpc-ip-inventory` are the same program. The first works even when `~/.local/bin` is not on your `PATH`.

## Requirements

- Python 3.9 or later
- `boto3` and `openpyxl` (installed automatically by `pip install`)
- AWS credentials

### IAM permissions

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeRegions",
        "ec2:DescribeSubnets",
        "ec2:DescribeNetworkInterfaces",
        "ec2:GetSubnetCidrReservations"
      ],
      "Resource": "*"
    }
  ]
}
```

These four calls only read. The tool never creates, modifies or deletes AWS resources. The only things it writes are report files on the machine where you run it.

## List free IPs

```bash
# CSV (default name: <subnet-id>-free-ips.csv)
vpc-ip-inventory --subnet-id subnet-aaa

# Excel
vpc-ip-inventory --subnet-id subnet-aaa --output ips.xlsx

# Several subnets in one report
vpc-ip-inventory --subnet-id subnet-aaa subnet-bbb --output ips.xlsx

# A Region other than your configured one
vpc-ip-inventory --region ap-south-1 --subnet-id subnet-aaa
```

All subnets in one run must be in the same Region.

### Output files

**Excel** (`.xlsx`) has three sheets:

- `Summary`: one row per subnet with counts and the count check
- `Free IPs`: one row per free address
- `Used IPs`: every address that is not free, and why

**CSV** produces two files: `ips.csv` (free IPs) and `ips-used.csv` (used and reserved IPs). The summary is printed to the console.

The `Type` column in the used list is one of:

| Type | Meaning |
|---|---|
| `primary` / `secondary` | Private IP on a network interface |
| `prefix <cidr>` | Inside an IPv4 prefix delegated to a network interface (common with EKS) |
| `prefix-reservation` | Held by a subnet CIDR prefix reservation, not yet assigned |
| `aws-reserved` | The first four and last address, which AWS keeps |

A free IP with the note `explicit reservation` is unused, but AWS will not assign it automatically. You can assign it by hand.

### How free IPs are calculated

```text
free = all addresses in the subnet CIDR
       - 5 AWS-reserved addresses
       - private IPs on the subnet's network interfaces
       - delegated IPv4 prefixes on those interfaces
       - unused addresses in prefix reservations
```

### Count check

The number of free IPs found is compared with AWS's `AvailableIpAddressCount`. `OK` means they agree. `MISMATCH` prints a warning: verify before using the list. Likely causes are:

- Resources were created or deleted during the scan. Run it again.
- The subnet is shared with your account by another account, so you cannot see everyone's interfaces. Run it from the VPC owner account.

A free IP is a snapshot. Something else can take it at any time after the scan.

## Subnet report

```bash
vpc-ip-inventory                                  # all enabled Regions
vpc-ip-inventory --region us-west-2               # one Region
vpc-ip-inventory --output subnet-inventory.xlsx   # or .csv
```

Columns: `Region`, `VpcId`, `SubnetId`, `Name`, `AvailabilityZone`, `CIDR`, `UsableIPv4` (CIDR size minus 5), `UsedIPv4` (usable minus free), `FreeIPv4` (AWS `AvailableIpAddressCount`).

`--csv FILE` from earlier versions still works.

## Limits

- IPv4 only. IPv6 usage is not reported, and IPv6-only subnets are rejected in free IP mode.
- Excel sheets hold about 1 million rows. Use CSV for anything larger.
- Text that a spreadsheet could run as a formula is prefixed with `'`.